"""What people and sessions said to each other, in the record; and `Said` keeps the words of `core/cards.py` and `core/topics.py` too. Two kinds of line: `said`, somebody's words, and `passed`, what became of them:
`held` for its session or the desk, `sent` to one, what `came` back, `over` (nothing more is needed), `closed` (its card's thread ends here),
how an answer was dealt with: `written` (`text`: its line in the project's `decisions.md`, as it was then) or `nothing` was decided, of which the last counts,
and `stands`, the word and the sentence of `answers.stands`, copied for the phone's page, which can't see this machine's sessions.
The words of a private one are in `private.jsonl` beside the record and never in it: there the line says only that there is one, and when."""
import json
import os
import re

from core import unsaved
from core.record import Record, State

NO_PROJECT = "noproject"  # "Not this project": the name in a question's words was not the project it is on
FLAGS = ("held", "over", "closed")  # a second one of these says nothing new
DEALT = ("written", "nothing")
TALK = ("discuss", "reply")  # the kinds that make a card's thread
QUIET = 30 * 86400  # a task has no answer that ends its thread: it goes after this long
OWED = 86400  # seconds the user's words on a card or a result wait for a reply before it says none came
ANSWER_WAIT = 300  # seconds what the user wrote in a topic waits for a reply before the page says none came
NEEDS = re.compile(r"\n?^NEEDS WORK:[ \t]*(.+?)\s*\Z", re.M)  # a reply's last line, where answering took more than reading
SAID = ("said", "passed")
# what the record has of a private line. After `passed`: `core/cards.py`'s (a `snooze` has no words), then `core/topics.py`'s
OPEN = {"said": ("ev", "id", "kind", "project", "at", "moved"), "passed": ("ev", "said", "how", "at", "moved"),
        "card": ("ev", "id", "project", "at", "moved"), "card_end": ("ev", "card", "how", "said", "at", "moved"), "snooze": ("ev", "card", "at", "until"),
        "topic": ("ev", "id", "topic", "do", "todo", "project", "report", "at", "moved"),
        "session": ("ev", "id", "sid", "topic", "project", "role", "state", "status", "tab", "helper", "started", "last", "step", "joined", "pid", "at", "moved"),
        "guest": ("ev", "do", "at"),  # `core/guest.py`'s, and never private: it goes to a page on the internet
        "dated": ("ev", "id", "look", "do", "at")}  # `core/looks.py`'s, never private: words that are don't get in


def name(e):
    """What makes this line this line, so none goes in twice."""
    if e["ev"] in ("said", "card", "topic", "session", "dated"):
        return e["ev"], e.get("id")
    if e["ev"] == "guest":
        return e["ev"], e.get("do"), e.get("id") or e.get("heard") or e.get("at")
    if e["ev"] == "taken":
        return e["ev"], e.get("press")
    if e["ev"] in ("card_end", "snooze"):
        return e["ev"], e.get("card"), e["how"] if e["ev"] == "card_end" else e.get("at")
    return "passed", e.get("said"), e.get("how"), None if e.get("how") in FLAGS else e.get("at")


def fits(e):
    """Would the record take this line, with its words?"""
    return getattr(State([]), f"fits_{e['ev']}")({**e, "private": False})


def place(e):
    """Where its words are in `private.jsonl`."""
    return {"said": lambda: (e["id"], None), "passed": lambda: (e["said"], e["how"]), "card": lambda: (e["id"], "card"),
            "card_end": lambda: (e["card"], e["how"]), "topic": lambda: (e["id"], "topic"), "session": lambda: (e["id"], "session")}[e["ev"]]()


class Said:
    def __init__(self, folder, machine):
        self.record = Record(folder, machine)
        self.path = f"{self.record.folder}/private.jsonl"
        self.last = None, []  # the lines as worked out last, and from how much

    def words(self):
        """{place: the words}. A line cut short by a crash is left out: its line in the record was never written."""
        out = {}
        try:
            with open(self.path, "rb") as f:
                for line in f.read().split(b"\n"):
                    try:
                        e = json.loads(line)
                        out.setdefault((e["id"], e["how"]), dict(e["words"]))
                    except (ValueError, KeyError, TypeError):
                        continue
        except FileNotFoundError:
            pass
        return out

    def hide(self, rows):
        """Put private words away, on the disk, before the record says that they are there. Only inside `alone()`."""
        if not rows:
            return
        with open(self.path, "a+b", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
            size = f.seek(0, os.SEEK_END)
            f.seek(max(size - 1, 0))
            cut = f.read(1) not in (b"", b"\n")
            f.write((b"\n" if cut else b"") + "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode())
            f.flush()
            os.fsync(f.fileno())

    def add(self, *events, known=False):
        """Write these lines, all at once. `known`: leave out those that are there already."""
        with self.record.alone():
            self.put(*events, known=known)

    def put(self, *events, known=False):
        """`add`, for one who looked first: only inside `alone()`."""
        there = {name(e) for e in self.record.events if e.get("ev") in OPEN} if known else set()
        hidden = self.words() if known else {}
        lines, rows = [], []
        for e in map(unsaved.cut, events):  # before the private ones go to a file of their own
            if name(e) in there:
                continue
            there.add(name(e))
            if e.get("private"):
                bare = {k: e[k] for k in OPEN[e["ev"]] if k in e}
                if place(e) not in hidden:
                    rows.append(dict(zip(("id", "how"), place(e)), words={k: v for k, v in e.items() if k not in bare and k != "private"}))
                e = dict(bare, private=True)
            lines.append(e)
        self.hide(rows)
        if lines:
            self.record.add(*lines)
            self.wrote()

    def wrote(self):
        """Lines went in: for whoever wants to do something then."""

    def lines(self, *kinds):
        """These kinds of line with their words, in the order they were written."""
        size = os.path.getsize(self.path) if os.path.exists(self.path) else 0
        now = len(self.record.refresh().events), size
        if self.last[0] != now:
            state, words = self.record.state(), self.words()
            skipped, out = {i for i, _ in state.skipped}, []
            for i, e in enumerate(state.events):
                if e.get("ev") in OPEN and i not in skipped:
                    gone = {"text": "(its words are gone)"} if e["ev"] in ("said", "card") or e.get("how") == "came" else {}
                    out.append({**e, **words.get(place(e), gone)} if e.get("private") else e)
            self.last = now, out
        return [e for e in self.last[1] if e["ev"] in kinds]

    def events(self):
        """What was said, by when: a line that was taken in late is still in its place."""
        return sorted(self.lines(*SAID), key=lambda e: e["at"])

    def log(self):
        return fold(self.events())


def thread(m):
    """The card it was said on: by its key, or, on the hub, which gets that of a task only, by the id it has there. Of Not right the report, or the topic, it was said of."""
    return m.get("key") or m.get("card") or m.get("on_report")


def turns(m, now, gone=lambda sid: False):
    """What a message says on its card, as `discuss` and `reply`. Two kinds have their reply in what `came`: what was written on a plan, which its topic answers
    (`say` with the card's key), and Not right. `none`: no reply will come, and why. `slow`: a session has the words (`talks.talked` says the same), unless it ended (`gone(sid)`)."""
    if m["kind"] in TALK and not m.get("on_report"):
        return [{**m, "none": ""}] if m["kind"] == "discuss" and now - m["at"] > OWED else [m]
    if m["kind"] != "say" and not m.get("on_report"):
        return []
    came, words = m["came"], m["text"]
    if m.get("on_report") and (m.get("look") or "\n") in words:  # else its words are covered
        words = m["look"]
    failed = m.get("failed")
    none = {} if came else {"none": failed.get("why") or ""} if failed else {"none": "The front desk has dealt with it."} if m["over"] else (
        {"none": ""} if now - m["at"] > (ANSWER_WAIT if m["kind"] == "say" else OWED) else {})
    sent = m.get("sent") or {}
    if none.get("none") == "" and m["kind"] == "say" and sent.get("sid") and not sent.get("run") and now - m["at"] <= OWED and not gone(sent["sid"]):
        none = {"slow": True}
    return [{**m, "kind": "discuss", "text": words, **none}, *([{**m, "kind": "reply", "text": NEEDS.sub("", came["text"]).strip() or came["text"], "at": came["at"], "asked": m["at"],
          **({k: came.get(k) for k in ("private", "moved", "mac")} if came.get("private") else {})}] if came else [])]


def owed(found, now, since=0):
    """Is a reply to the user still to come on this thread? They spoke last, within a day, and nothing says that none will.
    `since`: when this version of the card was made; what was said before it, it has answered."""
    return bool(found) and found[-1]["kind"] == "discuss" and "none" not in found[-1] and found[-1]["at"] > max(now - OWED, since)


def replied(found):
    """Did the user get the last word there, and hasn't said anything since?"""
    return bool(found) and found[-1]["kind"] == "reply"


def fold(events):
    """Every message, oldest first, with what became of it."""
    out = {}
    for e in events:
        if e["ev"] == "said" and e["id"] not in out and e["kind"] != "decided":  # a changed decision is no message: a line of who changed what
            if e["kind"] == "reply":  # it answers everything the user said on that card so far
                for m in out.values():
                    if m["kind"] == "discuss" and thread(m) == thread(e) and not m["came"]:
                        m["came"] = {k: e[k] for k in ("text", "at", "private", "moved") if k in e}
            out[e["id"]] = {**e, "held": False, "sent": None, "came": None, "over": False, "closed": False, "dealt": None, "stands": None}
    for e in events:
        m = out.get(e["said"]) if e["ev"] == "passed" else None
        if not m:
            continue
        if e["how"] in FLAGS:
            m[e["how"]] = True
        elif e["how"] in DEALT:
            m["dealt"] = e
        elif e["how"] == "stands":
            m["stands"] = e
        elif e["how"] == NO_PROJECT:
            m["project"] = None
        elif e["how"].startswith("did-"):  # what the front desk did with it (`core/talks.py`)
            m.setdefault("did", []).append(e)
        elif e["how"] in ("taken", "failed", "desk"):  # what the user wrote in a topic: an answering run has it, or none will come
            m[e["how"]] = e
        elif e["how"] in ("sent", "came") and (not m[e["how"]] or e["at"] < m[e["how"]]["at"]):  # two readers may both have noted what came: the first counts
            m[e["how"]] = e
    for m in out.values():  # a talk taken off its project: what went on it goes too
        head = out.get(m.get("after"))
        if head and head["project"] is None and m.get("box"):
            m["project"] = None
    return list(out.values())


def talk(log, now, gone=lambda sid: False):
    """{card: every message back and forth on it, since it was last closed}. The screens fold the older ones."""
    out = {}
    for m in log:
        key, said = thread(m), turns(m, now, gone)
        if not said or not key:
            continue
        t = out.setdefault(key, [])
        if t and key.startswith("t:") and 0 < t[-1]["at"] < m["at"] - QUIET:
            t.clear()
        t += said
        if m["closed"]:
            t.clear()
        t.sort(key=lambda x: x["at"])  # a reply may be younger than what was written after its question
    return {k: t for k, t in out.items() if t and (not k.startswith("t:") or t[-1]["at"] > now - QUIET)}
