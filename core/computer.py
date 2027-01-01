"""What the Settings screen only reads: which numbered copy runs, whether there is a server, the sources' names and the release notes.
Nothing of an address, a key or a folder: the phone gets a part of it."""
import os
import re

# `settings` and `sources` only where they are asked about: the server has this file for the notes, and neither of those.

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def version():
    """The number `global-inbox install` gave the copy this runs from, or None: it is no installed copy (the server's, a checkout)."""
    found = re.search(r"/\.local/share/global-inbox/versions/(\d+)$", ROOT)
    return found.group(1) if found else None


def plain(line):
    """A line of the notes as the screens show it: without the marks of the file."""
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).replace("`", "").replace("**", "")


def news(most):
    """docs/whats-new.md as [{title, lines}], newest first as it is written; [] without the file."""
    try:
        with open(f"{ROOT}/docs/whats-new.md", encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return []
    return parse(text)[:most]


def parse(text):
    """The text of the notes as [{title, lines}]."""
    out = []
    for line in text.splitlines():
        if line.startswith("## "):
            out.append({"title": plain(line[3:].strip()), "lines": []})
        elif out and line.strip():
            out[-1]["lines"].append(plain(line.strip()))
    return out


def short():
    """What a machine says of itself to the hub, for the phone: no source's name, as one may be private."""
    from core import sources
    return {"version": version(), "sources": len(sources.configured()[0])}


def here():
    from core import settings, sources
    return {"version": version(), "server": not settings.alone(), "sources": [s.name for s in sources.configured()[0]]}
