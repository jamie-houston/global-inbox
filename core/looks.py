"""Dated looks: a check promised for a day. Its home is this Mac's record, one `dated` line per thing that
happens to it (`look` is the number all of them share): `do` is add (`words` and `due`, or for a repeating one `times`, `from` and `until`;
for a topic's wait `topic` and `wait`, the blocked line that holds its day and words), told (`sid`, `due`: which time it was), moved
(`due`) or ended (`how`: done or drop, and `words`: what came out). Nothing here reads or writes: `bin/task-session` does."""
import datetime

MORNING = datetime.time(9, 0)  # a day without a time, and when one left lying is said again


def moment(day, clock=MORNING):
    """A day and a time on this Mac, in seconds since 1970."""
    return datetime.datetime.combine(day, clock).timestamp()


def fold(lines):
    """{number: look} of the ones that haven't ended, from the record's `dated` lines."""
    looks = {}
    for e in lines:
        ident, do = e["look"], e["do"]
        if do == "add":
            looks.setdefault(ident, {**e, "after": e["at"], "set": e["at"], "moved": None, "told": None, "gone": False})
            continue
        look = looks.get(ident)
        if not look:
            continue
        if do == "told":
            look["told"] = e
        elif do == "moved":
            look["moved"], look["told"], look["set"] = e.get("due"), None, e["at"]
        elif do == "ended" and look.get("times") and e.get("how") == "done":  # this time only; also one done early goes to the next
            look["after"], look["moved"], look["told"] = max(e["at"], due(look) or 0), None, None
        elif do == "ended":
            look["gone"] = True
    return {i: x for i, x in looks.items() if not x["gone"] and due(x) is not None}


def times(look, after):
    """A repeating one's times after `after`, up to its last day."""
    try:
        day = max(datetime.date.fromtimestamp(after), datetime.date.fromisoformat(look["from"]))
        clocks = sorted(datetime.time.fromisoformat(t) for t in look["times"])
        last = datetime.date.fromisoformat(look["until"])
    except (KeyError, TypeError, ValueError):
        return
    while day <= last and clocks:
        yield from (at for at in (moment(day, c) for c in clocks) if at > after)
        day += datetime.timedelta(days=1)


def due(look):
    """Since when, or from when, it is due: of a repeating one the first time that isn't done. None: there is none."""
    if look["moved"] is not None:
        return look["moved"]
    return next(times(look, look["after"]), None) if look.get("times") else look.get("due")


def ahead(looks, now):
    """[[noon of a day, how many are due then]] for today and tomorrow, of `fold`'s looks. One that is overdue counts today; one that
    comes more than once a day counts once. A topic's wait is no check."""
    today = datetime.date.fromtimestamp(now)
    days = (today, today + datetime.timedelta(days=1))
    counts = dict.fromkeys(days, 0)
    for look in looks.values():
        if look.get("topic"):
            continue
        found = {max(datetime.date.fromtimestamp(due(look)), today)}
        if look.get("times") and look["moved"] is None:
            for at in times(look, max(due(look), now)):
                if datetime.date.fromtimestamp(at) > days[-1]:
                    break
                found.add(datetime.date.fromtimestamp(at))
        for day in found & counts.keys():
            counts[day] += 1
    return [[moment(day, datetime.time(12)), n] for day, n in counts.items() if n]


def latest(look, now):
    """The newest of its times that has come. Several missed are one: only this one is said."""
    at = due(look)
    if look.get("times") and look["moved"] is None:
        for later in times(look, look["after"]):
            if later > now:
                break
            at = later
    return at


def owed(look, desk, now):
    """Is the front desk (`desk`: its session) to be told of it now? Due, and not this time, not to this session, or not today."""
    at, told = latest(look, now), look["told"]
    if at is None or at > now:
        return False
    if not told or told.get("due") != at or told.get("sid") != desk:
        return True
    today = datetime.date.fromtimestamp(now)
    return datetime.date.fromtimestamp(told["at"]) < today and now >= moment(today)
