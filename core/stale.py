"""The weekly look (`monthly-review stale`): what an AI should hold up against what came later. Code only, no AI: the open cards and
topics of each project with what marks them, and the lines that are newer. What is private is counted and never given. The look
itself: skills/orchestrator/references/stale-look.md."""
import datetime
import json
import re

from core import decided, reviews

ALIKE = 0.4  # this share of two cards' words in common, and they may ask the same
NEWS, NEWS_MOST, NEWS_LONG = 3 * 86400, 50, 500  # what came lately is given whole per project: this far back at least, this many, this long each
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DATE = re.compile(rf"\b(\d{{4}})-(\d\d)-(\d\d)\b|\b({'|'.join(MONTHS)})[a-z]*\.? (\d{{1,2}})\b|\b(\d{{1,2}}) ({'|'.join(MONTHS)})[a-z]*\b", re.I)


def kept(file=None):
    """{looked: {project: when}, rest: [what finds left unmarked twice were about, as `about` gives it]}."""
    try:
        with open(file or reviews.path("stale-look", "json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def keep(change, file=None):
    """`change(dict)` what is kept between two looks."""
    file = file or reviews.path("stale-look", "json")
    got = kept(file)
    change(got)
    with open(file, "w", encoding="utf-8") as f:
        json.dump(got, f)


def gone_by(text, today):
    """The dates in these words that are before today, as written. One with no year is of the year that puts it nearest to today."""
    out = []
    for m in DATE.finditer(text):
        try:
            if m[1]:
                day = datetime.date(int(m[1]), int(m[2]), int(m[3]))
            else:
                month, number = MONTHS.index((m[4] or m[7]).lower()[:3]) + 1, int(m[5] or m[6])
                day = min((datetime.date(today.year + n, month, number) for n in (-1, 0, 1)), key=lambda d: abs(d - today))
        except ValueError:
            continue
        if day < today:
            out.append(m[0])
    return out


def like(cards):
    """{card id: the ids of those with many of the same words}."""
    had = {c["id"]: decided.tokens(f"{c['text']} {c.get('summary', '')}") for c in cards}
    return {a: [b for b, y in had.items() if a != b and x and y and len(x & y) / len(x | y) >= ALIKE] for a, x in had.items()}


def look(projects, now, before=None):
    """`news`: the newest of `lines`, whatever card they are near, as an email's reply or a report can overtake a card in other words.
    `projects`: [{project, cards: [{id, key, text, summary, at, topic, done}], topics: [{title, about, stands, at}], lines:
    [(when, where, words)] decisions, answers and reports, read: [files], changed: when something was last new, private: how many}].
    A card's `until`: put off to then. Its `talk`: (when, question, reply), the last time the owner asked the desk about it and was told.
    `before`: what `kept` gave. A project with nothing new since its last look is left out; one with nothing open is too."""
    before = before or {}
    today, rest = datetime.date.fromtimestamp(now), set(before.get("rest", ()))
    out, quiet = [], []
    for p in projects:
        cards = [c for c in p["cards"] if c["id"] not in rest]
        open_topics = [t for t in p["topics"] if f"topic {t['title'].lower()}" not in rest]
        if not cards and not open_topics:
            continue
        last = before.get("looked", {}).get(p["project"], 0)
        # a day that went by is news too: what a card asks for may have passed with it
        passed = any(gone_by(c["text"], today) != gone_by(c["text"], datetime.date.fromtimestamp(last)) for c in cards) if last else False
        if p["changed"] <= last and not passed:
            quiet.append(p["project"])
            continue
        alike, listed = like(cards), []
        for c in cards:
            words = f"{c['text']} {c.get('summary', '')}"
            newer = [(datetime.date.fromtimestamp(at).isoformat(), where, line) for at, where, line in p["lines"] if at > c["at"]]
            [near] = decided.nearest(words, [(5, [(f"{day}, {where}", line) for day, where, line in newer])])
            marks = {"days_old": (today - datetime.date.fromtimestamp(c["at"])).days, "date_gone_by": gone_by(words, today),
                     "done_but_listed": c.get("done", False), "like": alike[c["id"]],
                     "newer": [f"{where}: {line}" for where, line in near],
                     "put_off_until": f"{datetime.datetime.fromtimestamp(c['until']):%Y-%m-%d %H:%M}" if c.get("until", 0) > now else None}
            at, asked, told = c.get("talk") or (0, "", "")
            if at > now - NEWS:
                marks["owner_was_told"] = f"{datetime.datetime.fromtimestamp(at):%Y-%m-%d %H:%M}: {asked} -> {told}"
            listed.append({**{k: c[k] for k in ("id", "text", "summary", "topic", "key") if c.get(k)},
                           "made": datetime.date.fromtimestamp(c["at"]).isoformat(), **{k: v for k, v in marks.items() if v}})
        topics = [{**{k: t[k] for k in ("title", "about", "stands")}, "days_quiet": (today - datetime.date.fromtimestamp(t["at"])).days} for t in open_topics]
        since = min(last or now, now - NEWS)
        news = [f"{datetime.datetime.fromtimestamp(at):%Y-%m-%d %H:%M}, {where}: {line[:NEWS_LONG]}" for at, where, line in sorted(p["lines"], reverse=True) if at > since]
        out.append({"project": p["project"], "read": p["read"], "cards": listed, "topics": topics, "news": news[:NEWS_MOST],
                    **({"private_left_out": p["private"]} if p["private"] else {})})
    return {"today": today.isoformat(), "projects": out, **({"nothing_new": quiet} if quiet else {})}


PART = re.compile(r"(?ms)^### (.+?)[ \t]*$\n(.*?)(?=^### |^## |\Z)")
ABOUT = re.compile(r"(?m)^About:[ \t]*(.+?)[ \t]*$")
AGAIN = " (second time)"


def about(words):
    """What an `About:` line names: {"1a2b3c", ...} for cards, {"topic its title"} for a topic."""
    kind, _, names = words.partition(" ")
    if kind.lower() == "topic":
        return {f"topic {names.strip().lower()}"}
    return set(re.findall(r"\w+", re.sub(r"(?i)\bcards?\b|\band\b", " ", words)))


def unquoted(note):
    """The titles of the finds that quote no line, or don't say what they are about."""
    section = re.search(r"(?ms)^## Parts[ \t]*$\n(.*?)(?=^## |\Z)", note)
    return [title for title, body in PART.findall(section[1] if section else "") if not ABOUT.search(body) or not re.search(r'["“][^"”]{4,}["”]', body)]


def moved_along(old, new, over=()):
    """The note of last time's look, whose card is still open, and this one's. Each part names what it is about in an `About:` line.
    `over`: the cards that are closed by now; a find about nothing else is left behind.
    -> (this one's note with last time's finds moved along, marked "second time", and what now rests)."""
    section = re.search(r"(?ms)^## Parts[ \t]*$\n(.*?)(?=^## |\Z)", new)
    found = lambda text: [(about((ABOUT.search(body) or [None, f"topic {title}"])[1]), title, body) for title, body in PART.findall(text)]
    mine, rest = found(section[1] if section else ""), set()
    for was, title, body in found(re.split(r"(?m)^## Parts[ \t]*$", old, maxsplit=1)[-1]):
        if was <= set(over):
            continue
        if title.endswith(AGAIN):  # left unmarked twice
            rest |= was
            mine = [m for m in mine if not m[0] <= was]
        elif any(m[0] & was for m in mine):  # found again, perhaps with a card more or less
            mine = [(ids, t.removesuffix(AGAIN) + AGAIN, b) if ids & was else (ids, t, b) for ids, t, b in mine]
        else:
            mine.append((was, title + AGAIN, body))
    parts = "".join(f"### {title}\n{body.strip()}\n\n" for _, title, body in mine)
    if section:
        return new[:section.start(1)] + "\n" + parts + new[section.end(1):], sorted(rest)
    return f"{new.rstrip()}\n\n## Parts\n\n{parts}", sorted(rest)
