"""The dated notes a review leaves in the vault, for the list of jobs: when, its one line and the note's name. Only the folders a job's words
name are read, never a private one. The Mac reads its own review's; Hermes installs this file beside `jobslist.py` and reads the others."""
import glob
import os
import re
from datetime import date, datetime

MOST, LINE, BYTES = 60, 220, 40_000  # notes a job, characters of a line, bytes of a note that are read
NEVER = "private"
SAID = re.compile(r"^\**In one line:?\**:?\s*(.+)$", re.M | re.I)


def allowed(vault, path):
    """Is `path` inside the vault and in no private folder, also by where a link leads?"""
    inside = os.path.relpath(os.path.realpath(path), os.path.realpath(vault))
    return not inside.startswith("..") and NEVER not in (part.casefold() for part in inside.split(os.sep))


def sentence(text, heading=""):
    """The note's "In one line", else the first sentence under the heading named for it, else nothing."""
    found = SAID.search(text)
    if not found and heading:
        found = re.search(rf"^#+[^\n]*?{re.escape(heading)}[^\n]*\n(?:[ \t]*\n)*(?![#|])([^\n]+)", text, re.M | re.I)
    if not found:
        return ""
    words = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]|\[([^\]]*)\]\([^)]*\)", lambda m: m[1] or m[2] or "", found[1])
    words = re.sub(r"^(?:[-*>]|\d+[.)]) +|\*\*|`", "", words.strip())
    words = re.split(r"(?<=[.!?]) (?=[A-Z0-9])", words)[0]
    return words if len(words) <= LINE else f"{words[:LINE - 1]}…"


def read(vault, patterns, heading=""):
    """[{at, line, note}], newest first. `patterns`: where the notes are, from the vault's folder. `at`: noon of the date in the note's name,
    else when it was written. `note`: its path in the vault without `.md`."""
    out, vault = {}, os.path.expanduser(vault or "")  # the setting often starts at the home folder
    for pattern in patterns if vault and isinstance(patterns, list) else []:
        parts = str(pattern).split("/")
        if not parts[0] or ".." in parts or NEVER in (p.casefold() for p in parts):
            continue
        for path in glob.glob(os.path.join(glob.escape(vault), pattern)):
            if not path.endswith(".md") or not allowed(vault, path):
                continue
            try:
                day = re.search(r"\d{4}-\d\d-\d\d", os.path.basename(path))
                at = datetime.combine(date.fromisoformat(day[0]), datetime.min.time().replace(hour=12)) if day else None
                at = int(at.timestamp() if at else os.path.getmtime(path))
                with open(path, encoding="utf-8", errors="replace") as f:
                    out[path] = {"at": at, "line": sentence(f.read(BYTES), heading), "note": os.path.relpath(path, vault)[:-3]}
            except (OSError, ValueError):
                continue
    return sorted(out.values(), key=lambda n: n["at"], reverse=True)[:MOST]
