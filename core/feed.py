"""The phone's page, on the hub: what it shows of another machine's record, and what is pressed there.
It reads the hub's copy with `core/cards.py` and `core/said.py`, the same as that machine does. A copy has of a line only what `core/road.py`
let go, so nothing here decides what is private. A press is one line in the hub's own record; the other machine says `taken` or not."""
import contextlib
import datetime
import json
import re
import secrets
import time

from core import buttons, cards, guest, often, one_view, reviews, road, said, topics, unsaved, snapshots, talks
from core.record import clean

WEEK = 7 * 86400  # finished work older than this isn't shown
DAY = 86400  # how long an answer that was taken, or wasn't used, stays on the page
NO = re.compile(r"(?i)(change|no)\b")  # an answer to a plan that isn't a yes, as `task-session` reads it


def own_cards(state, machine, waiting=()):
    """(the rows of `gi`'s open questions on that machine, the tasks they are about by the list's ids). `waiting`: those with an answer on its way."""
    out, asked = [], set()
    for c in state.open_cards():
        if c["id"] in waiting:
            continue
        ref = state.tasks.get(c.get("task"), {}).get("attrs", {}).get("ref")
        asked.add(ref)
        if c.get("bare") or (state.tasks[c["task"]]["seen"] or {}).get("bare"):  # the second: its task turned private once the question was here
            out.append({"id": c["id"], "private": True, "machine": machine})
            continue
        task, proof = state.tasks[c["task"]], c.get("proof")
        out.append({"id": c["id"], "private": False, "machine": machine, "kind": c["kind"], "from": c["from"]["name"], "project": task["attrs"]["project"],
                    "title": task["title"], "text": c["text"], "choices": c.get("choices") or [], "at": c["ts"],
                    "buttons": buttons.of("card", {"kind": c["kind"], "queue": True, "choices": c.get("choices") or []}),
                    "proof": f"{proof['tests'] or 'Not finished.'} {len(proof['files'])} file(s) changed." if proof else None,
                    **{k: c[k] for k in ("result", "left", "sites") if c.get(k)},  # of a lookup
                    **({"about": ref} if ref else {})})  # never of a private one: the task it is about would tell
    return out, asked


def iso(at):
    return datetime.datetime.fromtimestamp(at).astimezone().isoformat(timespec="seconds")


def pictured(copy, events):
    """With the pictures that machine sent beside its lines, in place of those in them (`core/snapshots.py`)."""
    kept = snapshots.kept(copy)
    return events if kept is None else [e for e in events if e.get("ev") != "view"] + [{"ev": "view", **e} for e in kept.values()]


def lines(copy):
    """Its lines that fit. Of a card or message that turned private since it came here (`cover`) they are as if it had been private from the start."""
    skipped, gone = {i for i, _ in copy.state().skipped}, road.covered(copy.events)
    out = pictured(copy, [e for i, e in enumerate(copy.events) if i not in skipped])
    if not gone:
        return out
    def shut(e):
        less = road.shut(e)
        return {**less, "heard": e["heard"]} if e.get("heard") else less  # the hub's own name for a visit: a press here may be on that one
    out = [shut(e) if e.get("ev") in ("card", "said", "passed") and e.get("said" if e["ev"] == "passed" else "id") in gone else e for e in out]
    return [e for e in out if e]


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


def card_row(c, machine, thread, now, takes=road.VERSION):
    """`thread`: what was said about it, `core/said.py`'s. `takes`: the road that machine knows. One before 4 can't bring a card back, so there it keeps its answers."""
    machine = c.get("on") or machine
    if c.get("private"):
        return {"id": c["id"], "rec": True, "private": True, "machine": machine, "at": iso(c["at"]), "until": c["until"]}
    return {"id": c["id"], "rec": True, "private": False, "machine": machine, "at": iso(c["at"]), "until": c["until"],
            "kind": c.get("ask") or "write", "title": c.get("title"), "text": c.get("text", ""), "short": cards.gist(c.get("text")), "size": cards.size({**c, "kind": "plan" if c.get("ask") == "plan" else "question"}, c.get("plan")), "choices": c.get("choices") or [],
            "recommended": c.get("recommended"), "summary": c.get("summary") or [], "project": c.get("project"), "plan": bool(c.get("plan")), **({"heard": c["heard"]} if c.get("heard") else {}), **({"quiet": True} if c.get("quiet") else {}), **({"first": c["first"]} if c.get("first") else {}), **({"looked": c["looked"]} if c.get("looked") else {}),
            "thread": topics.spoken(thread),
            # the person spoke last, within a day: a session has it, so it isn't in the number (as `task-session cards` has it)
            "waiting": said.owed(thread, now, c["at"]), "replied": said.replied(thread),
            "buttons": buttons.for_phone(buttons.of("card", {"kind": "plan" if c.get("ask") == "plan" else "question", "ask": c.get("ask"), "choices": c.get("choices") or [], "recommended": c.get("recommended"), "typed": c.get("typed"), "news": bool(c.get("news")),
                                                                 "off": takes >= 4 and (c["until"] or 0) > now}))}


def result_row(row, result, left, pressed, takes=road.VERSION, thread=()):
    """Something that came out. `row`: the message's. `pressed`: what was pressed on it here and still shows. `thread`: what was said of it, with the reply."""
    if row["private"]:
        return row
    return {**row, "title": result or first_line(row["text"]), "left": left, "pressed": pressed, "thread": topics.spoken(thread), "replied": said.replied(thread),
            **({"buttons": buttons.for_phone(buttons.of("message", {"kind": "report"}))} if takes >= 4 else {}), **({"asks": True} if takes >= 9 else {})}


def on_plans(events):
    """{card: what was written on it and answered in its topic}, as `said.talk` gives a thread. Those words come with the topic's picture, and in no line of their own."""
    out, at = {}, lambda when: datetime.datetime.fromisoformat(when).timestamp()
    for w in {e["of"]: e.get("what") for e in of(events, "view")}.values():
        for x in (w or {}).get("page", {}).get("talk", ()):
            if "card" in x:
                out.setdefault(x["card"], []).extend([{"kind": "discuss", "text": x["text"], "at": at(x["at"]), **({"none": x["why"]} if x["state"] == "none" else {}), **({"slow": True} if x["state"] == "slow" else {})},
                                                      *([{"kind": "reply", "text": x["reply"], "at": at(x["reply_at"])}] if x["reply"] else [])])
    return out


def written(events, is_open, now):
    """What was written on the page of a topic or a project, the newest talks of each, as rows for Messages and the search, from the same pictures. `asked`: where, so a
    press opens that: its plan's card while that is open, and its topic, neither for a quick question on a project. An id is made up, as those lines have none."""
    out = []
    for of_, w in {e["of"]: e.get("what") for e in of(events, "view")}.items():
        topic = bool(w) and w["kind"] == "topic"
        box = lambda x: {k: x[k] for k in ("box", "state", "reply", "needs", "why", "desk", "did") if k in x} if x.get("box") else {}  # as the Mac's own line has them (`written` there)
        for i, x in enumerate((w or {}).get("page", {}).get("talk", ()) if topic else (w or {}).get("quick", ())):
            out.append({"id": f"{of_}-{x['at']}-{i}", "at": x["at"], "kind": "discuss", "private": False, "project": x.get("project", w["project"]), "text": x["text"], "came": x["reply"] or None, "card": None,
                            "talk": x.get("of"), **{k: x[k] for k in ("read", "reply_at") if x.get(k)}, **box(x),
                            "about": x.get("about") or None, "asked": {"card": x.get("card") if x.get("card") in is_open else None, "topic": of_ if topic else None, **({} if topic or x.get("card") in is_open else {"talk": x.get("of")})}})
    return out


def linked(own, copies, name):
    """What became of the card whose link the page was opened with, or None if no machine here says what its links are (`called` in `core/road.py`: an older one).
    `state`: open, answered (`waits`: here, and its machine hasn't taken it yet), closed (nobody had to answer any more), or gone: it isn't here, which is
    all that is known of a private one. `topic`: that of one that isn't open; the page knows an open one's."""
    known, name = False, road.plain(name)  # the page works it out without that
    for copy in copies:
        events = lines(copy)
        book = asked(events)
        known = known or any(c.get("called") for c in book.values())
        found = [c for c in book.values() if name in (c.get("called"), c.get("id"))]  # its old link's name, or the card's own
        if not found:
            continue
        c = next((c for c in found if not c["end"]), found[-1])  # a plan that changed is a new card under the same name
        taken = {e["press"] for e in of(events, "taken")}
        mine = next((p for p in pressed(own) if p["card"] == c["id"] and p["do"] == "answer" and (c["end"] or p["id"] not in taken)), None)
        out = {"state": "open", "id": c["id"], "title": c.get("title"), "text": c.get("text", ""), "project": c.get("project"), "at": iso(c["at"]), "answer": None, "waits": False, "topic": None}
        if not c["end"] and not mine:
            return out
        said_there = next((e for e in of(events, "said") if e["kind"] == "answer" and e.get("card") == c["id"]), None)
        out.update(state="answered" if not c["end"] or c["end"]["how"] == "answered" else "closed", waits=not c["end"], at=iso(c["end"]["at"] if c["end"] else mine["at"]))
        if out["state"] == "answered":
            out["answer"] = (said_there or {}).get("text") or (mine["text"] if mine else None)
        for ident, w in {e["of"]: e.get("what") for e in of(events, "view")}.items():
            if w and w["kind"] == "topic" and w.get("page") and (c["id"] in w["cards"] or any(d["id"] == c["id"] for d in w.get("decided", ()))
                                                                 or said_there and any(a.get("of") == said_there["id"] for a in w["page"]["answers"]) or any(x.get("card") == c["id"] for x in w["page"]["talk"])):
                out["topic"] = {"id": ident, "title": w["title"]}
        return out
    return {"state": "gone"} if known else None


def approved(card):
    """The text of a plan that was answered, if it is here and may be read here."""
    return card.get("plan") if card and card["end"] and card["end"]["how"] == "answered" and not card.get("private") else None


def projects(events, shown, answered, now, looked=()):
    """The projects with their topics, from the newest `view` line of each, in the order `core/topics.py` gives every screen.
    `shown`: the card rows of the page, by id. `answered`: the cards it has an answer for that the machine hasn't taken. `looked`: the
    `seen` presses it hasn't taken."""
    newest = {e["of"]: e.get("what") for e in of(events, "view")}
    out = {}
    project = lambda label: out.setdefault(label, {"project": label, "queue": False, "topics": [], "cards": [], "sessions": []})
    notes, opened, book = {}, {p["card"]: p["text"] for p in looked}, asked(events)
    for ident, w in newest.items():
        if w and w["kind"] == "note":
            notes.setdefault(w["topic"], []).append({"id": ident, "name": w["name"]})
    for ident, w in newest.items():
        if not w or w["kind"] in ("note", "box"):  # it is gone, it hangs on its topic, or it is the box on Messages
            continue
        if w["kind"] == "project":
            p = project(w["project"])
            p["id"], p["queue"], p["sessions"] = ident, w["queue"], w["sessions"]
            if w.get("quick"):  # its quick questions, and how many replies are new; opened here since, none is
                p.update({k: w[k] for k in ("since", "new", "new_at") if k in w})
                if ident in opened and p.get("new") and opened[ident] >= (p["new_at"] or ""):
                    p.update(new=0, since=opened[ident])
            p.update({k: w[k] for k in ("runs", "wishes", "checks") if k in w})  # the line-up's, from a Mac that has it
            if "open" in w:  # which states the page shows open: `OPEN` in core/topics.py. An older Mac doesn't say, and then all of them are
                p["open"] = w["open"]
            p["cards"] = [{"id": i, "text": c.get("title") or first_line(c.get("text", ""))} for i in w["cards"] for c in [shown.get(i)] if c]
            continue
        if w.get("private"):
            label, w = "Private", {**{k: v for k, v in w.items() if k != "time"}, "title": "A private topic", "line": "", "since": None, "steps": [], "cards": [], "sessions": []}
        else:
            label = w["project"]
        # it waits for the machine if one of its cards has an answer here and no other is due; one that was put off asks nothing now
        waits = w["state"] == "needs" and any(i in answered for i in w["cards"]) and not any(i in shown and shown[i]["until"] <= now for i in w["cards"])
        page = w.get("page")
        # opened here since, and the machine hasn't taken it yet: nothing of what was shown is new any more
        if page and ident in opened and (page["new"] or page.get("unopened")) and opened[ident] >= (page["new_at"] or ""):
            w = {**w, "page": {**{k: v for k, v in page.items() if k != "unopened"}, "new": 0, "since": opened[ident] or page["since"]}}
        if "do" in w and "buttons" not in w:  # from a Mac that is older than the table
            w = {**w, "buttons": buttons.of_older(w)}
        if w.get("decided"):  # `kept`: is it here? A plan from before the phone was switched on is on the Mac only
            w = {**w, "decided": [{**d, "kept": bool(d["kept"] and (approved(book.get(d["id"])) if d["kind"] == "plan" else d["url"]))} for d in w["decided"]]}
        project(label)["topics"].append({**w, "id": ident, "cards": [i for i in w["cards"] if i in shown], "answered": waits,
                                         **({"notes": notes[ident]} if ident in notes else {})})
    return topics.arrange(out.values())


def late_words(day, today):
    days = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(day)).days
    return f"{days}d late" if days > 0 else "today" if days == 0 else day[5:]


def task_rows(board, now, asked):
    """The tasks as the page draws them, in the order of "All tasks": what is due, then what is being done, then the rest by rank.
    `needs`: it is in the number and under "Needs me". `due_now`: it stays in sight whatever place and time are picked.
    `buttons`: which of `board["buttons"]` it has, as hundreds of tasks share a few lists. `asked`: the tasks an agent has an open question on. The question stands for such a task, but not for a subtask, as on the Mac."""
    out, today, kinds = [], board["today"], board.setdefault("buttons", [])
    for t in board["list"]:
        its = one_view.drawn(t, now)
        if its not in kinds:
            kinds.append(its)
        due = one_view.due(t, today)
        asleep = (t.get("asleep") or 0) > now * 1000
        when = [f"{word} {late_words(t[k], today)}" for k, word in (("due", "due"), ("deadline", "deadline")) if t.get(k)]
        out.append({**t, "do": one_view.buttons(t, now), "buttons": kinds.index(its), "due_now": due, "needs": not asleep and t["state"] in ("todo", "doing") and one_view.for_you(t, today)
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
    board = board and {**board, "buttons": []}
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
        out["tasks"] = {**{k: board[k] for k in ("at", "failed", "reading", "link", "words", "today", "buttons")}, "list": tasks}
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
        if t and (t["at"] < now - DAY if t["how"] == "unused" else p["do"] == "ok" and p["text"] or written.get(p["card"], 0) >= t["at"] or t["at"] < now - HAD):  # OK to all changes its topics' lines and not the project's
            continue
        state = "unused" if t and t["how"] == "unused" else "claimed" if t or claim and claim["until"] > now else "waiting"
        out.setdefault(p["card"], []).append({"id": p["id"], "do": p["do"], "text": p["text"], "at": iso(p["at"]), "state": state,
                                              "why": t.get("why") if t else None, "by": claim.get("machine") if claim else None})
    return out


def boxes(events, here):
    """The projects something may be written on, each with its quick questions and what was pressed there. `here`: `on_page`'s."""
    newest = {e["of"]: e.get("what") for e in of(events, "view")}
    return [{"id": i, "project": w["project"], "quick": w.get("quick", []), "older": w.get("older_quick", 0), "pressed": here.get(i, []), "buttons": buttons.of("project", w)} for i, w in newest.items() if w and w["kind"] == "project" and w.get("box")]


def show(own, copy, now=None):
    """{cards, fin, msgs, pressed, projects, boxes, ask, tasked} of one copy. `tasked`: what was said on a task. `own`: the hub's own lines, which have the presses."""
    now = now or time.time()
    events = lines(copy)
    book, log = with_visits(own, copy, events), said.fold(sorted(of(events, *said.SAID), key=lambda e: e["at"]))
    taken = {e["press"]: e for e in of(events, "taken")}
    presses = [{**p, "card": (named(book, p["card"]) or {"id": p["card"]})["id"]} for p in pressed(own)]
    answered = {p["card"] for p in presses if p["do"] == "answer" and p["id"] not in taken}  # it waits, so the card has left the list
    threads, is_open = said.talk(log, now), {c["id"] for c in book.values() if not c["end"]}
    asleep = {p["card"]: 0 if p["do"] == "back" else cards.snooze_end(p["text"], p["at"]) for p in presses  # put off or brought back here, before the Mac has it: the last counts
              if p["id"] not in taken and (p["do"] == "back" or p["do"] == "snooze" and p["text"] in cards.SNOOZE)}
    for ident, found in on_plans(events).items():
        threads[ident] = sorted([*threads.get(ident, []), *found], key=lambda m: m["at"])
    kin = {}  # a plan's card that was made again: what was said on the ones before it is said on it
    for c in book.values():
        kin.setdefault(c.get("first") or c["id"], []).append(c["id"])
    for c in book.values():
        if c.get("first") and not c["end"]:
            threads[c["id"]] = sorted((m for i in kin[c["first"]] if i in threads for m in threads[i]), key=lambda m: m["at"])
    takes = copy.heard.get("road", 0)
    out = {"cards": [card_row({**c, "until": asleep.get(c["id"], c["until"])}, copy.machine, threads.get(c["id"], []), now, takes)
                     for c in book.values() if not c["end"] and c["id"] not in answered],
           "fin": [], "msgs": [], "pressed": []}
    out["projects"] = projects(events, {c["id"]: c for c in out["cards"]}, answered, now, [p for p in presses if p["do"] == "seen" and p["id"] not in taken])
    here = on_page(own, events, now)
    out["boxes"] = boxes(events, here)
    # the box on top of Messages: there only if its Mac wrote its line, and so takes a question from it
    out["ask"] = next(({"id": i, **({"on": True} if takes >= 9 else {}), "quick": w.get("quick", []), "pressed": here.get(i, [])} for i, w in {e["of"]: e.get("what") for e in of(events, "view")}.items() if w and w["kind"] == "box"), None)
    out["pressed"] += [{**x, "card": out["ask"]["id"], "project": None, "title": None} for x in (out["ask"] or {}).get("pressed", ()) if x["state"] == "unused"]
    out["talked"] = [{**x, "card": k} for k, v in here.items() for x in v if x["do"] in road.ON_TALK]  # pressed under a talk: `card` is its `of`
    out["pressed"] += [{**x, "project": None, "title": None} for x in out["talked"] if x["state"] == "unused"]
    for p in out["projects"]:
        p["pressed"] = [x for x in here.get(p.get("id"), []) if x["do"] == "ok"]  # what is pressed in its box shows there
        for t in p["topics"]:
            t["pressed"] = here.get(t["id"], [])
            # what wasn't used is said on the first page too: who pressed may not come back to this one
            out["pressed"] += [{**x, "card": t["id"], "project": p["project"], "title": t["title"]} for x in t["pressed"] if x["state"] == "unused"]
    out["pressed"] += [{**x, "card": b["id"], "project": b["project"], "title": None} for b in out["boxes"] for x in b["pressed"] if x["state"] == "unused"]
    out["tasked"] = [{"id": k[2:], "thread": topics.spoken(t)} for k, t in threads.items() if k.startswith("t:")]
    talk = talks.ids(log)
    for m in reversed(log):
        row = {"id": m["id"], "at": iso(m["at"]), "kind": m["kind"], "private": bool(m.get("private")), "project": m.get("project")}
        if not row["private"]:
            text, came, card = m.get("text", ""), m["came"], book.get(m.get("card"))
            row.update(text=text, talk=talk[m["id"]], came=came.get("text") if came else None, card=m.get("card") if m.get("card") in is_open else None,
                       about=first_line(card.get("text", "")) if card and not card.get("private") else None)
            if m["stands"]:  # as the Mac's Messages says it. An older Mac doesn't send it
                row.update(state=m["stands"].get("is"), says=m["stands"].get("text"))
        if m["kind"] == "report" and m["at"] >= now - WEEK:  # an older one keeps its words in Messages
            fin = result_row(row, m.get("result"), m.get("left"), here.get(m["id"], []), takes, threads.get(m["id"], []))
            out["fin"].append(fin)
            out["pressed"] += [{**x, "card": m["id"], "project": row["project"], "title": fin["title"]} for x in fin.get("pressed", ()) if x["state"] == "unused"]
            row = row if row["private"] else {**row, "text": fin["title"], "came": None}
        out["msgs"].append(row)
    out["msgs"] = sorted([*out["msgs"], *written(events, is_open, now)], key=lambda m: datetime.datetime.fromisoformat(m["at"]), reverse=True)
    for p in reversed([p for p in presses if p["do"] in ("answer", "discuss", "snooze", "back")]):  # the others are of a topic or a project
        t = taken.get(p["id"])
        if t and t["at"] < now - DAY:
            continue
        c = book.get(p["card"])
        if not c and (not t or t["how"] == "taken"):  # neither: switched off, which takes the `taken` lines along with the cards
            continue
        # taken, but its words come with the topic's picture, a moment later (`on_plans`): until then it still shows
        coming = t and t["how"] == "taken" and p["do"] == "discuss" and c.get("ask") == "plan" and t["at"] > now - HAD and not any(
            m["kind"] == "discuss" and (m["at"] >= int(t["at"]) or m.get("text") == p["text"]) for m in threads.get(c["id"], []))
        out["pressed"].append({"id": p["id"], "card": p["card"], "do": p["do"], "text": "" if c and c.get("private") else p["text"], "at": iso(p["at"]), "why": t.get("why") if t else None,
                               **({"private": True} if c and c.get("private") else {}),  # it turned so since it was pressed
                               "state": t["how"] if t and not coming else "waiting", "project": c.get("project") if c else None,
                               "title": first_line(c.get("text", "")) if c and not c.get("private") else None})
    wrote = {p["card"] for p in presses if p["do"] in ("discuss", "not-right") and p["id"] not in taken}  # the person spoke again, and the Mac may sleep for hours
    for row in [*out["cards"], *out["fin"]]:
        if row.get("replied") and row["id"] in wrote:
            row["replied"] = False
    return out


def plan(copies, card):
    """A plan's text, or that of a topic's note, or None. Of a plan that is answered only while a topic says the user decided on it."""
    for copy in copies:
        events = lines(copy)
        c = asked(events).get(card)
        if c and not c["end"] and not c.get("private"):
            return c.get("plan")
        if approved(c) and any(d["id"] == card for w in {e["of"]: e.get("what") for e in of(events, "view")}.values() if w for d in w.get("decided", ())):
            return approved(c)
        note = next((e.get("what") for e in reversed(of(events, "view")) if e["of"] == card), None)
        if note and note["kind"] == "note":
            return note["text"]
    return None


def looked(record, copies, topic, newest):
    """A topic, or a project with quick questions, was opened on the page: `newest`, the time of the newest thing that was new on it, goes to its machine. As `press` answers."""
    with record.alone():
        copy = next((c for c in copies() for w in [next((e.get("what") for e in reversed(of(lines(c), "view")) if e["of"] == topic), None)]
                     if w and w["kind"] in ("topic", "project") and not w.get("private")), None)
        copy = copy or next((c for c in copies() for e in {e["of"]: e for e in of(lines(c), "view")}.values()  # or a talk's own page
                             if any(x.get("of") == topic for x in ((e.get("what") or {}).get("quick") or (e.get("what") or {}).get("page", {}).get("talk") or ()))), None)
        if not copy:
            return True, "That topic isn't there any more."
        if len(newest) > 40:
            return True, "That isn't a time."
        taken = {e["press"] for e in of(lines(copy), "taken")}
        if not any(p["do"] == "seen" and p["card"] == topic and p["text"] == newest and p["id"] not in taken for p in pressed(record.events)):
            record.add({"ev": "press", "id": secrets.token_hex(8), "at": time.time(), "card": topic, "do": "seen", "text": newest})
    return True, None


NAME = re.compile("[0-9a-f]{24}")  # the page's own name for a press, the same when it is sent again


def order_words(words):
    """The queue's Save from the page, "ids as it wants them / where each stood" -> (was, new) as the page's ids, or None."""
    ids, _, places = words.partition(" / ")
    ids, places = ids.split(), places.split()
    if not (ids and len(ids) == len(places) and all(re.fullmatch(r"[0-9a-f]{16}", i) for i in ids) and len(set(ids)) == len(ids)
            and all(p.isdigit() for p in places) and sorted(map(int, places)) == list(range(len(ids)))):
        return None
    was = dict(zip(map(int, places), ids))
    return [was[i] for i in range(len(ids))], ids


def on_job(record, own, there, ident, do, name):
    """Run now or Run tonight on a review the front desk starts. Why it wasn't saved, or None."""
    if reviews.WHEN[do] not in reviews.RUNS.get(ident, ()):
        return "That isn't a button."
    macs = [c for c in there if c.heard.get("jobs")]
    if not macs or any(c.heard.get("road", 0) < (15 if reviews.WHEN[do] in ("off", "on") else 11) for c in macs):  # an older one would take the word for a card's
        return "The Mac has an older version that can't take this yet."
    waiting = next((p for p in own if p["do"] in road.ON_JOB and p["card"] == ident), None)
    if waiting:
        return None if waiting["do"] == do else "One press waits for the Mac already."
    record.add({"ev": "press", "id": name, "at": time.time(), "card": ident, "do": do, "text": ""})
    return None


def on_mac_job(record, own, there, ident, do, words, name):
    """On, off or how often for a Mac's own job. `ident`: "machine:job". `words`: for how often, {often, was} as JSON. Why it wasn't
    saved, or None. Only what that Mac says may be pressed on it (`phone` on its row): it says so of its own jobs alone, never of one
    the settings name. A newer press takes an older one's place, there."""
    machine, _, job = ident.rpartition(":")
    macs = [c for c in there if c.heard.get("jobs")]
    if any(c.heard.get("road", 0) < 13 for c in macs):  # an older one would take the word for a card's
        return "A Mac has an older version that can't take this yet."
    row = next((j for c in macs if c.machine == machine for j in c.heard["jobs"] if isinstance(j, dict) and j.get("id") == job), None)
    has, button = (row or {}).get("phone") or [], road.ON_MAC[do]
    if button not in has and not (button != "often" and {"pause", "resume"} & set(has)):  # back on while its Off still waits
        return "That job has no such button now. Nothing was done."
    if button == "often":
        try:
            given = json.loads(words)
            choice, was = often.clean(given["often"]), given["was"]
        except (ValueError, KeyError, TypeError, RecursionError):
            return "That isn't a button."
        if not choice or choice["kind"] not in (row.get("often") or {}).get("kinds", []):
            return "That isn't a button."
        if was != row.get("when"):
            return "It was changed meanwhile. Nothing was saved."
        words = json.dumps({"often": choice, "was": was})
    else:
        words = ""
    taken = {e["press"] for c in there for e in of(lines(c), "taken")}
    last = next((p for p in reversed(own) if p["do"] in road.ON_MAC and p["card"] == ident and (p["do"] == "job-often") == (button == "often")), None)
    if not (last and last["id"] not in taken and (last["do"], last["text"]) == (do, words)):
        record.add({"ev": "press", "id": name, "at": time.time(), "card": ident, "do": do, "text": words})
    return None


def asked_jobs(own, copies, now):
    """{a review's id, or "machine:job" of a Mac's: {state: "waiting"} or {state: "unused", why}}: what was pressed on its row here and
    the Mac hasn't taken, or wouldn't, for ten minutes. A Mac's job that waits also says what for: `on` ("pause" or "resume") and
    `often` (the choice). Of each of the two the newest press counts."""
    taken = {e["press"]: e for c in copies for e in of(lines(c), "taken")}
    last = {}
    for p in own:
        if p.get("ev") == "press" and (p["do"] in road.ON_JOB or p["do"] in road.ON_MAC):
            last.pop(key := (p["card"], p["do"] == "job-often"), None)  # so the newest stands last
            last[key] = p
    waits, unused = {}, {}
    for (card, _), p in last.items():
        t = taken.get(p["id"])
        if not t:
            got = waits.setdefault(card, {"state": "waiting"})
            if p["do"] == "job-often":
                with contextlib.suppress(ValueError, KeyError, TypeError):
                    got["often"] = often.clean(json.loads(p["text"])["often"])
            elif p["do"] in road.ON_MAC:
                got["on"] = road.ON_MAC[p["do"]]
        elif t["how"] == "unused" and t["at"] > now - 600:
            unused[card] = {"state": "unused", "why": t.get("why")}
    return {**unused, **waits}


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
        if do in road.ON_JOB:
            return on_job(record, own, there, ident, do, name)
        if do in road.ON_MAC:
            return on_mac_job(record, own, there, ident, do, words, name)
        if do in road.ON_TALK:
            return on_talk(record, own, there, ident, do, words, name)
        if not what and do in road.ON_RESULT:
            return on_result(record, own, there, ident, do, words, name)
        if do in road.ON_BOX:  # only on the box's own line, which takes nothing else
            if not what or what["kind"] != "box":
                return "That isn't there any more."
            if do == "box-on" and copy.heard.get("road", 0) < (14 if words.startswith("mail ") else 9):
                return "The Mac has an older version that can't take this yet."
            why = unsaved.told(words)
            if why:
                unsaved.note(record.folder, "gi", "press", words)
                return why[0].upper() + why[1:]
            if not words:
                return "Nothing was written."
            if not any((p["card"], p["do"], p["text"]) == (ident, do, words) and p["id"] not in {e["press"] for e in of(lines(copy), "taken")} for p in own):
                record.add({"ev": "press", "id": name, "at": time.time(), "card": ident, "do": do, "text": words})
            return None
        if do in road.ON_ORDER:
            if not what or what.get("private") or what["kind"] != "topic":
                return "That isn't there any more."
            if copy.heard.get("road", 0) < 10:
                return "The Mac has an older version that can't take this yet."
            if not order_words(words):
                return "That isn't a button."
            if not any((p["card"], p["do"], p["text"]) == (ident, do, words) and p["id"] not in {e["press"] for e in of(lines(copy), "taken")} for p in own):
                record.add({"ev": "press", "id": name, "at": time.time(), "card": ident, "do": do, "text": words})
            return None
        if not what or what.get("private") or what["kind"] not in ("topic", "project"):
            return "That isn't there any more."
        project = what["kind"] == "project"
        if project and do == "ok":  # OK to all; `words`: up to when, and the ids of those on the page. A project has no `do` that says whether its machine knows the word
            if copy.heard.get("road", 0) < 5:
                return "The Mac has an older version that can't take this yet."
            if not re.fullmatch(r"\d{1,11}(\.\d{1,9})?( [0-9a-f]{16}){1,200}", words):
                return "That isn't a button."
        elif not (what.get("box") and do in road.ON_PROJECT if project else do in what.get("do", ())):
            return "That can't be done there now. Look again."
        elif do in road.WORDED or project:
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


def on_result(record, own, there, ident, do, words, name):
    """The same for something that came out: only on one that was sent here with its words, and only if its machine knows the word."""
    copy, m = next(((c, e) for c in there for e in of(lines(c), "said") if e["id"] == ident), (None, None))
    if not m or m["kind"] != "report" or m.get("private") or m["at"] < time.time() - WEEK:
        return "That isn't there any more."
    if copy.heard.get("road", 0) < (9 if do == "ask" else 4):
        return "The Mac has an older version that can't take this yet."
    why = unsaved.told(words)
    if why:
        unsaved.note(record.folder, "gi", "press", words)
        return why[0].upper() + why[1:]
    if not words:
        return "Nothing was written."
    taken = {e["press"] for e in of(lines(copy), "taken")}
    if not any((p["card"], p["do"], p["text"]) == (ident, do, words) and p["id"] not in taken for p in own):  # once is enough
        record.add({"ev": "press", "id": name, "at": time.time(), "card": ident, "do": do, "text": words})
    return None


def on_talk(record, own, there, ident, do, words, name):
    """The same for a talk: only on one whose lines a picture here has, and only if its machine knows the word."""
    def has(w):
        return any(x.get("of") == ident for x in (*(w or {}).get("quick", ()), *(w or {}).get("page", {}).get("talk", ())))
    copy = next((c for c in there if any(has(w) for w in {e["of"]: e.get("what") for e in of(lines(c), "view")}.values())), None)
    if not copy:
        return "That isn't there any more."
    if copy.heard.get("road", 0) < 6:
        return "The Mac has an older version that can't take this yet."
    if do == "desk" and copy.heard.get("road", 0) < 7:
        return "The Mac has an older version that can't take this yet."
    if do == "unfile" and (copy.heard.get("road", 0) < 8 or not any(x.get("of") == ident and x.get("box") for e in of(lines(copy), "view") for x in (e.get("what") or {}).get("quick", ()))):
        return "That can't be done there now. Look again."
    if do in ("make", "desk", "unfile") and words:
        return "That isn't a button."
    if do == "more":
        why = unsaved.told(words)
        if why:
            unsaved.note(record.folder, "gi", "press", words)
            return why[0].upper() + why[1:]
        if not words:
            return "Nothing was written."
    taken = {e["press"] for e in of(lines(copy), "taken")}
    if not any((p["card"], p["do"], p["text"]) == (ident, do, words) and p["id"] not in taken for p in own):  # once is enough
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
        # a page left open from before draws "Send feedback" under its box and still posts the words as an answer: typed words never are one
        own = {"yesno": ["yes", "no"], "todo": ["it works"]}.get(c.get("ask")) or c.get("choices") or []
        if do == "answer" and words and c.get("ask") != "plan" and words not in own and not words.startswith("Change:") and not c.get("typed"):
            do = "discuss"
        taken = {e["press"] for e in of(lines(copy), "taken")}
        waiting = [p for p in pressed(record.events) if p["card"] == card and p["do"] == do and p["id"] not in taken]
        moved = [p for p in pressed(record.events) if p["card"] == card and p["do"] in ("snooze", "back") and p["id"] not in taken]
        if do == "back":
            if copy.heard.get("road", 0) < 4:
                return True, "The Mac has an older version that can't take this yet."
            if words:
                return True, "That isn't a button."
            if moved and moved[-1]["do"] == "back" or not moved and (c["until"] or 0) <= time.time():
                return True, None  # pressed again after a reply that was lost, or it is back already
        if do == "snooze":
            if words not in cards.SNOOZE:
                return True, "That isn't a time to snooze for."
            # pressed again after a reply that was lost: once is enough, while that one still has time to run
            if moved and moved[-1]["do"] == "snooze" and moved[-1]["text"] == words and cards.snooze_end(words, waiting[-1]["at"]) > time.time():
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
