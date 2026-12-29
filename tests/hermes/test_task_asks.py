"""The asks about old tasks and passed deadlines. A made-up Todoist in memory; nothing leaves this folder.

    python3 -m unittest test_task_asks      (from this folder)
"""
import contextlib, datetime as dt, importlib.util, io, json, os, sys, tempfile, unittest, urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
import made_up_private  # noqa: E402,F401
sys.path[:0] = [str(HERE)]

TODAY = dt.date(2026, 12, 27)  # A Sunday


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Today(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return dt.datetime.fromisoformat(f"{TODAY}T12:00:00").replace(tzinfo=tz or dt.timezone.utc)


class Tasks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        self.rm, self.asks, self.reviews = load("rank-mirror"), load("hermes-asks"), load("reviewlib")
        self.ops, self.wn = self.rm.ops, self.rm.ops.wn
        self.asks.STATE = f"{self.folder}/asks.json"
        self.reviews.STATE = f"{self.folder}/reviews.json"
        self.ops.RANK_STATE, self.ops.LOG = f"{self.folder}/rank.json", f"{self.folder}/ops.md"
        self.ops.LEAD_EDITS = f"{self.folder}/lead-edits.jsonl"
        self.rm.RANK_LOG = f"{self.folder}/rank.md"
        self.ops.datetime = self.wn.datetime = self.asks.dt_now = Today
        self.tasks, self.writes, self.down = {}, [], None
        self.areas = {area: pid for pid, area in self.wn.AREAS.items()}
        self.wn.http, self.wn.key = self.http, lambda: "x"
        self.asks.todoist = lambda: self.ops
        self.asks.reviewlib = lambda: self.reviews
        self.rm.asks = lambda: self.asks

    def task(self, tid, age=90, area="home", labels=(), **more):
        added = TODAY - dt.timedelta(days=age)
        self.tasks[tid] = {"id": tid, "content": f"Task {tid}", "description": "", "labels": list(labels), "priority": 1,
                           "project_id": self.areas.get(area, "made-inbox"), "section_id": None, "parent_id": None, "due": None,
                           "deadline": None, "checked": False, "child_order": 1, "added_at": f"{added}T10:00:00Z", **more}
        return self.tasks[tid]

    def http(self, url, token, body=None, form=None, timeout=30):
        path = url.split("/api/v1/")[1].split("?")[0].split("/")
        if path == ["tasks"] and body is None:
            return {"results": [json.loads(json.dumps(t)) for t in self.tasks.values() if not t["checked"]], "next_cursor": None}
        if path[1] == "completed":
            return {"items": []}
        if path[1] not in self.tasks:
            raise urllib.error.HTTPError(url, 404, "no task", {}, None)
        t, action = self.tasks[path[1]], path[2] if len(path) > 2 else ""
        if body is None:
            return json.loads(json.dumps(t))
        if self.down == (action or "task"):
            raise OSError("secret words of the server")
        self.writes.append((path[1], action, body))
        if action == "close":
            for x in self.tasks.values():
                if x["id"] == t["id"] or x["parent_id"] == t["id"]:
                    x["checked"] = True
        elif action == "reopen":
            t["checked"] = False
        elif action == "move":
            t.update({"section_id": None, **body})
        else:
            for k, v in body.items():
                if k == "due_date" and len(v) != 10:
                    raise urllib.error.HTTPError(url, 400, "not a day", {}, None)  # as Todoist: it takes a day only
                if k == "due_date":
                    t["due"] = {"date": v}
                elif k == "due_string":
                    t["due"] = None if v == "no date" else {"date": v.replace(" ", "T") + ":00"}
                elif k == "deadline_date":
                    t["deadline"] = {"date": v} if v else None
                else:
                    t[k] = v
        return json.loads(json.dumps(t))

    def pick(self, dry=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.rm.main(["old", "--dry-run"] if dry else ["old"]), 0, out.getvalue())
        return out.getvalue()

    def night(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.rm.main([]), 0)

    def stored(self):
        try:
            with open(self.asks.STATE) as f:
                return json.load(f)["asks"]
        except FileNotFoundError:
            return {}

    def cards(self):
        return self.asks.open_list(Today.now())

    def one(self, kind="old", tid="1"):
        self.asks.add_task(kind, self.tasks[tid])
        return next(c for c in self.cards() if c.get("todo") == f"t{tid}")

    def answer(self, card, words):
        return self.asks.answer(card["id"], words)["words"]

    # which tasks are old

    def test_only_tasks_that_fit_are_asked_about_oldest_first(self):
        self.task("fits", age=61)
        self.task("older", age=200, area="inbox", labels=["backlog"])
        self.task("young", age=60)
        self.task("dated", due={"date": "2027-01-05"})
        self.task("deadline", deadline={"date": "2027-01-05"})
        self.task("parent")
        self.task("step", parent_id="parent")
        for label in ("pin", "waiting", "doing", "capture", "question", "review", "ask"):
            self.task(label, labels=[label])
        self.task("work", area="work")
        self.task("employer", labels=[self.wn.EMPLOYER])
        self.task("request", labels=["via-family", "needs-triage"])
        self.task("pile", age=(TODAY - dt.date(2026, 10, 1)).days, added_at="2026-12-13T09:00:00Z")
        self.task("cleanup")
        self.task("cleaned")
        self.reviews.save({"cleanup": {"task": None, "title": "", "items": [{"id": "cleanup", "status": "open"}, {"id": "cleaned", "status": "done"}]}})
        with mock.patch.object(self.asks, "PILE", "2026-12-13"):
            out = self.pick(dry=True)
        self.assertEqual([l.split()[1] for l in out.splitlines() if l.startswith("old ")], ["older", "cleaned", "fits"])
        self.assertEqual((self.stored(), self.writes), ({}, []), "a dry run only reads")

    def test_a_card_says_the_task_its_area_and_its_age(self):
        self.task("1", age=94, content="Look at *standing* [desks](x)")
        self.pick()
        card, = self.cards()
        self.assertEqual(card["text"], '**Still want this?** "Look at standing desks (x)". Home, added 94 days ago.')
        self.assertEqual((card["kind"], card["todo"], card["choices"]), ("old", "t1", ["Keep", "Do it soon", "Drop it"]))

    def test_old_ones_are_picked_on_sundays_only(self):
        self.task("1")
        with mock.patch.object(self.rm, "sunday", lambda: False):
            self.night()
        self.assertEqual(self.stored(), {})
        self.night()
        self.assertEqual(len(self.cards()), 1)
        self.night()
        self.assertEqual(len(self.stored()), 1, "never twice")

    # the five

    def test_addresses_come_first_within_the_five(self):
        for n in range(7):
            self.task(str(n), age=100 - n)
            self.asks.add_task("old", self.tasks[str(n)])
        first = [c["todo"] for c in self.cards()]
        self.assertEqual(first, ["t0", "t1", "t2", "t3", "t4"])
        with self.asks.asks() as found:
            found["addr"] = {"id": "addr", "kind": "address", "title": "Pottery class", "start": "2027-01-09T14:00:00+00:00",
                             "until": "2027-01-09T15:00:00+00:00", "status": "open", "shown": False}
        got = self.cards()
        self.assertEqual([c["id"] == "addr" for c in got], [True, False, False, False, False])
        self.assertEqual([c["todo"] for c in got[1:]], ["t0", "t1", "t2", "t3"], "the youngest card waits again")

    def test_the_calendar_job_leaves_task_asks_alone(self):
        self.task("1", content="Pottery class")
        self.asks.add_task("old", self.tasks["1"])
        ce = load("calendar-enrich")
        self.asks.enrich = lambda: ce
        self.asks.refresh([])
        self.assertEqual(len(self.cards()), 1)
        self.assertEqual(self.asks.open_titles(), set())

    # the buttons

    def test_keep_is_not_asked_again_for_90_days(self):
        self.task("1")
        self.assertIn("90 days", self.answer(self.one(), "keep"))
        self.assertEqual(self.writes, [])
        self.pick()
        self.assertEqual(self.cards(), [])
        with mock.patch.object(self.asks, "dt_now", type("Later", (Today,), {"now": classmethod(lambda c, tz=None: Today.now(tz) + dt.timedelta(days=91))})):
            self.asks.add_task("old", self.tasks["1"])
        self.assertEqual(len(self.cards()), 1)

    def test_undo_of_keep_lets_it_be_asked_again(self):
        self.task("1")
        self.answer(self.one(), "Keep")
        self.asks.undo("Task 1")
        self.pick()
        self.assertEqual(len(self.cards()), 1)

    def test_soon_takes_it_out_of_the_backlog_and_undo_puts_it_back(self):
        t = self.task("1", labels=["backlog", "computer"], section_id=self.wn.BACKLOG_SECTIONS["home"])
        self.assertIn("to your list", self.answer(self.one(), "Do it soon"))
        self.assertEqual((t["labels"], t["section_id"]), (["computer"], None))
        self.asks.undo("1")
        self.assertEqual((sorted(t["labels"]), t["section_id"]), (["backlog", "computer"], self.wn.BACKLOG_SECTIONS["home"]))

    def test_soon_pins_one_that_is_on_the_list_already(self):
        t = self.task("1")
        self.assertIn("top of your list", self.answer(self.one(), "Do it soon"))
        self.assertEqual(t["labels"], ["pin"])
        self.asks.undo("1")
        self.assertEqual(t["labels"], [])

    def test_drop_closes_it_as_dropped_and_undo_brings_it_back(self):
        t = self.task("1", labels=["computer"])
        card = self.one()
        self.assertIn("dropped", self.answer(card, "Drop it"))
        self.assertEqual((t["checked"], t["labels"]), (True, ["computer", "dropped"]))
        before = len(self.writes)
        self.assertIn("dropped", self.answer(card, "Drop it"))
        self.assertEqual(len(self.writes), before, "twice for one ID does it once")
        self.asks.undo(card["id"])
        self.assertEqual((t["checked"], t["labels"]), (False, ["computer"]))

    def test_a_task_changed_since_is_left_and_asked_again(self):
        t = self.task("1")
        card = self.one()
        t["content"] = "Another thing"
        self.assertIn("nothing was done", self.answer(card, "Drop it"))
        self.assertEqual(self.writes, [])
        again, = self.cards()
        self.assertNotEqual(again["id"], card["id"])
        self.assertIn('"Another thing"', again["text"])
        self.assertIn("changed since", again["text"])
        self.assertIn("dropped", self.answer(again, "Drop it"))

    def test_one_that_got_a_date_is_left_and_not_asked_again(self):
        t = self.task("1")
        card = self.one()
        t["due"] = {"date": "2027-01-02"}
        self.assertIn("nothing was done", self.answer(card, "Drop it"))
        self.assertEqual((self.writes, self.cards()), ([], []))

    def test_one_that_is_done_or_deleted_is_left(self):
        self.task("1")
        self.task("2")
        a, b = self.one(tid="1"), self.one(tid="2")
        self.tasks["1"]["checked"] = True
        del self.tasks["2"]
        for card in (a, b):
            self.assertIn("done or gone", self.answer(card, "Drop it"))
        self.assertEqual(self.writes, [])

    def test_typed_words_change_nothing(self):
        self.task("1")
        self.assertIn("front desk", self.answer(self.one(), "maybe after the holidays"))
        self.assertEqual((self.writes, self.cards()), ([], []))

    def test_a_failure_brings_the_card_back_and_undo_still_knows_how_it_was(self):
        t = self.task("1")
        card = self.one()
        self.down = "close"
        words = self.answer(card, "Drop it")
        self.assertNotIn("secret", words)
        again, = self.cards()
        self.assertIn("couldn't be done", again["text"])
        self.down = None
        self.answer(again, "Drop it")
        self.assertTrue(t["checked"])
        self.asks.undo("1")
        self.assertEqual((t["checked"], t["labels"]), (False, []))

    def test_a_task_changed_after_a_failure_is_still_left_alone(self):
        t = self.task("1")
        card = self.one()
        self.down = "close"
        self.answer(card, "Drop it")
        self.down = None
        t["content"] = "Another thing"
        again, = self.cards()
        self.assertIn("nothing was done", self.answer(again, "Drop it"))
        self.assertFalse(t["checked"])

    def test_undo_puts_back_a_half_done_drop_when_another_button_followed(self):
        t = self.task("1")
        card = self.one()
        self.down = "close"
        self.answer(card, "Drop it")
        self.down = None
        again, = self.cards()
        self.answer(again, "Do it soon")
        self.asks.undo("1")
        self.assertEqual((t["checked"], t["labels"]), (False, []))

    def test_an_ask_whose_task_closed_or_no_longer_fits_is_let_go_at_night(self):
        self.task("1"), self.task("2"), self.task("3")
        self.pick()
        self.tasks["1"]["checked"] = True
        self.tasks["2"]["due"] = {"date": "2027-01-02"}
        with mock.patch.object(self.rm, "sunday", lambda: False):
            self.night()
        self.assertEqual([c["todo"] for c in self.cards()], ["t3"])

    def test_an_old_card_nobody_answers_goes_after_30_days(self):
        self.task("1")
        self.pick()
        self.assertEqual(len(self.cards()), 1)
        self.assertEqual(self.asks.open_list(Today.now() + dt.timedelta(days=31)), [])

    # A passed deadline

    def test_a_passed_deadline_is_a_card_and_no_second_task(self):
        t = self.task("1", age=3, area="work", deadline={"date": "2026-12-26"})
        self.night()
        self.night()
        self.assertEqual(len(self.tasks), 1, "no Drop or new date? task")
        card, = self.cards()
        self.assertEqual(card["text"], '**Deadline passed:** "Task 1". Work, it was Sat Dec 26.')
        self.assertEqual((card["kind"], card["todo"], card["choices"]), ("deadline", "t1", ["Drop it", "One week more", "One month more", "It's done"]))
        self.assertEqual(t["deadline"], {"date": "2026-12-26"})

    def test_more_time_moves_the_deadline_from_today_and_undo_restores_it(self):
        for words, new in (("One week more", "2027-01-03"), ("One month more", "2027-01-27")):
            t = self.task("1", deadline={"date": "2026-12-20"}, due={"date": "2026-12-18"})
            self.asks.STATE = f"{self.folder}/{new}.json"
            said = self.answer(self.one("deadline"), words)
            self.assertIn("now has the deadline", said)
            self.assertEqual(t["deadline"], {"date": new})
            self.asks.undo("1")
            self.assertEqual((t["deadline"], t["due"]["date"]), ({"date": "2026-12-20"}, "2026-12-18"))

    def test_its_done_ticks_it_off_and_undo_reopens_it_and_its_steps(self):
        t = self.task("1", deadline={"date": "2026-12-20"})
        step = self.task("2", parent_id="1")
        card = self.one("deadline")
        self.answer(card, "It's done")
        self.assertEqual((t["checked"], step["checked"], t["labels"]), (True, True, []))
        self.asks.undo(card["id"])
        self.assertEqual((t["checked"], step["checked"]), (False, False))

    def test_drop_marks_its_steps_dropped_too_so_none_is_logged_as_done(self):
        self.task("1", deadline={"date": "2026-12-20"})
        step = self.task("2", parent_id="1")
        self.answer(self.one("deadline"), "Drop it")
        self.assertEqual(step["labels"], ["dropped"])
        self.asks.undo("1")
        self.assertEqual((step["labels"], step["checked"]), ([], False))


    # found by the review

    def test_undo_of_soon_puts_an_inbox_task_back_in_the_backlog_too(self):
        t = self.task("1", area="inbox", labels=["backlog"])
        self.answer(self.one(), "Do it soon")
        self.assertEqual(t["labels"], [])
        self.asks.undo("1")
        self.assertEqual((t["labels"], t["section_id"]), (["backlog"], None))

    def test_undo_of_more_time_keeps_the_time_of_day(self):
        t = self.task("1", deadline={"date": "2026-12-20"}, due={"date": "2026-12-18T09:00:00"})
        self.answer(self.one("deadline"), "One week more")
        self.asks.undo("1")
        self.assertEqual((t["deadline"], t["due"]["date"]), ({"date": "2026-12-20"}, "2026-12-18T09:00:00"))

    def test_an_old_task_that_got_steps_since_is_left(self):
        t = self.task("1")
        card = self.one()
        step = self.task("2", parent_id="1")
        self.assertIn("nothing was done", self.answer(card, "Drop it"))
        self.assertEqual((t["checked"], step["checked"], self.writes, self.cards()), (False, False, [], []))

    def test_an_old_ask_whose_task_got_steps_is_let_go_at_night(self):
        self.task("1")
        self.one()
        self.task("2", parent_id="1")
        self.night()
        self.assertEqual(self.cards(), [])

    def test_a_deadline_that_passes_while_another_ask_is_open_is_asked_about(self):
        t = self.task("1")
        self.one()
        t["deadline"] = {"date": "2026-12-26"}  # set and passed before the night's run
        self.night()
        card, = self.cards()
        self.assertEqual((card["kind"], card["todo"]), ("deadline", "t1"))
        t["deadline"] = {"date": "2026-12-25"}  # another one, passed too
        self.night()
        card, = self.cards()
        self.assertIn("Fri Dec 25", card["text"])

    def test_an_answer_cut_off_halfway_is_not_taken_for_done(self):
        t = self.task("1")
        card = self.one()
        with mock.patch.object(self.ops, "op_close", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.asks.answer(card["id"], "Drop it")
        self.assertIn("nothing was done", self.answer(card, "Drop it"))
        again, = self.cards()
        self.answer(again, "Drop it")
        self.assertTrue(t["checked"])
        self.asks.undo("1")
        self.assertEqual((t["checked"], t["labels"]), (False, []))

    def test_a_deadline_ask_needs_a_deadline(self):
        self.task("1")
        with mock.patch.object(sys, "argv", ["hermes-asks.py", "add", "deadline", "1"]), self.assertRaises(SystemExit):
            self.asks.main()
        self.assertEqual(self.cards(), [], "the list can still be read")


if __name__ == "__main__":
    unittest.main()
