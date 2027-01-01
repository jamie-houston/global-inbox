"""The road to the hub for the phone: what of a card or a message may go there, once the person switched it on.
Made-up words in throwaway folders. Everything that may never get there has SECRET in it, or is a made-up account number.
Run without arguments, the random runs go in parts side by side; `test_road.py random FIRST HOW_MANY` does one part. A run's number is its seed."""
import contextlib
import copy
import hashlib
import hmac
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor

from paths import ROOT, SETTINGS, summary
import practice_lock

practice_lock.require()
import test_gi_hub
import test_private_sessions
from core import cards, hub, record, road, routes, said, snapshots, unsaved, feed

RUNS, PARTS = 300, 6
NUMBER = "80417" + "26395"
BAD = f"account {NUMBER}"
DAY = 86400


@contextlib.contextmanager
def from_before():
    """Lines written here are kept as they are, as before full numbers were refused."""
    with unittest.mock.patch.object(unsaved, "cut", lambda value: value):
        yield


def everything_in(folder):
    out = {}
    for at, _, names in os.walk(folder):
        for name in names:
            with open(f"{at}/{name}", encoding="utf-8") as f:
                out[os.path.relpath(f"{at}/{name}", folder)] = f.read()
    return out


class Pair:
    """A Mac and a Hermes, each a folder, and the real code between them."""

    def __init__(self, folder):
        self.mac, self.there = f"{folder}/mac", f"{folder}/hermes"
        self.lose, self.sent = lambda: None, []
        self.name = "hermes"
        self.open()

    def open(self):
        """Read both from the disk again, as the next command does."""
        self.book, self.hermes = said.Said(self.mac, "mac"), record.Record(self.there, "hermes")
        self.link = hub.Hub(self.book.record, self, routes.Routes(None, self.mac), lambda text: None)

    def swap(self, batch):
        lost = self.lose()
        if lost == "going":
            raise hub.Unsure("lost")
        self.sent.append(json.dumps(batch, ensure_ascii=False))
        reply = json.dumps(hub.take(record.Record(self.there, "hermes"), json.loads(self.sent[-1])))
        if lost == "coming":
            raise hub.Unsure("lost")
        return json.loads(reply)

    def switch(self, on):
        self.book.record.write(road.line(on))

    def copy(self):
        """Hermes's copy of the Mac's lines, only those that fit there."""
        c = hub.Copy(self.there, "mac")
        skipped = {i for i, _ in c.state().skipped}
        return [e for i, e in enumerate(c.events) if i not in skipped]


class World:
    """What must be on Hermes, kept beside the code and without it. All times differ, so a line is known by its own."""

    def __init__(self):
        self.on, self.cards, self.said = False, {}, {}

    def switch(self, on):
        self.on = on
        for c in self.cards.values():
            c["stays"] = bool(c["end"])
        for m in self.said.values():
            m["stays"] = not (m["kind"] == "report" and m["days"] < 7)

    def wanted(self):
        if not self.on:
            return {}, {}
        there = {i: c for i, c in self.cards.items() if not c["stays"]}
        return ({c["at"]: (c["end"], c["until"], None if c["shut"] else c["word"]) for c in there.values()},
                {m["at"]: (m["kind"], None if m["shut"] else (m["word"], self.cards[m["card"]]["at"] if m["card"] in there else None), [] if m["private"] else m["passed"])
                 for m in self.said.values() if not m["stays"]})


def shown(lines):
    """The same, read from Hermes's copy."""
    kept = cards.fold([e for e in lines if e["ev"] in cards.KINDS])
    on, heard = {}, {}
    for c in kept.values():
        on[c["at"]] = (c["end"] and c["end"]["how"], c["until"], None if c.get("private") else c["text"])
    for e in lines:
        if e["ev"] == "said":
            heard[e["id"]] = (e["at"], (e["kind"], None if e.get("private") else (e["text"], kept[e["card"]]["at"] if "card" in e else None), []))
        elif e["ev"] == "passed":
            heard[e["said"]][1][2].append((e["how"], e["at"], e.get("text")))
    return on, dict(heard.values())


def one(seed, folder):
    r, case = random.Random(seed), unittest.TestCase()
    case.maxDiff = 4000
    p, w, n, backups, ever = Pair(folder), World(), 0, {}, False
    p.hermes.write({"ev": "press", "id": "first", "at": 1.0, "card": "x", "do": "answer", "text": "yes"})
    began = time.time()
    for step in range(60):
        x, n = r.random(), n + 1
        at = began - n / 1000
        what = r.choice(["ordinary", "ordinary", "ordinary", "private", "number"])
        word = {"ordinary": f"WORD{n}", "private": f"SECRET{n}", "number": f"SECRET{n} {BAD}"}[what]
        private = {"private": True} if what == "private" else {}
        if x < .22:
            ident, until = f"SECRETc{n}", r.choice([0, 0, began + n])
            line = {"ev": "card", "id": ident, "at": at, "key": f"p:SECRET{n}", "ask": "yesno", "text": word, "topic": "SECRET", "by": "SECRET", "note": "SECRET", "project": "p", **private, **({"until": until} if until else {})}
            with from_before():
                p.book.add(line)
            w.cards[ident] = {"at": at, "word": word, "shut": what != "ordinary", "private": what == "private", "end": None, "until": until, "stays": False}
        elif x < .30 and (free := [i for i, c in w.cards.items() if not c["end"]]):
            ident, how = r.choice(free), r.choice(["settled", "replaced", "answered"])
            cards.close(p.book, ident, how, why="SECRET")
            w.cards[ident]["end"] = how
        elif x < .36 and (free := [i for i, c in w.cards.items() if not c["end"]]):
            ident, until = r.choice(free), began + n
            cards.snooze(p.book, ident, until)
            w.cards[ident]["until"] = until  # the date goes of a private card too
        elif x < .52:
            ident, kind, days = f"SECRETm{n}", r.choice(["report", "report", "discuss", "answer", "reply"]), r.choice([0, 0, 3, 6, 8, 20])
            at -= days * DAY
            card = r.choice([None, *w.cards])
            if card and w.cards[card]["private"]:
                card = None
            with from_before():
                p.book.add({"ev": "said", "id": ident, "at": at, "kind": kind, "text": word, "by": "SECRET", "key": f"p:SECRET{card[7:]}" if card else None, "topic": "SECRET",
                            "about": "SECRET", "look": "SECRET", "todo": "SECRET", "project": "p", **private})
            w.said[ident] = {"at": at, "kind": kind, "word": word, "shut": what != "ordinary", "private": what == "private", "card": card, "days": days, "passed": [], "stays": False}
        elif x < .60 and w.said:
            ident, how = r.choice(list(w.said)), r.choice(["held", "sent", "came", "over"])
            text = {"text": word} if how == "came" else {}
            with from_before():
                p.book.add({"ev": "passed", "said": ident, "how": how, "at": at, "sid": "SECRET", "start": 7, **text, **(private if text else {})})
            if not text or what == "ordinary":
                w.said[ident]["passed"].append((how, at, text.get("text")))
        elif x < .68:
            on = r.random() < .65
            if on or w.on:
                p.switch(on)
                w.switch(on)
                ever = ever or on
        elif x < .76:
            p.hermes.write({"ev": "press", "id": f"x{n}", "at": at, "card": "x", "do": "discuss", "text": ""})
        elif x < .80:
            backups["mac"] = (n, copy.deepcopy(w))
            shutil.copytree(p.mac, f"{folder}/mac-{n}")
        elif x < .84:
            backups["hermes"] = (n, None)
            shutil.copytree(p.there, f"{folder}/hermes-{n}")
        elif x < .90 and backups:
            side = r.choice(list(backups))
            at_backup, world = backups[side]
            here = p.mac if side == "mac" else p.there
            if side == "mac" and r.random() < .5:  # its own lines alone; what it has of Hermes's stays
                for name in ("record.jsonl", "private.jsonl"):
                    if os.path.exists(f"{folder}/mac-{at_backup}/{name}"):
                        shutil.copy(f"{folder}/mac-{at_backup}/{name}", here)
                    elif os.path.exists(f"{here}/{name}"):
                        os.remove(f"{here}/{name}")
            else:
                shutil.rmtree(here)
                shutil.copytree(f"{folder}/{side}-{at_backup}", here)
            w = copy.deepcopy(world) if world else w
            p.open()
        else:
            p.lose = lambda: r.choice([None, None, None, "going", "coming"])
            with contextlib.suppress(hub.Unsure):
                p.link.sync()
    p.lose = lambda: None
    p.link.sync()
    case.assertEqual(shown(p.copy()), w.wanted())
    there = everything_in(p.there)
    for text in (*there.values(), *p.sent):
        case.assertNotIn("SECRET", text)
        case.assertNotIn(NUMBER, text)
    if not ever:
        case.assertNotIn("WORD", "".join([*there.values(), *p.sent]))
    if not w.on:
        case.assertNotIn("WORD", there["from/mac/record.jsonl"])
    case.assertEqual(hub.Copy(p.mac, "hermes").events, p.hermes.refresh().events)
    case.assertEqual([e["n"] for e in hub.Copy(p.there, "mac").events], [e["n"] for e in p.book.record.refresh().events])


class Rows(unittest.TestCase):
    """The table of the story, a case per row."""
    maxDiff = None

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = d.name
        self.p = Pair(d.name)

    CARD = {"ev": "card", "id": "SECRETc", "at": 5.5, "key": "p:SECRET", "ask": "plan", "text": "Paint it?", "choices": ["red", "blue"], "recommended": 1, "summary": ["one"], "plan": "# Paint", "plan_is": "SECRET",
            "note": "SECRET", "project": "paint", "title": "The hall", "todo": "SECRET", "topic": "SECRET", "by": "SECRET", "until": 9.5, "hand": True, "was": "SECRET", "later_field": "SECRET"}
    SAID = {"ev": "said", "id": "SECRETm", "at": 6.5, "kind": "report", "text": "Painted", "result": "Red", "left": "Dry", "project": "paint", "key": "p:SECRET", "by": "SECRET", "todo": "SECRET", "topic": "SECRET",
            "about": "SECRET", "look": "SECRET", "later_field": "SECRET"}
    PASSED = {"ev": "passed", "said": "SECRETm", "how": "came", "at": 7.5, "text": "Thanks", "sid": "SECRET", "start": 3, "later_field": "SECRET"}
    OTHER = {"ev": "other"}

    def gone(self, *lines, on=True):
        """What Hermes has of each of these, without what every line has; ids as `C` and `M`. Nothing that may not be there is, in a batch or on its disk."""
        if on:
            self.p.switch(True)
        before = len(self.p.book.record.refresh().events)
        with from_before():
            self.p.book.add(*lines)
        self.p.link.sync()
        for text in (*everything_in(self.p.there).values(), *self.p.sent):
            self.assertNotIn("SECRET", text)
            self.assertNotIn(NUMBER, text)
        kept = hub.Copy(self.p.there, "mac").events
        names = {}
        out = []
        for ours, e in zip(self.p.book.record.events[before:], kept[before:]):
            self.assertEqual((e["n"], e["ts"], e["mark"], e["machine"]), (ours["n"], ours["ts"], ours["mark"], "mac"))
            e = {k: v for k, v in e.items() if k not in ("n", "ts", "mark", "machine")}
            for k in ("id", "card", "said"):
                if k in e:
                    self.assertRegex(e[k], "^[0-9a-f]{16}$")
                    e[k] = names.setdefault(e[k], len(names))
            out.append(e)
        self.fits = [e["ev"] for e in self.p.copy()][before:]
        return out

    def test_a_card(self):
        self.assertEqual(self.gone(self.CARD), [{"ev": "card", "bare": True, "id": 0, "at": 5.5, "ask": "plan", "text": "Paint it?", "choices": ["red", "blue"], "recommended": 1, "summary": ["one"], "plan": "# Paint",
                                                 "project": "paint", "title": "The hall", "until": 9.5, "called": road.called("p:SECRET")}])
        self.assertEqual(self.fits, ["card"])

    def test_a_private_card(self):
        self.assertEqual(self.gone({**self.CARD, "private": True}), [{"ev": "card", "bare": True, "id": 0, "at": 5.5, "until": 9.5, "private": True}])
        self.assertEqual(self.fits, ["card"])
        self.setUp()
        card = {k: v for k, v in self.CARD.items() if k != "until"}
        self.assertEqual(self.gone({**card, "private": True}), [{"ev": "card", "bare": True, "id": 0, "at": 5.5, "private": True}])

    def test_the_end_of_a_card(self):
        end = {"ev": "card_end", "card": "SECRETc", "at": 8.5, "how": "answered", "said": "SECRETm", "why": "SECRET", "later_field": "SECRET"}
        for private in ({}, {"private": True}):
            self.setUp()
            self.assertEqual(self.gone({**self.CARD, **private}, {**end, **private})[1], {"ev": "card_end", "bare": True, "card": 0, "at": 8.5, "how": "answered"})
            self.assertEqual(self.fits, ["card", "card_end"])

    def test_a_snooze_of_a_private_card_too_only_its_date(self):
        put_off = {"ev": "snooze", "card": "SECRETc", "at": 8.5, "until": 99.5, "later_field": "SECRET"}
        self.assertEqual(self.gone(self.CARD, put_off)[1], {"ev": "snooze", "bare": True, "card": 0, "at": 8.5, "until": 99.5})
        self.assertEqual(self.fits, ["card", "snooze"])
        self.setUp()
        for until in (99.5, 0):  # 0: shown again
            self.setUp()
            got = self.gone({**self.CARD, "private": True}, {**put_off, "until": until, "why": "SECRET"})
            self.assertEqual(got[1], {"ev": "snooze", "bare": True, "card": 0, "at": 8.5, "until": until})
            self.assertEqual(self.fits, ["card", "snooze"])

    def test_of_a_private_cards_own_date_only_a_number_goes(self):
        self.assertEqual(self.gone({**self.CARD, "private": True, "until": "SECRET day"}), [{"ev": "card", "bare": True, "id": 0, "at": 5.5, "private": True}])

    def test_one_put_off_before_the_install_comes_without_off_and_on(self):
        """The hub takes only lines it hasn't had, so the record gets a new name once. Undone, it gets the old one and the date leaves again."""
        @contextlib.contextmanager
        def older():
            """The code before this: nothing of a private card's date, and the record's name without its last part."""
            named, listed = hub.ident, {"card": (*road.LIST["card"][:2], ()), "snooze": ("card", ("until",), None)}
            with unittest.mock.patch.object(hub, "ident", lambda events: named(events) and named(events).rsplit("-", 1)[0]), unittest.mock.patch.dict(road.LIST, listed):
                yield

        def shown_there():
            copy = hub.Copy(self.p.there, "mac")
            return sorted((c["private"], c["until"]) for c in feed.show(record.Record(self.p.there, "hermes").events, copy)["cards"])

        later = time.time() + DAY
        with older():
            self.p.switch(True)
            self.p.book.add({**self.CARD, "private": True, "until": 0},  # put off with the button
                            {**self.CARD, "id": "SECRETd", "key": "p:SECRETd", "private": True, "until": later + 1})  # began put off
            cards.snooze(self.p.book, "SECRETc", later)
            self.p.link.sync()
            self.assertEqual(shown_there(), [(True, 0), (True, 0)])
        self.p.open()  # the next command, with the new code
        self.p.link.sync()
        self.assertEqual(shown_there(), [(True, later), (True, later + 1)])
        self.assertEqual(len(os.listdir(f"{self.p.there}/old")), 1)
        for text in (*everything_in(self.p.there).values(), *self.p.sent):
            self.assertNotIn("SECRET", text)
        sent = len(self.p.sent)
        self.p.link.sync()
        self.assertEqual(json.loads(self.p.sent[sent])["lines"], [])  # once, not at every sync
        with older():
            self.p.link.sync()
            self.assertEqual(shown_there(), [(True, 0), (True, 0)])

    def test_a_message(self):
        self.assertEqual(self.gone(self.CARD, self.SAID)[1], {"ev": "said", "bare": True, "id": 1, "at": 6.5, "kind": "report", "text": "Painted", "result": "Red", "left": "Dry", "project": "paint", "card": 0})
        self.assertEqual(self.fits, ["card", "said"])
        self.setUp()
        self.assertNotIn("card", self.gone({**self.SAID, "key": "t:SECRET"})[0])  # on a task: no card is meant

    def test_what_is_said_on_a_task_says_which(self):
        for more, there in (({"kind": "discuss"}, "t:t1"), ({"kind": "reply"}, "t:t1"), ({"kind": "answer"}, None), ({"kind": "discuss", "private": True}, None),
                            ({"kind": "discuss", "key": "t:a name of it"}, None), ({"kind": "discuss", "key": "paint:SECRET"}, None)):
            with self.subTest(more):
                self.setUp()
                self.assertEqual(self.gone({**self.SAID, "key": "t:t1", **more})[0].get("key"), there)

    def test_a_private_message(self):
        self.assertEqual(self.gone(self.CARD, {**self.SAID, "private": True})[1], {"ev": "said", "bare": True, "id": 1, "at": 6.5, "kind": "report", "private": True})
        self.assertEqual(self.fits, ["card", "said"])

    def test_what_became_of_a_message(self):
        sent = {**self.PASSED, "how": "sent"}
        self.assertEqual(self.gone(self.SAID, sent, self.PASSED)[1:], [{"ev": "passed", "bare": True, "said": 0, "how": "sent", "at": 7.5}, {"ev": "passed", "bare": True, "said": 0, "how": "came", "at": 7.5, "text": "Thanks"}])
        self.assertEqual(self.fits, ["said", "passed", "passed"])

    def test_of_a_private_one_nothing(self):
        self.assertEqual(self.gone(self.SAID, {**self.PASSED, "private": True})[1:], [self.OTHER])
        self.setUp()
        self.assertEqual(self.gone({**self.SAID, "private": True}, self.PASSED, {**self.PASSED, "how": "over"})[1:], [self.OTHER] * 2)

    def test_what_the_mac_did_with_a_press(self):
        self.assertEqual(self.gone({"ev": "taken", "press": "x1", "at": 8.5, "how": "unused", "why": "answered", "later_field": "SECRET"}), [{"ev": "taken", "bare": True, "press": "x1", "at": 8.5, "how": "unused", "why": "answered"}])
        self.assertEqual(self.fits, ["taken"])

    def test_a_press_comes_back_whole(self):
        press = {"ev": "press", "id": "x1", "at": 8.5, "card": "abc", "do": "answer", "text": "Red, please"}
        self.p.hermes.write(press)
        self.p.link.sync()
        e, = hub.Copy(self.p.mac, "hermes").events
        self.assertEqual({k: e[k] for k in press}, press)

    def test_a_press_or_taken_that_doesnt_fit_is_skipped(self):
        at = {"at": 1.0}
        good = [{"ev": "press", "id": "x1", "card": "c", "do": "answer", "text": "yes", **at}, {"ev": "taken", "press": "x1", "how": "taken", **at}, {"ev": "phone", "on": False}]
        bad = [{"ev": "press", "id": "x1", "card": "c", "do": "answer", "text": "twice", **at}, {"ev": "press", "id": "x2", "card": "c", "do": "delete", "text": "", **at}, {"ev": "press", "id": "x3", "do": "answer", "text": "", **at},
               {"ev": "press", "id": "x4", "card": "c", "do": "answer", "text": "yes"}, {"ev": "taken", "press": "x1", "how": "SECRET", **at}, {"ev": "taken", "press": "x1", "how": "unused", "why": ["x"], **at},
               {"ev": "phone", "on": "yes"}, {"ev": "phone", "on": True}]
        self.p.hermes.write(*good, *bad)
        self.assertEqual([i for i, _ in self.p.hermes.state().skipped], list(range(len(good), len(good) + len(bad))))

    def test_a_line_from_before_with_a_number_goes_without_words(self):
        long_ago = [{**self.CARD, "text": f"Pay {BAD}?"}, {**self.CARD, "id": "SECRETd", "plan": f"From {BAD}"}, {**self.SAID, "left": f"See {BAD}"}, {**self.PASSED, "text": f"It is {BAD}"}]
        with from_before():
            self.p.switch(True)
            before = 1
            self.p.book.add(*long_ago)
        self.p.link.sync()
        for text in (*everything_in(self.p.there).values(), *self.p.sent):
            self.assertNotIn(NUMBER, text)
        got = hub.Copy(self.p.there, "mac").events[before:]
        self.assertEqual([set(e) - {"n", "ts", "mark", "machine", "ev", "bare"} for e in got], [{"id", "at", "until", "private"}, {"id", "at", "until", "private"}, {"id", "at", "kind", "private"}, set()])

    def test_an_id_that_reads_as_a_card_number_costs_no_words(self):
        """Ids are made of a random secret, so one in 65,000 is all digits and passes for a card number. The second look (`looked_at` in core/hub.py) then took the line's words."""
        raw = lambda secret, ident: hmac.new(secret.encode(), ident.encode(), "sha256").hexdigest()[:16]
        for secret, ident in (("4dc67a4dc624c53558d1f6152f29f03a", "SECRETc"), ("b732284c94b5f77143ece866c5d0aede", "SECRETm"), ("bb4f9be46d646d0d83187863c2d02ee2", "SECRETt")):
            with self.subTest(ident):
                self.assertTrue(unsaved.find(raw(secret, ident)))  # so it is one of those
                self.setUp()
                self.p.book.record.write({"ev": "phone", "on": True, "secret": secret})
                snapshots.write(self.p.book.record, {"SECRETt": {"ev": "view", "of": "SECRETt", "at": 5.5, "what": {"name": "Hall", "cards": ["SECRETc"]}}})
                got = self.gone(self.CARD, self.SAID, self.PASSED, on=False)
                self.assertEqual([e.get("text") for e in got], ["Paint it?", "Painted", "Thanks"])
                there = hub.Copy(self.p.there, "mac")
                name = road.changed(secret, ident)
                self.assertRegex(name, "^[0-9a-f]{16}$")
                self.assertEqual([e["what"]["name"] for e in snapshots.kept(there).values()], ["Hall"])
                self.p.hermes.write({"ev": "press", "id": "x1", "at": 8.5, "card": name, "do": "answer", "text": "Red"})
                self.p.link.sync()
                self.assertEqual(hub.Copy(self.p.mac, "hermes").events[-1]["card"], name)

    def test_so_does_the_name_of_its_link(self):
        """The page makes that name itself, from the card's (`goTo_` in core/page.js)."""
        key = "p:SECRET85428"
        name = hashlib.sha256(key.encode()).hexdigest()[:16]
        self.assertTrue(unsaved.find(name))
        got = self.gone({**self.CARD, "key": key})
        self.assertEqual(got[0].get("text"), "Paint it?")
        self.assertEqual(feed.linked(self.p.hermes.refresh().events, [hub.Copy(self.p.there, "mac")], name)["state"], "open")

    def test_a_card_number_alone_in_a_field_still_takes_the_words(self):
        with from_before():
            self.p.switch(True)
            self.p.book.add({**self.CARD, "text": "4539578763621486"})
        self.p.link.sync()
        self.assertNotIn("4539578763621486", "".join([*everything_in(self.p.there).values(), *self.p.sent]))
        self.assertTrue(self.p.copy()[-1]["private"])

    def test_so_does_one_of_gis_own_tasks(self):
        mac = self.p.book.record
        with from_before():
            mac.write(mac.message("task", ("me", "person"), ("worker", "job"), f"Pay {BAD}, now", "t1", attrs={"project": "p"}), {"ev": "ended", "task": "t1", "how": "done", "text": "All fine"})
        self.p.link.sync()
        self.assertNotIn(NUMBER, "".join([*everything_in(self.p.there).values(), *self.p.sent]))
        first, second = hub.Copy(self.p.there, "mac").events
        self.assertEqual((first["text"], first["bare"], second["text"]), ("(its words stay on mac)", True, "All fine"))

    def test_a_kind_or_an_end_that_is_no_single_word_goes_nowhere(self):
        """These go of a private line too."""
        got = self.gone(self.CARD, {**self.CARD, "id": "SECRETd", "ask": "SECRET words"}, {**self.SAID, "kind": "SECRET words", "private": True}, {**self.SAID, "id": "SECRETn"},
                        {**self.PASSED, "said": "SECRETn", "how": "SECRET words"}, {"ev": "card_end", "card": "SECRETc", "at": 8.5, "how": "SECRET words"})
        self.assertEqual([e["ev"] for e in got], ["card", "other", "other", "said", "other", "other"])

    def test_off_nothing_goes_but_that_there_is_a_line(self):
        lines = [self.CARD, self.SAID, self.PASSED, {"ev": "card_end", "card": "SECRETc", "at": 8.5, "how": "answered"}, {"ev": "taken", "press": "x1", "at": 1.5, "how": "taken"}]
        self.assertEqual(self.gone(*lines, on=False), [self.OTHER] * 5)

    def test_the_switch_itself_and_its_secret_stay_here(self):
        self.p.switch(True)
        self.p.link.sync()
        secret = self.p.book.record.events[-1]["secret"]
        self.assertRegex(secret, "^[0-9a-f]{32}$")
        self.assertNotIn(secret, "".join([*everything_in(self.p.there).values(), *self.p.sent]))
        self.assertEqual(self.p.copy()[-1]["ev"], "other")

    def test_a_switch_that_doesnt_fit_is_off(self):
        for odd in ({"on": 1}, {"on": True}, {"on": True, "secret": "short"}, {"on": True, "secret": "0" * 32, "ts": None}, {}):
            with self.subTest(odd):
                self.setUp()
                self.p.switch(True)
                self.p.book.record.write({"ev": "phone", **odd})
                self.assertEqual(self.gone(self.CARD, on=False), [self.OTHER])

    def test_ids_can_not_be_guessed_and_are_new_at_each_switch(self):
        seen = set()
        for _ in range(2):
            self.p.switch(True)
            self.p.book.add(self.CARD, known=True)
            self.p.link.sync()
            seen.add(next(e["id"] for e in self.p.copy() if e["ev"] == "card"))
        self.assertEqual(len(seen), 2)
        self.assertEqual({road.changed(e["secret"], "SECRETc") for e in self.p.book.record.events if e["ev"] == "phone"}, seen)  # how the Mac finds the card of a press

    def test_open_cards_and_a_week_of_finished_work_go_along(self):
        now = time.time()
        self.p.book.add(self.CARD, {**self.CARD, "id": "SECRETd", "key": "p:SECRETd", "text": "Closed"}, {"ev": "card_end", "card": "SECRETd", "at": now, "how": "settled"},
                        {**self.SAID, "at": now - 6 * DAY, "text": "Lately"}, self.PASSED, {**self.SAID, "id": "SECRETn", "at": now - 8 * DAY, "text": "Long ago"}, {**self.PASSED, "said": "SECRETn"},
                        {**self.SAID, "id": "SECRETo", "at": now, "kind": "discuss", "text": "Before it"})
        self.p.switch(True)
        self.p.link.sync()
        self.assertEqual([e.get("text", e["ev"]) for e in self.p.copy()], ["Paint it?", "other", "other", "Lately", "Thanks", "other", "other", "other", "other"])

    def test_off_takes_the_words_off_and_sets_the_copy_aside(self):
        self.p.switch(True)
        self.p.book.add(self.CARD)
        self.p.link.sync()
        self.p.switch(False)
        self.p.link.sync()
        there = everything_in(self.p.there)
        self.assertNotIn("Paint it?", there["from/mac/record.jsonl"])
        self.assertEqual(sum("Paint it?" in text for name, text in there.items() if name.startswith("old/")), 1)

    def test_forty_thousand_lines_within_a_second(self):
        self.p.switch(True)
        with unittest.mock.patch.object(unsaved, "find", lambda text: []), unittest.mock.patch.object(hub, "BATCH", 100_000):  # in one go: only the sync after it is timed
            self.p.book.add(*[line for i in range(13_000) for line in ({**self.CARD, "id": f"SECRETc{i}", "key": f"p:SECRET{i}"}, {"ev": "card_end", "card": f"SECRETc{i}", "at": 1.0, "how": "settled"},
                                                                      {**self.SAID, "id": f"SECRETm{i}", "key": f"p:SECRET{i}"})])
            self.p.link.sync()
        began = time.monotonic()
        self.p.link.sync()
        self.assertLess(time.monotonic() - began, 4.5)  # three times what it takes: it failed on a busy Mac


class Switch(test_gi_hub.Hub):
    """`gi phone`, with the `gi` that is installed on the practice Hermes."""

    def typed(self, *args, code=0, **env):
        main, side = os.openpty()
        try:
            r = subprocess.run([sys.executable, f"{ROOT}/bin/gi", *args], capture_output=True, text=True, env={**self.env, **env}, timeout=60, stdin=side)
        finally:
            os.close(main)
            os.close(side)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def switches(self):
        return [e["on"] for e in self.mac() if e["ev"] == "phone"]

    def card(self, ident="SECRETc", **more):
        said.Said(f"{self.home}/state", "mac").add({**Rows.CARD, "id": ident, **more})

    def on_its_disk(self):
        return "".join(text for name, text in everything_in(self.kept).items())

    def test_on_and_off(self):
        self.card()
        self.assertIn("off", self.gi("phone"))
        self.gi("sync")
        self.assertNotIn("Paint it?", self.on_its_disk())
        self.assertIn("On.", self.typed("phone", "on"))
        self.assertIn("Paint it?", self.on_its_disk())
        self.assertNotIn("SECRET", self.on_its_disk())
        self.assertIn("on since", self.gi("phone"))
        self.assertIn("Already on", self.typed("phone", "on"))
        self.assertEqual(self.json("status")["hub"][0]["unsent"], 0)
        self.card("SECRETd")
        self.assertEqual(self.json("status")["hub"][0]["unsent"], 1)
        off = self.gi("phone", "off")
        self.assertIn("Off.", off)
        self.assertIn("pressed on the page stays", off)
        self.assertNotIn("Paint it?", everything_in(self.kept)["from/mac/record.jsonl"])
        self.assertEqual(self.switches(), [True, False])
        self.gi("phone", "off")
        self.assertEqual(self.switches(), [True, False])
        self.on_hermes("questions")
        self.on_hermes("status")

    def test_only_the_person_switches_it_on(self):
        for env in ({"CLAUDECODE": "1"}, {"CLAUDE_CODE_SESSION_ID": "x"}, {"CODEX_THREAD_ID": "x"}):
            self.assertIn("Only you", self.typed("phone", "on", code=1, **env))
        self.assertIn("Only you", self.gi("phone", "on", code=1))  # no terminal
        self.assertIn("person's command", self.typed("phone", "on", code=1, GI_JOB="x"))
        self.assertEqual(self.switches(), [])

    def test_a_session_may_switch_it_off(self):
        self.typed("phone", "on")
        self.assertIn("Off.", self.typed("phone", "off", CLAUDECODE="1"))
        self.assertEqual(self.switches(), [True, False])

    def test_not_on_when_hermes_is_out_of_reach_or_older(self):
        self.ssh(test_gi_hub.GONE)
        self.assertIn("can't be reached", self.typed("phone", "on", code=1))
        self.assertEqual(self.switches(), [])
        self.ssh("")
        there = f"{self.root}/.local/share/gi/core/hub.py"
        with open(there) as f:
            code = f.read()
        self.assertIn('"phone": road.VERSION', code)
        with open(there, "w") as f:
            f.write(code.replace('"phone": road.VERSION', '"older": 1'))
        self.assertIn("older version", self.typed("phone", "on", code=1))
        self.assertEqual(self.switches(), [])

    def test_off_counts_though_hermes_is_out_of_reach_and_says_so(self):
        self.card()
        self.typed("phone", "on")
        self.ssh(test_gi_hub.GONE)
        self.assertIn("still has the words", self.gi("phone", "off", code=1))
        self.assertEqual(self.switches(), [True, False])
        self.ssh("")
        self.gi("sync")
        self.assertNotIn("Paint it?", everything_in(self.kept)["from/mac/record.jsonl"])

    def test_not_on_hermes_and_not_without_a_hub(self):
        self.assertIn("whose cards", self.on_hermes("phone", "on", code=1))
        self.write("config/settings.json", json.dumps({"machine": "mac"}))
        self.assertIn("no hub", self.typed("phone", "on", code=1))

    def test_nothing_grows_while_out_of_reach(self):
        """What macOS's timer does each minute."""
        self.card()
        self.gi("sync")
        self.ssh(test_gi_hub.GONE)
        os.remove(f"{self.home}/calls") if os.path.exists(f"{self.home}/calls") else None
        size = lambda: {name: len(text) for name, text in everything_in(f"{self.home}/state").items()}
        self.gi("sync", code=1)
        before = size()
        for _ in range(3):
            self.gi("sync", code=1)
        self.assertEqual(size(), before)
        self.ssh("")
        self.gi("sync")
        before = size()
        for _ in range(3):
            self.gi("sync")
        self.assertEqual(size(), before)
        self.assertNotIn("Paint it?", self.on_its_disk())


    def test_the_timers_sync_only_carries(self):
        """A plain `gi sync` also looks at the task list if a line waits to go there. Each look may add lines, so not every minute."""
        self.set(store=True)
        mac = record.Record(f"{self.home}/state", "mac")
        mac.write(mac.message("task", ("jordy", "person"), ("worker", "job"), "Made up", "t1", attrs={"project": "made-up", "ref": "9"}), {"ev": "ended", "task": "t1", "how": "done", "text": "ok"})
        looks = lambda: [c for c in self.calls() if "gi take" not in str(c)]
        self.ssh("")
        self.gi("sync", "--only")
        self.settle()
        self.assertEqual(looks(), [])
        self.gi("sync")
        self.until(looks)


class Sending(test_private_sessions.Sessions):
    """`task-session` starts `gi sync` beside a command that wrote a line, and gives a card its task's title."""

    def setUp(self):
        super().setUp()
        self.put(f"{self.home}/.config/gi/settings.json", json.dumps({**SETTINGS, "machine": "mac", "hub": {"kind": "ssh", "name": "hermes", "hosts": ["h@one"]}}))
        self.put(f"{self.home}/.local/bin/ssh", '#!/bin/sh\ncase "$*" in *"gi take"*) cat >> "$HOME/took"; exit 1;; esac\ncat "$HOME/board" 2>/dev/null || echo \'{"columns": {}}\'\n', 0o755)
        self.record = record.Record(f"{self.home}/.local/state/gi", "mac")

    def took(self, seconds=5):
        end = time.time() + seconds
        while time.time() < end and "Red?" not in self.read(f"{self.home}/took"):
            time.sleep(.05)
        return self.read(f"{self.home}/took")

    def ordinary(self):
        """A session known to be ordinary."""
        sid = test_private_sessions.IDS["clean"]
        self.put(f"{self.state}/sessions.json", json.dumps({sid: {"guard": True, "started": "2026-01-01T00:00:00+0000"}}))
        return sid

    def test_on_it_goes_at_once(self):
        self.record.write(road.line(True))
        self.run_it("task-session", "ask", "paint", "Red?", "--looked", "the notes", sid=self.ordinary())
        self.assertIn("Red?", self.took())

    def test_off_nothing_is_started(self):
        self.run_it("task-session", "ask", "paint", "Red?", "--looked", "the notes", sid=self.ordinary())
        self.assertEqual(self.took(1.5), "")

    def test_a_record_of_its_own_is_never_sent(self):
        own = f"{self.home}/own"
        record.Record(f"{own}/gi", "mac").write(road.line(True))
        self.run_it("task-session", "ask", "paint", "Red?", TASK_SESSION_STATE=own)
        self.assertEqual(self.took(1.5), "")

    def test_a_card_on_a_task_has_its_title(self):
        with open(f"{ROOT}/shapes/what-now-board.json") as f:
            shape = json.load(f)
        task = {**shape["columns"]["todo"][0], "id": "t11", "title": "Paint the hall", "description": "", "folder": None, "project": None}
        self.put(f"{self.home}/board", json.dumps({**shape, "columns": {"todo": [task], "done": []}}))
        self.run_it("task-session", "ask", "t11", "Red?", sid=self.ordinary())
        self.run_it("task-session", "ask", "t11", "Blue?")  # nobody knows who asks: private
        first, second = [e for e in self.record.refresh().events if e["ev"] == "card"]
        self.assertEqual((first["title"], first.get("private")), ("Paint the hall", None))
        self.assertNotIn("title", second)
        self.assertIn("Paint the hall", self.read(f"{self.record.folder}/private.jsonl"))
        task["title"] = "Read ~/Documents/mynotes/private/x.md"
        self.put(f"{self.home}/board", json.dumps({**shape, "columns": {"todo": [task], "done": []}}))
        self.run_it("task-session", "ask", "t11", "Green?", sid=self.ordinary())
        self.assertNotIn("private/x.md", self.read(self.record.path))


for _class in (Switch, Sending):
    for _name in [n for n in dir(_class) if n.startswith("test_") and n not in vars(_class)]:
        setattr(_class, _name, None)  # only the helpers of what it is built on are wanted


def part(first, many):
    bad = []
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
        for seed in range(first, first + many):
            try:
                one(seed, f"{folder}/run-{seed}")
            except Exception as e:
                bad.append(f"seed {seed}: {type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}")
            shutil.rmtree(f"{folder}/run-{seed}", ignore_errors=True)
    if bad:
        sys.exit(f"{len(bad)} of {many} failed, seeds {first} to {first + many - 1}. {bad[0]}")


def main():
    me, many = [sys.executable, "-W", "ignore", os.path.realpath(__file__)], RUNS // PARTS
    with ThreadPoolExecutor(PARTS) as pool:
        done = list(pool.map(lambda n: subprocess.run([*me, "random", str(n * many), str(many)], capture_output=True, text=True), range(PARTS)))
    names = [f"{c.__name__}.{n}" for c in (Rows, Switch, Sending) for n in unittest.TestLoader().getTestCaseNames(c)]
    timed = [n for n in names if "within" in n]
    run = lambda name: subprocess.run([*me, name], capture_output=True, text=True)
    with ThreadPoolExecutor(5) as pool:
        done += [*pool.map(run, [n for n in names if n not in timed]), *map(run, timed)]
    failed = [r.stdout + r.stderr for r in done if r.returncode]
    if failed:
        sys.exit("\n".join(failed))
    print(f"{RUNS} random runs (seeds 0 to {RUNS - 1}) and {len(names)} tests passed")
    summary(done)


if __name__ == "__main__":
    if sys.argv[1:2] == ["random"]:
        part(int(sys.argv[2]), int(sys.argv[3]))
    elif sys.argv[1:]:
        unittest.main()
    else:
        main()
