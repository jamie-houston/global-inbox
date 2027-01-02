"""`install.sh` of the copy others get, in made-up homes: what it makes, that it never overwrites or removes what it didn't make, and that
`--remove` leaves the person's settings, notes and record."""
import json
import os
import plistlib
import re
import shutil
import subprocess
import tempfile
import unittest

from paths import ROOT
import practice_lock
import share_list

practice_lock.require()


def copy_to(folder):
    names = [os.path.relpath(os.path.join(at, n), ROOT) for at, _, files in os.walk(ROOT) for n in files]
    with open(f"{ROOT}/share/list.txt", encoding="utf-8") as f:
        names, _ = share_list.pick(names, f.read())
    for name in names:
        to = f"{folder}/{name}"
        os.makedirs(os.path.dirname(to), exist_ok=True)
        shutil.copy2(f"{ROOT}/{name}", to, follow_symlinks=False)


class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = tempfile.TemporaryDirectory()
        copy_to(f"{cls.made.name}/copy")

    @classmethod
    def tearDownClass(cls):
        cls.made.cleanup()

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        shutil.copytree(f"{self.made.name}/copy", f"{self.home}/overview", symlinks=True)
        for name in ("claude", "herdr-app", "hc"):
            self.put(f".local/bin/{name}", "#!/bin/sh\n", 0o755)
        self.claude, self.panel = ".claude/settings.json", ".config/herdr-app/mods/task-list"

    def put(self, name, text, mode=0o644):
        path = f"{self.home}/{name}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def read(self, name):
        with open(f"{self.home}/{name}", encoding="utf-8") as f:
            return f.read()

    def tree(self):
        """Everything in the home but the copy itself: folders, links and where they lead, files and what is in them."""
        out = {}
        for at, dirs, files in os.walk(self.home):
            if at == self.home:
                dirs.remove("overview")
            for n in dirs + files:
                path = os.path.join(at, n)
                if os.path.islink(path):
                    out[os.path.relpath(path, self.home)] = "-> " + os.readlink(path)
                elif os.path.isdir(path):
                    out[os.path.relpath(path, self.home)] = "folder"
                else:
                    with open(path, "rb") as f:
                        out[os.path.relpath(path, self.home)] = f.read()
        return out

    def run_it(self, *args, code=0, folder="overview", path="/usr/bin:/bin"):
        r = subprocess.run(["/bin/sh", f"{self.home}/{folder}/install.sh", *args], capture_output=True, text=True, cwd="/",
                           env={"HOME": self.home, "PATH": path, "TMPDIR": os.environ["TMPDIR"], practice_lock.MARK: "1"})
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return r.stdout

    def test_only_a_first_install_marks_the_walk_through(self):
        mark = ".local/share/overview/walk.json"
        self.assertIn("It shows you around.", self.run_it())
        self.assertEqual(json.loads(self.read(mark)), {"page": 0})
        os.remove(f"{self.home}/{mark}")  # Done or Skip all
        self.assertNotIn("shows you around", self.run_it())
        self.assertFalse(os.path.exists(f"{self.home}/{mark}"))
        self.run_it("--remove")
        self.assertNotIn("shows you around", self.run_it())  # their settings are still there
        self.assertFalse(os.path.exists(f"{self.home}/{mark}"))

    def test_a_first_install_has_the_front_desk_on_and_an_update_changes_neither(self):
        settings, ran = ".config/gi/settings.json", f"{self.home}/ran"
        self.put(".local/bin/hc", f'#!/bin/sh\necho "$@" >> "{ran}"\n', 0o755)
        self.assertIn("The front desk is on.", self.run_it())
        self.assertEqual(json.loads(self.read(settings))["front_desk"], "desk")
        self.assertTrue(os.access(f"{self.home}/overview/bin/shared-desk", os.X_OK))
        self.assertFalse(os.path.exists(ran))  # on starts nothing
        self.put(settings, '{"vault": "made-up-notes", "repos_folder": "made-up-code"}')  # switched off
        self.assertNotIn("The front desk is on.", self.run_it())
        self.assertNotIn("front_desk", self.read(settings))
        self.assertFalse(os.path.exists(ran))

    def test_settings_of_an_older_program_are_no_first_install_and_remove_takes_the_mark(self):
        self.put(".config/gi/settings.json", '{"vault": "made-up-notes", "repos_folder": "made-up-code"}')
        self.assertNotIn("shows you around", self.run_it())
        self.assertFalse(os.path.exists(f"{self.home}/.local/share/overview/walk.json"))
        self.run_it("--remove")
        os.remove(f"{self.home}/.config/gi/settings.json")
        self.run_it()
        self.put(".local/share/overview/walk.json.new", "{}")  # Overview was cut off while it kept the page
        self.run_it("--remove")
        self.assertFalse(os.path.exists(f"{self.home}/.local/share/overview"))

    def test_it_installs_twice_the_same_and_remove_leaves_what_is_the_persons(self):
        before = self.tree()
        said = self.run_it()
        self.assertIn("Overview is installed from ~/overview.", said)
        self.assertIn("doesn't look in ~/.local/bin yet", said)
        self.assertNotIn("doesn't look in", self.run_it(path=f"{self.home}/.local/bin:/usr/bin:/bin"))
        first = self.tree()
        for name in ("task-session", "gi", "job", "session-start-hook", "private-guard"):
            self.assertTrue(os.access(f"{self.home}/.local/bin/{name}", os.X_OK), name)
        self.assertFalse(os.path.islink(f"{self.home}/{self.panel}/lib-plan.js"))  # Herdr follows no link out of the folder
        details = f"{self.home}/.config/herdr-app/mods/view-details"
        self.assertEqual([n for n in os.listdir(details) if os.path.islink(f"{details}/{n}")], [])
        self.assertIn("main.js", os.listdir(details))
        for folder in (details, f"{self.home}/{self.panel}"):  # all that a panel loads came with it
            for name in [n for n in os.listdir(folder) if n.endswith(".js")]:
                for file in re.findall(r'from "(\.\.?/[^"]+)"', self.read(os.path.relpath(f"{folder}/{name}", self.home))):
                    self.assertTrue(os.path.isfile(f"{folder}/{file}"), f"{folder}/{name}: {file}")
        self.assertTrue(os.path.isfile(f"{details}/row.js"))
        self.assertIn("name: overview", self.read(".claude/skills/overview/SKILL.md"))
        self.run_it(path=f"{self.home}/.local/bin:/usr/bin:/bin")  # the same terminal: its PATH is noted for Update now
        self.assertEqual(self.tree(), first)
        self.assertEqual(self.read(self.claude).count("session-start-hook"), 2)  # one hook, which names it twice
        self.put(".local/state/gi/record.jsonl", "{}\n")
        self.put(f"{self.panel}/jsconfig.json", "{}")  # Herdr's own
        self.assertIn("Overview is removed", self.run_it("--remove"))
        left = {k: v for k, v in self.tree().items() if before.get(k) != v}
        mine = (".config", ".config/gi", ".config/gi/settings.json", ".local/state", ".local/state/gi", ".local/state/gi/record.jsonl")
        self.assertEqual([k for k in left if k not in mine and not k.startswith("overview-notes")], [])
        self.assertIn("overview-notes/areas/work/first-project/first-project.md", left)
        self.assertEqual([k for k in before if k not in self.tree()], [])
        self.assertIn("Nothing to remove", self.run_it("--remove"))

    def test_a_link_that_leads_out_of_the_folder_brings_nothing_in(self):
        self.put("secret.txt", "not for a panel")
        os.symlink(f"{self.home}/secret.txt", f"{self.home}/overview/screens/view-details/more.js")
        self.assertIn("more.js leads out of this folder", self.run_it(code=1))
        self.assertFalse(os.path.lexists(f"{self.home}/.config/herdr-app/mods/view-details/more.js"))

    def test_the_installed_commands_know_the_first_project(self):
        self.run_it()
        r = subprocess.run([f"{self.home}/.local/bin/task-session", "projects-at-a-glance", "--json"], capture_output=True, text=True,
                           env={"HOME": self.home, "PATH": "/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("first-project", r.stdout)

    def test_what_is_in_the_way_is_named_and_nothing_changes(self):
        for name in (".local/bin/gi", ".local/bin/task-session", ".claude/skills/overview/SKILL.md", f"{self.panel}/main.js", f"{self.panel}/theirs.js"):
            with self.subTest(name):
                self.put(name, "theirs\n")
                before = self.tree()
                said = self.run_it(code=1)
                self.assertIn("Stopped, nothing changed", said)
                self.assertIn("isn't ours", said)
                self.assertEqual(self.tree(), before)
                self.run_it("--remove")  # there is nothing of ours to take
                self.assertEqual(self.tree(), before)
                os.remove(f"{self.home}/{name}")
                if name.startswith(".claude"):
                    os.rmdir(f"{self.home}/.claude/skills/overview")

    def test_a_link_of_theirs_isnt_followed_or_replaced(self):
        self.put("dotfiles/gi", "theirs\n")
        os.symlink(f"{self.home}/dotfiles/gi", f"{self.home}/.local/bin/gi")
        os.makedirs(f"{self.home}/.config/herdr-app/mods")
        os.makedirs(f"{self.home}/dotfiles/panel")
        os.symlink(f"{self.home}/dotfiles/panel", f"{self.home}/{self.panel}")
        before = self.tree()
        said = self.run_it(code=1)
        self.assertIn("~/.local/bin/gi", said)
        self.assertIn("mods/task-list", said)
        self.assertEqual(self.tree(), before)

    def test_claudes_settings_keep_everything_of_theirs(self):
        theirs = {"model": "their-own", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "é"}]}],
                                                 "SessionStart": [{"matcher": "x", "hooks": [{"type": "command", "command": "theirs"}]}, {"hooks": []}]}, "z": 1}
        self.put("dotfiles/claude.json", json.dumps(theirs), 0o600)
        os.makedirs(f"{self.home}/.claude")
        os.symlink("../dotfiles/claude.json", f"{self.home}/{self.claude}")
        self.run_it()
        self.assertTrue(os.path.islink(f"{self.home}/{self.claude}"))
        self.assertEqual(os.stat(f"{self.home}/dotfiles/claude.json").st_mode & 0o777, 0o600)
        got = json.loads(self.read(self.claude))
        self.assertEqual(len(got["hooks"]["SessionStart"]), 3)
        self.run_it("--remove")
        self.assertEqual(json.loads(self.read(self.claude)), theirs)

    def test_settings_that_dont_read_or_cant_be_written_stop_it(self):
        for text in ("{not json", "[]", '{"hooks": {"SessionStart": {}}}', '{"hooks": {"SessionStart": [{"hooks": ["x"]}]}}', '{"model": "\\ud83d"}'):
            with self.subTest(text):
                self.put(self.claude, text)
                before = self.tree()
                self.assertIn("doesn't read as Claude's settings", self.run_it(code=1))
                self.assertEqual(self.tree(), before)
        self.put(self.claude, "{}", 0o444)
        before = self.tree()
        self.assertIn("can't be written", self.run_it(code=1))
        self.assertEqual(self.tree(), before)
        with open(f"{ROOT}/share/install.py", encoding="utf-8") as f:
            hook = next(line for line in f if line.startswith("HOOK = "))[8:-2]
        os.chmod(f"{self.home}/{self.claude}", 0o644)
        self.put(self.claude, json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": hook}]}]}}), 0o444)
        before = self.read(self.claude)  # whoever manages it put the line in, as the guide says
        self.run_it()
        self.run_it("--remove")
        self.assertEqual(self.read(self.claude), before)

    def test_its_own_settings_that_dont_read_stop_it_with_the_file_and_line(self):
        for text, why in (('{\n"vault": "~/mine",\n}', "line 3: "), ("[]", "no {...}"), ('\ufeff{"vault": "~/mine"}', "line 1: ")):
            self.put(".config/gi/settings.json", text)
            before = self.tree()
            said = self.run_it(code=1)
            self.assertEqual(self.tree(), before)
            self.assertIn("~/.config/gi/settings.json doesn't read", said)
            self.assertIn(why, said)
            self.assertFalse(os.path.lexists(f"{self.home}/.local/bin/task-session"))
            self.assertEqual(self.read(".config/gi/settings.json"), text)

    def test_their_own_settings_and_notes_stay_as_they_are(self):
        self.put(".config/gi/settings.json", '{"vault": "~/mine"}')
        self.run_it()
        self.assertEqual(self.read(".config/gi/settings.json"), '{"vault": "~/mine"}')
        self.assertFalse(os.path.exists(f"{self.home}/overview-notes"))

    def test_a_panel_file_they_changed_is_kept(self):
        self.run_it()
        self.put(f"{self.panel}/preview.js", "// mine\n")
        self.assertIn("preview.js was changed since we made it", self.run_it(code=1))
        self.assertIn("Left alone, it isn't as we made it: ~/.config/herdr-app/mods/task-list/preview.js", self.run_it("--remove"))
        self.assertEqual(self.read(f"{self.panel}/preview.js"), "// mine\n")
        self.assertEqual(os.listdir(f"{self.home}/{self.panel}"), ["preview.js"])

    def test_remove_takes_the_page_in_the_browser_away_or_says_how(self):
        """What launchd starts it by (adapters/local_page_mac.py). The lock has no launchd, so a stand-in for the command takes it away, or can't."""
        entry = "Library/LaunchAgents/com.overview.local-page.plist"
        for works in (True, False):
            with self.subTest(works):
                self.run_it()
                self.put(entry, "")
                self.put("overview/bin/task-session", f"import os, sys\nwith open({self.home + '/asked'!r}, 'w') as f:\n    f.write(' '.join(sys.argv[1:]))\n"
                         + (f"os.remove({f'{self.home}/{entry}'!r})\n" if works else "sys.exit('it went wrong')\n"))
                said = self.run_it("--remove")
                self.assertTrue(os.path.exists(f"{self.home}/asked"), "the page was left there")
                self.assertEqual(self.read("asked"), "local-page off")
                self.assertEqual("launchctl bootout" in said, not works)
                self.assertIn("Overview is removed", said)

    def test_the_job_that_looks_for_a_newer_version(self):
        """A made-up repo, and a stand-in for `launchctl` first on the PATH: the lock has no launchd."""
        plist = "Library/LaunchAgents/com.global-inbox.news.plist"
        self.put("fake/launchctl", f"#!/bin/sh\necho \"$1\" >> {self.home}/asked\n", 0o755)
        path = f"{self.home}/fake:/usr/bin:/bin"

        def git(folder, *args):
            who = ("-c", "user.name=a", "-c", "user.email=a@b")
            subprocess.run(["git", "-C", f"{self.home}/{folder}", *who, *args], check=True, capture_output=True, env={"HOME": self.home})

        self.assertIn("came without git", self.run_it(path=path))
        self.assertFalse(os.path.exists(f"{self.home}/{plist}"))
        git("overview", "init", "--quiet", "--initial-branch=main")
        git("overview", "add", "-A")
        git("overview", "commit", "--quiet", "-m", "one")
        git(".", "clone", "--quiet", "--bare", "overview", "origin.git")
        git("overview", "remote", "add", "origin", f"{self.home}/origin.git")

        said = self.run_it(path=path)
        self.assertIn("once an hour", said)
        self.assertIn("overview/adapters/news_mac.py", self.read(plist))
        self.assertIn("bootstrap", self.read("asked"))
        self.assertNotIn("once an hour", self.run_it(path=path))

        def gi(*args):
            r = subprocess.run([f"{self.home}/.local/bin/gi", "jobs", "--json", *args], capture_output=True, text=True, cwd="/",
                               env={"HOME": self.home, "PATH": path, "TMPDIR": os.environ["TMPDIR"], practice_lock.MARK: "1"})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return json.loads(r.stdout)

        # somebody else releases a version
        git(".", "clone", "--quiet", "origin.git", "other")
        with open(f"{self.home}/other/screens/task-list/preview.js", "a") as f:
            f.write("// newer\n")
        git("other", "commit", "--quiet", "-am", "two")
        git("other", "push", "--quiet")
        self.assertIsNone(gi().get("news"))
        job = subprocess.run(plistlib.loads(self.read(plist).encode())["ProgramArguments"], capture_output=True, text=True, cwd="/",
                             env={"HOME": self.home, "PATH": "/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], practice_lock.MARK: "1"})
        self.assertEqual((job.returncode, job.stderr), (0, ""))
        got = gi()
        self.assertEqual(got["news"]["head"], "A new version of Overview: small repairs")
        self.assertEqual([j["id"] for m in got["macs"] for j in m["list"]], ["mac-news-version"])
        git("overview", "pull", "--quiet", "--ff-only", "origin", "main")
        self.assertEqual(gi().get("news")["state"], "not installed")
        self.run_it(path=path)
        self.assertIsNone(gi().get("news"))

        pressed = gi("--press", "mac-news-version", "pause")
        self.assertEqual(pressed, {"ok": True, "said": "Off"})
        self.assertFalse(os.path.exists(f"{self.home}/{plist}"))
        self.run_it(path=path)
        self.assertFalse(os.path.exists(f"{self.home}/{plist}"), "a second install.sh leaves the pause")
        ai = subprocess.run([f"{self.home}/.local/bin/gi", "jobs", "--json", "--press", "mac-news-version", "resume"], capture_output=True, text=True,
                            env={"HOME": self.home, "PATH": path, "TMPDIR": os.environ["TMPDIR"], practice_lock.MARK: "1", "CLAUDECODE": "1"})
        self.assertFalse(json.loads(ai.stdout)["ok"])

        gi("--press", "mac-news-version", "resume")
        self.assertTrue(os.path.exists(f"{self.home}/{plist}"))
        self.run_it("--remove", path=path)
        for name in (plist, ".local/share/overview"):
            self.assertFalse(os.path.exists(f"{self.home}/{name}"), name)

    def test_a_home_with_a_server_gets_no_job(self):
        self.put(".config/gi/settings.json", '{"hub": "made-up"}')
        said = self.run_it()
        self.assertNotIn("newer version", said)
        self.assertNotIn("came without git", said)
        self.assertFalse(os.path.exists(f"{self.home}/Library"))

    def test_a_newer_folder_and_a_moved_one(self):
        self.run_it()
        with open(f"{self.home}/overview/screens/task-list/preview.js", "a") as f:
            f.write("// newer\n")
        os.remove(f"{self.home}/overview/screens/task-list/link.js")
        os.rename(f"{self.home}/overview", f"{self.home}/moved")
        os.mkdir(f"{self.home}/overview")  # `tree` leaves this name out
        self.run_it(folder="moved")
        self.assertIn("// newer", self.read(f"{self.panel}/preview.js"))
        self.assertFalse(os.path.exists(f"{self.home}/{self.panel}/link.js"))
        self.assertEqual(os.readlink(f"{self.home}/.local/bin/gi"), f"{self.home}/moved/bin/gi")

    def test_one_cut_off_halfway_can_be_repeated_or_removed(self):
        for then in ((), ("--remove",)):
            with self.subTest(then):
                self.run_it()
                os.remove(f"{self.home}/{self.panel}/main.js")
                os.remove(f"{self.home}/.local/bin/job")
                self.run_it(*then)
                self.assertEqual(os.path.exists(f"{self.home}/{self.panel}/main.js"), not then)

    def test_no_copy_of_claudes_settings_is_open_to_others_or_left_behind(self):
        self.put(self.claude, '{"env": {"A_KEY": "made up"}}', 0o600)
        self.run_it()
        self.assertEqual(os.stat(f"{self.home}/.local/share/overview/claude-settings.before.json").st_mode & 0o777, 0o600)
        self.put(f"{self.claude}.overview-new", "half")  # as a run leaves it that was cut off while it wrote
        self.run_it("--remove")
        self.assertEqual([k for k in self.tree() if "overview" in k and not k.startswith("overview-notes")], [])

    def test_what_is_missing_is_named(self):
        for name in ("claude", "hc"):
            os.remove(f"{self.home}/.local/bin/{name}")
        before = self.tree()
        said = self.run_it(code=1)
        self.assertIn("Claude Code (step 2", said)
        self.assertIn("command hc", said)
        self.assertNotIn("command herdr-app", said)
        self.assertEqual(self.tree(), before)
        self.assertIn("--remove", self.run_it("--what", code=2))


class Picture(unittest.TestCase):
    def test_a_picture_nobody_looked_at_stops_the_word_check(self):
        with tempfile.TemporaryDirectory() as d:
            part = lambda kind, data=b"": len(data).to_bytes(4, "big") + kind + data + b"crc!"
            png = b"\x89PNG\r\n\x1a\n" + part(b"IHDR", b"\0" * 13) + part(b"IDAT", b"a@b \xff")
            for name, data in (("copy/a.png", png + part(b"IEND")), ("words.txt", b"zanzibar\n"), ("fine.txt", b"# none\n")):
                os.makedirs(os.path.dirname(f"{d}/{name}"), exist_ok=True)
                with open(f"{d}/{name}", "wb") as f:
                    f.write(data)
            check = lambda: subprocess.run(["/usr/bin/python3", f"{ROOT}/tools/check-private.py", f"{d}/copy", "--words", f"{d}/words.txt", "--fine", f"{d}/fine.txt"],
                                           capture_output=True, text=True)
            r = check()
            self.assertEqual(r.returncode, 1, r.stderr)
            seen = r.stdout.split("a picture to look at: ")[1].split()[0]
            with open(f"{d}/fine.txt", "w") as f:
                f.write(f"a.png | {seen} | looked at\n")
            self.assertEqual(check().returncode, 0)
            for data, why in ((png + part(b"tEXt", b"Author\0somebody") + part(b"IEND"), "more than a picture: tEXt"), (png + part(b"eXIf", b"where") + part(b"IEND"), "eXIf"),
                              (png + part(b"IEND") + b"other", "bytes after its end"), (b"\xff\xd8 a photo", "a picture to look at")):
                with open(f"{d}/copy/a.png", "wb") as f:
                    f.write(data)
                self.assertEqual(check().returncode, 1)
                self.assertIn(why, check().stdout)


if __name__ == "__main__":
    unittest.main()
