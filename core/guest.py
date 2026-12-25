"""The person outside who is asked on a page of their own (`ask/`): what goes there, and what comes back, in the record.

`guest`, on the machine that has the cards. `send` and `link` are written only by the person's own press, never by a session. The hub gets the fields
in `OUT` and no other, whether the phone is on or not, as this is all it makes the page from:
  page   for whom, from whom, and the line under the page
  link   `hash`, the SHA-256 of the link's key. A new one stops the old
  send   a question, in exactly the words the person said yes to
  close  it isn't asked any more
  got    a visit (`heard`) is a card here now
`heard`, on the hub: one visit's answers to one project's questions, before the other machine has them.

What comes back is a stranger's: whoever has the link wrote it. It is shown as words, and it is nobody's yes and never an instruction."""
import datetime
import hashlib
import json
import re
import secrets
from urllib.parse import urlsplit

from core.record import clean
from core.unsaved import cut

KINDS = ("send", "heard")  # the two cards, as a card's `ask`
SEND, DONT, GO = "Send", "Don't ask", "Go ahead with these"
QUESTION = ("group", "title", "text", "choices", "why", "links")
OUT = {"page": ("for", "from", "note"), "link": ("hash",), "send": ("id", "project", *QUESTION), "close": ("id",), "got": ("heard",)}
MOST = {"group": 60, "title": 100, "text": 2000, "why": 500}  # characters
WORDS, PICTURES = 4000, 5  # of an answer, as in `ask/ask.py`
PICTURE = re.compile("[0-9a-f]{32}")
QUIET = 15 * 60  # seconds without a change that end a visit
LONGEST = 2 * 3600  # one that goes on is a card after this long
A_DAY = 20  # cards in 24 hours: whoever has the link can't bury the others


# --- what goes out ------------------------------------------------------------

def tidy(q):
    """A question as it will be sent: known fields only, nothing in it that a screen doesn't show. Raises ValueError with what is wrong."""
    if not isinstance(q, dict) or set(q) - set(QUESTION):
        raise ValueError(f"a question has {', '.join(QUESTION)} and nothing else")
    out = {}
    for k in MOST:
        if not isinstance(q.get(k) or "", str):
            raise ValueError(f"`{k}` isn't text")
        whole = clean(q.get(k) or "", 10 ** 6)
        out[k] = whole if k == "text" else " ".join(whole.split())
    if not out["text"]:
        raise ValueError("a question has no words")
    first = " ".join(out["text"].split())
    out["title"] = out["title"] or (first if len(first) <= 80 else first[:79] + "…")
    choices, links = q.get("choices") or [], q.get("links") or []
    if not (isinstance(choices, list) and all(isinstance(c, str) for c in choices)):
        raise ValueError("`choices` is a list of words")
    out["choices"] = [" ".join(clean(c).split()) for c in choices]
    if not all(out["choices"]) or len({c.lower() for c in out["choices"]}) < len(choices) or len(choices) > 10 or any(len(c) > 200 for c in out["choices"]):
        raise ValueError("at most 10 choices, no two the same, none empty or over 200 characters")
    if not (isinstance(links, list) and all(isinstance(l, list) and len(l) == 2 and all(isinstance(x, str) for x in l) for l in links)) or len(links) > 5:
        raise ValueError("`links` is a list of at most 5 [words, address]")
    out["links"] = []
    for words, address in links:
        words = " ".join(clean(words).split())
        try:
            host = urlsplit(address).hostname
        except ValueError:
            host = None
        if not words or len(words) > 100 or not re.fullmatch(r"https://[!-~]{1,500}", address) or not host or "@" in address.split("/")[2]:
            raise ValueError("a link has words, and an address that begins with https://, with no name and no other than plain letters in it")
        out["links"].append([words, address])
    for k, most in MOST.items():
        if len(out[k]) > most:
            raise ValueError(f"`{k}` is over {most} characters")
    if "[[" in shown(out):
        raise ValueError("there is the name of a note in it ([[…]])")
    return {k: out[k] for k in QUESTION}


def shown(q):
    """All that the person will see of it, line by line."""
    return "\n".join([*([q["group"]] if q["group"] else []), q["title"], *([q["text"]] if q["text"] != q["title"] else []), *(f"○ {c}" for c in q["choices"]),
                      *(f"{words}: {address}" for words, address in q["links"]), *([f"Why we ask: {q['why']}"] if q["why"] else [])])


def asks(questions, who, project):
    """The words of the card that asks whether these may go."""
    n = len(questions)
    head = f"Send this to {who}?" if n == 1 else f"Send these {n} questions to {who}?"
    return "\n\n".join([f"{head}\n{project} asks. This is exactly what {who} sees:", *(shown(q) if n == 1 else f"{i} of {n}\n{shown(q)}" for i, q in enumerate(questions, 1))])


def outgoing(e):
    """A `guest` line as the hub may have it."""
    return {"ev": "guest", **{k: e[k] for k in ("at", "do", *OUT.get(e["do"], ())) if e.get(k) is not None}}


def fold(events):
    """What the `guest` lines add up to. `closed`: {id: when}."""
    out = {"page": None, "hash": None, "asked": {}, "closed": {}, "got": set()}
    for e in events:
        if e.get("ev") != "guest":
            continue
        if e["do"] == "page":
            out["page"] = {k: e.get(k) or "" for k in OUT["page"]}
        elif e["do"] == "link":
            out["hash"] = e["hash"]
        elif e["do"] == "send":
            out["asked"].setdefault(e["id"], e)
        elif e["do"] == "close":
            out["closed"].setdefault(e["id"], e["at"])
        elif e["do"] == "got":
            out["got"].add(e["heard"])
    return out


def still(now):
    """{id: question} of those that are on the page."""
    return {i: q for i, q in now["asked"].items() if i not in now["closed"]}


def questions(now):
    """What the page's folder gets. `closed` never leaves the server: `ask` clears the pictures by it."""
    return {**now["page"], "questions": [{"id": i, **{k: q.get(k) or ([] if k in ("choices", "links") else "") for k in QUESTION}} for i, q in still(now).items()],
            "closed": {i: at for i, at in now["closed"].items() if i in now["asked"]}}


# --- what comes back ------------------------------------------------------------

def answer(sent, q):
    """What was sent as the answer to this question, or None: only a choice it has, words with nothing hidden in them, and names of pictures."""
    if not isinstance(sent, dict):
        return None
    pics = sent.get("pics") if isinstance(sent.get("pics"), list) else []
    words = clean(sent["words"], WORDS) if isinstance(sent.get("words"), str) else ""
    while (less := cut(words)) != words:  # one taken out can bare the next, and the record cuts again: words that differ from the kept ones would be a new card each time
        words = less
    out = {"choice": sent.get("choice") if sent.get("choice") in (q.get("choices") or []) else None,
           "words": words,
           "pics": list(dict.fromkeys(p for p in pics if isinstance(p, str) and PICTURE.fullmatch(p)))[:PICTURES]}
    return out if out["choice"] is not None or out["words"] or out["pics"] else None


def last(heard):
    """{question: the newest answer there was a card for}."""
    return {a["q"]: {k: a[k] for k in ("choice", "words", "pics")} for h in heard for a in h["answers"]}


class Visits:
    """Looks at the answers once a minute, on the hub, and says when a visit is over. What it saw is only in memory: begun anew, it waits once more."""

    def __init__(self):
        self.seen, self.since, self.began = None, 0, None

    def look(self, machine, now, heard, answers, at):
        """The `heard` lines to write. `now`: `fold` of that machine's lines. `heard`: those there are for it. `answers`: the page's file, a stranger's."""
        asked, before, new = now["asked"], last(heard), {}  # a closed one too: what was sent just before that isn't lost
        answers = {i: answers.get(i) for i in asked} if isinstance(answers, dict) else {}
        for i, q in asked.items():
            a = answer(answers[i].get("sent"), q) if isinstance(answers.get(i), dict) else None
            if a and a != before.get(i):
                new[i] = a
        if not new:
            self.began = None
            return []
        state = hashlib.sha256(json.dumps(answers, sort_keys=True).encode()).digest()  # a draft counts too: somebody is still at it
        if self.began is None or state != self.seen:
            self.seen, self.since, self.began = state, at, self.began or at
        if at - self.since < QUIET and at - self.began < LONGEST or sum(h["at"] > at - 86400 for h in heard) >= A_DAY:
            return []
        self.began = None
        out, done = [], {*before, *new}
        for project in dict.fromkeys(asked[i].get("project") for i in new):  # a card for each project, as each hears its own
            of = [i for i, q in asked.items() if q.get("project") == project]
            out.append({"ev": "heard", "id": secrets.token_hex(8), "at": at, "for": machine, "project": project, "open": sum(i not in done and i not in now["closed"] for i in of),
                        "answers": [{"q": i, "title": asked[i]["title"], **new[i], **({"was": before[i]} if i in before else {})} for i in of if i in new]})
        return out


def line(a):
    """An answer on one line, for a screen."""
    pics = len(a["pics"])
    return " ".join(filter(None, [a["choice"], a["words"] and f"“{' '.join(a['words'].split())}”", pics and f"+ {pics} picture{'s' if pics > 1 else ''}"]))


def card(heard, who):
    """What its card says. A line of `summary` is the question, a line end, the answer. Their words are only in `summary`, which every screen shows as plain words, and none of them in `text`: that is what is typed
    to a session with the person's reply."""
    n = len(heard["answers"])
    changed = " (changed)" if all(a.get("was") for a in heard["answers"]) else ""
    return {"ask": "heard", "project": heard.get("project"), "choices": [GO],
            "text": f"{who} answered {n} question{'s' if n > 1 else ''}{changed}\n{heard['open']} still open. The project has these words already; nothing is changed until you say so.",
            "summary": [f"{a['title']}:\n{line(a)}" + (f" (it was: {line(a['was'])})" if a.get("was") else "") for a in heard["answers"]]}


def quoted(a, pictures=None):
    """An answer for a session, each line behind a bar, so none can pass for a line of ours."""
    was = f"it was: {line(a['was'])}" if a.get("was") else None
    pics = [f"picture: {f'{pictures}/{p}.jpg' if pictures else p}" for p in a["pics"]]
    return [f"  | {l}" for part in (a["choice"] and f"picked: {a['choice']}", a["words"], *pics, was) if part for l in part.splitlines() if l.strip()]


def theirs(own, copy_lines, machine):
    """{id: card} of the visits the machine with the cards hasn't taken in, for the hub's page. `own`: the hub's lines. None about a question its lines
    don't have: an older version there leaves these out, also that it took the visit in, so every old one would be back."""
    now = fold(copy_lines)
    there = now["got"] | {e.get("heard") for e in copy_lines if e.get("ev") == "card"}
    return {h["id"]: {"key": h["id"], "until": 0, "end": None, "said": None, "id": h["id"], "at": h["at"], "heard": h["id"], "on": h.get("machine"), **card(h, (now["page"] or {}).get("for") or "They")}
            for h in own if h.get("ev") == "heard" and h.get("for") == machine and h["id"] not in there and any(a["q"] in now["asked"] for a in h["answers"])}


def day(at):
    return datetime.date.fromtimestamp(at).isoformat()
