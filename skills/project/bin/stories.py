"""A project's story table, read one way by `route` and by `task-session topic take-in`. In the skill's folder, so that
Hermes, which has the skills and no `core/` for them, has it too."""
import os
import re

STEP = re.compile(r"^(needs-[a-z]+|built, not tried|planned|in-progress|partial|verified|reviewed|committed|deployed|done|reverted)\b")


def read(path):
    if not os.path.exists(path):
        return ""
    with open(path) as f:
        return f.read()


def section(text, heading):
    m = re.search(r"^## " + re.escape(heading) + r"[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def rows(text):
    """Table rows as cell lists, without header and separator rows."""
    out = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        if re.match(r"^\|[\s:|-]+\|?$", line):
            out = out[:-1]
            continue
        out.append([c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))])
    return out


def table(stories):
    """(the file that has the table, [(story note, its row's cells, its status without markdown, or None if none can be read)]).
    `stories`: the folder. The table is `ledger.md`'s, or else the index's under `## Stories`."""
    ledger = f"{stories}/ledger.md"
    source = ledger if os.path.exists(ledger) else f"{stories}/README.md"
    out = []
    for r in rows(read(ledger) or section(read(source), "Stories")):
        link = next((m.group(1) for c in r for m in [re.search(r"\[\[([^\]|\\]+)", c)] if m), None)
        if link:
            out.append((link, r, next((c for c in (re.sub(r"[*`]", "", c) for c in r) if STEP.match(c)), None)))
    return source, out
