"""What is asked of a person, in the record: every question and plan. Three kinds of line: `card`, what is asked;
`card_end`, how it closed: `answered` (`said` is the answer's message, which has the words), `settled`, `replaced` by one of other words, or `back`
in the notes of an older version; `snooze`, not before `until` (0: show it again), which a card may also begin with. The words of a private one are in `private.jsonl`, as in `core/said.py`.
Where a card was before it was here isn't known in this file."""
import datetime
import time

KINDS = ("card", "card_end", "snooze")
SNOOZE = {"hour": 3600, "day": None, "week": 7 * 86400, "month": 30 * 86400}  # seconds; `day` is "Tomorrow", see snooze_end


class Closed(Exception):
    """Too late: the first answer counts."""


def fold(lines):
    """{id: card}, oldest first, each with its `end` (that line, or None), `until` and, once answered, `said`."""
    out = {}
    for e in lines:
        c = out.get(e.get("card"))
        if e["ev"] == "card":
            out.setdefault(e["id"], {"key": e["id"], "until": 0, **e, "end": None, "said": None})  # with its words gone, its id is its key
        elif not c:
            continue
        elif e["ev"] == "snooze":
            c["until"], c["snoozed"] = e["until"], e["at"]
        elif not c["end"] or e["how"] == "back" and c["end"]["how"] == "answered":  # an answer nobody took goes back too
            c["end"], c["said"] = e, e.get("said") or c["said"]
    return out


def all_of(book):
    return fold(book.lines(*KINDS))


def find(cards, name):
    """The card with this key or id: the open one, else the newest."""
    found = [c for c in cards.values() if name in (c["key"], c["id"])]
    return next((c for c in found if not c["end"]), found[-1] if found else None)


def unfit(card, words):
    """Why these words can't be the answer to this card, or None. The one place that decides it."""
    return None if words.strip() else "the answer is empty"


def ending(card, how, at=None, **more):
    """The line that closes a card."""
    kept = {k: card[k] for k in ("private", "moved", "mac") if card.get(k) and not more.get("private")}  # `more` may be private whatever the card is
    return {"ev": "card_end", "card": card["id"], "at": at or time.time(), "how": how, **{k: v for k, v in more.items() if v}, **kept}


def open_one(book, name):
    """Only inside `alone()`. The open card of this name; raises if it closed meanwhile."""
    card = find(all_of(book), name)
    if not card:
        raise KeyError(name)
    if card["end"]:
        raise Closed(card["end"]["how"])
    return card


def close(book, name, how, *said, after=(), **more):
    """Close it, and write what was said with it, in one go. The first one counts. `after`: lines that say it is done, so they come last. With those it
    may be a second try, after one that was cut off in the middle of the write: what is there already isn't written again."""
    with book.record.alone():
        card = open_one(book, name)
        book.put(*said, ending(card, how, **more), *after, known=bool(after))
    return card


def say(book, name, *lines):
    """Write what was said on an open card, in one go. As `close`, it may be a second try."""
    with book.record.alone():
        open_one(book, name)
        book.put(*lines, known=True)


def snooze_end(when, at=None):
    """When a snooze pressed at `at` (now) ends. `day` is 6:00 on the next local date: local dates, so a clock change can't shift it."""
    at = time.time() if at is None else at
    if when != "day":
        return at + SNOOZE[when]
    tomorrow = datetime.date.fromtimestamp(at) + datetime.timedelta(days=1)
    return datetime.datetime.combine(tomorrow, datetime.time(6)).timestamp()


def snooze(book, name, until, after=(), at=None):
    """`after`: lines written with it. `at`: when it was asked for, if not now."""
    with book.record.alone():
        card = open_one(book, name)
        book.put({"ev": "snooze", "card": card["id"], "at": at or time.time(), "until": until}, *after)
    return card
