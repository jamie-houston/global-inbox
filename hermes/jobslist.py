"""Hermes's jobs as one list (global-inbox), for `GET /api/jobs`, and the one rule for a job that isn't well, which the alert
module `hermes-jobs` uses too. Also `POST /api/jobs`: Run now, Off, on again and How often (`press`). A timer gets another time by a
drop-in beside it, so its own file stays as it came; the drop-in keeps that time in a comment. Read when asked; no copy is kept. The words are `jobs.about.json`, their only home: time, state, model and
last run come from Hermes's own list, systemd and the usage file."""
import contextlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
try:
    import job_notes  # beside this file on Hermes
except ImportError:  # in the repo
    sys.path.append(str(HERE.parent))
    from adapters import job_notes
try:
    import often
except ImportError:
    from core import often
CRON = Path("/home/hermes/.hermes/cron")
STATE = Path("/home/hermes/.hermes/state/model-prices.json")
TIMERS = ("hermes-backup", "hermes-update-check")  # systemd user timers: jobs too, but not in Hermes's list
UNITS = Path("/home/hermes/.config/systemd/user")
DROPIN, TURNED_OFF = "often.conf", "turned-off"  # in `NAME.timer.d`; systemd reads only the first. An old mark doesn't hide a timer that stopped: that one is still enabled
VAULT = Path("/home/hermes/vault")
LATE = timedelta(minutes=20)
RUNS = 5  # times of a job's last runs that are said
DAY = 86400
HERMES = "/home/hermes/.local/bin/hermes"
WAIT = 15  # seconds Run now waits for Hermes to say how it went; a job that asks an AI takes minutes
TWICE = 60  # seconds a Run now is remembered, so that pressed twice counts once
NOT_A_BUTTON = "That job has no such button. Nothing was done."
NOT_DONE, NOT_ASKED = "Not done. Hermes didn't take it.", "Not done. Hermes couldn't be asked."
CHANGED = "It was changed meanwhile. Nothing was saved."
ALREADY = "It is set to that time already."  # saved, and the answer came too late for the screen
PRESSING, PRESSED, RUNNING = threading.Lock(), {}, {}  # one press at a time; name -> (when, answer); name -> the run still going
YOURS = {}  # name -> the moment Run now was pressed last. A restart forgets it: then a run says "by hand", never a wrong "you"


def trouble(job, now):
    """What is wrong with a job that is on: [(kind, mark, words)], kind `err`, `deliv` or `behind`. `mark` tells one time from the next."""
    out = []
    status, lost = job.get("last_status"), job.get("last_delivery_error")
    ran_well = status in (None, "ok") or status == "delivery_failed" and lost  # that one is said below
    stopped = job.get("state") == "error" or not job.get("next_run_at") and (job.get("schedule") or {}).get("kind") in ("cron", "interval")
    if not ran_well or stopped:
        said = job.get("last_error") or (status if not ran_well else "no next run is planned")
        out.append(("err", job.get("last_run_at"), " ".join(said.split())))
    if lost:
        out.append(("deliv", job.get("last_run_at"), " ".join(lost.split())))
    due = job.get("next_run_at")
    if due and datetime.fromisoformat(due) < now - LATE:
        out.append(("behind", due, ""))
    return out


def other_maker(job, config):
    """The model a job would send to when that isn't one of Anthropic's, by its own `model` or else the default in Hermes's config text."""
    if job.get("no_agent"):
        return None
    default = re.search(r"^model:\n(?:[ #].*\n)*?  default: *['\"]?([^\s'\"]+)", config, re.M)
    model = job.get("model") or (default[1] if default else "no model named")
    return None if model.startswith("anthropic/") else model


def moment(words):
    return int(datetime.fromisoformat(words).timestamp()) if words else None


def cost(rows, prices, now):
    """{run, month} in dollars at list price, or None. It leaves out cheaper cached input and dearer long calls: about, not exactly."""
    if not rows or any(r.get("model") not in prices for r in rows):
        return None
    spent = sum(r["prompt_tokens"] * prices[r["model"]][0] + r["completion_tokens"] * prices[r["model"]][1] for r in rows)
    return {"run": spent / len(rows), "month": spent}


def buttons(about, on):
    """What may be pressed on a job now. `press` in its words is what it allows, and one with `often` kinds there may be given another
    time, also while it is off; one that is off can otherwise only go on again."""
    may = about.get("press", [])
    how = ["often"] if about.get("often") else []
    if on:
        return [do for do in ("run", "pause") if do in may] + how
    return (["resume"] if "pause" in may else []) + how


def starts(about, line):
    """What a screen needs to offer another time: the kinds the job's words allow, the choice it is on (None: one no choice stands for)
    and the one it came with."""
    kinds = about.get("often")
    if not kinds:
        return None
    return {"kinds": kinds, "mins": about.get("mins", []), **({"only_day": about["only_day"]} if "only_day" in about else {}),
            "now": often.read(line), "usual": often.read(about.get("usual")), "usual_line": about.get("usual", "")}


def seldom(job):
    """Does it run daily or less often? By its schedule: one time of the day, or an interval of a day or more."""
    schedule = job.get("schedule") or {}
    if schedule.get("kind") == "interval":
        return (schedule.get("minutes") or 0) >= 1440
    parts = str(schedule.get("expr") or "").split()
    return len(parts) == 5 and parts[0].isdigit() and parts[1].isdigit()


def runs(folder, job_id):
    """[{at, failed}] of the runs Hermes kept the output of, newest first. Only the time in a file's name and whether its heading says it
    failed are taken: nothing of what the run wrote leaves."""
    out = []
    try:
        names = sorted(os.listdir(Path(folder) / str(job_id)), reverse=True)
    except OSError:
        return out
    for name in names:
        stamp = re.fullmatch(r"(\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d)\.md", name)
        if not stamp:
            continue
        try:
            at = int(datetime.strptime(stamp[1], "%Y-%m-%d_%H-%M-%S").timestamp())
            with open(Path(folder) / str(job_id) / name, encoding="utf-8", errors="replace") as f:
                out.append({"at": at, "failed": f.readline(400).rstrip().endswith("(FAILED)")})
        except (OSError, ValueError):
            continue
    return out


def ran_before(job, notes, kept):
    """A review's notes, with its failed runs among them; else the times of the last runs of one that runs seldom."""
    if kept is None:
        return notes
    if notes:
        failed = [{"at": r["at"], "line": "", "note": "", "failed": True} for r in runs(kept, job.get("id")) if r["failed"]]
        return sorted([*notes, *failed], key=lambda n: n["at"], reverse=True)
    return [{**r, "line": "", "note": ""} for r in runs(kept, job.get("id"))[:RUNS]] if seldom(job) else []


NOT_RUN = {"running": False, "since": None, "ended": None, "by": "", "how": "", "usual": None}
ENDED = {"completed": "ok", "failed": "failed", "unknown": "stopped", "cancelled": "cancelled"}
FOLLOWS = 120  # seconds within which a press leads to a run, at once or at the next tick
PLANNED_RUN = 3600  # a kept output later than this after its planned start was pressed by hand or made up for: it says nothing of the length


def ledger(db):
    """{job id: its rows, newest first} of Hermes's run records, read only; {} where they can't be read."""
    out = {}
    if db is None:
        return out
    try:
        with contextlib.closing(sqlite3.connect(f"{Path(db).resolve().as_uri()}?mode=ro", uri=True, timeout=2)) as c:
            c.row_factory = sqlite3.Row
            for row in c.execute("select job_id, source, status, scheduled_instant, claimed_at, started_at, finished_at, pid from executions "
                                 "where status != 'missed' order by julianday(claimed_at) desc"):
                out.setdefault(row["job_id"], []).append(row)
    except sqlite3.Error as e:
        print(f"the run records weren't read: {type(e).__name__}")
        return {}
    return out


def middle(spans):
    return sorted(spans)[len(spans) // 2] if spans else None


def from_outputs(job, kept):
    """How long the last runs of a daily or weekly job took: when its output was kept, less the start its schedule planned."""
    parts = str((job.get("schedule") or {}).get("expr") or "").split()
    if kept is None or not seldom(job) or len(parts) != 5:
        return []
    spans, seen = [], set()
    for r in sorted(runs(kept, job.get("id")), key=lambda r: r["at"]):  # the first of a day is the planned one
        at = datetime.fromtimestamp(r["at"])
        if at.date() in seen or parts[4].isdigit() and at.isoweekday() % 7 != int(parts[4]) % 7:
            continue
        took = int((at - at.replace(hour=int(parts[1]), minute=int(parts[0]), second=0)).total_seconds())
        if 0 <= took <= PLANNED_RUN:
            seen.add(at.date())
            if not r["failed"]:
                spans.append(took)
    return spans[-RUNS:]


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (OSError, TypeError):  # not ours, or none is named
        pass
    return True


def run_facts(job, rows, kept):
    """What the records say of a job's runs: is one going and since when, how and when the last ended, who started it (`you`: it
    followed a press on Run now; `hand`: a session or a command), and how long it usually takes. Nothing that no record says."""
    try:
        done = [moment(r["finished_at"]) - moment(r["started_at"]) for r in rows if r["status"] == "completed" and r["started_at"] and r["finished_at"]]
        out = {**NOT_RUN, "usual": middle(done[:RUNS] or from_outputs(job, kept))}
        if rows:
            last = rows[0]
            by_hand, pressed = last["source"] == "direct" or not last["scheduled_instant"], YOURS.get(job.get("name"))
            out["by"] = "clock" if not by_hand else "you" if pressed and -1 <= moment(last["claimed_at"]) - pressed <= FOLLOWS else "hand"
            if last["status"] in ("claimed", "running") and not alive(last["pid"]):  # Hermes writes that down only once it is up again
                out["how"] = "stopped"
            elif last["status"] in ("claimed", "running"):
                out.update(running=True, since=moment(last["started_at"] or last["claimed_at"]))
            else:
                out.update(ended=moment(last["finished_at"]), how=ENDED.get(last["status"], ""))
    except (ValueError, TypeError, OverflowError) as e:
        print(f"a job's run records weren't read: {type(e).__name__}")
        return dict(NOT_RUN)
    return out


def listing(jobs, words, audit, prices, timers, now, vault=None, kept=None, db=None):
    """One dict a job that is on, or is off and has words. Only these fields leave here. An error is whole: who shows it checks it first,
    and cuts it after (`adapters/jobs_dashboard.py`)."""
    since = min((datetime.fromisoformat(r["ts"].replace("Z", "+00:00")) for r in audit), default=now)
    days = max((now - since) / timedelta(days=1), 1)
    out, records = [], ledger(db)

    where = words.get("_reviews") or {}  # a job's name -> {notes, heading}: where its review leaves them

    def notes(name):
        about = where.get(name) or words.get(name, {})
        return [{**n, "failed": False} for n in job_notes.read(vault and str(vault), about.get("notes"), about.get("heading", ""))]

    def add(ident, about, when, last, status, error="", ai=False, price=None, press=(), next=None, before=(), ran=NOT_RUN):
        out.append({"id": ident, "name": about.get("name") or ident, "group": about.get("group") or "do", "what": about.get("what") or "no description yet",
                    "result": about.get("result", ""), "link": about.get("link", ""), "when": when, "last": last, "status": status, "error": error,
                    "ai": ai, "cost": price, "press": list(press), "next": next, "before": list(before), **ran,
                    **{k: about[k] for k in ("why", "stop", "told", "asks") if about.get(k)},
                    **({"often": how} if (how := starts(about, when)) else {})})

    for j in jobs:
        about, on = words.get(j["name"], {}), j.get("enabled", True)
        if not on and not about:
            continue
        found = {kind: said for kind, _, said in trouble(j, now)} if on else {}
        status = ("off" if not on else "failed" if "err" in found else "undelivered" if "deliv" in found else
                  "behind" if "behind" in found else "ok" if j.get("last_run_at") else "new")
        price = cost([r for r in audit if r.get("job_id") == j.get("id")], prices, now)
        add(j["name"], about, j.get("schedule_display", ""), moment(j.get("last_run_at")), status, found.get("err") or found.get("deliv") or "",
            bool(not j.get("no_agent") or about.get("ai")), price and {"run": price["run"], "month": price["month"] * 30 / days}, buttons(about, on),
            moment(j.get("next_run_at")) if on else None, ran_before(j, notes(j["name"]), kept),
            run_facts(j, records.get(j.get("id"), []), kept))
    for t in timers:
        about, off = words.get(t["name"], {}), t.get("off", False)
        # one that is off and wasn't turned off here has stopped
        error = "" if off else "its timer is off, or can't be asked" if not t["on"] else "its last run failed" if not t["ok"] else ""
        usual = t.get("came") or t["when"]
        if not (often.read(usual) and often.read(t["when"]) or t.get("came")):  # no time that could be put back
            about = {k: v for k, v in about.items() if k != "often"}
        if t["name"] == "hermes-backup" and t["last"] and about.get("stop"):
            about = {**about, "stop": f"{about['stop']} The last one ran on {datetime.fromtimestamp(t['last']):%b} {datetime.fromtimestamp(t['last']).day}."
                     + ("" if t["ok"] else " It failed.")}
        add(t["name"], {**about, "usual": usual}, t["when"], t["last"], "off" if off else "failed" if error else "ok" if t["last"] else "new",
            error, press=buttons(about, not off), next=None if off else t.get("next"),
            ran={**NOT_RUN, "running": bool(t.get("since")), "since": t.get("since"), "usual": t.get("usual")})
    for name, about in words.items():  # a review the front desk starts: no timer here, and its next day comes from the Mac's dated look
        if about.get("desk"):
            left = notes(name)
            add(name, about, about.get("when", ""), left[0]["at"] if left else None, "ok" if left else "new", ai=True, before=left)
            if about.get("price"):  # what a run really cost, once one did
                out[-1]["price"] = about["price"]
    return out


# --- what is read ---

WEEKDAYS = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")


def calendar(words):
    """An `OnCalendar` of one day a week, weekdays or every day, as a cron line; anything else as it is."""
    m = re.fullmatch(r"(?:(\w{3}|Mon\.\.Fri) )?\*-\*-\* (\d\d(?:,\d\d)*):(\d\d):\d\d", words)
    if not m or m[1] and m[1] not in (*WEEKDAYS, "Mon..Fri"):
        return words
    day = "1-5" if m[1] == "Mon..Fri" else WEEKDAYS.index(m[1]) if m[1] else "*"
    return f"{int(m[3])} {','.join(str(int(h)) for h in m[2].split(','))} * * {day}"


def on_calendar(choice):
    """A choice of every day or every week, as systemd writes it."""
    day = f"{WEEKDAYS[choice['day']]} " if choice["kind"] == "week" else ""
    return f"{day}*-*-* {','.join(f'{h:02}' for h in choice['hours'])}:{choice['minute']:02}:00"


def timers_said(show, names):
    """What `systemctl show` said of each timer and its service."""
    units = {}
    for block in show.split("\n\n"):
        unit = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        units[unit.get("Id")] = unit
    def at(words):
        found = re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", words)
        return int(datetime.strptime(found[0], "%Y-%m-%d %H:%M:%S").timestamp()) if found else None

    out = []
    for name in names:
        timer, service = units.get(f"{name}.timer", {}), units.get(f"{name}.service", {})  # not there: said as off, not left out
        when = re.search(r"OnCalendar=(.*?) ;", timer.get("TimersCalendar", ""))
        began, over = at(service.get("ExecMainStartTimestamp", "")), at(service.get("ExecMainExitTimestamp", ""))
        going = service.get("ActiveState") in ("activating", "active")
        folder = UNITS / f"{name}.timer.d"
        try:
            came = re.search(r"^# came: (.+)$", (folder / DROPIN).read_text(), re.M)
        except OSError:
            came = None
        on = timer.get("ActiveState") == "active"
        out.append({"name": name, "on": on, "when": calendar(when[1]) if when else "",
                    **({"off": True} if not on and timer.get("UnitFileState") == "disabled" and (folder / TURNED_OFF).exists() else {}), **({"came": came[1]} if came else {}),
                    "ok": service.get("Result", "success") == "success",
                    "last": at(timer.get("LastTriggerUSec", ""))})
        more = {"next": at(timer.get("NextElapseUSecRealtime", "")), "since": began if going else None,
                "usual": over - began if began and over and over >= began and not going and service.get("Result") == "success" else None}
        out[-1].update({k: v for k, v in more.items() if v is not None})
    return out


def fetch_prices():
    with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=10) as r:  # public, and nothing of ours is sent
        return {m["id"]: [float(m["pricing"]["prompt"]), float(m["pricing"]["completion"])] for m in json.load(r)["data"]}


def prices(file, fetch, now):
    """{model: [a token in, a token out]}, asked for at most once a day; the last ones stay when asking fails."""
    try:
        kept = json.loads(file.read_text())
    except (OSError, ValueError):
        kept = {"asked": 0, "prices": {}}
    if now - kept["asked"] >= DAY:
        kept["asked"] = now
        try:
            kept["prices"] = fetch()
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"model prices weren't read: {type(e).__name__}")
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.with_suffix(".new").write_text(json.dumps(kept))
            os.replace(file.with_suffix(".new"), file)
        except OSError as e:  # two at once, or no room: the list goes on without
            print(f"model prices weren't kept: {type(e).__name__}")
    return kept["prices"]


def words():
    return json.loads((HERE / "jobs.about.json").read_text())


def jobs():
    return json.loads((CRON / "jobs.json").read_text())["jobs"]


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)


def timers_now(names=None):
    """The timers as systemd has them now."""
    names = TIMERS if names is None else names
    units = [f"{n}.{kind}" for n in names for kind in ("timer", "service")]
    try:
        show = systemctl("show", *units, "-p", "Id", "-p", "ActiveState", "-p", "UnitFileState", "-p", "LastTriggerUSec", "-p", "TimersCalendar", "-p", "Result", "-p", "NextElapseUSecRealtime",
                         "-p", "ExecMainStartTimestamp", "-p", "ExecMainExitTimestamp").stdout
    except (OSError, subprocess.TimeoutExpired):
        show = ""
    return timers_said(show, names)


def read():
    now = datetime.now().astimezone()
    audit = []
    try:
        for line in (CRON / "usage_audit.jsonl").read_text().splitlines():
            try:
                row = json.loads(line)
                if isinstance(row.get("prompt_tokens"), int) and isinstance(row.get("completion_tokens"), int) and row.get("ts"):
                    audit.append(row)
            except ValueError:
                pass  # a line half written
    except OSError:
        pass
    return {"at": int(now.timestamp()), "jobs": listing(jobs(), words(), audit, prices(STATE, fetch_prices, now.timestamp()), timers_now(), now,
                                                        VAULT, CRON / "output", CRON / "executions.db")}


# --- what is pressed ---

def job_named(name):
    return next((j for j in jobs() if j["name"] == name), None)


def press(name, do, choice=None, was=None):
    """(HTTP code, what to say) for one press. Only what the job's words allow, whatever a screen sent; what is said is what Hermes said or
    what its own list shows after. `choice` and `was`, for `often`: how often it should run (`core/often.py`) and the time the screen
    showed."""
    if not (isinstance(name, str) and isinstance(do, str)):
        return 403, NOT_A_BUTTON
    about = words().get(name, {})
    if do == "often":
        choice = often.clean(choice)
        if not (about.get("often") and choice and isinstance(was, str)):
            return 403, NOT_A_BUTTON
    elif do not in ("run", "pause", "resume") or ("run" if do == "run" else "pause") not in about.get("press", []):
        return 403, NOT_A_BUTTON
    with PRESSING:
        try:
            if name in TIMERS:
                return timer_press(name, do, about, choice, was)
            job = job_named(name)
            if not job:
                return 403, NOT_A_BUTTON
            if do == "often":
                return retime(name, job, about, choice, was)
            return run(name, job) if do == "run" else switch(name, job, do)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
            print(f"a job's button wasn't taken: {type(e).__name__}", flush=True)
            return 502, NOT_ASKED


def run(name, job):
    """`hermes cron run` runs the job itself and ends when the job does, so it is left to go on. It leaves the next planned time alone."""
    before = PRESSED.get(name)
    if before and time.monotonic() - before[0] < TWICE:
        return before[1]
    if name in RUNNING and RUNNING[name].poll() is None:
        return 409, "It is still running, so it wasn't started again."
    if not job.get("enabled", True):  # `cron run` would turn it on
        return 409, "It is off. Turn it on first."
    YOURS[name] = time.time()
    with tempfile.TemporaryFile("w+") as out:
        going = subprocess.Popen([HERMES, "cron", "run", job["id"]], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = going.wait(WAIT)
        except subprocess.TimeoutExpired:
            RUNNING[name] = going
            threading.Thread(target=going.wait, daemon=True).start()  # so it leaves no dead process behind
            claimed = (job_named(name) or {}).get("fire_claim")
            answer = 200, ("Hermes has started it. Its last run will say how it ends." if claimed else
                           "Hermes hasn't said yet that it started. Look at its last run in a minute.")
        else:
            out.seek(0)
            answer = ran(code, out.read())
    PRESSED[name] = time.monotonic(), answer
    return answer


def ran(code, out):
    """What `hermes cron run` said, in our words: none of its own go to a screen."""
    for said, answer in (("Ran now: succeeded", (200, "It ran, and Hermes says it went well.")),
                         ("Ran now: failed", (200, "It ran, and Hermes says it failed.")),
                         ("Ran now: cancelled", (200, "Hermes says the run was cancelled.")),
                         ("already", (409, "It is already running, so it wasn't started again.")),
                         ("Running in background", (200, "Hermes has started it. Its last run will say how it ends.")),
                         ("next scheduler tick", (200, "Hermes will start it within a minute."))):
        if said in out:
            return answer
    print(f"a run wasn't taken: exit {code}", flush=True)
    return 502, NOT_DONE


def switch(name, job, do):
    """Off, or on again. Hermes's list is read after: that says whether it was done."""
    PRESSED.pop(name, None)
    on = do == "resume"
    if job.get("enabled", True) != on:
        r = subprocess.run([HERMES, "cron", do, job["id"]], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        job = job_named(name)
        if r.returncode or not job or job.get("enabled", True) != on:
            print(f"a job wasn't switched: exit {r.returncode}", flush=True)
            return 502, NOT_DONE
        if on and job.get("next_run_at") and datetime.fromisoformat(job["next_run_at"]) <= datetime.now().astimezone() and job["schedule"].get("expr"):
            # a run missed while paused is still due, and would go at once; the same schedule set again plans the next one
            subprocess.run([HERMES, "cron", "edit", job["id"], "--schedule", job["schedule"]["expr"]], stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            job = job_named(name) or job
            if job.get("fire_claim"):  # Hermes was quicker
                return 200, "On again. A run was missed while it was off, and Hermes has started it."
    if not on:
        return 200, "Off."
    due = job.get("next_run_at")
    if not due:
        return 200, "On again. Hermes has no next run for it."
    due = datetime.fromisoformat(due)
    if due <= datetime.now().astimezone():
        return 200, "On again. A run was missed while it was off, so Hermes may run it once now."
    return 200, f"On again. Its next run is {said_time(due)}."


def timer_press(name, do, about, choice, was):
    """Another time, off or on again for a systemd timer. What systemd says after says whether it was done."""
    one = lambda: timers_now([name])[0]
    now, unit, folder = one(), f"{name}.timer", UNITS / f"{name}.timer.d"
    if do == "often":
        return timer_retime(name, now, about, choice, was)
    on = do == "resume"
    if on == now["on"] and on != now.get("off", False):
        return 200, "On again." if on else "Off."
    if not on:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / TURNED_OFF).touch()  # before: a reading in between doesn't call it broken
    pressed = int(time.time())
    r = systemctl("enable" if on else "disable", "--now", unit)
    if r.returncode or one()["on"] != on:
        if not on:
            (folder / TURNED_OFF).unlink(missing_ok=True)
        print(f"a timer wasn't switched: exit {r.returncode}", flush=True)
        return 502, NOT_DONE
    if not on:
        return 200, "Off."
    (folder / TURNED_OFF).unlink(missing_ok=True)
    return 200, timer_after("On again.", one(), pressed)


def timer_after(said, timer, pressed):
    """`said`, and what systemd does next. A time that passed since the last run is made up for at once (`Persistent`)."""
    if timer["last"] and timer["last"] >= pressed:
        said += " A run was due already, so it started once now."
    return f"{said} Its next run is {said_time(datetime.fromtimestamp(timer['next']))}." if timer.get("next") else said


def timer_retime(name, now, about, choice, was):
    came, unit = now.get("came") or now["when"], f"{name}.timer"
    if was != now["when"]:
        return (200, ALREADY) if often.line(choice) == now["when"] else (409, CHANGED)
    if not often.allowed(choice, {**about, "usual": came}, now["when"]):
        return 403, NOT_A_BUTTON
    new, pressed = often.line(choice), int(time.time())
    if new != now["when"]:
        folder = UNITS / f"{unit}.d"
        file = folder / DROPIN
        before = file.read_text() if file.exists() else None
        active = now["on"]

        def write(text):
            if text is None:
                file.unlink(missing_ok=True)
            else:
                folder.mkdir(parents=True, exist_ok=True)
                file.with_suffix(".new").write_text(text)
                os.replace(file.with_suffix(".new"), file)
            done = systemctl("daemon-reload")
            if active and not done.returncode:  # `restart` would start one that is off
                done = systemctl("restart", unit)
            return done.returncode

        back = new == came
        failed = write(None if back else f"# Written by the Jobs page. Without this file the timer runs as it came.\n# came: {came}\n"
                                         f"[Timer]\nOnCalendar=\nOnCalendar={on_calendar(choice)}\n")
        if failed or timers_now([name])[0]["when"] != new:
            write(before)
            print(f"a timer's time wasn't changed: exit {failed}", flush=True)
            return 502, NOT_DONE
    if now.get("off"):
        return 200, "Saved. It is off, so it starts once you turn it on."
    return 200, timer_after("Saved.", timers_now([name])[0], pressed)


def said_time(due):
    return f"{due:%A}, {due:%b} {due.day} at {due.hour % 12 or 12}:{due:%M} {'am' if due.hour < 12 else 'pm'}"


def retime(name, job, about, choice, was):
    """Another time for a job. Only its schedule is given to Hermes, as a cron line made here; Hermes's list is read after: that says
    whether it was done and when it is next."""
    now = str((job.get("schedule") or {}).get("expr") or "")
    if was != job.get("schedule_display", ""):
        return (200, ALREADY) if often.line(choice) == now else (409, CHANGED)
    if not often.allowed(choice, about, now):
        return 403, NOT_A_BUTTON
    new = often.line(choice)
    if new != now:
        PRESSED.pop(name, None)
        r = subprocess.run([HERMES, "cron", "edit", job["id"], "--schedule", new], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        job = job_named(name)
        if r.returncode or not job or (job.get("schedule") or {}).get("expr") != new:
            print(f"a job's time wasn't changed: exit {r.returncode}", flush=True)
            return 502, NOT_DONE
    if not job.get("enabled", True):
        return 200, "Saved. It is off, so it starts once you turn it on."
    due = job.get("next_run_at")
    return 200, f"Saved. Its next run is {said_time(datetime.fromisoformat(due))}." if due else "Saved. Hermes has no next run for it."
