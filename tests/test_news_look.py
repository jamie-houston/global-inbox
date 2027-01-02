"""A look for news (adapters/news_mac.py and `task-session news-look`), on a made-up repo and made-up cards: the card, your answer, the one session a
yes starts, and what the job's page says of it."""
import json
import os
import plistlib
import subprocess
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401
import practice_lock
from core import buttons
from test_answers import Cut, Scene

practice_lock.require()

NOW = 2_000_000_000
BRIEF = "Nobody's title goes on a card"


class Looks(Scene):
    def setUp(self):
        super().setUp()
        os.environ.update(HOME=self.top, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@b", GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@b")
        os.environ.pop("GI_CONFIG", None)
        self.origin, self.clone = f"{self.top}/origin", f"{self.top}/overview"
        self.git(self.top, "init", "--quiet", "--initial-branch=main", self.origin)
        self.change("one\n")
        self.git(self.top, "clone", "--quiet", self.origin, self.clone)
        self.news = self.ts.news_mac
        self.setting({"for-work": {"file": "for-work.md"}})
        self.put(f"{self.top}/.local/share/overview/made.json", '{"timer": true}')
        self.ts.ALONE, self.ts.HAS_DESK = True, False
        self.started, self.kicked = [], []
        self.ts.app.new_tab = lambda name, folder, argv, focus=True: self.started.append(argv) or "new"
        for name, value in (("ROOT", self.clone), ("desk", self.desk), ("kickstart", lambda *a: self.kicked.append(1) or True)):
            patch = mock.patch.object(self.news, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, folder, *args):
        return subprocess.run(["git", "-C", folder, *args], check=True, capture_output=True, text=True).stdout.strip()

    def change(self, text, name="for-work.md"):
        path = f"{self.origin}/{name}"
        if text is None:
            os.remove(path)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        self.git(self.origin, "add", "-A")
        self.git(self.origin, "commit", "--quiet", "-m", BRIEF)

    def setting(self, looks):
        self.put(f"{self.top}/.config/gi/settings.json", json.dumps({"news": looks}))

    def desk(self, name, *options):
        blob = next((o.partition("=")[2] for o in options if o.startswith("--blob=")), None)
        self.ts.news_look(name, blob, "--off" in options)
        return True

    def run_job(self, at=NOW):
        self.news.main(at, lambda s: None)

    def cards(self):
        return self.ts.cmd_news.news_cards("for-work")

    def open_cards(self):
        return [c for c in self.cards() if not c["end"]]

    def row(self, at=NOW):
        return next(j for j in self.news.row(at) if j["id"] == "mac-news-for-work")

    def lines(self):
        return [b["line"].partition(" · ")[2] for b in self.row()["before"]]

    def yes(self, text="Yes"):
        return self.ts.answer(self.open_cards()[0]["key"], text)

    def test_the_first_look_asks_nothing_and_ten_commits_are_one_card(self):
        self.run_job()
        self.run_job()
        self.assertEqual(self.cards(), [])
        for n in range(10):
            self.change(f"{n}\n")
        self.run_job()
        self.run_job()
        [card] = self.open_cards()
        self.assertEqual(card["choices"], ["Yes", "Not now"])
        self.assertNotIn(BRIEF, json.dumps(card))
        self.assertEqual(self.lines(), ["not answered yet"])
        self.assertEqual(self.row()["result"], "Waits for your answer")
        self.assertEqual((self.tabs, self.started, self.sent), ([], [], []), "a card is all")
        self.assertEqual(self.git(self.clone, "status", "--porcelain"), "")

    def test_newer_news_replaces_the_open_card_and_news_that_is_gone_settles_it(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        first = self.open_cards()[0]["news"]
        self.change("three\n")
        self.run_job()
        [card] = self.open_cards()
        self.assertEqual(card["news"]["old"], first["old"])
        self.assertNotEqual(card["news"]["new"], first["new"])
        self.change("one\n")
        self.run_job()
        self.assertEqual(self.open_cards(), [])
        self.run_job()
        self.assertEqual(self.open_cards(), [])

    def test_offline_nothing_counts_as_seen_and_the_page_says_since_when(self):
        self.run_job()
        self.change("two\n")
        self.git(self.clone, "remote", "set-url", "origin", f"{self.top}/gone")
        self.run_job(NOW + 600)
        self.assertEqual(self.cards(), [])
        self.assertTrue(self.row(NOW + 600)["result"].startswith("Not reached since "))
        self.git(self.clone, "remote", "set-url", "origin", self.origin)
        self.run_job(NOW + 1200)
        self.assertEqual(len(self.open_cards()), 1)

    def test_cut_off_after_the_card_gives_no_second_one(self):
        self.run_job()
        self.change("two\n")
        real = self.news.os.replace

        def cut(new, old):
            if str(old).endswith("news.json") and self.cards():
                raise Cut
            real(new, old)

        with mock.patch.object(self.news.os, "replace", cut), self.assertRaises(Cut):
            self.run_job()
        self.assertEqual(len(self.cards()), 1)
        self.run_job()
        self.assertEqual(len(self.cards()), 1)
        self.yes("Not now")
        self.run_job()
        self.assertEqual(len(self.cards()), 1, "not now is quiet until something newer comes")
        self.change("three\n")
        self.run_job()
        self.assertEqual(len(self.open_cards()), 1)

    def test_a_yes_starts_one_session_with_the_brief_and_the_two_ids(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        ids, key = self.open_cards()[0]["news"], self.open_cards()[0]["key"]
        self.assertEqual(self.yes(), "saved. It starts now.")
        with self.assertRaises(Exception):  # pressed twice: the first answer counts
            self.ts.answer(key, "Yes")
        self.assertEqual((self.kicked, self.started, self.tabs, self.sent), ([1], [], [], []), "the job starts it, and nobody is told")
        self.run_job()
        self.run_job()
        [argv] = self.started
        self.assertIn("share/news-brief.md", argv[-1])
        self.assertIn(f"Was: {ids['old']}. Now: {ids['new']}.", argv[-1])
        self.assertNotIn(BRIEF, argv[-1])
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "default")
        self.assertEqual(self.lines(), ["you said Yes · a session was started"])
        self.assertNotIn("news", self.ts.answers())

    def test_a_yes_waits_while_the_session_app_is_not_open(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        self.yes()
        was = self.ts.app.terminals
        self.ts.app.terminals = mock.Mock(side_effect=self.ts.Stop("not open"))
        self.run_job()
        self.assertEqual((self.started, self.lines()), ([], ["you said Yes · starts at the next look"]))
        self.ts.app.terminals = was
        self.run_job()
        self.assertEqual(len(self.started), 1)

    def test_a_session_does_not_answer_or_look(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        os.environ["CLAUDE_CODE_SESSION_ID"] = "9" * 8 + "-1111-1111-1111-111111111111"
        with self.assertRaises(self.ts.Stop):
            self.yes()
        with self.assertRaises(self.ts.Stop):
            self.ts.news_look("for-work", "abc")

    def test_off_puts_the_open_card_away_and_looks_for_nothing(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        launchd = lambda argv, **kw: mock.Mock(returncode=0)
        self.assertEqual(self.news.press("off", launchd, NOW, "mac-news-for-work")[0], 200)
        self.assertEqual(self.open_cards(), [])
        self.change("three\n")
        self.run_job()
        self.assertEqual(self.open_cards(), [])
        self.assertEqual((self.row()["status"], self.row()["press"]), ("off", ["ask"]))
        self.assertEqual(self.news.press("ask", launchd, NOW, "mac-news-for-work")[0], 200)
        self.run_job()
        self.assertEqual(len(self.open_cards()), 1, "turned on again, it asks about what came meanwhile")

    def test_off_while_a_look_is_on_its_way_files_no_card(self):
        self.run_job()
        self.change("two\n")
        real = self.news.fetch

        def slow():
            new = real()
            self.news.press("off", lambda argv, **kw: mock.Mock(returncode=0), NOW, "mac-news-for-work")
            return new

        with mock.patch.object(self.news, "fetch", slow):
            self.run_job()
        self.assertEqual(self.cards(), [])

    def test_a_slip_in_the_settings_file_forgets_no_off(self):
        self.run_job()
        self.news.press("off", lambda argv, **kw: mock.Mock(returncode=0), NOW, "mac-news-for-work")
        self.put(f"{self.top}/.config/gi/settings.json", '{"news": ')
        with self.news.changing():
            pass
        self.setting({"for-work": {"file": "for-work.md"}})
        self.assertEqual(self.row()["status"], "off")

    def test_git_that_can_not_say_is_no_news(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        with mock.patch.object(self.news, "blob", lambda file: None):
            self.run_job()
        self.assertEqual(len(self.open_cards()), 1)
        with mock.patch.object(self.news, "git", lambda *a, **k: (124, "")):
            self.assertIsNone(self.news.blob("for-work.md"))

    def test_a_version_that_was_read_is_not_asked_again(self):
        self.run_job()
        for text in ("two\n", "three\n"):
            self.change(text)
            self.run_job()
            self.yes()
            self.run_job()
        self.assertEqual(len(self.started), 2)
        self.change("two\n")
        self.run_job()
        self.assertEqual(self.open_cards(), [])

    def test_a_card_whose_look_left_the_settings_takes_no_yes(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        self.setting({})
        with self.assertRaises(self.ts.Stop):
            self.yes()
        self.yes("Not now")
        self.assertEqual((self.open_cards(), self.started), ([], []))

    def test_a_start_that_failed_is_said_and_not_tried_again_and_the_card_comes_back(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        self.yes()
        tried = []
        self.ts.app.new_tab = lambda *a, **k: tried.append(1) or (_ for _ in ()).throw(self.ts.Stop("no room"))
        self.run_job()
        self.run_job()
        self.assertEqual((tried, self.row()["result"]), ([1], "Waits for your answer"))
        self.assertIn("you said Yes · couldn't start: no room", self.lines())
        [card] = self.open_cards()
        self.assertIn("Your last yes started no session.", card["text"])

    def test_a_start_that_failed_after_newer_news_asks_about_both(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        [first] = self.open_cards()
        self.yes()
        self.change("three\n")
        self.ts.app.new_tab = mock.Mock(side_effect=self.ts.Stop("no room"))
        now = self.git(self.origin, "rev-parse", "HEAD:for-work.md")
        self.ts.news_look("for-work", now)  # the yes came while it fetched
        [card] = self.open_cards()
        self.assertEqual((card["news"]["old"], card["news"]["new"]), (first["news"]["old"], now))
        self.assertIn("Your last yes started no session.", card["text"])

    def test_the_card_takes_yes_or_not_now_and_has_no_box(self):
        self.run_job()
        self.change("two\n")
        self.run_job()
        with self.assertRaisesRegex(self.ts.Stop, "Yes or Not now only"):
            self.yes("what changed?")
        [card] = self.open_cards()
        got = buttons.of("card", {"kind": "question", "ask": card["ask"], "choices": card["choices"], "news": True})
        self.assertEqual([b.get("label", "box") for b in got["show"]], ["Yes", "Not now", "Put off"])

    def test_only_a_file_of_the_repo_can_be_named_and_nothing_else_makes_a_row(self):
        self.setting({"a": {"file": "../x"}, "b": {"run": "rm"}, "c": {"file": "private/x"}, "d": {"file": "docs/x.md", "run": "y"}, "e": {"file": "-o"}})
        self.assertEqual([(j["status"], j["press"]) for j in self.news.row(NOW) if j["id"] != "mac-news-version"], [("failed", [])] * 5)
        self.run_job()
        self.assertEqual((self.started, self.ts.cmd_news.news_cards("a")), ([], []))
        self.setting({})
        self.assertEqual([j["id"] for j in self.news.row(NOW)], ["mac-news-version"])

    def test_the_timer_runs_every_ten_minutes_only_with_a_look_on(self):
        self.assertEqual(self.news.wanted(), "ten")
        launchd = lambda argv, **kw: mock.Mock(returncode=0)
        self.assertTrue(self.news.arm(launchd))
        with open(self.news.plist_file(), "rb") as f:
            self.assertEqual(plistlib.load(f)["StartCalendarInterval"], [{"Minute": m} for m in range(0, 60, 10)])
        self.setting({})
        self.assertEqual(self.news.wanted(), "hour")
        self.assertFalse(self.news.due("hour", NOW, NOW + 60))
        self.assertTrue(self.news.due("hour", NOW, NOW + 3600))
        for each in ("day", "week"):
            self.assertTrue(self.news.due(each, 0, NOW))
            self.assertFalse(self.news.due(each, NOW, NOW + 60))


del Scene  # its own tests are test_answers'

if __name__ == "__main__":
    unittest.main()
