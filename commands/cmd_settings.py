"""`task-session setting`, `personality` and `walk`, and what Overview's Settings screen gets. Moved here from bin/task-session as it was.

`ts.` is what stays in `task-session`, looked up at each use (`Lent` there)."""
import json
import os

from adapters import news_mac
from core import computer
from core import personality as tones

ts = None  # set by task-session as it starts


def desk_soul():
    """The soul.md of the desk's own program, where there is one with words in it: it counts before the four."""
    soul = os.path.expanduser(f"~/.config/{ts.DESK}/soul.md") if ts.DESK else None
    return soul if soul and os.path.isfile(soul) and tones.words(soul)[0] else None


def personality(name, printed):
    """How the front desk talks (core/personality.py). Where the desk's program has a soul.md of its own, that counts and is left alone."""
    soul = desk_soul()
    if printed:
        return tones.printed(ts.ROOT, f"{ts.STATE}/personality-told", ts.OWNER)
    return tones.pick(ts.ROOT, name, soul) if name else tones.listing(ts.ROOT, soul)


def this_computer():
    """What Overview's Settings screen shows and can pick from: core/computer.py, and the four ways a front desk talks."""
    from core import settings_list  # only for the screen
    soul = desk_soul()
    now = None if soul else tones.on(ts.ROOT)[0]
    return {**computer.here(), "news": computer.news(100), "settings": settings_list.fresh(), "all": settings_list.every(),
            "desk": ts.HAS_DESK, "desk_left": ts.desk_left(),
            "tones": {"soul": bool(soul), "own": not soul and now is None,
                      "ready": [{"name": n, "on": n == now, "sounds": [computer.plain(x) for x in tones.ready(ts.ROOT, n)[1].splitlines() if x.strip()]} for n in tones.NAMES]}}


def walk(page):
    """Where the walk-through of a first install is (screens/task-list/walk.js): the page it is on, or "done". Only `install.sh` begins it, so
    without its mark nothing is written."""
    mark = f"{news_mac.made()}/walk.json"
    if not os.path.isfile(mark):
        return
    if page == "done":
        os.remove(mark)
        return
    with open(f"{mark}.new", "w", encoding="utf-8") as f:
        json.dump({"page": int(page)}, f)
    os.replace(f"{mark}.new", mark)


def setting(name, value):
    """`task-session setting`: every setting and what holds now; with NAME VALUE one is changed, by the person only (core/settings_list.py)."""
    from core import settings_list
    got = settings_list.every()
    if got["groups"] is None:
        raise ts.Stop(f"{got['file']} doesn't read, so nothing is said of it")
    if name is None:
        out = [f"In {got['file']}:"]
        for group in got["groups"]:
            out += ["", group["name"], *(f"  {r['name']}: {r['now']}. {r['what']}" for r in group["rows"])]
        return "\n".join(out)
    entry = settings_list.entry_of(name)
    row = next((r for group in got["groups"] for r in group["rows"] if r["name"] == name), None)
    if not entry or not row:
        raise ts.Stop(f"there is no setting `{name}` here; `task-session setting` lists them")
    if value is None:
        return f"{name}: {row['now']}. {row['what']}"
    if not row["choices"]:
        how = f"put {entry['add']}" if entry["add"] else "mend it"
        raise ts.Stop(f"`{name}` isn't changed from here: {how} in {got['file']}")
    words = {label.lower(): v for v, label in entry["values"]} | {v: v for v, _ in entry["values"] if isinstance(v, str)}
    if value.lower() not in words:
        raise ts.Stop(f"`{name}` takes: {', '.join(label for _, label in entry['values'])}")
    code, said = settings_list.press(settings_list.TURN + name, json.dumps([row["shown"], words[value.lower()]]))
    if code != 200:
        raise ts.Stop(said)
    return said
