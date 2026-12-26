"""What is asked of a person, in the record: every question and plan. Three kinds of line: `card`, what is asked;
`card_end`, how it closed: `answered` (`said` is the answer's message, which has the words), `settled`, `replaced` by one of other words, or `back`
in the notes of an older version; `snooze`, not before `until` (0: show it again), which a card may also begin with. The words of a private one are in `private.jsonl`, as in `core/said.py`.
Where a card was before it was here isn't known in this file."""
import datetime
import math
import re
import time

KINDS = ("card", "card_end", "snooze")
SNOOZE = {"hour": 3600, "day": None, "week": 7 * 86400, "month": 30 * 86400}  # seconds; `day` is "Tomorrow", see snooze_end


LINE = 90  # letters of a card's line in a list, at most
STEP = re.compile(r"(?:^|\s)(\d{1,2})[.)]\s+(?=\S)")
WORDS = {"yesno": "yes or no", "choose": "pick one", "write": "in your words"}  # what is asked, before its size


def gist(text):
    """A card's text as its line in a list: of the first line that says something its bold opening, else its first sentence, at most LINE letters, cut at
    a word. The one place that decides it. A bold label ("**Try it:** …") is no opening of its own, nor is a bold word its sentence goes on after, "Dr." ends none, and "1. " begins a step and ends no sentence."""
    first = next((x.strip() for x in (text or "").split("\n") if x.strip()), "")
    first = re.sub(r"^(?:\d{1,2}[.)]|[-*•·])\s+", "", first)
    first = re.split(r"(?<=[.?!:)])\s+(?=1\.\s+[A-Z*]|\*\*[^*]{1,60}:\*\*)", first)[0]
    bold = re.match(r"\*\*(.+?)\*\*", first)
    if bold and not bold[1].rstrip().endswith(":") and (bold[1].rstrip()[-1:] in tuple(".?!") or not re.match(r"\s*[a-z]", first[bold.end():])):
        line = bold[1]
    else:
        line = first.replace("**", "")
        line = (re.match(r".+?(?<!\s\d)(?<!\s\d\d)(?<!\bDr)(?<!\bMr)(?<!\bMrs)(?<!\bMs)(?<!\bSt)(?<!\bvs)(?<!e\.g)(?<!i\.e)(?<!a\.m)(?<!p\.m)[.?!](?=\s+[^a-z\s]|$)", line) or [line])[0]
    line = " ".join(line.replace("**", "").split())
    return line if len(line) <= LINE else re.sub(r"[\s,;:.(–—-]+$", "", line[:LINE - 1].rpartition(" ")[0] or line[:LINE - 1]) + "…"


def size(card, plan=None):
    """{secs, words}: how long a card takes, a guess from its words (0.3 s each) and, of a thing to try, its numbered steps (30 s each); of a plan from its
    parts and choices (`plan`: its text). `card`: what `gi` or `task-session` prints of it."""
    texts, asks = [card.get("text"), *(card.get("summary") or [])], card.get("ask")
    kind, more = WORDS.get(asks or "write", ""), 0
    if card.get("kind") == "plan":
        parts = _under(plan, "parts")
        n = len(re.findall(r"(?m)^###\s", parts))
        texts += [parts, _under(plan, "choices")] if n else [plan]
        kind = f"plan, {n} part{'' if n == 1 else 's'}" if n else "plan"
    elif asks == "todo":
        n = 0
        for m in STEP.finditer(card.get("text") or ""):
            n += int(m[1]) == n + 1
        kind, more = f"to try, {n} step{'' if n == 1 else 's'}" if n else "to try", 30 * n
    words = sum(bool(re.search(r"\w", w)) for t in texts for w in (t or "").split())
    secs = max(10, round(words * 0.3 + more))
    time_ = "10 sec" if secs <= 10 else "30 sec" if secs <= 30 else f"{math.ceil(secs / 60)} min"
    return {"secs": secs, "words": f"{kind}, {time_}" if kind else time_}


def _under(plan, heading):
    """What stands under this `##` heading of a plan."""
    found = re.search(rf"(?msi)^## {heading}[ \t]*$(.*?)(?=^## |\Z)", plan or "")
    return found[1] if found else ""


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
