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

from core import unsaved

VERSION = 15  # what the hub must know before the phone may be switched on. Each side tells the other its own (`core/hub.py`), so an older one gets no word it doesn't know
SINCE = {4: ("show-plan",), 5: ("ok", "ok-off", "not-right"), 6: (), 7: (), 8: (), 9: (), 10: (), 11: (), 12: ("hand-off",), 13: (), 14: (), 15: ()}  # words on a topic, by the first road that knows them; 6 brought `ON_TALK` and 7 its "desk", 8 the box on Messages and "unfile", and 9 Ask on a result, an area and a job, none on a topic; 10 brought `ON_ORDER`, 11 `ON_JOB`, 12 Hand off, 13 `ON_MAC`, 14 Send feedback on an email, through that box, and 15 off and on for a review
SHAPE = 7  # raise it when more or less goes of a line the hub may already have: the hub then fetches the whole half again, with no off and on
# What may be pressed on the page of a topic, in the box of a project and in the box on Messages: these words and no others, on the hub and here
ON_TOPIC = ("say", "start", "room", "room-now", "room-off", "done", "reopen", "first", "off", "unblock", "show-plan", "ok", "ok-off", "not-right", "hand-off")
ON_PROJECT = ("ask", "new", "room", "ok")  # `ok` carries a time and ids: `all_ok` in core/topics.py
ON_RESULT = ("not-right", "ask")  # and on something that came out; "ask" since 9
ON_TALK = ("more", "make", "desk", "unfile")  # and on a talk, by the `of` of its lines: go on with it, make a topic of it (road 6), send it to the front desk (7), or take it off its project (8)
ON_BOX = ("box", "box-on")  # and in the box on top of Messages, on the one picture of kind "box": ask (8), or ask on an area, a job or a task, "area home | words" (9), or on emails, "mail ID ID | words" (road 14)
ON_ORDER = ("order",)  # the queue's Save, by road 10, on any one topic of those it moves; its words are the ids as it wants them, "/", and where each stood
ON_JOB = ("review", "review-tonight", "review-off", "review-on")  # Run now and Run tonight on a review the front desk starts, by road 11, and off and on by 15, on the id of its row under Jobs (core/reviews.py)
ON_MAC = {"job-off": "pause", "job-on": "resume", "job-often": "often"}  # on, off and how often for a Mac's own job, by road 13: word on the road -> the job's button
ON_PAGE = frozenset((*ON_MAC, *ON_TOPIC, *ON_PROJECT, *ON_RESULT, *ON_TALK, *ON_BOX, *ON_ORDER, *ON_JOB))
WORDED = ("say", "ask", "new", "not-right", "box", "box-on")  # these carry words of the person's, and `room` does on a project; `off` carries one of PUT_OFF, the others nothing
PUT_OFF = ("1", "7", "30")  # days
CLAIM = 600  # seconds a machine has a press for itself once it said so
WEEK = 7 * 86400  # finished work this old at the switch still goes along

# kind of line: (the id it carries, which fields go, which go of a private one or None if none of it does). `at` always goes. A field that isn't here never does
LIST = {
    "card": ("id", ("ask", "text", "choices", "recommended", "summary", "plan", "project", "until", "title", "heard", "quiet", "looked", "first", "typed"), ("until",)),  # `looked`: what who asks looked at first. `typed`: words typed on it are its answer. `heard`: the hub's own name for a visit (`core/guest.py`). `quiet`: no push for it. `first`: of a plan's card that was made again as its note changed, the id of the one it began as. And `called`, for its link
    "card_end": ("card", ("how",), ("how",)),
    "snooze": ("card", ("until",), ("until",)),  # of a private card too, so the phone shows it put off
    "said": ("id", ("kind", "text", "result", "left", "project"), ("kind",)),  # and `card`, the id of the card it was said on; of Not right `on_report`, the result's, and `look`, the bare words; of what was said on a task `key`, which is the list's own id for it
    "passed": ("said", ("how", "text", "is"), None),  # `is` and `text` of `stands`: what Messages says of an answer (`stands` in core/answers.py)
    # a topic or a project as `core/topics.py` gives it. It is made with everything private covered; here its ids are changed
    "view": ("of", ("what",), None),
    "cover": ("of", (), ()),  # this card or message is private by now: `covered`
    "taken": (None, ("press", "how", "why"), None),  # what became of a press on the page: its id is the hub's own
    "claim": (None, ("press", "until"), None),  # which machine is at it now, until when at most: the line's own `machine`
}


def unknown(version):
    """The words on a topic that a side of this version doesn't know."""
    return tuple(w for since, words in SINCE.items() if version < since for w in words)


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


def plain(name):
    """A made name that can't pass for a card number, as one in 65,000 is all digits and does: the look for those (`looked_at` in core/hub.py) would take the words of its line."""
    return f"a{name[1:]}" if name.isdigit() and unsaved.find(name) else name


def changed(secret, ident):
    """An id as the hub has it."""
    return plain(hmac.new(secret.encode(), ident.encode(), hashlib.sha256).hexdigest()[:16])


def called(key):
    """What the page knows a card's link by. The link has the card's name, which stays on this machine; the page works this out from it (`page.js`), so
    it has no secret in it. Never of a private card: a name can be guessed."""
    return plain(hashlib.sha256(key.encode()).hexdigest()[:16])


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


def covered(events):
    """The ids of the cards and messages that turned private after they were written. The words may be on the hub already: there the page passes them over
    (`lines` in core/feed.py), and here they don't go again."""
    return {e["of"] for e in events if e.get("ev") == "cover" and isinstance(e.get("of"), str)}


def shut(e):
    """What may go of one of these lines if its words may not, or None."""
    name, _, fields = LIST[e["ev"]]
    if fields is None:
        return None
    mark = {} if e["ev"] in ("card_end", "snooze") else {"private": True}  # the card says it already
    return {**{k: e[k] for k in ("ev", "bare", "at", name, *fields) if k in e}, **mark}


def renamed(what, secret):
    """What a picture says (`view`), with every id in it as the hub has it."""
    out = dict(what)
    thing = lambda x: {"thing": {**x["thing"], "id": changed(secret, x["thing"]["id"])}} if x.get("thing", {}).get("kind") == "result" else {}  # a message; the others go by a name
    did = lambda x: {"did": [{**d, "id": changed(secret, d["id"])} if "id" in d else d for d in x["did"]]} if "did" in x else {}  # the topic it started
    if what.get("cards"):
        out["cards"] = [changed(secret, c) for c in what["cards"]]
    if what.get("decided"):  # a plan is asked for by its card's id
        out["decided"] = [{**d, "id": changed(secret, d["id"])} for d in what["decided"]]
    if what.get("page"):  # a line that is a message says which, and one written on a plan on which
        out["page"] = {**what["page"], **{k: [{**x, **{f: changed(secret, x[f]) for f in ("of", "card") if f in x}, **did(x), **thing(x)} for x in what["page"][k]] for k in ("answers", "came", "talk")}}
    if what.get("quick"):  # its talks, by which the page goes on with one
        out["quick"] = [{**x, **({"of": changed(secret, x["of"])} if "of" in x else {}), **did(x), **thing(x)} for x in what["quick"]]
    if what.get("topic"):  # a topic's note says which topic, by the id that topic has there
        out["topic"] = changed(secret, what["topic"])
    return out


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
    # Only the newest picture of each thing counts, so of an older one the hub hears that there was a line: sent whole again, they were 43 of every 44 bytes
    stands = {e["of"]: i for i, e in enumerate(events) if e.get("ev") == "view" and i not in skipped}
    since_then = covered(events)
    for i, e in enumerate(events):
        if e.get("ev") not in LIST or i in skipped:
            continue
        ev, private = e["ev"], bool(e.get("private")) or e["ev"] in ("card", "said") and e["id"] in since_then
        name, fields, _ = LIST[ev]
        if not all(re.fullmatch("[a-z_-]{1,20}", e[k]) for k in ("ask", "kind", "how", "is") if e.get(k)):
            continue  # one of the code's own words, which go of a private line too: anything else there isn't one
        if ev == "view" and stands.get(e["of"]) != i:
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
            if e["kind"] in ("say", "decided"):
                continue  # what is written in a topic, and who changed a decision, stay on this machine
            if i < before and not (e["kind"] == "report" and e["at"] >= since):
                continue
            said[e["id"]] = private
        elif ev == "cover":
            if e["of"] not in cards and e["of"] not in said:
                continue
        elif ev == "passed":
            if e["said"] not in said:
                continue
            private = private or said[e["said"]]
        new = {"ev": ev, "bare": True, "at": e["at"], **{k: e[k] for k in fields if e.get(k) is not None}}  # bare: there is more of it, here
        if name:
            new[name] = changed(switch["secret"], e[name])
        if new.get("first"):
            new["first"] = changed(switch["secret"], new["first"])
        if ev == "card" and not private and e.get("key"):
            new["called"] = called(e["key"])
        if ev == "view" and e.get("what"):
            new["what"] = renamed(e["what"], switch["secret"])
        if ev == "said" and e.get("key") and keys.get(e["key"]) in cards:
            new["card"] = changed(switch["secret"], keys[e["key"]])
        if ev == "said" and e["kind"] in ("discuss", "reply") and re.fullmatch(r"t:[A-Za-z0-9_-]{1,40}", e.get("key") or ""):  # the phone has that id with its tasks
            new["key"] = e["key"]
        if ev == "said" and e.get("on_report"):
            new.update(on_report=changed(switch["secret"], e["on_report"]), look=e.get("look"))
        if ev == "passed" and e["how"] not in ("came", "stands"):
            new.pop("text", None)
        new = shut(new) if private else new
        if new:
            out[i] = new
    return out
