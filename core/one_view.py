"""The left side of Projects: a line for each project, where it stands, and what has no project by its area.
The Mac's screen draws these, and the phone is meant to take the same ones. Nothing here reads anything: it is all handed in."""
import datetime

from core import topics

# where a line stands, in the order they show: a topic's states, then "Only tasks" and "Nothing open" before the finished ones
ORDER = [*(s for s in topics.STANDS if s != "done"), "tasks", "nothing", "done"]
AREAS = ("home", "work", "personal", "family", "financial", "inbox")


def _count(n, what):
    return f"{n} {what}{'' if n == 1 else 's'}"


def _name(label, notes):
    """A project note's label as it is; a label with no note in words ("Credit cards")."""
    words = label.replace("-", " ")
    return label if label in notes else words[:1].upper() + words[1:]


def due(task, today):
    """Due by today, or a deadline by tomorrow: a real deadline counts whatever the start-by. `today`: "YYYY-MM-DD"."""
    tomorrow = (datetime.date.fromisoformat(today) + datetime.timedelta(days=1)).isoformat()
    return bool(task.get("due")) and task["due"] <= today or bool(task.get("deadline")) and task["deadline"] <= tomorrow


def for_you(task, today):
    """Does an open task need the person: due, a subtask, or a family request nobody has answered. The caller says which columns and which are asleep."""
    return due(task, today) or bool(task.get("step")) or bool(task.get("request"))


PLACES = ("home", "errands", "phone", "computer", "driving", "online")  # where a task can be done, as `task-session` has them
REQUEST = ("do-it", "not-now", "done", "cant")  # a family request has these and no others


def buttons(task, now):
    """What may be done to an open task from the phone: the fixed list of words, those that fit this one. The Mac offers the same, and
    what it refuses isn't here. `now`: seconds."""
    if task.get("request"):
        return list(REQUEST)
    state, repeats = task["state"], task.get("recurring")
    asleep = (task.get("asleep") or 0) > now * 1000
    out = ["done", "off" if state == "doing" else "doing"]
    if state in ("todo", "doing") and not asleep:  # the others are never under "Needs me"
        out.append("snooze")
    if not repeats:  # another date would drop the recurrence
        out.append("wait")
    # the backlog has no dates, so a task with one would lose it; a sub-task would leave its parent
    if state not in ("backlog", "doing") and not (repeats or task.get("due") or task.get("step")) and task.get("area") != "inbox":
        out.append("backlog")
    if not repeats and state != "backlog":
        out.append("due")
    return [*out, "context"]


def lines(projects, tasks, needs, notes=frozenset(), live=frozenset(), off=()):
    """`projects`: `core.topics.glance`'s. `tasks`: the open ones, {id, under, area}. `needs`: {project, task, id} for each card that needs
    the person, one line each. `notes`: the labels of the project notes. `live`: those of the active or warm ones: each has a line, also with
    nothing. `off`: {project, task} for each card that is put off, one each. -> [{project, area, state, needs, tasks, rest, name, first, side,
    ids}]: the projects, then what has none, by area. Every task and every card is counted on one line only. `rest` is where the line stands
    once no card of it needs the person: a screen that shows fewer or more cards than these (a filter, gi's own questions) goes by it."""
    found, here = {}, {t["id"]: t for t in tasks}

    def line(project, area=None):
        return found.setdefault((project, area), {"project": project, "area": area, "needs": 0, "tasks": 0, "topics": [], "shown": False,
                                                   "sessions": 0, "off": 0, "ids": []})

    def line_of(card):
        """The line of the project a card names, else of its task's."""
        t = here.get(card.get("task"))
        project = card.get("project") or (t and t["under"])
        return line(project, None if project or not t else t["area"])

    for p in projects:
        it = line(p["project"])
        it["topics"], it["shown"], it["sessions"] = p["topics"], bool(p["topics"] or p["sessions"] or p["cards"]), len(p["sessions"])
    for t in tasks:
        line(t["under"], None if t["under"] else t["area"])["tasks"] += 1
    for label in sorted(live):
        line(label)["shown"] = True
    for n in needs:
        it = line_of(n)
        it["needs"] += 1
        if n.get("id"):
            it["ids"].append(n["id"])
    for c in off:
        line_of(c)["off"] += 1

    out = []
    for it in found.values():
        all_, sessions, put_off = it.pop("topics"), it.pop("sessions"), it.pop("off")
        going = [t for t in all_ if t["state"] != "done"]
        most = min(going, key=lambda t: ORDER.index(t["state"]), default=None)
        it["rest"] = most["state"] if most else "tasks" if it["tasks"] else "nothing" if it["project"] in live and not all_ else "done"
        it["state"] = "needs" if it["needs"] else it["rest"]
        it["first"] = most.get("title", "") if most else ""
        it["name"] = (_name(it["project"], notes) if it["project"] else it["area"].capitalize() if it["area"] else "No project")
        it["side"] = (f"{sum(t['state'] == 'done' for t in all_)} of {len(all_)} done" if all_
                      else _count(it["tasks"], "task") if it["tasks"] else f"{put_off} put off" if put_off and not it["needs"]
                      else _count(sessions, "session") if sessions else "")
        if it.pop("shown") or it["needs"] or it["tasks"]:
            out.append(it)
    # within a state the projects stay as `glance` had them, and one it didn't have comes after, by name
    place = {p["project"]: n for n, p in enumerate(projects)}
    out.sort(key=lambda it: (0, ORDER.index(it["state"]), place.get(it["project"], len(place)), it["project"].lower()) if it["project"]
             else (1, AREAS.index(it["area"]) if it["area"] in AREAS else len(AREAS), 0, ""))
    return out
