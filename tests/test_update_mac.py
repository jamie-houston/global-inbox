"""Update now, and the way back (adapters/update_mac.py), on made-up repos in a made-up home. The clone holds a copy of the code and a made-up
`install.sh`, so the updater runs as on a Mac: a process of its own, from the folder it changes. Where it is cut off, that process is really killed."""
import contextlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from paths import ROOT
import practice_lock
from adapters import news_mac, update_mac

practice_lock.require()

NOW = 2_000_000_000
NOTES = "# What's new\n\nNewest first.\n\n## The first\n\nIt is there.\n"
# what a version's `install.sh` does: runs the test's hook (which may fail it or hold it), puts the version to use, says so
INSTALL = """here=$(cd "$(dirname "$0")" && pwd -P)
if [ -f "$HOME/hook" ]; then . "$HOME/hook"; fi
cp "$here/core/b.txt" "$HOME/in-use"
/usr/bin/python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); from adapters import news_mac; news_mac.installed()' "$here"
"""
HOLD = 'touch "$HOME/reached"; sleep 60'


class Update(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@b", "GIT_COMMITTER_NAME": "a",
                                           "GIT_COMMITTER_EMAIL": "a@b"})
        env.start()
        self.addCleanup(env.stop)
        for name in list(os.environ):  # this may run in an AI session, and the updater refuses one
            if name in ("GI_CONFIG", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CURSOR_AGENT", "AI_AGENT") or name.startswith("DEVIN") or name == "CHISEL_SESSION_DB":
                del os.environ[name]
        self.origin, self.clone = f"{self.home}/origin", f"{self.home}/overview"
        self.git(self.home, "init", "--quiet", "--initial-branch=main", self.origin)
        for name in ("adapters", "core"):
            shutil.copytree(f"{ROOT}/{name}", f"{self.origin}/{name}", ignore=shutil.ignore_patterns("__pycache__"))
        self.one = self.release({"share/list.txt": "core/*\nadapters/*\ninstall.sh\ndocs/whats-new.md\n", "install.sh": INSTALL,
                                 ".gitignore": "*.local\n", "docs/whats-new.md": NOTES, "core/a.txt": "1\n", "core/b.txt": "1\n", "core/gone.txt": "1\n"})
        self.git(self.home, "clone", "--quiet", self.origin, self.clone)
        root = mock.patch.object(news_mac, "ROOT", self.clone)
        root.start()
        self.addCleanup(root.stop)
        self.put(".config/gi/settings.json", "{}")
        self.put(".local/share/overview/made.json", '{"timer": true}')
        self.install()
        self.two = self.release({"core/a.txt": "2\n", "core/b.txt": "2\n", "core/c.txt": "2\n", "core/gone.txt": None,
                                 "docs/whats-new.md": NOTES.replace("## ", "## A second thing\n\nSo it is.\n\n## ", 1)})
        news_mac.look(NOW)

    def git(self, folder, *args):
        return subprocess.run(["git", "-C", folder, *args], check=True, capture_output=True, text=True).stdout.strip()

    def put(self, name, text, folder=None):
        path = f"{folder or self.home}/{name}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, name, folder=None):
        try:
            with open(f"{folder or self.home}/{name}", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def release(self, files):
        for name, text in files.items():
            if text is None:
                os.remove(f"{self.origin}/{name}")
            else:
                self.put(name, text, self.origin)
        self.git(self.origin, "add", "-A", "-f")
        self.git(self.origin, "commit", "--quiet", "-m", "x")
        return self.git(self.origin, "rev-parse", "HEAD")

    def install(self):
        subprocess.run(["/bin/sh", f"{self.clone}/install.sh"], check=True, capture_output=True)

    def head(self):
        return self.git(self.clone, "rev-parse", "HEAD")

    def status(self):
        return self.git(self.clone, "status", "--porcelain")

    def line(self):
        return news_mac.line(NOW)

    def acts(self):
        return [what for what, _ in (self.line() or {}).get("act", [])]

    def wait(self, done, what="it"):
        until = time.time() + 60
        while not done():
            self.assertLess(time.time(), until, f"waited for {what}")
            time.sleep(0.05)

    def press(self, do):
        """A button, and then the end of what it started."""
        got = news_mac.press(do, None, NOW)
        if got[0] == 200:
            ended = lambda u: "step" not in u or "said" in u  # a finish that git refused keeps its step
            self.wait(lambda: not update_mac.busy() and ended(news_mac.state()["version"].get("update") or {}), f"{do} to end")
        return got

    def update(self):
        return self.press(f"update-{self.two}")

    def assert_at(self, commit, number):
        self.assertEqual((self.head(), self.read("in-use"), self.status()), (commit, f"{number}\n", ""))
        self.assertEqual(self.git(self.clone, "stash", "list"), "")

    # --- by presses ---

    def test_it_updates_goes_back_and_updates_again_by_presses_alone(self):
        self.assertEqual(self.acts(), [f"update-{self.two}"])
        self.assertEqual(self.update(), (200, "Updating…"))
        self.assert_at(self.two, 2)
        got = self.line()
        self.assertEqual((got["state"], got["head"], got["said"]), ("done", "Updated: 1 thing new", "A second thing"))
        self.assertEqual(self.acts(), ["ok", "go-back"])
        self.assertEqual(self.press("go-back")[0], 200)
        self.assert_at(self.one, 1)
        self.assertIsNone(self.line(), "the version left is put away")
        self.assertEqual(news_mac.row(NOW)[0]["press"][:2], ["run", "back"])
        self.assertEqual(news_mac.press("run", None, NOW)[0], 200)
        self.assertEqual(self.update()[0], 200)
        self.assert_at(self.two, 2)
        self.assertEqual(self.press("ok")[0], 200)
        self.assertIsNone(self.line())

    def test_it_takes_the_version_that_was_shown_not_one_that_came_later(self):
        three = self.release({"core/b.txt": "3\n"})
        news_mac.look(NOW)
        self.assertEqual(self.update()[0], 200)
        self.assert_at(self.two, 2)
        self.assertEqual(self.acts(), [f"update-{three}"])

    def test_a_second_press_while_it_runs_does_nothing(self):
        self.put("hook", HOLD.replace("sleep 60", 'while [ ! -f "$HOME/on" ]; do sleep 0.05; done'))
        self.assertEqual(news_mac.press(f"update-{self.two}", None, NOW), (200, "Updating…"))
        self.wait(lambda: self.read("reached") is not None)
        self.assertEqual((self.line()["state"], self.acts()), ("busy", []))
        self.assertEqual(news_mac.press(f"update-{self.two}", None, NOW), (409, "It is updating already. Nothing was done."))
        self.put("on", "")
        self.wait(lambda: not update_mac.busy())
        self.assert_at(self.two, 2)

    def test_an_ai_session_starts_nothing(self):
        r = subprocess.run([sys.executable, "-B", f"{self.clone}/adapters/update_mac.py", "update", self.two], env={**os.environ, "CLAUDECODE": "1"},
                           capture_output=True)
        self.assertNotEqual(r.returncode, 0)
        self.assert_at(self.one, 1)

    def test_what_is_changed_between_the_line_and_the_press_stays(self):
        for name, way in (("core/a.txt", "a file of theirs, changed"), ("core/c.txt", "a file in the way")):
            with self.subTest(way):
                self.put(name, "mine\n", self.clone)
                code, said = self.update()
                self.assertEqual(code, 409, said)
                self.assertEqual((self.head(), self.read(name, self.clone), self.read("in-use")), (self.one, "mine\n", "1\n"))
                if name == "core/c.txt":
                    os.remove(f"{self.clone}/{name}")
                else:
                    self.git(self.clone, "restore", name)

    def test_an_ignored_file_in_the_way_is_not_overwritten(self):
        self.git(self.clone, "config", "core.excludesFile", f"{self.home}/ignore")
        self.put("ignore", "c.txt\n")
        self.put("core/c.txt", "mine\n", self.clone)
        self.assertEqual(self.update()[0], 409)
        self.assertEqual((self.head(), self.read("core/c.txt", self.clone)), (self.one, "mine\n"))

    def test_a_file_the_update_does_not_touch_may_be_there(self):
        self.put("notes.txt", "mine\n", self.clone)
        self.assertEqual(self.update()[0], 200)
        self.assertEqual((self.head(), self.read("notes.txt", self.clone)), (self.two, "mine\n"))

    def test_another_branch_or_a_commit_of_their_own_stops_the_press(self):
        self.git(self.clone, "switch", "--quiet", "-c", "trying")
        self.assertEqual(self.update()[0], 409)
        self.git(self.clone, "switch", "--quiet", "main")
        self.git(self.clone, "commit", "--quiet", "--allow-empty", "-m", "mine")
        mine = self.head()
        self.assertEqual(self.update()[0], 409)
        self.assertEqual(self.head(), mine)

    def test_a_failed_install_leaves_it_as_it_was_and_says_the_installers_words(self):
        self.put("hook", 'if grep -q 2 "$here/core/b.txt"; then echo "Stopped, nothing changed:"; echo "  - job is not ours"; exit 1; fi\n')
        self.assertEqual(self.update()[0], 200)
        self.assert_at(self.one, 1)
        got = self.line()
        self.assertEqual((got["state"], got["head"]), ("failed", "Not updated. You have the version you had"))
        self.assertEqual(got["more"], ["The installer said:", "Stopped, nothing changed:", "  - job is not ours"])
        self.assertEqual(self.acts(), [f"update-{self.two}"])
        os.remove(f"{self.home}/hook")
        self.assertEqual(self.update()[0], 200)
        self.assert_at(self.two, 2)

    def test_when_the_version_before_does_not_install_either_it_says_the_two_commands(self):
        self.put("hook", "echo broken; exit 1\n")
        self.assertEqual(self.update()[0], 200)
        got = self.line()
        self.assertEqual((got["state"], self.head(), self.status()), ("broken", self.one, ""))
        self.assertEqual(got["commands"], ["git -C ~/overview pull --ff-only origin main", "sh ~/overview/install.sh"])
        self.assertEqual(self.press("ok")[0], 200)
        self.assertEqual(self.line()["state"], "new")

    def test_a_change_made_by_the_time_the_install_failed_keeps_the_folder_where_it_is(self):
        self.put("hook", 'if grep -q 2 "$here/core/b.txt"; then echo mine > "$here/core/a.txt"; exit 1; fi\n')
        self.assertEqual(self.update()[0], 200)
        self.assertEqual((self.head(), self.read("core/a.txt", self.clone), self.line()["state"]), (self.two, "mine\n", "broken"))

    def test_pulled_by_hand_finish_installs_it_and_says_why_where_it_cannot(self):
        self.git(self.clone, "pull", "--quiet", "--ff-only")
        self.assertEqual((self.line()["head"], self.acts()), ("Updated, but not installed", ["finish"]))
        self.put("hook", "echo no room; exit 1\n")
        self.assertEqual(news_mac.press("finish", None, NOW)[0], 200)
        self.wait(lambda: not update_mac.busy() and "to" in (news_mac.state()["version"].get("update") or {}))
        self.assertEqual((self.head(), self.line()["more"]), (self.two, ["The installer said:", "no room"]))
        os.remove(f"{self.home}/hook")
        self.assertEqual(news_mac.press("finish", None, NOW)[0], 200)
        self.wait(lambda: not update_mac.busy() and self.read("in-use") == "2\n" and self.line() is None)

    def test_go_back_is_not_there_once_the_folder_changed(self):
        self.update()
        self.put("core/a.txt", "mine\n", self.clone)
        self.assertEqual(self.acts(), ["ok"])
        self.assertEqual(self.press("go-back")[0], 409)
        self.assertEqual((self.head(), self.read("core/a.txt", self.clone)), (self.two, "mine\n"))

    # --- cut off: the updater and all it started are killed ---

    def kill_at(self, do="update"):
        """The updater as a process, killed once something it runs has reached `HOLD`."""
        argv = [sys.executable, "-B", f"{self.clone}/adapters/update_mac.py", do, *([self.two] if do == "update" else [])]
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(p.wait)
        self.wait(lambda: self.read("reached") is not None or p.poll() is not None, "the step")
        self.assertIsNone(p.poll(), "it ended before the step")
        os.killpg(p.pid, signal.SIGKILL)

        def let_go():  # a program begun in the moment of the kill lives on with the lock (seen once in 600), so again until it is free
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(p.pid, signal.SIGKILL)
            return not update_mac.busy()
        self.wait(let_go, "the lock to be let go")
        p.wait()  # only now: until then its number can't become another program's
        os.remove(f"{self.home}/reached")

    def hold_checkout(self, name):
        """git stops as it is about to write this file."""
        self.put(".git/info/attributes", f"{name} filter=hold\n", self.clone)
        self.git(self.clone, "config", "filter.hold.smudge", HOLD)

    def let_checkout_go(self):
        self.git(self.clone, "config", "--unset", "filter.hold.smudge")
        os.remove(f"{self.clone}/.git/info/attributes")
        os.remove(f"{self.clone}/.git/index.lock")  # a killed git leaves it, and only the person takes it away

    def hook_of_git(self, name, text):
        self.put(f".git/hooks/{name}", f"#!/bin/sh\n{text}\n", self.clone)
        os.chmod(f"{self.clone}/.git/hooks/{name}", 0o755)
        return f"{self.clone}/.git/hooks/{name}"

    def test_killed_at_the_first_file_it_can_be_finished(self):
        self.hold_checkout("core/a.txt")
        self.kill_at()
        self.assertEqual((self.head(), self.read("core/a.txt", self.clone)), (self.one, None), "git had only taken the first file away")
        self.assertEqual(self.acts(), ["finish"])
        self.let_checkout_go()
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.two, 2)

    def test_killed_while_the_files_change_it_can_be_finished(self):
        self.hold_checkout("core/c.txt")
        self.kill_at()
        self.assertEqual((self.head(), self.read("core/a.txt", self.clone), self.read("core/c.txt", self.clone)), (self.one, "2\n", None), "half")
        self.assertEqual((self.line()["state"], self.acts()), ("halfway", ["finish"]))
        self.assertEqual(self.press("finish")[0], 200)
        self.assertIn("index.lock", self.line()["commands"][0])
        self.assertEqual(self.head(), self.one)
        self.let_checkout_go()
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.two, 2)
        self.assertEqual(self.line()["state"], "done")

    def test_half_written_with_a_change_of_theirs_on_top_is_left_alone(self):
        self.hold_checkout("core/c.txt")
        self.kill_at()
        self.let_checkout_go()
        self.put("core/b.txt", "mine\n", self.clone)
        self.assertEqual((self.line()["state"], self.line().get("act", [])), ("changed", []))
        self.assertEqual(self.press("finish")[0], 409)
        self.assertEqual(self.read("core/b.txt", self.clone), "mine\n")

    def hold_at_ref(self, ref):
        """git stops as it is about to write this ref."""
        return self.hook_of_git("reference-transaction", f'[ "$1" = prepared ] && grep -q " {ref}$" && {{ {HOLD}; }}\nexit 0')

    def test_killed_before_anything_changed_it_is_offered_again(self):
        hook = self.hold_at_ref("ORIG_HEAD")
        self.kill_at()
        os.remove(hook)
        self.assertEqual((self.head(), self.status(), self.line()["state"]), (self.one, "", "new"))

    def test_killed_with_every_file_new_and_the_commit_not_yet(self):
        hook = self.hold_at_ref("refs/heads/main")
        self.kill_at()
        os.remove(hook)
        self.assertEqual((self.head(), self.read("core/c.txt", self.clone), self.line()["state"]), (self.one, "2\n", "halfway"))
        for left in ("index.lock", "HEAD.lock", "refs/heads/main.lock", "ORIG_HEAD.lock"):
            if os.path.exists(f"{self.clone}/.git/{left}"):
                os.remove(f"{self.clone}/.git/{left}")
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.two, 2)

    def test_killed_while_the_files_of_a_failed_install_are_put_back(self):
        self.put(".git/info/attributes", "core/b.txt filter=hold\n", self.clone)
        self.git(self.clone, "config", "filter.hold.smudge", f'if [ -f "$HOME/now" ]; then {HOLD}; fi; cat')
        self.put("hook", 'if grep -q 2 "$here/core/b.txt"; then touch "$HOME/now"; exit 1; fi\n')
        self.kill_at()
        os.remove(f"{self.home}/now")
        os.remove(f"{self.home}/hook")
        os.remove(f"{self.clone}/.git/index.lock")
        self.assertEqual((self.head(), self.acts()), (self.two, ["finish"]))
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.one, 1)
        self.assertEqual(self.line()["state"], "failed")

    def test_killed_in_the_middle_of_a_file_it_can_be_finished(self):
        for cut in ("", "a lo"):
            with self.subTest(cut):
                two = self.release({"core/a.txt": "a long line\n", "core/d.txt": "a long line\n"})
                news_mac.look(NOW)
                before, used = self.head(), self.read("in-use")
                for name in ("core/a.txt", "core/d.txt"):
                    self.put(name, cut, self.clone)
                update_mac.keep({"from": before, "to": two, "step": "switch"})
                self.assertEqual((self.line()["state"], self.acts()), ("halfway", ["finish"]))
                self.put("core/a.txt", "a lot of mine\n", self.clone)
                self.assertNotIn("finish", self.acts(), "what the new version lacks is theirs")
                self.assertEqual((self.press("finish")[0], self.read("core/a.txt", self.clone), self.read("in-use")), (409, "a lot of mine\n", used))
                self.put("core/a.txt", cut, self.clone)
                self.press("finish")
                self.assert_at(two, 2)
                self.assertEqual(self.read("core/d.txt", self.clone), "a long line\n")
                self.git(self.clone, "reset", "--quiet", "--keep", self.one)
                self.install()
                for name in ("core/a.txt", "core/d.txt"):
                    self.release({name: "1\n" if name == "core/a.txt" else None})

    def test_killed_between_the_new_files_and_the_install(self):
        hook = self.hook_of_git("post-merge", HOLD)
        self.kill_at()
        os.remove(hook)
        self.assertEqual((self.head(), self.read("in-use")), (self.two, "1\n"))
        self.assertEqual((self.line()["head"], self.acts()), ("Updated, but not installed", ["finish"]))
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.two, 2)
        self.assertEqual(self.acts(), ["ok", "go-back"])

    def test_killed_in_the_install_and_finish_fails_it_goes_back(self):
        self.put("hook", HOLD)
        self.kill_at()
        self.assertEqual(self.line()["head"], "Updated, but not installed")
        self.put("hook", 'if grep -q 2 "$here/core/b.txt"; then exit 1; fi\n')
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.one, 1)
        self.assertEqual(self.line()["state"], "failed")

    def test_killed_after_the_install_said_it_was_done_it_is_done(self):
        self.put("install.sh", INSTALL + 'if [ -f "$HOME/hold" ]; then eval "$(cat "$HOME/hold")"; fi\n', self.origin)
        self.git(self.origin, "commit", "--quiet", "-am", "x")
        self.two = self.git(self.origin, "rev-parse", "HEAD")
        news_mac.look(NOW)
        self.put("hold", HOLD)
        self.kill_at()
        self.assertEqual((self.line()["state"], self.read("in-use")), ("done", "2\n"))

    def test_killed_while_it_puts_the_version_before_back(self):
        self.put("hook", 'if grep -q 2 "$here/core/b.txt"; then exit 1; fi\n' + HOLD + "\n")
        self.kill_at()
        self.assertEqual((self.head(), self.line()["head"], self.acts()), (self.one, "Gone back, but not installed", ["finish"]))
        os.remove(f"{self.home}/hook")
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.one, 1)

    def test_killed_after_the_install_had_done_it_the_buttons_work(self):
        self.origin_install = INSTALL + f'if [ -f "$HOME/after" ]; then {HOLD}; fi\n'
        self.two = self.release({"install.sh": self.origin_install})
        news_mac.look(NOW)
        self.put("after", "")
        self.kill_at()
        os.remove(f"{self.home}/after")
        self.assertEqual(self.acts(), ["ok", "go-back"])
        self.assertEqual(self.press("go-back")[0], 200)
        self.assert_at(self.one, 1)
        self.assertEqual(news_mac.state()["version"]["update"]["out"], "back")

    def test_killed_halfway_back_it_can_be_finished(self):
        self.update()
        self.hold_checkout("core/gone.txt")
        self.kill_at("go-back")
        self.let_checkout_go()
        self.assertEqual((self.head(), self.line()["state"], self.acts()), (self.two, "halfway", ["finish"]))
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.one, 1)
        self.assertIsNone(self.line(), "the version left is put away here too")

    # --- what the review of 2027-01-01 found ---

    def test_a_way_back_that_fails_says_so_and_can_be_tried_again(self):
        self.update()
        self.put("hook", 'if grep -q 1 "$here/core/b.txt"; then echo "no room"; exit 1; fi\n')
        self.assertEqual(self.press("go-back")[0], 200)
        self.assert_at(self.two, 2)
        got = self.line()
        self.assertEqual((got["state"], got["head"], got["more"]),
                         ("failed", "Not gone back. You have the version you had", ["The installer said:", "no room"]))
        self.assertEqual(got["act"], [["go-back", "Try again"], ["ok", "OK"]])
        os.remove(f"{self.home}/hook")
        self.assertEqual(self.press("go-back")[0], 200)
        self.assert_at(self.one, 1)

    def test_killed_while_a_failed_way_back_is_undone_it_says_so_too(self):
        self.update()
        self.put("hook", 'if grep -q 1 "$here/core/b.txt"; then exit 1; fi\n' + HOLD + "\n")
        self.kill_at("go-back")
        os.remove(f"{self.home}/hook")
        self.assertEqual((self.head(), self.acts()), (self.two, ["finish"]))
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.two, 2)
        self.assertEqual((self.line()["head"], self.acts()), ("Not gone back. You have the version you had", ["go-back", "ok"]))

    def test_killed_right_after_the_files_of_a_failed_install_are_back(self):
        """The old files are there and its installer didn't run: that is no update, and it isn't done."""
        hook = self.hook_of_git("reference-transaction", f'[ "$1" = committed ] && grep -q " refs/heads/main$" && [ -f "$HOME/now" ] && {{ {HOLD}; }}\nexit 0')
        self.put("hook", 'if grep -q 2 "$here/core/b.txt"; then touch "$HOME/now"; exit 1; fi\n')
        self.kill_at()
        for name in (hook, f"{self.home}/now", f"{self.home}/hook"):
            os.remove(name)
        self.assertEqual((self.head(), self.line()["head"], self.acts()), (self.one, "Gone back, but not installed", ["finish"]))
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.one, 1)
        self.assertEqual(self.line()["state"], "failed")

    def test_pause_does_not_hide_an_update_that_was_cut_off(self):
        self.put("hook", HOLD)
        self.kill_at()
        os.remove(f"{self.home}/hook")
        with news_mac.changing() as looks:
            looks["version"]["paused"] = True
        self.assertEqual(self.acts(), ["finish"])
        self.assertEqual(self.press("finish")[0], 200)
        self.assertEqual(self.acts(), ["ok", "go-back"])
        self.press("ok")
        self.assertIsNone(self.line())

    def test_what_a_killed_git_leaves_is_said_in_plain_words_with_the_command(self):
        self.hold_checkout("core/c.txt")
        self.kill_at()
        got = self.line()
        self.assertEqual((got["state"], got["commands"], got["copy"]), ("halfway", ["rm ~/overview/.git/index.lock"], True))
        words = " ".join(got["more"])
        self.assertIn("Terminal", words)
        self.assertIn("Finish", words)
        self.press("finish")
        self.assertNotIn("Git said", " ".join(self.line()["more"]), "its words say the same, for who knows git")
        copied = []
        news_mac.press("copy", lambda argv, input, **_: copied.append(input) or mock.Mock(returncode=0), NOW)
        self.assertEqual(copied, ["rm ~/overview/.git/index.lock"])
        self.let_checkout_go()
        self.assertEqual((self.line()["commands"], self.line().get("more")), ([], None))
        self.assertEqual(self.press("finish")[0], 200)
        self.assert_at(self.two, 2)

    def test_a_lock_that_was_there_before_the_press_is_said_the_same_way(self):
        self.put(".git/index.lock", "", self.clone)
        self.update()
        got = self.line()
        self.assertEqual((got["state"], got["commands"], got["copy"]), ("failed", ["rm ~/overview/.git/index.lock"], True))
        self.assertIn("Try again", " ".join(got["more"]))
        os.remove(f"{self.clone}/.git/index.lock")
        self.update()
        self.assert_at(self.two, 2)

    def test_where_git_stops_halfway_by_itself_it_can_be_finished(self):
        self.put(".git/info/attributes", "core/c.txt filter=full\n", self.clone)
        self.git(self.clone, "config", "filter.full.smudge", "false")
        self.git(self.clone, "config", "filter.full.required", "true")
        self.update()
        self.assertEqual((self.head(), self.read("core/a.txt", self.clone)), (self.one, "2\n"), "half")
        self.assertEqual((self.line()["state"], self.acts(), self.line()["more"][0]), ("halfway", ["finish"], "Git said:"))
        os.remove(f"{self.clone}/.git/info/attributes")
        self.press("finish")
        self.assert_at(self.two, 2)

    def test_their_git_settings_change_neither_the_way_nor_the_lock(self):
        self.git(self.clone, "config", "branch.main.mergeOptions", "--squash")
        self.put("monitor", '#!/bin/sh\ntouch "$HOME/monitored"\n')  # git's own stays when git ends, and would keep the lock
        os.chmod(f"{self.home}/monitor", 0o755)
        self.git(self.clone, "config", "core.fsmonitor", f"{self.home}/monitor")
        self.assertEqual(self.update()[0], 200)
        self.assertIsNone(self.read("monitored"))
        self.assert_at(self.two, 2)
        self.assertEqual(self.press("go-back")[0], 200)
        self.assert_at(self.one, 1)

    def test_killed_between_the_note_and_the_first_file_nothing_is_lost(self):
        self.update()
        update_mac.keep({"from": self.two, "to": self.one, "back": True, "step": "switch"})
        self.assertEqual((self.line()["head"], self.acts()), ("Not gone back. You have the version you had", ["go-back", "ok"]))
        self.press("go-back")
        self.assert_at(self.one, 1)
        # the same where a version that couldn't be installed is taken back
        self.git(self.clone, "merge", "--quiet", "--ff-only", self.two)
        self.put("hook", 'grep -q 2 "$here/core/b.txt" && { echo "no room"; exit 1; }\n')
        update_mac.keep({"from": self.two, "to": self.one, "undo": True, "why": ["The installer said:", "no room"], "step": "switch"}, installed=self.one, put_away="")
        self.assertEqual(self.acts(), ["finish"])
        self.press("finish")
        self.assert_at(self.one, 1)
        self.assertEqual((self.line()["state"], self.line()["more"]), ("failed", ["The installer said:", "no room"]))

    def test_no_agent_starts_it_whatever_its_name(self):
        for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CURSOR_AGENT"):
            with self.subTest(name), mock.patch.dict(os.environ, {name: "1"}):
                self.assertEqual(news_mac.press(f"update-{self.two}", None, NOW)[0], 409)
        self.assert_at(self.one, 1)

    def test_a_change_git_was_told_not_to_look_at_stays(self):
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag):
                self.git(self.clone, "update-index", f"--{flag}", "core/a.txt")
                self.put("core/a.txt", "mine\n", self.clone)
                self.update()  # of the second flag only git knows, and it refuses
                self.assertEqual((self.read("core/a.txt", self.clone), self.head(), self.read("in-use")), ("mine\n", self.one, "1\n"))
                self.git(self.clone, "update-index", f"--no-{flag}", "core/a.txt")
                self.git(self.clone, "restore", "core/a.txt")


if __name__ == "__main__":
    unittest.main()
