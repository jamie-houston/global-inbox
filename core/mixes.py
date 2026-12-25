"""Saved mixes (views of tasks on screen): a name for what to show, whose, the filters, the order and the usual agent. One that shows tasks can be worked: `holds` says
which tasks are in it, by the same rules as the screen that draws it (screens/task-list/lib.js; tests/test_list.mjs compares the two)."""
import datetime
import json
import os

from core import one_view
from core.record import clean

WHATS = ("needs", "tasks")
LESS = ("minutes", "due", "deadline")  # filtered as "N or less": every other one as "is"
STATE = {"doing": "works", "waiting": "blocked", "todo": "planned", "backlog": "idea", "done": "done"}  # a task's column as a view's `status`
ANY = "*"  # a filter's value for "has one, whichever it is"


def checked(d, name):
    """A mix in full, or ValueError with what is wrong."""
    text = lambda v: isinstance(v, str) and 0 < len(v) <= 200
    name = clean(name, 120).replace("\n", " ")
    d = {**{"what": "tasks", "whose": {"kind": "all", "value": ""}, "filters": [], "by": "state", "sort": "rank", "agent": None}, **(d if isinstance(d, dict) else {"what": None})}
    if d["what"] == "questions":  # the word is gone from the screen: one saved on it is shown under Needs you
        d["what"] = "needs"
    whose, filters = d["whose"], d["filters"]
    if not name:
        raise ValueError("it has no name")
    if d["what"] not in WHATS:
        raise ValueError(f'"what" is one of {", ".join(WHATS)}')
    if not isinstance(whose, dict) or not (whose.get("kind") == "all" or whose.get("kind") in ("area", "project") and text(whose.get("value"))):
        raise ValueError('"whose" is {"kind": "all"}, or an area or a project with its "value"')
    if not isinstance(filters, list) or not all(isinstance(f, list) and len(f) == 2 and text(f[0]) and (text(f[1]) or type(f[1]) is int) for f in filters):
        raise ValueError('"filters" is a list of ["what it has", value]')
    if not text(d["by"]) or not text(d["sort"]) or not (d["agent"] is None or text(d["agent"])):
        raise ValueError('"by", "sort" and "agent" are words')
    whose = {"kind": whose["kind"], "value": whose["value"] if whose["kind"] != "all" else ""}
    return {"name": name, "what": d["what"], "whose": whose, "filters": filters, "by": d["by"], "sort": d["sort"], "agent": d["agent"]}


def read(path):
    """All of them, in order. ValueError if the file doesn't read."""
    try:
        with open(path, encoding="utf-8") as f:
            return [checked(d, d["name"]) for d in json.load(f)]
    except FileNotFoundError:
        return []
    except (ValueError, TypeError, KeyError) as e:
        raise ValueError(f"{path} doesn't read: {e}")


def write(path, mixes):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(f"{path}.new", "w", encoding="utf-8") as f:
        json.dump(mixes, f, indent=1, ensure_ascii=False)
    os.replace(f"{path}.new", path)


def same(a, b):
    return str(a).strip().lower() == str(b).strip().lower()


def is_due(has, span):
    """`due` "today" or "week" of a view: core/one_view.py's rule, or the same with the six days after today. Only what is to do or in progress is due."""
    if has.get("state") not in ("todo", "doing"):
        return False
    today = datetime.date.today()
    if span == "today":
        return one_view.due(has, today.isoformat())
    last = (today + datetime.timedelta(days=6)).isoformat()
    return any(has.get(k) and has[k][:10] <= last for k in ("due", "deadline"))


def holds(mix, task):
    """Is this task of the queue in the mix? By what the list it came from last said of it (`has`). That doesn't say if it is put off, or a
    subtask or request that needs the person: an agent gets neither of the last two."""
    seen, whose = task["seen"], mix["whose"]
    has = (seen.get("has") or {}) if seen else {"project": task["attrs"]["project"]}
    if whose["kind"] == "area" and not same(has.get("area") or "", whose["value"]):
        return False
    if whose["kind"] == "project" and not same(has.get("project") or "", whose["value"].removeprefix("project:")):
        return False
    if not seen:  # added with `gi add`: it has nothing to filter by, but it is an agent's
        return all(f == ["agent", ANY] for f in mix["filters"])

    def hit(key, value):
        if key == "due" and value in ("today", "week"):
            return is_due(has, value)
        if key == "status":
            return STATE.get(has.get("state")) == value
        got = has.get(key)
        got = [v for v in (got if isinstance(got, list) else [got]) if v is not None]
        if value == ANY:
            return bool(got)
        if key in LESS:
            return any(type(v) is type(value) and v <= value for v in got)
        return any(str(v) == str(value) for v in got)

    return bool(has) and all(hit(*f) for f in mix["filters"])
