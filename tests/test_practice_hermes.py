"""Practice, the Hermes half: a made-up capture becomes a task, shows in
`task-session board`, and is closed, all against made-up Todoist. Each try gets a fresh folder."""
import contextlib
import json
import os
import pwd
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

from paths import NOTES, made_up_settings, ROOT
import practice_hermes as ph
import practice_lock
import ready

from adapters import capture_dashboard

practice_lock.require()

REAL = pwd.getpwuid(os.getuid()).pw_dir
HERE = ROOT
MARK = "practice-shed-paint-gi36"
CAPTURE = {"id": "9001", "content": f"Remind me tomorrow at 9am to buy {MARK}", "labels": ["capture", "via-voice"]}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Practice(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hermes-try-", dir=os.environ["HOME"]) + "/h"  # `clean_up.py` takes the folder, with what stands beside this
        self.port, self.dash = free_port(), free_port()
        ph.build(self.root, self.port, self.dash, [CAPTURE])
        self.home = f"{self.root}-home"  # the Mac's side: task-session puts its own ~/.local/bin first on PATH
        made_up_settings(self.home)
        os.makedirs(f"{self.home}/.local/bin")
        ph.stand_in_ssh(f"{self.home}/.local/bin/ssh", self.root)
        self.server = subprocess.Popen([sys.executable, f"{HERE}/tools/practice_hermes.py", "serve", self.root, str(self.port)])
        self.addCleanup(lambda: (self.server.terminate(), self.server.wait()))
        ready.answers(self.port, self.server)
        self.env = {**os.environ, "HOME": self.home, "TMPDIR": os.environ["TMPDIR"],
                    "PATH": f"{self.home}/.local/bin:{os.path.dirname(sys.executable)}:/usr/bin:/bin"}

    def run_in(self, argv, **kw):
        return subprocess.run(argv, capture_output=True, text=True, env=self.env, cwd=self.root, timeout=60, **kw)

    def todoist(self):
        with open(f"{self.root}/todoist.json") as f:
            return json.load(f)["tasks"]

    def test_what_a_question_is_given_holds_a_task_just_added_and_only_reads(self):
        with open(f"{self.root}/calendar.json", "w") as f:
            json.dump([{"id": "e1", "summary": "Pottery", "start": {"date": time.strftime("%Y-%m-%d")}, "end": {"date": time.strftime("%Y-%m-%d")}}], f)

        def writes():
            return open(f"{self.root}/writes.log").read() if os.path.exists(f"{self.root}/writes.log") else ""

        def given():
            code = ("import importlib.machinery as m, importlib.util as u, sys, tempfile\n"
                    f"sys.path[:0] = [{HERE!r}, {HERE + '/tools'!r}]\n"
                    f"l = m.SourceFileLoader('ts', {HERE + '/bin/task-session'!r}); ts = u.module_from_spec(u.spec_from_loader('ts', l)); l.exec_module(ts)\n"
                    "d = tempfile.mkdtemp(); print(ts.cmd_say.put_at_hand(d)[0], open(d + '/tasks.txt').read(), open(d + '/calendar.txt').read())")
            r = self.run_in([sys.executable, "-c", code])
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout
        before = given()
        self.assertTrue(before.startswith("[]"), before)
        self.assertIn("Pottery", before)
        self.assertNotIn("Oil the made-up gate", before)
        with open(f"{self.root}/todoist.json") as f:
            state = json.load(f)
        state["tasks"]["9777"] = {**state["tasks"]["9001"], "id": "9777", "content": "Oil the made-up gate", "labels": ["home"]}
        with open(f"{self.root}/todoist.json", "w") as f:
            json.dump(state, f)
        wrote = writes()
        self.assertIn("Oil the made-up gate", given())
        for note, there in (("a gate", True), ("private/gate.md", False), ("obsidian://open?file=private%2Fgate", False)):  # its step has its title
            state["tasks"]["9777"]["description"] = note
            state["tasks"]["9778"] = {**state["tasks"]["9777"], "id": "9778", "content": "Buy oil", "parent_id": "9777", "description": ""}
            with open(f"{self.root}/todoist.json", "w") as f:
                json.dump(state, f)
            text = given()
            self.assertEqual(("Buy oil" in text, "Oil the made-up gate" in text), (there, there), note)
        self.assertEqual((writes(), self.todoist()), (wrote, state["tasks"]))

    def test_a_mail_rule_becomes_a_card_and_yes_saves_it(self):
        """The changed commands run for real."""
        with open(f"{self.root}/gmail.json", "w") as f:
            json.dump({"labels": [], "messages": {"made1": {"labelIds": ["INBOX"], "from": "Shop <offers@shop.example>", "subject": "Weekend sale ends Friday"},
                                                  "made2": {"labelIds": [], "from": "offers@shop.example", "subject": "Another weekend sale"}}}, f)
        scripts = f"{self.root}/.hermes/scripts"

        def run(*argv, **kw):
            r = self.run_in([sys.executable, *argv], **kw)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            return r.stdout

        run(f"{scripts}/hermes-asks.py", "add", "rule", "made1", "archive", input="weekend sale\n")
        [ask] = json.loads(run(f"{scripts}/what-now.py", "board"))["asks"]
        self.assertIn("2 mails in the last 30 days fit", ask["text"])
        card = next(c["key"] for c in json.loads(run(f"{HERE}/bin/task-session", "cards"))["items"] if c["id"].startswith("q:ask:"))
        run(f"{HERE}/bin/task-session", "answer", card, "Yes")
        with open(f"{self.root}/vault/_hermes/gmail-learned-rules.json") as f:
            [rule] = json.load(f)
        self.assertEqual((rule["addr"], rule["bucket"], rule["dated"]), ("offers@shop.example", "archive", True))
        self.assertIn("removed", run(f"{scripts}/hermes-asks.py", "undo", "weekend sale"))

    def test_old_and_overdue_tasks_become_cards_and_a_press_is_carried_out(self):
        """Each changed command run for real."""
        old = {"added_at": "2020-01-01T10:00:00Z"}
        with open(f"{self.root}/todoist.json") as f:
            state = json.load(f)
        state["tasks"]["9601"] = {**ph.BLANK, **old, "id": "9601", "content": "Look at standing desks"}
        state["tasks"]["9602"] = {**ph.BLANK, "id": "9602", "content": "Renew the made-up pass", "deadline": {"date": "2020-02-01"}}
        state["tasks"]["9603"] = {**ph.BLANK, **old, "id": "9603", "content": "Sort the shed"}
        with open(f"{self.root}/todoist.json", "w") as f:
            json.dump(state, f)
        scripts = f"{self.root}/.hermes/scripts"

        def run(*argv, **kw):
            r = self.run_in([sys.executable, *argv], **kw)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            return r.stdout

        self.assertIn("9601", run(f"{scripts}/rank-mirror.py", "old", "--dry-run"))
        self.assertEqual(run(f"{scripts}/hermes-asks.py", "open").strip(), "[]")
        run(f"{scripts}/rank-mirror.py", "old")
        run(f"{scripts}/rank-mirror.py")
        self.assertFalse([t for t in self.todoist().values() if t["content"].startswith("Drop or new date?")])
        asks = json.loads(run(f"{scripts}/what-now.py", "board"))["asks"]
        self.assertEqual({a["todo"] for a in asks}, {"t9601", "t9602", "t9603"})

        def card(todo):
            cards = json.loads(run(f"{HERE}/bin/task-session", "cards"))["items"]
            return next(c["key"] for c in cards if c["id"].startswith("q:ask:") and c.get("task") == f"t{todo}")

        run(f"{HERE}/bin/task-session", "board")
        run(f"{HERE}/bin/task-session", "answer", card("9601"), "Drop it")
        self.assertTrue(self.todoist()["9601"]["checked"])
        self.assertIn("dropped", self.todoist()["9601"]["labels"])
        run(f"{HERE}/bin/task-session", "answer", card("9602"), "One week more")
        self.assertGreater(self.todoist()["9602"]["deadline"]["date"], "2020-02-01")
        run(f"{scripts}/hermes-asks.py", "undo", "9601")
        run(f"{scripts}/hermes-asks.py", "undo", "9602")
        self.assertFalse(self.todoist()["9601"]["checked"])
        self.assertEqual(self.todoist()["9602"]["deadline"]["date"], "2020-02-01")
        ident = run(f"{scripts}/hermes-asks.py", "add", "old", "9603").strip()
        self.assertIn("stays", run(f"{scripts}/hermes-asks.py", "answer", ident, input="Keep"))
        self.assertFalse(os.path.exists(f"{self.root}/unknown.log"), "a script asked the made-up Todoist for something it lacks")

    def test_no_live_address_is_left_in_the_swapped_scripts(self):
        for folder, _, files in os.walk(self.root):
            for name in files:
                path = os.path.join(folder, name)
                if path.endswith(("todoist.json", "writes.log")) or os.path.islink(path):
                    continue
                with open(path, encoding="utf-8", errors="replace") as f:
                    self.assertIsNone(ph.LIVE.search(f.read().replace(self.root, "")), path)

    def test_a_port_that_holds_the_dashboards_own_stays_whole(self):
        root = f"{self.root}-c"
        ph.build(root, 58095, self.dash)
        texts = []
        for folder, _, files in os.walk(root):
            for name in files:
                if not os.path.islink(os.path.join(folder, name)):
                    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                        texts.append(f.read())
        self.assertTrue(any("127.0.0.1:58095" in t for t in texts))
        self.assertFalse([t for t in texts if f"127.0.0.1:5{self.dash}" in t])

    def test_a_live_address_left_by_a_missing_swap_stops_the_build(self):
        original = ph.swaps
        ph.swaps = lambda root, port, dash: [s for s in original(root, port, dash) if s[0] != "https://openrouter.ai"]
        try:
            with self.assertRaises(SystemExit) as stop:
                ph.build(f"{self.root}-b", self.port, self.dash)
        finally:
            ph.swaps = original
        self.assertIn("openrouter.ai", str(stop.exception))

    def test_a_capture_becomes_a_task_shows_on_the_board_and_is_closed(self):
        r = self.run_in([sys.executable, f"{self.root}/.hermes/scripts/capture-fast.py"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("filed:", r.stdout, r.stdout + r.stderr)
        task = self.todoist()["9001"]
        self.assertNotIn("capture", task["labels"])
        self.assertIn("filed-jev", task["labels"])
        self.assertTrue(task["due"]["date"].startswith("2030-01-01T"))
        with open(f"{self.root}/vault/_hermes/logs/capture-drain.md") as f:
            self.assertIn(MARK, f.read())

        r = self.run_in([sys.executable, f"{HERE}/bin/task-session", "board"])
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn(MARK, r.stdout)

        r = self.run_in([sys.executable, f"{HERE}/bin/task-session", "done", "t9001"])
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.todoist()["9001"]["checked"])
        r = self.run_in([sys.executable, f"{HERE}/bin/task-session", "board"])
        columns = json.loads(r.stdout)["columns"]
        self.assertIn(MARK, json.dumps(columns.pop("done")))
        self.assertNotIn(MARK, json.dumps(columns))
        self.assertFalse(os.path.exists(f"{self.root}/unknown.log"), "a script asked the made-up Todoist for something it lacks")

    def test_drain_capture_files_each_kind_through_todoist_ops(self):
        """What drain-capture does with each kind of capture, all through todoist-ops.py."""
        path = f"{self.root}/todoist.json"
        with open(path) as f:
            state = json.load(f)
        inbox = "6MadeUpInboxOne1"
        for tid, words, labels in (("9101", "call the dentist friday", ["capture"]),
                                   ("9102", "turn the compost in 45 minutes", ["capture", "via-dashboard"]),
                                   ("9103", "someday look into a rope swing", ["capture"]),
                                   ("9104", "the kayak permit is due sept 30", ["capture"])):
            state["tasks"][tid] = {**ph.BLANK, "id": tid, "content": words, "labels": labels, "project_id": inbox}
        with open(path, "w") as f:
            json.dump(state, f)
        ops = [sys.executable, f"{self.root}/.hermes/scripts/todoist-ops.py"]

        def run(*args):
            r = self.run_in(ops + list(args))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return json.loads(r.stdout)

        run("file", "9101", "--title", "Call the dentist", "--area", "personal", "--context", "phone",
            "--minutes", "10", "--priority", "2", "--due", "friday", "--via", "voice")
        out = run("file", "t9102", "--title", "Turn the compost", "--area", "home", "--context", "home",
                  "--minutes", "10", "--due", "in 45 minutes", "--reminder", "--via", "voice")
        self.assertEqual(out["reminder"], ph.DUE)
        run("create", "--backlog", "--title", "Look into a rope swing", "--area", "home", "--context", "computer",
            "--minutes", "30", "--via", "voice")
        run("close", "9103", "--via", "hermes")
        run("close", "9104", "--via", "hermes")
        run("area", "9101", "work", "--via", "hermes")
        run("reminder", "9101", "--via", "hermes")

        tasks = self.todoist()
        dentist, compost = tasks["9101"], tasks["9102"]
        self.assertEqual(dentist["content"], "Call the dentist")
        self.assertEqual(dentist["project_id"], ph.MADE_SETTINGS["todoist_areas"]["work"])  # moved again by `area`
        self.assertEqual(sorted(dentist["labels"]), ["filed-hermes", "m.10", "phone", "via-voice"])
        self.assertEqual(dentist["priority"], 3)  # p2, as people count it
        self.assertEqual(compost["project_id"], ph.MADE_SETTINGS["todoist_areas"]["home"])
        self.assertIn("via-dashboard", compost["labels"])  # the source it came with stays; no second via-*
        self.assertNotIn("via-voice", compost["labels"])
        self.assertNotIn("capture", compost["labels"])
        self.assertTrue(tasks["9103"]["checked"] and tasks["9104"]["checked"])
        backlog = [t for t in tasks.values() if t["content"] == "Look into a rope swing"]
        self.assertEqual(len(backlog), 1)
        self.assertIn("backlog", backlog[0]["labels"])
        with open(f"{self.root}/writes.log") as f:
            reminders = [w for w in map(json.loads, f) if w["path"].endswith("/sync")]
        self.assertEqual([json.loads(w["body"]["commands"])[0]["args"]["item_id"] for w in reminders], ["9102", "9101"])
        with open(f"{self.root}/vault/_hermes/logs/todoist-ops.md") as f:
            self.assertEqual(sum(l.startswith("- ") for l in f), 7)  # every write logged on the one path
        self.assertFalse(os.path.exists(f"{self.root}/unknown.log"))

        r = self.run_in(ops + ["reminder", "9103", "--via", "hermes"])  # no due time: refused, nothing sent
        self.assertEqual(r.returncode, 1)
        self.assertIn("no due time", r.stdout)

    def dashboard(self):
        server = subprocess.Popen([sys.executable, f"{self.root}/.hermes/scripts/dashboard-server.py"], env=self.env,
                                  cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(lambda: (server.terminate(), server.wait(), server.stderr.close()))
        ready.answers(self.dash, server)

    def stand_in_agent(self):
        """`hermes chat`: writes down what it was asked and answers."""
        agent = f"{self.root}/.hermes/hermes-agent/venv/bin/hermes"
        os.makedirs(os.path.dirname(agent), exist_ok=True)
        with open(agent, "w") as f:
            f.write(f'#!/bin/sh\necho "$*" >> "{self.root}/asked.log"\necho "About an hour."\n')
        os.chmod(agent, 0o755)

    def put(self, *tasks):
        path = f"{self.root}/todoist.json"
        with open(path) as f:
            state = json.load(f)
        for tid, words, labels, *done in tasks:
            state["tasks"][tid] = {**ph.BLANK, "id": tid, "content": words, "labels": labels, "checked": bool(done)}
        with open(path, "w") as f:
            json.dump(state, f)

    def closed(self, tid):
        for _ in range(200):
            if self.todoist()[tid]["checked"]:
                return True
            time.sleep(0.1)

    def test_only_a_message_still_waiting_can_be_handed_over_to_be_answered(self):
        """A to-do that was filed meanwhile must not be answered and closed."""
        self.stand_in_agent()
        words = "Ask Sam which rope we need"
        self.put(("9301", words, ["via-page", "home"]), ("9302", words, ["via-page", "needs-triage"]), ("9303", words, ["capture", "via-page"], True))
        for tid in ("9301", "9302", "9303"):
            before = self.todoist()[tid]
            r = self.run_in([sys.executable, f"{self.root}/.hermes/scripts/capture-fast.py", "--answer", tid])
            self.assertEqual((r.returncode, self.todoist()[tid]), (1, before), r.stdout + r.stderr)

    def test_on_the_phones_page_question_and_work_are_ordinary_words(self):
        """No word is needed there, so one that only happens to come first decides nothing. With a colon it still does."""
        self.stand_in_agent()
        page, voice = ["capture", "via-page"], ["capture", "via-voice"]
        self.put(("9401", "question the plumber's invoice before Friday", page), ("9402", "work out how long primer needs to dry", page),
                 ("9403", "work email Bob the numbers", page), ("9404", "question: is primer dry", page), ("9405", "work: email Bob", page),
                 ("9406", "work out how long paint needs", voice), ("9407", "question the other invoice", voice))
        r = self.run_in([sys.executable, f"{self.root}/.hermes/scripts/capture-fast.py"])
        self.assertEqual(r.returncode, 0, r.stderr)
        for tid in ("9402", "9404", "9407"):
            self.assertTrue(self.closed(tid), tid)
            self.assertIn("question", self.todoist()[tid]["labels"], tid)
        tasks = self.todoist()
        self.assertEqual((tasks["9401"]["labels"], tasks["9401"]["checked"]), (page, False))  # left to the drain
        for tid in ("9403", "9405", "9406"):
            self.assertIn("acme", tasks[tid]["labels"], tid)
        with open(f"{self.root}/asked.log") as f:
            self.assertIn("Never open, search or quote anything under a folder called private/", f.read())

    def test_a_message_from_the_phones_page_is_answered_reminded_or_filed(self):
        """There a question needs no word in front; from anywhere else it still does."""
        self.stand_in_agent()
        self.dashboard()
        page = capture_dashboard.Capture(self.dash, self.home)
        question, reminder, task = "how long does primer need to dry", "can you remind me at 5 to call Sam?", "buy hinges"
        for press, words in enumerate((question, reminder, task)):
            self.assertEqual(page.add(words, str(press))[0], 200)
        asked, remind, buy = [m["id"] for m in page.listed()]
        self.assertEqual([self.todoist()[t]["labels"] for t in (asked, remind, buy)], [["capture", "via-page"]] * 3)

        fast = [sys.executable, f"{self.root}/.hermes/scripts/capture-fast.py"]
        r = self.run_in(fast)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(reminder, r.stdout)  # the drain's: a time in it
        self.assertIn(task, r.stdout)
        self.assertNotIn(question, r.stdout)
        for _ in range(200):
            if self.todoist()[asked]["checked"]:
                break
            time.sleep(0.1)
        self.assertTrue(self.todoist()[asked]["checked"])
        self.assertEqual(sorted(self.todoist()[asked]["labels"]), ["filed-hermes", "question", "via-page"])
        with open(f"{self.root}/asked.log") as f:
            self.assertIn("say that you didn't look it up", f.read())

        ops = [sys.executable, f"{self.root}/.hermes/scripts/todoist-ops.py"]  # as the drain would
        for tid, title, more in ((remind, "Call Sam", ["--due", "today 5pm", "--reminder"]), (buy, "Buy hinges", [])):
            r = self.run_in([*ops, "file", tid, "--title", title, "--area", "home", "--context", "home", "--minutes", "10", "--via", "hermes", *more])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        shown = {m["words"]: (m["state"], m["reply"]) for m in page.sent()["sent"]}
        self.assertEqual(shown[question], ("answered", "About an hour."))
        self.assertEqual(shown[reminder][0], "done")
        self.assertIn("due", shown[reminder][1])
        self.assertEqual(shown[task], ("done", "On your list: Home, no date"))

        path = f"{self.root}/todoist.json"
        with open(path) as f:
            state = json.load(f)
        for tid, via in (("9201", "via-voice"), ("9202", "via-dashboard")):
            state["tasks"][tid] = {**ph.BLANK, "id": tid, "content": question, "labels": ["capture", via]}
        with open(path, "w") as f:
            json.dump(state, f)
        r = self.run_in(fast)
        self.assertEqual(r.returncode, 0, r.stderr)
        for tid in ("9201", "9202"):
            self.assertNotIn("question", self.todoist()[tid]["labels"])
            r = self.run_in([*fast, "--answer", tid])
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertNotIn("question", self.todoist()[tid]["labels"])
        state = self.todoist()
        state["9203"] = {**ph.BLANK, "id": "9203", "content": "what is the wifi called", "labels": ["capture", "via-page"]}
        with open(path, "w") as f:
            json.dump({"next": 9300, "tasks": state}, f)
        r = self.run_in([*fast, "--answer", "9203"])  # what the drain hands over
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "being answered"), r.stderr)
        self.assertIn("question", self.todoist()["9203"]["labels"])
        for _ in range(200):
            if self.todoist()["9203"]["checked"]:
                break
            time.sleep(0.1)
        self.assertFalse(os.path.exists(f"{self.root}/unknown.log"))

    def test_triage_the_fraud_check_and_the_audit_read_the_made_up_gmail(self):
        """All through source_gmail.py, which counts Google's helper from its own place."""
        sale, urgent, alert = "a" * 16, "b" * 16, "c" * 16
        mails = {sale: "Weekend sale", urgent: "Urgent: the form", alert: "Security alert"}
        with open(f"{self.root}/gmail.json", "w") as f:
            json.dump({"labels": [{"id": "INBOX", "name": "INBOX", "type": "system"}], "messages": {
                i: {"labelIds": ["INBOX"], "from": "Shop <a@shop.example.test>", "subject": subject, "date": "", "snippet": "Made up."}
                for i, subject in mails.items()}}, f)
        scripts = f"{self.root}/.hermes/scripts"
        with open(f"{scripts}/gmail-triage.rules.md", "w") as f:  # it lives in the vault, so the build has none
            f.write("# Made-up rules\n")
        out = self.run_in([sys.executable, f"{scripts}/gmail-triage.py", "--apply"])
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
        with open(f"{self.root}/gmail.json") as f:
            gmail = json.load(f)
        named = {l["id"]: l["name"] for l in gmail["labels"]}
        labels = {i: sorted(named[x] for x in m["labelIds"]) for i, m in gmail["messages"].items()}
        self.assertEqual(labels, {sale: ["Triaged"], urgent: ["Action Needed", "INBOX"], alert: ["INBOX"]}, out.stdout)
        self.env["PYTHONPATH"] = f"{self.root}/.hermes/alerts"  # as alert-runner starts a module
        out = self.run_in([sys.executable, f"{self.root}/.hermes/alerts/modules/fraud-emails.py"])
        self.assertEqual([json.loads(l)["key"] for l in out.stdout.splitlines()], [alert], out.stderr)
        out = self.run_in([sys.executable, f"{scripts}/gmail-audit-facts.py"])
        self.assertIn("back in the inbox (Pat moved them): 0", out.stdout, out.stderr)

    def test_the_dashboard_server_answers_on_its_own_port(self):
        server = subprocess.Popen([sys.executable, f"{self.root}/.hermes/scripts/dashboard-server.py"], env=self.env,
                                  cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(lambda: (server.terminate(), server.wait(), server.stderr.close()))
        ready.answers(self.dash, server)
        with urllib.request.urlopen(f"http://127.0.0.1:{self.dash}/api/board", timeout=30) as r:
            self.assertEqual(r.status, 200)
            got = json.load(r)
        self.assertIn("columns", got)
        self.assertNotIn("put_off", got)  # mail ids: the Mac's, not the phone's

        def mail(body=None):  # the phone's page puts an email off here, on the one list the Mac reads too
            asked = urllib.request.Request(f"http://127.0.0.1:{self.dash}/api/{'mail/snooze' if body else 'review?kind=email'}",
                                           body and json.dumps(body).encode(), {"Content-Type": "application/json", "X-Dash": "1"})
            with urllib.request.urlopen(asked, timeout=30) as r:
                return json.load(r)
        self.assertEqual(mail()["asleep"], {})
        mail({"ids": ["madeup1"], "when": "day"})
        self.assertEqual(list(mail()["asleep"]), ["madeup1"])
        mail({"ids": ["madeup1"], "when": "back"})
        self.assertEqual(mail()["asleep"], {})
        self.assertIn("archived_today", mail())
        with self.assertRaises(urllib.error.HTTPError) as refused:
            mail({"ids": ["madeup1"], "when": "ever"})
        self.assertEqual(refused.exception.code, 400)
        base = f"http://127.0.0.1:{self.dash}"
        for old in ("/", "/index.html", "/index.html#answers", "/tasks.html", "/board.html", "/projects.html", "/activity.html", "/system.html", "/review.html?kind=mail"):
            with urllib.request.urlopen(base + old, timeout=30) as r:
                self.assertEqual(r.url.split("#")[0], f"{base}/alerts.html", old)
        os.makedirs(f"{self.root}/dashboard", exist_ok=True)
        for name in ("mockup-one", "kept-one"):  # a picture of a page goes out as it was saved
            with open(f"{self.root}/dashboard/{name}.html", "w") as f:
                f.write("<p>@TASK@</p>")
            with urllib.request.urlopen(f"{base}/{name}.html", timeout=30) as r:
                self.assertEqual(r.read(), b"<p>@TASK@</p>", name)
                self.assertIn("sandbox", r.headers["Content-Security-Policy"])
        for name in ("dashboard-server.py", "../.hermes/scripts/alerts.html", "%2e%2e/gmail.json", "/etc/hosts", "sub/mockup-one.html", "mockup-one.html%00"):
            with self.assertRaises(urllib.error.HTTPError, msg=name) as gone:  # no other file, by any spelling
                urllib.request.urlopen(f"{base}/{name}", timeout=30)
            self.assertEqual(gone.exception.code, 404, name)
            gone.exception.close()
        for path, body in (("/api/now", None), ("/api/answers/done", b"{}"), ("/api/projects/archive", b"{}")):
            request = urllib.request.Request(base + path, data=body, headers={"X-Dash": "1", "Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as gone:
                urllib.request.urlopen(request, timeout=30)
            self.assertIn(gone.exception.code, (400, 404), path)
            gone.exception.close()

    def private(self, **change):
        """The made-up private.json, with `change` in place of some settings; None takes one out."""
        settings = {**ph.settings(self.port, self.dash), **change}
        with open(f"{self.root}/.hermes/state/private.json", "w") as f:
            json.dump({k: v for k, v in settings.items() if v is not None}, f)

    def script(self, name, *args):
        return self.run_in([sys.executable, f"{self.root}/.hermes/scripts/{name}", *args])

    def test_capture_board_dashboard_and_a_family_request_go_by_the_made_up_settings(self):
        """Nothing is built in, so every id, address and name is the made-up one."""
        made = ph.MADE_SETTINGS
        self.put(("9501", "acme order the badges", ["capture", "via-voice"]))
        r = self.script("capture-fast.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        tasks = self.todoist()
        self.assertEqual(tasks["9001"]["project_id"], made["todoist_areas"]["home"])
        self.assertEqual((tasks["9501"]["project_id"], tasks["9501"]["content"]), (made["todoist_areas"]["work"], "Order the badges"))
        self.assertIn("acme", tasks["9501"]["labels"])

        with open(f"{self.root}/lists.json", "w") as f:
            json.dump({"todo.made_up": [{"uid": "u1", "summary": "Hang the shelf", "status": "needs_action"}]}, f)
        r = self.script("family-requests.py")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        asked, = [t for t in self.todoist().values() if t["content"] == "Hang the shelf"]
        self.assertIn("From: Sam", asked["description"])
        with open(f"{self.root}/lists.json") as f:
            self.assertIn("Sent to Pat", json.load(f)["todo.made_up"][0]["description"])
        tid, = [i for i, t in self.todoist().items() if t["content"] == "Hang the shelf"]
        with open(f"{self.root}/todoist.json") as f:  # as Todoist has it: a request with no project is in the Inbox
            state = json.load(f)
        state["tasks"][tid]["project_id"] = "made-inbox"
        with open(f"{self.root}/todoist.json", "w") as f:
            json.dump(state, f)
        r = self.script("todoist-ops.py", "request", tid, "not-now", "--via", "hermes")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(self.todoist()[tid]["section_id"], made["todoist_backlog_sections"]["family"])

        r = self.run_in([sys.executable, f"{HERE}/bin/task-session", "board"])
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn(MARK, r.stdout)
        self.dashboard()
        with urllib.request.urlopen(f"http://127.0.0.1:{self.dash}/api/board", timeout=30) as answer:
            self.assertIn(MARK, answer.read().decode())
        code = "import alertlib, private_settings; print(alertlib.HISTORY_URL)"
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=self.env,
                           cwd=f"{self.root}/.hermes/alerts", timeout=60)
        self.assertEqual(r.stdout.strip(), f"http://127.0.0.1:{self.dash}/alerts.html#history", r.stderr)

    def test_a_missing_setting_stops_each_script_before_it_does_anything(self):
        """It says the setting's name, and no task, mail, list or push is touched."""
        areas = ("todoist_areas", "todoist_backlog_sections")
        both = ("dashboard_url", "home_assistant_url")
        needs = {("capture-fast.py",): ("timezone", "employer", "todoist_areas", "home_assistant_url"),
                 ("todoist-ops.py", "close", "9001", "--via", "hermes"): ("timezone", "employer", *areas),
                 ("family-requests.py",): ("me", "family_lists", "timezone", *areas),
                 ("gmail-triage.py", "--apply"): ("timezone", "employer", *areas, *both),
                 ("task-completion-sweep.py",): ("timezone", "todoist_areas"),
                 ("cleanup-propose.py", "--review"): ("dashboard_url", "employer"),
                 ("answer-question.py", "9001"): ("home_assistant_url",),
                 ("dashboard-server.py",): ("timezone", "employer", *areas, "dashboard_url")}
        mail = {"labels": [{"id": "INBOX", "name": "INBOX", "type": "system"}],
                "messages": {"a" * 16: {"labelIds": ["INBOX"], "from": "a@shop.example.test", "subject": "Weekend sale",
                                        "date": "", "snippet": "Made up."}}}
        with open(f"{self.root}/gmail.json", "w") as f:
            json.dump(mail, f)
        with open(f"{self.root}/.hermes/scripts/gmail-triage.rules.md", "w") as f:
            f.write("# Made-up rules\n")
        with open(f"{self.root}/todoist.json") as f:
            tasks = f.read()
        for argv, names in needs.items():
            for name in names:
                with self.subTest(script=argv[0], setting=name):
                    with open(f"{self.root}/todoist.json", "w") as f:  # one that got through mustn't fail the ones after it
                        f.write(tasks)
                    for left in ("writes.log", "asked.log", "unknown.log", ".hermes/answers.jsonl"):
                        if os.path.exists(f"{self.root}/{left}"):
                            os.remove(f"{self.root}/{left}")
                    self.private(**{name: None})
                    r = self.script(*argv)
                    self.assertNotEqual(r.returncode, 0, r.stdout)
                    self.assertIn(f"private setting '{name}' missing", r.stderr)
                    for left in ("writes.log", "asked.log", "unknown.log", ".hermes/answers.jsonl"):
                        self.assertFalse(os.path.exists(f"{self.root}/{left}"), left)
                    with open(f"{self.root}/gmail.json") as f:
                        self.assertEqual(json.load(f), mail)
        self.private(todoist_areas={"home": "one"}, timezone="Nowhere/Town", dashboard_url="box", family_lists=[])
        r = self.script("private_settings.py", "todoist_areas")  # half a list of areas is no list
        self.assertIn("'todoist_areas' missing", r.stderr)
        code = "import private_settings as p; print(p.missing())"
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=self.env,
                           cwd=f"{self.root}/.hermes/scripts", timeout=60)
        self.assertEqual(r.stdout.strip(), "['timezone', 'todoist_areas', 'dashboard_url', 'family_lists']", r.stderr)

    def test_the_alert_runner_reports_a_missing_setting(self):
        """A check that needs it is a broken check, and the system check names it."""
        keep = {"ha-health.py", "ha-unreachable.py", "system-check.py"}
        modules = f"{self.root}/.hermes/alerts/modules"
        for name in os.listdir(modules):
            if name not in keep:
                os.remove(f"{modules}/{name}")
        for name in keep - {"system-check.py"}:
            os.utime(f"{modules}/{name}")
        with open(f"{modules}/system-check.py", encoding="utf-8") as f:
            text = f.read().replace("# every: 1d@09:50", "# every: 5m")
        with open(f"{modules}/system-check.py", "w", encoding="utf-8") as f:
            f.write(text)
        self.private(home_assistant_url=None, dashboard_url=None)  # without the second, alerts still go out
        r = self.script("alert-runner.py")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        with open(f"{self.root}/.hermes/alerts/history.log") as f:
            said = f.read()
        for mid in ("ha-health", "ha-unreachable"):
            self.assertRegex(said, rf"\t{mid}\t.*check itself failed: private setting 'home_assistant_url' missing")
        for name in ("home_assistant_url", "dashboard_url"):
            self.assertRegex(said, rf"\tsystem-check\t.*private setting '{name}' missing")

    def test_the_push_and_the_heartbeat_take_home_assistants_address_from_the_settings(self):
        """The two shell scripts. Without the address nothing is sent, and each says the setting's name."""
        bin = f"{self.root}/shell-bin"  # `curl` here only writes down what it was asked
        os.makedirs(bin)
        with open(f"{bin}/curl", "w") as f:
            f.write(f'#!/bin/sh\necho "$*" >> "{self.root}/curl.log"\n')
        os.chmod(f"{bin}/curl", 0o755)
        os.symlink(sys.executable, f"{bin}/python3")
        with open(f"{self.root}/.hermes/cron/jobs.json", "w") as f:
            json.dump({"jobs": [{"name": "alert-runner", "last_status": "ok", "last_run_at": "2999-01-01T00:00:00+00:00"}]}, f)
        env = {**self.env, "PATH": f"{bin}:/usr/bin:/bin"}
        with open(f"{self.root}/.hermes/.env", "a") as f:
            f.write("HA_PUSH_WEBHOOK=made-up\nHA_HEARTBEAT_WEBHOOK=made-up\n")
        for name, args in (("ha-push", ["Title", "Words"]), ("ha-heartbeat.sh", [])):
            with open(f"{HERE}/hermes/{name}") as f:
                text = f.read().replace("/home/hermes", self.root)
            # its look at the alert runner is left out: macOS's bash writes a here-document to /tmp, which is shut here
            text = re.sub(r"(?s)if ! python3 - <<'PY'\n.*?\nfi\n", "", text)
            run = lambda: subprocess.run(["bash", "-c", text, name, *args], capture_output=True, text=True, env=env, timeout=60)
            self.private(home_assistant_url=None)
            r = run()
            self.assertNotEqual(r.returncode, 0, name)
            self.assertIn("private setting 'home_assistant_url' missing", r.stderr, name)
            self.assertFalse(os.path.exists(f"{self.root}/curl.log"), name)
            self.private()
            run()
            with open(f"{self.root}/curl.log") as f:
                self.assertIn(f"http://127.0.0.1:{self.port}/ha/api/webhook/", f.read(), name)
            os.remove(f"{self.root}/curl.log")

    def test_no_value_that_moved_to_private_json_is_written_in_the_server_scripts(self):
        """By shape, so that the values aren't written down here either."""
        employer, sender = "xyz", "Dana"  # made up: the owner's own are read where the owner's files are, and no word of them is written here
        with contextlib.suppress(ImportError):
            import at_home
            with open(f"{REAL}/.local/share/global-inbox/private-words.txt", encoding="utf-8") as f:
                people = f.read().split("\n# people", 1)[1].split("\n#", 1)[0].split("\n")[1:]
            employer, sender = at_home.WORK_LABEL, "|".join(re.escape(w.strip().lstrip("*")) for w in people if w.strip())
            self.assertTrue(sender, "no name under '# people' in the private words")
        shapes = {"a time zone": r"\b(?:America|Europe)/[A-Z]", "Home Assistant": r":8123\b", "the dashboard": r"\.ts\.net|:8443\b",
                  "a Todoist id": r"\b6(?=[A-Za-z0-9]*[A-Z])(?=[A-Za-z0-9]*[a-z])[A-Za-z0-9]{15}\b", "a sheet's id": r"\b1[A-Za-z0-9_-]{43}\b",
                  "the employer": rf"(?i)\b{re.escape(employer)}(?!\w)", "a family list's sender": rf"(?i)\b(?:{sender})\b", "a family list": r"\btodo\.for_"}
        found = []
        for folder, _, files in os.walk(f"{HERE}/hermes"):
            for name in files:
                if name.endswith(".pyc"):
                    continue
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    for n, line in enumerate(f, 1):
                        found += [f"{name}:{n}: {what}" for what, shape in shapes.items() if re.search(shape, line)]
        self.assertEqual(found, [])

    def test_nothing_of_it_is_in_the_live_logs(self):
        live = f"{REAL}/Documents/mynotes/_hermes/logs".replace("mynotes", NOTES)
        try:
            names = os.listdir(live)
        except PermissionError:  # behind the fence `gi` runs an agent's changes in, the live logs can't be read
            self.skipTest("the live logs can't be read from here")
        for name in names:
            if name.endswith(".md"):
                with open(f"{live}/{name}", errors="replace") as f:
                    self.assertNotIn(MARK, f.read(), name)


if __name__ == "__main__":
    unittest.main()
