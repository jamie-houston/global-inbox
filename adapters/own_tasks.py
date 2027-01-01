"""Overview's task list on a computer without a server, from the source `local`: `"tasks": "local"` in settings.json. It gives the board in the shape that the server's script
gives it (shapes/task-session-board.json) and takes the same changes, so `task-session` and the screens don't know the difference. What `local` can't do is refused here,
and has no button (`task` in core/buttons.py). Nothing is kept here: every reading and every change is asked of the source."""
import datetime
import json
import os
import re

from adapters import person
from core import settings, sources

NAME = "local"
COLUMNS = {"later": "backlog", "open": "todo", "doing": "doing", "waiting": "waiting"}
STATE = {"todo": "open", "doing": "doing", "waiting": "waiting"}
PLACES = ("home", "errands", "phone", "computer", "driving", "online")
DONE_DAYS, SOON_DAYS = 7, 2
FILTERS = ("area", "project", "topic", "context")
MAY_NOT = "nothing was changed: you change your own tasks in Overview or in a terminal of your own. A Claude session may only finish one, where `sessions` in the settings allows it"
NOT_SHOWN = "your own tasks aren't shown to another agent"


class No(Exception):
    """Why there is no list, or no change, to be said as it is."""


def wanted():
    """Do the settings ask for it on a computer that may have it? With a server or a `store` they are as if they didn't: that one has its list already."""
    return settings.alone() and settings.tasks() is not None


def refused():
    """Why the setting isn't followed, or None. None too without it."""
    if settings.tasks() is None:
        return None
    if not settings.alone():
        return f"`tasks` in {settings.file()} isn't followed: it is only for a computer without a server and without a `store`, as those bring their own list"
    if settings.tasks() != NAME:
        return f"`tasks` in {settings.file()} can only be \"{NAME}\""
    found, wrong = sources.configured()
    source = next((s for s in found if s.name == NAME), None)
    if not source:
        return "; ".join(w for w in wrong if w.startswith(f"source {NAME}:")) or f"`tasks` in {settings.file()} is \"{NAME}\", but there is no `{NAME}` under `sources`: the top of sources/local has the line for it"
    if source.level == "private" or source.level == "personal" and not source.keep:
        return f"Overview keeps the last task list it read in a file, and shows it to your sessions. So `{NAME}` under `sources` in {settings.file()} needs \"level\": \"personal\" and \"keep\": true"
    return None


def other_agent():
    return person.place() == "agent" and any(os.environ.get(k) for k in person.OTHERS)


def may_keep(tasks):
    """May whoever runs this have the last board from `task-session`'s file? One of this list only as the list itself would be given, one of a server never as if it were this list."""
    return bool(tasks.get("own")) == wanted() and not (wanted() and (other_agent() or refused()))


def forgotten(path):
    """A task was forgotten, so the last board goes from that file: it has the words. The next look makes it again."""
    try:
        with open(path) as f:
            kept = json.load(f)
        if not (kept.get("tasks") or {}).get("own"):
            return
    except (OSError, ValueError, AttributeError):
        return
    new = f"{path}.{os.getpid()}.tmp"
    with open(new, "w", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        json.dump({**kept, "tasks": None}, f)
    os.replace(new, path)


def source_now():
    why = refused()
    if why:
        raise No(why)
    source = next(s for s in sources.configured()[0] if s.name == NAME)
    try:
        says = sources.about(source)
    except sources.Failed as e:
        raise No(f"{NAME}: {e}") from None
    if says["level"] == "private" or says["level"] == "personal" and not source.keep:
        raise No(f"{NAME} says of itself that it is stricter than Overview's list may be")
    return source, says


def may_change(what, private):
    """Raises No unless whoever runs this may: the person all of it, a session only what `sessions` allows. `private()`: does the session count as private?"""
    place = person.place()
    if place == "screen":
        return
    source, _ = source_now()
    if place != "session" or what not in source.sessions or private():
        raise No(MAY_NOT)


def ref_of(tid):
    return f"{NAME}:{tid.removeprefix('t')}"


def key_of(ref):
    return "t" + ref.split(":", 1)[1]


def words(item, source):
    """All of an item. Asked as for a copy in a file, as Overview keeps the board in one, and that is stricter than a session or the screen."""
    got = item.out("copy", keep=source.keep)
    if not got or "state" not in got:  # left out it would count as closed
        raise No(f"a task of {NAME} is stricter than Overview's list may be")
    return got


# --- the board

def ms(moment):
    return int(datetime.datetime.fromisoformat(re.sub(r"\.\d+", "", moment).replace("Z", "+00:00")).timestamp() * 1000)


def moment(until):
    return datetime.datetime.fromtimestamp(until / 1000, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def row(item, projects, now_ms):
    """A task as the board has it. `projects`: {label: its note}."""
    label, state, text = item.get("project"), item["state"], item.get("text") or ""
    note, later = projects.get(label), state == "later"
    marks = [*([label] if label else []), *([state] if state == "doing" else [])]
    until = ms(item["until"]) if item.get("until") else 0
    return {"id": key_of(item["ref"]), "source": "backlog" if later else "todoist", "title": item["title"], "context": "waiting" if state == "waiting" else item.get("place"),
            "minutes": item.get("minutes"), "priority": item["priority"] if item.get("priority") in (1, 2, 3, 4) else 4, "due": None if later else item.get("due"), "target": None,
            "deadline": item.get("deadline"), "pinned": False, "important": False, "step": False, "status": "active", "area": item.get("area") or (note or {}).get("area") or "inbox",
            "note": note["name"] if later and note else None, "project": label if later else None, "topics": [] if later else marks, "description": text, "labels": marks,
            "fields": {name.lower(): value for name, value in re.findall(r"(?m)^([A-Z][A-Za-z ]{0,30}): (.+?)\s*$", text)}, "recurring": False,
            "folder": note["folder"] if note else None, "under": label, "asleep": until if until > now_ms else None}


def done_row(item):
    label = item.get("project")
    return {"id": key_of(item["ref"]), "source": "todoist", "title": item["title"], "context": item.get("place"), "minutes": None, "priority": item["priority"] if item.get("priority") in (1, 2, 3, 4) else 4,
            "due": None, "note": None, "project": None, "area": item.get("area") or "inbox", "topics": [label] if label else [], "done": item["changed"]}


def rank(t, today):
    """The order of the server's list, less what there is only there: a deadline that presses, what is due, what is due soon, another deadline, the rest."""
    due, deadline, ahead = t["due"], t["deadline"], lambda days: str(datetime.date.fromisoformat(today) + datetime.timedelta(days))
    if deadline and deadline <= ahead(1):
        slot = 2
    elif due and due <= today:
        slot = 4 if t["context"] == "waiting" else 3
    elif due and due <= ahead(SOON_DAYS) and not deadline:
        slot = 5
    elif deadline:
        slot = 6
    else:
        slot, due = 8, None
    return slot, deadline or due or "9999", t["priority"], t["source"] == "backlog", t["title"].lower()


def fits(t, asked):
    return all({"area": t["area"] == v, "context": t["context"] == v, "project": v in (t.get("under"), t["project"], *t["topics"]), "topic": v in t["topics"]}[k] for k, v in asked.items())


def board(args, notes):
    """`notes`: the project notes as `task-session` reads them."""
    if other_agent():
        raise No(NOT_SHOWN)
    asked = {k: args[args.index(f"--{k}") + 1] for k in FILTERS if f"--{k}" in args}
    source, says = source_now()
    try:
        found, whole = sources.listed(source, says["level"])
        if not whole:  # a task that is missing counts as closed
            raise No(f"{NAME}: not all of the list came")
        found = sources.read(source, says["level"], [i.ref for i in found]) if found else []
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(DONE_DAYS)
        ended = sources.finished(source, says["level"], since.strftime("%Y-%m-%dT%H:%M:%SZ")) if says.get("finished") is True else []
    except sources.Failed as e:
        raise No(f"{NAME}: {e}") from None
    projects = {p["label"] or p["name"]: p for p in notes}
    today, now_ms = str(datetime.date.today()), datetime.datetime.now().timestamp() * 1000
    rows = [(COLUMNS[i.state], row(words(i, source), projects, now_ms)) for i in found if i.state in COLUMNS]  # one that was finished since the list came is in no column until the next look
    rows.sort(key=lambda r: rank(r[1], today))
    rows = [(column, {**t, "n": n}) for n, (column, t) in enumerate(rows)]
    columns = lambda asked: {name: [t for column, t in rows if column == name and fits(t, asked)] for name in COLUMNS.values()}
    done = sorted((done_row(words(i, source)) for i in ended), key=lambda t: t["done"], reverse=True)
    tasks, live = [t for _, t in rows], {label: p for label, p in projects.items() if p["status"] in ("active", "warm")}
    there = lambda key: {t[key] for t in tasks} - {None, "waiting"}
    return {"columns": {**columns(asked), "done": [t for t in done if fits(t, asked)]},
            "facets": {"areas": sorted(there("area")), "projects": sorted(({"value": l, "label": p["name"]} for l, p in live.items()), key=lambda p: p["label"].lower()),
                       "topics": [], "contexts": [*(p for p in PLACES if p in there("context")), *sorted(there("context") - set(PLACES))]},
            "today": today, "notes": {label: p["status"] in ("active", "warm") for label, p in projects.items()}, "areas": {l: p["area"] for l, p in projects.items() if p["area"]},
            "put_off": {t["id"]: t["asleep"] for t in tasks if t["asleep"]}, **({"all": columns({})} if "--all" in args else {})}


# --- changes, in the words that `task-session` has for the server's script

def changed(source, says, tid, what, value=None):
    outcome, why, item, _ = sources.change(source, says, ref_of(tid), what, value)
    if outcome in ("done", "unsure"):
        sources.after(source, ref_of(tid))
    if outcome == "unsure":
        raise No(f"it isn't known whether that was done ({why}). Look at the task before you try again")
    if outcome != "done":
        raise No(f"nothing was changed: {why or outcome}")
    return item


def labelled(args, had, projects):
    """What `label --add … --remove …` comes to here: a time, a place or a project. A label of any other kind there isn't."""
    kinds = lambda l: ("minutes", int(l[2:])) if re.fullmatch(r"m\.\d+", l) else ("place", l) if l in PLACES else ("project", l)
    add, remove = ([kinds(args[n + 1]) for n, a in enumerate(args) if a == flag] for flag in ("--add", "--remove"))
    if any(k == "project" and v not in projects for k, v in add):
        raise No("nothing was changed: your own tasks have no labels, only a project, a place and a time")
    return {**{k: None for k, v in remove if had.get(k) == v}, **dict(add)}


def answer(script, args, notes):
    """What the server's script would print, for this list. No for what it can't do."""
    if args == ("--looked",):
        return ""
    if script == "what-now.py" and args[:1] == ("board",):
        return json.dumps(board(args, notes()))
    args = args[:-2] if args[-2:] == ("--via", "claude") else args
    source, says = source_now()
    if script == "what-now.py" and args[:1] == ("done",):
        for tid in args[1:]:
            changed(source, says, tid, "done")
        return ""
    if script != "todoist-ops.py":
        raise No("your own tasks can't do that")
    do, *rest = args
    if do == "snoozes":
        for key, until, *_ in json.loads(rest[0]):
            changed(source, says, key, "change", {"until": moment(until) if until else None})
        now = datetime.datetime.now().timestamp() * 1000
        try:
            asleep = {key_of(t["ref"]): ms(t["until"]) for t in (words(i, source) for i in sources.listed(source, says["level"])[0]) if t.get("until")}
        except sources.Failed as e:
            raise No(f"{NAME}: {e}") from None
        return json.dumps({"list": {k: v for k, v in asleep.items() if v > now}})
    tid, *rest = rest
    if do == "label":
        try:
            had = words(sources.read(source, says["level"], [ref_of(tid)], text=False)[0], source)
        except sources.Failed as e:
            raise No(f"{NAME}: {e}") from None
        value = labelled(rest, had, {p["label"] or p["name"] for p in notes()})
    else:
        value = {"move": lambda: {"state": STATE[rest[0]]}, "back": lambda: {"state": "open"}, "demote": lambda: {"state": "later", "due": None},
                 "due": lambda: {"due": None if rest[0] == "none" else rest[0]}, "priority": lambda: {"priority": int(rest[0])}, "area": lambda: {"area": rest[0]}}.get(do, dict)()
        if not value:
            raise No("your own tasks can't do that")
    if value:  # else it was so already
        changed(source, says, tid, "change", value)
    return ""
