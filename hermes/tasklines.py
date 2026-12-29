"""Vault task lines — the one parser (global-inbox).

A task is a top-level checkbox line carrying a context, in any note outside private/
(inside `## Backlog` an untagged one is still returned, so it is counted rather than lost):

    - [ ] <title> — @<context> · m.<N> · [notes] [#topic …] [⏫|🔼|🔽] [📅 YYYY-MM-DD]

Done is `- [x] … ✅ YYYY-MM-DD`; promoted to Todoist is `- [>] … → in Todoist YYYY-MM-DD`.
The old shape (`- <title> — @context · m.30 ·`, no checkbox, `~~…~~` when closed) is still read
inside a `## Backlog` section, so a line no writer has converted stays visible; nothing writes it.

Emoji fields count only at the end of the line, as in the Obsidian Tasks plugin. #tags count
anywhere. Fenced code blocks are skipped. Ids are a hash of note path + title, so adding fields
or a checkbox to a line keeps its id.

Notes skipped: private/, _archive/, _templates/, _attachments/, dot-folders, and project notes
whose status is someday or done (their tasks are parked; Obsidian still shows them).

Used by what-now.py, todoist-ops.py, task-completion-sweep.py (done_items) and dashboard-build.py.
"""
import hashlib
import os
import re

CONTEXTS = ("home", "errands", "phone", "computer", "driving", "online", "waiting")
MINUTES = {"m.10": 10, "m.30": 30, "m.60": 60, "m.240": 240}
NOTE_PRIO = {"high": 1, "med": 2, "low": 3}
AREA_NAMES = ("home", "work", "personal", "family", "financial")
HUBS = {"home": "Home", "work": "Work", "personal": "Personal", "family": "Family", "financial": "Financial"}
SKIP_DIRS = {"private", "_archive", "_templates", "_attachments"}
PARKED = ("someday", "done")

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
LINE = re.compile(r"^- (?:\[(.)\] )?(.*)$")
TAG_CTX = re.compile(r"@(" + "|".join(CONTEXTS) + r")\b")
TAG_MIN = re.compile(r"\bm\.(10|30|60|240)\b")
TAG_START = re.compile(r"\s+—\s+@(" + "|".join(CONTEXTS) + r")\b")
TOPIC = re.compile(r"(?<!\S)#([A-Za-z][\w/-]*)")
FIELD = re.compile(r"\s+(#[A-Za-z][\w/-]*|[🔺⏫🔼🔽⏬]️?|[📅✅❌⏳🛫➕]️?\s*\d{4}-\d{2}-\d{2})\s*$")
PRIO_EMOJI = {"🔺": 1, "⏫": 1, "🔼": 2, "🔽": 3, "⏬": 3}


def frontmatter(text):
    if not text.startswith("---"):
        return {}
    block = text.split("---", 2)[1] if text.count("---") >= 2 else ""
    return {k.strip(): v.strip().strip('"') for k, v in
            (l.split(":", 1) for l in block.splitlines() if ":" in l and not l.startswith((" ", "\t")))}


def title_of(text):
    """Item title: the line minus checkbox, bold and everything from the tag on."""
    m = TAG_START.search(text)
    return (text[:m.start()] if m else text).replace("**", "").strip()


def item_id(rel, title):
    return "b" + hashlib.sha1(f"{rel}\n{title}".encode()).hexdigest()[:10]


def fields(text):
    """(priority, due) from the trailing Tasks-plugin fields; None when absent."""
    prio = due = None
    while (m := FIELD.search(text)):
        tok = m[1]
        if tok[0] in PRIO_EMOJI:
            prio = prio or PRIO_EMOJI[tok[0]]
        elif tok[0] == "📅":
            due = due or tok[-10:]
        text = text[:m.start()]
    return prio, due


def done_date(text):
    """The trailing ✅ YYYY-MM-DD, or None."""
    while (m := FIELD.search(text)):
        if m[1][0] == "✅":
            return m[1][-10:]
        text = text[:m.start()]
    return None


def body_lines(text):
    """Yield (line index, line, in_backlog) for every line outside fenced code and headings."""
    in_backlog, fence = False, None
    for i, line in enumerate(text.split("\n")):
        f = FENCE.match(line)
        if fence:  # inside a code block until a bare fence of the same kind, at least as long
            if f and f[1][0] == fence[0] and len(f[1]) >= len(fence) and not f[2].strip():
                fence = None
            continue
        if f and not (f[1][0] == "`" and "`" in f[2]):  # "```` ```tasks ````" is inline code
            fence = f[1]
            continue
        if line.startswith("## "):
            in_backlog = line.startswith("## Backlog")  # some carry a suffix: "## Backlog (not yet actionable …)"
            continue
        yield i, line, in_backlog


def open_lines(text):
    """Yield (line index, text after the checkbox) for every open task line in a note."""
    for i, line, in_backlog in body_lines(text):
        m = LINE.match(line)
        if not m:
            continue
        box, rest = m[1], m[2]
        if box == " " and (in_backlog or TAG_CTX.search(rest)):
            yield i, rest  # an untagged line in a backlog is counted by the caller, as before
        elif box is None and in_backlog and not rest.startswith("~~"):
            yield i, rest  # old shape


def area_of(rel, fm):
    parts = rel.split(os.sep)
    if fm.get("area"):
        return fm["area"]
    if len(parts) > 2 and parts[0] in ("areas", "resources") and parts[1] in AREA_NAMES:
        return parts[1]
    return None


def notes(vault):
    """(path, rel, frontmatter, text) for every note that may hold tasks."""
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]  # walk order as before
        for f in sorted(files):
            if not f.endswith(".md"):
                continue
            path = os.path.join(root, f)
            text = open(path, encoding="utf-8").read()
            if "- " not in text:
                continue
            fm = frontmatter(text)
            if fm.get("type") == "project" and fm.get("status") in PARKED:
                continue
            yield path, os.path.relpath(path, vault), fm, text


def is_hub(rel):
    parts = rel.split(os.sep)
    return len(parts) == 3 and parts[0] == "areas" and HUBS.get(parts[1]) == parts[2][:-3]


def items(vault):
    """Every open vault task as (path, line index, item dict)."""
    for path, rel, fm, text in notes(vault):
        for idx, line in open_lines(text):
            ctx, mins = TAG_CTX.search(line), TAG_MIN.search(line)
            prio, due = fields(line)
            title = title_of(line)
            yield path, idx, {
                "id": item_id(rel, title), "source": "backlog", "title": title,
                "context": ctx[1] if ctx else None, "minutes": int(mins[1]) if mins else None,
                "priority": prio or NOTE_PRIO.get(fm.get("priority"), 4), "due": due,
                "target": fm.get("target") or None,
                "status": fm.get("status") or ("hub" if is_hub(rel) else "note"),
                "area": area_of(rel, fm), "note": os.path.basename(rel)[:-3],
                "project": fm.get("todoist-label") or None, "topics": TOPIC.findall(line),
            }


def done_items(vault):
    """Every ticked vault task as (path, title, done date): a tagged `- [x] … ✅ YYYY-MM-DD` line."""
    for path, _, _, text in notes(vault):
        for _, line, _ in body_lines(text):
            m = LINE.match(line)
            if m and m[1] in ("x", "X") and TAG_CTX.search(m[2]) and (d := done_date(m[2])):
                yield path, title_of(m[2]), d


def find(vault, iid):
    """(path, lines, line index, item, frontmatter) for an open task id, or None."""
    for path, idx, it in items(vault):
        if it["id"] == iid:
            text = open(path, encoding="utf-8").read()
            return path, text.split("\n"), idx, it, frontmatter(text)
    return None
