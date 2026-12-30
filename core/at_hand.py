"""What a question from Messages can see besides the notes: the task list and the main calendar, as two files in a folder that is there for one run.
Titles are written by anybody, also strangers. What is held back is decided here and in the server's `calendar-ahead.py`, nowhere else."""
import contextlib
import datetime
import json
import os
import re
import shutil
import tempfile
import time

from adapters.tasks_dashboard import listed
from core import unsaved

PREFIX = "at-hand-"  # then the process it is for
OLD = 900  # seconds: longer than any run, so its process is another one by now
FILES = ("tasks", "calendar")
MARKED = re.compile(r"\[([^\]]*)\]\([^)\s]*\)")
LINK = re.compile(r"(?i)\b(?:[a-z][a-z0-9+.-]*://|www\.|(?:[a-z0-9-]+\.)+[a-z]{2,}/)\S+")  # also one without its beginning
PRIVATE = re.compile(r"(?i)\bprivate%2f")  # a private note as a link to it writes it; `private` below knows the plain path


@contextlib.contextmanager
def folder(state):
    """A new folder in `state`, readable by the owner alone, gone afterwards. One that a crash left goes first."""
    for name in os.listdir(state):
        if name.startswith(PREFIX) and over(f"{state}/{name}"):
            shutil.rmtree(f"{state}/{name}", ignore_errors=True)
    path = tempfile.mkdtemp(prefix=f"{PREFIX}{os.getpid()}-", dir=state)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)  # gone already: the reply counts all the same


def over(path):
    try:
        os.kill(int(os.path.basename(path)[len(PREFIX):].partition("-")[0]), 0)
        return time.time() - os.stat(path).st_mtime > OLD
    except (OSError, ValueError):
        return True


def plain(words):
    """On one line and in one field, without links, passwords and account numbers."""
    return unsaved.cut(" ".join(LINK.sub("(link)", MARKED.sub(r"\1", str(words))).replace("|", "/").split()))


def hidden(thing, private):
    return private(thing) or bool(PRIVATE.search(json.dumps(thing)))


def here(moment):
    """A time as this Mac's clock has it, whatever zone it was written in."""
    return datetime.datetime.fromisoformat(moment.replace("Z", "+00:00")).astimezone().isoformat()


def day(date):
    return f"{datetime.date.fromisoformat(date[:10]):%a %Y-%m-%d}"


def written(what, lines, out, now):
    today = datetime.datetime.fromtimestamp(now)
    return "\n".join([f"{what}, read at {today:%H:%M} on {today:%a %Y-%m-%d}. {len(lines)} here"
                      + (f", {out} left out because they are private." if out else "."), *lines]) + "\n"


def tasks(board, private, shut, now):
    """The open tasks as the phone's list has them. `private(item)`: does it name a private note? `shut`: the ids of those on a private topic.
    A step has the title of the task `above` it in its own, so it is held back with that one, and when an older server doesn't say which that is."""
    columns, lines = {k: v for k, v in board["columns"].items() if k != "done"}, []
    every = [t for items in columns.values() for t in items]
    gone = {t["id"] for t in every if shut & {t["id"], *(t.get("above") or [])} or t.get("above_private")
            or t.get("step") and "above" not in t or hidden(t, private)}
    projects = {str(t["id"]): t.get("project") for t in every}
    for t in listed({"columns": {k: [t for t in v if t["id"] not in gone] for k, v in columns.items()}}):
        dated = [f"{word} {day(t[k])}" for k, word in (("due", "due"), ("deadline", "deadline"), ("repeats_on", "repeats on")) if t.get(k)]
        lines.append(" | ".join(filter(None, [
            plain(t["title"]), t["under"] and f"part of: {plain(t['under'])}", t["area"] and f"area {t['area']}", projects[t["id"]] and f"project {plain(projects[t['id']])}",
            *dated, t["recurring"] and "repeats", t["context"] and f"place {t['context']}", t["minutes"] and f"{t['minutes']} min", t["asleep"] and "put off", t["state"]])))
    return written("The open tasks, most important first", lines, len(gone), now)


def calendar(entries, private, now):
    """`entries`: as `calendar-ahead.py` prints them. A whole day's end is the day after it, as Google has it."""
    lines, gone = [], 0
    for e in entries:
        if hidden(e, private):
            gone += 1
            continue
        start, end = e["start"], e["end"]
        if "T" in start:
            start, end = here(start), here(end)
            when = f"{day(start)} {start[11:16]} to {'' if end[:10] == start[:10] else day(end) + ' '}{end[11:16]}"
        else:
            last = (datetime.date.fromisoformat(end) - datetime.timedelta(days=1)).isoformat()
            when = f"{day(start)}{f' to {day(last)}' if last > start else ''}, all day"
        lines.append(" | ".join(filter(None, [when, plain(e["title"]), e.get("place") and plain(e["place"]), e.get("unanswered") and "not answered yet"])))
    return written("The main calendar, 14 days back to 60 days ahead", lines, gone, now)


def opened(call, cwd, path):
    """Which of the two files in `path` this call of Read, Grep or Glob may have shown. A search from a folder above them counts as both."""
    where = call.get("file_path") or call.get("path") or cwd
    pattern = str(call.get("pattern") or "")
    if os.path.basename(path) in pattern:
        return set(FILES)
    where, path = os.path.realpath(os.path.join(cwd, os.path.expanduser(where))), os.path.realpath(path)
    if f"{path}/".startswith(where.rstrip("/") + "/"):
        return set(FILES)
    return {f for f in FILES if where == f"{path}/{f}.txt"} or (set(FILES) if where.startswith(f"{path}/") else set())


def both(names):
    return " and ".join(f for f in FILES if f in names)


def signed(text, used, at, missing, needs):
    """The reply with what it rests on under it, written by code. Before its NEEDS WORK line, which is the last one. `at`: when they were read."""
    then, now = datetime.datetime.fromtimestamp(at or 0), datetime.datetime.now()
    clock = f"{then:%I:%M %p}".lstrip("0").lower()
    lines = [*([f"From your {both(used)}, read at {clock}{'' if then.date() == now.date() else f' on {then:%b} {then.day}'}."] if used else []),
             *([f"I couldn't see your {both(missing)}: the server gave no answer."] if missing else [])]
    if not lines:
        return text
    work = needs.search(text)
    body = text[:work.start()] if work else text
    return "\n\n".join([body.rstrip(), "\n".join(lines)]).strip() + (f"\n{work[0].strip()}" if work else "")
