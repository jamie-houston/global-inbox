"""What the inbox asked of its person, and what came out, per day (`task-session asked`, the panel "Your side"). Worked out from the record's lines
each time, and nothing is kept. Only numbers come out. A private line has no words in the record, so none are read here."""
import datetime
import re
import statistics

from core import cards as record_cards
from core import record, said, topics

WPM = 200  # reading speed the minutes are worked out with
TAKE_IN = 60  # seconds: a step ticked by a `step` line this soon after the line that filed it was done before, as its topic moved in


def day_of(ts):
    """The local date of a line's time."""
    return ts[:10]


def parts_of(plan):
    """The words of a plan that are open on screen: `## Parts` and `## Choices`, or all of it when it isn't written so (`inParts`, core/plan.js)."""
    def split(text, depth):
        out, code = [[None, []]], False
        for line in text.split("\n"):
            if re.match(r"\s*```", line):
                code = not code
            m = None if code else re.match(rf"#{{{depth}}}\s+(.*?)\s*$", line)
            if m:
                out.append([m[1], []])
            else:
                out[-1][1].append(line)
        return [(head, "\n".join(lines).strip()) for head, lines in out]

    def fits(parts, choices):
        above, found = split(parts, 3)[0][1], split(parts, 3)[1:]
        if above or not found:
            return False
        if choices is None:
            return True
        (_, before), *questions = split(choices, 3)
        answers = [[re.match(r"[-*]\s+(.+?)\s*$", l) for l in body.split("\n") if l.strip()] for _, body in questions]
        return not before and bool(questions) and all(len(a) >= 2 and all(a) and not any(re.search(r"(?i)\(recommended\b", m[1]) for m in a[1:]) for a in answers)

    top = split(plan, 2)
    parts, choices = ([body for head, body in top if head and head.lower() == name] for name in ("parts", "choices"))
    if len(parts) != 1 or len(choices) > 1 or not fits(parts[0], choices[0] if choices else None):
        return plan
    return "\n".join([parts[0], *choices])


def words_of(card):
    """How many words a card puts in front of the person before they answer. A mark such as `-` or `###` isn't one."""
    text = f"{card.get('text') or ''}\n{parts_of(card.get('plan') or '')}"
    return sum(1 for w in text.split() if any(c.isalnum() for c in w))


def kind_of(card):
    return "private" if card.get("private") else {"plan": "plan", "todo": "todo"}.get(card.get("ask"), "question")


def came_out(lines):
    """(when each step that is done was done, without those ticked as they were filed, when each topic that is finished was finished), by the rules of `core/topics.py`, as things stand now."""
    of = lambda ev: [e for e in lines if e["ev"] == ev]
    # A private line has only what is not words. A private topic still counts, under its id.
    topic = [{**e, "name": e["topic"]} if e["do"] == "new" and e.get("private") and not e.get("name") else e for e in of("topic")]
    messages = [{"text": "", "left": None, "result": None, **e} if e["ev"] == "said" else e for e in lines if e["ev"] in said.SAID]
    kept = topics.work(topic, of("session"), record_cards.fold(of("card") + of("card_end") + of("snooze")),
                       said.fold(sorted(messages, key=lambda e: e["at"])))
    filed = {}
    for e in topic:
        if e["do"] == "steps":
            for s in e.get("steps") or []:
                filed.setdefault(s["id"], e["at"])  # the first: a plan filed again brings no step in anew
    old = lambda t, s: t["fixes"].get(s["id"]) == (s["done"], True) and s["done"] - filed[s["id"]] <= TAKE_IN
    return ([s["done"] for t in kept.values() for s in t["steps"] if s["done"] and not old(t, s)],
            [t["finished"] for t in kept.values() if t["finished"]])


def count(rows, now, days=7, own=None, moved=None):
    """`rows`: the record's lines. `now`: a datetime with its zone. `own`: the project whose cards are about the inbox itself.
    `moved`: the day older cards came into the record from elsewhere, if they did: only those of a later day were all asked on it. -> the last `days` days, oldest first, today last, what is still open, and
    one sentence or None."""
    skipped = {i for i, _ in record.State(rows).skipped}
    lines = [e for i, e in enumerate(rows) if i not in skipped]
    today = now.date()
    note = lambda day: "" if not moved or day > moved else "older cards moved in that day" if day == moved else "from before the record had cards"
    out = {day: {"day": day, "asked": 0, "kinds": {"plan": 0, "question": 0, "todo": 0, "private": 0}, "sent_again": 0, "own": 0, "words": 0,
                 "answered": 0, "wait": None, "steps": 0, "topics": 0, "clean": not note(day), "note": note(day)}
           for day in ((today - datetime.timedelta(days=n)).isoformat() for n in range(days - 1, -1, -1))}
    asked, ended, waits = {}, {}, {}
    for e in lines:
        if e["ev"] == "card" and e["id"] not in asked:
            asked[e["id"]] = e
            d = out.get(day_of(e["ts"]))
            if d:
                d["asked"] += 1
                d["kinds"][kind_of(e)] += 1
                d["own"] += own is not None and e.get("project") == own
                d["words"] += 0 if e.get("private") else words_of(e)
        elif e["ev"] == "card_end" and e["card"] in asked:
            first = e["card"] not in ended
            ended[e["card"]] = e["how"]
            d = out.get(day_of(e["ts"]))
            if d and first and e["how"] == "replaced":
                d["sent_again"] += 1
            if d and first and e["how"] == "answered":
                d["answered"] += 1
                waited = datetime.datetime.fromisoformat(e["ts"]) - datetime.datetime.fromisoformat(asked[e["card"]]["ts"])
                waits.setdefault(d["day"], []).append(max(waited.total_seconds(), 0) / 60)
    for found, key in zip(came_out(lines), ("steps", "topics")):
        for at in found:
            d = out.get(datetime.datetime.fromtimestamp(at, now.tzinfo).date().isoformat())
            if d:
                d[key] += 1
    for d in out.values():
        d["minutes"] = round(d.pop("words") / WPM)
        d["wait"] = round(statistics.median(waits[d["day"]])) if d["day"] in waits else None
    still = [c["ts"] for ident, c in asked.items() if ident not in ended]
    *before, last = out.values()
    others = [d["asked"] for d in before if d["clean"]]
    sentence = ("Nothing asked of you today." if not last["asked"] else
                "More asked today than on any day this week." if others and max(others) and last["asked"] > max(others) else None)
    return {"as_of": now.isoformat(timespec="seconds"), "days": list(out.values()),
            "open": {"n": len(still), "oldest": day_of(min(still)) if still else None}, "sentence": sentence}
