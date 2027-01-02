"""The reviews the front desk starts: which of them have Run now, where `monthly-review` leaves its locks and its stamp, and
what these say of one. A lock goes with the process that holds it, so a run that died doesn't stay."""
import contextlib
import fcntl
import os

RUNS = {"speed-look": ("now",), "monthly-review": ("now", "tonight"), "stale-look": ("now", "off", "on")}  # the ids of their rows under Jobs, and what may be pressed
WHEN = {"review": "now", "review-tonight": "tonight", "review-off": "off", "review-on": "on"}  # the words on the phone's road (`ON_JOB` in core/road.py)
FILES = {"speed-look": "global-inbox-speed-look.log", "monthly-review": "global-inbox-monthly-review.log", "stale-look": "global-inbox-stale-look.log"}  # the logs; the others stand beside them


def path(ident, end):
    """`lock`: held while it runs. `planned`: held while it waits for tonight. `asked`: when one was last started or planned. `log`."""
    return os.path.expanduser(f"~/.local/state/{FILES[ident].removesuffix('log')}{end}")


def off(ident):
    """Has the person turned off what starts by itself?"""
    return os.path.exists(path(ident, "off"))


def switch(ident, on):
    if on:
        with contextlib.suppress(FileNotFoundError):
            os.remove(path(ident, "off"))
    else:
        os.makedirs(os.path.dirname(path(ident, "off")), exist_ok=True)
        open(path(ident, "off"), "w").close()


def held(file):
    with contextlib.suppress(OSError), open(file) as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def acted(ident):
    """When one was last started or planned; 0 if never."""
    try:
        with open(path(ident, "asked")) as f:
            return float(f.read())
    except (OSError, ValueError):
        return 0


def waits(m):
    """Is this message a press the front desk hasn't acted on?"""
    return m.get("review") in RUNS and not m["over"] and m["at"] > acted(m["review"])


def state(ident, log):
    """{desk: "runs", since} | {desk: "tonight"} | {desk: "sent"} | {}. `log`: this machine's messages."""
    if held(path(ident, "lock")):
        with contextlib.suppress(OSError):
            return {"desk": "runs", "since": int(os.path.getmtime(path(ident, "lock")))}  # written once, by the one that holds it
    if held(path(ident, "planned")):
        return {"desk": "tonight"}
    return {"desk": "sent"} if any(m.get("review") == ident and waits(m) for m in log) else {}


def marked(rows, log):
    """This machine's rows for the list of jobs, with each review's state on the row of its dated look, or on a new one like it."""
    for ident in RUNS:
        now = {**state(ident, log), **({"off": True} if off(ident) else {})}
        if now:
            row = next((r for r in rows if r["group"] == "look" and r["id"].split(":")[-1] == ident), None)
            if row is None:
                rows.append(row := {"id": ident, "group": "look", "next": None})
            row.update(now)
    return rows
