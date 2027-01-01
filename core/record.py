"""This machine's record: `record.jsonl`, one line per event, only ever added to. Tasks, questions and the worker's state are
worked out from it each time, so there is no second file to disagree with it, and a crash loses at most the line being written."""
import contextlib
import datetime
import fcntl
import json
import os
import re
import secrets
import time
import unicodedata

from core import road, unsaved

CLOSE = "close"  # the one answer to a finished or can't card that ends the task; other words send it back
CARDS = ("question", "finished", "cant", "alert")  # the kinds that ask something of a person


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def clean(text, limit=4000):
    """Words from an agent, safe to print in a terminal: nothing that steers it, turns the direction of the words or takes no room."""
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", re.sub("[\u2028\u2029]", "\n", str(text)))
    if not text.isascii():
        text = "".join(c for c in text if unicodedata.category(c) not in ("Cf", "Cs"))  # Cs: half a character, which can't be written to a file
    return text.strip()[:limit]


def spoken(text, before):
    """An agent's words to print: every line after the first begins with `before` and a bar, so none can pass for a line of `gi`'s own."""
    return f"\n{before}| ".join([" ".join(l.split()) for l in str(text).splitlines() if l.strip()] or [""])


def clock(at):
    """A time to come, in seconds since 1970, as a person reads it."""
    then = datetime.datetime.fromtimestamp(at)
    return then.strftime("%H:%M" if then.date() == datetime.date.today() else "%b %-d at %H:%M")


class NotTaken(Exception):
    """Why an answer isn't used."""


class Record:
    def __init__(self, folder, machine):
        self.folder, self.machine = os.path.realpath(folder), machine
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        self.path = f"{self.folder}/record.jsonl"
        self.events, self.read_to, self.file = [], 0, None  # `file`: which file was read, as it may be replaced (`core/snapshots.py`)
        self.at, self.lines, self.broken = [], 0, []  # the line each event is on, how many lines were read, and those that are no event at all

    def refresh(self):
        """Read what was added since last time. Only whole lines count."""
        try:
            now_there = os.stat(self.path)
        except FileNotFoundError:
            return self
        if self.file not in (None, now_there.st_ino):  # replaced: read it from the start
            self.events, self.read_to, self.at, self.lines, self.broken = [], 0, [], 0, []
        self.file = now_there.st_ino
        if now_there.st_size > self.read_to:
            with open(self.path, "rb") as f:
                f.seek(self.read_to)
                new = f.read()
            new = new[:new.rfind(b"\n") + 1]
            self.read_to += len(new)
            for self.lines, line in enumerate(new.split(b"\n")[:-1], self.lines + 1):
                try:
                    e = json.loads(line) if line.strip() else None
                except (ValueError, RecursionError):  # cut short by a crash (the next writer ends it), or damaged
                    e = {}
                if isinstance(e, dict) and type(e.get("n")) is int:
                    self.events.append(e)
                    self.at.append(self.lines)
                elif line.strip():
                    self.broken.append(self.lines)
        return self

    @contextlib.contextmanager
    def alone(self):
        """Nobody else writes meanwhile: look, decide, then `add`."""
        with open(f"{self.folder}/record.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.whole()
            yield self

    def whole(self):
        """Read on, and end a last line a crash cut short before anything is numbered: with only its end missing, it is a line that counts."""
        if os.path.exists(self.path) and os.path.getsize(self.path) > self.refresh().read_to:
            with open(self.path, "ab") as f:
                f.write(b"\n")
            self.refresh()

    def add(self, *events):
        """Only inside `alone()`, or after `whole()`. All of `events` go in with one write."""
        events = [self.fit_to_keep(e) for e in events]
        n = self.events[-1]["n"] if self.events else 0
        lines = [dict({"n": n + i, "ts": now(), "machine": self.machine}, **self.mark(), **e) for i, e in enumerate(events, 1)]
        data = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in lines).encode()
        with open(self.path, "ab") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        self.refresh()
        return lines

    def fit_to_keep(self, e):
        """The last place a card number or a password can be stopped, for a way in that doesn't look itself."""
        return unsaved.cut(e)

    def mark(self):
        """A random mark, new on every line: two lines of one number are told apart by it (`core/hub.py`)."""
        return {"mark": secrets.token_hex(4)}

    def write(self, *events):
        with self.alone():
            return self.add(*events)

    def message(self, kind, sender, to, text, task, **more):
        """A message event. `sender` and `to`: (name, kind), the kind being person, agent or job."""
        day = datetime.date.today().strftime("%Y%m%d")
        return dict({"ev": "message", "id": f"{day}-{self.machine}-{secrets.token_hex(4)}", "kind": kind, "task": task,
                     "from": {"name": sender[0], "kind": sender[1]}, "to": {"name": to[0], "kind": to[1]}, "text": clean(text)}, **more)

    def closing(self, task, own):
        """The lines that close a task. `own`: a person's own click or typing. Only that also ticks it in the list it came from, and only while
        it has its label there. One that is held isn't ticked: what the skipped line said of it isn't known."""
        tick = own and not task["held"] and task["seen"] and task["seen"]["on"] and not task["tick"]
        return [{"ev": ev, "task": task["id"]} for ev, wanted in (("closed", not task["closed"]), ("tick", tick)) if wanted]

    def answer(self, card, words, sender, to, own=False, state=None, **more):
        """Only inside `alone()`: the first answer counts. (its task, did that close it). `own`: as in `closing`.
        `state`: the record as it stands, if the caller has worked it out already."""
        if not card:
            raise NotTaken("isn't for a question in this record")
        if "answer" in card:
            raise NotTaken(f"is already answered: {card['answer']['text']}")
        task = (state or self.state()).tasks[card["task"]]
        if task["closed"]:
            raise NotTaken(f"is about {task['id']}, which is closed")
        if task["held"]:
            raise NotTaken(held(task["id"]))
        words = next((c for c in card.get("choices") or [] if c.lower() == words.lower()), words)
        closes = card["kind"] != "question" and card.get("choices") == [CLOSE] and (words == CLOSE or bool(task["attrs"].get("notice")))  # no work is on a notice's task
        self.add(self.message("answer", sender, to, words, task["id"], re=card["id"], **more), *(self.closing(task, own) if closes else []))
        return task, closes

    def state(self):
        return State(self.refresh().events)

    def unfit(self):
        """What to say of the lines that are skipped, each line once ever: `skipped.json` beside the record has those already told."""
        path, state = f"{self.folder}/skipped.json", self.state()
        try:
            with open(path, encoding="utf-8") as f:
                told = json.load(f)
        except (OSError, ValueError):
            told = []
        lines = {**{n: None for n in self.broken}, **{self.at[i]: name for i, name in state.skipped}}
        new = sorted(n for n in lines if n not in told)
        if new:
            with open(f"{path}.new", "w", encoding="utf-8") as f:
                json.dump(sorted(lines), f)
            os.replace(f"{path}.new", path)
        return [f"line {n} of {self.path} doesn't fit, so it is skipped (it stays in the file)." +
                (f" {lines[n]} is held for it: `gi show {lines[n]}`, then `gi close {lines[n]}`." if lines[n] else "") for n in new]


def held(name):
    return f"is about {name}, which is held: a line about it in the record doesn't fit, and it may have said something else. `gi close {name}` takes it off the queue"


def words(d, *names):
    return all(isinstance(d.get(k), str) for k in names)


def maybe(d, *names):
    return all(d.get(k) is None or isinstance(d[k], str) for k in names)


def party(d):
    return isinstance(d, dict) and words(d, "name", "kind")


def texts(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def moment(d):
    """Its `at`: seconds, of a time a clock can show."""
    return type(d.get("at")) in (int, float) and 0 <= d["at"] < 1e11


class State:
    """What the events add up to. A line that doesn't fit what came before it is skipped, whole: `fits` looks before anything is changed.
    A task it is about is held: no run, no answer and no tick, as what the line said may have forbidden them. It can only be closed."""

    def __init__(self, events):
        self.tasks, self.cards, self.messages, self.worker, self.stop, self.ends = {}, {}, [], None, None, {}
        self.last = {}  # the last run of each saved mix, by its name
        self.back = {}  # by agent: what its newest run that ended said of when its plan has room again, or None
        self.settled, self.refused, self.forwards = set(), [], []  # answers by id: taken or not, not used, and given here for another machine
        self.said, self.asked, self.pressed = set(), set(), set()  # ids of what was said (`core/said.py`), of what was asked (`core/cards.py`) and of presses on the phone's page
        self.out = {}  # what goes back to the list a task came from, in order
        self.skipped, self.numbers, self.events = [], 0, events  # skipped: (which event, the task held for it or None)
        for i, e in enumerate(events):
            if self.fits(e):
                getattr(self, "on_" + e["ev"], lambda e: None)(e)
            else:
                self.skipped.append((i, self.skip(e)))

    def skip(self, e):
        """Leave a line out, on the safe side. The task it is about, or None."""
        if e.get("ev") == "message" and e.get("kind") in CARDS:
            self.numbers += 1  # the cards after it keep their numbers
        if isinstance(e.get("id"), str):
            self.settled.add(e["id"])  # an answer given elsewhere isn't taken a second time
        card = self.cards.get(e["re"]) if isinstance(e.get("re"), str) else None
        about = [n for n in (card and card["task"], e.get("task")) if isinstance(n, str) and n in self.tasks]
        for name in about:  # two, if it names one task and answers another's question
            self.tasks[name]["held"] = True
        return about[0] if about else None

    def on_skipped(self, e):
        """Another machine skipped a line and says only this much of it."""
        self.numbers += e.get("card") is True
        if e.get("task") in self.tasks:
            self.tasks[e["task"]]["held"] = True

    def fits(self, e):
        try:
            at = datetime.datetime.fromisoformat(e.get("ts"))
        except (TypeError, ValueError):
            return False
        if at.tzinfo is None or not words(e, "ev") or not maybe(e, "task"):
            return False
        return bool(getattr(self, "fits_" + e["ev"], lambda e: True)(e))

    def fits_message(self, e):
        if not (words(e, "id", "kind", "task", "text") and party(e.get("from")) and party(e.get("to"))) or e["id"] in self.settled:
            return False
        if e["kind"] == "task":
            attrs = e.get("attrs")
            return e["task"] not in self.tasks and isinstance(attrs, dict) and words(attrs, "project") and maybe(attrs, "agent") and ("ref" not in attrs or words(attrs, "ref"))
        if e["task"] not in self.tasks:
            return False
        if e["kind"] == "answer":
            card = self.cards.get(e["re"]) if words(e, "re") else None
            return card and card["task"] == e["task"] and "answer" not in card
        proof = e.get("proof")
        return (e.get("choices") is None or texts(e["choices"])) and (proof is None or isinstance(proof, dict) and texts(proof.get("files")) and "tests" in proof
                                                                    and maybe(proof, "tests") and words(proof, "repo", "base") and (not proof["files"] or words(proof, "branch")))

    def fits_refused(self, e):
        return words(e, "id", "task", "text")

    def fits_forward(self, e):
        return words(e, "id", "re", "task", "text", "for", "via", "routes") and party(e.get("from")) and party(e.get("to"))

    def fits_started(self, e):
        return e.get("task") in self.tasks and words(e, "run", "agent") and maybe(e, "model") and texts(e.get("with")) and (
            e.get("bare") is True or words(e, "branch", "base", "folder", "repo", "work", "gitdir"))

    def fits_ended(self, e):
        return e.get("task") in self.tasks and words(e, "how") and maybe(e, "run", "text", "after") and (e.get("after") is None or e["after"] in self.tasks)

    def fits_seen(self, e):
        t = self.tasks.get(e.get("task"))
        if not t or "ref" not in t["attrs"]:
            return False
        seen = {**(t["seen"] or {}), **e}
        return (words(seen, "title", "project") and maybe(seen, "text", "agent") and type(seen.get("on")) is bool and
                (seen.get("bare") is True or {"agent", "never", "busy", "private"} <= set(seen)) and isinstance(seen.get("has") or {}, dict))

    def fits_told(self, e):
        return type(e.get("out")) is int and e["out"] in self.out and words(e, "state")

    def fits_tick(self, e):
        return self.fits_told(e) if "out" in e else e.get("task") in self.tasks

    def fits_closed(self, e):
        return e.get("task") in self.tasks

    def fits_worker(self, e):
        return "agent" in e and "model" in e and maybe(e, "agent", "model", "mix")

    def fits_dated(self, e):
        """A look promised for a day (`core/looks.py`)."""
        return (words(e, "id", "look", "do") and moment(e) and maybe(e, "words", "how", "from", "until", "project", "by", "topic", "wait", "sid") and
                (e.get("due") is None or moment({"at": e["due"]})) and (e.get("times") is None or texts(e["times"])))

    def fits_said(self, e):
        return (words(e, "id", "kind") and moment(e) and e["id"] not in self.said and (e.get("private") is True or words(e, "text")) and
                maybe(e, "project", "by", "key", "todo", "topic", "about", "look", "result", "left", "step"))

    def fits_passed(self, e):
        return words(e, "said", "how") and moment(e) and maybe(e, "sid") and (
            e["how"] != "sent" or type(e.get("start")) is int or e.get("bare") is True) and (e["how"] != "came" or e.get("private") is True or words(e, "text"))

    def fits_topic(self, e):
        steps = e.get("steps") or []
        return (words(e, "id", "topic", "do") and moment(e) and maybe(e, "todo", "project", "report", "step", "is", "on") and
                all(type(e.get(k, 0)) in (int, float) for k in ("until", "order")) and
                isinstance(steps, list) and all(isinstance(s, dict) and words(s, "id", "words") and type(s.get("n", 0)) is int for s in steps) and
                (e.get("private") is True or maybe(e, "name", "title", "about", "note", "result", "left", "why")))

    def fits_session(self, e):
        return (words(e, "id", "sid", "state") and moment(e) and maybe(e, "topic", "project", "role", "status", "step") and
                (e.get("private") is True or maybe(e, "name")) and all(type(e.get(k, 0)) in (int, float) for k in ("started", "last", "joined", "pid")))

    def fits_view(self, e):
        """What the phone's page gets of a topic or a project: worked out here by `core/topics.py`, private things covered."""
        return words(e, "of") and moment(e) and isinstance(e.get("what", {}), dict)

    def fits_card(self, e):
        """A field it doesn't know stays, unread: a later version may ask for more than an answer."""
        return (words(e, "id") and moment(e) and e["id"] not in self.asked and (e.get("private") is True or words(e, "text") and (e.get("bare") is True or words(e, "key"))) and
                maybe(e, "key", "ask", "title", "note", "plan", "plan_is", "project", "todo", "topic", "by", "was") and
                all(e.get(k) is None or texts(e[k]) for k in ("choices", "summary")) and (e.get("recommended") is None or type(e["recommended"]) is int) and type(e.get("until", 0)) in (int, float))

    def fits_card_end(self, e):
        return words(e, "card", "how") and moment(e) and e["card"] in self.asked and maybe(e, "said", "why")

    def fits_snooze(self, e):
        return words(e, "card") and moment(e) and e["card"] in self.asked and type(e.get("until")) in (int, float) and e["until"] >= 0

    def fits_phone(self, e):
        return road.fits(e)

    def fits_press(self, e):
        """What the person pressed on the phone's page. Only the hub's own half has these; `card` is the id the hub knows it by, also of a topic or a project."""
        return words(e, "id", "card", "text") and moment(e) and e["id"] not in self.pressed and (e.get("do") in ("answer", "discuss", "snooze", "back", "seen") or e.get("do") in road.ON_PAGE)

    def fits_taken(self, e):
        """What this machine did with a press of the hub's: `why` is one word, for the page to put into its own."""
        return words(e, "press") and moment(e) and e.get("how") in ("taken", "unused") and maybe(e, "why")

    def fits_claim(self, e):
        """A machine is at this press, `until` then at most: another one may be there too."""
        return words(e, "press") and moment(e) and type(e.get("until")) in (int, float)

    def fits_cover(self, e):
        """What this card or message says is private by now, though it wasn't when it was written: `covered` in `core/road.py`."""
        return words(e, "of") and moment(e)

    def fits_guest(self, e):
        """What the person outside is asked (`core/guest.py`)."""
        needs = {"page": ("for", "from"), "link": ("hash",), "send": ("id", "title", "text"), "close": ("id",), "got": ("heard",)}.get(e.get("do"))
        return bool(needs) and words(e, *needs) and moment(e) and maybe(e, "note", "project", "card", "group", "why") and texts(e.get("choices") or []) and (
            isinstance(e.get("links") or [], list) and all(texts(l) and len(l) == 2 for l in e.get("links") or []))

    def fits_heard(self, e):
        """One visit's answers, on the hub: checked there already, and again before they are a card."""
        says = lambda a: isinstance(a, dict) and maybe(a, "choice") and words(a, "words") and texts(a.get("pics"))
        return (words(e, "id", "for") and moment(e) and maybe(e, "project") and type(e.get("open")) is int and isinstance(e.get("answers"), list) and bool(e["answers"]) and
                all(says(a) and words(a, "q", "title") and (a.get("was") is None or says(a["was"])) for a in e["answers"]))

    def on_press(self, e):
        self.pressed.add(e["id"])

    def on_card(self, e):
        self.asked.add(e["id"])

    def on_said(self, e):
        self.said.add(e["id"])

    def on_message(self, e):
        m = dict(e, delivered=e["ts"])
        self.messages.append(m)
        self.settled.add(m["id"])
        t = self.tasks.get(m["task"])
        if m["kind"] == "task":
            self.tasks[m["task"]] = {"id": m["task"], "title": m["text"], "attrs": m["attrs"], "text": "", "seen": None, "messages": [m], "runs": [], "running": False,
                                     "closed": None, "held": False, "after": None, "laters": 0, "ended": None, "report": None, "proof": None, "card": None, "tick": None}
            return
        t["messages"].append(m)
        if m["kind"] in CARDS:
            self.numbers += 1
            m["number"] = self.numbers  # its number for good, so an answer never lands on another question
            self.cards[m["id"]] = m
            t["card"] = m
            t["proof"] = m.get("proof") or t["proof"]
        elif m["kind"] == "answer":
            m["delivered"] = None  # until a run starts with it
            self.cards[m["re"]]["answer"] = m
            t["card"], t["laters"], t["after"] = None, 0, None
        elif m["kind"] == "note":
            t["report"] = m["text"]

    def on_refused(self, e):
        self.settled.add(e["id"])
        self.refused.append(e)

    def on_forward(self, e):
        self.forwards.append(e)

    def on_started(self, e):
        t = self.tasks[e["task"]]
        if not t["runs"]:
            self.tell(t, e, "take")
        t["runs"].append(e)
        t["running"] = True
        for m in t["messages"]:
            if m["id"] in e["with"]:
                m["delivered"] = e["ts"]

    def on_ended(self, e):
        t = self.tasks[e["task"]]
        t["ended"], t["running"] = e["how"], e["how"] == "again"  # again: the worker hands it straight back
        if e.get("run") and t["runs"] and e["how"] not in ("again", "stopped"):
            self.back[t["runs"][-1]["agent"]] = e.get("until")
        t["after"] = e.get("after")
        t["laters"] = t["laters"] + 1 if e["how"] == "later" and e.get("counts", True) else t["laters"] if e["how"] in ("later", "again", "stopped") else 0
        if e["how"] not in ("again", "stopped"):
            self.ends[e["how"]] = self.ends.get(e["how"], 0) + 1
        if self.worker and self.worker.get("mix"):
            self.last[self.worker["mix"]]["at"] = e["ts"]
        if e.get("text"):
            t["report"] = e["text"]
        said = {"done": "done, to look at", "asked": "asks", "blocked": f"waits for {t['after']}", "cant": "can't", "later": "will try again"}.get(e["how"])
        if said and e.get("counts", True):
            words = t["card"]["text"] if e["how"] == "asked" and t["card"] else e.get("text") or ""
            line = " ".join(f"{e['ts'][:10]} gi {t['id']} {said}: {words}".split())
            self.tell(t, e, "note", line if len(line) <= 200 else line[:199] + "…")

    def on_seen(self, e):
        """What the list a task came from says of it now. On the hub a private one may have no `text`."""
        t = self.tasks[e["task"]]
        t["seen"] = {**(t["seen"] or {}), **{k: v for k, v in e.items() if k not in ("n", "ts", "machine", "ev", "task")}}
        t["title"], t["text"], t["attrs"] = t["seen"]["title"], t["seen"].get("text", ""), {"project": t["seen"]["project"], "ref": t["attrs"]["ref"]}
        if t["seen"]["agent"]:
            t["attrs"]["agent"] = t["seen"]["agent"]

    def tell(self, t, e, do, text=None):
        if "ref" in t["attrs"]:
            self.out[e["n"]] = {"id": e["n"], "task": t["id"], "ref": t["attrs"]["ref"], "do": do, "text": text, "state": "waiting"}

    def on_told(self, e):
        self.out[e["out"]]["state"] = e["state"]

    def on_tick(self, e):
        """A tick to send, or (with `out`) what became of it. Not `told`: a hub with an older `gi` skips an event it doesn't know."""
        if "out" in e:
            self.out[e["out"]]["state"] = e["state"]
        else:
            t = self.tasks[e["task"]]
            self.tell(t, e, "tick")
            t["tick"] = self.out.get(e["n"])

    def on_closed(self, e):
        t = self.tasks[e["task"]]
        t["closed"], t["card"] = e["ts"], None

    def on_worker(self, e):
        self.worker, self.stop, self.ends = e, None, {}
        if e.get("mix"):
            self.last[e["mix"]] = {"mix": e["mix"], "at": e["ts"], "ends": self.ends, "stopped": False}

    def on_stop(self, e):
        self.stop = e
        if self.worker and self.worker.get("mix"):
            self.last[self.worker["mix"]].update(at=e["ts"], stopped=True)

    def out_of_room(self):
        """{agent: when its plan has room again} for those that said a time that is still to come."""
        return {a: at for a, at in self.back.items() if type(at) in (int, float) and time.time() < at < time.time() + 8 * 86400}

    def unread(self, t):
        return [m for m in t["messages"] if m["kind"] == "answer" and not m["delivered"]]

    def waits_for(self, t):
        if t["closed"] or t["running"]:
            return None
        if t["held"]:
            return {"name": "you to close it", "kind": "person"}
        if t["card"]:
            return t["card"]["to"]
        if t["after"] and not self.tasks[t["after"]]["closed"]:
            return {"name": t["after"], "kind": "task"}
        return None

    def status(self, t):
        return "done" if t["closed"] else "doing" if t["running"] else "waiting" if self.waits_for(t) else "todo"

    def ready(self):
        """Tasks an agent could take now: answered ones first, then in the order they were added."""
        return sorted((t for t in self.tasks.values() if self.status(t) == "todo" and not t["attrs"].get("notice")), key=lambda t: not self.unread(t))  # a notice is only there for its card

    def open_cards(self):
        return [c for c in self.cards.values() if "answer" not in c and not self.tasks[c["task"]]["closed"] and not self.tasks[c["task"]]["held"]]

    def new_name(self):
        """The next task's name: one no line has used, not even a skipped one."""
        used = [e["task"][1:] for e in self.events if isinstance(e.get("task"), str) and re.fullmatch("t[0-9]{1,9}", e["task"])]
        return f"t{max(map(int, used), default=0) + 1}"
