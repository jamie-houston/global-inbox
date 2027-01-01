"""A question that a session only wrote in its chat, and a turn that stopped on an error: is there one that the owner should see? By rule, no model. It reads
and decides; it sends nothing (`task-session prompt`). Its words are for the screen that asked: nothing of them is in a mark, which is all that may be kept."""
import hashlib
import json
import math
import re

from core import buttons

RESTS = 120  # seconds a session sits idle before a question in its chat is a card
CLOSING = re.compile(r"^[\s>*_#-]*(session|front desk)\b[\s*_]*[:,]", re.I)  # "Session: done" under a message is no part of what it asks
ASKS = re.compile(r"\?(?=[\s\"”’'»)*_\]`]|$)")  # not the one inside an address
SHOWN = re.compile(r"(?ms)^[ \t>]*(```|~~~).*?(?:^[ \t>]*\1|\Z)|<hc\b[^>]*>.*?(?:</hc>|\Z)")  # code, and what another session said
QUOTED = re.compile(r"`[^`]*`|“[^”]*”|\"[^\"]*\"")
SHORT = 20  # letters: "Shall I go on?" is asked at every step
ORCHESTRATOR = re.compile(r"(-orch|boss)$", re.I)


def asks(line):
    return ASKS.search(QUOTED.sub("x", line))


def letters(text):
    return re.sub(r"\W+", "", text).lower()


def question(text):
    """What is asked in its last two lines, or None. Not what it only shows: a quote, code, another session's words."""
    lines = [l for l in SHOWN.sub("", text).split("\n") if re.search(r"\w", l)]
    while lines and CLOSING.match(lines[-1]):
        lines.pop()
    line = next((l for l in reversed(lines[-2:]) if asks(l) and not l.lstrip().startswith(">")), None)
    if line is None:
        return None
    line = re.sub(r"^[\s>#-]+|[*_`]{2,}|`", "", line).strip(" *_")
    return " ".join(s for s in re.split(r"(?<=[.!?:])\s+", line) if asks(s)) or line


def same(a, b):
    """Is it the same question again, maybe with some words put before or after it?"""
    a, b = sorted((letters(a), letters(b)), key=len)
    return a == b or len(a) >= SHORT and a in b


def mark(*parts):
    return "chat-" + hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:20]


def wanted(term, role):
    """A worker's question is for the session that started it."""
    return not term.get("parent") or role in ("main", "boss") or bool(ORCHESTRATOR.search(term.get("name") or ""))


def read(term, found, now):
    """{kind: chat | error, is, asked, title, text, buttons}, {kind: later, in}, or None. `found`: (session, what was said at its end), or None.
    `asked`: a mark for each time this question was asked, the last one last."""
    state, sid, said = (term.get("status") or {}).get("state"), *(found or (None, []))
    last = said[-1] if said else {}
    turn = [term.get("address"), term.get("created_ms"), term.get("turn"), sid, last.get("id")]
    rested = now - (term.get("status_ms") or 0) / 1000
    if state == "error":
        why = last.get("text") if last.get("who") == "ai" and last.get("error") else ""
        out = {"kind": "error", "is": mark("error", *turn[:3]), "title": "It stopped on an error", "text": why or (term.get("status") or {}).get("msg") or "", "choices": ["Continue"]}
        out["asked"] = [out["is"]]
    elif state in ("idle", "done"):
        if rested < RESTS:  # what it said may not be written down yet
            return {"kind": "later", "in": math.ceil(RESTS - rested)}
        asked = question(last["text"]) if last.get("who") == "ai" and last.get("ends") and not last.get("error") else None
        if not asked:
            return None
        again = [n for n, x in enumerate(said) if x["who"] == "ai" and x.get("ends") and same(question(x["text"]) or "", asked)]
        wrote = max((n for n, x in enumerate(said) if x["who"] == "own"), default=-1)
        if again[0] < wrote and len(letters(asked)) >= SHORT:  # the owner wrote something since it was first asked, so has seen it
            return None
        again = [n for n in again if n > wrote]
        out = {"kind": "chat", "is": mark(*turn), "asked": [mark(sid, said[n]["id"]) for n in again], "title": asked, "text": last["text"], "choices": []}
    else:
        return None
    out["buttons"] = buttons.of("prompt", out)
    return out
