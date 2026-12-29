#!/usr/bin/env python3
"""What the Tasks pane's add box is told. Run: python3 tests/hermes/test_capture_status.py"""
import http.server
import importlib.util
import sys
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
import made_up_private  # noqa: E402
made_up_private.write(timezone="America/Matamoros")  # the times below are written for it
sys.path[:0] = [str(HERE), str(HERE / "alerts")]
http.server.ThreadingHTTPServer.serve_forever = lambda self: None  # the module serves on import
http.server.ThreadingHTTPServer.__init__ = lambda self, *a: None
spec = importlib.util.spec_from_file_location("server", HERE / "dashboard-server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)

TODAY = date(2026, 12, 19)


def task(labels=("capture", "via-dashboard"), done=False, due=None, project=made_up_private.SETTINGS["todoist_areas"]["home"], content="fix the gate"):
    return {"content": content, "labels": list(labels), "checked": done, "project_id": project,
            "due": due and {"date": due}, "added_at": "2026-12-19T18:00:30.000000Z"}  # 12:00 in Chicago


PROJECTS = {"hass": "Home assistant", "porch-lights": "Porch Lights"}


def said(t, log=""):
    r = server.capture_status(t, log, TODAY, PROJECTS)
    return r["text"] if r["sorted"] else None


class CaptureStatus(unittest.TestCase):
    def test_not_sorted_yet(self):
        self.assertIsNone(said(task()))
        self.assertIsNone(said(task(done=True)))  # completed, log line not written yet

    def test_backlog_task_left_open(self):
        self.assertEqual(said(task(["backlog", "home"])), "In the Home backlog: no date, so it is not on today’s list")

    def test_backlog_through_the_drain_log(self):
        for where in ("Home backlog (undated, id x)", "Todoist backlog task (Home, @home m.60, undated)"):
            log = f'- 2026-12-19 12:02 — "fix the gate" → {where} [drain]\n'
            self.assertEqual(said(task(done=True), log), "In the Home backlog: no date, so it is not on today’s list")

    def test_a_project_label_names_the_project_too(self):
        self.assertEqual(said(task(["backlog", "hass"])),
                         "In the Home backlog, Home assistant: no date, so it is not on today’s list")
        self.assertEqual(said(task(["hass"], due="2026-12-20")), "On your list: Home, Home assistant, due tomorrow")
        self.assertEqual(said(task(["hass"])), "On your list: Home, Home assistant, no date")

    def test_the_project_in_the_drain_log(self):
        # a line as the drain writes it, in local time; the task's own time is UTC
        words = ("Look for a brighter (outdoor) lamp instead of the old (indoor) lamp")
        log = (f'- 2026-12-20 10:42 — "{words}" → Home backlog (hass, @online, m.30; Todoist backlog task '
               "6AmadeUpTaskId01; capture completed)\n")
        t = {**task(done=True, content=words), "added_at": "2026-12-20T16:40:00.000000Z"}
        self.assertEqual(said(t, log), "In the Home backlog, Home assistant: no date, so it is not on today’s list")

    def test_dated(self):
        self.assertEqual(said(task(["home"], due="2026-12-20")), "On your list: Home, due tomorrow")
        self.assertEqual(said(task(["home"], due="2026-12-19T17:00:00")), "On your list: Home, due today at 17:00")
        self.assertEqual(said(task(["home"], due="2026-12-25T23:00:00Z")), "On your list: Home, due Fri Dec 25 at 17:00")

    def test_needs_triage(self):
        self.assertEqual(said(task(["needs-triage"], project="inbox")), "Needs a look: in the Inbox")

    def test_the_phones_page_is_told_more_and_the_pane_the_same(self):
        t = task(["needs-triage", "capture"][:1], project="inbox", content="how long does it dry")
        r = server.capture_status(t, "", TODAY, PROJECTS)
        self.assertEqual((r["text"], r["look"], "asks" in r), ("Needs a look: in the Inbox", True, False))  # the line isn't written yet
        for line, asks in (("needs-triage (undated) — asks: Do you want this answered, or kept as a task? [drain]", "Do you want this answered, or kept as a task?"),
                           ("needs-triage (undated question, not a \"question\"-prefixed capture) [drain]", "undated question, not a \"question\"-prefixed capture")):
            log = f'- 2026-12-19 12:02 — "how long does it dry" → {line}\n'
            self.assertEqual(server.capture_status(t, log, TODAY, PROJECTS)["asks"], asks)
            self.assertEqual(said({**t, "checked": True}, log), "Done")  # closed in Todoist
        q = server.capture_status(task(["question"], done=True), "", TODAY, PROJECTS)
        self.assertEqual((q["text"], q["answering"]), ("A question: the answer goes to your phone and the dashboard", True))
        q = server.capture_status(task(["question"], done=True), "", TODAY, PROJECTS, "About an hour.")
        self.assertEqual((q["answer"], "answering" in q), ("About an hour.", False))

    def test_a_date_told_to_the_phones_page_stays_true(self):
        """That reply is kept for a week, so it names the day."""
        page = ["home", "via-page"]
        self.assertEqual(said(task(page, due="2026-12-20")), "On your list: Home, due Sun Dec 20")
        self.assertEqual(said(task(page, due="2026-12-19T17:00:00")), "On your list: Home, due Sat Dec 19 at 17:00")
        log = '- 2026-12-19 12:02 — "fix the gate" → Todoist Home p3 (due today 17:00, reminder set) [fast]\n'
        r = server.capture_status(task(page, done=True), log, TODAY, PROJECTS)  # filed, then ticked off before the page asked
        self.assertEqual(r, {"sorted": False, "text": "", "closed": "Done"})

    def test_closed_or_deleted_with_no_line_in_the_log(self):
        """Reviews 4 and 8."""
        closed = lambda t: server.capture_status(t, "", TODAY, PROJECTS).get("closed")
        self.assertIsNone(closed(task()))
        self.assertEqual(closed(task(done=True)), "Done")
        self.assertEqual(closed({**task(), "is_deleted": True}), "Deleted")
        self.assertEqual(closed({**task(["question"]), "is_deleted": True}), "Deleted")

    def test_a_task_that_is_gone_altogether(self):
        def gone(*a, **k):
            raise urllib.error.HTTPError("u", 404, "Not Found", {}, None)

        with mock.patch.object(server.taskstore, "http", gone), mock.patch.object(server.taskstore, "key", lambda: "k"):
            self.assertEqual(server.captured("1"), {"sorted": False, "text": "", "closed": "Deleted"})

    def test_filed_by_hand_with_the_label_still_on(self):
        """Review 5."""
        r = server.capture_status(task(["needs-triage", "via-page"]), "", TODAY, PROJECTS)
        self.assertEqual((r["text"], "look" in r), ("On your list: Home, no date", False))

    def test_xyz_and_question(self):
        self.assertEqual(said(task(["acme"])), "On your work-laptop list (Work)")
        self.assertIn("A question", said(task(["question"], done=True)))

    def test_filed_elsewhere(self):
        log = '- 2026-12-19 12:02 — "fix the gate" → resources/home/Gate.md (reference) [drain]\n'
        self.assertEqual(said(task(done=True), log), "Sorted: resources/home/Gate.md (reference)")

    def test_an_older_line_with_the_same_words_is_ignored(self):
        self.assertIsNone(said(task(done=True), '- 2026-12-19 11:59 — "fix the gate" → Home backlog\n'))


if __name__ == "__main__":
    unittest.main()
