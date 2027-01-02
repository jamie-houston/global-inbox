"""An earlier story (reaching Jordy) with a fake sender: no push, Todoist, Gmail or Monarch call leaves this file.

    python3 -m unittest test_reaching      (from this folder)
"""
import contextlib, importlib.util, io, json, os, runpy, subprocess, sys, tempfile, time, types, unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
import made_up_private  # noqa: E402,F401
sys.path[:0] = [str(HERE), str(HERE / "alerts")]
import alertlib  # noqa: E402

REAL_TODOIST = alertlib._todoist


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    """alertlib pointed at a temp folder, with the clock, the phone, Discord and Todoist faked."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.clock = datetime(2026, 12, 21, 12, 0).astimezone()
        self.pushes, self.discord, self.created, self.reminded = [], [], [], []
        self.phone_up = True

        def phone(title, message, channel="Hermes", priority="normal", url=""):
            if self.phone_up:
                self.pushes.append((title, message, channel, priority))
            return self.phone_up

        def create(title, message, area, priority):
            self.created.append((title, area, priority))
            return f"T{len(self.created)}"

        for name, value in {
            "ROOT": self.tmp, "NUDGES": self.tmp / "nudges.json", "NUDGE_LOG": self.tmp / "nudges.log",
            "TASKS": self.tmp / "tasks.json", "HISTORY": self.tmp / "history.log", "CONFIG": self.tmp / "config.json",
            "STATE": self.tmp / "state.json", "REVIEWS": self.tmp / "reviews.json", "MODULES": self.tmp / "modules",
            "now": lambda: self.clock, "_phone": phone, "_create_task": create,
            "_discord": lambda title, message: self.discord.append(title) or True,
            "_todoist": lambda path, data=None: {"checked": False},
            "remind": lambda tid: self.reminded.append(tid) or True,
        }.items():
            p = mock.patch.object(alertlib, name, value)
            p.start()
            self.addCleanup(p.stop)

    def state(self):
        return json.loads((self.tmp / "nudges.json").read_text())


class Nudges(Base):
    def test_cap_dedupe_alarm_and_midnight(self):
        got = [alertlib.nudge(k, k, "m") for k in ("a", "a", "b", "c")]
        self.assertEqual(got, ["phone", "dup", "phone", "held"])
        self.assertEqual([h["key"] for h in self.state()["held"]], ["c"])
        self.assertIn("phone", alertlib.deliver("fraud-emails", "Fraud", "alarm", "x", "1", first=True))
        self.assertEqual(self.pushes[-1][2:], ("Hermes urgent", "high"))
        self.clock += timedelta(days=1)
        self.assertEqual(alertlib.nudge("a", "a", "m"), "phone")
        self.assertEqual([h["key"] for h in self.state()["held"]], ["c"])  # held waits for the Digest, not midnight

    def test_held_nudge_makes_its_task_and_never_alarms(self):
        for k in "abc":
            alertlib.deliver("vault-sync", "Vault", "nudge", "m", k + "x", first=True)
        self.assertEqual(len(self.pushes), 2)
        self.assertEqual(len(self.created), 3)
        self.assertTrue(all(p[2] == "Hermes" and p[3] == "normal" for p in self.pushes))
        self.assertEqual(self.discord, [])

    def test_before_eight_waits_for_the_morning_push(self):
        self.clock = self.clock.replace(hour=7, minute=15)
        self.assertEqual(alertlib.nudge("a", "a", "m"), "queued")
        self.assertEqual(self.pushes, [])
        self.assertEqual(self.state()["count"], 0)

    def test_failed_push_is_held_and_can_be_retried(self):
        self.phone_up = False
        self.assertEqual(alertlib.nudge("a", "a", "m"), "")
        self.assertEqual(len(self.state()["held"]), 1)
        self.phone_up = True
        self.assertEqual(alertlib.nudge("a", "a", "m"), "phone")

    def test_alarm_with_the_phone_down_gets_a_reminder(self):
        self.phone_up = False
        sent = alertlib.deliver("ha-unreachable", "HA", "alarm", "down", "ha", first=True)
        self.assertEqual(sent, ["reminder", "discord"])
        self.assertEqual(self.reminded, ["T1"])
        alertlib.deliver("ha-unreachable", "HA", "alarm", "down", "ha")  # A repeat reuses the open task
        self.assertEqual((self.reminded, len(self.created)), (["T1", "T1"], 1))

    def test_a_broken_task_store_costs_no_push(self):
        (self.tmp / "tasks.json").write_text('{"ha-unreachable|ha": "T9"}')
        with mock.patch.dict(sys.modules, {"taskstore": None}), mock.patch.object(alertlib, "_todoist", REAL_TODOIST), \
                mock.patch.object(alertlib, "_create_task", side_effect=RuntimeError("no store")), contextlib.redirect_stdout(io.StringIO()):
            self.assertIn("phone", alertlib.deliver("ha-unreachable", "HA", "alarm", "down", "ha", first=True))
        self.assertEqual(len(self.pushes), 1)

    def test_one_open_task_per_problem(self):
        for day in ("2026-12-21T01:00:00-06:00", "2026-12-21T02:00:00-06:00"):
            alertlib.deliver("hermes-jobs", "Jobs", "nudge", "failed", f"err-abc-{day}", first=True)
        self.assertEqual(len(self.created), 1)

    def test_phone_path_also_goes_to_discord(self):
        alertlib.deliver("phone-path", "Phone", "nudge", "broken", "svc", first=True)
        self.assertEqual(len(self.discord), 1)


class Runner(Base):
    def test_line_class_and_dropdown_override(self):
        (self.tmp / "modules").mkdir()
        (self.tmp / "modules" / "mixed.py").write_text(
            "# tier: nudge\nprint('quiet\\tq\\tlog')\nprint('loud\\tl')\n")
        real = subprocess.run
        run = lambda cmd, **kw: real([sys.executable, cmd[1]], **kw)
        with mock.patch.object(subprocess, "run", run), mock.patch.dict(sys.modules, {"reviewlib": types.SimpleNamespace(sync=lambda k: None)}):
            runpy.run_path(str(HERE / "alerts/alert-runner.py"))
            self.assertEqual([p[1] for p in self.pushes], ["l"])
            self.assertEqual(len(self.created), 1)
            (self.tmp / "config.json").write_text('{"mixed": {"tier": "log"}}')
            (self.tmp / "state.json").unlink()
            (self.tmp / "nudges.json").unlink()
            runpy.run_path(str(HERE / "alerts/alert-runner.py"))
        self.assertEqual(len(self.pushes), 1)


class Classes(unittest.TestCase):
    def test_every_module(self):  # those with a file; an alert that is all settings is in test_alert_moves
        with mock.patch.object(alertlib, "MODULES", HERE / "alerts/modules"), mock.patch.object(alertlib, "CONFIG", HERE / "none"):
            got = {m["id"]: m["tier"] for m in alertlib.modules()}
        self.assertLessEqual({  # An install adds the private ones, which have their own test in the vault
            "fraud-emails": "alarm", "ha-unreachable": "alarm",
            "vault-sync": "nudge", "system-check": "nudge",
            "nightly-comparison": "nudge", "openrouter-spend": "nudge", "hermes-resources": "nudge",
            "hermes-jobs": "log", "deploy-drift": "log", "ha-health": "log", "phone-waiting": "nudge", "room-sign-in": "nudge"}.items(), got.items())

    def test_copies_of_another_accounts_alerts_and_fraud_subjects(self):
        self.assertTrue(alertlib.quiet_copy("Security alert for kiddo.example@example.com"))
        self.assertTrue(alertlib.quiet_copy("This is a copy of a security alert sent to kiddo.example@example.com."))
        self.assertFalse(alertlib.quiet_copy("A new sign-in on Mac OS owner@example.com"))
        for none in (None, [], [""], "kiddo"):  # no list, or nothing that is one: no copy is kept quiet
            made_up_private.write(quiet_copies_of=none)
            self.addCleanup(made_up_private.write)
            self.assertFalse(alertlib.quiet_copy("Security alert for kiddo.example@example.com"), none)
        self.assertTrue(alertlib.FRAUD_SUBJECT.search("Was this you?"))
        self.assertFalse(alertlib.FRAUD_SUBJECT.search("Your library book is overdue"))


class Morning(Base):
    def setUp(self):
        super().setUp()
        self.push = load("now_push", "now-push.py")
        self.clock = self.clock.replace(hour=8, minute=0)
        today = date.today().isoformat()
        self.tasks = [
            {"content": "Pay property taxes", "deadline": {"date": today}, "due": {"date": today}},
            {"content": "Only a due date", "due": {"date": today}},
            {"content": "Email: 3 follow-ups"},
        ]
        items = [{"source": "todoist", "context": "computer", "due": today, "deadline": today, "title": "Pay property taxes"}]
        wn = types.SimpleNamespace(key=lambda: "x", open_tasks=lambda t: self.tasks, todoist_items=lambda t: items,
                                   pick=lambda i, m, d: (i, 0))
        for name, value in {"what_now": lambda: wn, "LOOKED": self.tmp / "looked"}.items():
            p = mock.patch.object(self.push, name, value)
            p.start()
            self.addCleanup(p.stop)

    def look(self):
        (self.tmp / "looked").write_text(datetime.now().astimezone().isoformat())
        time.sleep(1.1)  # the next check is stamped to the second, and must come after this

    def test_a_missing_setting_is_said_with_what_was_queued(self):
        def none():
            raise alertlib.private_settings.Missing(alertlib.private_settings.says("timezone"))

        with alertlib.nudge_state() as s:
            s["morning"].append({"key": "k", "title": "Mail", "msg": "queued in the night"})
        with mock.patch.object(self.push, "what_now", none):
            self.assertEqual(self.push.main(), 0)
        (title, msg, *_), = self.pushes
        self.assertEqual(title, "⚠️ Morning check failed")
        self.assertIn("private setting 'timezone' missing", msg)
        self.assertIn("Mail: queued in the night", msg)
        self.assertEqual(self.state()["morning"], [])

    def test_digest_with_start_by_uses_no_slot(self):
        for k in "abc":
            alertlib.nudge(k, k, "held or sent")
        self.pushes.clear()
        self.assertEqual(self.push.main(), 0)
        (title, msg, _, priority), = self.pushes
        self.assertEqual((title, priority), ("☀️ Morning", "normal"))
        self.assertIn("Pay property taxes (deadline today)", msg)
        self.assertNotIn("Only a due date", msg)
        self.assertIn("1 due · Email: 3 follow-ups · Top: Pay property taxes", msg)
        self.assertIn("• c: held or sent", msg)
        self.assertEqual((self.state()["held"], self.state()["count"]), ([], 2))

    def test_looked_means_no_digest_but_start_by_uses_a_slot(self):
        self.push.main()
        self.look()
        self.pushes.clear()
        self.clock += timedelta(days=1)
        for t in self.tasks[:1]:
            t["due"] = t["deadline"] = {"date": date.today().isoformat()}
        self.push.main()
        (title, msg, *_), = self.pushes
        self.assertTrue(title.startswith("⏰"))
        self.assertNotIn("Top:", msg)
        self.assertEqual(self.state()["count"], 1)

    def test_the_digest_comes_back_after_a_quiet_day(self):
        self.push.main()
        self.look()
        self.tasks.clear()
        self.pushes.clear()
        self.push.main()  # looked: nothing to send
        self.assertEqual(self.pushes, [])
        self.clock += timedelta(days=1)
        self.push.main()  # not looked since that check
        self.assertEqual(self.pushes[0][0], "☀️ Morning")

    def test_morning_email_rides_this_push(self):
        self.clock = self.clock.replace(hour=7)
        alertlib.nudge("gmail:1", "✉️ 2 email(s) need you", "• one\n• two")
        self.clock = self.clock.replace(hour=8)
        self.push.main()
        self.assertEqual(len(self.pushes), 1)
        self.assertIn("• one", self.pushes[0][1])
        self.assertEqual(self.state()["morning"], [])

    def test_a_broken_task_store_is_said_on_the_phone(self):
        with mock.patch.object(self.push, "what_now", side_effect=SyntaxError("broken")):
            self.assertEqual(self.push.main(), 0)
        self.assertEqual(self.pushes[0][0], "⚠️ Morning check failed")

    def test_a_refused_push_keeps_what_it_didnt_send(self):
        def queue():
            self.clock = self.clock.replace(hour=7)
            alertlib.nudge("k", "k", "queued in the night")
            self.clock = self.clock.replace(hour=8)

        self.push.main()  # today's push has gone
        queue()
        self.assertEqual(self.push.main(), 0)  # "dup"
        self.assertEqual(len(self.state()["morning"]), 1)
        self.look()
        self.clock += timedelta(days=1)
        with alertlib.nudge_state() as s:
            s["count"], s["date"] = alertlib.NUDGE_CAP, self.clock.date().isoformat()
        self.pushes.clear()
        self.assertEqual(self.push.main(), 0)  # "held": looked, so it takes a slot and none is left
        self.assertEqual((self.pushes, len(self.state()["morning"])), ([], 1))

    def test_a_line_kept_from_a_refused_push_isnt_there_twice_the_next_morning(self):
        self.push.main()  # today's push has gone
        for day in range(2):
            self.clock = self.clock.replace(hour=7) + timedelta(days=day)
            alertlib.nudge("k", "k", "queued in the night")
            self.clock = self.clock.replace(hour=8)
            self.pushes.clear()
            self.assertEqual(self.push.main(), 0)
        self.assertEqual(self.pushes[0][1].count("queued in the night"), 1)
        self.assertEqual(self.state()["morning"], [])

    def test_failed_push_keeps_everything(self):
        self.clock = self.clock.replace(hour=7)
        alertlib.nudge("k", "k", "m")
        self.clock = self.clock.replace(hour=8)
        self.phone_up = False
        self.assertEqual(self.push.main(), 1)
        self.assertEqual(len(self.state()["morning"]), 1)
        self.assertNotIn("digest_at", self.state())


class Urgent(Base):
    MAIL = [("u1", "Overdue library book", "now", None), ("u2", "Class thread needs a reply", "now", None),
            ("f1", "Security alert", "now", None), ("p1", "Security alert for kiddo.example@example.com", "now", None),
            ("o1", "Newsletter", "routine", None), ("old", "Already reviewed", "now", None),
            ("r1", "Archived by rule", "now", None)]

    def setUp(self):
        super().setUp()
        self.gt = gt = load("gmail_triage", "gmail-triage.py")
        self.made = []
        self.real_urgent_task = gt.urgent_task
        (self.tmp / "state.json").write_text('{"old": "keep"}')
        (self.tmp / "sample.json").write_text(json.dumps(
            [{"id": i, "threadId": "th-" + i, "from": "A <a@b.com>", "subject": s, "date": "", "snippet": ""}
             for i, s, _, _ in self.MAIL]))
        svc = mock.MagicMock()
        rules = types.SimpleNamespace(load_rules=lambda: [], match_rule=lambda rules, addr, subject:
                                      {"id": "x", "bucket": "archive", "subject_contains": "Archived"} if "Archived" in subject else None)
        fake = {
            "STATE": str(self.tmp / "state.json"), "LEDGER": str(self.tmp / "ledger.md"), "env": lambda n: "k",
            "haiku": lambda key, msgs, today: {i: {"bucket": "keep", "level": lv, "deadline": d, "item": None, "kind": "info",
                                                   "area": "home", "ctx": "phone", "maint": None, "summary": "", "why": "",
                                                   "suggest": "read", "type": "other"} for i, _, lv, d in self.MAIL},
            "publish_reviews": lambda *a: None, "thread_links": lambda: "",
            "urgent_task": lambda r: self.made.append(r["m"]["id"]) or f"T{len(self.made)}",
            "unsub_domains": lambda: [],
        }
        for name, value in fake.items():
            p = mock.patch.object(gt, name, value)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(gt.gmail, "service", lambda: svc),
                  mock.patch.object(gt.gmail, "label_ids", lambda s: {"Triaged": "1", "Action Needed": "2"})):
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(sys.modules, {"reviewlib": rules})
        p.start()
        self.addCleanup(p.stop)

    def run_triage(self):
        args = types.SimpleNamespace(sample=str(self.tmp / "sample.json"), apply=True, quiet=True, max=60)
        with contextlib.redirect_stdout(io.StringIO()):
            self.gt.run(args)

    def test_two_tasks_one_nudge_and_nothing_twice(self):
        with mock.patch.object(alertlib, "MORNING", 0):
            self.run_triage()
            self.run_triage()
        self.assertEqual(self.made, ["u1", "u2"])
        (title, msg, *_), = self.pushes
        self.assertEqual(title, "✉️ 2 email(s) need you")
        self.assertIn("Overdue library book", msg)

    def test_task_is_made_over_the_cap(self):
        with mock.patch.object(alertlib, "MORNING", 0):
            alertlib.nudge("a", "a", "m")
            alertlib.nudge("b", "b", "m")
            self.run_triage()
        self.assertEqual(self.made, ["u1", "u2"])
        self.assertEqual(len(self.pushes), 2)
        self.assertEqual(len(self.state()["held"]), 1)

    def test_future_date_not_marked_act_gets_a_dated_task(self):
        self.MAIL = [("d1", "Permit hearing moved", "now", "2999-01-10"), ("d2", "Sale ends later", "routine", "2999-01-10")]
        (self.tmp / "sample.json").write_text(json.dumps(
            [{"id": i, "threadId": "th-" + i, "from": "A <a@b.com>", "subject": s, "date": "", "snippet": ""}
             for i, s, _, _ in self.MAIL]))
        specs = []
        with mock.patch.object(self.gt, "urgent_task", self.real_urgent_task), \
             mock.patch.object(self.gt, "create_task", lambda spec: specs.append(spec) or "T1"), \
             mock.patch.object(alertlib, "MORNING", 0):
            self.run_triage()
            self.run_triage()
        (spec,) = specs
        self.assertEqual((spec["title"], spec["deadline"], spec["due"], spec["lead"]),
                         ("A: Permit hearing moved. Act by Thu Jan 10.", "2999-01-10", "2999-01-03", 7))
        self.assertIn("th-d1", spec["description"])
        self.assertEqual(len(self.pushes), 1)


if __name__ == "__main__":
    unittest.main()
