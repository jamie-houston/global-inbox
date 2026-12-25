"""The list `task-session topic take-in` prints from a project's story table, and reads back corrected.
Reads nothing itself: the rows, the notes' texts and what is on a topic already are handed in."""
import re

from core import settings, topics

COLUMNS = ("Story", "Topic", "In a line", "Ticked", "Blocked, or why left out", "Status now")
FINISHED = ("done", "reverted", "shipped", "dropped")
ASIDE = ("parked", "shelved", "superseded")
WAIT = {"reviewed": "release", "deployed": "check", "built, not tried": "check"}  # all that only wait for that share a topic
TICKED = {"planned": "plan", "in-progress": "plan", "partial": "plan", "verified": "plan chunks", "committed": "plan chunks",
          "reviewed": "plan chunks review", "deployed": "plan chunks review release", "built, not tried": "plan chunks review release"}
STATUS = re.compile(rf"^(needs-[a-z]+|{'|'.join(map(re.escape, [*TICKED, *FINISHED, *ASIDE]))})\b")
TICKS = ("plan", "chunks", "build", *topics.CLOSING)


def plain(s):
    """What a cell can hold, without markdown."""
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s or "")
    return " ".join(re.sub(r"[*`]", "", s).replace("|", "/").split())


def status(cells):
    """(its word or None, the cell) of a row, also for the words `route` doesn't know: they say a story is over, or put aside. Any cell may begin
    with such a word ("dropped flags come back"), so a row is over or aside only if no cell says it is open."""
    found = [(m[1], c) for c in map(plain, cells) for m in [STATUS.match(c)] if m]
    return next((f for f in found if f[0] not in FINISHED + ASIDE), found[0] if found else (None, ""))


def titled(note, text, cells):
    """(a topic's name in words, its line): from the note's title, `NN: Name: the line`; else from the file's name."""
    head = re.search(r"(?m)^# +(.+)$", text)
    title = re.sub(r"^\d+[a-z]?\s*[—–:.-]+\s*", "", plain(head[1])) if head else ""
    title = title or re.sub(r"^\d+[a-z]?-", "", note).replace("-", " ").capitalize()
    name, _, line = title.partition(": ")
    one = re.search(r"(?m)^\*\*In one line:\*\* *(.+)$", text)
    what = next((plain(cells[i + 1]) for i, c in enumerate(cells[:-1]) if "[[" in c), "")
    line = line or (plain(one[1]) if one else "" if STATUS.match(what) else what)
    return name, topics.one_line(line, 100)


def listing(project, rows, texts, kept, closing, name_of, stuck=()):
    """The list. `rows`: [(note, cells)]; `texts`: {note: its text}; `kept`: {note: the topic it is on}; `closing`: the closing steps the
    project has; `name_of`: what a topic's words make its name; `stuck`: the open stories whose topic is done."""
    out, used, finished, unread = [], {}, 0, []
    waiting = [WAIT.get(status(c)[0]) for n, c in rows if n not in kept]
    group = {k: f"{project.replace('-', ' ').capitalize()} waiting for {'release' if k == 'release' else 'a check'}"
             for k in ("release", "check") if waiting.count(k) > 1}
    for note, cells in rows:
        word, cell = status(cells)
        if word in FINISHED:
            finished += 1
            if word not in ("done", "reverted"):  # the two `route` knows
                unread.append(note)
            continue
        name, line = titled(note, texts.get(note, ""), cells)
        ticked, why = TICKED.get(word, ""), ""
        if note in stuck:
            name, line, ticked, why = "?", "", "(kept)", f"on {kept[note]}, which is done: task-session topic reopen {kept[note]}"
        elif note in kept:
            name, line, ticked = kept[note], "", "(kept)"
        elif word in ASIDE:
            name, line, why = "-", "", word
        elif not word:
            name = "?"
        elif WAIT.get(word) in group:
            name = group[WAIT[word]]
        else:
            base, n = name, 1
            while name_of(name) in used and used[name_of(name)] != note:
                n += 1
                name = f"{n} {base}"
            used[name_of(name)] = note
        out.append((note, name, line, ticked, why, topics.one_line(cell, 60)))
    row = lambda cells: "| " + " | ".join(cells) + " |"
    return "\n".join([
        f"{len(out)} stories to list, {finished} finished ones left out. Closing steps here: {', '.join(closing) or 'none'}.",
        *([f"Of the finished ones `route` can't read these, so look that they are: {', '.join(unread)}"] if unread else []),
        "Correct it, save it to a file, then: task-session topic take-in PROJECT --go FILE",
        f"Order the rows as the project's queue. One Topic name for stories that are one thing to {settings.owner()}. Topic `-` leaves a story out, and says why;",
        "`?` must be decided. Ticked: plan, the numbers of the chunks done (or chunks), review, release, check. Names and lines reach the phone:",
        "no person's name, nothing on health or money beyond the story's title.",
        "", row(COLUMNS), row(["---"] * len(COLUMNS)), *map(row, out)])


def read_list(text):
    """[{note, topic, line, ticked, why}] of a corrected list."""
    out = []
    for line in text.splitlines():
        if not line.startswith("|") or re.match(r"^\|[\s:|-]+\|?$", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        note = cells[0].strip("[]`")
        if note != COLUMNS[0]:
            cells += [""] * (5 - len(cells))
            out.append({"note": note, "topic": cells[1], "line": cells[2], "ticked": cells[3], "why": cells[4]})
    return out


def wrong(listed, rows, texts, kept):
    """What is wrong with the list, or None. `texts`: the notes there are."""
    seen, known = [r["note"] for r in listed], {*texts, *(n for n, _ in rows)}  # a row of the table may have no note yet
    for note in seen:
        if seen.count(note) > 1:
            return f"{note} is on it twice"
        if note not in known:
            return f"there is no story note {note!r} in this project"
    missing = [n for n, c in rows if status(c)[0] not in FINISHED and n not in seen and n not in kept]
    if missing:
        return f"not on the list: {', '.join(missing)}. Every open story is, with a topic or with `-` and why"
    for r in listed:
        if r["note"] in kept:
            continue
        if r["topic"] in ("", "?"):
            return f"{r['note']}: say its topic, or `-` and why it is left out"
        if r["topic"] == "-":
            if not r["why"]:
                return f"{r['note']} is left out: say why"
            continue
        bad = [w for w in r["ticked"].replace(",", " ").split() if not (w in TICKS or w.isdigit() or w == "-")]
        if bad:
            return f"{r['note']}: {bad[0]!r} is no step"
    return None


def ticks(words, steps):
    """The ids of these steps that the words tick. `steps`: a note's, with Plan. Raises ValueError with the word that names no chunk."""
    chunks = [s for s in steps if s.get("n") and not topics.closing_of(s)]
    out = set()
    for w in words.replace(",", " ").split():
        if w == "-":
            continue
        if w == "plan":
            hit = [s for s in steps if not s.get("n") and not topics.closing_of(s)]
        elif w == "chunks":
            hit = chunks
        elif w in topics.CLOSING:
            hit = [s for s in steps if topics.closing_of(s) == w]  # a project without that step: nothing to tick
        else:
            hit = [s for s in chunks if (s["words"] == "Build" if w == "build" else str(s["n"]) == w)]
            if not hit:
                raise ValueError(w)
        out |= {s["id"] for s in hit}
    return out
