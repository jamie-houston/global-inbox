"""What the screens get of Hermes's jobs: named fields only, errors checked and cut. Made-up jobs and a made-up
dashboard on this machine."""
import http.server
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

from paths import BIN
import shapes
from adapters import jobs_dashboard

AGENT = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "GI_JOB")
JOB = {"id": "made-up", "name": "Made up", "group": "do", "what": "Does a made-up thing.", "result": "Nowhere", "link": "", "when": "0 8 * * *",
       "last": 1000, "status": "ok", "error": "", "ai": True, "cost": {"run": 0.5, "month": 2}, "press": ["run", "pause"], "next": None, "before": []}


class Server(http.server.BaseHTTPRequestHandler):
    code, body = 200, {}
    pressed, answer = [], (200, {"ok": True, "said": "Paused."})

    def do_POST(self):
        sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.pressed.append((self.path, self.headers["X-Dash"], sent))
        self.send_response(self.answer[0])
        self.end_headers()
        self.wfile.write(json.dumps(self.answer[1]).encode())

    def do_GET(self):
        self.send_response(self.code if self.path == "/api/jobs" else 404)
        self.end_headers()
        self.wfile.write(json.dumps(self.body).encode())

    def log_message(self, *_):
        pass


class Jobs(unittest.TestCase):
    def setUp(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}/"
        Server.code, Server.body = 200, {"at": 2000, "jobs": [JOB]}
        Server.pressed, Server.answer = [], (200, {"ok": True, "said": "Paused."})

    def test_only_named_fields_and_no_value_that_may_not_be_saved(self):
        secret = "sk-ant-" + "a1B2c3D4" * 6  # made up
        Server.body = {"at": 2000, "jobs": [{**JOB, "prompt": "not for a screen", "error": f"refused {secret}", "status": "failed"},
                                            {**JOB, "id": "long", "error": "no " * 100, "status": "odd", "cost": "much"}]}
        first, second = jobs_dashboard.fetch(self.url)["list"]
        self.assertEqual(set(first), set(JOB))
        self.assertNotIn(secret, json.dumps(first))
        self.assertTrue(first["error"])
        self.assertEqual((len(second["error"]), second["status"], second["cost"]), (120, "new", None))

    def test_what_the_run_records_say_of_a_job_passes_and_nothing_else_under_those_names(self):
        said = {"running": True, "since": 500, "ended": 400, "by": "you", "how": "failed", "usual": 20}
        got = jobs_dashboard.job({"id": "a", **said})
        self.assertEqual({k: got[k] for k in said}, said)
        got = jobs_dashboard.job({"id": "a", "running": "yes", "since": "x", "ended": [1], "by": "someone", "how": "words", "usual": {}})
        self.assertFalse(set(said) & set(got))  # what can't be right isn't there, and an older server says none of them

    def test_no_address_channel_or_token_in_an_error_also_where_it_is_cut(self):
        for what in ("made.up@example.com", "discord:1234567890123456789", "https://made-up.example/a?b=c", "10.20.30.40", "/home/madeup/notes/x.md", "Zx9" * 9):
            Server.body = {"at": 2000, "jobs": [{**JOB, "status": "failed", "error": f"no reply from {what} today"}]}
            self.assertEqual(jobs_dashboard.fetch(self.url)["list"][0]["error"], "no reply from … today", what)
        Server.body = {"at": 2000, "jobs": [{**JOB, "status": "failed", "error": "no " * 36 + "sk-ant-" + "a1B2c3D4" * 6}]}
        self.assertNotIn("sk-ant", jobs_dashboard.fetch(self.url)["list"][0]["error"])

    def test_what_was_read_last_stays_when_the_server_is_away(self):
        jobs = jobs_dashboard.Jobs(self.url)
        jobs.fetch()
        self.assertEqual((jobs.read()["failed"], [j["id"] for j in jobs.read()["list"]]), (False, ["made-up"]))
        Server.code = 502
        jobs.fetch()
        self.assertEqual((jobs.got["failed"], jobs.got["at"], len(jobs.got["list"])), (True, 2000, 1))

    def test_reading_does_not_wait_for_the_server(self):
        jobs = jobs_dashboard.Jobs(self.url)
        self.assertEqual(jobs.read()["list"], [])
        for _ in range(100):
            if jobs.read()["at"]:
                break
            time.sleep(0.02)
        self.assertEqual(jobs.read()["at"], 2000)

    def read_jobs(self):
        jobs = jobs_dashboard.Jobs(self.url)
        jobs.fetch()
        return jobs

    def test_a_press_goes_on_once_and_the_list_is_read_anew(self):
        jobs = self.read_jobs()
        Server.body = {"at": 2100, "jobs": [{**JOB, "status": "off", "press": ["resume"]}]}
        self.assertEqual(jobs.press("made-up", "pause", "p1"), (200, "Paused."))
        self.assertEqual(jobs.press("made-up", "pause", "p1"), (200, "Paused."))  # the same press, sent again
        self.assertEqual(Server.pressed, [("/api/jobs", "1", {"name": "made-up", "do": "pause"})])
        self.assertEqual(jobs.got["list"][0]["press"], ["resume"])

    def test_an_old_answer_is_not_given_to_a_later_press(self):
        """The page keeps a press's name when no reply came, so the same name can come again hours later, or after the job was turned on again."""
        jobs = self.read_jobs()
        jobs.press("made-up", "pause", "p1")
        jobs.press("made-up", "run", "p2")
        jobs.press("made-up", "pause", "p1")
        self.assertEqual([sent["do"] for _, _, sent in Server.pressed], ["pause", "run", "pause"])
        with unittest.mock.patch.object(jobs_dashboard, "SAME", 0):
            jobs.press("made-up", "pause", "p1")
        self.assertEqual(len(Server.pressed), 4)

    def test_only_a_button_that_is_on_the_list_goes_on(self):
        jobs = self.read_jobs()
        for ident, do in (("made-up", "resume"), ("made-up", "remove"), ("other", "run")):
            self.assertEqual(jobs.press(ident, do, f"p-{ident}-{do}"), (409, jobs_dashboard.CANT), (ident, do))
        self.assertEqual(Server.pressed, [])
        self.assertEqual(jobs.press("made-up", "run", "p1")[0], 200)
        self.assertEqual(jobs.press("made-up", "pause", "p1"), (409, jobs_dashboard.CANT))  # one press name, one thing

    def test_what_hermes_said_is_what_is_said(self):
        jobs = self.read_jobs()
        Server.answer = (409, {"error": "It is already running, so it wasn't started again."})
        self.assertEqual(jobs.press("made-up", "run", "p1"), (409, "It is already running, so it wasn't started again."))
        Server.answer = (500, {"other": 1})
        self.assertEqual(jobs.press("made-up", "run", "p2"), (502, "Not done. Hermes didn't take it."))
        jobs.url = "http://127.0.0.1:1"
        self.assertEqual(jobs.press("made-up", "run", "p3"), (502, "Not done. Hermes's dashboard is down."))

    def asked(self, *more, env={}):
        with tempfile.TemporaryDirectory() as home:  # no settings, no launchd agents
            out = subprocess.run([sys.executable, f"{BIN}/gi", "jobs", "--json", *more], env={**{k: v for k, v in os.environ.items() if k not in AGENT}, "HOME": home, **env}, capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_command_the_mac_s_screen_asks(self):
        got = self.asked("--server", self.url)
        self.assertEqual((got["server"]["failed"], [j["id"] for j in got["server"]["list"]], got["macs"]), (False, ["made-up"], []))
        Server.code = 502
        self.assertEqual(self.asked("--server", self.url)["server"], {"at": None, "list": [], "failed": True})
        self.assertIsNone(self.asked()["server"])  # no server in the settings: no error

    def test_the_mac_s_press_and_never_a_session_s(self):
        got = self.asked("--server", self.url, "--press", "made-up", "pause")
        self.assertEqual(got, {"ok": True, "said": "Paused."})
        for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
            got = self.asked("--server", self.url, "--press", "made-up", "run", env={name: "1"})
            self.assertEqual(got, {"ok": False, "said": "Only you can press this, on the screen or the phone."}, name)
        self.assertEqual(len(Server.pressed), 1)

    def test_a_press_on_one_of_the_mac_s_own_needs_no_server_and_never_a_session(self):
        label = "com.example.weekly-summary"
        with tempfile.TemporaryDirectory() as home:
            agents, config, tools = f"{home}/Library/LaunchAgents", f"{home}/config", f"{home}/tools"
            for folder in (agents, config, tools):
                os.makedirs(folder)
            with open(f"{agents}/{label}.plist", "wb") as f:
                plistlib.dump({"Label": label, "StartInterval": 60}, f)
            with open(f"{config}/settings.json", "w") as f:
                json.dump({"jobs": {label: {"name": "Weekly summary", "run": True}}}, f)
            with open(f"{tools}/launchctl", "w") as f:  # a stand-in: it writes down what it was asked
                f.write(f'#!/bin/sh\necho "$1" >> "{home}/asked"\n')
            os.chmod(f"{tools}/launchctl", 0o755)
            env = {"HOME": home, "GI_CONFIG": config, "PATH": f"{tools}:{os.environ['PATH']}"}
            got = self.asked("--press", f"mac-{label}", "run", env={**env, "CLAUDECODE": "1"})
            self.assertEqual(got["ok"], False)
            self.assertFalse(os.path.exists(f"{home}/asked"))
            self.assertEqual(self.asked("--press", f"mac-{label}", "run", env=env), {"ok": True, "said": "Started"})
            with open(f"{home}/asked") as f:
                self.assertEqual(f.read().split(), ["print", "print", "kickstart"])
            self.assertEqual([(j["id"], j["press"]) for j in self.asked(env=env)["macs"][0]["list"]], [(f"mac-{label}", ["run"])])

    def test_the_saved_shape(self):
        """`shapes/gi-jobs.json`: the list as the Mac's screen gets it, with the server's jobs, one of ours, and named ones that are right and wrong."""
        label = "com.example.weekly-summary"
        day = {"kind": "day", "hours": [8], "minute": 0}
        timed = {**JOB, "press": ["run", "pause", "often"], "why": "A made-up why.", "asks": "each run",
                 "often": {"kinds": ["day", "week"], "mins": [], "now": day, "usual": day, "usual_line": "0 8 * * *"}}
        Server.body = {"at": 2000, "jobs": [timed, {**JOB, "id": "other", "name": "Other", "status": "failed", "error": "no answer", "last": None, "ai": False, "cost": None, "press": []}]}
        with tempfile.TemporaryDirectory() as home:
            agents, config, tools = f"{home}/Library/LaunchAgents", f"{home}/config", f"{home}/tools"
            for folder in (agents, config, tools):
                os.makedirs(folder)
            open(f"{home}/log", "w").close()
            os.utime(f"{home}/log", (1000, 1000))
            for name in (label, "com.global-inbox.check"):
                with open(f"{agents}/{name}.plist", "wb") as f:
                    plistlib.dump({"Label": name, "StartCalendarInterval": {"Hour": 8, "Minute": 0}, "StandardOutPath": f"{home}/log"}, f)
            with open(f"{config}/settings.json", "w") as f:
                json.dump({"machine": "mac", "jobs": {label: {"name": "Weekly summary", "what": "What was done this week.", "result": "A note", "run": True},
                                                      "com.example.gone": {"name": "Gone"}}}, f)
            with open(f"{tools}/launchctl", "w") as f:
                f.write("#!/bin/sh\necho 'last exit code = 0'\n")
            os.chmod(f"{tools}/launchctl", 0o755)
            got = self.asked("--server", self.url, env={"HOME": home, "GI_CONFIG": config, "PATH": f"{tools}:{os.environ['PATH']}"})
        shapes.check("gi-jobs", got)
        got["macs"][0]["at"] = 2000
        for j in got["macs"][0]["list"]:
            j["next"] = j["next"] and 3000  # from the clock
        self.assertEqual(got, shapes.load("gi-jobs"))  # all of it is made up, so the words are the same too


if __name__ == "__main__":
    unittest.main()
