"""`gi status --week` on a made-up record, and waiting for a plan's reset time with the pretend agent."""
import datetime
import json
import subprocess
import sys
import time
import unittest

from paths import ROOT
import practice_lock
import shapes
import test_gi

practice_lock.require()


def at(minutes_ago):
    return (datetime.datetime.now().astimezone() - datetime.timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")


def said(kind, task, text, ident, minutes_ago, person=False, **more):
    who, other = {"name": "robin", "kind": "person"}, {"name": "pretend", "kind": "agent"}
    return dict({"ev": "message", "ts": at(minutes_ago), "id": ident, "kind": kind, "task": task, "from": who if person else other,
                 "to": other if person else who, "text": text}, **more)


def began(task, run, minutes_ago):
    return {"ev": "started", "ts": at(minutes_ago), "task": task, "run": run, "agent": "pretend", "with": [], "bare": True}


def ended(task, run, how, minutes_ago, **more):
    return dict({"ev": "ended", "ts": at(minutes_ago), "task": task, "run": run, "how": how, "text": ""}, **more)


def listed(task, title, minutes_ago):
    return {"ev": "seen", "ts": at(minutes_ago), "task": task, "title": title, "project": "made-up", "on": True, "bare": True, "agent": "pretend"}


class Week(test_gi.Loop):
    def record(self, *events):
        import os
        os.makedirs(f"{self.home}/state", exist_ok=True)
        self.write("state/record.jsonl", "".join(json.dumps(dict({"n": n, "machine": "mac"}, **e)) + "\n" for n, e in enumerate(events, 1)))

    def task_line(self, name, minutes_ago, **attrs):
        return said("task", name, "Paint", f"{name}-new", minutes_ago, person=True, attrs=dict({"project": "made-up"}, **attrs))

    def test_the_seven_numbers_are_counted_from_the_record(self):
        old = 8 * 24 * 60
        self.record(
            self.task_line("t8", old), began("t8", "t8-1", old), said("question", "t8", "Still?", "q8", old, choices=["yes"]), ended("t8", "t8-1", "asked", old),  # still open: counted
            self.task_line("t9", old), began("t9", "t9-1", old), ended("t9", "t9-1", "cant", old, cost=5.0),  # over a week ago: not counted
            {"ev": "worker", "ts": at(300), "agent": "pretend", "model": "script", "mix": "Short"},
            self.task_line("t1", 300, ref="r1", agent="pretend"), listed("t1", "Paint", 300), listed("t1", "Paint it red", 300), began("t1", "t1-1", 299),
            said("question", "t1", "Which?", "q1", 298, choices=["red"]), ended("t1", "t1-1", "asked", 298, cost=0.5),
            said("answer", "t1", "red", "a1", 288, person=True, re="q1", via="terminal"),
            {"ev": "seen", "ts": at(280), "task": "t1", "on": False},  # its label taken off: a line with no title
            began("t1", "t1-2", 279),
            said("finished", "t1", "Done", "f1", 278, choices=["close"]), ended("t1", "t1-2", "done", 278, cost=0.25),
            said("answer", "t1", "not that red", "a2", 248, person=True, re="f1", via="hermes, screen"),
            self.task_line("t2", 200), began("t2", "t2-1", 199), said("cant", "t2", "No file", "c2", 198, choices=["close"]),
            ended("t2", "t2-1", "cant", 198), said("answer", "t2", "it is a.txt", "a3", 138, person=True, re="c2", via="screen"),
            began("t2", "t2-2", 137), ended("t2", "t2-2", "later", 136, counts=False),
            self.task_line("t3", 130), began("t3", "t3-1", 129), said("question", "t3", "Now?", "q3", 120, choices=["yes"]),
            ended("t3", "t3-1", "asked", 120, cost=1.0),
            self.task_line("t4", 110), began("t4", "t4-1", 109), said("question", "t4", "Sure?", "q4", 108, choices=["yes"]),
            ended("t4", "t4-1", "asked", 108, cost=0.1), {"ev": "closed", "ts": at(100), "task": "t4"})
        out = self.gi("status", "--week")
        lines = {l.split(".")[0]: l for l in out.splitlines() if l[:2] in [f"{n}." for n in range(1, 8)]}
        self.assertEqual(sorted(lines), list("1234567"), out)
        self.assertIn("done 1, asked 3, blocked 0, can't 1, try later 1 (1 of them the agent couldn't run: no room, no sign-in or no connection)", lines["1"])
        self.assertIn("3 questions asked", lines["2"])
        self.assertIn("1 of 1 finished tasks you answered went back", lines["2"])
        self.assertIn("median 10, longest 10 (1 answered)", lines["3"])
        self.assertIn("2 still open (oldest 192 h), 1 closed without an answer", lines["3"])
        self.assertIn("1 task(s) got new words", lines["4"])
        self.assertIn("1 got your words after a can't", lines["4"])
        self.assertIn("“Short” 1", lines["5"])
        self.assertIn("1 task(s) named an agent", lines["5"])
        self.assertIn("$1.85 at list price over 3 task(s), $0.62 each, most $1.00 (t3)", lines["6"])
        self.assertIn("2 run(s) didn't say", lines["6"])
        self.assertIn("not in the record", lines["7"])
        self.assertIn("hermes 1, screen 1, terminal 1", lines["7"])

    def test_an_empty_week_says_so_and_takes_no_json(self):
        out = self.gi("status", "--week")
        self.assertIn("done 0, asked 0", out)
        self.assertIn("nothing answered", out)
        self.call("status", "--week", "--json", code=2)

    def waiting(self):
        with open(f"{self.home}/out") as f:
            return "waiting for pretend's plan" in f.read()

    def once_out_of_room(self, seconds):
        """The first run says it has no room and when it will; the next one does the task."""
        self.agent(f'''flag = {self.home!r} + "/was-out"
if not os.path.exists(flag):
    open(flag, "w").close()
    sys.exit(f"no room, back at {{time.time() + {seconds}}}")
job("end", "done", "Painted")''')
        self.add()

    def test_a_run_that_is_on_waits_for_the_reset_time_and_carries_on(self):
        self.once_out_of_room(15)  # two looks at the status fit in it, also on a busy Mac
        w = self.worker()
        self.until(self.waiting)
        status = self.json("status")
        self.assertTrue(next(a for a in status["agents"] if a["name"] == "pretend")["room"])
        self.assertIn("pretend is out of room until", self.gi("status"))
        w.wait(60)
        self.assertEqual(self.task()["ended"], "done")
        self.assertIsNone(next(a for a in self.json("status")["agents"] if a["name"] == "pretend")["room"])

    def test_the_status_keeps_its_saved_shape_after_a_view_was_worked_and_nothing_was_done(self):
        """`check` and `install mac` compare the live answer with it."""
        self.record({"ev": "worker", "ts": at(9), "agent": "pretend", "model": "script", "mix": "Agent tasks"}, self.task_line("t1", 8),
                    began("t1", "t1-1", 7), ended("t1", "t1-1", "later", 6, counts=False, until=int(time.time()) + 3600))
        shapes.check("gi-status", self.json("status"))

    def test_stop_ends_the_wait(self):
        self.once_out_of_room(3600)
        w = self.worker()
        self.until(self.waiting)
        self.gi("stop")
        w.wait(30)
        self.assertEqual(self.task()["state"], "todo")
        self.assertIn("pretend is out of room until", self.gi("status"))  # known after the run too

    def test_claude_gives_a_reset_time_only_when_it_says_it_refused(self):
        soon = int(time.time()) + 3600
        event = lambda status, when: json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": status, "resetsAt": when, "rateLimitType": "five_hour"}})
        logs = [event("rejected", soon), event("allowed_warning", soon), "You've hit your 5-hour limit · resets 11:30pm (America/Matamoros)",
                event("rejected", int(time.time()) - 120), event("rejected", soon + 999999999), event("rejected", "soon"), event("rejected", soon) + "\n" + event("allowed", soon),
                'gatekeeper: opened a.example\n{"rate_limit_info": 5}\n{broken']
        code = "import json, sys; sys.path[:0] = [sys.argv[1], sys.argv[1] + '/tools']; from adapters import agent_claude as c; print(json.dumps([c.resets(l) for l in sys.argv[2:]]))"
        r = subprocess.run([sys.executable, "-c", code, ROOT, *logs], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [soon + 60, None, None, None, None, None, None, None])


    def test_a_run_that_fails_the_moment_its_plan_resets_waits_a_minute_and_not_for_ever(self):
        code = "import json, sys, time; sys.path[:0] = [sys.argv[1], sys.argv[1] + '/tools']; from adapters import agent_claude as c; now = time.time(); print(json.dumps([" \
               "(c.resets(json.dumps({'type': 'rate_limit_event', 'rate_limit_info': {'status': 'rejected', 'resetsAt': now - ago}})) or 0) - now for ago in (5, 90)]))"
        r = subprocess.run([sys.executable, "-c", code, ROOT], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        just, long_ago = json.loads(r.stdout)
        self.assertAlmostEqual(just, 55, delta=1)
        self.assertLess(long_ago, 0)  # None

    def test_the_words_of_a_file_it_read_say_nothing_of_the_plan_when_a_long_log_is_cut_inside_a_step(self):
        self.agent(f'''import json
print(json.dumps({{"type": "user", "text": "x" * 1_200_000 + " log in, SECRET WORDS of a file"}}))
print(json.dumps({{"type": "system"}}))
sys.exit("odd end")''')
        self.add()
        self.env["GI_PRETEND_ENDS_AS_CLAUDE"] = "1"
        self.gi("run")
        end = [json.loads(l) for l in open(f"{self.home}/state/record.jsonl") if '"ended"' in l][-1]
        self.assertIn("odd end", end["text"])
        self.assertNotIn("SECRET", end["text"])
        self.assertTrue(end["counts"])


for name in [n for n in dir(test_gi.Loop) if n.startswith("test_")]:
    setattr(Week, name, None)  # its setup is wanted, not its tests

if __name__ == "__main__":
    unittest.main()
