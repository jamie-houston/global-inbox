"""The Mac's own jobs, for the list of jobs: the launchd agents `global-inbox timer on` writes, with when they run and how
they ended. Their words are here and not beside that command, so that a copy without it can show its own too. Beside them, the agents that the
settings name under `jobs`, by launchd's label, with their own words and, with `"run": true`, Run now. Where there are neither there is
nothing to say."""
import glob
import os
import plistlib
import re
import subprocess
import time
from datetime import datetime, timedelta

from adapters import job_notes, jobs_dashboard, news_mac
from core import looks as dated_looks

LABEL = "com.global-inbox."
ABOUT = {"com.global-inbox.check": ("Nightly check", "Is everything installed right, and do Mac, Hermes and phone agree?", "An alert if not"),
         "com.global-inbox.cost-facts": ("What Claude cost, and what takes time", "A week of Claude sessions, counted and priced. No AI.",
                                        "The note of that week, and the weekly check-in"),
         "com.global-inbox.sync": ("To Hermes and back", "Carries your cards, answers and topics.", ""),
         "com.global-inbox.look": ("Which sessions work", "Keeps the state of sessions right with Overview closed.", ""),
         "com.global-inbox.lookups": ("Lookups by themselves", "Looks up on the web what you marked `agent`, at most five a day. Off: gi alone off.",
                                      "A card each")}
ASKS_AI = ("com.global-inbox.lookups",)
SHARED = "com.global-inbox-shared."  # the jobs somebody shared (adapters/shared_mac.py): added switched off
REVIEWS = ("com.global-inbox.cost-facts",)  # ours that are a review; its agent says where its notes are (`ReviewNotes`, written by `global-inbox timer on`)


DAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
KEPT = ("WatchPaths", "QueueDirectories", "StartOnMount", "KeepAlive")  # what else starts an agent: none of these is a time
WRONG = "its entry in the settings is wrong"
UNSURE = 5  # seconds launchctl may take


def when(agent, run=False):
    """As a cron line, which the screens put in words; what a cron line can't say, or the screens can't read, in words. `run`: it has Run now."""
    if "StartInterval" in agent:
        return f"*/{max(agent['StartInterval'] // 60, 1)} * * * *"
    at = agent.get("StartCalendarInterval")
    if at is None:
        return "at login" if agent.get("RunAtLoad") else "only with Run now" if run and not any(k in agent for k in KEPT) else "no set time"
    try:
        times = [{k: int(v) for k, v in t.items()} for t in (at if isinstance(at, list) else [at])]
        same = {(t.get("Minute"), t.get("Day"), t.get("Month")) for t in times}
        (minute, date, month), = same
        hours = {t.get("Hour") for t in times}
        days = {t["Weekday"] % 7 if "Weekday" in t else None for t in times}
        each = {(t.get("Hour"), t["Weekday"] % 7 if "Weekday" in t else None) for t in times}
        days = {None} if days == set(range(7)) else days
        if minute is None or month is not None or (date is not None and days != {None}):
            raise ValueError
        if days != {None} and len(each) != len(hours) * len(days) or None in hours and (len(hours) > 1 or days != {None} or date is not None):
            raise ValueError
        hour = "*" if None in hours else ",".join(str(h) for h in sorted(hours))
        if len(days) == 1:
            day, = days
            return f"{minute} {hour} {'*' if date is None else date} * {'*' if day is None else day}"
        named = "weekdays" if days == {1, 2, 3, 4, 5} else ", ".join(DAYS[d][:3] for d in sorted(days))
        return f"{named} {', '.join(f'{h}:{minute:02}' for h in sorted(hours))}"
    except (TypeError, ValueError, AttributeError):  # also where the times differ in more than the hour and the weekday
        return "at set times"


def following(agent, now):
    """When launchd starts it next, from its calendar; None where that names no time (every so often, at login, by a file)."""
    at = agent.get("StartCalendarInterval")
    try:
        times = [{k: int(v) for k, v in t.items()} for t in (at if isinstance(at, list) else [at])]
        start = datetime.fromtimestamp(now).replace(second=0, microsecond=0)
        found = []
        for t in times:
            for n in range(370):
                day = start + timedelta(days=n)
                if ("Month" in t and day.month != t["Month"]) or ("Day" in t and day.day != t["Day"]) or (
                        "Weekday" in t and day.isoweekday() % 7 != t["Weekday"] % 7):
                    continue
                hours = [t["Hour"]] if "Hour" in t else range(24)
                minutes = [t["Minute"]] if "Minute" in t else range(60)
                then = next((d for h in hours for m in minutes if (d := day.replace(hour=h, minute=m)).timestamp() > now), None)
                if then:
                    found.append(int(then.timestamp()))
                    break
        return min(found, default=None)
    except (TypeError, ValueError, AttributeError):
        return None


def printed(label, run):
    """What launchd says of the agent."""
    return run(["launchctl", "print", f"gui/{os.getuid()}/{label}"], capture_output=True, text=True, timeout=UNSURE)


def row(ident, agent, words, run, can_run=False, now=None):
    """One agent as a job. `words`: (name, what it is for, result)."""
    got = printed(agent["Label"], run)
    code = re.search(r"last exit code = (-?\d+)", got.stdout)
    log = agent.get("StandardOutPath", os.devnull)
    last = int(os.path.getmtime(log)) if log != os.devnull and os.path.isfile(log) and code else None
    error = ("launchd doesn't run it" if got.returncode else f"exit code {code[1]}" if code and code[1] != "0" else
             "stopped before it was done" if not code and "(never exited)" not in got.stdout else "")  # killed: launchd names no exit code
    status = "failed" if error else "ok" if code else "new"
    said, what, result = words
    going = "state = running" in got.stdout and not agent.get("KeepAlive")  # one that is kept running is always so; launchd names no start
    return {"id": ident, "name": said, "group": "mac", "what": what, "result": result, "link": "", "when": when(agent, can_run), "last": last,
            "status": status, "error": error, "ai": False, "cost": None, "next": following(agent, now or time.time()), "before": [],
            **({"running": True} if going else {})}


def broken(label, name, why):
    """The line of a named job that can't be shown as one."""
    return {"id": f"mac-{label}", "name": name, "group": "mac", "what": "", "result": "", "link": "", "when": "", "last": None,
            "status": "failed", "error": why, "ai": False, "cost": None, "next": None, "before": []}


def own(label, entry, folder, run):
    """A job the settings name, with `press` as its entry allows."""
    words = entry if isinstance(entry, dict) else {}
    name = words.get("name") if isinstance(words.get("name"), str) and words.get("name") else label
    texts = [words.get(k, "") for k in ("what", "result")]
    flags = [words.get(k, False) for k in ("run", "ai")]
    if (name != words.get("name") or "/" in label or not all(isinstance(t, str) for t in texts) or not all(type(f) is bool for f in flags)):
        return {**broken(label, name, WRONG), "press": []}
    try:
        with open(f"{folder}/{label}.plist", "rb") as f:
            agent = plistlib.load(f)
        if agent["Label"] != label:
            raise ValueError
        job = row(f"mac-{label}", agent, (name, *texts), run, flags[0])
        if label.startswith(SHARED) and not {"StartCalendarInterval", "StartInterval"} & set(agent):
            job["when"] = "switched off"
    except FileNotFoundError:
        return {**broken(label, name, "no plist of that name in LaunchAgents"), "press": []}
    except subprocess.TimeoutExpired:
        return {**broken(label, name, "launchd didn't answer"), "press": []}
    except Exception:  # whatever is in that file, the list holds
        return {**broken(label, name, "its plist can't be read"), "press": []}
    return {**job, "ai": flags[1], "press": ["run"] if flags[0] and job["error"] != "launchd doesn't run it" else []}


def reviewed(job, agent, vault):
    """A review of ours, with the notes it left: `before`, and `last` where no log says it."""
    notes = job_notes.read(vault, agent.get("ReviewNotes"))
    before = [{**n, "line": jobs_dashboard.clean(n["line"]), "failed": False} for n in notes]
    return {**job, "group": "review", "before": before, "last": job["last"] or (before[0]["at"] if before else None)}


def listing(folder=None, run=subprocess.run, named=None, buttons=False, vault=None, looks=None, now=None, news=()):
    """The same fields as Hermes's jobs have (`hermes/jobslist.py`). `last`: when its log was last written, where it has one. `named`: the
    setting `jobs`. `buttons`: with each named job's `press`, for this Mac's own screen only: a press from elsewhere goes to the server.
    `vault`: where a review of ours left its notes. `looks`: {job: when} from the dated looks that name one (`dated`). `news`: the rows of
    `adapters/news_mac.py`, whose timer is not a row itself."""
    folder = folder or os.path.expanduser("~/Library/LaunchAgents")
    out = []
    for path in sorted(glob.glob(f"{folder}/{LABEL}*.plist")):
        if os.path.basename(path) == f"{news_mac.LABEL}.plist":
            continue
        try:
            with open(path, "rb") as f:
                agent = plistlib.load(f)
            name = agent["Label"].removeprefix(LABEL)
            job = row(f"mac-{name}", agent, ABOUT.get(agent["Label"], (name, "no description yet", "")), run, now=now)
            job["ai"] = agent["Label"] in ASKS_AI
            out.append(reviewed(job, agent, vault) if agent["Label"] in REVIEWS else job)
        except Exception:  # whatever is in that file, the list holds
            continue
    if named is not None and not isinstance(named, dict):
        out.append(broken("jobs", "Your own jobs", "`jobs` in the settings is wrong"))
        named = None
    for label, entry in (named or {}).items():
        if not label.startswith(LABEL):  # our own are listed above, with our words and no button
            out.append(own(label, entry, folder, run))
    out += news
    # only the date of a look goes along, on a row of its own group: the screen puts it on the job it names, which Hermes lists
    out += [{**broken(ident, ident, ""), "id": ident, "group": "look", "status": "new", "next": int(at)} for ident, at in (looks or {}).items()]
    return out if buttons else [{k: v for k, v in job.items() if k != "press"} for job in out]


def dated(lines):
    """{job: when} of the dated looks that name a job, the soonest of each. `lines`: the record's `dated` ones."""
    out = {}
    for look in dated_looks.fold(lines).values():
        if look.get("job"):
            out[look["job"]] = min(dated_looks.due(look), out.get(look["job"], float("inf")))
    return out


def press(ident, do, named, folder=None, run=subprocess.run):
    """Run now on a named job: (code, what to say). Only one that has the button on the list as it is read just now. Without `-k`, so a run
    that is going isn't stopped."""
    if ident.startswith(news_mac.ONE):
        return news_mac.press(do, run, ident=ident)
    if ident.startswith("mac-setting"):
        from core import settings_list  # not on Hermes, which loads this file for `gi jobs`
        return settings_list.press(ident, do)
    job = next((j for j in listing(folder, run, named, buttons=True) if j["id"] == ident and do in j.get("press", [])), None)
    if not job:
        return 409, jobs_dashboard.CANT
    label = ident.removeprefix("mac-")
    try:
        if "state = running" in printed(label, run).stdout:
            return 409, "It is running already. Nothing was done."
        got = run(["launchctl", "kickstart", f"gui/{os.getuid()}/{label}"], capture_output=True, text=True, timeout=UNSURE)
    except subprocess.TimeoutExpired:
        return 504, "No answer from launchd, so it may have started. Look again."
    except OSError:
        return 502, "Not done. launchd didn't start it."
    return (502, "Not done. launchd didn't start it.") if got.returncode else (200, "Started")
