"""The buttons on a task on the phone: `adapters/tasks_dashboard.py` against a stand-in for the
dashboard, for what it refuses; and against the real dashboard and `todoist-ops.py` on a made-up Todoist, each button beside the Mac's own
command on the same task. The page's lock is `test_gi_page.py`'s. Made-up words only."""
import copy
import datetime
import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from paths import ROOT
import practice_hermes as ph
import practice_lock
import shapes
import test_shapes
from adapters import tasks_dashboard
from core import cards, one_view

practice_lock.require()

TODAY = datetime.date.today().isoformat()
TOMORROW = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
NEXT_WEEK = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
YESTERDAY = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
WORDS = ("done", "doing", "off", "snooze", "wait", "backlog", "due", "context", "do-it", "not-now", "cant", "back")


def task(ident, **more):
    return {"id": ident, "title": f"Task {ident}", "under": None, "area": "home", "context": None, "minutes": None, "priority": 4, "due": None,
            "deadline": None, "step": False, "recurring": False, "asleep": None, "n": int(ident[1:]), **more}


class Refusals(unittest.TestCase):
    """A stand-in for the dashboard: its board, and every POST written down."""

    def setUp(self):
        self.columns = {"todo": [task("t1"), task("t2", recurring=True, due=TODAY), task("t3", step=True), task("t4", request="Pip"),
                                 task("t5", due=TODAY), task("t6", area="inbox")],
                        "doing": [task("t7")], "backlog": [task("t8")], "waiting": [task("t9")]}
        self.posts, self.reply, self.gets = [], (200, b"{}"), 0
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def send(self, code, data):
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                me.gets += 1
                self.send(200, json.dumps({"columns": copy.deepcopy(me.columns), "today": TODAY, "notes": {}}).encode())

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                me.posts.append((self.path, self.headers["X-Dash"], body))
                time.sleep(0.05)
                self.send(*me.reply)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.tasks = tasks_dashboard.Tasks(self.server.server_port)
        for _ in range(500):
            if self.tasks.read()["at"]:
                break
            time.sleep(0.01)
        self.n = 0

    def press(self, ident, do, value="", name=None):
        self.n += 1
        return self.tasks.press(ident, do, value, name or f"p{self.n}")

    def ids(self):
        return [t["id"] for t in self.tasks.read()["list"]]

    def test_13_an_id_that_isnt_in_the_last_list_is_refused(self):
        for ident in ("t99", "1", "t1 ", "T1", "../t1", "", "t1;rm", "*"):
            self.assertEqual(self.press(ident, "done"), (409, tasks_dashboard.GONE), ident)
        self.assertEqual(self.posts, [])

    def test_13_no_word_outside_the_list_and_no_word_that_doesnt_fit_the_task(self):
        for ident in self.ids():
            offered = one_view.buttons(next(t for t in self.tasks.read()["list"] if t["id"] == ident), time.time())
            for word in (*WORDS, "delete", "close", "reopen", "create", "DONE", "done ", "", "/api/tasks/done", "label"):
                if word not in offered:
                    self.assertEqual(self.press(ident, word), (409, tasks_dashboard.CANT), (ident, word))
        self.assertEqual(self.posts, [])

    def test_what_each_kind_of_task_is_offered(self):
        now = time.time()
        got = {t["id"]: one_view.buttons(t, now) for t in self.tasks.read()["list"]}
        self.assertEqual(got["t1"], ["done", "doing", "snooze", "backlog", "wait", "due", "context"])
        self.assertEqual(got["t2"], ["done", "doing", "snooze", "context"])  # recurring: no other date, no backlog
        self.assertNotIn("backlog", got["t3"])  # A step stays under its task
        self.assertEqual(got["t4"], list(one_view.REQUEST))
        self.assertNotIn("backlog", got["t5"])  # it has a date
        self.assertNotIn("backlog", got["t6"])  # the Inbox has no Backlog section
        self.assertEqual(got["t7"][:2], ["done", "off"])
        self.assertNotIn("backlog", got["t7"])
        self.assertEqual([w for w in ("snooze", "backlog", "due") if w in got["t8"]], [])
        self.assertNotIn("snooze", got["t9"])
        asleep = one_view.buttons(task("t1", state="todo", asleep=(now + 60) * 1000), now)
        self.assertEqual((asleep[:3], "snooze" in asleep), (["done", "doing", "back"], False))
        self.assertEqual([i for i, words in got.items() if "back" in words], ["t8", "t9"])
        self.assertEqual((got["t8"], got["t9"]), (["back", "done", "context"], ["done", "back", "wait", "due", "context"]))

    def test_the_page_hears_that_a_session_is_on_a_task_and_never_which(self):
        line = "Continue: mac 11111111-2222-3333-4444-555555555555 /home/x"
        self.columns = {"todo": [task("t1", description=f"Look at two.\n{line}"), task("t2", description="Continue: garden-helper"), task("t3", description="Continue the hedge"), task("t4"),
                                 task("t5", description=f"See private/Diary.md\n{line}"), task("t6", title="Read private/x.md", description=line), task("t7", description=f"obsidian://open?file=private%2Fx\n{line}")]}
        self.assertEqual(self.press("t99", "done")[0], 409)
        with self.tasks.lock:
            begun = self.tasks.begin()
        self.tasks.fetch(begun)
        got = {t["id"]: t for t in self.tasks.read()["list"]}
        self.assertEqual({i: t.get("session", "nothing") for i, t in got.items()}, {"t1": True, "t2": True, "t3": "nothing", "t4": "nothing", "t5": "nothing", "t6": "nothing", "t7": "nothing"})
        for word in ("Continue", "11111111", "garden-helper", "/home/x"):
            self.assertNotIn(word, json.dumps(got))
        self.assertNotIn("doing", one_view.buttons(got["t1"], time.time()))  # nor I'm on it: a session is

    def test_a_dashboard_older_than_bring_it_back_refuses_it_with_words(self):
        self.reply = (404, b'{"error": "unknown route"}')
        code, text = self.press("t9", "back")
        self.assertEqual((code, text[:9]), (502, "Not done."))
        self.assertIn("t9", self.ids())

    def test_13_a_value_that_doesnt_fit_is_refused(self):
        for ident, word, value in [
                ("t1", "done", TODAY), ("t2", "done", ""), ("t2", "done", YESTERDAY), ("t2", "done", "today"),
                ("t1", "doing", "todo"), ("t1", "snooze", ""), ("t1", "snooze", "year"), ("t1", "snooze", "3600"), ("t1", "backlog", "x"),
                ("t1", "wait", ""), ("t1", "wait", YESTERDAY), ("t1", "wait", "tomorrow"), ("t1", "wait", "2030-1-1"), ("t1", "wait", f"{TOMORROW} 10:00"),
                ("t1", "wait", "20300101"), ("t1", "due", ""), ("t1", "due", YESTERDAY), ("t1", "due", "every day"), ("t1", "due", "monday"),
                ("t9", "back", "x"), ("t1", "context", ""), ("t1", "context", "waiting"), ("t1", "context", "backlog"), ("t1", "context", "agent"), ("t4", "do-it", "x")]:
            self.assertEqual(self.press(ident, word, value), (409, tasks_dashboard.CANT), (ident, word, value))
        self.assertEqual(self.posts, [])

    def test_each_word_asks_the_dashboard_for_its_own_thing(self):
        for ident, word, value, path, body in [
                ("t1", "doing", "", "/api/tasks/move", {"id": "t1", "to": "doing"}), ("t7", "off", "", "/api/tasks/move", {"id": "t7", "to": "todo"}),
                ("t1", "snooze", "day", "/api/tasks/snooze", {"id": "t1", "when": "day"}), ("t1", "backlog", "", "/api/tasks/not-now", {"id": "t1"}),
                ("t9", "back", "", "/api/tasks/back", {"id": "t9"}),
                ("t1", "wait", TODAY, "/api/tasks/waiting", {"id": "t1", "date": TODAY}),
                ("t1", "due", "week", "/api/tasks/set", {"id": "t1", "what": "due", "value": "week"}),
                ("t1", "context", "phone", "/api/tasks/set", {"id": "t1", "what": "context", "value": "phone"}),
                ("t4", "not-now", "", "/api/request", {"id": "4", "action": "not-now"}), ("t2", "done", TODAY, "/api/tasks/close", {"id": "t2", "was": TODAY}),
                ("t3", "done", "", "/api/tasks/done", {"id": "t3"})]:
            del self.posts[:]
            self.assertEqual(self.press(ident, word, value), (200, "Done."), word)
            self.assertEqual(self.posts, [(path, "1", body)])

    def test_11_a_press_sent_twice_is_done_once_also_at_the_same_time(self):
        out = []
        threads = [threading.Thread(target=lambda: out.append(self.tasks.press("t5", "done", "", "same"))) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(out, [(200, "Done.")] * 5)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(self.tasks.press("t1", "done", "", "same"), (409, tasks_dashboard.CANT))  # the name belongs to that press
        self.assertEqual(len(self.posts), 1)

    def test_the_list_is_read_anew_after_a_press_and_a_closed_task_is_gone_even_if_it_cant_be(self):
        before = self.gets
        self.columns["doing"].append(self.columns["todo"].pop(0))
        self.assertEqual(self.press("t1", "doing"), (200, "Done."))
        self.assertEqual(self.gets, before + 1)
        self.assertEqual(next(t for t in self.tasks.read()["list"] if t["id"] == "t1")["state"], "doing")
        self.columns = None  # the next reading fails
        self.assertEqual(self.press("t5", "done"), (200, "Done."))
        self.assertNotIn("t5", self.ids())
        self.assertIn("t1", self.ids())

    def test_a_reading_that_began_before_a_press_doesnt_bring_the_task_back(self):
        with self.tasks.lock:
            old = self.tasks.begin()
        stale = copy.deepcopy(self.columns)
        self.columns["todo"] = [t for t in self.columns["todo"] if t["id"] != "t5"]
        self.assertEqual(self.press("t5", "done"), (200, "Done."))
        self.columns = stale
        self.tasks.fetch(old)
        self.assertNotIn("t5", self.ids())

    def test_a_press_that_isnt_taken_says_why_without_ids_and_can_be_sent_again(self):
        inner = json.dumps({"op": "wait", "error": "t6X9abcdef: it recurs; a follow-up date would drop the recurrence"})
        self.reply = (502, json.dumps({"error": inner}).encode())
        self.assertEqual(self.press("t1", "wait", TOMORROW, "a"), (502, "Not done: it recurs; a follow-up date would drop the recurrence"))
        for data in (b"nonsense", b'{"error": "Traceback"}', json.dumps({"error": json.dumps({"error": "password: hunter2"})}).encode()):
            self.reply = (500, data)
            code, text = self.press("t1", "wait", TOMORROW, "a")
            self.assertEqual(code, 502)
            self.assertNotIn("hunter2", text)
        self.assertIn("t1", self.ids())
        self.reply = (200, b"{}")
        self.assertEqual(self.press("t1", "wait", TOMORROW, "a"), (200, "Done."))

    def test_with_the_dashboard_down_nothing_is_said_done(self):
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(self.press("t1", "doing"), (502, "Not done. Hermes's dashboard is down."))

    def test_the_places_and_the_times_are_the_same_everywhere(self):
        with open(f"{ROOT}/bin/task-session", encoding="utf-8") as f:
            self.assertIn(f"CONTEXTS = {one_view.PLACES!r}".replace("'", '"'), f.read())
        with open(f"{ROOT}/hermes/todoist-ops.py", encoding="utf-8") as f:
            self.assertIn(f"PLACES = {one_view.PLACES!r}".replace("'", '"'), f.read())
        self.assertEqual(tuple(cards.SNOOZE), tasks_dashboard.SNOOZE)


INBOX, HOME = "made-inbox", ph.MADE_SETTINGS["todoist_areas"]["home"]


def made(ident, content, labels=(), **more):
    return {"id": ident, "content": content, "labels": list(labels), "project_id": HOME, **more}


class SameAsMac(unittest.TestCase):
    """Criterion 10: the same made-up task, once by the Mac's command and once by the phone's button, leaves the same labels, date and place."""

    @classmethod
    def setUpClass(cls):
        cls.made = test_shapes.Made(None)
        with open(f"{cls.made.root}/todoist.json", encoding="utf-8") as f:
            state = json.load(f)
        due = {"date": TODAY, "string": TODAY, "is_recurring": False}
        state["tasks"] = {t["id"]: {**ph.BLANK, **t} for t in (
            made("7001", "Paint the shed", ["computer", "m.30"]),
            made("7002", "Sort the nails", ["doing", "home"]),
            made("7003", "Oil the hinge", ["phone"], due=due),
            made("7004", "Water the fern", ["home"], due={**due, "is_recurring": True, "string": "every day"}),
            made("7005", "Look at gutters", ["backlog", "home"]),
            made("7006", "Pip asks for tape", ["via-family", "needs-triage"], description="From: Pip", project_id=INBOX),
            made("7007", "Clean the pond", ["home"], due={**due, "is_recurring": True, "string": "every week"}),
            made("7008", "Lift the pump", ["home"], parent_id="7007", child_order=1),
            made("7009", "Wash the mats", ["backlog", "home"], due={**due, "is_recurring": True, "string": "every month"}),
            made("7010", "Wait for glue", ["waiting", "home"], due={"date": TOMORROW, "string": TOMORROW, "is_recurring": False}),
            made("7011", "Build a bench", ["backlog", "home"]),
            made("7012", "Buy the wood", ["errands"], parent_id="7011", child_order=1),
            made("7013", "Hang the shelf", ["waiting"]),
            made("7014", "Find the drill", parent_id="7013", child_order=1))}
        cls.start = state
        env = {**cls.made.env}
        cls.dash = subprocess.Popen([sys.executable, f"{cls.made.root}/.hermes/scripts/dashboard-server.py"], env=env, cwd=cls.made.root,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", cls.made.dash), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.dash.terminate()
        cls.dash.wait()
        cls.made.stop()

    def reset(self):
        with open(f"{self.made.root}/todoist.json", "w", encoding="utf-8") as f:
            json.dump(self.start, f)
        for name in ("snooze.json",):
            if os.path.exists(f"{self.made.root}/.hermes/state/{name}"):
                os.remove(f"{self.made.root}/.hermes/state/{name}")

    def after(self):
        """Of every task what a button can change, and the snoozes (task id -> until, ms)."""
        with open(f"{self.made.root}/todoist.json", encoding="utf-8") as f:
            tasks = json.load(f)["tasks"]
        try:
            with open(f"{self.made.root}/.hermes/state/snooze.json", encoding="utf-8") as f:
                asleep = json.load(f)
        except FileNotFoundError:
            asleep = {}
        return {i: (sorted(t["labels"]), (t.get("due") or {}).get("date"), t["project_id"], t.get("section_id"), t["checked"]) for i, t in tasks.items()}, asleep

    def mac(self, *args):
        self.reset()
        r = self.made.run([sys.executable, f"{ROOT}/bin/task-session", *args])
        self.assertEqual(r.returncode, 0, f"{args}: {r.stdout}{r.stderr}")
        return self.after()

    def phone(self, ident, do, value="", ok=True, reset=True):
        if reset:
            self.reset()
            self.tasks = tasks_dashboard.Tasks(self.made.dash)
            for _ in range(2000):
                if self.tasks.read()["at"]:
                    break
                time.sleep(0.01)
        code, text = self.tasks.press(ident, do, value, f"{ident}{do}{value}{time.monotonic()}")
        self.assertEqual(code == 200, ok, text)
        return self.after() if ok else text

    def same(self, mac, ident, do, value=""):
        began = time.time()
        theirs, ours = self.mac(*mac), self.phone(ident, do, value)
        # "in an hour" or "in a week" counts from its own press, so the two differ by the time between the presses, and by no more
        apart = (time.time() - began) * 1000 + 1
        self.assertEqual((ours[0], sorted(ours[1])), (theirs[0], sorted(theirs[1])), do)
        for task, until in ours[1].items():
            self.assertAlmostEqual(until, theirs[1][task], delta=apart, msg=do)
        self.assertNotEqual(ours, (self.unchanged(), {}), f"{do} changed nothing")

    def unchanged(self):
        self.reset()
        return self.after()[0]

    def test_a_mock_up_and_its_kept_copy_run_apart_from_the_dashboard(self):
        """Their scripts could else read everything here and press every button. `sandbox` without `allow-same-origin` is what does it."""
        walls = {}
        for name in ("mockup-shed", "kept-0123456789ab", "tasks"):
            with open(f"{self.made.root}/dashboard/{name}.html", "a", encoding="utf-8"):
                pass
            with urllib.request.urlopen(f"http://127.0.0.1:{self.made.dash}/{name}.html", timeout=10) as r:
                walls[name] = r.headers["Content-Security-Policy"]
        self.assertIsNone(walls.pop("tasks"))
        for wall in walls.values():
            self.assertRegex(wall, r"\Asandbox .*allow-scripts")
            self.assertNotIn("same-origin", wall)
        self.assertEqual(len(walls), 2)

    def test_10_each_button_does_what_the_macs_does(self):
        self.same(["done", "t7001"], "t7001", "done")
        self.same(["doing", "t7001"], "t7001", "doing")
        for ident in ("t7005", "t7009", "t7010", "t7012", "t7014"):  # out of the backlog, or done waiting; its date stays. The last two are steps: the task they are of comes back
            self.same(["bring-back", ident], ident, "back")
        self.same(["doing", "t7002", "--off"], "t7002", "off")
        for when in ("hour", "day", "week", "month"):
            self.same(["snooze", "t:t7001", when], "t7001", "snooze", when)
        self.same(["waiting", "t7001", TOMORROW], "t7001", "wait", TOMORROW)
        self.same(["not-now", "t7001"], "t7001", "backlog")
        for word, date in (("today", TODAY), ("tomorrow", TOMORROW), ("week", NEXT_WEEK)):
            self.same(["set", "t7001", "due", date], "t7001", "due", word)
        self.same(["set", "t7001", "due", NEXT_WEEK], "t7001", "due", NEXT_WEEK)
        self.same(["set", "t7003", "due", "none"], "t7003", "due", "none")
        self.same(["set", "t7001", "context", "errands"], "t7001", "context", "errands")
        for action in one_view.REQUEST:
            self.same(["request", "t7006", action], "t7006", action)

    def test_bring_back_ends_a_put_off_and_an_older_list_says_there_is_nothing_to_bring(self):
        for way in (lambda: self.made.run([sys.executable, f"{ROOT}/bin/task-session", "bring-back", "t7001"]), lambda: self.tasks.press("t7001", "back", "", f"b{time.monotonic()}")):
            before = self.phone("t7001", "snooze", "week")
            self.assertIn("7001", "".join(before[1]))
            got = way()
            self.assertTrue(got[0] == 200 if isinstance(got, tuple) else got.returncode == 0, got)
            self.assertEqual((self.after()[0], {i: u for i, u in self.after()[1].items() if u > time.time() * 1000}), (before[0], {}))
        self.phone("t7010", "back")
        with self.tasks.lock:  # A list a minute old: brought back on the other screen since
            next(t for t in self.tasks.got["list"] if t["id"] == "t7010")["state"] = "waiting"
        self.assertIn("Not done", self.phone("t7010", "back", ok=False, reset=False))

    def test_a_step_comes_back_with_the_task_it_is_of_and_a_done_one_is_left_alone(self):
        for step, whole in (("t7012", "7011"), ("t7014", "7013")):
            labels = self.phone(step, "back")[0][whole][0]
            self.assertEqual([l for l in labels if l in ("backlog", "waiting")], [])
            self.assertEqual({t["id"]: t["state"] for t in self.tasks.read()["list"]}[step], "todo")
        self.reset()
        with open(f"{self.made.root}/todoist.json", encoding="utf-8") as f:
            state = json.load(f)
        state["tasks"]["7010"]["checked"] = True  # done in Todoist since the page was drawn
        with open(f"{self.made.root}/todoist.json", "w", encoding="utf-8") as f:
            json.dump(state, f)
        before = self.after()
        self.assertIn("done already", self.phone("t7010", "back", ok=False, reset=False))
        self.assertEqual(self.after(), before)

    def test_what_the_mac_put_off_and_the_phone_brought_back_shows_on_the_mac(self):
        off = lambda: [h["id"] for h in json.loads(self.made.run([sys.executable, f"{ROOT}/bin/task-session", "cards"]).stdout)["snoozed"] if h["kind"] == "task"]
        self.phone("t7001", "doing")  # the page has a list
        self.assertEqual(self.made.run([sys.executable, f"{ROOT}/bin/task-session", "snooze", "t:t7001", "week"]).returncode, 0)
        self.assertEqual(off(), ["t:t7001"])
        with self.tasks.lock:
            begun = self.tasks.begin()
        self.tasks.fetch(begun)
        self.phone("t7001", "back", reset=False)
        self.assertEqual(off(), [])

    def test_every_button_the_phone_is_given_is_taken(self):
        value = {"snooze": "day", "wait": TOMORROW, "due": "week", "context": "phone"}
        self.phone("t7001", "doing")
        rows = {t["id"]: one_view.buttons(t, time.time()) for t in self.tasks.read()["list"]}
        self.assertEqual(sorted(rows), sorted(f"t{i}" for i in self.start["tasks"] if i not in ("7007", "7011", "7013")))  # A step stands for each of those
        for ident, words in {tuple(w): (i, w) for i, w in rows.items()}.values():  # tasks with the same buttons are one case
            for do in words:
                with self.subTest(ident, do=do):
                    if ident == "t7001":
                        self.phone(ident, "doing")
                    due = next((t.get("due") or t.get("repeats_on") for t in self.tasks.got["list"] if t["id"] == ident and (t.get("recurring") or t.get("repeats_on"))), None)
                    self.phone(ident, do, (due or "") if do == "done" else value.get(do, ""), reset=ident != "t7001")

    def test_10_done_on_what_repeats_without_a_date_of_its_own_or_a_shown_one(self):
        self.same(["done", "t7008"], "t7008", "done", TODAY)  # A step: the date and "repeats" are its parent's
        self.same(["done", "t7009"], "t7009", "done", TODAY)  # in the backlog: its date isn't shown
        row = next(t for t in self.tasks.got["list"] if t["id"] == "t7001")
        self.assertNotIn("repeats_on", row)

    def test_check_knows_the_board_of_a_repeating_backlog_task(self):
        """`global-inbox check` holds the real board against its saved shape, and calls a field that isn't there BROKEN."""
        self.reset()
        board = self.made.json([sys.executable, f"{ROOT}/bin/task-session", "board"])
        self.assertIn("repeats_on", next(t for t in board["columns"]["backlog"] if t["id"] == "t7009"))
        shapes.check("task-session-board", board)

    def test_11_a_repeating_backlog_task_is_closed_for_one_date(self):
        self.reset()
        self.tasks = tasks_dashboard.Tasks(self.made.dash)
        for _ in range(2000):
            if self.tasks.read()["at"]:
                break
            time.sleep(0.01)
        with open(f"{self.made.root}/todoist.json", encoding="utf-8") as f:
            state = json.load(f)
        state["tasks"]["7009"]["due"]["date"] = TOMORROW  # closed since this list was read
        with open(f"{self.made.root}/todoist.json", "w", encoding="utf-8") as f:
            json.dump(state, f)
        self.assertEqual(self.phone("t7009", "done", TODAY, ok=False, reset=False), "Not done: its date has changed, so nothing was closed")
        self.assertFalse(self.after()[0]["7009"][4])

    def test_11_a_recurring_task_is_closed_for_one_date(self):
        out = self.phone("t7004", "done", TODAY)
        self.assertTrue(out[0]["7004"][4])
        # as Todoist has it after a close: open, due on its next date. A page that still shows today's must not close that one
        self.reset()
        self.tasks = tasks_dashboard.Tasks(self.made.dash)
        for _ in range(2000):
            if self.tasks.read()["at"]:
                break
            time.sleep(0.01)
        with open(f"{self.made.root}/todoist.json", encoding="utf-8") as f:
            state = json.load(f)
        state["tasks"]["7004"]["due"]["date"] = TOMORROW
        with open(f"{self.made.root}/todoist.json", "w", encoding="utf-8") as f:
            json.dump(state, f)
        said = self.phone("t7004", "done", TODAY, ok=False, reset=False)
        self.assertEqual(said, "Not done: its date has changed, so nothing was closed")
        self.assertFalse(self.after()[0]["7004"][4])

    def test_the_task_is_looked_at_again_before_it_loses_a_date(self):
        """The phone's list can be a minute old, as the Mac's."""
        for ident, do, value, change, why in (
                ("t7001", "backlog", "", {"due": {"date": TODAY, "is_recurring": False}}, "left as it is"),
                ("t7001", "backlog", "", {"labels": ["doing"]}, "left as it is"),
                ("t7001", "wait", TOMORROW, {"due": {"date": TODAY, "is_recurring": True}}, "recurs"),
                ("t7001", "due", "today", {"due": {"date": TODAY, "is_recurring": True}}, "recurs"),
                ("t7001", "due", "today", {"labels": ["backlog"]}, "backlog")):
            self.reset()
            self.tasks = tasks_dashboard.Tasks(self.made.dash)
            for _ in range(2000):
                if self.tasks.read()["at"]:
                    break
                time.sleep(0.01)
            with open(f"{self.made.root}/todoist.json", encoding="utf-8") as f:
                state = json.load(f)
            state["tasks"]["7001"].update(change)
            with open(f"{self.made.root}/todoist.json", "w", encoding="utf-8") as f:
                json.dump(state, f)
            before = self.after()
            self.assertIn(why, self.phone(ident, do, value, ok=False, reset=False), (do, change))
            self.assertEqual(self.after(), before)

    def test_the_dashboard_itself_refuses_what_isnt_one_of_these(self):
        self.reset()
        before = self.after()
        import http.client
        for path, body, headers in (
                ("/api/tasks/snooze", {"id": "t7001", "when": "year"}, {}), ("/api/tasks/snooze", {"id": "7001", "when": "hour"}, {}),
                ("/api/tasks/waiting", {"id": "t7001", "date": "soon"}, {}), ("/api/tasks/close", {"id": "t7001"}, {}),
                ("/api/tasks/set", {"id": "t7001", "what": "priority", "value": "1"}, {}), ("/api/tasks/set", {"id": "t7001", "what": "context", "value": "--add"}, {}),
                ("/api/tasks/set", {"id": "t7001", "what": "due", "value": "every day"}, {}), ("/api/tasks/not-now", {"id": "t7001 t7002"}, {}),
                ("/api/tasks/back", {"id": "t7001"}, {}), ("/api/tasks/back", {"id": "7010"}, {}), ("/api/tasks/back", {"id": "t7010"}, {"X-Dash": "0"}),
                ("/api/tasks/not-now", {"id": "t7001"}, {"X-Dash": "0"}), ("/api/tasks/set", {"id": "t7001", "what": "context", "value": "moon"}, {})):
            c = http.client.HTTPConnection("127.0.0.1", self.made.dash, timeout=30)
            c.request("POST", path, json.dumps(body), {"Content-Type": "application/json", "X-Dash": "1", **headers})
            self.assertGreaterEqual(c.getresponse().status, 400, (path, body))
            c.close()
        self.assertEqual(self.after(), before)


if __name__ == "__main__":
    unittest.main()
