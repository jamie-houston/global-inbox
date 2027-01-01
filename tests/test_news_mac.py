"""The job that looks for a newer Overview (adapters/news_mac.py), on made-up repos and a made-up home, with a stand-in for `launchctl`."""
import http.server
import os
import plistlib
import subprocess
import tempfile
import threading
import types
import unittest
from unittest import mock

from paths import ROOT
import practice_lock
from adapters import jobs_mac, news_mac

practice_lock.require()

NOW = 2_000_000_000
NOTES = "# What's new\n\nNewest first.\n\n## The first\n\nIt is there.\n"


class Launchd:
    """What `launchctl` and `pbcopy` are asked; what is loaded."""

    def __init__(self):
        self.asked, self.loaded, self.copied = [], False, None

    def __call__(self, argv, **kw):
        if argv[0] == "pbcopy":
            self.copied = kw["input"]
            return types.SimpleNamespace(returncode=0, stdout="")
        do = argv[1]
        self.asked.append(do)
        code = 0
        if do == "print":
            code = 0 if self.loaded else 113
        else:
            self.loaded = do == "bootstrap"
        return types.SimpleNamespace(returncode=code, stdout="")


class News(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@b", "GIT_COMMITTER_NAME": "a",
                                           "GIT_COMMITTER_EMAIL": "a@b"})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("GI_CONFIG", None)
        self.origin, self.clone = f"{self.home}/origin", f"{self.home}/overview"
        self.git(self.home, "init", "--quiet", "--initial-branch=main", self.origin)
        self.release({"share/list.txt": "core/*.py\ndocs/whats-new.md\n", "core/a.py": "1\n", "docs/whats-new.md": NOTES})
        self.git(self.home, "clone", "--quiet", self.origin, self.clone)
        root = mock.patch.object(news_mac, "ROOT", self.clone)
        root.start()
        self.addCleanup(root.stop)
        self.put(".config/gi/settings.json", "{}")
        self.put(".local/share/overview/made.json", '{"timer": true}')
        self.launchd = Launchd()

    def git(self, folder, *args):
        return subprocess.run(["git", "-C", folder, *args], check=True, capture_output=True, text=True).stdout.strip()

    def put(self, name, text, folder=None):
        path = f"{folder or self.home}/{name}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def release(self, files, title=None):
        if title:
            with open(f"{self.origin}/docs/whats-new.md", encoding="utf-8") as f:
                files = {"docs/whats-new.md": f.read().replace("## ", f"## {title}\n\nSo it is.\n\n## ", 1), **files}
        for name, text in files.items():
            self.put(name, text, self.origin)
        self.git(self.origin, "add", "-A")
        self.git(self.origin, "commit", "--quiet", "--allow-empty", "-m", "x")

    def newer(self, title="A second thing", code="2\n"):
        self.release({"core/a.py": code}, title)

    def pull(self):
        self.git(self.clone, "pull", "--quiet", "--ff-only")

    def line(self, at=NOW):
        return news_mac.line(at)

    def row(self, at=NOW):
        return news_mac.row(at)[0]

    def kept(self):
        return news_mac.state()["version"]

    def press(self, do, at=NOW):
        return news_mac.press(do, self.launchd, at)

    def test_one_version_behind_it_says_so_after_the_look_and_nothing_once_it_has_it(self):
        news_mac.look(NOW)
        self.assertIsNone(self.line())
        self.assertEqual(self.row()["result"], "Nothing new")
        self.newer()
        self.assertIsNone(self.line(), "nothing is fetched to draw it")
        news_mac.look(NOW + 60)
        got = self.line(NOW + 60)
        self.assertEqual((got["state"], got["head"], got["said"]), ("new", "A new version of Overview: 1 thing new", "A second thing"))
        self.assertEqual(got["notes"], [{"title": "A second thing", "lines": ["So it is."]}])
        self.assertEqual(got["commands"], ["git -C ~/overview pull --ff-only origin main", "sh ~/overview/install.sh"])
        self.assertEqual(self.git(self.clone, "status", "--porcelain"), "", "the look changes no file")
        self.assertEqual(self.press("copy")[0], 200)
        self.assertEqual(self.launchd.copied, " &&\n".join(got["commands"]))
        self.pull()
        self.assertIsNone(self.line(NOW + 60))

    def test_the_copied_commands_bring_the_new_version_from_any_folder(self):
        """A folder with a space, a `main` that follows nothing, and a shell that stands elsewhere. A pull that fails installs nothing."""
        there = f"{self.home}/my overview"
        os.rename(self.clone, there)
        self.git(there, "branch", "--unset-upstream")
        self.release({"install.sh": f"cat '{there}/core/a.py' >> '{self.home}/ran'\n"})
        self.newer()
        with mock.patch.object(news_mac, "ROOT", there):
            news_mac.look(NOW)
            self.press("copy")
            paste = lambda: subprocess.run(["/bin/zsh", "-f", "-c", self.launchd.copied], cwd="/", capture_output=True)
            self.assertEqual(paste().returncode, 0)
            self.assertIsNone(self.line())
        with open(f"{self.home}/ran") as f:
            self.assertEqual(f.read(), "2\n")
        self.git(there, "remote", "set-url", "origin", f"{self.home}/gone")
        self.assertNotEqual(paste().returncode, 0)
        with open(f"{self.home}/ran") as f:
            self.assertEqual(f.read(), "2\n")

    def test_a_mac_that_just_woke_has_no_network_yet(self):
        tries, waited = iter((False, False, True)), []
        with mock.patch.object(news_mac, "look", lambda now=None: next(tries)):
            news_mac.main(NOW, waited.append)
        self.assertEqual(waited, [60, 300])

    def test_once_a_week_one_miss_is_no_failure(self):
        self.press("week")
        news_mac.look(NOW)
        self.git(self.clone, "remote", "set-url", "origin", f"{self.home}/gone")
        for weeks, status in ((1, "ok"), (2, "failed")):
            news_mac.look(NOW + weeks * 7 * 86400)
            self.assertEqual(self.row(NOW + weeks * 7 * 86400)["status"], status)

    def test_a_mac_that_got_a_server_later_fetches_no_more(self):
        self.put(".config/gi/settings.json", '{"hub": "x"}')
        news_mac.main(NOW)
        self.assertNotIn("looked", self.kept())

    def test_a_newer_one_is_told_at_the_look_that_finds_it(self):
        self.newer("Two")
        news_mac.look(NOW)
        self.newer("Three", "3\n")
        news_mac.look(NOW + 3600)
        self.assertEqual(self.line(NOW + 3600)["head"], "A new version of Overview: 2 things new")

    def test_only_what_install_sh_brings_counts_and_without_a_note_it_is_small_repairs(self):
        self.release({"tests/test_a.py": "x\n", "core/notes.md": "x\n"})
        news_mac.look(NOW)
        self.assertIsNone(self.line())
        self.release({"core/a.py": "2\n"})
        news_mac.look(NOW)
        self.assertEqual(self.line()["head"], "A new version of Overview: small repairs")

    def test_each_way_the_folder_can_stand_in_the_way(self):
        self.newer()
        news_mac.look(NOW)
        self.put("core/a.py", "mine\n", self.clone)
        got = self.line()
        self.assertEqual((got["state"], got["commands"]), ("changed", []))
        self.assertIn("1 file differs in ~/overview", got["said"])
        self.git(self.clone, "commit", "--quiet", "-am", "mine")
        self.assertEqual(self.line()["state"], "ahead")
        self.git(self.clone, "switch", "--quiet", "-c", "trying")
        got = self.line()
        self.assertEqual(got["state"], "elsewhere")
        self.assertIn("is on trying, not on main", got["said"])

    def test_pulled_by_hand_and_not_installed(self):
        news_mac.installed()
        self.newer()
        self.pull()
        got = self.line()
        self.assertEqual((got["state"], got["head"], got["commands"]), ("not installed", "Updated, but not installed", ["sh ~/overview/install.sh"]))
        self.assertEqual(got["notes"][0]["title"], "A second thing")
        news_mac.installed()
        self.assertIsNone(self.line())

    def test_put_off_for_an_hour_or_a_day_ends_by_itself_and_a_newer_one_waits_for_it(self):
        self.newer("Two")
        news_mac.look(NOW)
        for do, seconds in (("off-hour", 3600), ("off-day", 86400)):
            with self.subTest(do):
                self.assertEqual(self.press(do), (200, "Put off"))
                self.assertIsNone(self.line(NOW + seconds - 1))
                self.assertIsNotNone(self.line(NOW + seconds), "nothing newer came")
        self.press("off-hour")
        self.newer("Three", "3\n")
        news_mac.look(NOW + 60)
        self.assertIsNone(self.line(NOW + 60))
        self.assertEqual(self.line(NOW + 3600)["head"], "A new version of Overview: 2 things new")

    def test_put_off_until_the_next_update(self):
        self.newer("Two")
        news_mac.look(NOW)
        self.press("off-next")
        self.assertIsNone(self.line(NOW + 30 * 86400))
        self.release({"tests/test_a.py": "x\n"})  # nothing in it for this Mac
        news_mac.look(NOW + 60)
        self.assertIsNone(self.line(NOW + 60))
        self.newer("Three", "3\n")
        news_mac.look(NOW + 120)
        self.assertEqual(self.line(NOW + 120)["said"], "Three, and 1 more")

    def test_the_job_says_it_is_put_off_and_brings_it_back(self):
        self.newer()
        news_mac.look(NOW)
        self.press("off-next")
        self.assertEqual(self.row()["result"], "A new version is there: 1 thing new · put off until the next update")
        self.assertEqual(self.row()["press"][:2], ["run", "back"])
        self.assertEqual(self.press("back"), (200, "Brought back"))
        self.assertIsNotNone(self.line())
        self.assertNotIn("back", self.row()["press"])

    def test_run_now_brings_it_back_at_once(self):
        self.newer()
        news_mac.look(NOW)
        for do in ("off-hour", "off-next"):
            with self.subTest(do):
                self.press(do)
                self.assertIsNone(self.line())
                self.assertEqual(self.press("run"), (200, "Looked: there is a new version."))
                self.assertIsNotNone(self.line())

    def test_no_network_and_a_server_that_asks_for_a_password(self):
        class Locked(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="x"')
                self.end_headers()

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Locked)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        news_mac.look(NOW)
        for url in (f"http://127.0.0.1:{server.server_port}/x", "http://127.0.0.1:1/x"):
            with self.subTest(url):
                self.git(self.clone, "remote", "set-url", "origin", url)
                self.assertFalse(news_mac.look(NOW + 3600))
                self.assertIsNone(self.line())
                self.assertTrue(self.row(NOW + 3600)["result"].startswith("Not reached since "))
                self.assertEqual(self.row(NOW + 3600)["status"], "ok")
                self.assertEqual((self.row(NOW + 8 * 86400)["status"], self.row(NOW + 8 * 86400)["error"]), ("failed", "not reached for a week"))

    def test_what_the_repo_says_is_cut_and_has_no_control_characters(self):
        self.newer("A [link](http://x.test) \x1b31mred\u202e " + "x" * 500)
        news_mac.look(NOW)
        title = self.line()["notes"][0]["title"]
        self.assertTrue(title.startswith("A link 31mred x"), title)
        self.assertEqual(len(title), news_mac.TITLE)

    def test_no_job_and_no_line_with_a_server_or_without_the_timer(self):
        self.newer()
        news_mac.look(NOW)
        for name, text in ((".config/gi/settings.json", '{"hub": "x"}'), (".local/share/overview/made.json", "{}")):
            with self.subTest(name):
                self.put(name, text)
                self.assertEqual((news_mac.row(), news_mac.line(), news_mac.press("pause", self.launchd)[0]), ([], None, 409))
                self.put(".config/gi/settings.json", "{}")
        self.assertFalse(news_mac.clone(self.home), "a folder without git")
        self.assertTrue(news_mac.clone(self.clone))

    def timer(self):
        with open(news_mac.plist_file(), "rb") as f:
            return plistlib.load(f)

    def test_pause_how_often_and_the_timer(self):
        self.assertTrue(news_mac.arm(self.launchd))
        self.assertEqual((self.timer()["StartCalendarInterval"], self.timer()["ProgramArguments"][-1]),
                         ({"Minute": 0}, f"{self.clone}/adapters/news_mac.py"))
        self.assertEqual(self.row()["press"], ["run", "pause", "day", "week", "often"])
        self.assertEqual(self.press("day"), (200, "It looks every day now"))
        self.assertEqual(self.timer()["StartCalendarInterval"], {"Hour": 9, "Minute": 0})
        self.assertEqual((self.row()["when"], self.row()["press"]), ("0 9 * * *", ["run", "pause", "hour", "week", "often"]))
        self.assertEqual(self.press("pause"), (200, "Off"))
        self.assertFalse(os.path.exists(news_mac.plist_file()) or self.launchd.loaded)
        self.assertTrue(news_mac.arm(self.launchd))  # a second install.sh
        self.assertFalse(os.path.exists(news_mac.plist_file()))
        self.assertEqual((self.row()["status"], self.row()["press"]), ("off", ["resume"]))
        self.newer()
        news_mac.main(NOW)
        self.assertNotIn("looked", self.kept(), "a paused look isn't asked")
        self.assertEqual(self.press("resume"), (200, "On again"))
        self.assertTrue(self.launchd.loaded and self.timer()["StartCalendarInterval"] == {"Hour": 9, "Minute": 0})
        news_mac.main(NOW)
        news_mac.main(NOW + 3600)
        self.assertEqual(self.kept()["looked"], NOW + 3600, "the timer's own look is asked each time it fires")
        self.assertIsNotNone(self.line())
        self.press("pause")
        self.assertIsNone(self.line())

    def test_the_row_is_the_looks_and_the_timer_is_no_row(self):
        news_mac.arm(self.launchd)
        folder = os.path.dirname(news_mac.plist_file())
        got = jobs_mac.listing(folder, self.launchd, news=news_mac.row(), buttons=True)
        self.assertEqual([(j["id"], j["status"]) for j in got], [("mac-news-version", "new")])
        self.assertEqual(jobs_mac.press("mac-news-version", "off-hour", None, folder, self.launchd), (200, "Put off"))


if __name__ == "__main__":
    unittest.main()
