"""When there is room: which topic that was handed over is looked at now, or why none. Code decides, from
the record's lines and what is handed in; nothing is read or started here. A `topic` line with `do: room` says one thing by `is`: waits (it was
handed over; `change`: a small change may come of it; `again`: the card whose answer asks for one more try, so no look but that), runs (a look
began, `pid`), over (it ended: `how` done, limit or failed, `why`, `usd`, `secs`) and off (not any more)."""
import datetime

A_DAY = 2  # looks that may begin on one day, the user's own "Start it now" among them
WEEK = 7 * 86400  # after this long it needs no step that ended, only quiet
QUIET = 15 * 60  # seconds in which nothing worked
IDLE = 30 * 60  # a session on a step that sat idle for less than this still counts as at work
SETTLE = 5 * 60  # seconds after a step ended: whoever starts the next one is given the time to
HALF = 50  # per cent of the plan's five-hour limit
PILE = 2  # small changes that wait for a yes or for their review: with so many nothing new begins
APPROVE = ["Approve", "No"]  # the buttons on a small change


def looks(lines):
    """Every look there was, oldest first: {"topic", "at", "pid", "end": its `over` line or None}."""
    out, last = [], {}
    for e in lines:
        if e["do"] == "room" and e.get("is") == "runs":
            last[e["topic"]] = {"topic": e["topic"], "at": e["at"], "pid": e.get("pid"), "end": None}
            out.append(last[e["topic"]])
        elif e["do"] == "room" and e.get("is") == "over" and e["topic"] in last:
            last[e["topic"]]["end"] = e
    return out


def going(now, line, dead):
    """Is the look that this `runs` line began still at it? Not after a day: its process number is another program's by then."""
    return not dead(line.get("pid")) and now - line["at"] < 86400


def unread(now, lines, read):
    """Did the last two looks each leave a report that nobody opened for a week? `read`: {topic id: when the user last looked at it or answered there}."""
    told = [x["end"] for x in looks(lines) if x["end"]][-2:]
    return len(told) == 2 and all(now - e["at"] > WEEK and read.get(e["topic"], 0) < e["at"] for e in told)


def asks(card):
    """Is this the question whether a small change may go in? One that can't be approved has other buttons."""
    return bool(card.get("change")) and card.get("choices") == APPROVE


def piled(topics, cards):
    """How many small changes wait for a yes, or have it and no review yet. `topics`: from `topics.work`."""
    reviews = {s["id"] for t in topics if not t["finished"] for note, steps in t["plans"].items() if (note or "").startswith("room/") for s in steps if s.get("review")}
    return sum(asks(c) and not c["end"] for c in cards) + sum(s["id"] in reviews and not s["done"] for t in topics for s in t["steps"])


def full(now, lines, dead, used, pile=0):
    """Why no look may begin now, whoever asks for it, or None: one runs, the day has had its number, the five-hour limit is half used,
    or small changes pile up."""
    all_ = looks(lines)
    if any(not x["end"] and going(now, x, dead) for x in all_):
        return "another look is running"
    today = datetime.date.fromtimestamp(now)
    if sum(datetime.date.fromtimestamp(x["at"]) == today for x in all_) >= A_DAY:
        return f"there were {A_DAY} looks today, and that is the most"
    if pile >= PILE:
        return f"{pile} small changes wait for your yes or for their review"
    return f"{used:.0f}% of the five-hour limit is used" if used is not None and not used < HALF else None


def pick(now, waiting, topics, lines, read, dead, last_work, agents, used, awake, pile=0):
    """(the topic to look at now or None, why none). `waiting`: those handed over that nothing holds up, in the order the screens show them.
    `topics`: all, from `topics.work`. `last_work`: when any session last did something. `agents`: does `gi` run one? `used`: per cent of the
    five-hour limit, None if it can't be told. Whatever can't be told holds it back."""
    if not waiting:
        return None, "nothing waits"
    why = full(now, lines, dead, used, pile) or ("the last two reports haven't been read for a week" if unread(now, lines, read) else None)
    if why:
        return None, why
    if not awake:
        return None, "the Mac isn't fully awake"
    if used is None:
        return None, "how much of the five-hour limit is used can't be told"
    on = [e for t in topics for e in t["sessions"] if not e.get("helper") and e.get("role") != "desk" and not e["reopened"]]
    busy = any(e["state"] == "works" or e["state"] in ("waits", "idle") and e.get("step") and not e["settled"]
               and now - max(e.get("last") or 0, e.get("joined") or e.get("started") or 0) < IDLE for e in on)
    ended = max((s["done"] for t in topics for s in t["steps"] if s["n"] and s["done"]), default=0)
    began = max((x["at"] for x in looks(lines)), default=0)  # a step that ended makes room for one look
    quiet = not agents and now - last_work >= QUIET
    for t in waiting:
        since = t["room"]["at"]
        if not busy and max(since, began) < ended <= now - SETTLE or quiet and not busy and now - since >= WEEK:
            return t, None
    return None, "a session is at work on something" if busy else "no planned step has ended since, and none has waited a week with nothing at work"
