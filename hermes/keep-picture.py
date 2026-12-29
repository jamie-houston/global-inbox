#!/usr/bin/env python3
"""A mock-up as it was when the owner said yes to it. `task-session` on the Mac runs this; no cron, no LLM.

    keep-picture.py take PAGE [--before SECONDS]   give what is in a mock-up of the dashboard's folder; it changes nothing
    keep-picture.py put                            keep the page that comes in, as base64

`put` comes after `take`, once the Mac has seen that the page may be kept here. The copy is kept-<first 12 of its sha256>.html in the same folder, read-only:
its name is what is in it, so nothing is ever written over it and the same picture is there once. `--before`: only if the page hasn't changed since then.
Prints JSON: {"file", "page" (base64)}, or {"why": "gone" | "big" | "changed"}."""
import base64
import hashlib
import json
import os
import re
import sys
import tempfile

PAGES = "/home/hermes/dashboard"
MOST = 5_000_000  # bytes


def name_of(data):
    return f"kept-{hashlib.sha256(data).hexdigest()[:12]}.html"


def keep(data):
    path = f"{PAGES}/{name_of(data)}"
    if os.path.exists(path):
        return
    fd, new = tempfile.mkstemp(prefix=".kept-", dir=PAGES)  # the server gives out no name that begins with a dot
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(new, 0o444)
        os.rename(new, path)
    except BaseException:
        os.unlink(new)
        raise


def take(page, before=None):
    if not re.fullmatch(r"mockup-[a-z0-9-]{1,100}\.html", page):
        return {"why": "gone"}
    try:
        with open(f"{PAGES}/{page}", "rb") as f:
            data = f.read(MOST + 1)
            at = os.fstat(f.fileno())
    except (FileNotFoundError, IsADirectoryError, PermissionError):  # one the dashboard can't open either
        return {"why": "gone"}
    if len(data) > MOST:
        return {"why": "big"}
    if before is not None and max(at.st_mtime, at.st_ctime) > before:  # ctime: also one that was copied in with an old date
        return {"why": "changed"}
    return {"file": name_of(data), "page": base64.b64encode(data).decode()}


def main(argv):
    if argv[:1] == ["put"]:
        data = base64.b64decode(sys.stdin.read().strip(), validate=True)
        if len(data) > MOST:
            return {"why": "big"}
        keep(data)
        return {"file": name_of(data)}
    page, rest = argv[1], argv[2:]
    before = float(rest[rest.index("--before") + 1]) if "--before" in rest else None
    return take(page, before)


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1:])))
