"""The push that opens the phone's page, the whole road: a card on a made-up Mac, the real sync with
when the Mac was last touched, and the list the page service writes on a made-up Hermes. Made-up words only. What the check does with that
list is `tests/hermes/test_phone_waiting.py`'s."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import sys
import time
import unittest
from unittest import mock

from paths import BIN
import test_phone_projects as projects
from adapters import awake_mac
from core import delta, hub, record, road

ts = projects.ts
loader = importlib.machinery.SourceFileLoader("gi_command", f"{BIN}/gi")
gi = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
with mock.patch.object(sys, "argv", ["gi", "mixes"]), contextlib.redirect_stdout(io.StringIO()):
    loader.exec_module(gi)  # it runs its command as it is read: one that only looks


class Push(projects.Base):
    def setUp(self):
        super().setUp()
        self.idle = None
        self.link.idle = lambda: self.idle
        self.switch()

    def listed(self):
        return gi.push_list(record.Record(self.there, "hermes"), "https://box.invalid:8444")

    def test_a_card_is_listed_without_words_and_the_mac_says_when_it_was_touched(self):
        self.card("Which colour for the made-up shed?")
        self.carry()
        got = self.listed()
        self.assertEqual((len(got["cards"]), got["touched"]), (1, None))  # nobody said yet
        self.assertNotIn("shed", json.dumps(got))
        ident, since, until = got["cards"][0]
        self.assertLess(abs(time.time() - since), 60)
        self.assertEqual(until, 0)
        self.idle = 400
        self.link.sync()  # nothing new to send: the minute's sync still says it
        self.assertLess(abs(time.time() - 400 - self.listed()["touched"]), 5)
        self.idle = None  # An older `gi` after an undo: what it said before would soon look like a Mac that was left
        self.link.sync()
        self.assertIsNone(self.listed()["touched"])

    def test_a_plans_card_that_was_made_again_is_told_once(self):
        path = f"{ts.VAULT}/areas/x/proj/stories/70-shed.md"
        ids = []
        for words in ("Paint the hall", "Paint the stairs", "Paint the roof"):
            ts.write(path, f"# Shed\n\n{words}\n")
            os.utime(path, (time.time() - 600,) * 2)
            ts.plans_again() if ids else ts.ask_plan("proj", "Plan is ready", ["one"], "70-shed")
            ids.append(ts.open_questions()[0]["card"]["id"])
            self.carry()
            shown, = self.listed()["cards"]
            ids[-1] = (ids[-1], shown[0])
        self.assertEqual((len({a for a, _ in ids}), len({b for _, b in ids})), (3, 1))

    def test_what_was_said_on_a_plans_card_is_still_there_once_it_was_made_again(self):
        path = f"{ts.VAULT}/areas/x/proj/stories/70-shed.md"
        for words in ("Paint the hall", "Paint the stairs", "Paint the roof"):
            ts.write(path, f"# Shed\n\n{words}\n")
            os.utime(path, (time.time() - 600,) * 2)
            if words == "Paint the hall":
                ts.ask_plan("proj", "Plan is ready", ["one"], "70-shed")
                card = ts.open_questions()[0]["card"]
                ts.book().add(ts.said_line("discuss", "Why the hall?", key=card["key"], project="proj", private=False))
            else:
                ts.plans_again()
            self.carry()
            shown, = self.phone()["cards"]
            self.assertEqual([m["text"] for m in shown["thread"]], ["Why the hall?"], words)

    def test_the_mac_s_own_jobs_travel_beside_the_record(self):
        rows = [{"id": "mac-check", "name": "Nightly check"}]
        self.link.jobs = lambda: rows
        self.card("Which colour for the made-up shed?")
        self.carry()
        heard = hub.copies(record.Record(self.there, "hermes"))[0].heard
        self.assertEqual(heard["jobs"], rows)
        self.assertLess(abs(time.time() - heard["jobs_at"]), 5)
        self.assertNotIn("Nightly check", json.dumps(record.Record(self.there, "hermes").events))
        shown = gi.jobs_shown({"at": 5, "failed": False, "list": []}, record.Record(self.there, "hermes"))
        self.assertEqual((shown["server"]["at"], shown["server"]["read"], [(m["machine"], m["at"], [j["id"] for j in m["list"]]) for m in shown["macs"]]),
                         (None, True, [("here", None, ["mac-check"])]))  # fresh: a time would make the page new each minute
        there = record.Record(self.there, "hermes")
        self.assertEqual(gi.jobs_shown({"at": 5, "failed": True, "list": []}, there)["server"]["at"], 5)
        with mock.patch.object(gi.time, "time", return_value=time.time() + 400):
            self.assertIsNotNone(gi.jobs_shown({"at": 5, "failed": False, "list": []}, there)["macs"][0]["at"])
        sent, server = delta.Sent(), {"at": 5, "failed": False, "list": [{"id": "a", "status": "ok"}]}
        tag = sent.reply("/waiting", {"jobs": gi.jobs_shown(server, there)}, None)[2]["X-Gi-Tag"]
        self.link.sync()  # A minute later, nothing new
        self.assertEqual(sent.reply("/waiting", {"jobs": gi.jobs_shown({**server, "at": 65}, there)}, tag)[0], 204)
        code, less, _ = sent.reply("/waiting", {"jobs": gi.jobs_shown({**server, "at": 65, "list": [{"id": "a", "status": "failed"}]}, there)}, tag)
        self.assertEqual((code, b"failed" in less), (200, True))
        self.link.jobs = lambda: []  # no agents any more, or an older `gi` after an undo: what it said before isn't shown on
        self.link.sync()
        self.assertEqual(hub.copies(record.Record(self.there, "hermes"))[0].heard["jobs"], [])

    def test_the_page_gets_the_vault_s_name_from_the_mac_as_hermes_s_settings_have_none(self):
        self.link.vault = "made-up"
        self.carry()
        shown = lambda vault=None: gi.jobs_shown({"at": 5, "failed": False, "list": []}, record.Record(self.there, "hermes"), vault).get("vault")
        self.assertEqual((shown(), shown("its-own")), ("made-up", "its-own"))
        self.link.vault = None  # an older `gi`, after an undo
        self.link.sync()
        self.assertIsNone(shown())

    def test_one_of_hermes_s_own_questions_shows_on_the_phone_and_is_not_listed(self):
        ts.cmd_moves.take_asks([{"id": "made1", "text": "**Where is it?** A made-up class.", "choices": ["At home", "No address, don't ask again"]}])
        self.carry()
        self.assertEqual([c["private"] for c in self.phone()["cards"]], [False])
        self.assertEqual(self.listed()["cards"], [])

    def test_a_private_card_is_not_listed(self):
        ts.ask("proj", "A made-up thing nobody may hear of?")  # no guarded session asked it: private
        self.carry()
        self.assertTrue([c for c in self.phone()["cards"] if c["private"]])
        self.assertEqual(self.listed()["cards"], [])

    def test_a_card_or_a_task_that_turned_private_is_not_listed_any_more(self):
        """The list is what a push still to come goes by. The second is a question of one of `gi`'s own tasks, whose task turned private in the list it came from."""
        mac = ts.book().record
        task = mac.message("task", ("made-up", "job"), ("claude", "agent"), "Plain title", "t1", attrs={"project": "proj", "ref": "77"})
        asks = mac.message("question", ("claude", "agent"), ("jordy", "person"), "Plain question?", "t1", choices=["a", "b"])
        mac.write(task, asks)
        self.card("Which colour for the made-up shed?")
        self.carry()
        shown = lambda: gi.for_phone(record.Record(self.there, "hermes"))["cards"]
        self.assertEqual((len(self.listed()["cards"]), sorted(c["text"] for c in shown())), (2, ["Plain question?", "Which colour for the made-up shed?"]))
        mac.write({"ev": "seen", "task": "t1", "on": True, "title": "Plain title", "project": "proj", "agent": None, "never": False, "busy": False, "private": True})
        saved = ts.labelled()
        saved[projects.E].update(private=True, private_since="2030-01-01T00:00:00+0000")
        ts.write(f"{ts.STATE}/sessions.json", json.dumps(saved))
        self.carry()
        self.assertEqual((self.listed()["cards"], [(c["private"], c.get("text"), c.get("title")) for c in shown()]), ([], [(True, None, None)] * 2))

    def test_off_the_mac_says_nothing_of_itself(self):
        self.idle = 400
        self.switch(False)
        sent = []
        swap = self.swap
        with mock.patch.object(self, "swap", lambda batch: sent.append(batch) or swap(batch)):
            self.link.sync()
        self.assertTrue(sent)
        self.assertFalse([b for b in sent if "idle" in b])

    def test_while_a_copy_is_fetched_again_the_list_stays_as_it_was(self):
        """All lines go again once `road.SHAPE` is raised, in batches: a card whose answer comes in a later one looked open, and a push could go for it."""
        path = f"{self.root}/waits.json"
        def cards():
            gi.write_push_list(path, record.Record(self.there, "hermes"), "https://box.invalid:8444")
            with open(path) as f:
                return json.load(f)["cards"]
        self.idle = 400
        self.card("Which colour for the made-up shed?")
        self.carry()
        self.assertEqual(len(cards()), 1)
        ts.answer(next(k for k, c in ts.all_cards().items() if not c["end"]), "Red")
        self.carry()
        self.assertEqual(cards(), [])
        swap, seen = self.swap, []
        def slow(batch):
            reply = swap(batch)
            seen.append(cards())
            return reply
        with mock.patch.object(road, "SHAPE", road.SHAPE + 1), mock.patch.object(hub, "BATCH", 1), mock.patch.object(self, "swap", slow):
            self.link.sync()
        self.assertGreater(len(seen), 2)
        self.assertEqual([c for c in seen if c], [])
        self.card("Which colour for the made-up door?")
        self.carry()
        self.assertEqual(len(cards()), 1)  # whole again, so it goes on

    def test_the_list_is_a_file_others_may_read(self):
        path = f"{self.root}/waits.json"
        os.umask(os.umask(0o077))
        gi.write_push_list(path, record.Record(self.there, "hermes"), "https://box.invalid:8444")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o644)
        with open(path) as f:
            self.assertEqual(json.load(f)["url"], "https://box.invalid:8444")

    def test_a_list_that_cant_be_put_in_its_place_leaves_nothing_behind(self):
        folder = f"{self.root}/shut"
        os.makedirs(f"{folder}/waits.json")  # its name is taken
        with self.assertRaises(OSError):
            gi.write_push_list(f"{folder}/waits.json", record.Record(self.there, "hermes"), "https://box.invalid:8444")
        self.assertEqual(os.listdir(folder), ["waits.json"])


class Idle(unittest.TestCase):
    def ioreg(self, says):
        with mock.patch("shutil.which", return_value="ioreg"), mock.patch("subprocess.run") as run:
            run.return_value.stdout = says
            return awake_mac.idle()

    def test_seconds_since_the_last_key(self):
        self.assertEqual(self.ioreg('  | "HIDIdleTime" = 301500000000\n'), 301)
        self.assertEqual(self.ioreg("nothing of the kind"), 0)  # unreadable: taken as at it, so no push
        with mock.patch("shutil.which", return_value=None):
            self.assertIsNone(awake_mac.idle())


if __name__ == "__main__":
    unittest.main()
