"""The buttons at the left of Overview: `buttons.json` beside the views. It holds their order and nothing else, each entry a fixed list's
key or a saved view's name, so no view has a copy of itself here. No file: the starting row. A file that doesn't read is never written over."""
import json
import os

from core import mixes

FIXED = {"topics": "Overview", "sessions": "Sessions", "tasks": "Tasks", "messages": "Messages", "mail": "Mail", "jobs": "Jobs"}
START = list(FIXED)
HOME = "topics"  # Overview: always there


def key_of(name):
    """The fixed list this name means, or None. A fixed list wins over a view of the same name."""
    return next((k for k, label in FIXED.items() if name in (k, label)), None)


def read(path):
    """(the row, why it is the starting one though there is a file)."""
    try:
        with open(path, encoding="utf-8") as f:
            there = json.load(f)
        if not isinstance(there, list) or not all(isinstance(e, str) for e in there):
            raise ValueError("it is not a list of names")
    except FileNotFoundError:
        return list(START), None
    except (OSError, ValueError):
        return list(START), f"Can't read your buttons ({os.path.basename(path)} doesn't read), so these are the starting ones."
    row = list(dict.fromkeys(there))
    return (row if HOME in row else [HOME, *row]), None


def shown(row, views):
    """Without the entries whose view is gone."""
    return [e for e in row if e in FIXED or e in views and not key_of(e)]


def write(path, row):
    """The starting row is no file, so that a list a later version starts with shows too."""
    if row != START:
        mixes.write(path, row)
    elif os.path.lexists(path):
        os.remove(path)


def follow(path, before, after):
    """The views were `before` and are `after`: a renamed one keeps its button, a deleted one loses it."""
    row, why = read(path)
    gone, new = [n for n in before if n not in after], [n for n in after if n not in before]
    if why or not gone or not os.path.lexists(path):
        return
    name = new[0] if len(gone) == len(new) == 1 and not key_of(new[0]) else None
    made = [name if e in gone and e not in FIXED else e for e in row]
    made = [e for e in made if e is not None]
    if made != row:
        write(path, made)
