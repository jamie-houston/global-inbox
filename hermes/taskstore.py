#!/usr/bin/env python3
"""The task store: the only file that knows Todoist's address and its key, and that gives out the ids of the areas and their
backlogs, from private.json (global-inbox). To swap Todoist, start here. Change a task with todoist-ops.py and read the list with
what-now.py; a script that needs one call of its own uses `http` or `pages`.

    taskstore.py get PATH SECONDS    one read for a shell script: prints Todoist's answer. Exits 3 with no key, 1 if the read failed.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import private_settings  # noqa: E402

TODOIST = "https://api.todoist.com/api/v1"
LINK = "https://app.todoist.com/app/task/"  # + a task's id: opens it in the app

def areas():
    """Todoist project id -> area folder."""
    return {pid: area for area, pid in private_settings.need("todoist_areas").items()}


def backlog_sections():
    """area -> its project's "Backlog" section."""
    return private_settings.need("todoist_backlog_sections")


def env(name):
    for line in open("/home/hermes/.hermes/.env"):
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"')
    raise KeyError(name)


def key():
    return env("TODOIST_API_TOKEN")


def http(url, token, body=None, form=None, timeout=30):
    """One call. `body` is sent as JSON; `form` is an already encoded form, which /sync wants."""
    data = json.dumps(body).encode() if body is not None else form
    kind = "application/json" if form is None else "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": kind})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def pages(path, token, **q):
    """Every page of a list."""
    out, cursor = [], None
    while True:
        params = dict(q, limit=200, **({"cursor": cursor} if cursor else {}))
        r = http(f"{TODOIST}/{path}?{urllib.parse.urlencode(params)}", token, timeout=20)
        out += r.get("results", r.get("items", []))
        cursor = r.get("next_cursor")
        if not cursor:
            return out


def main():
    _, path, seconds = sys.argv[1:]
    try:
        token = key()
    except KeyError:
        print("no TODOIST_API_TOKEN", file=sys.stderr)
        sys.exit(3)
    try:
        print(json.dumps(http(f"{TODOIST}/{path}", token, timeout=int(seconds))))
    except (OSError, ValueError):
        sys.exit(1)


if __name__ == "__main__":
    main()
