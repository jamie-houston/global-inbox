"""The hub: the Mac's `gi` and the one installed on the practice Hermes, with the pretend agent."""
import datetime
import fcntl
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

import paths  # noqa: F401 (the folders)
from paths import summary
import practice_hermes as ph
import practice_lock
import still_running
import test_gi
import test_gi_store

practice_lock.require()

HERE = test_gi.HERE
ASKS = 'job("end", "done", "ok") if "Answer from jordy" in task else job("ask", "Which " + title + "?", "--yesno")'
GONE = 'echo "ssh: connect to host $H port 22: Operation timed out" >&2; exit 255'


def hermes_gi(root):
    """Hermes's `gi`, under the same names as the Mac's here."""
    with open(f"{root}/.config/gi/settings.json", "w") as f:
        json.dump(test_gi_store.ph.gi_settings(root, me="jordy", page_title="Marvin"), f)


class Hub(unittest.TestCase):
    for name in ("write", "git", "agent", "call", "gi", "json", "add", "worker", "end_workers", "until", "within", "task", "line", "answer", "AGENT"):
        locals()[name] = getattr(test_gi.Loop, name)
    ME = {"name": "jordy", "kind": "person"}
    for name in ("todoist", "put", "there", "ssh", "calls"):
        locals()[name] = getattr(test_gi_store.Store, name)

    def setUp(self):
        test_gi_store.Store.setUp(self)
        hermes_gi(self.root)
        self.agent(ASKS)
        self.kept = f"{self.root}/.local/state/gi"

    def set(self, store=False, **repo):
        s = {**paths.SETTINGS, "me": "jordy", "machine": "mac", "agent": "pretend", "hub": {"kind": "ssh", "name": "hermes", "hosts": ["h@one", "h@two"]},
             "repos": {"made-up": dict(path=self.repo, **repo)}}
        self.write("config/settings.json", json.dumps(dict(s, store={"kind": "todoist", "hosts": ["h@one", "h@two"]}) if store else s))

    def on_hermes(self, *args, code=0, typed=True, **env):
        """`gi` typed there, at a terminal; or not `typed`: run by a program."""
        env = dict({k: v for k, v in self.env.items() if not k.startswith("GI_")}, **env)
        main, side = os.openpty()
        try:
            r = subprocess.run([f"{self.root}/.local/bin/gi", *args], capture_output=True, text=True, env=env, timeout=60, stdin=side if typed else subprocess.DEVNULL)
        finally:
            os.close(main)
            os.close(side)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def lines(self, path):
        try:
            with open(path) as f:
                return [json.loads(l) for l in f]
        except FileNotFoundError:
            return []

    def mac(self):
        return self.lines(f"{self.home}/state/record.jsonl")

    def same(self):
        """Each machine's own record, and the copy of it on the other: line for line the same, and none twice."""
        for ours, copy in ((f"{self.home}/state/record.jsonl", f"{self.kept}/from/mac/record.jsonl"),
                           (f"{self.kept}/record.jsonl", f"{self.home}/state/from/hermes/record.jsonl")):
            ours = self.lines(ours)
            self.assertEqual(ours, self.lines(copy))
            self.assertEqual([e["n"] for e in ours], list(range(1, len(ours) + 1)))

    def answers(self):
        return [e for e in self.mac() if e["ev"] == "message" and e["kind"] == "answer"]

    def gate(self):
        """An `ssh` that waits while the file `held` is there. Each call that is past it has a file `on.PID` until it is back."""
        at, run = f"{self.home}/on.$$", f'"{sys.executable}" "{HERE}/tools/practice_hermes.py" ssh "{self.root}" "$@"'
        self.ssh(f'touch "{at}"\nif [ -e "{self.home}/held" ]; then rm "{at}"; while [ -e "{self.home}/held" ]; do sleep 0.05; done; fi\n'
                 f'{run}; code=$?; rm -f "{at}"; exit $code')

    def hold(self):
        """From here on the Mac fetches nothing, until `held` is removed. What was on its way is in."""
        self.write("held", "")
        self.until(lambda: not [n for n in os.listdir(self.home) if n.startswith("on.")])

    def hold_between_syncs(self):
        """`hold`, with no sync under way: one waiting at the gate would fetch the answer once let through, and the worker needn't look."""
        self.hold()
        with open(f"{self.home}/state/hub.lock", "w") as turn:
            try:
                fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except BlockingIOError:
                os.remove(f"{self.home}/held")

    def test_an_answer_typed_on_hermes_starts_the_next_run_on_the_mac(self):
        self.gate()
        self.add("one")
        self.settle()  # the sync that `add` started
        w = self.worker()
        shown = self.until(lambda: "mac-1" in (out := self.on_hermes("questions")) and out)
        self.assertIn("Which one?", shown)
        self.assertRegex(shown, r"mac: last heard from \d+ s ago")
        self.until(lambda: "waiting for 1" in open(f"{self.home}/out").read() and self.json("status")["hub"][0]["unsent"] == 0)
        self.until(self.hold_between_syncs)  # the worker's look every 15 seconds would fetch the answer before we see it wait
        self.assertIn("mac hasn't picked it up yet", self.on_hermes("answer", "mac-1", "YES"))
        self.assertIn("already answered here: yes", self.on_hermes("answer", "mac-1", "no", code=1))
        self.assertIn("is saved; mac hasn't", self.on_hermes("questions"))
        os.remove(f"{self.home}/held")
        let = time.time()
        self.until(self.answers)
        self.within(25, let)
        self.until(lambda: self.task()["ended"] == "done")  # by itself: the worker looks every 15 seconds
        a, = self.answers()
        self.assertEqual((a["text"], a["relayed"], a["via"]), ("yes", False, "hermes, terminal"))
        brief = open(f"{self.home}/state/runs/t1-2/job/task.md").read()
        self.assertIn("\n**Answer from jordy:**\n\n> yes\n", brief)
        self.assertNotIn("not an approval", brief)
        w.wait(20)
        self.gi("sync")
        self.same()
        self.assertIn("already answered: yes", self.on_hermes("answer", "mac-1", "no", code=1))
        self.on_hermes("answer", "mac-2", "close")
        self.assertIn("your answer on hermes came in", self.gi("sync"))
        self.assertEqual(self.json("queue"), [])
        self.same()

    def test_one_that_an_agent_passes_on_is_no_approval(self):
        for i, how in enumerate(({"CLAUDECODE": "1"}, {"typed": False}), 1):
            self.add(f"case {i}")
            w = self.worker()
            number = 2 * i - 1
            self.until(lambda: any(c["number"] == number for c in self.json("questions")))
            w.kill()
            w.wait()
            self.gi("sync")
            self.assertIn("no approval", self.on_hermes("answer", f"mac-{number}", "yes", **how))
            self.gi("sync")
            self.assertTrue(self.answers()[-1]["relayed"])
            self.gi("run")
            self.assertIn("not an approval", open(f"{self.home}/state/runs/t{i}-2/job/task.md").read())

    def test_two_answers_the_first_to_reach_the_mac_counts_and_the_other_is_told(self):
        self.ask()
        self.gi("sync")
        self.on_hermes("answer", "mac-1", "yes")
        self.ssh(GONE)
        self.gi("answer", "1", "no")
        self.settle()
        self.ssh("")
        self.assertIn("wasn't used, it is already answered: no", self.gi("sync"))
        self.assertEqual([a["text"] for a in self.answers()], ["no"])
        for out in (self.gi("show", "t1"), self.on_hermes("show", "mac-t1")):
            self.assertIn("already answered: no", out)
        self.gi("sync")
        self.assertEqual(sum(e["ev"] == "refused" for e in self.mac()), 1)
        self.same()

    def ask(self, title="one"):
        """A task that has asked, with no worker on."""
        self.add(title)
        w = self.worker()
        self.until(lambda: any(c["title"] == title for c in self.json("questions")))
        self.until(lambda: "waiting for" in open(f"{self.home}/out").read())
        w.kill()
        w.wait()
        self.settle()

    def test_an_hour_out_of_reach_ends_with_both_the_same(self):
        self.ask()
        self.gi("sync")
        self.ssh(GONE)
        self.assertIn("goes later", self.gi("sync", code=1))
        with open(f"{self.home}/state/record.jsonl") as f:
            last = json.loads(f.read().splitlines()[-1])["n"]
        with open(f"{self.home}/state/record.jsonl", "a") as f:
            for n in range(last + 1, last + 1201):  # more than two batches
                f.write(json.dumps({"n": n, "ts": "2030-01-01T10:00:00-06:00", "machine": "mac", "ev": "stop"}) + "\n")
        self.on_hermes("answer", "mac-1", "yes")  # each side writes on
        self.add("two")
        hub, = self.json("status")["hub"]
        self.assertEqual(hub["unsent"], 1201)
        self.ssh("")
        self.gi("sync")
        self.same()
        self.assertEqual(len(self.answers()), 1)
        self.assertEqual(self.json("status")["hub"][0]["unsent"], 0)

    def test_cut_halfway_at_every_point_and_sent_twice_nothing_is_doubled_or_lost(self):
        self.ask()
        self.gi("sync")
        self.on_hermes("answer", "mac-1", "yes")
        run = f'"{sys.executable}" "{HERE}/tools/practice_hermes.py" ssh "{self.root}" "$@"'
        for i, cut in enumerate((f"head -c 300 | {run}; exit 255",  # going there
                                 f"{run} > /dev/null; echo 'Connection to $H closed by remote host.' >&2; exit 255",  # it arrived, the reply didn't
                                 f"{run} | head -c 200; exit 0",  # half the reply
                                 f'cat > "{self.home}/b"; {run} < "{self.home}/b" > /dev/null; exec {run} < "{self.home}/b"')):  # the same batch twice
            with self.subTest(i):
                self.ssh("")
                self.add(f"more {i}")
                self.settle()
                self.ssh(cut)
                self.add(f"cut {i}")
                subprocess.run([sys.executable, f"{HERE}/bin/gi", "sync"], env=self.env, capture_output=True)  # it may well say no
                self.settle()
        self.ssh("")
        self.gi("sync")
        self.same()
        self.assertEqual(len(self.answers()), 1)

    def settle(self):
        """Until no copy that a `gi` command left running is still at it. For when no worker is on."""
        self.until(lambda: not still_running.running(f"{self.home}/alive"))

    def test_both_sides_write_at_once(self):
        for i in range(4):
            self.add(f"q{i}")
        self.agent('job("ask", "Which " + title + "?", "--yesno")')
        w = self.worker()
        self.until(lambda: len(self.json("questions")) == 3)
        w.kill()
        w.wait()
        self.gi("sync")
        wrong = []

        def many(do, *each):
            for args in each:
                try:
                    do(*args)
                except AssertionError as e:
                    wrong.append(e)

        threads = [threading.Thread(target=many, args=(self.on_hermes, *(("answer", f"mac-{n}", "yes") for n in (1, 2, 3)))),
                   threading.Thread(target=many, args=(self.gi, *(("add", f"x{n}", "--repo", "made-up") for n in range(6)))),
                   *(threading.Thread(target=many, args=(self.gi, *[("sync",)] * 4)) for _ in range(2))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(wrong, [])
        self.settle()
        self.gi("sync")
        self.same()
        self.assertEqual((len(self.answers()), len(self.json("queue"))), (3, 10))

    def test_out_of_reach_a_question_within_a_second_and_the_next_run_within_two(self):
        # the syncs it leaves hang on an address that never answers, for 20 seconds each: they are meant to, so they are ended, not waited for
        self.addCleanup(still_running.stop, f"{self.home}/alive")
        for before in (GONE, "exec sleep 60"):  # refused, and an address that never answers (`exec`: ending the ssh ends the sleep)
            with self.subTest(before):
                self.ssh(before)
                self.agent('job("end", "done", "ok") if "Answer from" in task else (job("ask", "Which?", "--yesno"), open(os.environ["HOME"] + "/" + title, "w").close())')
                n = len(self.mac()) and 2 or 1
                self.add(f"asked{n}")
                w = self.worker()
                self.until(lambda: os.path.exists(f"{self.home}/asked{n}"))
                asked = time.time()
                card = self.until(lambda: next((c for c in self.json("questions") if c["kind"] == "question"), None))
                self.within(1, asked)
                self.until(lambda: "waiting for 1" in open(f"{self.home}/out").read())
                began = time.time()
                self.gi("answer", str(card["number"]), "yes")
                self.within(1, began)  # nor does the command wait
                self.until(lambda: os.path.exists(f"{self.home}/state/runs/t{n}-2/pid"))
                self.within(2, began)
                w.wait(10)
                self.assertEqual(self.task(f"t{n}")["ended"], "done")

    def test_a_private_task_goes_without_its_words(self):
        self.set(store=True)
        self.put("1", "Secret title", ["agent", "made-up", "via-claude", "gmail"], description="Secret words")
        self.put("2", "Plain title")
        self.agent('job("report", "Secret report") if "Secret" in title else None; job("ask", title + " question?", "--choice", "Secret a", "--choice", "b")')
        w = self.worker()
        self.until(lambda: len(self.json("questions")) == 2)
        w.kill()
        w.wait()
        self.put("1", "Secret title", ["agent", "made-up", "via-claude"])  # later the list calls it ordinary: it stays bare
        self.gi("sync")
        with open(f"{self.kept}/from/mac/record.jsonl") as f:
            text = f.read()
        self.assertNotIn("Secret title", text)
        self.assertNotIn("Secret words", text)
        self.assertNotIn("Secret report", text)
        self.assertIn("Plain title question?", text)
        self.assertEqual([(e["n"], e["ev"]) for e in self.mac()], [(e["n"], e["ev"]) for e in self.lines(f"{self.kept}/from/mac/record.jsonl")])
        private = next(c["number"] for c in self.json("questions") if "Secret" in c["text"])
        shown = self.on_hermes("questions")
        self.assertIn(f"{private}. (its words stay on mac)", shown)
        self.assertIn("Answer it there", self.on_hermes("answer", f"mac-{private}", "b", code=1))
        self.on_hermes("show", f"mac-t{private}")
        self.on_hermes("queue")

    def test_of_a_private_task_the_cost_stays_here_and_runs_there_names_nothing(self):
        self.set(store=True)
        self.put("1", "Secret title", ["agent", "made-up", "gmail"])
        self.put("2", "Plain title")
        self.agent('print(\'{"total_cost_usd": 0.02}\', flush=True); job("end", "done", "ok")')
        self.gi("run")
        self.gi("sync")
        there = self.lines(f"{self.kept}/from/mac/record.jsonl")
        private = next(e["task"] for e in self.mac() if e["ev"] == "seen" and e.get("private"))
        self.assertEqual({e["task"] == private: e.get("cost") for e in there if e["ev"] == "ended"}, {True: None, False: 0.02})
        self.assertEqual(len([e for e in there if e["ev"] == "worker" and "by" in e]), 1)
        self.assertNotIn("Secret", json.dumps(there))
        self.assertIn("Secret title", self.gi("runs"))  # here it is yours to read
        self.assertNotIn("Secret", self.on_hermes("runs"))
        self.same_but_bare()

    def same_but_bare(self):
        """Every line went, in order."""
        self.assertEqual([e["n"] for e in self.mac()], [e["n"] for e in self.lines(f"{self.kept}/from/mac/record.jsonl")])

    def test_a_private_task_with_no_description_is_still_read_there(self):
        self.set(store=True)
        self.put("1", "Secret title", ["agent", "made-up", "gmail"], description="")
        w = self.worker()
        self.until(lambda: self.json("questions"))
        w.kill()
        w.wait()
        self.gi("sync")
        self.assertIn("(its words stay on mac)", self.on_hermes("queue"))
        for look in (["status"], ["questions"], ["messages"], ["show", "mac-t1"]):
            self.assertNotIn("Secret", self.on_hermes(*look))

    def test_a_line_that_does_not_fit_stops_neither_side_and_its_words_stay_here(self):
        self.ask()
        card = self.json("questions")[0]["id"]
        self.line(ev="message", kind="question", id="q9", task="t9", **{"from": self.AGENT, "to": self.ME}, text="Secret one")
        self.line(ev="seen", task=["t9"], private="yes", title="Secret two")
        self.line(ev="stop", ts=None, text="Secret three")
        self.ask("two")
        self.gi("sync")
        with open(f"{self.kept}/from/mac/record.jsonl") as f:
            self.assertNotIn("Secret", f.read())
        self.assertEqual([e["n"] for e in self.mac()], [e["n"] for e in self.lines(f"{self.kept}/from/mac/record.jsonl")])
        self.assertEqual([c["number"] for c in self.json("questions")], [1, 3])
        shown = self.on_hermes("questions")
        self.assertIn("mac-1", shown)
        self.assertIn("mac-3", shown)
        with open(f"{self.kept}/record.jsonl", "w") as f:  # and lines there that are no answer
            for n, e in enumerate(({"ev": "forward"}, {"ev": "forward", "id": "f1", "re": card, "task": "t1", "for": "mac", "text": "yes", "relayed": False}, {"ev": []}), 1):
                f.write(json.dumps({"n": n, "ts": "2030-01-01T10:00:00-06:00", "machine": "hermes", **e}) + "\n")
        self.on_hermes("answer", "mac-3", "yes")
        self.gi("sync")
        self.assertEqual([(a["task"], a["text"]) for a in self.answers()], [("t10", "yes")])  # t9 is a name a skipped line has used
        self.line(**self.answer(card, text=None))  # t1 is held now, on both sides
        self.gi("sync")
        self.assertIn("which is held", self.on_hermes("answer", "mac-1", "yes", code=1))
        self.assertIn("doesn't fit", self.gi("run"))

    def test_a_record_begun_again_puts_the_old_copy_aside(self):
        self.add("old")
        self.gi("sync")
        self.settle()  # the sync that `add` started would write into the state while it is swapped
        os.rename(f"{self.home}/state/record.jsonl", f"{self.home}/state/record.old")
        self.gi("sync")
        self.assertIn("empty", self.on_hermes("queue"))
        self.add("new")
        self.gi("sync")
        self.same()
        self.assertIn("mac-t1", self.on_hermes("queue"))
        self.assertEqual(len(os.listdir(f"{self.kept}/old")), 1)
        self.settle()
        os.rename(self.kept, f"{self.kept}-lost")  # and the hub's folder lost: all of it goes again
        self.gi("sync")
        self.same()

    def test_the_record_there_is_only_for_its_user_and_the_routes_come_along(self):
        self.ask()
        self.gi("sync")
        self.on_hermes("answer", "mac-1", "yes")
        for folder, _, files in os.walk(self.kept):
            self.assertEqual(os.stat(folder).st_mode & 0o77, 0, folder)
            for f in files:
                self.assertEqual(os.stat(f"{folder}/{f}").st_mode & 0o77, 0, f)
        with open(f"{self.kept}/from/mac/routes.md") as f:
            self.assertIn("| answer | agent | next run |", f.read())

    # What is sent, and a split (one of the two came back from a backup)

    def state(self, machine):
        return f"{self.home}/state" if machine == "mac" else self.kept

    def backup(self, machine):
        shutil.copytree(self.state(machine), f"{self.home}/backup-{machine}")

    def restore(self, machine):
        shutil.rmtree(self.state(machine))
        shutil.copytree(f"{self.home}/backup-{machine}", self.state(machine))

    def aside(self):
        """How many copies were set aside, on each side."""
        return tuple(len(os.listdir(f"{f}/old")) if os.path.isdir(f"{f}/old") else 0 for f in (f"{self.home}/state", self.kept))

    def split(self):
        return self.json("status")["hub"] and self.json("status")["split"]

    def more(self, n):
        from core import record
        for _ in range(n):
            record.Record(f"{self.home}/state", "mac").write({"ev": "stop"})

    def test_a_line_of_a_kind_that_is_not_listed_goes_without_anything_in_it(self):
        self.add("one")
        self.gi("sync")
        self.line(ev="made-up", text="Secret 1", title="Secret 2", to="Secret 3", summary="Secret 4", attrs={"project": "Secret 5"}, task="t1", mark="aabbccdd")
        self.gi("sync")
        with open(f"{self.kept}/from/mac/record.jsonl") as f:
            self.assertNotIn("Secret", f.read())
        kept = self.lines(f"{self.kept}/from/mac/record.jsonl")[-1]
        self.assertEqual(set(kept), {"n", "ts", "machine", "ev", "mark"})
        self.assertEqual((kept["n"], kept["mark"], kept["ev"]), (self.mac()[-1]["n"], "aabbccdd", "other"))

    def test_a_kind_the_state_knows_but_the_list_does_not_goes_without_its_words(self):
        from core import hub, record
        record.State.on_later_kind = lambda self, e: None
        self.addCleanup(delattr, record.State, "on_later_kind")
        sent, = hub.bare([{"n": 1, "ts": "2030-01-01T10:00:00-06:00", "ev": "later_kind", "text": "Secret"}], "mac")
        self.assertNotIn("Secret", json.dumps(sent))

    def test_every_new_line_has_a_mark_and_it_goes_with_all_three_kinds_of_bare_line(self):
        from core import hub, record
        mac = record.Record(f"{self.home}/marks", "mac")
        mac.write({"ev": "seen", "task": "t1", "private": True}, {"ev": "tick", "task": "t1"}, {"ev": "stop", "ts": None}, {"ev": "made-up"}, {"ev": "stop"})
        marks = [e["mark"] for e in mac.events]
        self.assertEqual(len(set(marks)), 5)
        self.assertRegex(marks[0], "^[0-9a-f]{8}$")
        self.assertEqual([e["mark"] for e in hub.bare(mac.events, "mac")], marks)

    def test_the_mac_restored_from_a_backup_both_end_the_same(self):
        for new in (0, 3, 6):
            with self.subTest(new):
                for folder in (f"{self.home}/state", self.kept, f"{self.home}/backup-mac"):
                    shutil.rmtree(folder, ignore_errors=True)
                self.more(2)
                self.gi("sync")
                self.backup("mac")
                self.more(4)
                self.gi("sync")
                self.restore("mac")
                self.more(new)
                self.gi("sync")
                self.gi("sync")
                self.same()
                self.assertEqual(len(self.mac()), 2 + new)
                self.assertEqual(self.aside(), (0, 1))
                self.assertEqual(self.split()["halves"], ["mac"])

    def test_only_the_record_put_back_is_still_seen(self):
        """Its note of what Hermes has is newer than the record, and more was written since."""
        self.more(2)
        self.gi("sync")
        shutil.copy(f"{self.home}/state/record.jsonl", f"{self.home}/early")
        self.more(2)
        self.gi("sync")
        shutil.copy(f"{self.home}/early", f"{self.home}/state/record.jsonl")
        self.more(5)
        self.gi("sync")
        self.gi("sync")
        self.same()

    def test_hermes_restored_every_answer_from_the_phone_is_taken_or_refused(self):
        for title in ("one", "two", "three"):
            self.ask(title)
        self.gi("sync")
        self.on_hermes("answer", "mac-1", "yes")
        self.gi("sync")
        self.backup("hermes")
        self.on_hermes("answer", "mac-2", "yes")
        self.gi("sync")
        self.restore("hermes")
        self.on_hermes("answer", "mac-2", "no")  # it forgot it was answered
        self.on_hermes("answer", "mac-3", "yes")  # under a number the Mac already has
        self.gi("sync")
        self.gi("sync")
        self.same()
        self.assertEqual(sorted((a["task"], a["text"]) for a in self.answers()), [("t1", "yes"), ("t2", "yes"), ("t3", "yes")])
        self.assertEqual([(e["task"], "already answered" in e["why"]) for e in self.mac() if e["ev"] == "refused"], [("t2", True)])
        self.assertEqual(self.aside(), (1, 0))
        self.assertEqual(self.split()["halves"], ["hermes"])

    def test_hermes_restored_and_nothing_written_there_since(self):
        self.ask()
        self.gi("sync")
        self.on_hermes("answer", "mac-1", "yes")
        self.backup("hermes")
        self.ask("two")
        self.gi("sync")
        self.on_hermes("answer", "mac-2", "yes")
        self.gi("sync")
        self.restore("hermes")
        self.gi("sync")
        self.same()
        self.assertEqual(self.aside(), (1, 0))

    def test_no_split_where_a_reply_is_lost_a_batch_sent_twice_or_a_sync_cut_off(self):
        self.ask()
        self.gi("sync")
        self.on_hermes("answer", "mac-1", "yes")
        run = f'"{sys.executable}" "{HERE}/tools/practice_hermes.py" ssh "{self.root}" "$@"'
        for i, cut in enumerate((f"head -c 300 | {run}; exit 255", f"{run} > /dev/null; echo 'Connection to $H closed by remote host.' >&2; exit 255",
                                 f"{run} | head -c 200; exit 0", f'cat > "{self.home}/b"; {run} < "{self.home}/b" > /dev/null; exec {run} < "{self.home}/b"')):
            self.ssh(cut)
            self.more(3)
            subprocess.run([sys.executable, f"{HERE}/bin/gi", "sync"], env=self.env, capture_output=True)
            self.ssh("")
            self.gi("sync")
        self.same()
        self.assertEqual(self.aside(), (0, 0))
        self.assertIsNone(self.split())
        self.assertNotIn("split", self.gi("status"))

    def test_a_task_that_turned_private_is_no_split(self):
        """What is sent of a line changes then, its mark and time don't."""
        self.set(store=True)
        self.put("1", "Plain title", ["agent", "made-up", "via-claude"])
        self.agent('job("ask", "Which?", "--yesno")')
        with open(f"{self.home}/config/settings.json") as f:
            with_hub = f.read()
        self.write("config/settings.json", json.dumps({**json.loads(with_hub), "hub": None}))  # nothing may get there before the cut
        w = self.worker()
        self.until(lambda: self.json("questions"))
        w.kill()
        w.wait()
        self.write("config/settings.json", with_hub)
        run = f'"{sys.executable}" "{HERE}/tools/practice_hermes.py" ssh "{self.root}" "$@"'
        self.ssh(f"{run} > /dev/null; exit 255")  # it arrived, the reply didn't
        subprocess.run([sys.executable, f"{HERE}/bin/gi", "sync"], env=self.env, capture_output=True)
        self.line(ev="seen", task="t1", private=True)
        self.ssh("")
        self.gi("sync")
        self.assertEqual(self.aside(), (0, 0))
        with open(f"{self.kept}/from/mac/record.jsonl") as f:
            self.assertIn("Plain title", f.read())  # it did arrive the first time

    def pair(self):
        from core import hub, record
        from core.routes import Routes
        mac, there = (record.Record(f"{self.home}/pair/{name}", name) for name in ("mac", "hermes"))

        class Adapter:
            name = "hermes"

            def swap(self, batch):
                return hub.take(there, json.loads(json.dumps(batch)))

        return mac, there, hub.Hub(mac, Adapter(), Routes(None, self.home), lambda text: self.said.append(text)), hub

    def test_a_record_without_marks_syncs_without_a_split_and_a_restore_is_found_by_its_time(self):
        self.said = []
        mac, there, link, hub = self.pair()

        def old(minute, n):
            with open(mac.path, "a") as f:
                f.write(json.dumps({"n": n, "ts": f"2030-01-01T10:{minute:02}:00-06:00", "machine": "mac", "ev": "stop"}) + "\n")

        old(1, 1)
        old(2, 2)
        link.sync()
        copy = f"{there.folder}/from/mac/record.jsonl"
        self.assertEqual(self.lines(mac.path), self.lines(copy))  # no mark was put on the copy
        link.sync()
        self.assertEqual(self.said, [])
        with open(mac.path) as f:
            first = f.readline()
        with open(mac.path, "w") as f:
            f.write(first)
        mac.events, mac.read_to, mac.at, mac.lines = [], 0, [], 0
        old(30, 2)  # as many lines as before, and another second one
        link.sync()
        link.sync()
        self.assertEqual(self.lines(mac.path), self.lines(copy))
        self.assertEqual(len(self.said), 1)

    def test_a_split_on_every_round_ends_in_an_error(self):
        self.said = []
        mac, there, link, hub = self.pair()
        mac.write({"ev": "stop"})
        rounds = []

        def swap(batch):
            rounds.append(1)
            self.assertLess(len(rounds), 10)
            return {"machine": "hermes", "record": None, "have": 0, "lines": [], "split": ["mac"]}

        link.adapter.swap = swap
        with self.assertRaisesRegex(Exception, "split on every round"):
            link.sync()

    def test_status_says_a_split_happened_for_a_week(self):
        self.more(2)
        self.gi("sync")
        before = self.gi("status")
        self.assertIsNone(self.split())
        self.backup("mac")
        self.more(2)
        self.gi("sync")
        self.restore("mac")
        self.assertIn("A split was repaired on ", self.gi("sync"))
        at = self.split()["at"]
        now = self.gi("status")
        self.assertIn(f"A split was repaired on {at[:10]} at {at[11:16]}: the copy of mac's lines was sent again.", now)
        self.assertEqual(len(now.splitlines()), len(before.splitlines()) + 1)
        self.assertIn("A split was repaired", self.on_hermes("status"))
        week_old = (datetime.datetime.now().astimezone() - datetime.timedelta(days=8)).isoformat(timespec="seconds")
        self.write("state/split.json", json.dumps({"at": week_old, "halves": ["mac"]}))
        self.assertNotIn("split", self.gi("status"))
        self.assertIsNone(self.split())

    def test_forty_thousand_lines_and_two_hundred_answers_within_a_second(self):
        self.said = []
        mac, there, link, hub = self.pair()
        who = lambda name, kind: {"name": name, "kind": kind}
        jordy, agent = who("jordy", "person"), who("pretend", "agent")
        for i in range(1, 201):
            mac.write(mac.message("task", ("jordy", "person"), ("pretend", "agent"), "made up", f"t{i}", attrs={"project": "made-up"}))
            mac.write(mac.message("question", ("pretend", "agent"), ("jordy", "person"), "Which?", f"t{i}"))
        cards = [e for e in mac.events if e["kind"] == "question"]
        mac.write(*[{"ev": "stop"} for _ in range(40000 - 400 - 200)])
        link.sync()
        there.write(*[{"ev": "forward", "id": f"f{i}", "re": c["id"], "task": c["task"], "text": "yes", "for": "mac", "via": "terminal", "routes": "",
                       "from": jordy, "to": agent} for i, c in enumerate(cards)])
        link.sync()
        self.assertEqual(sum(e["ev"] == "message" and e["kind"] == "answer" for e in mac.events), 200)
        self.assertGreaterEqual(len(mac.events), 40000)
        began = time.process_time()  # its own work, not what else the Mac does
        link.sync()
        self.assertLess(time.process_time() - began, 1)

    # what the review found

    def forward(self, there, card, id, words="yes"):
        """An answer given on Hermes, written straight into its record."""
        there.write({"ev": "forward", "id": id, "re": card["id"], "task": card["task"], "text": words, "for": "mac", "via": "terminal", "routes": "",
                     "from": {"name": "jordy", "kind": "person"}, "to": {"name": "pretend", "kind": "agent"}})

    def cards(self, mac, *tasks):
        for t in tasks:
            mac.write(mac.message("task", ("jordy", "person"), ("pretend", "agent"), "made up", t, attrs={"project": "made-up"}))
            mac.write(mac.message("question", ("pretend", "agent"), ("jordy", "person"), "Which?", t))
        return [e for e in mac.events if e.get("kind") == "question"]

    def keep_file(self, path, as_name):
        shutil.copy(path, f"{self.home}/{as_name}")
        return lambda: shutil.copy(f"{self.home}/{as_name}", path)

    def taken(self):
        """The answers in the pair's Mac record."""
        return [e["id"] for e in self.lines(f"{self.home}/pair/mac/record.jsonl") if e["ev"] == "message" and e["kind"] == "answer"]

    def test_an_answer_only_the_copy_still_has_is_taken_before_the_copy_is_set_aside(self):
        self.said = []
        mac, there, link, hub = self.pair()
        card, = self.cards(mac, "t1")
        there.write({"ev": "stop"})
        link.sync()
        put_back = [self.keep_file(mac.path, "early-mac"), self.keep_file(there.path, "early-hermes")]
        self.forward(there, card, "f1")
        link.sync()
        for p in put_back:  # both restored at once, the Mac by its record alone
            p()
        mac, there, link, hub = self.pair()
        link.sync()
        self.assertEqual(self.taken(), ["f1"])

    def test_an_answer_fetched_but_not_yet_taken_in_survives_a_restore_of_hermes(self):
        self.said = []
        mac, there, link, hub = self.pair()
        card, = self.cards(mac, "t1")
        there.write({"ev": "stop"})
        link.sync()
        put_back = self.keep_file(there.path, "early-hermes")
        self.forward(there, card, "f1")

        look = link.settle

        def stop(copy):
            if copy.state().forwards:
                raise KeyboardInterrupt
            look(copy)

        link.settle = stop  # the Mac stops between the lines coming in and their being looked at
        with self.assertRaises(KeyboardInterrupt):
            link.sync()
        put_back()
        mac, there, link, hub = self.pair()
        link.sync()
        self.assertEqual(self.taken(), ["f1"])

    def test_a_split_is_said_on_the_mac_though_the_reply_that_told_of_it_was_lost(self):
        self.more(2)
        self.gi("sync")
        self.backup("mac")
        self.more(2)
        self.gi("sync")
        self.restore("mac")
        run = f'"{sys.executable}" "{HERE}/tools/practice_hermes.py" ssh "{self.root}" "$@"'
        self.ssh(f"{run} > /dev/null; exit 255")
        self.gi("sync", code=1)
        self.ssh("")
        self.assertIn("A split was repaired", self.gi("sync"))
        self.assertEqual(self.split()["halves"], ["mac"])
        self.same()

    def test_a_mark_that_is_not_a_mark_is_not_sent(self):
        from core import hub
        at = "2030-01-01T10:00:00-06:00"
        for mark in ("Secret words", {"text": "Secret"}, ["Secret"], "aabbccdd Secret"):
            lines = [{"n": 1, "ts": at, "ev": "made-up", "mark": mark}, {"n": 2, "ts": None, "ev": "stop", "mark": mark},
                     {"n": 3, "ts": at, "ev": "seen", "task": "t1", "private": True, "mark": mark}]
            self.assertNotIn("Secret", json.dumps(hub.bare(lines, "mac")), mark)

    def test_a_damaged_line_on_hermes_is_an_error_not_in_step_and_never_a_loop(self):
        for after in (1, 600):
            with self.subTest(after):
                shutil.rmtree(f"{self.home}/pair", ignore_errors=True)
                self.said = []
                mac, there, link, hub = self.pair()
                first, second = self.cards(mac, "t1", "t2")
                self.forward(there, first, "f1")
                there.write({"ev": "stop"})
                there.write(*[{"ev": "stop"} for _ in range(after)])
                self.forward(there, second, "f2")
                with open(there.path) as f:
                    all_lines = f.readlines()
                all_lines[1] = "damaged\n"
                with open(there.path, "w") as f:
                    f.writelines(all_lines)
                mac, there, link, hub = self.pair()
                swap, rounds = link.adapter.swap, []

                def few(batch):
                    rounds.append(1)
                    self.assertLess(len(rounds), 10, "it goes round and round")
                    return swap(batch)

                link.adapter.swap = few
                with self.assertRaisesRegex(Exception, "damaged"):
                    link.sync()
                self.assertEqual(self.taken(), ["f1"])  # what came before it is in

    def test_the_second_of_two_answers_to_one_card_in_one_sync_is_refused(self):
        """What `settle` works out is out of date once it has added a line."""
        self.said = []
        mac, there, link, hub = self.pair()
        card, = self.cards(mac, "t1")
        self.forward(there, card, "f1")
        self.forward(there, card, "f2", "no")
        link.sync()
        self.assertEqual(self.taken(), ["f1"])
        self.assertEqual([e["id"] for e in self.lines(mac.path) if e["ev"] == "refused"], ["f2"])

    def test_hermes_runs_no_agent_and_the_mac_is_no_hub(self):
        self.assertIn("no agent", self.on_hermes("run", code=1))
        self.assertIn("no agent", self.on_hermes("try", "claude", code=1))
        self.assertIn("no repo", self.on_hermes("add", "x", "--repo", "made-up", code=1))
        self.assertIn("isn't a hub", self.gi("take", code=1))
        self.assertIn("person's command", self.on_hermes("questions", code=1, GI_JOB="x"))

    def test_hermes_agent_is_kept_out(self):
        sys.path.insert(0, HERE)
        from adapters.person import barred
        for i, (words, out) in enumerate(((b"/home/hermes/.hermes/tools/python/bin/python3\0-I\0-c", True), (b"-bash", False))):
            proc = f"{self.home}/proc{i}"
            for pid, up, line in ((os.getppid(), 77, b"bash"), (77, 1, words)):
                os.makedirs(f"{proc}/{pid}")
                with open(f"{proc}/{pid}/cmdline", "wb") as f:
                    f.write(line)
                self.write(f"proc{i}/{pid}/stat", f"{pid} (a) b) S {up} 0 0")
            self.assertEqual(barred(proc), out)

    def test_no_hub_no_call(self):
        self.write("config/settings.json", json.dumps({"machine": "mac", "agent": "pretend", "repos": {"made-up": {"path": self.repo}}}))
        self.ssh("")
        self.agent(test_gi_store.OK)
        self.add()
        self.gi("run")
        self.settle()
        self.assertFalse(os.path.exists(f"{self.home}/calls"))
        self.assertIsNone(self.json("status")["hub"])
        self.assertIn("no hub", self.gi("sync", code=1))

    def test_a_close_typed_on_hermes_ticks_it_and_one_passed_on_does_not(self):
        self.set(store=True)
        self.agent('job("end", "done", "ok")')
        for tid in ("1", "2"):
            self.put(tid)
        self.gi("run")
        self.gi("sync")
        self.on_hermes("answer", "mac-1", "close", typed=False)
        self.on_hermes("answer", "mac-2", "close")
        self.gi("sync")
        self.until(lambda: self.there("2")["checked"])
        self.gi("sync")
        self.on_hermes("questions")  # its copy of our record still reads
        self.assertFalse(self.there("1")["checked"])


    def test_a_line_added_while_a_sync_is_out_goes_with_the_next_round(self):
        sys.path.insert(0, HERE)
        from core import hub, record
        from core.routes import Routes
        mac, there = (record.Record(f"{self.home}/{name}", name) for name in ("mac", "hermes"))
        mac.write({"ev": "stop"})
        batches, busy = [], []

        class Adapter:
            name = "hermes"

            def swap(self, batch):
                batches.append(len(batch["lines"]))
                if busy:
                    record.Record(mac.folder, "mac").write(busy.pop())  # another `gi`, in the middle of it
                return hub.take(there, json.loads(json.dumps(batch)))

        link = hub.Hub(mac, Adapter(), Routes(None, self.home), print)
        link.sync()
        busy.append({"ev": "stop"})
        link.sync()
        self.assertEqual(batches, [1, 0, 1])
        self.assertEqual(self.lines(mac.path), self.lines(f"{there.folder}/from/mac/record.jsonl"))
        link.adapter.swap = lambda batch: {"machine": "hermes", "record": None, "have": 2, "lines": []}
        mac.write({"ev": "stop"})
        with self.assertRaisesRegex(Exception, "doesn't take our lines"):
            link.sync()


def main():
    names = unittest.TestLoader().getTestCaseNames(Hub)
    timed = [n for n in names if "within" in n]

    def one(name):
        return subprocess.run([sys.executable, "-W", "ignore", os.path.realpath(__file__), f"Hub.{name}"], capture_output=True, text=True)

    with ThreadPoolExecutor(5) as pool:
        done = [*pool.map(one, [n for n in names if n not in timed]), *map(one, timed)]
    failed = [r.stdout + r.stderr for r in done if r.returncode]
    if failed:
        sys.exit("\n".join(failed))
    print(f"{len(done)} tests passed")
    summary(done)


if __name__ == "__main__":
    unittest.main() if sys.argv[1:] else main()
