"""How often a job runs: a choice in plain parts, and the cron line it stands for. The only place that turns one into the other,
for the server's dashboard, the Mac's screen and the tests. A screen sends a choice, never a cron line.

A choice is {"kind": "min", "every": 5}, {"kind": "hour", "minute": 0}, {"kind": "day" | "days5", "hours": [7, 12], "minute": 15},
{"kind": "week", "day": 0, "hours": [18], "minute": 0} (0: Sunday) or {"kind": "month", "date": 3, "hours": [10], "minute": 0}.
What a job may have is in its words (`jobs.about.json`): `often` (the kinds), `mins`, `only_day`, and `usual` (the line it came with)."""
import re

PARTS = {"min": ("every",), "hour": ("minute",), "day": ("hours", "minute"), "days5": ("hours", "minute"),
         "week": ("day", "hours", "minute"), "month": ("date", "hours", "minute")}
RANGE = {"every": (1, 59), "minute": (0, 59), "day": (0, 6), "date": (1, 31)}
TIMES = 6  # the most times of a day; a week and a month have one
QUARTERS = (0, 15, 30, 45)
NUMBER = re.compile(r"[0-9]{1,2}")


def clean(choice):
    """The choice with its own parts only, each in range; None where it isn't one."""
    if not isinstance(choice, dict) or not isinstance(choice.get("kind"), str) or choice["kind"] not in PARTS:
        return None
    out = {"kind": choice["kind"]}
    for part in PARTS[out["kind"]]:
        value = choice.get(part)
        if part == "hours":
            most = TIMES if out["kind"] in ("day", "days5") else 1
            if not (isinstance(value, list) and 0 < len(value) <= most and all(type(h) is int and 0 <= h <= 23 for h in value)):
                return None
            value = sorted(set(value))
        elif not (type(value) is int and RANGE[part][0] <= value <= RANGE[part][1]):
            return None
        out[part] = value
    return out


def line(choice):
    """The cron line of a choice that `clean` took."""
    kind = choice["kind"]
    if kind == "min":
        return f"*/{choice['every']} * * * *"
    if kind == "hour":
        return f"{choice['minute']} * * * *"
    hours = ",".join(str(h) for h in choice["hours"])
    date = choice["date"] if kind == "month" else "*"
    day = {"days5": "1-5", "week": choice.get("day")}.get(kind, "*")
    return f"{choice['minute']} {hours} {date} * {day}"


def read(words):
    """The choice a cron line stands for, or None: then the job keeps it as it is until another is picked."""
    parts = str(words or "").split()
    if len(parts) != 5 or parts[3] != "*":
        return None
    minute, hour, date, _, day = parts
    every = re.fullmatch(r"\*/([0-9]{1,2})", minute)
    if every:
        return clean({"kind": "min", "every": int(every[1])}) if (hour, date, day) == ("*", "*", "*") else None
    if not NUMBER.fullmatch(minute):
        return None
    if hour == "*":
        return clean({"kind": "hour", "minute": int(minute)}) if (date, day) == ("*", "*") else None
    if not all(NUMBER.fullmatch(h) for h in hour.split(",")):
        return None
    times = {"hours": [int(h) for h in hour.split(",")], "minute": int(minute)}
    if date == "*":
        if day in ("*", "1-5"):
            return clean({"kind": "day" if day == "*" else "days5", **times})
        return clean({"kind": "week", "day": int(day) % 7, **times}) if re.fullmatch(r"[0-7]", day) else None
    return clean({"kind": "month", "date": int(date), **times}) if day == "*" and NUMBER.fullmatch(date) else None


def launchd(choice):
    """The same choice as the time keys of a Mac's launchd file."""
    if choice["kind"] == "min":
        return {"StartInterval": choice["every"] * 60}
    at = {"Minute": choice["minute"]}
    if choice["kind"] == "month":
        at["Day"] = choice["date"]
    days = {"days5": range(1, 6), "week": [choice.get("day")]}.get(choice["kind"], [None])
    times = [{**({} if day is None else {"Weekday": day}), **({} if hour is None else {"Hour": hour}), **at}
             for day in days for hour in choice.get("hours", [None])]
    return {"StartCalendarInterval": times[0] if len(times) == 1 else times}


def allowed(choice, about, now):
    """May a job with these words, on the line `now`, have this choice? Minutes past the hour are in quarters, minutes between runs are
    the few of its words and a date ends at the 28th; what it has now or came with may always be kept."""
    if choice["kind"] not in about.get("often", []):
        return False
    had = [c for c in (read(now), read(about.get("usual"))) if c]
    kept = lambda part: [c[part] for c in had if part in c]
    if "every" in choice and choice["every"] not in [*about.get("mins", []), *kept("every")]:
        return False
    if "minute" in choice and choice["minute"] not in [*QUARTERS, *kept("minute")]:
        return False
    if "date" in choice and choice["date"] > 28 and choice["date"] not in kept("date"):
        return False
    return "only_day" not in about or choice.get("day") == about["only_day"]
