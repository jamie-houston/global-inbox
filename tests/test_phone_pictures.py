"""The phone's pictures are kept beside the record, not in it: the real `task-session` on a made-up vault
keeps them, the real road and hub take them to a made-up Hermes, and `core/feed.py` reads them there. Also with either side an older number.
Made-up words only."""
import json
import os
import shlex
import subprocess
import sys
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401
import test_phone_topic
from core import feed, hub, record, snapshots, worker

ts = test_phone_topic.ts


class Base(test_phone_topic.Base):
    """`old`: which side is the older number, "mac" or "hermes", or None."""

    def swap(self, batch):
        self.sent = json.loads(json.dumps(batch))
        if self.old is None:
            return super().swap(self.sent)
        if self.old == "mac":
            self.sent.pop("pictures", None)
            reply = super().swap(self.sent)
            del reply["pictures"]
            return reply
        reply = super().swap({k: v for k, v in self.sent.items() if k != "pictures"})  # it passes the key over
        del reply["pictures"]
        return reply

    def setUp(self):
        super().setUp()
        self.real = (snapshots.kept, snapshots.forget, feed.pictured)
        self.addCleanup(self.upgraded)

    def older(self, side):
        self.old = side
        if side == "mac":  # it knows no file: what it writes and reads is the record, and a file left there stays as it is
            mine = ts.book().record.folder
            snapshots.kept = lambda record: None if record.folder == mine else self.real[0](record)
            snapshots.forget = lambda record: None if record.folder == mine else self.real[1](record)
            for copy in hub.copies(ts.book().record):
                copy.hear(pictures=False)  # it writes lines, as the new one does for an old hub
        if side == "hermes":  # it reads the record's lines only
            feed.pictured = lambda copy, events: events
            self.link.sync()  # it hears that there is no such thing there

    def upgraded(self):
        self.old = None
        snapshots.kept, snapshots.forget, feed.pictured = self.real

    def described(self, words):
        """A change the page shows, then two looks and syncs, as a minute or so does."""
        ts.topic_describe("shed", words)
        self.carry()
        self.carry()
        return self.the_topic("Shed")["description"]

    def recorded(self):
        return len(self.views())

    def copy_lines(self):
        return [e for e in hub.Copy(self.there, "here").events if e["ev"] == "view"]


class Kept(Base):
    def test_a_look_adds_no_picture_to_the_record_and_only_changed_ones_travel(self):
        self.carry()
        self.carry()
        before = self.recorded()
        ts.topic_join("bikes", "Hang the bikes", "proj")
        self.carry()
        self.assertEqual(self.described("A dry place"), "A dry place")
        self.assertEqual(self.recorded(), before)
        self.carry()
        self.assertEqual((self.sent["pictures"]["new"], self.sent["pictures"]["gone"]), ({}, []))
        ts.topic_describe("shed", "A drier place")
        self.carry()
        # (the sync that carried it was the last one: `sent` is that of it)
        self.assertEqual([w["what"]["title"] for w in self.sent["pictures"]["new"].values() if w["what"]["kind"] == "topic"], ["Shed"])

    def test_the_file_may_be_thrown_away_and_is_made_again(self):
        self.carry()
        path = f"{ts.book().record.folder}/{snapshots.FILE}"
        os.unlink(path)
        self.link.sync()  # nothing to say about pictures: it keeps what it has
        self.assertEqual(self.the_topic("Shed")["title"], "Shed")
        self.carry()
        self.assertTrue(os.path.exists(path))
        self.assertEqual(self.the_topic("Shed")["title"], "Shed")

    def test_a_picture_that_is_gone_here_goes_there(self):
        self.carry()
        rec = ts.book().record
        pictures = snapshots.kept(rec)
        gone = next(of for of, e in pictures.items() if e["what"].get("title") == "Shed")
        snapshots.write(rec, {of: e for of, e in pictures.items() if of != gone})
        self.link.sync()
        self.assertEqual(len(self.sent["pictures"]["gone"]), 1)
        self.assertEqual([t["title"] for p in self.projects() for t in p["topics"]], ["Search"])

    def test_a_copy_set_aside_there_is_sent_whole_again(self):
        self.carry()
        hub.Copy(self.there, "here").aside()
        self.link.sync()
        self.assertEqual(self.the_topic("Shed")["title"], "Shed")

    def test_the_phone_switched_off_leaves_no_picture_the_page_reads(self):
        self.described("A dry place")
        self.switch(False)
        self.carry()
        self.assertEqual(feed.of(feed.lines(hub.Copy(self.there, "here")), "view"), [])


class EitherOrder(Base):
    def test_a_new_mac_with_an_old_hermes_writes_lines_as_before_and_back(self):
        self.described("one")
        self.older("hermes")
        self.assertEqual(self.described("two"), "two")
        self.assertGreater(self.recorded(), 0)
        self.upgraded()
        self.assertEqual(self.described("three"), "three")
        kept = self.recorded()
        self.assertEqual(self.described("four"), "four")
        self.assertEqual(self.recorded(), kept)

    def test_an_old_mac_with_a_new_hermes_and_back(self):
        self.described("one")
        self.older("mac")
        self.assertEqual(self.described("two"), "two")
        self.assertGreater(self.recorded(), 0)
        self.upgraded()
        self.link.sync()  # before any look: the file left from before the undo is stale, and isn't sent
        self.assertEqual(self.the_topic("Shed")["description"], "two")
        self.assertEqual(self.described("three"), "three")

    def test_the_phone_shows_the_same_by_either_road(self):
        self.every_state()
        self.older("hermes")
        self.carry()
        self.carry()
        before = self.projects()
        self.upgraded()
        self.carry()
        self.carry()
        self.assertEqual(self.projects(), before)


class NeverOlder(Base):
    """What was taken back or turned private since the last line in the record isn't shown again by an undo, also while the Mac sleeps."""

    def moved_over(self):
        self.older("hermes")
        self.described("GONEwords")
        self.upgraded()
        self.carry()  # it hears that Hermes knows the file now
        self.assertEqual(self.described("two"), "two")

    def descriptions(self):
        return [t.get("description") for p in self.projects() for t in p["topics"]]

    def test_hermes_undone_alone_while_the_mac_sleeps(self):
        self.moved_over()
        feed.pictured = lambda copy, events: events
        self.assertNotIn("GONEwords", self.descriptions())
        self.older("hermes")
        self.assertEqual(self.described("three"), "three")

    def test_the_mac_undone_alone_before_its_first_look(self):
        self.moved_over()
        self.older("mac")
        self.link.sync()
        self.assertNotIn("GONEwords", self.descriptions())
        self.assertEqual(self.described("three"), "three")

    def test_hermes_undone_and_back_has_a_file_from_before(self):
        self.described("GONEwords")
        path = f"{self.there}/from/here/{snapshots.FILE}"
        with open(path, "rb") as f:
            was = f.read()
        self.older("hermes")
        self.assertEqual(self.described("two"), "two")
        with open(path, "wb") as f:  # An older number there leaves it as it was
            f.write(was)
        self.upgraded()
        self.assertEqual(self.the_topic("Shed")["description"], "two")  # before the Mac says anything
        self.link.sync()
        self.assertEqual(self.the_topic("Shed")["description"], "two")
        self.assertEqual(self.described("three"), "three")


class OldLines(Base):
    """Taking the old picture lines out of a record, and putting them back."""

    def with_old_lines(self):
        self.older("hermes")
        for words in ("one", "two", "three"):
            self.described(words)
        self.upgraded()
        self.carry()
        self.carry()

    def whole(self):
        with open(ts.book().record.path, "rb") as f:
            return f.read()

    def test_out_keeps_the_newest_of_each_and_every_number_and_back_restores_it(self):
        self.with_old_lines()
        rec, before = ts.book().record, self.whole()
        newest = snapshots.recorded(rec.refresh().events)
        numbers = [e["n"] for e in rec.events]
        held = record.Record(rec.folder, rec.machine).refresh()  # A process that had read it before
        aside, taken = snapshots.take_out(rec)
        self.assertGreater(taken, 0)
        self.assertLess(len(self.whole()), len(before))
        self.assertEqual([e["n"] for e in held.refresh().events], numbers)
        self.assertEqual(snapshots.recorded(held.events), newest)
        self.assertEqual(held.broken, [])
        rec.write({"ev": "stop"})
        self.assertEqual(self.described("four"), "four")
        snapshots.put_back(rec, aside)
        self.assertTrue(self.whole().startswith(before))
        self.assertEqual(snapshots.take_out(rec)[1] > 0, True)

    def test_out_is_refused_while_the_hub_is_an_older_number(self):
        self.older("hermes")
        self.described("one")
        with self.assertRaises(snapshots.No):
            snapshots.take_out(ts.book().record)

    def test_out_is_refused_while_a_worker_runs_as_it_may_be_an_older_number(self):
        """That one doesn't see that the file was replaced, and numbers its next line from what it had read."""
        self.with_old_lines()
        rec, before = ts.book().record, self.whole()
        held = worker.lock(rec.folder)
        for run in (lambda: snapshots.take_out(rec), lambda: snapshots.put_back(rec, rec.path)):
            with self.assertRaises(snapshots.No):
                run()
        held.close()
        self.assertEqual(self.whole(), before)

    def test_a_full_disk_or_a_stop_halfway_leaves_the_record_and_it_can_run_again(self):
        self.with_old_lines()
        rec, before = ts.book().record, self.whole()
        for broken in ("fsync", "replace"):
            with mock.patch.object(snapshots.os, broken, side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError):
                snapshots.take_out(rec)
            self.assertEqual(self.whole(), before)
        aside, taken = snapshots.take_out(rec)
        self.assertGreater(taken, 0)
        with open(aside, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(snapshots.take_out(rec), (None, 0))

    def test_two_copies_within_one_second_have_two_names(self):
        self.with_old_lines()
        rec, now = ts.book().record, 1_800_000_000_000_000_000
        for later in (0, 1_000_000):  # A thousandth of a second
            with mock.patch.object(snapshots.time, "time_ns", return_value=now + later), \
                    mock.patch.object(snapshots.time, "strftime", return_value="20270115-020000"), \
                    mock.patch.object(snapshots.os, "replace", side_effect=OSError(28, "full")), self.assertRaises(OSError) as e:
                snapshots.take_out(rec)
            self.assertEqual(e.exception.errno, 28)

    def test_the_hub_sees_nothing_change(self):
        self.with_old_lines()
        rec = ts.book().record
        snapshots.take_out(rec)
        self.described("four")
        self.assertIsNone(hub.split(rec))
        self.assertFalse(os.path.exists(f"{self.there}/old"))

    def test_the_command_takes_them_out_and_says_the_way_back(self):
        self.with_old_lines()
        before, home = self.whole(), ts.book().record.folder
        env = {**os.environ, "GI_STATE": home}
        said = subprocess.run([sys.executable, f"{ROOT}/bin/gi", "old-pictures"], env=env, capture_output=True, text=True)
        self.assertIn("The way back: gi old-pictures --back ", said.stdout, said.stderr)
        aside = shlex.split(said.stdout.split("The way back: ")[1])[-1]
        self.assertLess(len(self.whole()), len(before))
        subprocess.run([sys.executable, f"{ROOT}/bin/gi", "old-pictures", "--back", aside], env=env, capture_output=True, check=True)
        self.assertEqual(self.whole().rstrip(b"\n"), before.rstrip(b"\n"))


if __name__ == "__main__":
    unittest.main()
