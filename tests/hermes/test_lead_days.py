"""Deadlines show 7 days ahead: every script that sets or keeps a lead. No network.

    python3 tests/hermes/test_lead_days.py
"""
import atexit, contextlib, importlib.util, io, json, os, shutil, sys, tempfile, unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
import made_up_private  # noqa: E402,F401
sys.path.insert(0, str(HERE))
TMP = tempfile.mkdtemp()
atexit.register(shutil.rmtree, TMP, True)
os.environ["WHAT_NOW_VAULT"] = TMP
os.environ["RANK_STATE"] = os.path.join(TMP, "rank.json")
os.makedirs(os.path.join(TMP, "_hermes", "logs"))

TODAY = date(2026, 12, 22)


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rm = load("rank-mirror")
ops = rm.ops
gt = load("gmail-triage")
cp = load("cleanup-propose")


class Deadline(unittest.TestCase):
    """todoist-ops.py deadline: the start-by it writes."""

    def start(self, deadline, lead=None):
        task = {"id": "1", "content": "t", "labels": [], "due": None}
        with mock.patch.object(ops, "today", lambda: TODAY.isoformat()), \
             mock.patch.object(ops.wn, "http", lambda url, token, body=None: dict(task)):
            got = ops.op_deadline(SimpleNamespace(task_id="1", date=deadline, lead=lead, via="claude"), "x", True)
        return got["body"]["due_date"]

    def test_a_week_ahead(self):
        self.assertEqual(self.start("2027-01-20"), "2027-01-13")
        self.assertEqual(self.start("2026-12-29"), "2026-12-22")

    def test_nearer_than_a_week_starts_today(self):
        self.assertEqual(self.start("2026-12-25"), "2026-12-22")
        self.assertEqual(self.start("2026-12-22"), "2026-12-22")
        self.assertEqual(self.start("2026-12-20"), "2026-12-22")

    def test_a_lead_asked_for_is_kept_but_never_in_the_past(self):
        self.assertEqual(self.start("2027-01-20", lead=14), "2027-01-06")
        self.assertEqual(self.start("2027-01-20", lead=2), "2027-01-18")
        self.assertEqual(self.start("2026-12-30", lead=14), "2026-12-22")


class Callers(unittest.TestCase):
    def test_email_deadline(self):
        self.assertEqual(gt.start_by("2027-01-20", "2026-12-22"),
                         {"deadline": "2027-01-20", "due": "2027-01-13", "lead": 7})
        self.assertEqual(gt.start_by("2026-12-25", "2026-12-22"),
                         {"deadline": "2026-12-25", "due": "2026-12-22", "lead": 3})

    def test_a_rolled_deadline_gets_a_week_and_keeps_a_longer_lead(self):
        for due, want in (("2026-12-07", 7), ("2026-12-09", 7), ("2026-11-26", 14), (None, 7)):
            task = {"id": "1", "content": "t", "description": "cadence: monthly",
                    "due": due and {"date": due}, "deadline": {"date": "2026-12-10"}}
            asked = []
            with mock.patch.object(ops, "today", lambda: TODAY.isoformat()), \
                 mock.patch.object(ops, "op_deadline", lambda a, token, dry: asked.append(a.lead)), \
                 mock.patch.object(rm, "note", lambda line: None):
                rm.rot(task, "x", False, lambda line: None)
            self.assertEqual(asked, [want], due)

    def test_cleanup_proposals(self):
        def task(due):
            return {"content": "Pay it (by 1/20/27)", "labels": [], "due": due and {"date": due}}

        self.assertEqual(cp.mechanical(task("2027-01-18"), TODAY)[0]["lead"], 7)
        self.assertEqual(cp.mechanical(task("2027-01-01"), TODAY)[0]["lead"], 19)
        for given, want in ((2, 7), (21, 21)):
            row = {"kind": "judgment", "changes": {"deadline": "2027-01-20", "lead": given}}
            self.assertEqual(cp.clean(row, {"recurring": False})["changes"]["lead"], want)
        with mock.patch.object(cp, "datetime", FixedDay):
            self.assertIn("start-by 2027-01-13", cp.change_text({"deadline": "2027-01-20"}, {"labels": []}))
            self.assertIn("start-by 2026-12-22", cp.change_text({"deadline": "2026-12-25"}, {"labels": []}))


class FixedDay(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 22, 12, tzinfo=tz)


if __name__ == "__main__":
    unittest.main()
