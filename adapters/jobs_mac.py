"""The Mac's own jobs, for the list of jobs: the launchd agents `global-inbox timer on` writes, with when they run and how
they ended. Their words are here and not beside that command, so that a copy without it can show its own too. Beside them, the agents that the
settings name under `jobs`, by launchd's label, with their own words and, with `"run": true`, Run now, and with `"change": true` on, off and
how often. Where there are neither there is nothing to say.

What was chosen on this Mac is in `jobs.json` beside the other state (`kept_file`), which `global-inbox timer on` reads too: by label `off`,
`often` (the choice), and for a job of your own `was` (its time keys before the first change) and `set` (the ones written since)."""
import glob
import json
import os
import plistlib
import re
import subprocess
import time
from datetime import datetime, timedelta

from adapters import job_notes, jobs_dashboard, news_mac
from core import looks as dated_looks
from core import often

LABEL = "com.global-inbox."
ABOUT = {"com.global-inbox.check": ("Nightly check", "Is everything installed right, and do Mac, Hermes and phone agree?", "An alert if not"),
         "com.global-inbox.cost-facts": ("What Claude cost, and what takes time", "A week of Claude sessions, counted and priced. No AI.",
                                        "The note of that week, and the weekly check-in"),
         "com.global-inbox.sync": ("To Hermes and back", "Carries your cards, answers and topics.", ""),
         "com.global-inbox.look": ("Which sessions work", "Keeps the state of sessions right with Overview closed.", ""),
         "com.global-inbox.lookups": ("Lookups by themselves", "Looks up on the web what you marked `agent`, at most five a day. Off: gi alone off.",
                                      "A card each")}
ASKS_AI = ("com.global-inbox.lookups",)
# what may be chosen of ours: `off`, the `often` kinds with the `usual` line, and what is said. One that isn't here is left as it is
MAY = {"com.global-inbox.check": {"off": True, "why": "Its time can't be changed: an alert counts on 3:00. Off works.",
                                  "stop": "Nothing checks the install at night until you turn it on, and the alert about it stays quiet."},
       "com.global-inbox.cost-facts": {"off": True, "often": ["week"], "usual": "0 17 * * 0", "why": "Once a week only: it counts one week.",
                                       "told": "The weekly check-in on Sunday at 18:00 reads it. Later than that, it has last week's numbers."},
       "com.global-inbox.lookups": {"off": True, "stop": "Nothing is looked up by itself until you turn it on."},
       "com.global-inbox.sync": {"why": "Always on, every minute. Without it the phone couldn't turn anything on again."},
       "com.global-inbox.look": {"why": "Always on, every minute. Without it Overview wouldn't know which sessions work."}}
TIME_KEYS = ("StartInterval", "StartCalendarInterval")
MINS = [2, 5, 10, 30]  # the steps a job of your own that runs every few minutes is offered
PHONE = ("pause", "resume", "often")  # what the phone may press, on ours alone
SHARED = "com.global-inbox-shared."  # the jobs somebody shared (adapters/shared_mac.py): added switched off
REVIEWS = ("com.global-inbox.cost-facts",)  # ours that are a review; its agent says where its notes are (`ReviewNotes`, written by `global-inbox timer on`)


DAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
KEPT = ("WatchPaths", "QueueDirectories", "StartOnMount", "KeepAlive")  # what else starts an agent: none of these is a time
WRONG = "its entry in the settings is wrong"
UNSURE = 5  # seconds launchctl may take
RUNNING = "It is running now. Nothing was done."
CHANGED = "It was changed meanwhile. Nothing was saved."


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
        if days == {1, 2, 3, 4, 5} and len(each) == len(hours) * len(days):
            return f"{minute} {hour} * * 1-5"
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


def kept_file():
    return os.path.join(os.path.expanduser(os.environ.get("GI_STATE") or "~/.local/state/gi"), "jobs.json")


def kept(path=None):
    """What was chosen here, by label; {} where nothing is."""
    try:
        with open(path or kept_file(), encoding="utf-8") as f:
            got = json.load(f)
        return {k: v for k, v in got.items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


def keep(label, entry, path=None):
    """Write one job's choice, whole or not at all; nothing left to say takes the job out."""
    path = path or kept_file()
    got = kept(path)
    got.pop(label, None)
    if entry := {k: v for k, v in entry.items() if v not in (None, False)}:
        got[label] = entry
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(f"{path}.new", "w", encoding="utf-8") as f:
        json.dump(got, f, indent=1)
    os.replace(f"{path}.new", path)


def times(agent):
    return {k: agent[k] for k in TIME_KEYS if k in agent}


def usual_line(agent):
    """The cron line of the time keys as a choice can say it; "" where none can. An hourly interval counts as every hour: going back
    writes the keys themselves."""
    if agent.get("StartInterval") == 3600:
        return "0 * * * *"
    line = when(agent)
    return line if often.read(line) else ""


def words_of(agent, entry, ai=False):
    """What may be chosen of a job of your own, in the form of `MAY`: on and off where it runs by the clock, and how often where its time
    is one that can be put back."""
    if not times(agent) or agent.get("KeepAlive"):
        return {}
    was = entry.get("was") if entry.get("set") == times(agent) else None  # put back by its own installer: that is how it came
    usual = usual_line(was or agent)
    if not usual:
        return {"off": True, "why": "Its time is one that can't be put back from here, so it isn't changed."}
    every = any((often.read(line) or {}).get("kind") == "min" for line in (usual, when(agent)))
    kinds = [k for k in often.PARTS if k != "min" or every or not ai]
    return {"off": True, "often": kinds, "usual": usual, "mins": MINS}


def choosing(job, may, agent, entry, loaded):
    """The row with what may be chosen of it: `press`, `often` and the words, and "off" where it was turned off here."""
    off = bool(entry.get("off")) and not loaded
    if off:
        job = {**job, "status": "off", "error": "", "next": None}
    press = ["resume" if off else "pause"] if may.get("off") else []
    how = {}
    if may.get("often"):
        press.append("often")
        how = {"often": {"kinds": may["often"], "mins": may.get("mins", []), "now": often.read(when(agent)),
                         "usual": often.read(may["usual"]), "usual_line": may["usual"]}}
    return {**job, "press": [*job.get("press", []), *press], **how, **{k: may[k] for k in ("why", "stop", "told") if k in may}}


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
            **({"running": True} if going else {}), **({"loaded": False} if got.returncode else {})}


def broken(label, name, why):
    """The line of a named job that can't be shown as one."""
    return {"id": f"mac-{label}", "name": name, "group": "mac", "what": "", "result": "", "link": "", "when": "", "last": None,
            "status": "failed", "error": why, "ai": False, "cost": None, "next": None, "before": []}


def own(label, entry, folder, run, chosen):
    """A job the settings name, with `press` as its entry allows."""
    words = entry if isinstance(entry, dict) else {}
    name = words.get("name") if isinstance(words.get("name"), str) and words.get("name") else label
    texts = [words.get(k, "") for k in ("what", "result")]
    flags = [words.get(k, False) for k in ("run", "ai", "change")]
    if (name != words.get("name") or "/" in label or not all(isinstance(t, str) for t in texts) or not all(type(f) is bool for f in flags)):
        return {**broken(label, name, WRONG), "press": []}
    try:
        path = f"{folder}/{label}.plist"
        with open(path, "rb") as f:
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
    loaded = job.pop("loaded", True)
    job = {**job, "ai": flags[1], "press": ["run"] if flags[0] and loaded else []}
    # only a plain file of yours is written to, and a shared job has its own switch
    mine = flags[2] and not label.startswith(SHARED) and not os.path.islink(path) and os.stat(path).st_uid == os.getuid()
    return choosing(job, words_of(agent, chosen.get(label, {}), flags[1]) if mine else {}, agent, chosen.get(label, {}), loaded)


def reviewed(job, agent, vault):
    """A review of ours, with the notes it left: `before`, and `last` where no log says it."""
    notes = job_notes.read(vault, agent.get("ReviewNotes"))
    before = [{**n, "line": jobs_dashboard.clean(n["line"]), "failed": False} for n in notes]
    return {**job, "group": "review", "before": before, "last": job["last"] or (before[0]["at"] if before else None)}


def listing(folder=None, run=subprocess.run, named=None, buttons=False, vault=None, looks=None, now=None, news=(), state=None):
    """The same fields as Hermes's jobs have (`hermes/jobslist.py`). `last`: when its log was last written, where it has one. `named`: the
    setting `jobs`. `buttons`: with each job's `press`, for this Mac's own screen. "phone": what goes to the server for the phone's page,
    where ours alone say under `phone` what may be pressed on them; a named job's buttons stay here.
    `vault`: where a review of ours left its notes. `looks`: {job: when} from the dated looks that name one (`dated`). `news`: the rows of
    `adapters/news_mac.py`, whose timer is not a row itself. `state`: the file of what was chosen here (`kept_file`)."""
    folder = folder or os.path.expanduser("~/Library/LaunchAgents")
    out, chosen = [], kept(state)
    for path in sorted(glob.glob(f"{folder}/{LABEL}*.plist")):
        if os.path.basename(path) == f"{news_mac.LABEL}.plist":
            continue
        try:
            with open(path, "rb") as f:
                agent = plistlib.load(f)
            name = agent["Label"].removeprefix(LABEL)
            job = row(f"mac-{name}", agent, ABOUT.get(agent["Label"], (name, "no description yet", "")), run, now=now)
            job["ai"] = agent["Label"] in ASKS_AI
            loaded = job.pop("loaded", True)
            job = choosing(job, MAY.get(agent["Label"], {}), agent, chosen.get(agent["Label"], {}), loaded)
            out.append(reviewed(job, agent, vault) if agent["Label"] in REVIEWS else job)
        except Exception:  # whatever is in that file, the list holds
            continue
    ours = len(out)
    if named is not None and not isinstance(named, dict):
        out.append(broken("jobs", "Your own jobs", "`jobs` in the settings is wrong"))
        named = None
    for label, entry in (named or {}).items():
        if not label.startswith(LABEL):  # our own are listed above, with our words and no button
            out.append(own(label, entry, folder, run, chosen))
    out += news
    # only the date of a look goes along, on a row of its own group: the screen puts it on the job it names, which Hermes lists
    out += [{**broken(ident, ident, ""), "id": ident, "group": "look", "status": "new", "next": int(at)} for ident, at in (looks or {}).items()]
    if buttons is True:
        return out
    bare = lambda job: {k: v for k, v in job.items() if k not in ("press", "often", "why", "stop", "told")}
    # under another name than `press`: a server that doesn't know these words draws no button for them
    told = lambda job: {**{k: v for k, v in job.items() if k != "press"}, "phone": [w for w in job.get("press", []) if w in PHONE]}
    return [told(job) if buttons == "phone" and i < ours else bare(job) for i, job in enumerate(out)]


def dated(lines):
    """{job: when} of the dated looks that name a job, the soonest of each. `lines`: the record's `dated` ones."""
    out = {}
    for look in dated_looks.fold(lines).values():
        if look.get("job"):
            out[look["job"]] = min(dated_looks.due(look), out.get(look["job"], float("inf")))
    return out


def launchctl(run, *args):
    try:
        return run(["launchctl", *args], capture_output=True, text=True, timeout=UNSURE).returncode
    except (OSError, subprocess.TimeoutExpired):
        return 1


def load(run, path):
    """Into launchd. It may still be letting the old one go, so a few tries."""
    for again in range(5):
        if launchctl(run, "bootstrap", f"gui/{os.getuid()}", path) == 0:
            return True
        time.sleep(0.5 if again < 4 else 0)
    return False


def put(path, data, mode):
    with open(f"{path}.new", "wb") as f:
        f.write(data)
    os.chmod(f"{path}.new", mode)
    os.replace(f"{path}.new", path)


def told_the_check(agent, on, run):
    """The Nightly check's own program tells the server that it was turned off or on, so no alert waits for it. True: it was told, or
    there is none to tell."""
    try:
        return run([agent["ProgramArguments"][0], "check", "--on" if on else "--off"], capture_output=True, text=True, timeout=20).returncode == 0
    except (OSError, KeyError, IndexError, subprocess.TimeoutExpired):
        return False


def switch(label, path, agent, on, loaded, state, run):
    """Off is launchd's own `disable`, so it holds after a new login; a run that is going is left."""
    name = f"gui/{os.getuid()}/{label}"
    entry = kept(state).get(label, {})
    check = label == f"{LABEL}check"
    keep(label, {**entry, "off": not on}, state)  # first: a job that is off with nothing that says so couldn't be turned on here
    if not on:
        said = ""
        if check and not told_the_check(agent, False, run):
            said = "Not done. The server couldn't be told, so it stays on."
        elif launchctl(run, "disable", name):
            said = "Not done. launchd didn't take it."
        elif loaded and launchctl(run, "bootout", name) and launchctl(run, "print", name) == 0:
            launchctl(run, "enable", name)
            said = "Not done. launchd didn't let it go."
        if said:
            keep(label, entry, state)
        return (502, said) if said else (200, "Off.")
    if launchctl(run, "enable", name) or not (loaded or load(run, path)):
        launchctl(run, "disable", name)
        keep(label, entry, state)
        return 502, "Not done. launchd didn't take it."
    if check and not told_the_check(agent, True, run):
        return 200, "On again. The server couldn't be told, so it says \"off\" until the next check."
    return 200, "On again." + (" It runs at load, so it started once now." if agent.get("RunAtLoad") and not loaded else "")


def retime(label, path, agent, may, choice, loaded, state, run):
    """Other time keys in its file, and nothing else of it. If launchd won't have the new file, the old one goes back."""
    if not often.allowed(choice, may, when(agent)):
        return 403, jobs_dashboard.CANT
    entry, ours = kept(state).get(label, {}), label.startswith(LABEL)
    was = entry.get("was") if entry.get("set") == times(agent) else None
    back = choice == often.read(may["usual"])
    if choice == often.read(when(agent)) and not (back and was) or back and not was and not ours:  # an hourly interval reads as no choice
        return 200, "Saved. That is the time it has."
    new = was if back and was else often.launchd(choice)
    with open(path, "rb") as f:
        before = f.read()
    mode = os.stat(path).st_mode & 0o7777
    changed = {**{k: v for k, v in agent.items() if k not in TIME_KEYS}, **new}
    theirs = {} if ours or back else {"was": was or times(agent), "set": new}
    keep(label, {"off": entry.get("off"), "often": None if back else choice, **theirs}, state)  # first, so a new time never stands without the old one kept
    try:
        put(path, plistlib.dumps(changed, fmt=plistlib.FMT_BINARY if before.startswith(b"bplist") else plistlib.FMT_XML, sort_keys=False), mode)
    except OSError:
        keep(label, entry, state)
        raise
    name = f"gui/{os.getuid()}/{label}"
    if loaded:
        launchctl(run, "bootout", name)
        if not load(run, path):
            put(path, before, mode)
            keep(label, entry, state)
            again = load(run, path) or launchctl(run, "print", name) == 0  # or it never let the old one go
            return 502, "Not done. launchd didn't take the new time" + (", so the old one is back." if again else
                                                                        ". The old file is back, but launchd doesn't run it.")
    if not loaded:
        return 200, "Saved. It is off, so it starts once you turn it on." if entry.get("off") else "Saved, but launchd doesn't run it. Turn it off and on again."
    started = " It runs at load, so it started once now." if agent.get("RunAtLoad") and loaded else ""
    then = following(changed, time.time())
    return 200, (f"Saved. Its next run is {datetime.fromtimestamp(then):%A at %H:%M}." if then else "Saved.") + started


def press(ident, do, named, folder=None, run=subprocess.run, choice=None, was=None, state=None):
    """One press on a job of this Mac: (code, what to say). Only one that has the button on the list as it is read just now. Run now goes
    without `-k`, so a run that is going isn't stopped. `choice` and `was`, for `often`: how often it should run (`core/often.py`) and the
    time the screen showed."""
    if ident.startswith(news_mac.ONE):
        return news_mac.press(do, run, ident=ident)
    if ident.startswith("mac-setting"):
        from core import settings_list  # not on Hermes, which loads this file for `gi jobs`
        return settings_list.press(ident, do)
    folder = folder or os.path.expanduser("~/Library/LaunchAgents")
    job = next((j for j in listing(folder, run, named, buttons=True, state=state) if j["id"] == ident), None)
    if not job or do not in job.get("press", []):
        return 409, jobs_dashboard.CANT
    label = ident.removeprefix("mac-")
    if label not in (named or {}):
        label = f"{LABEL}{label}"
    path = f"{folder}/{label}.plist"
    if do == "often":
        choice = often.clean(choice)
        if not choice or not isinstance(was, str):
            return 403, jobs_dashboard.CANT
        if was != job["when"]:
            return 409, CHANGED
    try:
        got = printed(label, run)
        loaded = got.returncode == 0
        if "state = running" in got.stdout:
            return 409, "It is running already. Nothing was done." if do == "run" else RUNNING
        if do == "run":
            if run(["launchctl", "kickstart", f"gui/{os.getuid()}/{label}"], capture_output=True, text=True, timeout=UNSURE).returncode:
                return 502, "Not done. launchd didn't start it."
            return 200, "Started"
        with open(path, "rb") as f:
            agent = plistlib.load(f)
        if do == "often":
            may = MAY[label] if label.startswith(LABEL) else words_of(agent, kept(state).get(label, {}), job["ai"])
            return retime(label, path, agent, may, choice, loaded, state, run)
        return switch(label, path, agent, do == "resume", loaded, state, run)
    except subprocess.TimeoutExpired:
        return 504, f"No answer from launchd, so it may have {'started' if do == 'run' else 'been done'}. Look again."
    except (OSError, ValueError, KeyError, TypeError, AttributeError, plistlib.InvalidFileException):
        return 502, "Not done."


def runs(ident, folder=None, run=subprocess.run, state=None):
    """Is this job of ours running now? After a wake launchd starts what was missed, just when a press that waited gets here."""
    return any(j["id"] == ident and j.get("running") for j in listing(folder, run, state=state))


def from_phone(ident, do, choice=None, was=None, folder=None, run=subprocess.run, state=None):
    """A press on the phone, on a job of this Mac's own: None once it is so, else why not in one word. The jobs the settings name aren't
    even read here. What is so already is done: a press that was cut off halfway is done again."""
    job = next((j for j in listing(folder, run, buttons=True, state=state) if j["id"] == ident), None)
    if not job or do not in PHONE:
        return "failed"
    if do != "often" and {"pause", "resume"} & set(job.get("press", [])) and (job["status"] == "off") == (do == "pause"):
        return None
    if do == "often" and (chosen := often.clean(choice)) and chosen == often.read(job["when"]):
        return None
    code, said = press(ident, do, None, folder, run, choice, was, state)
    return None if code == 200 else "changed" if said == CHANGED else "running" if said == RUNNING else "failed"
