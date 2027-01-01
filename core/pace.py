"""How much work a topic has left, and when it is likely done. Counted from the record each time and stored nowhere; no model.

`counted` reads how long builds and reviews took and how many built steps were ticked. `walk` goes through the topics in order: those in
progress first end their step, then as many as are side by side (at least two) share the speed. `times` gives each topic the words for its
line. A moment is sent as noon of its day, and the screen words it ("tomorrow"), so a copy on the phone doesn't go stale at midnight."""
import datetime
import statistics

DAY = 86400
INSTALL = 15  # minutes; a fixed number until an install has a start in the record
SMALL = 15  # minutes of a Plan, a Review or a Release
SMALL_STEP = 0.15  # and the part of a step it is, in the speed
RECENT, OWN = 3, 14  # days
ENOUGH = 10  # builds, or there are no times
RUNS = 10  # whole runs of the tests whose middle time counts
SIDE = 2
LEAST = 20  # minutes a step in work still has, however long it has run
ROLES = {"impl": "build", "docs": "build", "review": "review", "plan": "plan"}


def tests_middle(seconds):
    """Minutes a run of all tests takes: the middle one of the last RUNS that passed, oldest first in `seconds`; 0 with none."""
    return round(statistics.median(seconds[-RUNS:]) / 60) if seconds else 0


def counted(topics, sessions, log, now, tests=0):
    """{"all": numbers or None, "own": {project: numbers}, "pace": built steps a day}. `topics`: with their `steps`, `done` when each was
    ticked, by hand or by a report. `sessions`: the newest line of each, or every line."""
    first = {}
    for m in log:
        if m["kind"] == "report" and m.get("by"):
            first[m["by"]] = min(m["at"], first.get(m["by"], m["at"]))
    newest = {e["sid"]: e for e in sessions}
    runs = [(e.get("role"), e.get("project"), now - e["started"], (first[sid] - e["started"]) / 60)
            for sid, e in newest.items() if sid in first and e.get("started") and not e.get("helper") and 0 < first[sid] - e["started"] < DAY]

    def numbers(days, project=None):
        took = lambda role: sorted(m for r, p, age, m in runs if r == role and age < days * DAY and project in (None, p))
        builds, reviews = took("impl"), took("review")
        if len(builds) < ENOUGH:
            return None
        usual = lambda v: round(statistics.median(v)) if v else 0
        upper = lambda v: round(v[min(len(v) - 1, int(len(v) * 0.75))]) if v else 0
        return {"build": usual(builds), "build_long": upper(builds), "review": usual(reviews), "review_long": upper(reviews),
                "builds": len(builds), "days": days, "tests": tests}

    everyone = numbers(RECENT)
    own = {}
    for project in {p for _, p, _, _ in runs if p}:
        if found := numbers(OWN, project):
            if not found["review"] and everyone:
                found.update(review=everyone["review"], review_long=everyone["review_long"])
            own[project] = found
    built = {e["step"] for e in sessions if e.get("role") in ("impl", "docs") and e.get("step")}
    ticks = sum(1 for t in topics for s in t["steps"] if s["done"] and s["id"] in built and now - s["done"] < RECENT * DAY)
    return {"all": everyone, "own": own, "pace": ticks / RECENT}


def _numbers(c, project):
    return c["own"].get(project) or c["all"]


def _minutes(kind, n):
    return n["build"] + n["review"] + n.get("tests", 0) + INSTALL if kind == "build" else 0 if kind == "check" else SMALL


def _weight(kind):
    return 1 if kind == "build" else 0 if kind == "check" else SMALL_STEP


def _left(r):
    return [s for s in r["steps"] if not s["done"]]


def _unplanned(left):
    """A plan still to be made, and nothing yet that is to be built: whatever else is left, nobody knows how much work it is."""
    kinds = [s["kind"] for s in left]
    return "plan" in kinds and "build" not in kinds


def moving(rows, c, now):
    """{"pace", "side", "rows"}: what `run` goes through, so a screen can walk another order; None without a speed. A row is
    [id, due, steps of work]: those in progress first, with when their step ends and what is left after it; then the planned, as they are
    placed, with 0. `due` is a moment, or below 0 that many seconds from now when nothing says since when; it stands still from one reading
    to the next. Only those with something to build."""
    if not c["pace"]:
        return None
    work = lambda r: 0 if _unplanned(_left(r)) else sum(_weight(s["kind"]) for s in _left(r))
    have = [r for r in rows if r["state"] in ("works", "planned") and work(r) and _numbers(c, r["project"])]
    running = [r for r in have if r["state"] == "works"]
    out = []
    for r in running:
        n, step = _numbers(c, r["project"]), _left(r)[0]["kind"]
        due = -_minutes(step, n) * 60
        if r["live"]:
            role, since = r["live"][0]
            before = n["build"] if role == "review" and step == "build" else 0
            due = since + (_minutes(step, n) - before) * 60
        out.append([r["id"], due, max(0, work(r) - _weight(step))])
    out += [[r["id"], 0, work(r)] for r in sorted((r for r in have if r["state"] == "planned"), key=lambda r: r["place"])]
    return {"pace": c["pace"], "side": max(SIDE, len(running)), "rows": out}


def run(rows, speed, side, now):
    """{id: the moment it is likely done}. A step in work has at least LEAST minutes left, however long it has run. `walkOf` in core/view.js
    is the same walk; a test holds the two together."""
    queue = [r for r in rows if not r[1]]
    # [id, steps still to do, not before]
    active = [[ident, left, now - due if due < 0 else max(now + LEAST * 60, due)] for ident, due, left in rows if due]
    out, t = {}, now
    while active or queue:
        while queue and len(active) < side:
            ident, _, left = queue.pop(0)
            active.append([ident, left, t])
        rate = speed / len(active) / DAY
        ends = [max(t, start) + left / rate for _, left, start in active]
        end = min(ends)
        first = active[ends.index(end)]
        for a in active:
            a[1] = max(0, a[1] - max(0, end - max(t, a[2])) * rate)
        out[first[0]] = end
        active.remove(first)
        t = end
    return out


def walk(rows, c, now):
    """{id: the moment it is likely done}, for those in progress or planned that have something to build. `rows`: {id, project, state, place,
    steps: [{kind, done}], live: [(role, since)]}. A private topic is walked like any other: it takes its time."""
    found = moving(rows, c, now)
    return run(found["rows"], found["pace"], found["side"], now) if found else {}


def duration(minutes):
    if minutes < 50:
        return f"about {max(5, int(minutes / 5 + 0.5) * 5)} min"
    if minutes < 570:
        halves = int(minutes / 30 + 0.5)
        hours = f"{halves // 2}½" if halves % 2 else f"{halves // 2}"
        return f"about {hours.removeprefix('0') if halves == 1 else hours} hour{'' if minutes < 75 else 's'}"
    return f"about {int(minutes / 60 + 0.5)} hours"


def _noon(moment):
    return int(datetime.datetime.combine(datetime.date.fromtimestamp(moment), datetime.time(12)).timestamp())


def _review_next(r):
    """Its step is built and reported, and nobody is at it: that build is no work any more."""
    return bool(r.get("reported")) and r["state"] != "works"


def _goes_live(r, left):
    """Does it still have to go live? One without a Release step has, unless all that is left is a check."""
    return any(s["kind"] == "release" for s in left) or not (any(s["kind"] == "release" for s in r["steps"]) or left and all(s["kind"] == "check" for s in left))


def _words(r, left, n, moment):
    """What the line of this topic says, when there are numbers to say it from."""
    builds = sum(s["kind"] == "build" for s in left)
    had = n["build"] if _review_next(r) else 0
    what = f"built, its review next{f', then {builds - 1} more to build' if builds > 1 else ''}" if had else f"{builds} build{'s' if builds > 1 else ''} left" if builds else f"only the {' and '.join(s['kind'] for s in left if s['kind'] != 'check')} left"
    out = {"left": f"{what} · {duration(sum(_minutes(s['kind'], n) for s in left) - had)} of work",
           "steps": [None if s["done"] else "you" if s["kind"] == "check" else duration(_minutes(s["kind"], n)) for s in r["steps"]]}
    tests = f" the tests of everything {n['tests']}," if n.get("tests") else ""
    out["counted"] = (f"A build is {n['build']} min, its review {n['review']},{tests} the install about {INSTALL}: counted from "
                      f"{'all projects, ' if n['shared'] else ''}the last {n['days']} days. A guess, not a promise.")
    if moment:
        out["at"] = _noon(moment)
    if r["state"] == "works" and r["live"]:
        role, since = r["live"][0]
        kind = ROLES.get(role)
        if kind:
            out["now"] = {"role": kind, "since": since}
            if kind in ("build", "review"):
                out["now"].update(usual=n[kind], long=n[f"{kind}_long"])
    return out


def times(rows, c, now):
    """{id: {left?, side?, at?, now?, steps?, counted?, why?, walk?, mins?, after?, due?}} for the topics that have something to say. `side` stands where a day would.
    For the line-up: `mins`, the work left, and while somebody builds or reviews `due`, when that is likely ready, and `after`, the work behind it.
    A row with `built` has only its tests and its going live left, one with `reported` not the build of its first open step."""
    found, out = moving(rows, c, now), {}
    moments = run(found["rows"], found["pace"], found["side"], now) if found else {}
    walked = {ident: [due, left, found["pace"], found["side"]] for ident, due, left in found["rows"]} if found else {}
    for r in rows:
        state, left = r["state"], _left(r)
        if state == "done":
            continue
        mine = {"side": "your answer"} if state == "needs" else {}
        if r["steps"] and left and all(s["kind"] == "check" for s in left):
            mine = {"left": "built; you check it", "side": "you check"}
        elif state == "blocked":
            pass  # its line says what it waits for
        elif not r["steps"]:
            if state != "needs":
                mine["left"] = "no plan yet, so no time"
        elif _unplanned(left):
            mine["left"] = "being planned, so no time yet" if state == "works" else "no plan yet, so no time"
        elif left:
            n = _numbers(c, r["project"])
            if not n:
                mine["why"] = f"No times: fewer than {ENOUGH} builds were counted."
            elif not c["pace"]:
                mine["why"] = f"No times: no built step was ticked in the last {RECENT} days."
            else:
                mine.update(_words(r, left, {**n, "shared": r["project"] not in c["own"]}, moments.get(r["id"])))
        n = _numbers(c, r["project"])
        if n and r.get("built"):
            if _goes_live(r, left):
                mine["mins"] = n.get("tests", 0) + INSTALL
                if state == "stopped":
                    mine["left"] = "built and reviewed; the tests of everything, then it goes live"
        elif n and "steps" in mine:
            mine["mins"] = sum(_minutes(s["kind"], n) for s in left) - (n["build"] if _review_next(r) else 0)
            role, since = r["live"][0] if state == "works" and r["live"] else (None, None)
            kind, step = ROLES.get(role), left[0]["kind"]
            if step == "build" and kind in ("build", "review") or step == kind == "review":  # of any other nobody knows how long it takes
                had = n["build"] + (n["review"] if kind == "review" else 0) if step == "build" else _minutes(step, n)
                mine.update(due=since + n[kind] * 60, after=mine["mins"] - had)
        if r["id"] in walked:
            mine["walk"] = walked[r["id"]]
        if mine:
            out[r["id"]] = mine
    return out
