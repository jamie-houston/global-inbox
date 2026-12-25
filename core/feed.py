"""The phone's page, on the hub: what it shows of another machine's record, and what is pressed there.
It reads the hub's copy with `core/cards.py` and `core/said.py`, the same as that machine does. A copy has of a line only what `core/road.py`
let go, so nothing here decides what is private. A press is one line in the hub's own record; the other machine says `taken` or not."""
import datetime
import re
import secrets
import time

from core import cards, guest, one_view, road, said, topics, unsaved
from core.record import clean

WEEK = 7 * 86400  # finished work and messages older than this aren't shown
DAY = 86400  # how long an answer that was taken, or wasn't used, stays on the page
NO = re.compile(r"(?i)(change|no)\b")  # an answer to a plan that isn't a yes, as `task-session` reads it


def iso(at):
    return datetime.datetime.fromtimestamp(at).astimezone().isoformat(timespec="seconds")


def lines(copy):
    skipped = {i for i, _ in copy.state().skipped}
    return [e for i, e in enumerate(copy.events) if i not in skipped]


def of(events, *kinds):
    return [e for e in events if e.get("ev") in kinds]


def asked(events):
    return cards.fold(of(events, *cards.KINDS))


def with_visits(own, copy, events):
    """`asked`, and the answers of a visit (`core/guest.py`) that the other machine hasn't made its own card of yet: they are here first."""
    return {**asked(events), **guest.theirs(own, events, copy.machine)}


def named(book, ident):
    """The card of this id. One that began here as a visit has another id since the other machine took it in; a press may still carry the first."""
    return book.get(ident) or next((c for c in book.values() if c.get("heard") == ident), None)


def pressed(own):
    return [e for e in own if e.get("ev") == "press"]


def first_line(text):
    return next((line.strip(" #*") for line in text.splitlines() if line.strip(" #*")), "")[:160]


def card_row(c, machine, thread, now):
    """`thread`: what was said about it, `core/said.py`'s."""
    machine = c.get("on") or machine
    if c.get("private"):
        return {"id": c["id"], "rec": True, "private": True, "machine": machine, "at": iso(c["at"]), "until": c["until"]}
    return {"id": c["id"], "rec": True, "private": False, "machine": machine, "at": iso(c["at"]), "until": c["until"],
            "kind": c.get("ask") or "write", "title": c.get("title"), "text": c.get("text", ""), "choices": c.get("choices") or [],
            "recommended": c.get("recommended"), "summary": c.get("summary") or [], "project": c.get("project"), "plan": bool(c.get("plan")), **({"heard": c["heard"]} if c.get("heard") else {}),
            "thread": [{"you": m["kind"] == "discuss", "text": m.get("text", ""), "at": iso(m["at"])} for m in thread],
            # the person spoke last, within a day: a session has it, so it isn't in the number (as `task-session cards` has it)
            "waiting": bool(thread) and thread[-1]["kind"] == "discuss" and thread[-1]["at"] > now - DAY}


def projects(events, shown, answered, now, looked=()):
    """The projects with their topics, from the newest `view` line of each, in the order `core/topics.py` gives every screen.
    `shown`: the card rows of the page, by id. `answered`: the cards it has an answer for that the machine hasn't taken. `looked`: the
    `seen` presses it hasn't taken."""
    newest = {e["of"]: e.get("what") for e in of(events, "view")}
    out = {}
    project = lambda label: out.setdefault(label, {"project": label, "queue": False, "topics": [], "cards": [], "sessions": []})
    notes, opened = {}, {p["card"]: p["text"] for p in looked}
    for ident, w in newest.items():
        if w and w["kind"] == "note":
            notes.setdefault(w["topic"], []).append({"id": ident, "name": w["name"]})
    for ident, w in newest.items():
        if not w or w["kind"] == "note":  # it is gone, or it hangs on its topic
            continue
        if w["kind"] == "project":
            p = project(w["project"])
            p["queue"], p["sessions"] = w["queue"], w["sessions"]
            p["cards"] = [{"id": i, "text": c.get("title") or first_line(c.get("text", ""))} for i in w["cards"] for c in [shown.get(i)] if c]
            continue
        if w.get("private"):
            label, w = "Private", {**w, "title": "A private topic", "line": "", "since": None, "steps": [], "cards": [], "sessions": []}
        else:
            label = w["project"]
        # it waits for the machine if one of its cards has an answer here and no other is due; one that was put off asks nothing now
        waits = w["state"] == "needs" and any(i in answered for i in w["cards"]) and not any(i in shown and shown[i]["until"] <= now for i in w["cards"])
        page = w.get("page")
        # opened here since, and the machine hasn't taken it yet: nothing of what was shown is new any more
        if page and ident in opened and page["new"] and opened[ident] >= (page["new_at"] or ""):
            w = {**w, "page": {**page, "new": 0, "since": opened[ident] or page["since"]}}
        project(label)["topics"].append({**w, "id": ident, "cards": [i for i in w["cards"] if i in shown], "answered": waits,
                                         **({"notes": notes[ident]} if ident in notes else {})})
    return topics.arrange(out.values())


def late_words(day, today):
    days = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(day)).days
    return f"{days}d late" if days > 0 else "today" if days == 0 else day[5:]


def task_rows(board, now, asked):
    """The tasks as the page draws them, in the order of "All tasks": what is due, then what is being done, then the rest by rank.
    `needs`: it is in the number and under "Needs me". `due_now`: it stays in sight whatever place and time are picked.
    `asked`: the tasks an agent has an open question on. The question stands for such a task, but not for a subtask, as on the Mac."""
    out, today = [], board["today"]
    for t in board["list"]:
        due = one_view.due(t, today)
        asleep = (t.get("asleep") or 0) > now * 1000
        when = [f"{word} {late_words(t[k], today)}" for k, word in (("due", "due"), ("deadline", "deadline")) if t.get(k)]
        out.append({**t, "do": one_view.buttons(t, now), "due_now": due, "needs": not asleep and t["state"] in ("todo", "doing") and one_view.for_you(t, today)
                    and (bool(t.get("step")) or t["id"] not in asked),
                    "when": " · ".join(when), "late": any(w.endswith("late") for w in when)})
    return sorted(out, key=lambda t: (not t["due_now"], t["state"] != "doing"))  # stable: rank stays within each


def first_level(projects, shown, now=None, board=None, asked=frozenset()):
    """{lines, states, tasks} for the page, the lines from `core/one_view.py` as the Mac's left side is. `shown`: all the card rows of
    the page. One that was put off needs nobody yet, nor does one that waits for a session's reply; a private one is on the line "Private", which
    is all that may be said of where it is. `board`: what the adapter for the tasks last read, or None. `asked`: `task_rows`'s."""
    now = now or time.time()
    project = lambda c: {"project": "Private" if c.get("private") else c.get("project")}
    later = [c for c in shown if (c.get("until") or 0) > now]
    tasks = task_rows(board, now, asked) if board and board["at"] else []
    needs = [{**project(c), "id": c["id"]} for c in shown if c not in later and not c.get("waiting")]
    needs += [{"task": t["id"], "id": f"t:{t['id']}"} for t in tasks if t["needs"]]
    notes = board["notes"] if board else {}
    if board and board["at"]:
        named, live = {*notes, "Private"}, {label for label, is_live in notes.items() if is_live}
    else:  # which labels have a note isn't known yet: a label stays as it is
        named, live = {p["project"] for p in [*projects, *needs] if p.get("project")}, set()
    states = {**topics.STANDS, "tasks": "Only tasks", "nothing": "Nothing open"}
    out = {"lines": one_view.lines(projects, [{"id": t["id"], "under": t["under"], "area": t["area"]} for t in tasks], needs, named, live,
                                   [project(c) for c in later]),
           "states": [[s, states[s]] for s in one_view.ORDER]}
    if board:
        out["tasks"] = {**{k: board[k] for k in ("at", "failed", "reading", "link", "words", "today")}, "list": tasks}
        # of the projects on a line and no other: its area and if its note is active, which a view goes by
        out["notes"] = {l["project"]: {"area": board.get("areas", {}).get(l["project"], ""), "active": bool(notes[l["project"]])} for l in out["lines"] if l["project"] in notes}
    return out


HAD = 120  # seconds a press that was taken still shows, if nothing on the page changed by it


def on_page(own, events, now):
    """{topic or project id: what was pressed there and still shows}, the oldest first. `state`: waiting, claimed (a machine says it is at it), or unused
    with its `why`. One that was taken stays claimed until the page has what came of it, so that nothing is gone for a moment."""
    taken, claims = {e["press"]: e for e in of(events, "taken")}, road.claims(events, of(own, "claim"))
    written, out = {e["of"]: e["at"] for e in of(events, "view")}, {}
    for p in own:
        if p.get("ev") != "press" or p["do"] not in road.ON_PAGE:
            continue
        t, claim = taken.get(p["id"]), claims.get(p["id"])
        if t and (t["at"] < now - DAY if t["how"] == "unused" else written.get(p["card"], 0) >= t["at"] or t["at"] < now - HAD):
            continue
        state = "unused" if t and t["how"] == "unused" else "claimed" if t or claim and claim["until"] > now else "waiting"
        out.setdefault(p["card"], []).append({"id": p["id"], "do": p["do"], "text": p["text"], "at": iso(p["at"]), "state": state,
                                              "why": t.get("why") if t else None, "by": claim.get("machine") if claim else None})
    return out


def boxes(events, here):
    """The projects something may be written on, each with its quick questions and what was pressed there. `here`: `on_page`'s."""
    newest = {e["of"]: e.get("what") for e in of(events, "view")}
    return [{"id": i, "project": w["project"], "quick": w.get("quick", []), "pressed": here.get(i, [])} for i, w in newest.items() if w and w["kind"] == "project" and w.get("box")]


def show(own, copy, now=None):
    """{cards, fin, msgs, pressed, projects, boxes} of one copy. `own`: the hub's own lines, which have the presses."""
    now = now or time.time()
    events = lines(copy)
    book, log = with_visits(own, copy, events), said.fold(sorted(of(events, *said.SAID), key=lambda e: e["at"]))
    taken = {e["press"]: e for e in of(events, "taken")}
    presses = [{**p, "card": (named(book, p["card"]) or {"id": p["card"]})["id"]} for p in pressed(own)]
    answered = {p["card"] for p in presses if p["do"] == "answer" and p["id"] not in taken}  # it waits, so the card has left the list
    threads, is_open = said.talk(log, now), {c["id"] for c in book.values() if not c["end"]}
    asleep = {p["card"]: cards.snooze_end(p["text"], p["at"]) for p in presses
              if p["do"] == "snooze" and p["id"] not in taken and p["text"] in cards.SNOOZE}  # put off here, before the Mac has it
    out = {"cards": [card_row({**c, "until": asleep.get(c["id"], c["until"])}, copy.machine, threads.get(c["id"], []), now)
                     for c in book.values() if not c["end"] and c["id"] not in answered],
           "fin": [], "msgs": [], "pressed": []}
    out["projects"] = projects(events, {c["id"]: c for c in out["cards"]}, answered, now, [p for p in presses if p["do"] == "seen" and p["id"] not in taken])
    here = on_page(own, events, now)
    out["boxes"] = boxes(events, here)
    for p in out["projects"]:
        for t in p["topics"]:
            t["pressed"] = here.get(t["id"], [])
            # what wasn't used is said on the first page too: who pressed may not come back to this one
            out["pressed"] += [{**x, "card": t["id"], "project": p["project"], "title": t["title"]} for x in t["pressed"] if x["state"] == "unused"]
    out["pressed"] += [{**x, "card": b["id"], "project": b["project"], "title": None} for b in out["boxes"] for x in b["pressed"] if x["state"] == "unused"]
    for m in reversed(log):
        if m["at"] < now - WEEK:
            continue
        row = {"id": m["id"], "at": iso(m["at"]), "kind": m["kind"], "private": bool(m.get("private")), "project": m.get("project")}
        if not row["private"]:
            text, came, card = m.get("text", ""), m["came"], book.get(m.get("card"))
            row.update(text=text, came=came.get("text") if came else None, card=m.get("card") if m.get("card") in is_open else None,
                       about=first_line(card.get("text", "")) if card and not card.get("private") else None)
        if m["kind"] == "report":
            title = None if row["private"] else m.get("result") or first_line(row["text"])
            out["fin"].append(row if row["private"] else {**row, "title": title, "left": m.get("left")})
            row = row if row["private"] else {**row, "text": title, "came": None}
        out["msgs"].append(row)
    for p in reversed([p for p in presses if p["do"] in ("answer", "discuss", "snooze")]):  # the others are of a topic or a project
        t = taken.get(p["id"])
        if t and t["at"] < now - DAY:
            continue
        c = book.get(p["card"])
        if not c and (not t or t["how"] == "taken"):  # neither: switched off, which takes the `taken` lines along with the cards
            continue
        out["pressed"].append({"id": p["id"], "card": p["card"], "do": p["do"], "text": p["text"], "at": iso(p["at"]), "why": t.get("why") if t else None,
                               "state": t["how"] if t else "waiting", "project": c.get("project") if c else None,
                               "title": first_line(c.get("text", "")) if c and not c.get("private") else None})
    return out


def plan(copies, card):
    """A plan's text, or that of a topic's note, or None."""
    for copy in copies:
        events = lines(copy)
        c = asked(events).get(card)
        if c and not c["end"] and not c.get("private"):
            return c.get("plan")
        note = next((e.get("what") for e in reversed(of(events, "view")) if e["of"] == card), None)
        if note and note["kind"] == "note":
            return note["text"]
    return None


def looked(record, copies, topic, newest):
    """A topic was opened on the page: `newest`, the time of the newest thing that was new on it, goes to its machine. As `press` answers."""
    with record.alone():
        copy = next((c for c in copies() for w in [next((e.get("what") for e in reversed(of(lines(c), "view")) if e["of"] == topic), None)]
                     if w and w["kind"] == "topic" and not w.get("private")), None)
        if not copy:
            return True, "That topic isn't there any more."
        if len(newest) > 40:
            return True, "That isn't a time."
        taken = {e["press"] for e in of(lines(copy), "taken")}
        if not any(p["do"] == "seen" and p["card"] == topic and p["text"] == newest and p["id"] not in taken for p in pressed(record.events)):
            record.add({"ev": "press", "id": secrets.token_hex(8), "at": time.time(), "card": topic, "do": "seen", "text": newest})
    return True, None


NAME = re.compile("[0-9a-f]{24}")  # the page's own name for a press, the same when it is sent again


def act(record, copies, ident, do, words, name):
    """Write what was pressed on a topic's page or in a project's box. Why it wasn't saved, or None. Only a word on the list, only one
    this topic or project has now by its own machine's picture, and only on one that was sent here: a private topic's line has none."""
    words = clean(words)
    if not NAME.fullmatch(name) or do not in road.ON_PAGE:
        return "That isn't a button."
    with record.alone():
        own, there = pressed(record.events), copies()
        if any(p["id"] == name for p in own):
            return None  # sent again after a reply that was lost
        copy, what = next(((c, w) for c in there for w in [next((e.get("what") for e in reversed(of(lines(c), "view")) if e["of"] == ident), None)] if w), (None, None))
        if not what or what.get("private") or what["kind"] not in ("topic", "project"):
            return "That isn't there any more."
        project = what["kind"] == "project"
        if not (what.get("box") and do in road.ON_PROJECT if project else do in what.get("do", ())):
            return "That can't be done there now. Look again."
        if do in road.WORDED or project:
            why = unsaved.told(words)
            if why:
                unsaved.note(record.folder, "gi", "press", words)
                return why[0].upper() + why[1:]
            if not words:
                return "Nothing was written."
        elif words not in (road.PUT_OFF if do == "off" else ("",)):
            return "That isn't a button."
        taken = {e["press"] for e in of(lines(copy), "taken")}
        if any((p["card"], p["do"], p["text"]) == (ident, do, words) and p["id"] not in taken for p in own):
            return None  # it waits already: once is enough
        record.add({"ev": "press", "id": name, "at": time.time(), "card": ident, "do": do, "text": words})
    return None


def press(record, copies, card, do, words):
    """Write what was pressed on this card. (is it a card of another machine, why it wasn't saved or None)."""
    if do == "seen":
        return looked(record, copies, card, words)
    with record.alone():
        copy, c = next(((copy, found) for copy in copies() for found in [named(with_visits(record.events, copy, lines(copy)), card)] if found), (None, None))
        if not c:
            return False, None
        card, words = c["id"], clean(words)
        why = unsaved.told(words)
        if why:
            unsaved.note(record.folder, "gi", "press", words)
            return True, why[0].upper() + why[1:]
        if c.get("private"):
            return True, "It is a private card. Answer it on the Mac."
        if c["end"]:
            return True, "It was already answered, or closed."
        taken = {e["press"] for e in of(lines(copy), "taken")}
        waiting = [p for p in pressed(record.events) if p["card"] == card and p["do"] == do and p["id"] not in taken]
        if do == "snooze":
            if words not in cards.SNOOZE:
                return True, "That isn't a time to snooze for."
            # pressed again after a reply that was lost: once is enough, while that one still has time to run
            if waiting and waiting[-1]["text"] == words and cards.snooze_end(words, waiting[-1]["at"]) > time.time():
                return True, None
        if do == "discuss" and any(p["text"] == words for p in waiting):  # pressed again after a reply that was lost
            return True, "It is here already, and the Mac hasn't picked it up yet."
        if do == "answer":
            if not words:
                return True, "There are no words in the answer."
            if c.get("ask") == "plan" and not c.get("plan") and not NO.match(words):
                return True, "Read this one on the Mac."
            if waiting:
                return True, f"It is already answered here: {first_line(waiting[0]['text'])}. The Mac hasn't picked that up yet."
        record.add({"ev": "press", "id": secrets.token_hex(8), "at": time.time(), "card": card, "do": do, "text": words})
    return True, None
