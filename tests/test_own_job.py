"""Share a job of your own: what goes, what stops it, and the branch that arrives. Made-up home, job and repo; `gh` is a stand-in."""
import json
import os
import plistlib
import subprocess
import sys
import types
import unittest
from unittest import mock

from paths import ROOT
import practice_lock

practice_lock.require()
from adapters import own_job_mac, shared_mac
from core import shared
import test_shared

LABEL = "my.weekly"
KEY = "sk-" + "a1B2c3D4" * 5
GOOD = "import os\nprint(len(os.listdir(os.environ['NOTES_FOLDER'])))\n"


class Share(unittest.TestCase):
    setUp_mac = test_shared.Mac.setUp
    launchctl, write, git, publish = test_shared.Mac.launchctl, test_shared.Mac.write, test_shared.Mac.git, test_shared.Mac.publish

    def setUp(self):
        self.setUp_mac()
        self.git("config", "receive.denyCurrentBranch", "ignore")
        self.write(self.settings, json.dumps({"me": "jordy", "shared": {"team": f"file://{self.repo}"}, "jobs": {LABEL: {"name": "Weekly count"}}}))
        self.program = f"{self.home}/mine/weekly.py"
        self.write(self.program, f"KEY = '{KEY}'\n")
        os.makedirs(f"{self.home}/Library/LaunchAgents")
        self.plist = f"{self.home}/Library/LaunchAgents/{LABEL}.plist"
        with open(self.plist, "wb") as f:
            plistlib.dump({"Label": LABEL, "ProgramArguments": ["/usr/bin/python3", self.program], "EnvironmentVariables": {"NOTES_AT": "hush-hush"}}, f)
        self.gh, self.asked_gh = {}, []
        self.mac.run_program = self.run_it
        self.own = own_job_mac.Own(self.mac)
        self.job = f"{self.mac.data}/share-own/{LABEL}/job"
        os.makedirs(self.job)
        which = mock.patch.object(own_job_mac.shutil, "which", lambda *_, **__: "/made/up/gh" if self.gh else None)
        which.start()
        self.addCleanup(which.stop)

    def run_it(self, argv, **_):
        if argv[0] == "git":
            return types.SimpleNamespace(returncode=0, stdout="Sam Sample\n", stderr="")
        self.assertEqual(argv[0], "/made/up/gh")
        self.asked_gh.append(argv[1:])
        said = self.gh.get(" ".join(argv[1:3]))
        return types.SimpleNamespace(returncode=0 if said else 1, stdout=said or "", stderr="")

    def made(self, program=GOOD, **more):
        self.write(f"{self.job}/job.json", test_shared.job(**{"name": "Weekly count", "by": "Sam", **more}))
        self.write(f"{self.job}/count.py", program)

    def stops(self):
        return "\n".join(self.own.page(LABEL)["stops"])

    def there(self, *args):
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, text=True).stdout.strip()

    def test_done_when(self):
        """A key, a home folder and a word of the list each stop it; mended, it arrives as a branch that chunk 1 can add."""
        self.own.add_words(["Acme", "Sample"])
        for bad, why in ((f"KEY = '{KEY}'\n", "line 1"), ("open('/Us" "ers/samsample/notes')\n", "line 1"), ("# for Acme\n", "“Acme”, a word on your list"),
                         ("ZONE = 'America" + "/Somewhere'\n", "time zones")):
            with self.subTest(why=why, bad=bad[:12]):
                self.made(bad)
                page = self.own.page(LABEL)
                self.assertIn("count.py, line 1: ", self.stops())
                self.assertIn(why, self.stops())
                self.assertEqual(page["shown"], "")
                with self.assertRaisesRegex(shared.Refused, "stop it"):
                    self.own.send(LABEL, "team", "x")
        self.assertEqual(self.there("branch", "--list", "share/*"), "")
        self.made()
        page = self.own.page(LABEL)
        self.assertEqual(page["stops"], [])
        said, link = self.own.send(LABEL, "team", page["shown"])
        self.assertIn("as the branch share/weekly-count-", said)
        self.assertEqual(link, "")
        branch = self.there("for-each-ref", "--format=%(refname:short)", "refs/heads/share")
        self.assertEqual(self.there("diff", "--name-only", "main", branch).split(), ["shared/weekly-count/count.py", "shared/weekly-count/job.json"])
        self.assertEqual(self.there("log", "-1", "--format=%ae %ce %an", branch), "noreply@localhost noreply@localhost Sam")
        self.there("reset", "--hard", branch)  # somebody joins it
        self.assertEqual(self.mac.show("team/weekly-count")["files"]["count.py"], GOOD)
        with self.assertRaisesRegex(shared.Refused, "has it already"):
            self.own.send(LABEL, "team", self.own.page(LABEL)["shown"])

    def test_what_changed_since_it_was_shown_doesnt_go(self):
        self.own.add_words(["Acme", "Sample"])
        self.made()
        shown = self.own.page(LABEL)["shown"]
        self.made(GOOD + "print(2)\n")
        with self.assertRaisesRegex(shared.Refused, "it changed, look again"):
            self.own.send(LABEL, "team", shown)
        with self.assertRaisesRegex(shared.Refused, "names no"):
            self.own.send(LABEL, "elsewhere", shown)
        self.assertEqual(self.there("branch", "--list", "share/*"), "")

    def test_without_words_it_asks_first(self):
        self.made()
        page = self.own.page(LABEL)
        self.assertFalse(page["words"])
        self.assertEqual(page["shown"], "")
        with self.assertRaisesRegex(shared.Refused, "list of words is empty"):
            self.own.send(LABEL, "team", "x")
        self.own.add_words(["Acme", "Sam Sample"])
        self.assertTrue(self.own.page(LABEL)["shown"])
        self.assertEqual(os.stat(self.own.words_file).st_mode & 0o777, 0o600)
        with self.assertRaises(shared.Refused):
            self.own.add_words(["# x"])

    def test_your_name_may_stand_in_by_and_nowhere_else(self):
        self.own.add_words(["Acme", "Sam"])
        self.made()
        self.assertEqual(self.stops(), "")
        self.made("# by Sam\n")
        self.assertIn("count.py, line 1: “Sam”", self.stops())
        self.made(by="Sam of Acme")
        self.assertIn("“Acme”", self.stops())

    def test_letters_as_codes_and_a_bad_job_stop_it(self):
        self.own.add_words(["Acme"])
        self.made()
        with open(f"{self.job}/job.json", encoding="utf-8") as f:
            text = f.read()
        self.write(f"{self.job}/job.json", text.replace("Counts", "\\u0041cme"))
        self.assertIn("written as codes", self.stops())
        self.made(ai=True)
        self.assertIn("use AI", self.stops())
        self.made()
        os.symlink(self.program, f"{self.job}/link.py")
        self.assertIn("is a link", self.stops())

    def test_written_another_way_it_stops_too(self):
        """What the review got past the check: a name joined or taken apart, other letters for the same, codes, and keys of other kinds."""
        self.own.add_words(["Acme", "Sam Sample", "M\u00fcller"])
        for text in ("# samsample", "sam_sample = 1", "# Sam  Sample", "# Sam\n# Sample", "# ask Sam", "# Mu\u0308ller", "# \uff21cme", "# \u0410cme", "s = '\\x41cme'", "s = '\\u0041cme'",
                     "s = '%41cme'", "s = '&#x41;cme'", "s = '&#65;cme'", "s = 'Zm9yIEFjbWU='", "export API_TOKEN=ab-cd-ef-gh-12-34", "T = 'github_" + "pat_11ABCDE_abcdefghijkABC'", "T = 'eyJ" + "hbGciOi.eyJzdWIi.abc'",
                     "curl -u jo:hunter2 x", "at = 'ftp://jo:pw1234" "@host'", "at = 'smb://nas/share'", "'-Us" + "ers-zed-work'", "'C:\\Us" + "ers\\zed'", "'a4:83:e7:12" + ":34:56'", "'+44 20 7946" + " 0958'"):
            with self.subTest(text):
                self.made(text + "\n")
                self.assertIn("count.py, line 1: ", self.stops())
        for name in ("M\u0075\u0308ller.py", ".env", "my.pem"):
            with self.subTest(name):
                self.made()
                self.write(f"{self.job}/{name}", "x\n")
                self.assertIn(", its name: ", self.stops())
                os.remove(f"{self.job}/{name}")
        self.made("import datetime\nprint(f'{1:%H:%M}', 'date -u +%H:%M', 'sklearn.preprocessing', '5 \u03bcs', 'token = None')  # mark the same\n", reads=["~/Downloads", "~/.claude/projects"], by="Sam Sample")
        self.assertEqual(self.stops(), "")

    def test_gits_own_folder_never_goes(self):
        self.own.add_words(["Acme"])
        self.made()
        os.makedirs(f"{self.job}/a/.git")
        self.write(f"{self.job}/a/.git/config", "x\n")
        self.assertIn("git's own", self.stops())

    def test_a_folder_that_is_a_link_isnt_read(self):
        self.own.add_words(["Acme"])
        os.rmdir(self.job)
        hidden = f"{self.home}/notes/private"
        self.write(f"{hidden}/diary.txt", "hush\n")
        os.symlink(hidden, self.job)
        page = self.own.page(LABEL)
        self.assertEqual(page["files"], {})
        self.assertIn("is a link", page["stops"][0])

    def test_it_says_when_it_takes_the_place_of_a_job_there(self):
        self.own.add_words(["Acme"])
        self.made()
        self.assertFalse(self.own.page(LABEL)["instead"])
        self.made(name="Count")
        page = self.own.page(LABEL)
        self.assertTrue(page["instead"])
        self.publish("print(3)\n")  # somebody changed that one meanwhile
        with self.assertRaisesRegex(shared.Refused, "it changed, look again"):
            self.own.send(LABEL, "team", page["shown"])

    def test_a_repo_that_cant_be_read(self):
        self.own.add_words(["Acme"])
        self.made()
        shown = self.own.page(LABEL)["shown"]
        os.rename(self.repo, f"{self.repo}-gone")
        page = self.own.page(LABEL)
        self.assertEqual((page["shown"], page["stops"]), ("", []))
        self.assertTrue(page["away"])
        with self.assertRaisesRegex(shared.Refused, "nothing was sent"):
            self.own.send(LABEL, "team", shown)

    def test_the_words_never_make_this_look_like_the_owners_mac(self):
        """tools/at_home.py takes `private-words.txt` for a sign of the owner's Mac: made anywhere else, it would stop every session there."""
        self.own.add_words(["Acme"])
        self.assertIn("words-that-stay.txt", os.listdir(self.mac.data))
        self.assertNotIn("private-words.txt", os.listdir(self.mac.data))
        self.write(f"{self.mac.data}/private-words.txt", "Sample\n")
        self.assertEqual(own_job_mac.Own(self.mac).words_file, f"{self.mac.data}/private-words.txt")

    def test_in_a_clone_on_somebody_elses_mac_the_check_loads(self):
        copy = f"{self.top}/clone"
        for name in ("bin/global-inbox", "tools/check-private.py", "tools/at_home.py"):
            os.makedirs(os.path.dirname(f"{copy}/{name}"), exist_ok=True)
            with open(f"{ROOT}/{name}", encoding="utf-8") as f:
                self.write(f"{copy}/{name}", f.read().replace("pwd.getpwuid(os.getuid()).pw_dir", repr(self.home)))
        load = lambda: subprocess.run([sys.executable, f"{copy}/tools/check-private.py", "--help"], capture_output=True, text=True)
        self.assertEqual(load().returncode, 0, load().stderr)
        os.remove(f"{copy}/tools/at_home.py")
        self.assertIn("at_home.py is missing", load().stderr)

    def test_github(self):
        """Who sees it, the no-reply address and the pull request, all from `gh`. Nothing goes to GitHub here: the push is caught."""
        self.own.add_words(["Acme"])
        self.made()
        address = "https://github.example/made-up/team.git"
        self.assertEqual(self.own.who(address), "may be public")
        self.gh = {"repo view": "PRIVATE", "api user": "12+samsam", "pr create": "https://github.example/made-up/team/pull/7"}
        self.assertEqual(self.own.who(address), "only who was let in")
        self.assertEqual(self.own.repo("git@github.example:made-up/team.git"), ("github.example", "made-up/team"))
        self.assertIsNone(self.own.repo(f"file://{self.repo}"))
        base, pushed = self.mac.fetched("team")[1], []
        os.rename(f"{self.mac.data}/shared/team", f"{self.mac.data}/shared/hub")
        real = shared.git

        def git(folder, *args, **more):
            if args[0] != "push":
                return real(folder, *args, **more)
            pushed.append(args)
            return ""
        with mock.patch.object(self.mac, "places", lambda: {"hub": address}), mock.patch.object(shared, "fetch", lambda *_: base), mock.patch.object(shared, "git", git):
            page = self.own.page(LABEL)
            self.assertEqual(page["as"], "samsam · 12+samsam@users.noreply.github.example")
            said, link = self.own.send(LABEL, "hub", page["shown"])
        self.assertEqual(page["at"], "github.example/made-up/team")
        self.assertEqual(link, "https://github.example/made-up/team/pull/7")
        self.assertEqual(pushed[0][-2], address)
        commit = pushed[0][-1].split(":")[0]
        self.assertEqual(real(f"{self.mac.data}/shared/hub", "show", "-s", "--format=%ae %ce", commit), " ".join(["12+samsam@users.noreply.github.example"] * 2))
        self.assertEqual(self.asked_gh[-1][:4], ["pr", "create", "--repo", "github.example/made-up/team"])

    def test_the_copy(self):
        """The session gets the program and the names of the environment, in a folder of its own, and can't run anything."""
        opened = []
        self.own.copy(LABEL, "/launch", lambda *a: opened.append(a))
        folder = f"{self.mac.data}/share-own/{LABEL}"
        with open(f"{folder}/from/about.txt", encoding="utf-8") as f:
            about = f.read()
        self.assertIn("NOTES_AT", about)
        self.assertNotIn("hush-hush", about)
        self.assertEqual(sorted(os.listdir(f"{folder}/from")), ["1-weekly.py.txt", "about.txt"])
        with open(f"{folder}/from/1-weekly.py.txt", encoding="utf-8") as f:
            self.assertEqual(f.read(), "KEY = 'KEY-TAKEN-OUT'\n")  # Claude reads this
        self.assertEqual(opened[0][1], folder)
        self.assertIn("--tools=Read,Glob,Grep,Write,Edit", opened[0][2])
        with open(self.program, encoding="utf-8") as f:
            self.assertEqual(f.read(), f"KEY = '{KEY}'\n")

    def test_only_a_named_job_and_never_a_guarded_program(self):
        for label in ("other.job", "com.global-inbox.x", "../x"):
            with self.subTest(label), self.assertRaisesRegex(shared.Refused, "only a job of your own"):
                self.own.page(label)
        hidden = f"{self.home}/notes/private/x.py"
        self.write(hidden, "print(1)\n")
        with open(self.plist, "wb") as f:
            plistlib.dump({"ProgramArguments": ["/bin/sh", "-c", f"python3 {hidden}"]}, f)
        with self.assertRaisesRegex(shared.Refused, "no session may read"):
            self.own.original(LABEL)

    def test_an_ai_session_is_refused(self):
        for words in (["copy", LABEL], ["words", "--word", "x y"], ["send", LABEL, "--to", "team", "--shown", "x"]):
            with self.subTest(words), mock.patch.object(shared_mac, "only_you", side_effect=shared.Refused("yours only")) as asked:
                out = []
                shared_mac.main([*words, "--json"], self.mac, types.SimpleNamespace(write=out.append, flush=lambda: None))
                asked.assert_called_once()
                self.assertFalse(json.loads("".join(out))["ok"])

    def test_the_list_says_which_can_be_shared(self):
        rows = [{"id": f"mac-{LABEL}"}, {"id": "mac-other"}]
        self.assertEqual(self.mac.on_the_list(rows), {"shared": True})
        self.assertEqual([r.get("mine") for r in rows], [LABEL, None])


class Guard(unittest.TestCase):
    def test_the_public_guard_reads_the_shared_folder(self):
        """tests/test_private_check.py shows that it stops a word there; nothing in share/fine.txt may let `shared/` off."""
        self.assertTrue(os.path.isfile(f"{ROOT}/shared/README.md"))
        with open(f"{ROOT}/share/fine.txt", encoding="utf-8") as f:
            self.assertFalse([line for line in f if line.startswith("shared/")])


if __name__ == "__main__":
    unittest.main()
