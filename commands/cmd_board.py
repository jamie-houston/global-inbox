"""The panel's other buttons: `task-session board`, what is put off (`snooze`, `unsnooze` and what Hermes has of it), `done`, `not-now`, `waiting`,
`set`, `captured` and `request`. Moved here from bin/task-session as it was.

`ts.` is what stays in `task-session`, looked up at each use (`Lent` there)."""
import collections
import contextlib
import datetime
import json
import os
import re
import subprocess
import sys
import time

from adapters import person as typist
from core import cards as record_cards

ts = None  # set by task-session as it starts

FILTERS = ("area", "project", "topic", "context")


def board(filters):
    """`what-now.py board` as it is, plus which tasks are in the main session."""
    args = [x for k in FILTERS if filters.get(k) for x in (f"--{k}", filters[k])]
    data = read_board(*args, *(["--all"] if args else []))
    whole = data.pop("all", None)  # every open task, sent beside a filtered board: the count ignores the filters
    asked = data.pop("asks", None)
    every = data if not args else {"columns": whole} if whole is not None else read_board()  # an older Hermes
    ts.take_lines(every["columns"], asked if asked is not None else every.pop("asks", None))
    found = [q for q in ts.open_questions() if ts.due(q)]
    per = collections.Counter(q["task"] for q in found if q["task"])
    if args:  # a family request shows whatever is filtered
        shown = {t["id"] for items in data["columns"].values() for t in items}
        data["columns"]["todo"] += [t for name, items in every["columns"].items() if name != "done"
                                    for t in items if t.get("request") and t["id"] not in shown]
    gis = ts.gi_has()
    data["columns"] = ts.in_progress(data["columns"], ("todo", "waiting", "backlog"), ts.glance()["projects"], gis)
    data["in_main"] = ts.state()["in_main"]
    up, held, asleep, now_ms = ts.app.running_ids(), gis | ts.sessions_have(), ts.state().get("snoozed", {}), time.time() * 1000
    for name, items in data["columns"].items():
        for t in items:
            if per[t["id"]]:
                t["questions"] = per[t["id"]]
            if name != "done":
                t["actions"] = ts.session_actions(t, data["in_main"])
                # the front desk has it, or its own session is open: Pause lets it go, wherever the task stands
                if t["id"] in data["in_main"] or (ts.mac_session(t) or [None])[0] in up:
                    t["actions"].append("pause")
                t["buttons"] = ts.task_buttons(t, name, gis, held, data["in_main"], up, max(t.get("asleep") or 0, asleep.get(t["id"], 0)) > now_ms)
    data["questions_total"] = len(found)
    return json.dumps(data)


# What is put off has one list, on Hermes: tasks and mail. `snoozed` in state.json is this Mac's copy, the one it hides by.
# Beside it, in put-off.json, which older versions don't touch: `told`, what Hermes had when the two last agreed; `unsent`,
# {key: [until, or None to wake; when pressed]}, what it hasn't got; `panel`, what the old Tasks panel last sent.
# A key that differs from `told` and has nothing in `unsent` was written by an older version: it has no time of a press.


def on_hermes(key):
    """A task or a mail. `a:` (an answer to ask about again) is this Mac's own, `q:` is in the record."""
    return bool(re.fullmatch(r"t[A-Za-z0-9]+|e:\S+", key))


def put_notes():
    try:
        with open(os.path.join(ts.STATE, "put-off.json")) as f:
            got = json.load(f)
    except (FileNotFoundError, ValueError):
        got = {}
    return {"told": {}, "unsent": {}, "panel": {}, **got}


@contextlib.contextmanager
def put_kept():
    """state.json and put-off.json, read and written back with the lock held."""
    with contextlib.nullcontext() if ts.HELD else ts.locked():
        s, put = ts.state(), put_notes()
        was, noted = json.dumps(s, sort_keys=True), json.dumps(put, sort_keys=True)
        if not os.path.exists(os.path.join(ts.STATE, "put-off.json")):  # what the old panel sent last, before the phone changes any of it
            put["panel"] = {k: s["snoozed"][k] for k in s.get("panel_snoozed") or [] if k in s.get("snoozed", {})}
        yield s, put
        if json.dumps(s, sort_keys=True) != was:  # first: stopped between the two, a wake holds and a put-off only gets longer
            ts.save(s)
        if json.dumps(put, sort_keys=True) != noted:
            os.makedirs(ts.STATE, exist_ok=True)
            path = os.path.join(ts.STATE, "put-off.json")
            with open(path + ".tmp", "w") as f:
                json.dump(put, f)
            os.replace(path + ".tmp", path)


def press_put_off(says):
    """{key: until, ms, or None to wake it} as pressed here now. It holds on this Mac whatever Hermes does."""
    if not says:
        return
    now = int(time.time() * 1000)
    with put_kept() as (s, put):
        asleep = s.setdefault("snoozed", {})
        for key, until in says.items():
            if until is None:
                asleep.pop(key, None)
            else:
                asleep[key] = until
            if on_hermes(key) and not ts.LISTLESS:
                put["unsent"][key] = [until, now]


def to_say(s, put):
    """{key: [until, when pressed or None]}: what Hermes hasn't got."""
    now_ms, asleep, told = time.time() * 1000, s.get("snoozed", {}), put["told"]
    out = {k: v for k, v in put["unsent"].items() if asleep.get(k) == v[0]}  # else an older version changed it since
    for key, until in asleep.items():
        if key not in out and on_hermes(key) and until > now_ms and told.get(key) != until:
            out[key] = [until, None]
    for key, until in told.items():  # a mail woken on an older version, which told nobody. A task's wake it did tell
        if key.startswith("e:") and until > now_ms and "snoozed" in s and key not in asleep and key not in out:
            out[key] = [None, int(now_ms)]
    return out


def send_put_offs():
    """Give Hermes what it hasn't got. What it can't be given now goes at the next look. -> why, if Hermes can't be reached."""
    if ts.LISTLESS:
        return
    before = ts.state(), put_notes()
    says = to_say(*before)
    if not says:
        return
    try:
        got = json.loads(ts.hermes("todoist-ops.py", "snoozes", json.dumps([[k, *v] for k, v in says.items()]), "--via", "claude"))
        theirs = dict(got["list"])
    except (ts.Stop, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as e:
        if ts.OWN:  # its file is on this computer: there is no later at which it would do better. Kept, it would be sent before every look, and stop each
            with put_kept() as (s, put):
                for key in says:
                    for kept_in in (s.get("snoozed", {}), put["unsent"], put["told"]):
                        kept_in.pop(key, None)
            raise
        if "invalid choice: 'snoozes'" in str(e):
            tell_older_hermes(says)
        return e if "ssh: connect to host" in str(e) else None
    put_off_heard(theirs, before, says)


def tell_older_hermes(says):
    """A Hermes from before has a list for tasks only, one at a time, and can't say what is on it. So a task pressed here goes to it
    and leaves this Mac's list, as before: kept here too, it would hide the task after the phone brought it back. Mail waits for a
    newer one, and so does what has no time of a press: it could shorten what the phone said."""
    for key, (until, at) in says.items():
        if at is None or not key.startswith("t"):
            continue
        try:
            ts.hermes("todoist-ops.py", "snooze", key, str(until or "none"), "--via", "claude")
            kept = False
        except (ts.Stop, subprocess.TimeoutExpired) as e:
            if "invalid choice: 'snooze'" not in str(e):
                return
            kept = True  # older still, with no list at all
        if kept and until is not None:
            continue
        with put_kept() as (s, put):
            if put["unsent"].get(key) == [until, at]:
                del put["unsent"][key]
                for kept_in in (s.get("snoozed", {}), put["told"]):
                    kept_in.pop(key, None)


def put_off_heard(theirs, before, said=()):
    """Hermes's whole list: this Mac's copy follows it. Not for a key that still waits to be said, nor for one that was pressed here
    while Hermes was asked (`before`: the two files as they were then). `said`: what it was just told."""
    with put_kept() as (s, put):
        waiting = to_say(s, put)
        asleep, told, unsent = s.setdefault("snoozed", {}), put["told"], put["unsent"]
        for key in {*asleep, *told, *unsent, *theirs, *said}:
            if (not on_hermes(key) or asleep.get(key) != before[0].get("snoozed", {}).get(key)
                    or unsent.get(key) != before[1]["unsent"].get(key) or key in waiting and key not in said):
                continue
            if key in theirs:
                asleep[key] = told[key] = theirs[key]
            else:
                asleep.pop(key, None)
                told.pop(key, None)
            unsent.pop(key, None)


def woken_here(columns):
    """A task woken here that Hermes doesn't know of yet: its list still says that it sleeps."""
    s = ts.state()
    woken = {k for k, v in put_notes()["unsent"].items() if v[0] is None and k not in s.get("snoozed", {})}
    for t in (t for items in columns.values() for t in items):
        if t["id"] in woken:
            t["asleep"] = None
    return columns


def read_board(*args):
    """The board from Hermes. What was put off here and it hasn't got goes first, and then its list is what this Mac hides."""
    try:
        away = send_put_offs()
    except ts.Stop:
        if not ts.OWN:
            raise
        away = None  # what it won't take is let go of by now, and the list says itself if it can't be read
    if away:  # asked again, it would only wait as long once more
        raise away
    before = ts.state(), put_notes()
    data = json.loads(ts.hermes("what-now.py", "board", *args))
    theirs = data.pop("put_off", None)  # an older Hermes says nothing of it: the copy stays
    if theirs is not None and not ts.LISTLESS:
        put_off_heard(theirs, before)
    for name in ("columns", "all"):
        if name in data:
            woken_here(data[name])
    return data


def set_snoozes(raw):
    """The Tasks panel's snoozes ({task id: until, ms}). The panel sends its whole list; only what it changed since the last time is
    a press, so that a task the phone brought back since isn't put off again."""
    try:
        sent = json.loads(raw)
        now = time.time() * 1000
        kept = {str(k): int(v) for k, v in sent.items() if int(v) > now}
    except (ValueError, AttributeError, TypeError):
        raise ts.Stop('not a snooze list: {"<task id>": <until, ms>}')
    s, sent_before = ts.state(), put_notes()["panel"]
    last = {k: sent_before.get(k, s.get("snoozed", {}).get(k)) for k in s.get("panel_snoozed") or []}  # an older version keeps the ids only
    changed = {k: v for k, v in kept.items() if last.get(k) != v} | {k: None for k, v in last.items() if k not in kept and (v or 0) > now}
    press_put_off(changed)
    with put_kept() as (s, put):
        s["panel_snoozed"], put["panel"] = sorted(kept), kept
    send_put_offs()
    untold = [k for k in changed if k in put_notes()["unsent"]]
    return f"{len(kept)} snoozed" + (f", {len(untold)} of the changes on this Mac only for now: Hermes didn't take them" if untold else "")


def unsent():
    """How many put-offs and wakes Hermes hasn't got: a screen that said so takes its words away at 0."""
    return len(to_say(ts.state(), put_notes()))


def only_here(keys):
    waits = set(keys) & set(put_notes()["unsent"])
    return " on this Mac only for now: Hermes gets it when it can be reached" if waits else ""


def snooze(ident, when):
    """Hide a card item until a time. A task's date, deadline and column stay as they are.
    `ident` is the item's id in `cards`: t:<task id> or q:<question key>; or the emails of one card on the Mail tab,
    e:<id>,<id>. A question's is put off in the record; a task's and a mail's on Hermes."""
    kind, _, rest = ident.partition(":")
    if kind not in ("t", "q", "e", "a") or not rest:
        raise ts.Stop(f"not an item id (t:<task>, q:<key> or e:<email>,<email>): {ident!r}")
    until = int(record_cards.snooze_end(when) * 1000)
    if kind == "q":
        ts.put_off(rest, until / 1000)
        return f"hidden until {time.strftime('%Y-%m-%d %H:%M', time.localtime(until / 1000))}"
    keys = ts.mail_keys(rest) if kind == "e" else [ident if kind == "a" else ts.task_id(rest)]
    if kind == "e":  # mail is never asked about again once decided, so its old entries go here
        with put_kept() as (s, _):
            s["snoozed"] = {k: v for k, v in s.get("snoozed", {}).items() if not k.startswith("e:") or v > time.time() * 1000}
    press_put_off(dict.fromkeys(keys, until))
    send_put_offs()
    return f"hidden until {time.strftime('%Y-%m-%d %H:%M', time.localtime(until / 1000))}" + only_here(keys)


def unsnooze(ident):
    kind, _, rest = ident.partition(":")
    if kind == "q":
        ts.put_off(rest, 0)
        return "showing again"
    keys = ts.mail_keys(rest) if kind == "e" else [ident if kind == "a" else ts.task_id(rest or ident)]
    press_put_off(dict.fromkeys(keys))
    send_put_offs()
    return "showing again" + only_here(keys)


def forget(tid):
    s = ts.state()
    s["in_main"] = [i for i in s["in_main"] if i != tid]
    ts.save(s)


def bring_back(tid):
    """A task that waits or is in the backlog goes to the list, with its date; one that is put off isn't any more. By commands an older Hermes has too, but for a step."""
    t = ts.task(tid)
    marks = [m for m, on in (("backlog", t.get("source") == "backlog"), ("waiting", t.get("context") == "waiting")) if on]
    if marks and t.get("step"):  # the task it is a step of may be what waits, and only Hermes knows which that is
        ts.hermes("todoist-ops.py", "back", tid, "--via", "claude")
    else:
        for _ in marks:  # one that is both leaves the backlog first
            ts.hermes("todoist-ops.py", "move", tid, "todo", "--via", "claude")
    if (t.get("asleep") or 0) > time.time() * 1000 or tid in ts.state().get("snoozed", {}):
        unsnooze("t:" + tid)
    elif not marks:
        raise ts.Stop("that task is on your list already")
    return f"back on your list: {tid}"


def done(tid):
    ts.hermes("what-now.py", "done", tid)
    forget(tid)
    return f"done: {tid}"


def not_now(tid):
    t = ts.task(tid)  # the panel's list can be a minute old, and demote clears the date
    if t.get("due") or "doing" in t.get("topics", []) or tid in ts.gi_has() or ts.a_session_has(t):
        raise ts.Stop("that task has a date or is in progress; left as it is")
    ts.hermes("todoist-ops.py", "demote", tid, "--via", "claude")
    forget(tid)
    return f"moved {tid} to the backlog"


def doing(tid, off=False):
    """The user's "I'm on it": in progress until the task is done or they take it off. `off`: take it off."""
    t = ts.task(tid)
    if off and "doing" not in t.get("topics", []):
        return f"{tid} wasn't marked as yours; nothing changed"
    ts.hermes("todoist-ops.py", "move", tid, "todo" if off else "doing", "--via", "claude")
    return f"no longer marked: {tid}" if off else f"in progress: {tid}"


def waiting(tid, date):
    try:
        day = datetime.date.fromisoformat(date).isoformat()
    except ValueError:
        raise ts.Stop(f"not a date (YYYY-MM-DD): {date!r}")
    if day < datetime.date.today().isoformat():
        raise ts.Stop(f"{day} is in the past")
    if ts.task(tid).get("recurring"):
        raise ts.Stop("that task recurs; a follow-up date would drop the recurrence")
    ts.hermes("todoist-ops.py", "move", tid, "waiting", "--via", "claude")
    ts.hermes("todoist-ops.py", "due", tid, day, "--via", "claude")
    forget(tid)
    return f"waiting until {day}"


CONTEXTS = ("home", "errands", "phone", "computer", "driving", "online")  # `waiting` is a state, with a date: its own command
MINUTES = ("10", "30", "60", "240")
AREAS = ("home", "work", "personal", "family", "financial")
CHANGES = ("priority", "minutes", "context", "area", "project", "due", "topic", "agent")
# labels that say where a task came from or what state it is in: no topic, so not to change as one (they decide what an agent may have)
NOT_TOPIC = re.compile(r"(agent|via|filed)(-.*)?|gmail|calendar|capture|question|health|needs-triage|backlog|moved-to-backlog|dropped|doing|waiting|pin|important", re.I)


def by_owner(via):
    """Typed at a keyboard or clicked in the tab, and no Claude session: as `gi` tells it (adapters/person.py)."""
    return not typist.inside() and (sys.stdin.isatty() or via == "screen")


def set_one(tid, what, value, via=None):
    """Change one thing about a task from its card. Known things and known values only."""
    def known(values):
        if value not in values:
            raise ts.Stop(f"{what} can't be {value!r}: it is one of {', '.join(values) or 'nothing yet'}")

    def label(add, remove=()):
        ts.hermes("todoist-ops.py", "label", tid, *(x for l in add for x in ("--add", l)), *(x for l in remove if l not in add for x in ("--remove", l)), "--via", "claude")

    if what == "agent":
        if not by_owner(via):
            raise ts.Stop(f"only {ts.OWNER} gives a task to an agent: click it on the task's card, or type this in a terminal")
        names = ["agent", *(f"agent-{n}" for n in ts.agents())]
        known([*names, "none"])
    data = read_board()
    t = next((t for name, items in data["columns"].items() if name != "done" for t in items if t["id"] == tid), None)
    if not t:
        raise ts.Stop(f"no open task {tid} (closed, or a parent whose next step is listed instead)")
    projects = [p["value"] for p in data["facets"]["projects"]]
    if what == "priority":
        known(("1", "2", "3", "4"))
        ts.hermes("todoist-ops.py", "priority", tid, value, "--via", "claude")
    elif what == "minutes":
        known(MINUTES)
        label([f"m.{value}"], [f"m.{m}" for m in MINUTES])
    elif what == "context":
        known(CONTEXTS)
        label([value], CONTEXTS)
    elif what == "area":
        known(AREAS)
        if t.get("step"):
            raise ts.Stop("that is a step of a bigger task; moving it would take it out of that task")
        if t["area"] != value:
            ts.hermes("todoist-ops.py", "area", tid, value, "--via", "claude")
            if t["source"] == "backlog":  # and into that area's Backlog section
                ts.hermes("todoist-ops.py", "demote", tid, "--via", "claude")
    elif what == "project":
        known([*projects, "none"])
        # "none" takes off a label with no note too, or the task would stay under it
        label([] if value == "none" else [value], [*projects, *([t["under"]] if value == "none" and t.get("under") else [])])
    elif what == "due":
        if t.get("recurring"):
            raise ts.Stop("that task recurs; another date would drop the recurrence")
        if t["source"] == "backlog":
            raise ts.Stop("that task is in the backlog, where nothing has a date")
        if value != "none":
            try:
                value = datetime.date.fromisoformat(value).isoformat()
            except ValueError:
                raise ts.Stop(f"not a date (YYYY-MM-DD): {value!r}")
            if value < datetime.date.today().isoformat():
                raise ts.Stop(f"{value} is in the past")
        ts.hermes("todoist-ops.py", "due", tid, value, "--via", "claude")
    elif what == "topic":
        off, name = value.startswith("no:"), value.removeprefix("no:")
        topics = [x for x in data["facets"]["topics"] if not NOT_TOPIC.fullmatch(x)]
        if name not in topics:
            raise ts.Stop(f"topic can't be {name!r}: it is one of {', '.join(topics) or 'nothing yet'}")
        label([] if off else [name], [name] if off else [])
    elif what == "agent":
        label([] if value == "none" else [value], names)
    return f"{what}: {value}"


def captured(ident, label):
    """A line just added from a project's page gets the project's label. Hermes sorts it afterwards and keeps what labels it has."""
    if not re.fullmatch(r"[A-Za-z0-9]+", ident):
        raise ts.Stop(f"not a task id: {ident!r}")
    if label not in {p["label"] for p in ts.project_notes()}:
        raise ts.Stop(f"no project has the label {label!r}")
    ts.hermes("todoist-ops.py", "label", ident, "--add", label, "--via", "claude")
    return f"added to {label}"


def request(tid, action):
    """A family request's buttons."""
    ts.hermes("todoist-ops.py", "request", tid, action, "--via", "claude")
    return {"do-it": "on your list, pinned", "not-now": "moved to the backlog",
            "done": "done", "cant": "closed; their list says you can't"}[action]
