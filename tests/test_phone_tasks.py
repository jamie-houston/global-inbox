"""The phone gets your tasks: `adapters/tasks_dashboard.py` against a stand-in for the dashboard,
`core/feed.py` on what it read, and the same tasks through the real `task-session cards` of the Mac. Made-up words only."""
import contextlib
import datetime
import io
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from paths import ROOT  # noqa: F401
import practice_lock
import test_phone_projects
from adapters import tasks_dashboard
from core import feed, one_view

practice_lock.require()

ts = test_phone_projects.ts
TODAY = datetime.date.today().isoformat()
TOMORROW = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
LATER = (datetime.date.today() + datetime.timedelta(days=9)).isoformat()
ALLOWED = {"id", "title", "state", "under", "area", "context", "minutes", "priority", "due", "deadline", "step", "recurring", "asleep", "request"}


def task(ident, **more):
    """As `what-now.py board` gives one, every field with words in it."""
    return {"id": ident, "title": f"Task {ident}", "under": None, "area": "home", "context": None, "minutes": None, "priority": 4, "due": None,
            "deadline": None, "step": False, "recurring": False, "asleep": None, "n": int(ident[1:]), "topics": ["Wombat"], "source": "todoist",
            "description": "Zanzibar", "fields": {"account": "Quokka"}, "labels": ["Kakapo"], "note": "Numbat", "folder": "areas/Bilby",
            "project": "Tapir", "target": "Okapi", "pinned": True, "important": True, "status": "Dingo", **more}


def board(**columns):
    return {"columns": {"backlog": [], "todo": [], "doing": [], "waiting": [], "done": [], **columns}, "today": TODAY, "notes": {"shed": True, "old": False}}


def read(columns, **more):
    """What the adapter would hand on for this board."""
    b = board(**columns)
    return {"at": time.time(), "failed": False, "reading": False, "today": TODAY, "notes": b["notes"], "link": "https://example.invalid/", "words": "Open",
            "list": tasks_dashboard.listed(b), **more}


class Dashboard(unittest.TestCase):
    def serve(self, *replies):
        """Each GET takes the next reply, the last for good: a board, or a code."""
        left, self.asked = list(replies), []
        asked = self.asked

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                asked.append(self.path)
                got = left.pop(0) if len(left) > 1 else left[0]
                data = json.dumps(got).encode()
                self.send_response(got if isinstance(got, int) else 200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return tasks_dashboard.Tasks(server.server_port)

    def settled(self, tasks):
        for _ in range(500):
            got = tasks.read()
            if not got["reading"]:
                return got
            time.sleep(0.01)
        self.fail("never read")

    def test_6_only_the_listed_fields_leave_the_adapter(self):
        tasks = self.serve(board(todo=[task("t1", request="Pip", under="shed")], done=[task("t2")]))
        got = self.settled(tasks)
        self.assertEqual([t["id"] for t in got["list"]], ["t1"])
        self.assertEqual(set(got["list"][0]), ALLOWED)
        said = json.dumps(got)
        for word in ("Zanzibar", "Quokka", "Kakapo", "Numbat", "Bilby", "Tapir", "Okapi", "Dingo", "Wombat"):
            self.assertNotIn(word, said)
        self.assertEqual(self.asked, ["/api/board"])

    def test_a_title_that_looks_like_a_password_is_not_sent_on(self):
        tasks = self.serve(board(todo=[task("t1", title="Router password: hunter2hunter"), task("t2", request="pin: 884422")]))
        got = self.settled(tasks)["list"]
        self.assertEqual((got[0]["title"], got[1]["request"]), (tasks_dashboard.SECRET, tasks_dashboard.SECRET))

    def test_they_come_in_rank_order_across_the_columns(self):
        got = self.settled(self.serve(board(todo=[task("t3"), task("t1")], doing=[task("t2")])))
        self.assertEqual([(t["id"], t["state"]) for t in got["list"]], [("t1", "todo"), ("t2", "doing"), ("t3", "todo")])

    def test_it_is_asked_at_most_once_a_minute_and_never_holds_up_the_caller(self):
        tasks = self.serve(board(todo=[task("t1")]))
        first = tasks.read()
        self.assertEqual((first["at"], first["list"], first["reading"]), (None, [], True))
        self.settled(tasks)
        for _ in range(5):
            tasks.read()
        self.assertEqual(len(self.asked), 1)
        tasks.asked -= 61
        tasks.read()
        self.settled(tasks)
        self.assertEqual(len(self.asked), 2)

    def test_7_a_reading_that_fails_leaves_the_last_list_and_its_time(self):
        tasks = self.serve(board(todo=[task("t1")]), 502)
        before = self.settled(tasks)
        tasks.asked -= 61
        with contextlib.redirect_stderr(io.StringIO()) as said:
            tasks.read()
            after = self.settled(tasks)
        self.assertEqual((after["failed"], after["at"], after["list"]), (True, before["at"], before["list"]))
        self.assertNotIn("Task t1", said.getvalue())

    def test_7_nothing_listening_is_a_failed_reading(self):
        tasks = tasks_dashboard.Tasks(1)
        with contextlib.redirect_stderr(io.StringIO()):
            got = self.settled(tasks)
        self.assertEqual((got["failed"], got["at"]), (True, None))


class Numbers(unittest.TestCase):
    def phone(self, shown=(), **columns):
        return feed.first_level([], list(shown), board=read(columns))

    def needs(self, got):
        return sorted(i for l in got["lines"] for i in l["ids"])

    def test_what_is_due_and_what_is_a_step_is_in_the_number_from_to_do_and_doing_only(self):
        got = self.phone(todo=[task("t1", due=TODAY), task("t2", due=TOMORROW), task("t3", deadline=TOMORROW), task("t4", step=True),
                               task("t5", due=TODAY, asleep=int(time.time() * 1000) + 60000), task("t6", due=LATER)],
                         doing=[task("t7", due=TODAY)], waiting=[task("t8", due=TODAY)], backlog=[task("t9", deadline=TODAY)])
        self.assertEqual(self.needs(got), ["t:t1", "t:t3", "t:t4", "t:t7"])
        by = {t["id"]: t for t in got["tasks"]["list"]}
        self.assertEqual({i for i, t in by.items() if t["due_now"]}, {"t1", "t3", "t5", "t7", "t8", "t9"})

    def test_due_first_then_in_progress_then_by_rank(self):
        got = self.phone(todo=[task("t1"), task("t4", due=TODAY)], doing=[task("t3")], backlog=[task("t2")])
        self.assertEqual([t["id"] for t in got["tasks"]["list"]], ["t4", "t3", "t1", "t2"])

    def test_a_card_that_waits_for_a_reply_or_is_put_off_is_not_in_the_number(self):
        cards = [{"id": "a", "project": "shed"}, {"id": "b", "project": "shed", "waiting": True}, {"id": "c", "project": "shed", "until": time.time() + 60}]
        got = self.phone(cards)
        self.assertEqual(self.needs(got), ["a"])

    def test_a_card_says_it_waits_when_the_person_spoke_last_within_a_day(self):
        now = time.time()
        said = lambda kind, ago: [{"kind": kind, "text": "x", "at": now - ago}]
        card = {"id": "a", "at": now - 2 * feed.DAY, "until": 0}
        waits = lambda thread: feed.card_row(card, "mac", thread, now)["waiting"]
        self.assertEqual([waits(said("discuss", 60)), waits(said("discuss", feed.DAY + 60)), waits(said("reply", 60)), waits([])], [True, False, False, False])

    def test_the_labels_are_named_as_the_macs_and_an_active_note_has_its_line(self):
        got = self.phone(todo=[task("t1", under="credit-cards"), task("t2", under="shed")])
        by = {l["project"]: l for l in got["lines"]}
        self.assertEqual((by["credit-cards"]["name"], by["credit-cards"]["state"], by["shed"]["name"]), ("Credit cards", "tasks", "shed"))
        self.assertNotIn("old", by)
        self.assertEqual(self.phone()["lines"][0]["state"], "nothing")

    def test_before_the_first_reading_the_cards_are_as_before(self):
        got = feed.first_level([], [{"id": "a", "project": "my-shed"}], board={**read({}), "at": None, "list": []})
        self.assertEqual([(l["project"], l["name"], l["ids"]) for l in got["lines"]], [("my-shed", "my-shed", ["a"])])
        self.assertNotIn("tasks", feed.first_level([], []))


class SameAsMac(test_phone_projects.Base):
    """Criterion 5: the same made-up board through `task-session cards` and through the phone's lines."""

    def test_5_the_mac_and_the_phone_have_the_same_tasks_per_line_and_the_same_number(self):
        notes = ts.project_notes()
        label = next(p["label"] or p["name"] for p in notes)
        asleep = int(time.time() * 1000) + 3600000
        columns = {"todo": [task("t1", due=TODAY, under=label), task("t2", under=label), task("t3", step=True, area="work"), task("t4", due=TODAY, asleep=asleep),
                            task("t5", deadline=TOMORROW, under="credit-cards", area="financial")],
                   "doing": [task("t6", due=TODAY, under=label)], "waiting": [task("t7", due=TODAY, area="family")], "backlog": [task("t8", deadline=TODAY)]}
        there = board(**columns)
        for items in there["columns"].values():
            for t in items:
                t.update(description="", fields={}, topics=[], note=None, project=None, labels=[])
        there["notes"] = {p["label"] or p["name"]: p["status"] in ("active", "warm") for p in notes}
        self.addCleanup(setattr, ts, "hermes", ts.hermes)
        ts.hermes = lambda *a, **k: json.dumps(there) if a[0] == "what-now.py" else "[]"
        data = ts.cards()
        every = {t["id"]: t for name, items in ts.load_cache()["tasks"]["columns"].items() if name != "done" for t in items}
        mac = ts.left_side([], every, data)
        got = feed.first_level([], [], board={**read({}), "notes": there["notes"], "list": tasks_dashboard.listed(there)})
        of = lambda lines: {(l["project"], l["area"]): (l["name"], l["state"], l["tasks"], l["needs"], sorted(l["ids"])) for l in lines}
        self.assertEqual(of(got["lines"]), of(mac))
        self.assertEqual(sum(l["needs"] for l in got["lines"]), data["front_desk"]["needs"])
        self.assertEqual(data["front_desk"]["needs"], 4)


if __name__ == "__main__":
    unittest.main()
