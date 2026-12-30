"""The items that hang on a topic, such as an issue or a pull request. The topic's lines in the record have their ids and nothing else (core/topics.py); how they are
is asked of their source each time somebody looks, and `Item.out` says what of it that one may see. Without `sources` in the settings an id is all there is."""
import concurrent.futures
import re
import time

from core import items, sources

ADDRESS = re.compile(r"github:([a-z0-9][a-z0-9_-]*/[a-z0-9._-]+)#([0-9]+)")
UNKNOWN = "No source in the settings knows this address, or what is there can't be hung on a topic by you"


class NotFound(Exception):
    """Why nothing can be hung on a topic, in words for whoever asked."""


def address(ref):
    """The web address that an id of GitHub's says by itself, for when there is no source to ask; else None. GitHub sends /issues/N on to a pull request."""
    m = ADDRESS.fullmatch(ref)
    return f"https://github.com/{m[1]}/issues/{m[2]}" if m else None


def find(url, place):
    """(its id, is it private) of the item at this address, for one who asks from this place. It is read once, as only then its own level is known."""
    found, wrong = sources.configured()
    why = None  # another source may know the address too, such as that of a second account
    for source in found:
        shown = items.may(blank(f"{source.name}:1", source.level), place)
        try:
            ref = sources.ref_of(source, url)
            if ref is None:
                continue
            item = sources.read(source, sources.about(source)["level"], [ref], text=False)[0]
        except sources.Failed as e:
            if shown != "words":
                continue
            why = f"Nothing was added, as {source.name} couldn't be asked: {e}"
            continue
        if not item.out(place):
            continue
        if item.state != "gone":
            return item.ref, item.level == "private"
        why = why or "Nothing was added: there is nothing at that address, or it isn't visible to you"
    raise NotFound(why or UNKNOWN + (f". {len(wrong)} of the sources are set up wrong: `items list` at a terminal says how" if wrong else ""))


def blank(ref, level):
    """An item of which only the id is known."""
    return items.take({"ref": ref, "kind": "issue", "state": "gone"}, ref.split(":")[0], level)


def unnamed(wrong):
    """The level of a source that isn't among the good ones: no source at all is open, but one that is set up wrong may be a private one."""
    return "private" if wrong else "open"


def known(held, place):
    """Those of these whose id this place may have, by their line in the record and by how strict their source is in the settings now."""
    found, wrong = sources.configured()
    levels, other = {s.name: s.level for s in found}, unnamed(wrong)
    return [h for h in held if items.may(blank(h["ref"], "private" if h.get("private") else levels.get(h["ref"].split(":")[0], other)), place)]


def read(held, place, now=None, fresh=False, turned=None):
    """What this place may see of these, in their order: {"items": [as `out` gives it, `seen`: when its source last said so; or only its `ref`, where that isn't known],
    "problems": [{"source", "why"}], "hidden": how many aren't shown}. `held`: [{"ref", "private"}], as the topic has them.
    `fresh`: no copy will do. `turned`: is called with each id that isn't private in the record and turns out to be."""
    now = now or time.time()
    found, wrong = sources.configured()
    by, other = {s.name: s for s in found}, unnamed(wrong)
    asked = {}
    for h in held:
        if h["ref"].split(":")[0] in by:
            asked.setdefault(h["ref"].split(":")[0], []).append(h["ref"])
    with concurrent.futures.ThreadPoolExecutor(max(1, len(asked))) as pool:  # a slow source holds up no other
        got = dict(zip(asked, pool.map(lambda name: sources.hung(by[name], asked[name], now, fresh), asked)))
    out, hidden, problems = [], 0, []
    for h in held:
        name = h["ref"].split(":")[0]
        level, _, some = got.get(name, (other, None, {}))  # no source: its id is all there is, and as private as its line in the record
        item, at = some.get(h["ref"], (None, None))
        item = item or blank(h["ref"], level)
        if h.get("private"):
            item.level = "private"
        elif item.level == "private" and turned and name in got:
            turned(h["ref"])
        said = item.out(place)
        if not said:
            hidden += 1
        elif at is None:
            out.append({"ref": h["ref"], "url": address(h["ref"])})
        else:
            if name in by and by[name].read_only and "can" in said:
                said["can"] = {}  # also what a copy from before the setting says
            out.append({**said, "ref": h["ref"], "seen": at})  # after a repo is renamed still the id that the topic has
    for name, (level, why, _) in got.items():
        if why and items.may(blank(f"{name}:1", level), place) == "words":
            problems.append({"source": name, "why": why})
    return {**({} if place == "screen" else {"words": items.WORDS}), "items": out, "problems": problems, "hidden": hidden}


def ago(at, now):
    n = int(max(0, now - at) // 60)
    for size, word in ((1440, "day"), (60, "hour"), (1, "minute")):
        if n >= size:
            return f"{n // size} {word}{'s' * (n // size != 1)} ago"
    return "just now"


def lines(held, place, now=None, turned=None):
    """The same as lines to print. To whoever isn't the user the first one says that these are other people's words."""
    if not held:
        return []
    now = now or time.time()
    got, out = read(held, place, now, turned=turned), []
    for i in got["items"]:
        if "seen" not in i:
            out.append(f"{i['ref']}{'  ' + i['url'] if i['url'] else ''}")
            continue
        turn = {"me": "the user's turn" if place != "screen" else "your turn", "other": "their turn"}.get(i.get("turn"))
        says = "gone, or no longer visible" if i["state"] == "gone" else i.get("says") or i["state"]
        turn = ": ".join(filter(None, [turn, i.get("why")])) if turn else i.get("why")
        out.append("  ".join(filter(None, [f"“{i['title']}”" if i["title"] else "", " · ".join(filter(None, [says, turn])), i["ref"], f"(read {ago(i['seen'], now)})"])))
    out += [f"{p['source']} can't be read now: {p['why']}" for p in got["problems"]]
    out += [f"{got['hidden']} not shown"] if got["hidden"] else []
    return out if place == "screen" or not got["items"] else [items.WORDS, *out]
