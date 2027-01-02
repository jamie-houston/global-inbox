"""How long a waiting session's cache still lasts, and since when a session works or sits: from made-up transcripts and a made-up record."""
import datetime
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import test_steps  # noqa: E402
from core import topics  # noqa: E402
from test_steps import A, ts  # noqa: E402
from tools import sessions as real  # noqa: E402

SID = "11111111-1111-4111-8111-111111111111"
T0 = datetime.datetime(2030, 5, 15, 12, 0, tzinfo=datetime.timezone.utc).timestamp()


def at(seconds):
    return datetime.datetime.fromtimestamp(T0 + seconds, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def user(s, **more):
    return {"type": "user", "timestamp": at(s), "message": {"content": "go"}, **more}


def reply(s, call, hour=0, five=0, read=0, model="claude-x", **more):
    usage = {"cache_read_input_tokens": read, "cache_creation": {"ephemeral_1h_input_tokens": hour, "ephemeral_5m_input_tokens": five}}
    return {"type": "assistant", "timestamp": at(s), "message": {"id": call, "model": model, "usage": usage}, **more}


class CacheEnd(unittest.TestCase):
    def end(self, *records, tail=""):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(real, "PROJECTS", d):
            os.makedirs(f"{d}/p")
            with open(f"{d}/p/{SID}.jsonl", "w") as f:
                f.write("".join(json.dumps(r) + "\n" for r in records) + tail)
            got = real.cache_end(SID)
        return None if got is None else got - T0

    def test_five_minutes_and_an_hour_from_when_the_call_was_sent(self):
        self.assertEqual(self.end(user(0), reply(20, "a", five=9)), 300)
        self.assertEqual(self.end(user(0), reply(20, "a", hour=9)), 3600)

    def test_both_kinds_mixed_is_an_hour(self):
        self.assertEqual(self.end(user(0), reply(20, "a", hour=9, five=9)), 3600)

    def test_only_reads_takes_the_kind_of_the_call_before(self):
        self.assertEqual(self.end(user(0), reply(1, "a", hour=9), user(100), reply(101, "b", read=50)), 3700)
        self.assertIsNone(self.end(user(0), reply(1, "a", read=50)))

    def test_several_records_of_one_call_count_from_before_the_first(self):
        self.assertEqual(self.end(user(0), reply(30, "a", five=9), user(40), reply(50, "a", five=9)), 300)

    def test_what_is_written_while_the_call_runs_doesnt_move_when_it_was_sent(self):
        for kind in ("call-started", "queue-operation", "attachment"):
            self.assertEqual(self.end(user(0), {"type": "api-request", "timestamp": at(1)}, {"type": kind, "timestamp": at(90)}, reply(91, "a", five=9)), 301, kind)

    def test_a_reading_of_the_transcript_keeps_it_with_the_other_facts(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(real, "PROJECTS", d):
            os.makedirs(f"{d}/p")
            with open(f"{d}/p/{SID}.jsonl", "w") as f:
                f.write("".join(json.dumps(r) + "\n" for r in (user(0), reply(20, "a", five=9))))
            self.assertEqual(real.read_session(f"{d}/p/{SID}.jsonl", d, "Sam")["cache"] - T0, 300)

    def test_a_helpers_call_and_a_made_up_one_dont_count(self):
        self.assertEqual(self.end(user(0), reply(1, "a", five=9), user(50, isSidechain=True), reply(60, "h", hour=9, isSidechain=True), reply(70, "s", hour=9, model="<synthetic>")), 300)

    def test_a_summary_after_the_last_call_gives_none(self):
        self.assertIsNone(self.end(user(0), reply(1, "a", hour=9), user(9, isCompactSummary=True)))
        self.assertIsNone(self.end(user(0), reply(1, "a", hour=9), {"type": "system", "subtype": "compact_boundary", "timestamp": at(9)}))
        self.assertEqual(self.end(user(0), reply(1, "a", hour=9), user(9, isCompactSummary=True), reply(12, "b", five=9)), 309)

    def test_a_cut_off_last_line_is_passed_over(self):
        self.assertEqual(self.end(user(0), reply(1, "a", five=9), tail='{"type": "assis'), 300)

    def test_none(self):
        self.assertIsNone(self.end())
        self.assertIsNone(self.end(user(0)))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(real, "PROJECTS", d):
            self.assertIsNone(real.cache_end(SID))

    def test_the_newest_call_is_found_at_the_end_of_a_long_one(self):
        self.assertEqual(self.end(*[user(0, pad="x" * 2000)] * 300, user(500), reply(501, "a", five=9)), 800)


def line(sid, **more):
    return {"sid": sid, "name": f"name {sid}", "state": "idle", "role": "impl", "project": "demo", "at": 500.0, "started": 50.0, "last": 400.0, **more}


def kept(**more):
    return {"ev": "topic", "do": "new", "topic": "t1", "name": "shed", "title": "Paint the shed", "project": "demo", "at": 10.0, **more}


class SessionSince(unittest.TestCase):
    """A session that works: since when it does. An idle one: since when it last spoke. One at a question: nothing."""

    def sessions(self, private=False):
        lines = [line("w", state="works", topic="t1", at=200.0), line("w", state="works", topic="t1", at=900.0), line("i", topic="t1"),
                 line("q", state="waits", topic="t1"), line("e", state="ended", topic="t1"), line("loose", state="works", at=300.0, private=private)]
        cover = lambda e, text: "covered" if e.get("private") else text
        seen = topics.glance(time.time(), [kept()], lines, {}, [], cover=cover, paged=True)
        [p] = seen["projects"]
        return seen, {e["id"]: e for e in [*p["sessions"], *p["topics"][0]["sessions"]]}

    def test_works_since_it_began_idle_since_it_last_spoke(self):
        _, got = self.sessions()
        self.assertEqual({sid: e.get("since") for sid, e in got.items()}, {"w": 200.0, "i": 400.0, "q": None, "e": None, "loose": 300.0})

    def test_the_phone_gets_the_times_and_none_of_a_private_session(self):
        seen, _ = self.sessions(private=True)
        [p] = seen["projects"]
        for e in p["topics"][0]["sessions"]:
            if e["id"] == "i":
                e["cache"] = 700
        p["sessions"][0]["cache"] = 800
        views = topics.views(seen)
        [topic] = [v for v in views.values() if v["kind"] == "topic"]
        self.assertEqual({e["name"]: (e.get("since"), e.get("cache")) for e in topic["sessions"]}["name i"], (400.0, 700))
        unnamed = [e for v in views.values() if v["kind"] == "project" for e in v["sessions"]]
        self.assertEqual([sorted(e) for e in unnamed], [["name", "state", "step"]])


class Screens(test_steps.Base):
    """`task-session` itself: what Overview gets of an open session, and what the phone's page is kept of it."""

    def test_the_macs_goes_by_herdrs_state_and_the_phones_gets_the_end_alone(self):
        self.begins(A)
        end = time.time() + 200
        with mock.patch.object(ts.cmd_views, "cache_ends", lambda sid, facts: end):
            for status, live, cache in (("working", "works", None), ("done", "idle", end), ("blocked", "waits", end)):
                self.status[1] = status
                [e] = ts.overview()["running"]
                self.assertEqual((e["live"], e.get("cache")), (live, cache), status)
            self.status[1] = "done"
            ts.look()
            shown = ts.shown_there(set(), 8)[0]
        self.assertIn(str(end), json.dumps(shown))

    def test_facts_an_older_copy_kept_have_it_read(self):
        with mock.patch.object(ts.app, "cache_end", lambda sid: 7):
            self.assertEqual([ts.cmd_views.cache_ends(A, facts) for facts in ({A: {"size": 1}}, {A: {"cache": None}}, {A: {"cache": 9}})], [7, None, 9])

    def test_no_transcript_is_read_again_for_it(self):
        """Its end is kept with the facts, which are read again only when the transcript changed."""
        self.begins(A)
        self.status[1] = "done"
        end, read = time.time() + 200, ts.app.read_session
        with mock.patch.object(ts.app, "read_session", lambda *a: {**read(*a), "cache": end}), mock.patch.object(ts.app, "cache_end", side_effect=AssertionError("read again")):
            self.speaks(A, "user", "go on")
            [e] = ts.overview()["running"]
            self.assertEqual(e["cache"], end)
            ts.look()
            ts.shown_there(set(), 8)


if __name__ == "__main__":
    unittest.main()
