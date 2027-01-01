"""Two machines, one record. Each adds only to its own file and keeps a copy of the other's in `from/NAME/`, so nothing is merged. The
laptop opens every connection: it hands over its new lines and gets the hub's back. A batch sent twice, or cut off, changes nothing:
lines are numbered, and only the next one in order is taken. What was answered on the hub counts once the laptop took it in.
A split, where one of the two came back from a backup, shows in a line that differs under the same number: the copy is only a copy,
so it is set aside and fetched again."""
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import shutil
import threading
import time

from core import computer, guest, road, said, snapshots, unsaved
from core.record import CARDS, NotTaken, Record, State, clean, now
from core.store import WAITS, NotSent, Unsure

BATCH = 500  # lines in one go
SPLIT_SHOWN = 7  # days `gi status` says that a split was repaired
# the kinds of line the hub may have. A new kind stays home until it is added here, on purpose:
# cards and what was said on this machine go only while the phone is on, and only as `core/road.py` makes them
SENT = ("message", "refused", "forward", "started", "ended", "seen", "told", "tick", "closed", "worker", "stop", "skipped")
EVERY, ASKING = 30, 15  # seconds between two looks while the worker is on; the second while a question is open
# what the hub may have of a task that isn't an ordinary one: that it exists and how it stands, none of its words
BARE = ("n", "ts", "machine", "ev", "id", "kind", "task", "from", "to", "re", "run", "agent", "model", "how", "after", "counts", "with",
        "out", "state", "on", "project", "relayed", "routes", "number")


def differs(line, other):
    """Are these two lines of the same number not the same line? A line from before marks is told by its time, if both have one.
    Nothing else is compared: what is sent of a line changes when its task turns private."""
    for name in ("mark", "ts"):
        if line.get(name) and other.get(name):
            return line[name] != other[name]
    return False


def named(line):
    """What tells a line apart, for the other side to compare."""
    return {name: line.get(name) for name in ("n", "mark", "ts")} if line else {"n": 0, "mark": None, "ts": None}


def note_split(record, halves):
    """Keep the last split for `gi status`: when, and the machines whose lines were copied again."""
    with open(f"{record.folder}/split.json.new", "w", encoding="utf-8") as f:
        json.dump({"at": now(), "halves": sorted(halves)}, f)
    os.replace(f"{record.folder}/split.json.new", f"{record.folder}/split.json")


def split(record):
    """The last split, or None once it is a week old."""
    try:
        with open(f"{record.folder}/split.json", encoding="utf-8") as f:
            last = json.load(f)
        old = datetime.datetime.now().astimezone() - datetime.datetime.fromisoformat(last["at"]) > datetime.timedelta(days=SPLIT_SHOWN)
        return None if old else {"at": last["at"], "halves": [str(m) for m in last["halves"]]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def repaired(last):
    """One line about a split."""
    halves = " and ".join(f"{m}'s lines" for m in last["halves"])
    return f"A split was repaired on {last['at'][:10]} at {last['at'][11:16]}: the copy of {halves} was sent again."


def marked(line):
    """Its mark as it may be sent: only what `Record.mark` makes, so no words go out under that name."""
    mark = line.get("mark")
    return {"mark": mark} if isinstance(mark, str) and re.fullmatch("[0-9a-f]{8}", mark) else {}


def ident(events):
    """Which record this is: one that was cleared and begun again is another. So is one after the phone was switched on or off, or once more or less goes of its lines
    (`core/road.py`)."""
    if not events:
        return None
    first, switch = hashlib.sha256(json.dumps(events[0], sort_keys=True).encode()).hexdigest()[:12], road.last(events)
    return f"{first}-{switch['n']}-{marked(switch).get('mark')}-{road.SHAPE}" if switch else first


class Copy(Record):
    """Another machine's record, as far as it came here. `heard`: which record it is (`of`), when it last spoke (`at`), how much of ours
    it has (`have`, of our record `ours`), which `VERSION` of `core/road.py` it has (`road`, 0 for an older one)."""

    def __init__(self, folder, machine):
        if not re.fullmatch(r"[a-z0-9]{1,20}", str(machine)):
            raise ValueError(f"{machine!r} is no name for a machine")
        self.top = folder
        super().__init__(f"{folder}/from/{machine}", machine)
        self.refresh()
        try:
            with open(f"{self.folder}/heard.json", encoding="utf-8") as f:
                self.heard = json.load(f)
        except (OSError, ValueError):
            self.heard = {}

    def last(self):
        return self.events[-1]["n"] if self.events else 0

    def mark(self):
        return {}  # its lines are kept as they came

    def fit_to_keep(self, e):
        return e  # so here too: it was seen to where it was written

    def aside(self):
        """Put the copy away, never delete it, and begin an empty one. Only inside our own record's `alone()`."""
        os.makedirs(f"{self.top}/old", mode=0o700, exist_ok=True)
        shutil.move(self.folder, f"{self.top}/old/{self.machine}-{time.time_ns()}")
        self.__init__(self.top, self.machine)

    def keep(self, of, lines, **more):
        """Take in its next lines. Only inside our own record's `alone()`. A record begun again puts the old copy aside, never away."""
        self.whole()
        if self.events and self.heard.get("of") != of:
            self.aside()
        self.hear(of=of)  # before its lines: a crash between the two must not make them look like another record's
        new = []
        for e in lines:
            if isinstance(e, dict) and e.get("n") == self.last() + len(new) + 1:
                new.append(e)
        if new:
            self.add(*new)
        self.hear(at=now(), **more)

    def hear(self, **more):
        self.heard = dict(self.heard, **more)
        with open(f"{self.folder}/heard.json.new", "w", encoding="utf-8") as f:
            json.dump(self.heard, f)
        os.replace(f"{self.folder}/heard.json.new", f"{self.folder}/heard.json")


def copies(record):
    folder = f"{record.folder}/from"
    return [Copy(record.folder, name) for name in sorted(os.listdir(folder))] if os.path.isdir(folder) else []


def put_off(record):
    """{card id: until} of the private cards that began put off: the date out of their words, a number and nothing else."""
    words = said.Said(record.folder, record.machine).words()
    return {i: w["until"] for (i, how), w in words.items() if how == "card" and type(w.get("until")) in (int, float)}


def bare(events, machine, dates={}):
    """The lines as the hub may have them. A task its list ever called private stays bare, whatever that list says later.
    Of a line that doesn't fit it gets only that there is one: nobody can tell whose words are in it. So too of a kind not on `SENT`."""
    kept = {e["task"] for e in events if e.get("ev") == "seen" and e.get("private") and isinstance(e.get("task"), str)}
    skipped, out = dict(State(events).skipped), []
    phone = road.outgoing(events, skipped, dates)
    for i, e in enumerate(events):
        if i in skipped:
            e = {"n": e["n"], "ts": "1970-01-01T00:00:00+00:00", "machine": machine, "ev": "skipped", "task": skipped[i],
                 "card": e.get("ev") == "message" and e.get("kind") in CARDS, **marked(e)}
        elif e["ev"] == "guest":  # for the page of the person who is asked: not the phone's, so not its switch either
            e = {"n": e["n"], "ts": e["ts"], **marked(e), "machine": machine, **guest.outgoing(e)}
        elif e["ev"] not in SENT:  # it fits, so `ev` and `ts` are words
            e = {"n": e["n"], "ts": e["ts"], **marked(e), "machine": machine, **phone.get(i, {"ev": "other"})}
        elif e.get("task") in kept:
            e = wordless(e, machine)
        out.append(e)
    return out


def wordless(e, machine):
    """A line of one of `gi`'s own tasks, with none of its words."""
    words = {k: f"(its words stay on {machine})" for k in ("text", "title") if e.get(k)}
    attrs = {"attrs": {k: v for k, v in e["attrs"].items() if k in ("project", "agent", "ref")}} if "attrs" in e else {}
    return {**{k: v for k, v in e.items() if k in BARE}, **marked(e), **words, **attrs, "bare": True}


def looked_at(e, machine):
    """The second look, only at a line about to be sent: one with a full number or a password in it, say from before those were refused, goes
    without any of its words."""
    if unsaved.cut(e) == e:
        return e
    if e["ev"] in SENT:
        return wordless(e, machine)
    return {"n": e["n"], "ts": e["ts"], **marked(e), "machine": machine, **(e["ev"] in road.LIST and road.shut(e) or {"ev": "other"})}


def as_sent(record, events):
    """These lines of ours as the hub has them: see `bare` and `looked_at`."""
    return [looked_at(e, record.machine) for e in bare(events, record.machine, put_off(record) if road.on(events) else {})]


def pictures(record, events):
    """{id there: the picture as the hub may have it}, or None if there is nothing to say: the phone is off, or the file isn't there to say it."""
    switch = road.on(events)
    mine = snapshots.kept(record) if switch else None
    if mine is None:
        return None
    out = ({"of": road.changed(switch["secret"], of), "at": e["at"], "what": road.renamed(e["what"], switch["secret"])} for of, e in mine.items())
    return {e["of"]: e for e in out if unsaved.cut(e) == e}  # the second look, as at a line


def keep_pictures(copy, batch):
    """On the hub: what a batch says of the pictures. A sender with none of it (an older number) writes them in its record, so ours go."""
    if "pictures" not in batch:
        snapshots.forget(copy)
    elif batch["pictures"] is not None:
        said_ = batch["pictures"]
        have = {} if said_["whole"] else snapshots.kept(copy, stale=True) or {}  # lines of this same batch may be newer; the digest tells if it is another file
        have = {of: e for of, e in {**have, **said_["new"]}.items() if of not in said_["gone"] and snapshots.fits(of, e)}
        snapshots.write(copy, have)
    have = snapshots.kept(copy)
    return "" if have is None else snapshots.digest({of: snapshots.mark(e) for of, e in have.items()})


def take(record, batch):
    """On the hub: keep the lines of a batch, and give back our own that its sender doesn't have."""
    if batch["machine"] == record.machine:
        raise ValueError("a machine can't be its own hub")
    with record.alone():
        copy, found = Copy(record.folder, batch["machine"]), []
        last = batch.get("last")  # an older `gi` names none
        if copy.events and copy.heard.get("of") == batch["record"]:
            kept = {e["n"]: e for e in copy.events}
            again = [*batch["lines"], *(e for e in (batch.get("at"), last) if e)]
            if any(e["n"] in kept and differs(kept[e["n"]], e) for e in again) or last and copy.last() > last["n"]:
                copy.aside()
                found.append(copy.machine)
        copy.keep(batch["record"], batch["lines"])
        # when the person last used that machine, by our clock. One that doesn't say (an older `gi` after an undo) isn't taken as left
        says = type(batch.get("idle")) is int and batch["idle"] >= 0
        # `whole`: no more of its lines are still to come, so a card that looks open is
        copy.hear(touched=int(time.time()) - batch["idle"] if says else None, road=batch.get("road", 0), whole=not last or copy.last() >= last["n"])
        # that machine's own jobs, for the list of them. None sent: it has none, or is an older `gi`; what it said before goes
        copy.hear(jobs=batch["jobs"] if type(batch.get("jobs")) is list else [], jobs_at=int(time.time()),
                  vault=batch["vault"] if type(batch.get("vault")) is str else None)  # what it calls its vault, for the links to a job's notes
        # which numbered copy it runs and how many sources it has, for the phone's Settings. An older `gi` sends none
        copy.hear(computer=batch["computer"] if type(batch.get("computer")) is dict else None)
        pictured = keep_pictures(copy, batch)
        with open(f"{copy.folder}/routes.md.new", "w", encoding="utf-8") as f:
            f.write(batch["routes"])
        os.replace(f"{copy.folder}/routes.md.new", f"{copy.folder}/routes.md")
        ours, got = ident(record.events), batch["got"]
        have = got["n"] if got["of"] == ours else 0
        # its copy of our lines: the last one it has must still be ours. An older `gi` sends no `ts` there and couldn't take them again
        if "ts" in got and got["n"] and (got["of"] == ours or ours is None):
            line = next((e for e in record.events if e["n"] == got["n"]), None)
            if line is None or differs(line, got):
                have = 0
                found.append(record.machine)
        if found:
            note_split(record, found)
        return {"machine": record.machine, "record": ours, "have": copy.last(), "lines": [e for e in record.events if e["n"] > have][:BATCH],
                "split": found, "phone": road.VERSION, "pictures": pictured}


class Hub:
    def __init__(self, record, adapter, routes, say, idle=None, jobs=None, vault=None):
        """`record`: one of its own, as this runs beside the worker's. `idle()`: seconds since the person last used this machine, or None.
        `jobs()`: the jobs that run by themselves on this machine. `vault`: the name of its vault, without the folder."""
        self.record, self.adapter, self.routes, self.say, self.idle, self.jobs, self.vault = record, adapter, routes, say, idle, jobs, vault
        self.quit = threading.Event()
        self.phone = 0  # which road for the phone it knows: said in every reply, but not by an older one

    def start(self):
        threading.Thread(target=self.work, daemon=True).start()
        return self

    def work(self):
        tries, due = 0, 0
        while not self.quit.wait(0.2):
            if time.monotonic() < due:
                continue
            try:
                self.sync()
                tries = 0
                state = self.record.state()
                due = time.monotonic() + (ASKING if any(c["kind"] == "question" for c in state.open_cards()) else EVERY)
            except Exception as e:  # nothing here may stop the worker's own tasks
                if not tries:
                    self.say(f"  {self.adapter.name} can't be reached; it tries again, and nothing here waits for it: {clean(e, 200)}")
                due = time.monotonic() + WAITS[min(tries, len(WAITS) - 1)]
                tries += 1

    @contextlib.contextmanager
    def turn(self):
        """One at a time: the worker and a `gi` command may both want to."""
        with open(f"{self.record.folder}/hub.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def sync(self):
        with self.turn():
            self.held()

    def held(self):
        """`sync` for who holds the turn already. The lines of ours that the hub now has: not one that was added since."""
        splits, found, again = 0, set(), 0
        while True:
            events = list(self.record.refresh().events)
            copy, ours = Copy(self.record.folder, self.adapter.name), ident(events)
            sent = copy.heard.get("have", 0) if copy.heard.get("ours") == ours else 0
            all_bare = bare(events, self.record.machine, put_off(self.record) if road.on(events) else {})
            lines = [looked_at(e, self.record.machine) for e in [e for e in all_bare if e["n"] > sent][:BATCH]]
            at = next((e for e in all_bare if e["n"] == sent), None)
            idle = self.idle() if self.idle and road.on(events) else None  # for the push that opens the phone's page
            jobs = self.jobs() if self.jobs and road.on(events) else []  # held beside the record, not in it
            mine = pictures(self.record, events)  # only what changed since the hub last said it has them travels
            marks = {of: snapshots.mark(e) for of, e in (mine or {}).items()}
            known = copy.heard.get("marks") or {}
            known = known if copy.heard.get("ours") == ours and copy.heard.get("pictures") == snapshots.digest(known) else {}
            delta = None if mine is None else {"whole": not known, "new": {of: e for of, e in mine.items() if known.get(of) != marks[of]}, "gone": [of for of in known if of not in marks]}
            reply = self.adapter.swap({"pictures": delta, **({} if idle is None else {"idle": int(idle)}), **({"jobs": jobs} if jobs else {}), **({"vault": self.vault} if self.vault else {}), "computer": computer.short(), "road": road.VERSION, "machine": self.record.machine, "record": ours, "routes": self.routes.text, "lines": lines,
                                       "at": named(at) if at else None, "last": named(all_bare[-1] if all_bare else None),
                                       "got": {"of": copy.heard.get("of"), **named(copy.events[-1] if copy.events else None)}})
            if reply["machine"] != self.adapter.name:
                raise Unsure(f"it says it is {reply['machine']!r}, not {self.adapter.name!r}")
            self.phone = reply.get("phone", 0)
            split_now = reply.get("split")  # an older hub says nothing of it
            with self.record.alone():
                self.settle(copy)  # first what the copy still holds: it may be about to be set aside
                # it found a split before, and that reply was lost: it has none of our lines, though it said it had some
                if split_now == [] and reply["have"] == 0 < sent:
                    split_now = [self.record.machine]
                if split_now:
                    found.update(split_now)
                    note_split(self.record, found)
                    if self.adapter.name in split_now:
                        copy.aside()
                has = reply.get("pictures", False)  # False: an older number, which reads them from the record
                missing = mine is not None and has is not False and has != snapshots.digest(marks)
                kept_there = copy.heard.get("marks") if mine is None else {} if has is False or missing else marks
                copy.keep(reply["record"], reply["lines"], ours=ours, have=reply["have"], road=self.phone, pictures=has, marks=kept_there)
                self.settle(copy)
                stuck = reply["lines"] and copy.last() < reply["lines"][-1]["n"]
            if stuck:  # or every later line is fetched and left, for good
                raise Unsure(f"a line in {self.adapter.name}'s record is damaged, so nothing after it comes in")
            if split_now:
                splits += 1
                if splits > 2:  # each half is repaired once; more is a fault
                    raise Unsure("the two split on every round")
                continue  # it has fewer of our lines than before, rightly
            events = list(self.record.events)  # with what was just taken in, so the hub hears of that too
            if missing and again < 2:  # its file isn't the one we thought: all of it, now
                again += 1
                continue
            if len(reply["lines"]) < BATCH and reply["have"] >= (events[-1]["n"] if events else 0):
                break
            if lines and reply["have"] == sent and not reply["lines"]:  # none sent: one was added meanwhile, it goes next
                raise Unsure("it doesn't take our lines")
        if found:
            self.say(repaired(split(self.record)))
        return events

    def settle(self, copy):
        """Answers given there become answers here, the first one only. Only inside `alone()`."""
        state = None
        for e in copy.state().forwards:
            state = state or self.record.state()  # worked out once, and again only after a line was added
            if e["for"] != self.record.machine or e["id"] in state.settled:
                continue
            try:
                task, _ = self.record.answer(state.cards.get(e["re"]), e["text"], (e["from"]["name"], "person"), (e["to"]["name"], e["to"]["kind"]), state=state, id=e["id"],
                                             routes=e["routes"], via=f"{copy.machine}, {clean(e['via'], 60)}", own=e.get("relayed") is False, relayed=e.get("relayed") is not False, typed=e["ts"])
                self.say(f"  {task['id']}: your answer on {copy.machine} came in")
            except NotTaken as why:
                self.record.add({"ev": "refused", "id": e["id"], "re": e["re"], "task": e["task"], "text": clean(e["text"]), "why": str(why)})
                self.say(f"  {e['task']}: an answer on {copy.machine} wasn't used, it {why}")
            state = None
