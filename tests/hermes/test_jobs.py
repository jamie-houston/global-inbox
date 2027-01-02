"""The list of jobs (an earlier story): made-up jobs, well, failed, not delivered, behind, off and new without words.

    python3 -m unittest test_jobs      (from this folder)
"""
import contextlib, json, os, sqlite3, subprocess, tempfile, unittest, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import sys
HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.path.insert(0, str(HERE))
import jobslist  # noqa: E402

NOW = datetime(2030, 3, 10, 12, 0, tzinfo=timezone.utc)


def job(name, **more):
    return {"id": f"id-{name}", "name": name, "enabled": True, "schedule_display": "0 8 * * *", "no_agent": True,
            "last_run_at": (NOW - timedelta(hours=4)).isoformat(), "last_status": "ok", "last_delivery_error": None,
            "next_run_at": (NOW + timedelta(hours=20)).isoformat(), **more}


JOBS = [job("well", no_agent=False), job("broke", last_status="error", last_error="no answer " * 40), job("lost", last_delivery_error="channel gone"),
        job("late", next_run_at=(NOW - timedelta(minutes=30)).isoformat()), job("stopped", enabled=False, state="paused"),
        job("forgotten", enabled=False), job("fresh", last_run_at=None, last_status=None)]
WORDS = {n: {"name": n.title(), "group": "tell", "what": f"What {n} is for.", "result": "A note", "press": ["run"]} for n in ("well", "broke", "lost", "late", "stopped")}
AUDIT = [{"ts": (NOW - timedelta(days=d)).isoformat(), "job_id": "id-well", "model": "made/model", "prompt_tokens": 100_000, "completion_tokens": 1000} for d in (15, 1)]
PRICES = {"made/model": [1e-6, 1e-5]}


def listed(**more):
    got = jobslist.listing(**{"jobs": JOBS, "words": WORDS, "audit": AUDIT, "prices": PRICES, "timers": [], "now": NOW, **more})
    return {j["id"]: j for j in got}


class Listing(unittest.TestCase):
    def test_every_job_that_is_on_and_the_off_ones_with_words(self):
        self.assertEqual(sorted(listed()), ["broke", "fresh", "late", "lost", "stopped", "well"])

    def test_how_the_last_run_went(self):
        self.assertEqual({n: j["status"] for n, j in listed().items()},
                         {"well": "ok", "broke": "failed", "lost": "undelivered", "late": "behind", "stopped": "off", "fresh": "new"})

    def test_a_job_that_stopped_or_never_gets_a_next_run_is_failed(self):
        cron = {"kind": "cron", "expr": "0 8 * * *"}
        got = listed(jobs=[job("stuck", state="error", schedule=cron, next_run_at=None, last_error="Failed to compute next run"),
                           job("dropped", schedule=cron, next_run_at=None), job("once", schedule={"kind": "once"}, next_run_at=None)], words={})
        self.assertEqual({n: (j["status"], j["error"]) for n, j in got.items()},
                         {"stuck": ("failed", "Failed to compute next run"), "dropped": ("failed", "no next run is planned"), "once": ("ok", "")})

    def test_not_delivered_is_said_once(self):
        """Hermes writes `delivery_failed` as the status too."""
        lost = job("lost", last_status="delivery_failed", last_delivery_error="channel gone")
        self.assertEqual([kind for kind, _, _ in jobslist.trouble(lost, NOW)], ["deliv"])
        self.assertEqual([kind for kind, _, _ in jobslist.trouble({**lost, "last_delivery_error": None}, NOW)], ["err"])

    def test_a_job_that_would_go_to_another_makers_model_is_named(self):
        """Its own model counts, else Hermes's default. One without a model, or with this maker's, is fine; no default at all is not."""
        config = "model:\n  provider: made\n  default: {}  # said here\nother:\n  default: anthropic/x\n"
        asks, own, named = job("asks", no_agent=False), job("own", no_agent=False, model="other/one"), job("named", no_agent=False, model="anthropic/one")
        got = lambda default: [jobslist.other_maker(j, config.format(default)) for j in (asks, own, named, job("script", model="other/one"))]
        self.assertEqual(got("other/two"), ["other/two", "other/one", None, None])
        self.assertEqual(got("'anthropic/two'"), [None, "other/one", None, None])
        self.assertEqual(jobslist.other_maker(asks, "other:\n  default: anthropic/x\n"), "no model named")

    def test_an_error_goes_out_whole(self):
        """Who shows it checks it for what may not be shown, and cuts it after that: half a key looks like no key."""
        self.assertGreater(len(listed()["broke"]["error"]), 120)
        self.assertEqual(listed()["lost"]["error"], "channel gone")
        self.assertEqual(listed()["well"]["error"], "")

    def test_a_job_without_words_has_its_own_name(self):
        self.assertEqual((listed()["fresh"]["name"], listed()["fresh"]["what"], listed()["fresh"]["group"]), ("fresh", "no description yet", "do"))

    def test_only_named_fields_leave(self):
        for j in listed().values():
            self.assertEqual(set(j), {"id", "name", "group", "what", "result", "link", "when", "last", "status", "error", "ai", "cost", "press", "next", "before", "running", "since", "ended", "by", "how", "usual"})

    def test_cost(self):
        well = listed()["well"]
        self.assertTrue(well["ai"])
        self.assertAlmostEqual(well["cost"]["run"], 0.11)
        self.assertAlmostEqual(well["cost"]["month"], 0.44)  # two runs in 15 days
        self.assertIsNone(listed(prices={})["well"]["cost"])
        self.assertIsNone(listed(audit=[])["well"]["cost"])
        self.assertFalse(listed()["lost"]["ai"])
        self.assertTrue(listed(words={**WORDS, "lost": {**WORDS["lost"], "ai": True}})["lost"]["ai"])

    def test_the_two_timers(self):
        timers = [{"name": "hermes-backup", "on": True, "when": "30 3 * * 0", "last": 100, "ok": True},
                  {"name": "hermes-update-check", "on": False, "when": "0 9 * * 1", "last": None, "ok": True}]
        got = listed(jobs=[], timers=timers)
        self.assertEqual({n: (j["status"], j["last"]) for n, j in got.items()}, {"hermes-backup": ("ok", 100), "hermes-update-check": ("failed", None)})  # not turned off here: one that is off has stopped
        self.assertEqual(listed(jobs=[], timers=[{**timers[0], "ok": False}])["hermes-backup"]["status"], "failed")

    def test_a_timer_turned_off_here_is_off_and_one_day_or_week_can_be_changed(self):
        words = {"hermes-backup": {"name": "Backup", "press": ["pause"], "often": ["day", "week"], "stop": "No more copies."}}
        timer = {"name": "hermes-backup", "on": False, "off": True, "when": "30 3 * * 0", "came": "0 5 * * 0", "last": 100, "ok": True}
        got = listed(jobs=[], timers=[timer], words=words)["hermes-backup"]
        self.assertEqual((got["status"], got["error"], got["press"], got["next"], got["often"]["usual_line"]), ("off", "", ["resume", "often"], None, "0 5 * * 0"))
        self.assertTrue(got["stop"].startswith("No more copies. The last one ran on "), got["stop"])

    def test_a_timer_systemd_says_nothing_of_is_not_left_out(self):
        timers = jobslist.timers_said("", ["hermes-backup"])
        self.assertEqual(listed(jobs=[], timers=timers)["hermes-backup"]["status"], "failed")

    def test_what_systemd_says(self):
        show = ("Id=hermes-backup.timer\nActiveState=active\nLastTriggerUSec=Sun 2030-03-10 03:30:06 UTC\n"
                "TimersCalendar={ OnCalendar=Sun *-*-* 03:30:00 ; next_elapse=Sun 2030-03-17 03:30:00 UTC }\n\n"
                "Id=hermes-backup.service\nResult=exit-code\nActiveState=failed\n")
        self.assertEqual(jobslist.timers_said(show, ["hermes-backup"]),
                         [{"name": "hermes-backup", "on": True, "when": "30 3 * * 0", "ok": False, "last": int(datetime(2030, 3, 10, 3, 30, 6).timestamp())}])

    def test_prices_are_asked_at_most_once_a_day(self):
        asked = []

        def fetch():
            asked.append(1)
            return {"made/model": [1, 2]}

        def broken():
            asked.append(1)
            raise OSError("down")

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "prices.json"
            self.assertEqual(jobslist.prices(file, broken, NOW.timestamp()), {})
            self.assertEqual(jobslist.prices(file, fetch, NOW.timestamp() + 60), {})
            self.assertEqual(jobslist.prices(file, fetch, NOW.timestamp() + 86400), {"made/model": [1, 2]})
            self.assertEqual(jobslist.prices(file, broken, NOW.timestamp() + 2 * 86400), {"made/model": [1, 2]})  # the last ones stay
            self.assertEqual(len(asked), 3)
            self.assertEqual(jobslist.prices(Path(folder) / "prices.json" / "no-folder", fetch, 0 + 86400), {"made/model": [1, 2]})  # can't be kept: no reason to have no list

    def test_next_and_what_ran_before_with_nothing_of_the_kept_output(self):
        with tempfile.TemporaryDirectory() as folder:
            vault, kept = f"{folder}/vault", f"{folder}/output"
            for path in (f"{vault}/reviews", f"{vault}/private", f"{kept}/id-a", f"{kept}/id-b"):
                os.makedirs(path)
            with open(f"{vault}/reviews/2026-01-04.md", "w") as f:
                f.write("# Made up\n\n## ⚠️ Not working\n- One made-up thing. Another.\n")
            with open(f"{vault}/private/2026-01-04.md", "w") as f:
                f.write("In one line: PRIVATEWORD\n")
            for job, stamp, head in (("id-a", "2026-01-11_18-00-00", "# Cron Job: a (FAILED)"), ("id-a", "2026-01-04_18-00-00", "# Cron Job: a"),
                                     *(("id-b", f"2026-01-0{day}_03-00-00", "# Cron Job: b") for day in range(1, 8))):
                with open(f"{kept}/{job}/{stamp}.md", "w") as f:
                    f.write(f"{head}\n\nPRIVATEWORD\n")
            daily = {"kind": "cron", "expr": "0 3 * * *"}
            jobs = [{"id": f"id-{n}", "name": n, "enabled": True, "schedule": daily, "next_run_at": "2026-02-01T03:00:00+00:00"} for n in ("a", "b")]
            words = {"_reviews": {"group": "review", "a": {"notes": ["reviews/*.md", "private/*.md"], "heading": "Not working"}},
                     "by-desk": {"name": "By the desk", "group": "review", "desk": True, "notes": ["reviews/*.md"]},
                     "none": {"name": "No notes", "group": "review", "desk": True, "notes": ["../*.md"]}}
            got = jobslist.listing(jobs, words, [], {}, [], NOW, vault, kept)
        self.assertNotIn("PRIVATEWORD", json.dumps(got))
        by = {j["id"]: j for j in got}
        self.assertEqual(set(by), {"a", "b", "by-desk", "none"})
        self.assertEqual([(r["line"], r["note"], r["failed"]) for r in by["a"]["before"]],
                         [("", "", True), ("One made-up thing.", "reviews/2026-01-04", False)])
        self.assertEqual((len(by["b"]["before"]), by["b"]["next"]), (5, int(datetime(2026, 2, 1, 3, tzinfo=timezone.utc).timestamp())))
        self.assertEqual((by["by-desk"]["status"], by["by-desk"]["next"], by["none"]["status"]), ("ok", None, "new"))

    def right(self, words):
        """The file as an install joins it: the repo's words and the home's. A review nobody here starts says so (`desk`); `_reviews` has only where others leave notes."""
        review = {"notes", "heading"}
        for name, w in words.items():
            if name == "_reviews":
                self.assertEqual(w.get("group"), "review")
                for job, where in w.items():
                    if job != "group":
                        self.assertIn(job, words)
                        self.assertLessEqual(set(where), review, job)
                continue
            self.assertLessEqual(set(w), {"name", "group", "what", "result", "link", "press", "ai", "usual", "often", "mins", "only_day", "why", "stop", "told", "asks"} | (review | {"desk", "when", "price"} if w.get("desk") else set()), name)
            self.assertIn(w["group"], ("review", "tell", "do", "keep"), name)
            self.assertTrue(w["name"] and w["what"], name)
            self.assertLessEqual(set(w.get("press", [])), {"run", "pause"}, name)

    def test_the_words_file(self):
        self.right(json.loads((HERE / "jobs.about.json").read_text()))

    def test_the_words_with_a_home_s_reviews_in_it(self):
        made = {"name": "Made up", "group": "review", "what": "Made up."}
        home = {"a": made, "by-desk": {**made, "desk": True, "when": "Sundays", "notes": ["made-up/*.md"], "heading": "Up"}, "_reviews": {"group": "review", "a": {"notes": ["made-up/*.md"]}}}
        self.right(home)
        for wrong in ({**home, "a": {**made, "notes": []}}, {"_reviews": home["_reviews"]}, {**home, "a": {**made, "press": ["pay"]}}):
            with self.assertRaises(AssertionError):
                self.right(wrong)


class ByTheClock(unittest.TestCase):
    """What the run records say of a job (an earlier story): made-up records in Hermes's shape, and kept outputs. Nothing is written to them."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.db = Path(folder.name), Path(folder.name) / "executions.db"
        with contextlib.closing(sqlite3.connect(self.db)) as c, c:
            c.execute("create table executions (id text primary key, job_id text, source text, status text, claimed_at text, started_at text, finished_at text, scheduled_instant text, pid integer)")

    def run_of(self, name, ago, seconds=20, status="completed", source="builtin", planned=True, pid=os.getpid()):
        began = NOW - timedelta(seconds=ago)
        with contextlib.closing(sqlite3.connect(self.db)) as c, c:
            c.execute("insert into executions values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (uuid.uuid4().hex, f"id-{name}", source, status, began.isoformat(), began.isoformat(),
                       None if status in ("claimed", "running") else (began + timedelta(seconds=seconds)).isoformat(), began.isoformat() if planned else None, pid))

    def listed(self, *jobs, **more):
        got = listed(jobs=list(jobs), words={}, db=self.db, **more)
        return {n: {k: j[k] for k in ("running", "since", "ended", "by", "how", "usual")} for n, j in got.items()}

    def test_one_that_hangs_says_since_when_and_how_long_it_usually_takes(self):
        for ago, seconds in ((3000, 400), (2500, 80), (2000, 100)):
            self.run_of("hangs", ago, seconds)
        self.run_of("hangs", 900, status="running")
        got = self.listed(job("hangs"))["hangs"]
        self.assertEqual((got["running"], got["since"], got["by"], got["usual"], got["ended"], got["how"]), (True, NOW.timestamp() - 900, "clock", 100, None, ""))

    def test_how_the_last_one_ended(self):
        self.run_of("failed", 500, status="failed")
        self.run_of("gone", 500, status="unknown")
        self.run_of("stopped", 500, status="cancelled")
        got = self.listed(job("failed"), job("gone"), job("stopped"))
        self.assertEqual([(got[n]["how"], got[n]["ended"], got[n]["running"], got[n]["usual"]) for n in ("failed", "gone", "stopped")],
                         [("failed", NOW.timestamp() - 480, False, None), ("stopped", NOW.timestamp() - 480, False, None), ("cancelled", NOW.timestamp() - 480, False, None)])

    def test_only_a_run_that_follows_a_press_was_yours(self):
        """Hermes writes the same of a run that a session or a command started."""
        self.run_of("at-once", 60, source="direct")
        self.run_of("queued", 60, planned=False)
        self.run_of("session", 60, source="direct")
        self.run_of("later", 60, source="direct")
        self.run_of("planned", 60)
        at = NOW.timestamp()
        with mock.patch.dict(jobslist.YOURS, {"at-once": at - 61, "queued": at - 110, "later": at - 900, "planned": at - 61}, clear=True):
            got = self.listed(*map(job, ("at-once", "queued", "session", "later", "planned")))
        self.assertEqual({n: j["by"] for n, j in got.items()}, {"at-once": "you", "queued": "you", "session": "hand", "later": "hand", "planned": "clock"})

    def test_one_whose_process_is_gone_no_longer_runs(self):
        gone = subprocess.Popen([sys.executable, "-c", ""])
        gone.wait()
        self.run_of("dead", 900, status="running", pid=gone.pid)
        got = self.listed(job("dead"))["dead"]
        self.assertEqual((got["running"], got["since"], got["ended"], got["how"]), (False, None, None, "stopped"))

    def test_one_with_no_runs_yet_and_a_record_that_cannot_be_read_say_nothing(self):
        empty = {"running": False, "since": None, "ended": None, "by": "", "how": "", "usual": None}
        self.assertEqual(self.listed(job("fresh", last_run_at=None))["fresh"], empty)
        self.db.write_text("not a database")
        self.assertEqual(self.listed(job("fresh"))["fresh"], empty)
        self.db.unlink()
        self.assertEqual(self.listed(job("fresh"))["fresh"], empty)
        self.assertFalse(self.db.exists())  # read only: none is made

    def test_a_daily_job_whose_runs_are_gone_is_timed_by_its_kept_outputs_less_the_planned_start(self):
        out = self.folder / "output" / "id-daily"
        out.mkdir(parents=True)
        for stamp in ("2030-03-07_08-01-00", "2030-03-08_08-00-40", "2030-03-09_08-00-50", "2030-03-09_08-30-00", "2030-03-09_14-30-00"):  # the last two: by hand, or late
            (out / f"{stamp}.md").write_text("# made up\n")
        daily = job("daily", schedule={"kind": "cron", "expr": "0 8 * * *"})
        self.assertEqual(self.listed(daily, kept=self.folder / "output")["daily"]["usual"], 50)
        often = job("daily", schedule={"kind": "cron", "expr": "*/5 * * * *"})
        self.assertIsNone(self.listed(often, kept=self.folder / "output")["daily"]["usual"])

    def test_a_weekly_job_is_timed_by_its_own_day_only(self):
        out = self.folder / "output" / "id-weekly"
        out.mkdir(parents=True)
        for stamp in ("2030-03-03_08-02-00", "2030-03-06_08-00-10"):  # a Sunday, and a Wednesday by hand
            (out / f"{stamp}.md").write_text("# made up\n")
        weekly = job("weekly", schedule={"kind": "cron", "expr": "0 8 * * 0"})
        self.assertEqual(self.listed(weekly, kept=self.folder / "output")["weekly"]["usual"], 120)

    def test_a_timer_whose_last_run_failed_says_no_usual_length(self):
        show = ("Id=a.timer\nActiveState=active\n\nId=a.service\nActiveState=failed\nResult={}\nExecMainStartTimestamp=Sun 2030-03-10 11:59:00 UTC\n"
                "ExecMainExitTimestamp=Sun 2030-03-10 11:59:30 UTC\n")
        self.assertEqual([jobslist.timers_said(show.format(how), ("a",))[0].get("usual") for how in ("success", "exit-code")], [30, None])

    def test_a_timer_says_when_it_goes_next(self):
        show = ("Id=a.timer\nActiveState=active\nTimersCalendar={ OnCalendar=*-*-* 03:30:00 ; next_elapse=x }\nNextElapseUSecRealtime=Mon 2030-03-11 03:30:00 UTC\n\n"
                "Id=a.service\nActiveState=activating\nResult=success\nExecMainStartTimestamp=Sun 2030-03-10 11:59:00 UTC\nExecMainExitTimestamp=\n")
        (timer,) = jobslist.timers_said(show, ("a",))
        self.assertEqual((timer["next"], timer["since"]), (int(datetime(2030, 3, 11, 3, 30).timestamp()), int(datetime(2030, 3, 10, 11, 59).timestamp())))
        got = listed(jobs=[], words={}, timers=[timer])["a"]
        self.assertEqual((got["running"], got["since"], got["next"], got["by"]), (True, timer["since"], timer["next"], ""))



if __name__ == "__main__":
    unittest.main()
