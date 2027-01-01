"""The list of jobs (an earlier story): made-up jobs, well, failed, not delivered, behind, off and new without words.

    python3 -m unittest test_jobs      (from this folder)
"""
import json, os, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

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
            self.assertEqual(set(j), {"id", "name", "group", "what", "result", "link", "when", "last", "status", "error", "ai", "cost", "press", "next", "before"})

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
        self.assertEqual({n: (j["status"], j["last"]) for n, j in got.items()}, {"hermes-backup": ("ok", 100), "hermes-update-check": ("failed", None)})  # nobody pauses these: one that is off has stopped
        self.assertEqual(listed(jobs=[], timers=[{**timers[0], "ok": False}])["hermes-backup"]["status"], "failed")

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
            self.assertLessEqual(set(w), {"name", "group", "what", "result", "link", "press", "ai"} | (review | {"desk", "when", "price"} if w.get("desk") else set()), name)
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


if __name__ == "__main__":
    unittest.main()
