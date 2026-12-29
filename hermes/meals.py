#!/usr/bin/env python3
"""The week's dinners (the meal planner's first plan). Plain code picks and reads them; no AI.

  meals.py propose [--dry-run]     Sunday: log the week that ends as planned, pick the next one, file its card (hermes-asks.py).
                                    --dry-run prints the card and changes nothing
  meals.py answer                  the words for the open card come on standard input
  meals.py tonight                 tonight's dinner, one line; nothing when the week is too old
  meals.py swap DAY "<dinner>"     change one night of the week, in the card's words: "tacos", "rice" (the side), "open"
  meals.py stop                    take the open card away (the way back)
  meals.py log "<dinner>" [--date YYYY-MM-DD] [--notes WORDS]    one row in the dinner log

Three files in the vault's _hermes/meals/: dinners.md (what can be picked), week.md (the week that counts) and log.md (what was eaten;
rows are only ever added, and the last row of a date counts). Of the calendar only "busy till when" leaves `busy`: never an event's name."""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import os
import re
import sys

MEALS = os.path.join(os.environ.get("WHAT_NOW_VAULT", "/home/hermes/vault"), "_hermes", "meals")
NIGHTS, APART, RARE = 5, 14, 1     # planned dinners a week; days before a dinner comes again; made this often or less is rare
FROM, TO = dt.time(17), dt.time(19)   # busy: an event that runs past FROM and starts before TO
OPEN = "Open"
LOOKS_GOOD = "looks good"
EATEN_OUT = {"open", "leftovers", "takeout", "take out", "pizza", "going out", "eating out", "out"}
DAYS = {name: n for n, names in enumerate(("mon monday", "tue tues tuesday", "wed weds wednesday", "thu thur thurs thursday",
                                           "fri friday", "sat saturday", "sun sunday")) for name in names.split()}
OPEN_FIRST = (4, 2, 6, 3, 1, 0, 5)    # which weekdays stay open: Fri, Wed, then on; a busy one last
RARE_FIRST = (5, 6, 3, 1, 0, 2, 4)    # which quiet night gets the rare dinner
LOG_HEAD = "# Dinner Log\n\n| Date | Day | Meal | Effort | Notes |\n|------|-----|------|--------|-------|\n"
WEEK_HEAD = ("# The week's dinners\n\nThe week that counts. Written by `meals.py`; change it with `meals.py swap`.\n\n"
             "| Date | Day | Dinner | Side | Note |\n|---|---|---|---|---|\n")


def beside(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(os.path.dirname(os.path.realpath(__file__)), f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def enrich():
    return beside("calendar-enrich")


def asks():
    return beside("hermes-asks")


def zone():
    sys.path.append(os.path.dirname(os.path.realpath(__file__)))
    from zoneinfo import ZoneInfo
    return ZoneInfo(beside("private_settings").need("timezone"))


def read(name):
    try:
        with open(os.path.join(MEALS, name), encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def clean(words, most=60):
    """Typed words as a table and a card may hold them."""
    return " ".join(re.sub(r"[\[\]|*`\x00-\x1f]", " ", words).split())[:most]


def capital(words):
    return words[:1].upper() + words[1:]


def lower(words):
    return words[:1].lower() + words[1:]


def words_of(name):
    out = []
    for w in re.findall(r"[a-z0-9']+", name.lower().replace("hotdog", "hot dog")):
        if w in ("and", "a", "the"):
            continue
        w = w[:-1] if len(w) > 3 and w.endswith("s") else w
        out.append("hamburger" if w == "burger" else w)
    return frozenset(out)


# --- the three files ---

def dinners():
    """{name: {"effort", "main", "usual", "others", "favorite"}} of dinners.md."""
    out, head = {}, None
    for line in read("dinners.md").splitlines():
        if not line.startswith("|"):
            continue
        row = cells(line)
        if head is None:
            head = [c.lower() for c in row]
            continue
        got = dict(zip(head, row))
        if not got.get("dinner") or set(got["dinner"]) <= set("-: "):
            continue
        out[got["dinner"]] = {"effort": got.get("effort", "").lower(), "main": got.get("main", "").lower(), "usual": got.get("usual side", ""),
                              "others": [s.strip() for s in got.get("other sides", "").split(",") if s.strip()],
                              "favorite": got.get("favorite", "").lower() == "yes"}
    return out


def match(words, known):
    """The one dinner these words name: all of its name, or a part that no other dinner has."""
    mine = words_of(words)
    if not mine:
        return None
    found = [n for n in known if words_of(n) == mine] or [n for n in known if mine < words_of(n)]
    return found[0] if len(found) == 1 else None


def named(meal, known):
    """The dinners a line of the log names."""
    return [n for n in known if words_of(n) <= words_of(meal)]


def eaten():
    """{date: (meal, notes)}: the last row of each date; an empty meal takes the date out."""
    out = {}
    for line in read("log.md").splitlines():
        m = re.match(r"\|+\s*(\d{4}-\d\d-\d\d)\s*\|([^|]*)\|([^|]*)\|([^|]*)\|?([^|]*)", line)
        if not m:
            continue
        try:
            date = dt.date.fromisoformat(m[1])
        except ValueError:
            continue
        if m[3].strip():
            out[date] = (m[3].strip(), m[5].strip())
        else:
            out.pop(date, None)
    return out


def made_counts():
    known = dinners()
    out = dict.fromkeys(known, 0)
    for meal, _ in eaten().values():
        for n in named(meal, known):
            out[n] += 1
    return out


def append(date, meal, notes):
    """One more row, unless the date's last row says this already."""
    now = eaten().get(date)
    if now == (meal, notes) or not meal and now is None:
        return
    known = dinners()
    effort = known.get(meal, {}).get("effort", "")
    os.makedirs(MEALS, exist_ok=True)
    had = read("log.md")
    with open(os.path.join(MEALS, "log.md"), "a", encoding="utf-8") as f:
        f.write(("" if had.endswith("\n") else "\n" if had else LOG_HEAD) + f"| {date} | {date:%a} | {meal} | {effort} | {notes} |\n")


def row(dinner, side=None, note=""):
    return {"dinner": dinner, "side": dinners().get(dinner, {}).get("usual", "") if side is None else side, "note": note}


def week_lines():
    """({date: row}, the lines that are neither a night nor the head: the user's own, or a night broken by hand) of week.md."""
    out, other = {}, []
    for line in read("week.md").splitlines():
        got = cells(line) if line.startswith("|") else []
        try:
            date = dt.date.fromisoformat(got[0]) if len(got) >= 3 else None
        except ValueError:
            date = None
        if date:
            got += ["", ""]
            out[date] = {"dinner": got[2], "side": got[3], "note": got[4]}
        elif line.strip() and line not in WEEK_HEAD.splitlines() and not (got and (got[0] == "Date" or set(got[0]) <= set("-: "))):
            other.append(line)
    return out, other


def read_week():
    """{date: row} of week.md."""
    return week_lines()[0]


def write_week(week):
    os.makedirs(MEALS, exist_ok=True)
    path = os.path.join(MEALS, "week.md")
    other = week_lines()[1]
    with open(f"{path}.new", "w", encoding="utf-8") as f:
        f.write(WEEK_HEAD + "".join(f"| {d} | {d:%a} | {r['dinner']} | {r['side']} | {r['note']} |\n" for d, r in sorted(week.items()))
                + "".join(f"\n{line}\n" for line in other))
    os.replace(f"{path}.new", path)


# --- picking ---

def busy(days):
    """({date: "6"}: the evenings that are busy and till when, was the calendar read)."""
    tz, out = zone(), {}
    try:
        ce = enrich()
        start = dt.datetime.combine(min(days), dt.time(), tz)
        events = ce.fetch(ce.service(), start, dt.datetime.combine(max(days), dt.time(), tz) + dt.timedelta(days=1))
    except (Exception, SystemExit):
        return {}, False
    latest = {}
    for e in events:
        if e.get("transparency") == "transparent" or ce.declined(e) or "dateTime" not in e.get("start", {}):
            continue
        a, b = (dt.datetime.fromisoformat(e[k]["dateTime"].replace("Z", "+00:00")).astimezone(tz) for k in ("start", "end"))
        for d in days:
            if a < dt.datetime.combine(d, TO, tz) and b > dt.datetime.combine(d, FROM, tz):
                latest[d] = max(b, latest.get(d, b))
    for d, b in latest.items():
        out[d] = "late" if b.date() > d else f"{b.hour % 12 or 12}{f':{b.minute:02}' if b.minute else ''}"
    return out, True


def solve(slots, options, fits, got):
    """Fill the slots in order, no dinner twice. -> {date: name} or None."""
    if not slots:
        return got
    for name in options[slots[0]]:
        if name not in got.values() and fits(slots[0], name, got):
            out = solve(slots[1:], options, fits, {**got, slots[0]: name})
            if out:
                return out
    return None


def pick(start, quick, history):
    """The seven days from `start`. `quick`: the busy ones; `history`: {date: [names]} before them.
    -> ({date: name or None}, the rules that had to give way)."""
    known, count = dinners(), made_counts()
    days = [start + dt.timedelta(days=n) for n in range(7)]
    last = {n: max((d for d, names in history.items() if n in names), default=dt.date.min) for n in known}
    order = sorted(known, key=lambda n: (last[n], not known[n]["favorite"], count[n], n))
    rare = [n for n in order if count[n] <= RARE]
    regular = [n for n in order if count[n] > RARE]

    opened = sorted(days, key=lambda d: (d in quick, OPEN_FIRST.index(d.weekday())))[:7 - min(NIGHTS, len(known))]
    slots = [d for d in days if d not in opened]
    quiet = sorted((d for d in slots if d not in quick), key=lambda d: RARE_FIRST.index(d.weekday()))
    options = {d: regular + rare for d in slots}
    if quiet:
        options[quiet[0]] = rare + regular

    def again(d, name):
        return not known[name]["favorite"] and (d - last[name]).days < APART

    def same_main(d, name, got):
        for other in (d - dt.timedelta(days=1), d + dt.timedelta(days=1)):
            names = [got[other]] if other in got else history.get(other, [])
            if known[name]["main"] and any(known[n]["main"] == known[name]["main"] for n in names):
                return True
        return False

    def slow(d, name):
        return d in quick and known[name]["effort"] != "quick"

    rules = [("two weeks", lambda d, n, got: again(d, n)), ("main", same_main), ("quick", lambda d, n, got: slow(d, n))]
    found = None
    for dropped in range(len(rules) + 1):   # the two weeks give way first
        found = solve(slots, options, lambda d, n, got: not any(broken(d, n, got) for _, broken in rules[dropped:]), {})
        if found:
            break
    found = found or {}
    gave = [name for name, broken in rules if any(broken(d, n, {k: v for k, v in found.items() if k != d}) for d, n in found.items())]
    return {d: found.get(d) for d in days}, gave


GAVE = {"two weeks": "Something repeats within two weeks: there weren't enough others.",
        "main": "Two nights running have the same main ingredient.",
        "quick": "A busy night got a dinner that isn't quick."}


def shown(name, r):
    """A night as the card says it."""
    if name == OPEN:
        return "open"
    side = f" with {r['side']}" if r["side"] else ""
    return f"{lower(name)}{side}"


def card_text(today, last, week, gave, read_calendar, count):
    lines = ["**Dinners this week?**"]
    before = [d for d in sorted(last) if last[d][0]]
    if before:
        said = ", ".join(f"{d:%a} {lower(last[d][0])}" for d in before)
        planned = ", as planned" if any(last[d][1] == "planned" for d in before) else ""
        opened = [f"{d:%a}" for d in sorted(last) if not last[d][0]]
        lines.append(f"Last week{planned}: {said}." + (f" Open: {', '.join(opened)}." if opened else ""))
    lines.append("This week:")
    lines += [f"{d:%a} {shown(r['dinner'], r)}" + (f" ({r['note']})" if r["note"] else "") for d, r in sorted(week.items())]
    lines += [GAVE[name] for name in gave]
    if count < NIGHTS:
        lines.append(f"Only {count} dinners could be planned. Add more to the list of dinners.")
    if not read_calendar:
        lines.append("I couldn't read the calendar, so busy evenings aren't marked.")
    lines.append('Or type a change: "Tue tacos", "Tue rice", "last Wed pizza".')
    return "\n".join(lines)


def propose(today, dry_run=False):
    """-> what was done, or with `dry_run` the card."""
    if not dry_run and today.weekday() != 6:  # any other day it would replace the week that is running
        sunday = today - dt.timedelta(days=(today.weekday() + 1) % 7)
        if not asks().has_dinners(str(sunday)):
            raise SystemExit("the card is made on a Sunday; --dry-run shows it any day")
        return f"the card of {sunday} is there already"  # Run now, midweek: nothing to do, and no failed job
    ha = asks()
    if not dry_run and ha.has_dinners(str(today)):
        return f"the card of {today} is there already"
    old = read_week()
    log = eaten()
    before = [today - dt.timedelta(days=n) for n in range(7, 0, -1)]
    planned = {d: (old[d]["dinner"], "planned") for d in before if d in old and old[d]["dinner"] != OPEN and d not in log}
    last = {d: log.get(d) or planned.get(d) or ("", "") for d in before if d in log or d in old}
    start = today + dt.timedelta(days=7 - today.weekday())
    days = [start + dt.timedelta(days=n) for n in range(7)]
    till, read_calendar = busy(days)
    known = dinners()
    history = {d: named(meal, known) for d, (meal, _) in {**log, **planned}.items() if d < start}
    if today in old and today not in history:
        history[today] = named(old[today]["dinner"], known)
    count = made_counts()
    picked, gave = pick(start, set(till), history)
    week = {}
    for d, name in picked.items():
        notes = []
        if name and count[name] <= RARE:
            notes.append("rarely made")
        if name and d in till:
            notes += ["quick"] * (known[name]["effort"] == "quick") + [f"you're out till {till[d]}"]
        week[d] = row(name or OPEN, note=", ".join(notes))
    text = card_text(today, last, week, gave, read_calendar, sum(1 for n in picked.values() if n))
    if dry_run:
        return text
    for d, (meal, notes) in planned.items():
        if d not in eaten():  # the card before may have been answered while the calendar was read
            append(d, meal, notes)
    write_week({**({today: old[today]} if today in old else {}), **week})
    ha.add_dinners(str(today), text, [str(d) for d in before if last.get(d, ("",))[0]])
    return f"filed the card of {today}"


# --- what the owner typed ---

def change(words, now, known):
    """One night after these words. `now`: its row. -> the new row, or None when they can't be placed."""
    said = words.lower()
    sides = {words_of(s): s for d in known.values() for s in [d["usual"], *d["others"]] if s}
    mine = known.get(now["dinner"], {})
    own = {words_of(s): s for s in [mine.get("usual"), *mine.get("others", [])] if s}
    first, *side = re.split(r"\s+with\s+", words, maxsplit=1, flags=re.I)
    if side:
        side = side[0]
        name = match(first, known)
        return row(name, sides[words_of(side)]) if name and words_of(side) in sides else None
    if said in EATEN_OUT:
        return row(capital(said), "")
    if words_of(words) in own:
        return {**now, "side": own[words_of(words)]}
    name = match(words, known)
    if name:
        return row(name)
    if words_of(words) in sides and now["dinner"] in known:
        return {**now, "side": sides[words_of(words)]}
    return None


def parse(words, today, week):
    """-> ({date: row} of this week, {date: meal} of last week, the parts that couldn't be placed)."""
    known = dinners()
    start = today + dt.timedelta(days=7 - today.weekday())
    this, last, bad = {}, {}, []
    for part in re.split(rf"[,;\n]+|\s+and\s+(?=(?:last\s+)?(?:{'|'.join(DAYS)})\b)", words, flags=re.I):
        part = part.strip().strip(".!").strip()
        if not part or part.lower() == LOOKS_GOOD:
            continue
        m = re.fullmatch(r"(last\s+)?([a-z]+)\.?\s*[:\s]\s*(.+)", part, re.I)
        day = DAYS.get(m[2].lower()) if m else None
        rest = clean(m[3]) if m else ""
        if day is None or not rest or m[1] and set(re.findall("[a-z]+", rest.lower())) & {"last", *DAYS}:  # a second night in it
            bad.append(part)
        elif m[1]:
            date = today - dt.timedelta(days=(today.weekday() - day - 1) % 7 + 1)
            exact = next((n for n in known if words_of(n) == words_of(rest)), None)
            last[date] = "" if rest.lower() == "open" else exact or capital(rest)
        else:
            date = start + dt.timedelta(days=day)
            new = change(rest, this.get(date) or week.get(date) or row(OPEN, ""), known)
            if new:
                this[date] = new
            else:
                bad.append(part)
    return this, last, bad


def answer(ask, words):
    """The answer to a Sunday card (hermes-asks.py). -> {"ok", "words"}. All of it is done, or nothing."""
    today = dt.date.fromisoformat(ask["sunday"])
    week = read_week()
    this, fixes, bad = parse(words, today, week)
    if bad or not (this or fixes or LOOKS_GOOD in words.lower()):
        quoted = ", ".join(f'"{clean(b)}"' for b in bad) or "anything in that"
        return {"ok": False, "words": f'Nothing was changed. I couldn\'t place {quoted}. Write a day and a dinner, as in "Tue tacos".'}
    lost = [f"{d:%a}" for d in (today + dt.timedelta(days=n) for n in range(1, 8)) if d not in week]
    if this and lost:
        return {"ok": False, "words": f"Nothing was changed. {', '.join(lost)} can't be read in week.md: put that right first."}
    log = eaten()
    rows = {d: log[d] for d in map(dt.date.fromisoformat, ask["last"]) if d in log}
    meals = {d: meal for d, (meal, _) in rows.items()}
    meals.update(fixes)
    # what undo needs is kept before anything is written; a second try keeps what the first one found
    did = ask.setdefault("did", {"before": {}, "after": {}, "log": {}})
    for d, new in this.items():
        did["before"].setdefault(str(d), week.get(d))
        did["after"][str(d)] = new
    for d, meal in meals.items():
        if log.get(d) != (meal, "confirmed"):
            did["log"].setdefault(str(d), list(log[d]) if d in log else None)
    if this:
        write_week({**week, **this})
    for d, meal in sorted(meals.items()):
        append(d, meal, "confirmed")
    said = [f"{d:%a}: {shown(r['dinner'], r)}" for d, r in sorted(this.items())]
    said += [f"last {d:%a}: {lower(meal) or 'open'}" for d, meal in sorted(fixes.items())]
    if said:
        return {"ok": True, "words": f"Done: {'; '.join(said)}." + (" The rest of last week is logged as eaten." if set(meals) - set(fixes) else "")}
    return {"ok": True, "words": "Good. The week stands, and last week is logged as eaten." if meals else "Good. The week stands."}


def undo(ask):
    did, week = ask["did"], read_week()
    after = {dt.date.fromisoformat(d): r for d, r in did["after"].items()}
    changed = any(week.get(d) != r for d, r in after.items())
    if after and not changed:
        for d, r in did["before"].items():
            d = dt.date.fromisoformat(d)
            if r:
                week[d] = r
            else:
                week.pop(d, None)
        write_week(week)
    for d, was in did["log"].items():
        append(dt.date.fromisoformat(d), *(was or ("", "undone")))
    if changed:
        return "The answer is undone in the log. The week was changed since, so it stays as it is."
    return "The answer to the dinner card is undone."


def stop():
    """Before the install is undone: the older hermes-asks.py can't list an open dinner card."""
    asks().drop_dinners()
    return "no dinner card is open"


def tonight(today):
    r = read_week().get(today)
    if not r:
        return ""
    return OPEN if r["dinner"] == OPEN else r["dinner"] + (f" with {r['side']}" if r["side"] else "")


def swap(day, words, today):
    week = read_week()
    date = next((d for d in sorted(week) if d >= today and d.weekday() == DAYS.get(day.lower())), None)
    if not date:
        raise SystemExit("the week has no such night ahead")
    new = change(clean(words), week[date], dinners())
    if not new:
        raise SystemExit("no dinner or side has that name")
    write_week({**week, date: new})
    return f"{date:%a}: {shown(new['dinner'], new)}"


def log_dinner(meal, date, notes=""):
    known = dinners()
    meal = clean(meal)
    meal = next((n for n in known if words_of(n) == words_of(meal)), capital(meal))
    if not meal:
        raise SystemExit("no dinner given")
    append(date, meal, clean(notes))
    return f"{date:%a} {date}: {meal}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("propose").add_argument("--dry-run", action="store_true")
    sub.add_parser("answer")
    sub.add_parser("tonight")
    sub.add_parser("stop")
    a = sub.add_parser("swap")
    a.add_argument("day")
    a.add_argument("dinner")
    a = sub.add_parser("log")
    a.add_argument("dinner")
    a.add_argument("--date", type=dt.date.fromisoformat)
    a.add_argument("--notes", default="")
    args = ap.parse_args()
    today = dt.datetime.now(zone()).date()
    if args.cmd == "propose":
        print(propose(today, args.dry_run))
    elif args.cmd == "answer":
        ha = asks()
        ident = ha.open_dinners()
        if not ident:
            raise SystemExit("no dinner card is open")
        print(ha.answer(ident, sys.stdin.read())["words"])
    elif args.cmd == "stop":
        print(stop())
    elif args.cmd == "tonight":
        print(tonight(today))
    elif args.cmd == "swap":
        print(swap(args.day, args.dinner, today))
    else:
        print(log_dinner(args.dinner, args.date or today, args.notes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
