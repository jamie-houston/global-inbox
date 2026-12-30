"""Views: a filter with a name. What is in it, by which fields, what each line shows and in which order. Each machine keeps its own list,
`views.json` beside its settings. What fits one, its order and its words are core/view.js, for the screens; here is what may be saved, and
the way between a view of tasks and a saved mix (core/mixes.py), which the worker and the task table go by. tests/test_views.mjs holds the
words here against those in view.js."""
import json
import re
import shlex

from core import areas, mixes
from core.record import clean

PLAIN = {"what": "", "project": "", "area": "", "status": "", "step": "", "due": "", "place": "", "minutes": 0, "show": "", "group": "project", "order": ""}
MORE = {"agent": None, "filters": []}  # of tasks only: the usual agent, and filters by any other field of a task, as a mix has them
ASKS = ("plan", "question", "try")
KINDS = {"": (*ASKS, "task"), "asks": ASKS, "work": ("topic", "session")}
WHATS = ("", "project", "topic", "asks", "plan", "question", "try", "task", "message", "result", "work")
STATUS = ("needs", "stopped", "works", "planned", "blocked", "idea", "tasks", "nothing", "done", "signed")
HAS = {"plan": ("needs",), "question": ("needs",), "try": ("needs",), "task": ("needs", "works", "blocked", "planned", "idea", "done"),
       "topic": ("needs", "stopped", "works", "blocked", "planned", "idea", "done", "signed"), "project": STATUS[:-1]}
STEPS = ("plan", "build", "review", "release", "check")
PLACES = ("home", "errands", "phone", "computer", "driving", "online")
AREAS = areas.FIVE
DUE = ("today", "week")
TASK_FIELDS = ("area", "topic", "priority", "minutes", "deadline", "agent")  # what the task table can also group and sort by
ACTIVE = "*active"  # a `project`: any whose note is active

# what the list is filled with the first time. From then on they are like any other
START = (("Waiting on me", {"status": "needs"}), ("Due today", {"due": "today"}), ("Plans to approve", {"status": "needs", "step": "plan"}),
         ("Ready to start", {"what": "topic", "status": "planned"}), ("Needs a plan", {"what": "topic", "status": "idea"}), ("In Progress", {"what": "topic", "status": "works", "show": "last"}))
# a starting one that was taken out (Done shows the same). Still as it started, it isn't shown, and stays in the file: an older
# version shows it again. One the person changed is theirs
RETIRED = (("What everything did", {"what": "topic", "show": "last", "group": "none", "order": "new"}),)


def may(what, status="", step=""):
    """What each field may be in a view of this kind, as `allowed` in view.js; the first is what it is when nobody said."""
    if what == "work":  # topics and sessions together: picked by project and area only
        return {"status": [""], "step": [""], "due": [""], "place": [""], "show": [""], "group": ["work"], "order": [""]}
    kinds = KINDS.get(what, (what,))
    states = [s for s in STATUS if any(s in HAS.get(k, ()) for k in kinds)]
    tasks = "task" in kinds and not step
    dated = tasks and status != "done"
    own = "task" == what
    return {"status": ["", *states], "step": ["", *STEPS] if {"topic", "plan"} & set(kinds) else [""],
            "due": ["", *DUE] if dated and status not in ("blocked", "idea") else [""], "place": ["", *PLACES] if tasks else [""],
            "show": ["", "last"] if {"topic", "project"} & set(kinds) or set(ASKS) & set(kinds) and "task" not in kinds else [""],
            "group": ["status", "none"] if what == "project" else ["project", *(["status"] if len(states) > 1 else []), *(["queue"] if what == "topic" else []), *(["date"] if dated else []), "none", *(TASK_FIELDS if own else ())],
            "order": ["", *([] if own else ["new", "old"]), *(["due"] if dated else []), *(("title", "project", "state", *TASK_FIELDS) if own else ())]}


def only_a_table_has(view):
    """What of it only the Mac's table of tasks can do, in words, or "": the phone would show more than was asked, or in another order."""
    by = {"group": ("project", "status", "queue", "date", "none"), "order": ("", "new", "old", "due")}
    return ", ".join([k for k in MORE if view[k]] + [f"{k}={view[k]}" for k, can in by.items() if view[k] not in can])


def one_of(words):
    return ", ".join(w or "(nothing)" for w in words)


def name_of(words):
    name = clean(words, 120).replace("\n", " ").strip()
    if not name:
        raise ValueError("it has no name")
    if field := re.match(r"[a-z]+=", name):
        raise ValueError(f"the name comes first, then the fields; no name begins like one, as “{field[0]}”")
    return name


def changed(view, words, known=AREAS):
    """The view with these fields changed: ["status=needs", "due="]. ValueError says what is wrong and which there are. What means nothing
    any more after the change is dropped, so nothing out of sight narrows a list. `known`: the areas there are."""
    said = {}
    for word in words:
        key, is_, value = word.partition("=")
        if not is_ or key not in PLAIN and key not in MORE:
            raise ValueError(f"there is no field “{key}”. There are: {', '.join([*PLAIN, *MORE])}, each as field=value")
        said[key] = value.strip()
    new = {**view, **{k: v or {**PLAIN, **MORE}[k] for k, v in said.items()}}
    if new["what"] not in WHATS:
        raise ValueError(f"“what” is one of: {one_of(WHATS)}")
    if said.get("area") and new["area"] not in known:
        raise ValueError(f"“area” is one of: {', '.join(known)}")
    new["project"] = new["project"].removeprefix("project:")
    for first in ("status", "step"):  # the others go by these two
        settle(new, said, first)
    for key in ("due", "place", "show", "group", "order"):
        settle(new, said, key)
    timed = {"task", *ASKS} & set(KINDS.get(new["what"], (new["what"],)))
    if said.get("minutes"):
        if not timed:
            raise ValueError("only tasks, questions, plans and things to try have “minutes”")
        if not re.fullmatch(r"[1-9]\d{0,3}", said["minutes"]):
            raise ValueError("“minutes” is a number: the most it may take")
        new["minutes"] = int(said["minutes"])
    if not timed:
        new["minutes"] = 0
    if said.get("filters"):
        try:
            new["filters"] = json.loads(said["filters"])
        except ValueError:
            raise ValueError('“filters” is a list like [["priority", 1]]')
    if new["what"] != "task":
        if said.get("agent") or said.get("filters"):
            raise ValueError("“agent” and “filters” are for a view of tasks: what=task")
        new.update(MORE)
    return whole(new)


def settle(view, said, key):
    can = may(view["what"], view["status"] if key != "status" else "", view["step"] if key not in ("status", "step") else "")[key]
    if view[key] in can:
        return
    if said.get(key):
        raise ValueError(f"“{key}” means nothing in this view" if len(can) < 2 else f"“{key}” is one of: {one_of(can)}")
    view[key] = can[0]


def whole(d):
    """A saved one in full, or ValueError. A word this version doesn't know is kept: the screen leaves out what means nothing to it."""
    if not isinstance(d, dict):
        raise ValueError("a view is a set of fields")
    v = {**PLAIN, **MORE, **d}
    if not all(isinstance(v[k], str) for k in PLAIN if k != "minutes") or type(v["minutes"]) is not int:
        raise ValueError("a field is a word, and “minutes” a number")
    as_mix({**v, "name": name_of(v.get("name") or "")})  # the filters and the agent, checked as a mix has them
    return {"name": name_of(v["name"]), **{k: v[k] for k in (*PLAIN, *MORE)}}


# --- a view of tasks and a saved mix: one thing in two forms ---

GROUPS, ORDERS = {"status": "state", "date": "due"}, {"": "rank"}


def as_mix(view):
    """A date that moves and where a task stands are filters too: ["due", "today"], ["status", "needs"]."""
    whose = {"kind": "project", "value": f"project:{view['project']}"} if view["project"] else {"kind": "area", "value": view["area"]} if view["area"] else {"kind": "all", "value": ""}
    status = [["state", "done"]] if view["status"] == "done" else [["status", view["status"]]] if view["status"] else []
    more = [[k, view[f]] for k, f in (("context", "place"), ("minutes", "minutes"), ("due", "due")) if view[f]]
    return mixes.checked({"what": "tasks" if view["what"] == "task" else "needs", "whose": whose, "filters": [*view["filters"], *more, *status],
                          "by": GROUPS.get(view["group"], view["group"]), "sort": ORDERS.get(view["order"], view["order"]), "agent": view["agent"]}, view["name"])


def from_mix(mix):
    back = lambda words, w: next((k for k, v in words.items() if v == w), w)
    whose, view, rest = mix["whose"], {}, []
    for key, value in mix["filters"]:
        field = {"context": "place", "minutes": "minutes", "due": "due", "status": "status"}.get(key)
        fits = {"place": value in PLACES, "minutes": type(value) is int and value > 0, "due": value in DUE, "status": value in HAS["task"]}.get(field)
        if (key, value) == ("state", "done"):
            field, fits = "status", True
        if fits and field not in view:
            view[field] = value
        else:
            rest.append([key, value])
    if whose["kind"] != "all":
        view[whose["kind"]] = whose["value"].removeprefix("project:")
    return whole({"name": mix["name"], "what": "task" if mix["what"] == "tasks" else "asks", **view, "filters": rest, "agent": mix["agent"],
                  "group": back(GROUPS, mix["by"]) if mix["what"] == "tasks" else "project", "order": back(ORDERS, mix["sort"]) if mix["what"] == "tasks" else ""})


# --- the list ---

def first(old):
    """What a new list starts with: the starting ones, then the saved mixes there were."""
    out = [whole({"name": name, **fields}) for name, fields in START]
    for v in map(from_mix, old):
        name, n = v["name"], 2
        while any(o["name"] == v["name"] for o in out):
            v["name"], n = f"{name} {n}", n + 1
        out.append(v)
    return out


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            there = json.load(f)
        if not isinstance(there, list):
            raise ValueError("it is not a list")
        return [whole(d) for d in there]
    except (OSError, ValueError) as e:
        raise ValueError(f"{path} doesn't read: {e}")


write = mixes.write


def shown(there):
    """The list without the starting ones that were taken out."""
    gone = [whole({"name": name, **fields}) for name, fields in RETIRED]
    return [v for v in there if v not in gone]


def fields(view):
    """What sets it apart from a plain one, as it is typed."""
    plain = {**PLAIN, "group": may(view["what"])["group"][0], **MORE}
    return [f"{k}={json.dumps(view[k], ensure_ascii=False) if k == 'filters' else view[k]}" for k in plain if view[k] != plain[k]]


def undo(was, made, at, to):
    """The command that makes a changed one what it was, in its old place; "" if nothing changed."""
    plain = {**PLAIN, **MORE}
    off = [f"{k}={'' if was[k] == plain[k] else json.dumps(was[k], ensure_ascii=False) if k == 'filters' else was[k]}" for k in plain if was[k] != made[k]]
    how = [*([f"--rename={was['name']}"] if was["name"] != made["name"] else []), *([f"--place={at}"] if at != to else [])]
    return shlex.join(["gi", "view", *how, "--", made["name"], *off]) if off or how else ""


def typed(view, place=None):
    """The command that makes it again."""
    at = [] if place is None else ["--place", str(place)]
    args = [*at, "--", view["name"]] if view["name"].startswith("-") else [view["name"]]
    return shlex.join(["gi", "view", *args, *fields(view), *([] if view["name"].startswith("-") else at)])
