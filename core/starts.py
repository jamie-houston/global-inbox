"""Start where there is no front desk: which of the topics that wait for their turn may begin now, and why each other one may not. Nothing is read or
started here. A `topic` line with `do: start` says one thing by `is`: waits (it was pressed, and begins by itself), begun (a session was started;
`on`: its id, where that is known; `plan`: it makes a plan), failed (`why`; nobody tries again by itself) and off (not any more)."""
from core import topics

MOST = 2  # sessions at work at once, unless the setting `at_once` says another number
NO_LIMIT = 9  # with this number only the rule on code is left
OPENING = 5 * 60  # seconds a start holds its place while no session of it has shown: an agent that picks its own id is only known once it speaks


def next_kind(t):
    """The kind of session that does a topic's next step; one with no steps gets one that plans."""
    step = next((s for s in t["steps"] if not s["done"]), None)
    return ("plan" if not t["steps"] or step and not step["n"] else "task" if not step else
            {"review": "review", "release": "deploy", "check": "task"}.get(topics.closing_of(step), "impl"))


def waits(t):
    """The press that waits for its turn, or None: a session that began on the topic since has ended it, or the topic is finished since."""
    return t["start"] if t["start"] and t["start"].get("is") == "waits" and max(t["begun"], t["finished"] or 0) <= t["start"]["at"] else None


def opening(t, now):
    """Was a session started that hasn't shown itself yet?"""
    s = t["start"]
    return bool(s and s.get("is") == "begun" and t["begun"] < s["at"] and now - s["at"] < OPENING)


def plans(t, e):
    """Does this session make a plan? One that goes on to a chunk after the yes changes code like any other."""
    step = next((s for s in t["steps"] if s["id"] == e.get("step")), None)
    return e.get("role") == "plan" and not (step and step["n"])


def holding(t, now):
    """What keeps others from this topic's code: "" (it is at work), or the sentence that says what it waits for. None: nothing does."""
    newest = {m["by"]: m for m in t["reports"]}
    asking = {c.get("by") for c in t.get("cards", ())}
    found = None
    for e in t["sessions"]:
        if e["state"] not in topics.ALIVE or e.get("role") in topics.DESKS or plans(t, e):
            continue
        said = newest.get(e["sid"])
        said = said if said and said["at"] >= topics.since(e) else None
        if e["state"] == "works":
            return ""
        if said and not topics.leaves(said):
            continue  # it is finished, and only not closed yet
        found = found or (". That one waits for your answer" if e["state"] == "waits" or e["sid"] in asking else ". That one stopped with something left" if said else "")
    if found is None and t.get("note") and t["note"].get("role") != "plan":
        return ". That one waits for Go on"
    return "" if found is None and opening(t, now) and not t["start"].get("plan") else found


def on_code(t, kept, code, now, called):
    """Why this topic can't change its code now, in words, or None. `code`: {project: the real path of its code}."""
    mine = code.get(t["project"])
    for other in kept if mine else ():
        held = holding(other, now) if other is not t and code.get(other["project"]) == mine else None
        if held is not None:
            return f"after {called(other)}: both change {mine.rstrip('/').rsplit('/', 1)[-1]}{held}"
    return None


def turns(kept, code, most, met, now, called, adding=None):
    """{topic id: why it can't begin yet, in words, or None: it may begin now} of all that wait, the one pressed first first. One that can't go holds up
    nobody behind it. `kept`: the topics of `topics.work`; `met(wait)`: has what that wait names happened? `called(topic)`: what it may be called.
    `adding`: the id of one being pressed just now."""
    kept, by_id = list(kept), {t["id"]: t for t in kept}
    line = sorted((t for t in kept if waits(t)), key=lambda t: t["start"]["at"]) + [t for t in kept if t["id"] == adding and not waits(t)]
    at_work = sum(opening(t, now) or sum(e["state"] == "works" and e.get("role") not in topics.DESKS for e in t["sessions"]) for t in kept)
    out, taken = {}, {}  # `taken`: the code of those that begin now, by who takes it

    def why(t):
        if any(e["state"] in topics.ALIVE for e in t["sessions"]):
            return "when its session has closed"
        b = t["blocked"]
        other = by_id.get(b.get("on")) if b and topics.holds(t, now, met) else None
        if other:
            step = next((s for s in other["steps"] if s["id"] == b.get("step")), None)
            return f"after {called(other)}" + (f", {topics.step_said(step)}" if step else "")
        if next_kind(t) != "plan":
            held, mine = on_code(t, kept, code, now, called), code.get(t["project"])
            if held or mine in taken:
                return held or f"after {called(taken[mine])}: both change {mine.rstrip('/').rsplit('/', 1)[-1]}"
        working = at_work + sum(w is None for w in out.values())
        return f"when there is room: {working} work{'s' if working == 1 else ''} now" if most < NO_LIMIT and working >= most else None

    for t in line:
        out[t["id"]] = why(t)
        if out[t["id"]] is None and next_kind(t) != "plan" and code.get(t["project"]):
            taken[code[t["project"]]] = t
    return out
