"""The nightly comparison: does the hub have the Mac's record, does the phone's page show its open cards,
and is any card about a closed task, shown twice or not in Overview. It only reads. A find is {id, says}; both go to the hub and on into a
task and a push, so neither holds a word of a card: a card is its project and day, a private one only "a private card"."""
import collections
import datetime
import hashlib

from core import cards, road
from core.hub import differs
from core.record import State

LOOKS = ("record", "page", "closed", "twice", "overview")
MANY = 20  # lines named one by one, of each half on each side


def find(ident, says):
    return {"id": ident, "says": says}


def card_name(card):
    """`card`: its line in the record."""
    if card.get("private"):
        return "a private card"
    day = datetime.date.fromtimestamp(card["at"])
    project = f"{card['project']}, " if card.get("project") else ""
    return f"a card ({project}asked {day.day} {day:%b})"


def line_finds(half, other, original, copy):
    """One half of the record: `original`, its owner's lines, and `copy`, what `other` has of them."""
    ours, theirs = {e["n"]: e for e in original}, {e["n"]: e for e in copy}
    found = []
    for n in sorted({*ours, *theirs}):
        if n not in theirs:
            says = f"line {n} of the {half}'s record is missing or damaged in the copy on {other}"
        elif n not in ours:
            says = f"line {n} of the {half}'s record is missing or damaged there, but the copy on {other} has it"
        elif differs(ours[n], theirs[n]):
            says = f"line {n} of the {half}'s record is not the same in the copy on {other}"
        else:
            continue
        found.append(find(f"record:{half}:{n}", says))
    if len(found) > MANY:
        found[MANY:] = [find(f"record:{half}:more", f"{len(found) - MANY} more lines of the {half}'s record don't match")]
    return found


def asked(events):
    """{id: card} of this machine's record, from the lines that fit."""
    skipped = {i for i, _ in State(events).skipped}
    return cards.fold([e for i, e in enumerate(events) if i not in skipped and e.get("ev") in cards.KINDS])


def page_finds(events, shown, machine):
    """`shown`: what `gi lines` on the hub says the page has. With the phone off it must have no card."""
    switch, book = road.on(events), asked(events)
    ids = {road.changed(switch["secret"], c["id"]): c for c in book.values()} if switch else {}
    want = {ident for ident, c in ids.items() if not c["end"]}
    there = {ident for ident, rec, of in shown["cards"] if rec and of == machine}
    waiting = set(shown["waiting"])
    out = [find(f"page:missing:{ids[i]['n']}", f"the phone lacks {card_name(ids[i])}, which the Mac has") for i in sorted(want - there - waiting)]
    return out + [find(f"page:extra:{i}", f"the phone shows {card_name(ids[i]) if i in ids else 'a card'}, which isn't open on the Mac")
                  for i in sorted(there - want - waiting)]


def twice_phone(shown, names):
    """`names`: {id on the page: what to call it}."""
    out = []
    for what, ids in (("card", [c[0] for c in shown["cards"]]), ("finished report", shown["fin"]), ("message", shown["msgs"])):
        out += [find(f"twice:phone:{i}", f"the phone shows {names.get(i) or 'a ' + what} twice") for i, n in collections.Counter(ids).items() if n > 1]
    return out


def page_names(events):
    switch = road.on(events)
    return {road.changed(switch["secret"], c["id"]): card_name(c) for c in asked(events).values()} if switch else {}


def hidden(ident):
    """An Overview id, so that it can be told apart without being printed: a card's key is made of its words."""
    return hashlib.sha256(ident.encode()).hexdigest()[:16]


def open_cards(lines):
    """Of the card lines with their words (`Said.lines`): what looks 3 to 5 need of each open one. `as`: what Overview may call it."""
    return [{"n": c["n"], "as": [hidden(f"q:{c['key']}"), hidden(f"q:{c['id']}")], "todo": c.get("todo"), "name": card_name(c)}
            for c in cards.fold(lines).values() if not c["end"]]


def look(finds, why=None):
    return {"state": "differs" if finds else "couldn't look" if why else "same", "finds": finds, **({"why": why} if why else {})}


def once(gi, overview, closed):
    """One pass. `gi()`: what `gi sync --compare` says. `overview()`: what `task-session cards` says. `closed(ids)`: which of these tasks the list
    they came from has closed. Any of them may raise, and then that look says it couldn't."""
    try:
        got = gi()
        why, opened = got["why"], got["open"]
    except Exception as e:
        why, opened, got = f"gi gave no comparison ({type(e).__name__})", None, {}
    looks = {name: look(got.get(name, []), why) for name in ("record", "page")}

    todos = sorted({c["todo"][1:] for c in opened or [] if c["todo"]})
    try:
        gone = set(closed(todos)) if todos else set()
        looks["closed"] = look([find(f"closed:{c['n']}", f"{c['name']} is about a task that is closed") for c in opened if c["todo"] and c["todo"][1:] in gone]) \
            if opened is not None else look([], why)
    except Exception:
        looks["closed"] = look([], "the task list can't be read")

    doubled, unseen = got.get("twice", []), why
    try:
        data = overview()
        shown = collections.Counter(i["id"] for i in [*data["items"], *data["snoozed"]])
    except Exception:
        looks["overview"], unseen = look([], "Overview can't be read"), unseen or "Overview can't be read"
    else:
        there = {hidden(i) for i in shown}
        looks["overview"] = look([find(f"overview:{c['n']}", f"{c['name']} is open and not in Overview") for c in opened if not there & set(c["as"])]) \
            if opened is not None else look([], why)
        kinds = {"t": "a task", "d": "a task closed today", "a": "an unanswered message", "q": "a card"}
        for ident, n in shown.items():
            if n > 1:  # a card by its line, never by its key
                card = next((c for c in opened or [] if hidden(ident) in c["as"]), None)
                tag = card["n"] if card else hidden(ident) if ident.startswith("q:") else ident
                doubled = [*doubled, find(f"twice:overview:{tag}", f"Overview shows {card['name'] if card else kinds.get(ident[0], 'a line')} twice")]
    looks["twice"] = look(doubled, unseen)
    return {"looks": {name: looks[name] for name in LOOKS}, "lines": got.get("lines")}


def check(gi, overview, closed, wait):
    """A pass; where something differs, wait and look once more, and keep only what is there both times."""
    first = once(gi, overview, closed)
    if not any(v["state"] == "differs" for v in first["looks"].values()):
        return first
    wait()
    second = once(gi, overview, closed)
    for name, before in first["looks"].items():
        if before["state"] == "differs":
            after = second["looks"][name]
            still = {f["id"] for f in after["finds"]}
            first["looks"][name] = look([f for f in before["finds"] if f["id"] in still], after.get("why"))
    return first
