"""An alert's task names its check and closes itself. Made-up checks and a made-up Todoist.

    python3 -m unittest test_alert_clear      (from this folder)
"""
import contextlib, io, json, os, runpy, socket, subprocess, sys, tempfile, types, unittest, urllib.parse, urllib.request
from datetime import timedelta
from pathlib import Path
from unittest import mock

import test_reaching
from test_reaching import HERE, alertlib

REAL_CLOSE = getattr(alertlib, "_close_task", None)
MODULES = HERE / "alerts/modules"


class Base(test_reaching.Base):
    """The real runner over made-up checks: each prints `<id>.out` and exits with `<id>.rc`."""

    def setUp(self):
        super().setUp()
        self.todo, self.comments, self.closed, self.texts = {}, [], [], []
        self.todoist_up, self.close_works = True, True
        self.subtasks = {}
        (self.tmp / "modules").mkdir()

        def create(title, message, area, priority):
            self.created.append((title, area, priority))
            self.texts.append(message)
            tid = f"T{len(self.created)}"
            self.todo[tid] = {"checked": False, "content": title}
            return tid

        def todoist(path, data=None):
            if not self.todoist_up:
                raise OSError("Todoist isn't answering")
            if path == "sync":
                cmd, = json.loads(urllib.parse.parse_qs(data.decode())["commands"][0])
                if cmd["type"] == "note_add":
                    self.comments.append((cmd["args"]["item_id"], cmd["args"]["content"]))
                return {"sync_status": {cmd["uuid"]: "ok"}}
            if path.startswith("tasks?parent_id="):
                return {"results": self.subtasks.get(path.split("=")[1], [])}
            return dict(self.todo[path.split("/")[1]])

        def close(tid):
            if not self.close_works:
                raise RuntimeError("refused")
            self.todo[tid]["checked"] = True
            self.closed.append(tid)

        for name, value in {"_create_task": create, "_todoist": todoist, "_close_task": close}.items():
            p = mock.patch.object(alertlib, name, value)
            p.start()
            self.addCleanup(p.stop)

    def module(self, mid="disk", closes=True, tier="nudge", out="", rc=0):
        d = str(self.tmp)
        (self.tmp / "modules" / f"{mid}.py").write_text(
            f"# alert-name: The {mid} check\n# every: 5m\n# tier: {tier}\n# cooldown: 4h\n" + ("# closes: yes\n" if closes else "")
            + f"import sys\nfrom pathlib import Path\nsys.stdout.write(Path({d!r}, '{mid}.out').read_text())\n"
              f"sys.exit(int(Path({d!r}, '{mid}.rc').read_text()))\n")
        self.says(out, mid, rc)

    def says(self, out="", mid="disk", rc=0):
        (self.tmp / f"{mid}.out").write_text(out)
        (self.tmp / f"{mid}.rc").write_text(str(rc))

    def run_checks(self, out=None, mid="disk", rc=0, after=timedelta(minutes=5)):
        if out is not None:
            self.says(out, mid, rc)
        self.clock += after
        real = subprocess.run
        printed = io.StringIO()
        # not the runner's HOME: on a Mac, anything under /home waits seconds for the automounter
        check = lambda cmd, **kw: real([sys.executable, cmd[1]], **dict(kw, env=dict(kw["env"], HOME=str(self.tmp))))
        with mock.patch.object(subprocess, "run", check), \
                mock.patch.dict(sys.modules, {"reviewlib": types.SimpleNamespace(sync=lambda k: None)}), \
                contextlib.redirect_stdout(printed):
            runpy.run_path(str(HERE / "alerts/alert-runner.py"))
        return printed.getvalue()

    def tasks(self):
        return json.loads((self.tmp / "tasks.json").read_text())

    def history(self):
        return (self.tmp / "history.log").read_text()


FULL = "full\tThe disk is full\n"


class Closes(Base):
    def test_two_clean_runs_close_the_task_with_a_comment_and_no_push(self):
        self.module()
        self.run_checks(FULL)
        self.assertEqual((len(self.created), len(self.pushes)), (1, 1))
        self.run_checks("")
        self.assertEqual(self.closed, [])  # one clean run isn't enough
        self.run_checks("")
        self.assertEqual(self.closed, ["T1"])
        self.assertEqual(self.comments, [("T1", f"Cleared by itself, {self.clock:%H:%M}")])
        self.assertIn(f"\tdisk\tcleared\tCleared by itself, {self.clock:%H:%M}: The disk check\tfull\n", self.history())
        self.assertEqual((self.tasks(), len(self.pushes), self.discord), ({}, 1, []))

    def test_a_cleared_line_is_nothing_to_review(self):
        self.module()
        for out in (FULL, "", ""):
            self.run_checks(out)
        items = alertlib.review_items({}, alertlib.history())
        self.assertEqual([(i["key"], i["count"]) for i in items], [("full", 1)])

    def test_a_failed_run_in_between_keeps_it_open(self):
        self.module()
        for out, rc in ((FULL, 0), ("", 0), ("", 1), ("", 0)):
            self.run_checks(out, rc=rc)
        self.assertEqual(self.closed, [])
        self.run_checks("")
        self.assertEqual(self.closed, ["T1"])

    def test_the_first_run_after_an_install_closes_nothing(self):
        self.module()
        self.run_checks(FULL)
        state = json.loads((self.tmp / "state.json").read_text())
        del state["disk"]["seen"]  # what the old runner left
        (self.tmp / "state.json").write_text(json.dumps(state))
        self.run_checks("")
        self.assertEqual(self.closed, [])

    def test_a_switched_off_check_starts_counting_again(self):
        self.module()
        self.run_checks(FULL)
        self.run_checks("")
        (self.tmp / "config.json").write_text('{"disk": {"enabled": false}}')
        for _ in range(3):
            self.run_checks("")
        (self.tmp / "config.json").write_text("{}")
        self.run_checks("")
        self.assertEqual(self.closed, [])

    def test_a_run_that_could_not_look_closes_nothing_and_is_not_sent(self):
        self.module()
        self.run_checks(FULL)
        for _ in range(3):
            self.run_checks("#unsure\n")
        self.run_checks("")
        self.assertEqual((self.closed, len(self.pushes)), ([], 1))
        self.assertNotIn("unsure", self.history())

    def test_one_problem_held_leaves_the_others_to_close(self):
        self.module()
        self.run_checks(FULL + "mem\tLow memory\n")
        self.run_checks("#unsure full\n")
        self.run_checks("#unsure full\n")
        self.assertEqual(self.closed, ["T2"])
        self.assertEqual(list(self.tasks()), ["disk|full"])

    def test_a_dismissed_or_snoozed_problem_still_reported_stays_open(self):
        for decision in ({"decision": "dismiss"}, {"decision": "snooze", "until": (self.clock + timedelta(days=9)).isoformat()}):
            with self.subTest(decision["decision"]):
                self.module()
                self.run_checks(FULL)
                (self.tmp / "reviews.json").write_text(json.dumps({"disk|full": decision}))
                for _ in range(3):
                    self.run_checks(FULL)
                self.assertEqual(self.closed, [])

    def test_a_check_without_the_line_closes_nothing(self):
        self.module(closes=False)
        for out in (FULL, "", "", ""):
            self.run_checks(out)
        self.assertEqual((self.closed, self.comments, list(self.tasks())), ([], [], ["disk|full"]))

    def test_the_same_key_with_another_date_is_the_same_problem(self):
        self.module()
        self.run_checks("err-a-2026-12-21T01:00:00\tfailed\n")
        for hour in "234":
            self.run_checks(f"err-a-2026-12-22T0{hour}:00:00\tfailed\n")
        self.assertEqual(self.closed, [])

    def test_two_alerts_on_one_task_close_only_when_both_are_gone(self):
        self.module()
        self.run_checks("low|2026-12-07\ta\nlow|2027-01-07\tb\n")
        for _ in range(3):
            self.run_checks("low|2027-01-07\tb\n")
        self.assertEqual(self.closed, [])

    def test_a_ticked_task_is_left_alone_and_the_return_is_new(self):
        self.module()
        self.run_checks(FULL)
        self.todo["T1"]["checked"] = True
        self.run_checks("")
        self.run_checks("")
        self.assertEqual((self.closed, self.comments, self.tasks()), ([], [], {}))
        self.assertNotIn("cleared", self.history())
        self.run_checks(FULL)
        self.assertEqual(self.tasks(), {"disk|full": "T2"})

    def test_a_task_jordy_made_their_own_stays_open(self):
        for own in ("renamed", "subtask"):
            with self.subTest(own):
                self.module(own, out=FULL)
                self.run_checks(mid=own)
                tid = self.tasks()[f"{own}|full"]
                if own == "renamed":
                    self.todo[tid]["content"] = "Buy a bigger disk"
                else:
                    self.subtasks[tid] = [{"id": "S1", "content": "Look at the old backups"}]
                for _ in range(3):
                    self.run_checks("", mid=own)
                self.assertEqual((self.closed, self.comments), ([], []))
                self.assertNotIn(f"{own}|full", self.tasks())  # it is theirs now: a return gets a task of its own
                self.run_checks(FULL, mid=own)
                self.assertNotEqual(self.tasks()[f"{own}|full"], tid)
                (self.tmp / "modules" / f"{own}.py").unlink()

    def test_a_task_whose_title_was_never_noted_stays_open(self):
        self.module()
        self.run_checks(FULL)
        (self.tmp / "task-titles.json").unlink()  # A task from before the titles were noted
        self.run_checks("")
        self.run_checks("")
        self.assertEqual((self.closed, self.comments), ([], []))

    def test_an_alarm_that_comes_back_inside_its_cooldown_gets_a_task_and_no_push(self):
        self.module(tier="alarm")
        for _ in range(3):  # it flaps
            for out in (FULL, "", ""):
                self.run_checks(out)
        self.run_checks(FULL)  # 50 minutes after the push, well inside the 4 h cooldown
        self.assertEqual([p[2] for p in self.pushes], ["Hermes urgent"])
        self.assertEqual((len(self.discord), self.tasks()), (1, {"disk|full": "T4"}))
        self.run_checks(FULL)  # the next run makes no second task
        self.assertEqual(len(self.created), 4)
        self.run_checks(FULL, after=timedelta(hours=4))  # still there once the cooldown is over
        self.assertEqual((len(self.pushes), len(self.created)), (2, 4))

    def test_an_alarm_back_after_its_cooldown_pushes_with_a_new_task(self):
        self.module(tier="alarm")
        for out in (FULL, "", ""):
            self.run_checks(out)
        self.run_checks(FULL, after=timedelta(hours=4))
        self.assertEqual([p[2] for p in self.pushes], ["Hermes urgent", "Hermes urgent"])
        self.assertEqual(self.tasks(), {"disk|full": "T2"})

    def test_a_long_cooldown_holds_a_return_for_four_hours_only(self):
        self.module(tier="alarm")
        check = self.tmp / "modules/disk.py"
        check.write_text(check.read_text().replace("cooldown: 4h", "cooldown: 3d"))
        for out in (FULL, "", "", FULL):
            self.run_checks(out)
        self.assertEqual((len(self.pushes), len(self.created)), (1, 2))
        self.run_checks(FULL, after=timedelta(hours=4))  # still there: pushed, on the task it has
        self.assertEqual((len(self.pushes), len(self.created)), (2, 2))
        self.run_checks(FULL, after=timedelta(hours=5))  # it never went away: the check's own cooldown
        self.assertEqual(len(self.pushes), 2)
        for out in ("", "", FULL):  # away and back nine hours after its push
            self.run_checks(out)
        self.assertEqual((len(self.pushes), len(self.created)), (3, 3))

    def test_a_task_that_couldnt_be_made_on_the_return_is_tried_again(self):
        self.module(tier="alarm")
        for out in (FULL, "", ""):
            self.run_checks(out)
        with mock.patch.object(alertlib, "_create_task", side_effect=RuntimeError("no store")):
            self.run_checks(FULL)
        self.run_checks(FULL)
        self.assertEqual((len(self.pushes), self.tasks()), (1, {"disk|full": "T2"}))

    def test_a_nudge_that_comes_back_the_same_day_gets_its_task_and_no_second_push(self):
        self.module()
        for out in (FULL, "", "", FULL):
            self.run_checks(out)
        self.assertEqual((len(self.pushes), self.tasks()), (1, {"disk|full": "T2"}))
        self.assertEqual(self.state()["count"], 1)

    def test_the_broken_check_task_closes_once_the_check_runs_again(self):
        self.module(tier="alarm")
        self.run_checks("", rc=1)
        self.assertEqual(list(self.tasks()), ["disk|broken"])
        self.run_checks("")
        self.run_checks("")
        self.assertEqual(self.closed, ["T1"])
        self.run_checks("", rc=1)
        self.assertEqual(self.tasks(), {"disk|broken": "T2"})

    def test_todoist_not_answering_keeps_the_task_and_alerts_still_go_out(self):
        self.module()
        self.run_checks(FULL)
        self.run_checks("")
        self.todoist_up = False
        self.module("zz", closes=True, tier="alarm", out="down\tDown\n")
        said = self.run_checks("")
        self.assertIn("not closed (disk|full)", said)
        self.assertIn("zz", self.history())
        self.assertIn("disk|full", self.tasks())
        self.assertIn("full", json.loads((self.tmp / "state.json").read_text())["disk"]["sent"])
        self.todoist_up = True
        self.run_checks("")
        self.assertEqual(self.closed, ["T1"])

    def test_a_close_that_is_refused_is_tried_again(self):
        self.module()
        self.run_checks(FULL)
        self.close_works = False
        self.run_checks("")
        self.run_checks("")
        self.assertEqual((self.closed, list(self.tasks())), ([], ["disk|full"]))
        self.assertNotIn("cleared", self.history())
        self.close_works = True
        self.run_checks("")
        self.assertEqual(self.closed, ["T1"])

    def test_a_comment_that_fails_closes_nothing(self):
        self.module()
        self.run_checks(FULL)
        self.run_checks("")
        with mock.patch.object(alertlib, "_sync", side_effect=RuntimeError("note_add")):
            self.run_checks("")
        self.assertEqual((self.closed, list(self.tasks())), ([], ["disk|full"]))

    def test_the_task_text_ends_with_the_check_and_the_alerts_page(self):
        self.module()
        self.run_checks(FULL)
        self.assertEqual(self.texts, [f"The disk is full\nThe disk check: {alertlib.ALERTS_URL}"])
        self.assertTrue(alertlib.ALERTS_URL.endswith("/alerts.html"))


class Command(unittest.TestCase):
    def test_close_goes_through_todoist_ops_and_a_refusal_raises(self):
        ran = []
        result = types.SimpleNamespace(returncode=0, stdout="", stderr="")
        with mock.patch.object(subprocess, "run", lambda cmd, **kw: ran.append(cmd) or result):
            REAL_CLOSE("T5")
            self.assertEqual(ran[0][1:], ["/home/hermes/.hermes/scripts/todoist-ops.py", "close", "T5", "--via", "hermes"])
            result.returncode, result.stdout = 1, '{"error": "no"}'
            with self.assertRaises(RuntimeError):
                REAL_CLOSE("T5")


class OwnCooldown(Base):
    def test_a_line_with_its_own_cooldown_is_sent_once_and_the_others_again(self):
        once = json.dumps({"key": "failed-Sun", "msg": "The backup failed", "cooldown": "30d"}) + "\n"
        self.module(out=once + FULL)  # the check's own cooldown is 4h
        for _ in range(3):
            self.run_checks(after=timedelta(hours=25))
        sent = [l.split("\t")[4] for l in self.history().splitlines()]
        self.assertEqual((sent.count("failed-Sun"), sent.count("full")), (1, 3))


class Which(unittest.TestCase):
    def test_the_checks_that_close_their_own_task(self):
        with mock.patch.object(alertlib, "MODULES", MODULES), mock.patch.object(alertlib, "CONFIG", HERE / "none"):
            got = {m["id"] for m in alertlib.modules() if m["closes"] == "yes"}
        public = {"ha-unreachable", "vault-sync", "hermes-resources", "hermes-jobs", "system-check", "room-sign-in"}
        self.assertLessEqual(public, got)  # An install adds the private ones, which have their own test in the vault


class CouldNotLook(unittest.TestCase):
    """The real checks, with what they read made up: each says so when it couldn't look."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.files = {"/home/hermes/.hermes/.env": "HA_TOKEN=x\nPVE_MON_TOKEN=y\n"}

    def check(self, name, urlopen=None, run=None):
        read = Path.read_text
        out = io.StringIO()
        with mock.patch.object(Path, "read_text", lambda p, *a, **k: self.files[str(p)] if str(p) in self.files else read(p, *a, **k)), \
                mock.patch.object(urllib.request, "urlopen", urlopen or mock.Mock(side_effect=OSError("off"))), \
                mock.patch.object(subprocess, "run", run or mock.Mock(side_effect=AssertionError("ran"))), \
                mock.patch.object(socket, "create_connection", mock.MagicMock()), \
                mock.patch.dict("os.environ", {"ALERT_STATE": str(self.tmp)}), contextlib.redirect_stdout(out):
            try:
                runpy.run_path(str(MODULES / f"{name}.py"), run_name="__main__")
            except SystemExit:
                pass
        return out.getvalue().splitlines()

    def answers(self, table):
        def urlopen(req, *a, **k):
            url = getattr(req, "full_url", req)
            return io.BytesIO(json.dumps(next((v for u, v in table.items() if url.endswith(u)), {})).encode())
        return urlopen

    def test_home_assistant_failing_once_is_neither(self):
        self.assertIn("#unsure", self.check("ha-unreachable"))
        second = self.check("ha-unreachable")
        self.assertNotIn("#unsure", second)
        self.assertTrue(any(l.startswith("down\t") for l in second))
        self.assertNotIn("#unsure", self.check("ha-unreachable", urlopen=self.answers({})))

    def test_a_vault_device_reported_behind_and_then_gone(self):
        dev = "PHONE11-AAAAAAA"
        self.files["/home/hermes/.config/syncthing/config.xml"] = \
            f'<device id="{dev}" name="phone"><gui x="1"><address>127.0.0.1:1</address></gui><apikey>k</apikey>'
        (self.tmp / "behind-since.json").write_text(json.dumps({dev: "2026-01-01T00:00:00+00:00"}))

        def sync(connected, need):
            return self.answers({"system/status": {"myID": "ME"}, "system/connections": {"connections": {dev: {"connected": connected}}},
                                 f"device={dev}": {"needItems": need}})

        first = self.check("vault-sync", urlopen=sync(True, 3))
        self.assertTrue(first[0].startswith("behind-PHONE11\t"))
        self.assertNotIn("#unsure", first)
        self.assertIn("#unsure", self.check("vault-sync", urlopen=sync(False, 3)))
        self.assertIn("#unsure", self.check("vault-sync", urlopen=sync(True, 3)))  # back, still behind, the two hours start again
        self.assertNotIn("#unsure", self.check("vault-sync", urlopen=sync(True, 0)))
        self.assertNotIn("#unsure", self.check("vault-sync", urlopen=sync(False, 0)))

    def test_a_switched_off_job_keeps_its_task(self):
        self.assertEqual(self.jobs(enabled=False), ["#unsure err-abc", "#unsure deliv-abc", "#unsure behind-abc", "#unsure maker-abc"])

    def test_a_job_on_another_makers_model_is_told(self):
        self.assertEqual(self.jobs(), ["maker-abc\tx would send to other/one, which isn't Anthropic's\tnudge"])
        self.assertEqual(self.jobs(model="anthropic/one"), [])

    def jobs(self, **more):
        files = {"jobs.json": json.dumps({"jobs": [{"id": "abc", "name": "x", **more}]}), "config.yaml": "model:\n  default: other/one\n"}
        real = open
        with mock.patch("builtins.open", lambda p, *a, **k: io.StringIO(files[Path(p).name]) if str(p).startswith("/home/hermes/") else real(p, *a, **k)):
            return self.check("hermes-jobs")


if __name__ == "__main__":
    unittest.main()
