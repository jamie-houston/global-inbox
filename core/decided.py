"""A project's `decisions.md`: what is decided and still counts, by subject, one line each: what, who said it, when, where. This reads it, finds what is
nearest to a question, and changes it. The file is the one home of a decision and is read each time; only how an answer was dealt with is in the record
(`written`, `nothing` in `core/said.py`)."""
import collections
import fcntl
import math
import os
import re

NAME = "decisions.md"
HEADING = re.compile(r"(#{2,6})[ \t]+(.+?)[ \t#]*$")
ITEM = re.compile(r"[-*+][ \t]+")
WAS = " (was: "
LONG = 300  # letters of a line in a note before it is looked at by its sentences
SHOWN = 240  # letters of one that is printed
WORD = re.compile(r"[^\W_]+")
SMALL = frozenset("""a about after all already also an and any are as at be been before but by can could decide decided did do does for from get gets given go goes had has have
how i if in into is it its just may me my need needs no not now of on one only or our out over per say says she should so some still than that the their them then there these they this
to too up us use used want wants was we were what when where which who whom whose why will with would yes you your""".split())


def start(name, year):
    """A file that wasn't there yet."""
    return f"---\ntype: note\n---\n\n# Decisions: {name}\n\nWhat counts now, one line each: what, who, when, where. A change takes the line's place and keeps \"(was: …)\".\n\nDates are {year} unless said.\n"


def rows(text):
    """[(first line, last line, its heading, its words)] of every decision, lines counted from 0: an item with the lines that belong to it, or a row of a table."""
    out, heading, lines, code = [], "", text.split("\n"), False
    head = re.match(r"---\n.*?\n---[ \t]*(\n|\Z)", text, re.S)
    first = head[0].count("\n") if head else 0
    for n, line in enumerate(lines):
        if n < first:
            continue
        if line.lstrip().startswith("```"):
            code = not code
        bare = line.strip()
        if code or not bare:
            continue
        named = HEADING.match(line)
        if named:
            heading = named[2]
        elif ITEM.match(bare):
            out.append((n, n, heading, ITEM.sub("", bare, count=1)))
        elif bare.startswith("|"):
            if not re.fullmatch(r"[|:\-\s]+", bare) and not re.fullmatch(r"\s*\|[|:\-\s]+", lines[n + 1] if n + 1 < len(lines) else ""):  # not the names on top
                out.append((n, n, heading, " | ".join(c.strip() for c in bare.strip("|").split("|"))))
        elif line[0] in " \t" and out and out[-1][1] == n - 1:
            out[-1] = (out[-1][0], n, heading, f"{out[-1][3]} {bare}")
    return out


def headings(text):
    """[(line, counted from 1, the heading)]"""
    return [(n, m[2]) for n, line in enumerate(text.split("\n"), 1) for m in [HEADING.match(line)] if m]


# --- the whole of it, as the page draws it

SUBJECT = re.compile(r"##[ \t]+(.+?)[ \t#]*$")
SOURCE = re.compile(r"(?i)\d\d-\d\d|\bnotes? \d|\bplans? \d|(?:^|[,;(])\s*(?:on |in )?(?:card|sheet|chat|desk|index)\b")  # a last sentence with one of these says who said it
CELL = re.compile(r"(?<!\\)\|(?![^\[\]]*\]\])")  # not the bar in `\|` or in a [[note|its words]]


def parts(words):
    """A line by what it says, who said it (its last sentence, if that names a day, a note or a card) and what it was."""
    was = ""
    old = re.search(r"\s*\(was: (.*?)\)\.?\s*$", words)
    if old:
        words, was = words[:old.start()], old[1]
    *said, last = re.split(r'(?<=[.?!"”)])\s+', words)
    src = last if said and SOURCE.search(last) else ""
    return {"words": " ".join(said) if src else words, "src": src, "was": was}


def page(text):
    """(how many decisions, [{name, n, items}]): every line and table once, by subject (`##`), in the file's order. An item is a decision
    ({words, src, was}), a smaller heading ({smaller}), a table ({head, rows}) or other words as they are written ({text}). What stands before the
    first subject has no name."""
    lines = text.replace("\r", "").split("\n")
    head = re.match(r"---\n.*?\n---[ \t]*(\n|\Z)", text.replace("\r", ""), re.S)
    n = head[0].count("\n") if head else 0
    subjects, titled = [{"name": "", "items": []}], False
    cells = lambda line: [c.strip() for c in CELL.split(line.strip().removeprefix("|").removesuffix("|"))]
    dashes = lambda line: bool(re.fullmatch(r"\s*\|[|:\-\s]+", line))
    starts = lambda line: not line.strip() or HEADING.match(line) or ITEM.match(line.strip()) or re.match(r"\d+[.)][ \t]", line.strip()) or line.lstrip().startswith(("|", "```"))
    while n < len(lines):
        line, bare, items = lines[n], lines[n].strip(), subjects[-1]["items"]
        n += 1
        item = ITEM.match(bare) or re.match(r"\d+[.)][ \t]+", bare)
        if not bare:
            continue
        if re.match(r"#[ \t]", line):
            if titled:  # the first title is the page's own; a later one is a line of the file
                items.append({"smaller": bare[1:].strip()})
            titled = True
            continue
        if SUBJECT.match(line):
            subjects.append({"name": SUBJECT.match(line)[1], "items": []})
        elif HEADING.match(line):
            items.append({"smaller": HEADING.match(line)[2]})
        elif bare.startswith("```"):
            end = next((i for i in range(n, len(lines)) if lines[i].strip().startswith("```")), len(lines) - 1)
            items.append({"text": "\n".join(lines[n - 1:end + 1])})
            n = end + 1
        elif bare.startswith("|"):
            block = [line]
            while n < len(lines) and lines[n].strip().startswith("|"):
                block.append(lines[n])
                n += 1
            named = len(block) > 1 and dashes(block[1])
            items.append({"head": cells(block[0]) if named else [], "rows": [cells(row) for row in block[2 if named else 0:]]})
        elif item:
            words = [bare[item.end():] if item.re is ITEM else bare]  # a number stays: a wrapped line may begin with a year
            while n < len(lines) and lines[n][:1] in " \t" and not starts(lines[n]):
                words.append(lines[n].strip())
                n += 1
            said = " ".join(words)
            items.append({**parts(said), **({"line": " ".join(said.split())} if item.re is ITEM else {})})  # `line`: all of it, to change it by
        else:
            words = [bare]
            while n < len(lines) and not starts(lines[n]):
                words.append(lines[n].strip())
                n += 1
            items.append({"text": "\n".join(words)})
    for s in subjects:
        s["n"] = sum(1 if "words" in i else len(i.get("rows", ())) for i in s["items"])
    if not subjects[0]["items"]:
        del subjects[0]
    return sum(s["n"] for s in subjects if s["name"].lower() != "open"), subjects


def line_with(text, name):
    """The words of the line that names this card, or None."""
    return next((words for _, _, _, words in rows(text) if re.search(rf"(?<![\w:-]){re.escape(name)}(?![\w:-])", words)), None)


def owes(card, answer):
    """Must what came of this answer be written down before it is dealt with? Not of a thing to try, of a plan that was only approved, or of an answer that code carries out."""
    if card.get("ask") in ("todo", "send") or card.get("change"):
        return False
    return card.get("ask") != "plan" or not re.fullmatch(r"(?i)\s*(approved?|yes|ok(ay)?)[.!]?\s*", answer or "")


def questions(plan):
    """What a plan asks under its `## Choices`: each `### ` there."""
    return re.findall(r"(?m)^### (.+?)[ \t]*$", "".join(re.findall(r"(?msi)^## Choices[ \t]*$(.*?)(?=^## |\Z)", plan or "")))


# --- the nearest lines

def tokens(text):
    """The words that say something, in one form: a plural counts as its singular."""
    found = (w for w in WORD.findall(text.lower().replace("’", "'").replace("'s", "")))
    return {re.sub(r"(?<=[a-z]{3})(?:(?<=[^s])s|(?<=[sx])es)$", "", w) for w in found if w not in SMALL and (len(w) > 1 or w.isdigit())}


def pieces(text):
    """A long line by its sentences, as one word of a whole paragraph says little."""
    return [text] if len(text) <= LONG else [p for p in re.split(r"(?<=[.!?])\s+", text) if p]


def weights(texts):
    """How much a word says: the fewer of these lines have it, the more."""
    had = collections.Counter(w for t in texts for w in t)
    return lambda w: math.log(1 + (1 + len(texts)) / (1 + had[w]))


def nearest(question, groups):
    """`groups`: [(how many at most, [(where, words)])]. For each the nearest to the question, best first: [(where, words)]. Only words count: whoever asks reads them and decides."""
    asked = tokens(question)
    found = [[(where, p, tokens(p)) for where, words in lines for p in pieces(words)] for _, lines in groups]
    weigh = weights([t for lines in found for _, _, t in lines])
    whole = sum(map(weigh, asked)) or 1
    out = []
    for (most, _), lines in zip(groups, found):
        near = []
        for where, words, has in lines:
            same = asked & has
            share = sum(map(weigh, same)) / whole
            if share >= (0.2 if len(same) > 1 else 0.34):
                near.append((-share + 0.002 * min(len(has), 50), len(near), where, words))
        best, seen = [], set()
        for _, _, where, words in sorted(near):
            if where not in seen and words not in seen and len(best) < most:
                seen |= {where, words}
                best.append((where, words if len(words) <= SHOWN else words[:SHOWN].rpartition(" ")[0] + "…"))
        out.append(best)
    return out


def stale(old, new, lines, most=5):
    """Which of these [(where, words)] still say what `old` said and `new` doesn't: they have what was taken out, and are about the same."""
    before, now = tokens(old), tokens(new)
    gone, same = before - now, before & now
    if not gone or not same:
        return []
    out = []
    for where, words in lines:
        for piece in pieces(words):
            has = tokens(piece)
            if gone & has and len(same & has) * 2 >= len(same):
                out.append((-len(same & has) - len(gone & has), len(out), where, piece[:SHOWN]))
                break
    return [(where, words) for _, _, where, words in sorted(out)[:most]]


# --- changing it

def day(text, at):
    """A date as this file writes it: short while the file says which year its dates are."""
    year = re.search(r"(?m)^Dates are (\d{4}) unless", text)
    return f"{at:%m-%d}" if year and year[1] == f"{at:%Y}" else f"{at:%Y-%m-%d}"


def sentence(words):
    return words if words.endswith((".", "!", "?", ".)", "!)", "?)", ".”", '."')) else words + "."


class NotOne(Exception):
    """The old line wasn't found, or more than one was: `found` has them."""

    def __init__(self, found):
        super().__init__("no line has these words" if not found else f"{len(found)} lines have these words")
        self.found = found


def added(text, line, heading):
    """The file with this line as the last one under the heading, which is made if it isn't there. A line that is there already isn't added."""
    lines = text.rstrip("\n").split("\n")
    if line in lines:
        return text
    heading = " ".join(heading.lstrip("# ").split())
    at = next((n - 1 for n, h in headings(text) if h.lower() == heading.lower()), None)
    if at is None:
        return "\n".join([*lines, "", f"## {heading}", "", line, ""])
    end = next((n for n in range(at + 1, len(lines)) if HEADING.match(lines[n])), len(lines))  # a smaller one too: below it the line would be of that one
    while not lines[end - 1].strip():
        end -= 1
    beside = [] if re.match(r"\s*[-*+][ \t]|[ \t]+\S", lines[end - 1]) else [""]  # after a table or a heading a list needs an empty line
    return "\n".join([*lines[:end], *beside, line, *lines[end:], ""])


def without_was(words):
    """A line without what it was before: the "(was: …)" to its own closing bracket."""
    at = f" {words}".find(WAS)
    if at < 0:
        return words
    open_, end = 0, at
    for end in range(at, len(words)):
        open_ += {"(": 1, ")": -1}.get(words[end], 0)
        if words[end] == ")" and not open_:
            break
    return " ".join((words[:at] + words[end + 1:]).split())


def says_now(words, part):
    """Has this line these words in what counts now, or is it the whole line? Not only in what it was: the same change typed twice would lose that."""
    words = words.lower()
    return part in without_was(words) or 0 <= words.find(part) < words.find(WAS)


def replaced(text, part, line, whole=False):
    """(the file with this line in the place of the one item that has `part`, the old one's words). Raises `NotOne`.
    `whole`: `part` is the whole line as it was on a screen, to the letter."""
    part = " ".join(part.split())
    part = part if whole else part.lower()
    lines = text.split("\n")
    found = [r for r in rows(text) if part and (" ".join(r[3].split()) == part if whole else says_now(r[3], part)) and not lines[r[0]].lstrip().startswith("|")]
    if len(found) != 1:
        raise NotOne([(first + 1, words) for first, _, _, words in found])
    first, last, _, words = found[0]
    old = without_was(words)
    indent = re.match(r"\s*", lines[first])[0]
    return "\n".join([*lines[:first], f"{indent}{line}{WAS}{old})", *lines[last + 1:]]), old


def content(path):
    """Its text, or None if there is no such file."""
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def change(path, lock, how):
    """Write what `how(the text or None)` gives, (text, more), and return `more`. One at a time on this machine; Obsidian and Syncthing know no lock, so it is read again just
    before it is put there, and done over if somebody was in between. Whole or not at all."""
    with open(lock, "a") as turn:
        fcntl.flock(turn, fcntl.LOCK_EX)
        tmp = os.path.join(os.path.dirname(path), f".syncthing.{os.path.basename(path)}.tmp")  # never synced
        for _ in range(20):
            before = content(path)
            text, more = how(before)
            if text == before:
                return more
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            if content(path) == before:
                os.replace(tmp, path)
                return more
        os.remove(tmp)
        raise OSError(f"{path} keeps changing")
