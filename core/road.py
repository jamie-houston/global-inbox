"""What the hub gets for the phone's page: of the cards and messages in this machine's record the fields on a
list and no other, and only while the person has it switched on. The switch is a line in the record, `phone`; the last one counts, and one that
doesn't fit is off. Each has a secret of its own, which never leaves this machine: every id is changed with it on the way out, as one made from a
card's words could be guessed. With each switch the record also gets a new name for the hub (`ident` in `core/hub.py`), so the hub sets its copy
aside and fetches the whole half again: that is how the words of what was open come there at `on`, and leave at `off`. `SHAPE` is in the name too."""
import datetime
import hashlib
import hmac
import re
import secrets

VERSION = 3  # what the hub must know before the phone may be switched on
SHAPE = 5  # raise it when more or less goes of a line the hub may already have: the hub then fetches the whole half again, with no off and on
# What may be pressed on the page of a topic and in the box of a project: these words and no others, on the hub and here
ON_TOPIC = ("say", "start", "room", "room-now", "room-off", "done", "reopen", "first", "off", "unblock")
ON_PROJECT = ("ask", "new", "room")
ON_PAGE = frozenset((*ON_TOPIC, *ON_PROJECT))
WORDED = ("say", "ask", "new")  # these carry words of the person's, and `room` does on a project; `off` carries one of PUT_OFF, the others nothing
PUT_OFF = ("1", "7", "30")  # days
CLAIM = 600  # seconds a machine has a press for itself once it said so
WEEK = 7 * 86400  # finished work this old at the switch still goes along

# kind of line: (the id it carries, which fields go, which go of a private one or None if none of it does). `at` always goes. A field that isn't here never does
LIST = {
    "card": ("id", ("ask", "text", "choices", "recommended", "summary", "plan", "project", "until", "title", "heard"), ("until",)),  # `heard`: the hub's own name for a visit (`core/guest.py`)
    "card_end": ("card", ("how",), ("how",)),
    "snooze": ("card", ("until",), ("until",)),  # of a private card too, so the phone shows it put off
    "said": ("id", ("kind", "text", "result", "left", "project"), ("kind",)),  # and `card`, the id of the card it was said on
    "passed": ("said", ("how", "text"), None),
    # a topic or a project as `core/topics.py` gives it. It is made with everything private covered; here its ids are changed
    "view": ("of", ("what",), None),
    "taken": (None, ("press", "how", "why"), None),  # what became of a press on the page: its id is the hub's own
    "claim": (None, ("press", "until"), None),  # which machine is at it now, until when at most: the line's own `machine`
}


def line(on):
    """The line that switches it."""
    return {"ev": "phone", "on": True, "secret": secrets.token_hex(16)} if on else {"ev": "phone", "on": False}


def last(events):
    """The last switch line, whether it fits or not, or None."""
    return next((e for e in reversed(events) if e.get("ev") == "phone"), None)


def fits(e):
    """Is this a switch line that can be read?"""
    return e.get("on") is False or e.get("on") is True and isinstance(e.get("secret"), str) and len(e["secret"]) == 32


def on(events):
    """The switch line if the phone is on, or None. A line nobody can read is off."""
    e = last(events)
    try:
        return e if e and fits(e) and e["on"] and datetime.datetime.fromisoformat(e["ts"]).tzinfo else None
    except (TypeError, ValueError):
        return None


def changed(secret, ident):
    """An id as the hub has it."""
    return hmac.new(secret.encode(), ident.encode(), hashlib.sha256).hexdigest()[:16]


def pressed(events, copies):
    """What the person pressed on the hub's page and nobody, by `events`, this machine's, or a copy, did anything with yet, in the order it was pressed. Only the hub's own half counts."""
    done = {e["press"] for half in (events, *(copy.events for copy in copies)) for e in half if e.get("ev") == "taken" and isinstance(e.get("press"), str)}
    out = []  # also what another machine did with one: the first reply counts
    for copy in copies:
        new = [i for i, e in enumerate(copy.events) if e.get("ev") == "press" and isinstance(e.get("id"), str) and e["id"] not in done]
        skipped = {i for i, _ in copy.state().skipped} if new else ()
        out += [copy.events[i] for i in new if i not in skipped]
    return out


def claims(*halves):
    """{press: its newest `claim` line, whichever machine's}. `halves`: the lines of each machine. One that is live is left alone by every other."""
    out = {}
    for e in (e for half in halves for e in half):
        if e.get("ev") == "claim" and isinstance(e.get("press"), str) and type(e.get("at")) in (int, float) and type(e.get("until")) in (int, float):
            if e["press"] not in out or e["at"] >= out[e["press"]]["at"]:
                out[e["press"]] = e
    return out


def shut(e):
    """What may go of one of these lines if its words may not, or None."""
    name, _, fields = LIST[e["ev"]]
    if fields is None:
        return None
    mark = {} if e["ev"] in ("card_end", "snooze") else {"private": True}  # the card says it already
    return {**{k: e[k] for k in ("ev", "bare", "at", name, *fields) if k in e}, **mark}


def outgoing(events, skipped, dates={}):
    """{which event: the line as the hub may have it}, for those of which it may have more than that they are there. `skipped`: the ones that don't fit.
    `dates`: {card id: until} of the private cards that began put off, as that date is filed with their words, not in `events`."""
    switch = on(events)
    if not switch:
        return {}
    since = datetime.datetime.fromisoformat(switch["ts"]).timestamp() - WEEK
    before = next(i for i in range(len(events) - 1, -1, -1) if events[i] is switch)
    ended = {e["card"] for i, e in enumerate(events[:before]) if e.get("ev") == "card_end" and i not in skipped}
    cards, said, keys, out = {}, {}, {}, {}  # of each that goes, is it private; and which card had this key last
    stands = {e["of"]: i for i, e in enumerate(events[:before]) if e.get("ev") == "view" and i not in skipped}  # of what was before the switch, the newest
    for i, e in enumerate(events):
        if e.get("ev") not in LIST or i in skipped:
            continue
        ev, private = e["ev"], bool(e.get("private"))
        name, fields, _ = LIST[ev]
        if not all(re.fullmatch("[a-z_-]{1,20}", e[k]) for k in ("ask", "kind", "how") if e.get(k)):
            continue  # one of the code's own words, which go of a private line too: anything else there isn't one
        if ev == "view" and i < before and stands.get(e["of"]) != i:
            continue
        if ev == "card":
            keys[e.get("key")] = e["id"]
            if private and e["id"] in dates:
                e = {**e, "until": dates[e["id"]]}
            if e["id"] in ended:
                continue
            cards[e["id"]] = private
        elif ev in ("card_end", "snooze"):
            if e["card"] not in cards:
                continue
            private = cards[e["card"]]
        elif ev == "said":
            if e["kind"] == "say":
                continue  # what is written in a topic stays on this machine until the phone's page draws it
            if i < before and not (e["kind"] == "report" and e["at"] >= since):
                continue
            said[e["id"]] = private
        elif ev == "passed":
            if e["said"] not in said:
                continue
            private = private or said[e["said"]]
        new = {"ev": ev, "bare": True, "at": e["at"], **{k: e[k] for k in fields if e.get(k) is not None}}  # bare: there is more of it, here
        if name:
            new[name] = changed(switch["secret"], e[name])
        if ev == "view" and e.get("what", {}).get("cards"):
            new["what"] = {**e["what"], "cards": [changed(switch["secret"], c) for c in e["what"]["cards"]]}
        if ev == "view" and e.get("what", {}).get("topic"):  # a topic's note says which topic, by the id that topic has there
            new["what"] = {**e["what"], "topic": changed(switch["secret"], e["what"]["topic"])}
        if ev == "said" and e.get("key") and keys.get(e["key"]) in cards:
            new["card"] = changed(switch["secret"], keys[e["key"]])
        if ev == "passed" and e["how"] != "came":
            new.pop("text", None)
        new = shut(new) if private else new
        if new:
            out[i] = new
    return out
