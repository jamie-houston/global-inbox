"""`global-inbox` against a throwaway HOME and a made-up repo. Nothing real is linked or run."""
import fcntl, json, os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from paths import ROOT, made_up_settings
import at_home
import practice_lock

practice_lock.require()

TOOL = f"{ROOT}/bin/global-inbox"
# the end of a made-up test file: one test, so that it ran something
ONE = "\nimport unittest\nclass T(unittest.TestCase):\n    def test_it(self): pass\nunittest.main()\n"
FOLDERS = ("tasks", "email-review", "questions", "task-asks", "task-cards")


class Install(unittest.TestCase):
    ME, VAULT, REPO_AT = "jordy", "Documents/mynotes", "src/jordy-porters/global-inbox"  # the made-up owner's
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.addCleanup(subprocess.run, ["chmod", "-R", "u+w", self.home])
        self.repo = f"{self.home}/{self.REPO_AT}"
        for folder in FOLDERS:
            self.write(f"{self.repo}/screens/{folder}/main.js", "one\n")
        for name in ("task-session", "front-desk-hook", "session-start-hook", "front-desk", "cost-facts"):
            self.write(f"{self.repo}/bin/{name}", "one\n", 0o755)
        shutil.copy(TOOL, f"{self.repo}/bin/global-inbox")
        os.makedirs(f"{self.repo}/core")
        for name in ("settings.py", "jobs_kept.py"):
            shutil.copy(f"{ROOT}/core/{name}", f"{self.repo}/core/{name}")
        made_up_settings(self.home, repo=self.repo, me=self.ME, vault=f"~/{self.VAULT}", repos_folder=f"~/{os.path.dirname(self.REPO_AT)}")
        os.makedirs(vault := f"{self.home}/{self.VAULT}")  # `check` calls a vault that isn't there broken
        self.allow = f"{vault}/{os.path.dirname(at_home.INBOX)}/hermes/skills.allow"
        os.makedirs(f"{self.repo}/tools")
        for name in ("practice_lock.py", "shapes.py", "practice_hermes.py", "vault_labels.py", "one_run.py", "github_run.py", "rehearse.py", "at_home.py"):
            shutil.copy(f"{ROOT}/tools/{name}", f"{self.repo}/tools/{name}")
        if os.path.exists(f"{ROOT}/tools/at_home.json"):  # a clone's made-up values, which the made repo's loader reads too
            shutil.copy(f"{ROOT}/tools/at_home.json", f"{self.repo}/tools/at_home.json")
        self.git("init", "-q")
        self.commit("first")
        self.write(f"{self.home}/stand-ins/ssh", "#!/bin/sh\nexit 1\n", 0o755)  # never the real Hermes
        # number 0: links into the working folder, and deskbot a loose file
        self.bin, self.mods = f"{self.home}/.local/bin", f"{self.home}/.config/herdr-app/mods"
        self.write(f"{self.bin}/{at_home.DESK}", "one\n", 0o755)
        os.makedirs(self.mods)
        for path, to in ((f"{self.bin}/task-session", "bin/task-session"), (f"{self.mods}/tasks", "screens/tasks")):
            os.symlink(f"{self.repo}/{to}", path)

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       check=True, capture_output=True)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def change(self, text):
        for path in ("bin/task-session", "bin/front-desk", "screens/tasks/main.js"):
            self.write(f"{self.repo}/{path}", text, 0o644 if path.endswith(".js") else 0o755)

    def run_tool(self, *args, code=0, tool=None, **more):
        r = subprocess.run([sys.executable, tool or f"{self.repo}/bin/global-inbox", *args], capture_output=True, text=True,
                           env={"HOME": self.home, "PATH": f"{self.home}/stand-ins:{os.environ['PATH']}",
                                "TMPDIR": os.environ["TMPDIR"], practice_lock.MARK: "1", **more})
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def live(self):
        return [self.read(f"{self.bin}/task-session"), self.read(f"{self.bin}/{at_home.DESK}"), self.read(f"{self.mods}/tasks/main.js")]

    def test_check_with_a_difference_still_ends_ok_and_no_word_goes_to_hermes(self):
        """The nightly comparison is a note and a field of its own, never `broken`."""
        shutil.copytree(f"{ROOT}/core", f"{self.repo}/core", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        said = {"why": None, "lines": {"mac": 4, "hermes": 0}, "record": [{"id": "record:mac:2", "says": "line 2 of the mac's record is not the same"}],
                "page": [], "twice": [], "open": [{"n": 2, "as": ["0000"], "todo": None, "name": "a private card"}]}
        self.write(f"{self.repo}/bin/gi", f"#!/usr/bin/env python3\nprint({json.dumps(said)!r})\n", 0o755)
        self.write(f"{self.repo}/bin/task-session", '#!/bin/sh\necho \'{"items": [], "snoozed": []}\'\n', 0o755)
        self.commit("with the comparison")
        self.assertNotIn("nightly comparison", self.run_tool("install", "mac"))  # An install doesn't wait for it
        self.write(f"{self.home}/stand-ins/ssh", '#!/bin/sh\ncase "$*" in *mac-check*) cat > "$HOME/sent.json";; *) exit 1;; esac\n', 0o755)
        newest = f"{self.bin}/global-inbox"
        for args in (("check",), ("check", "--report")):
            out = self.run_tool(*args, tool=newest, GLOBAL_INBOX_SECOND_LOOK="0")
            self.assertIn("check: note: nightly comparison: line 2", out)
            self.assertIn("a private card is open and not in Overview", out)
            self.assertIn("check: ok.", out)
        sent = self.read(f"{self.home}/sent.json")
        self.assertNotIn("SECRET", sent)
        sent = json.loads(sent)
        self.assertEqual((sent["broken"], sent["compared"]["looks"]["record"]["state"], sent["compared"]["looks"]["page"]["state"]), ([], "differs", "same"))

    def test_the_four_timers_go_on_and_off_together(self):
        """`look` and `sync` run each minute, so they keep no log: one would grow while Hermes is away."""
        import plistlib
        self.write(f"{self.home}/stand-ins/launchctl", '#!/bin/sh\necho "$1 ${3##*/}" >> "$HOME/launchctl.log"\n', 0o755)
        folder = f"{self.home}/Library/LaunchAgents"
        self.assertIn("timer sync: on (every minute; a missed run goes on waking). Log: none", self.run_tool("timer", "on"))
        names = ["com.global-inbox.check.plist", "com.global-inbox.cost-facts.plist", "com.global-inbox.look.plist", "com.global-inbox.sync.plist"]
        self.assertEqual(sorted(os.listdir(folder)), names)
        with open(f"{folder}/com.global-inbox.sync.plist", "rb") as f:
            got = plistlib.load(f)
        self.assertEqual((got["ProgramArguments"], got["StartInterval"], got["StandardOutPath"], got["StandardErrorPath"], "StartCalendarInterval" in got),
                         ([f"{self.bin}/gi", "sync", "--only"], 60, "/dev/null", "/dev/null", False))
        self.assertEqual([l for l in self.read(f"{self.home}/launchctl.log").splitlines() if l.startswith("bootstrap")], [f"bootstrap {n}" for n in names])
        with open(f"{folder}/com.global-inbox.look.plist", "rb") as f:
            got = plistlib.load(f)
        self.assertEqual((got["ProgramArguments"], got["StartInterval"], got["StandardOutPath"]), ([f"{self.bin}/task-session", "look"], 60, "/dev/null"))
        with open(f"{folder}/com.global-inbox.cost-facts.plist", "rb") as f:
            self.assertEqual(plistlib.load(f)["ReviewNotes"], ["_hermes/logs/cost/????-??-??.md"])
        self.write(f"{folder}/com.global-inbox.lookups.plist", "")  # of `gi alone on`: `timer on` didn't make one, and `off` takes it too
        self.run_tool("timer", "off")
        self.assertEqual(os.listdir(folder), [])

    def test_timer_on_keeps_what_was_chosen_in_jobs(self):
        import plistlib
        shutil.copytree(f"{ROOT}/core", f"{self.repo}/core", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        self.write(f"{self.home}/stand-ins/launchctl", '#!/bin/sh\necho "$1 ${3:-$2}" >> "$HOME/launchctl.log"\n', 0o755)
        os.makedirs(f"{self.home}/.local/state/gi")
        self.write(f"{self.home}/.local/state/gi/jobs.json", json.dumps({"com.global-inbox.check": {"off": True},
                   "com.global-inbox.cost-facts": {"often": {"kind": "week", "day": 6, "hours": [9], "minute": 30}}}))
        said = self.run_tool("timer", "on")
        self.assertIn("timer check: off, as you set it in Jobs.", said)
        with open(f"{self.home}/Library/LaunchAgents/com.global-inbox.cost-facts.plist", "rb") as f:
            self.assertEqual(plistlib.load(f)["StartCalendarInterval"], {"Weekday": 6, "Hour": 9, "Minute": 30})
        asked = self.read(f"{self.home}/launchctl.log")
        self.assertIn(f"disable gui/{os.getuid()}/com.global-inbox.check", asked)
        self.assertNotIn("com.global-inbox.check.plist", "".join(l for l in asked.splitlines() if l.startswith("bootstrap")))
        self.write(f"{self.home}/stand-ins/ssh", '#!/bin/sh\ncat > "$HOME/sent.json"\n', 0o755)
        self.run_tool("check", "--off")
        self.assertEqual((json.loads(self.read(f"{self.home}/sent.json"))["off"], json.loads(self.read(f"{self.home}/sent.json"))["broken"]), (True, []))
        self.assertIn("in Jobs", self.run_tool("check", "--on", code=1))
        os.remove(f"{self.home}/.local/state/gi/jobs.json")
        self.assertIn("in Jobs", self.run_tool("check", "--off", code=1))  # only what was pressed there is passed on
        os.remove(f"{self.home}/launchctl.log")
        self.run_tool("timer", "on")
        self.assertIn(f"enable gui/{os.getuid()}/com.global-inbox.check", self.read(f"{self.home}/launchctl.log"))  # launchd may still have it as disabled

    def test_a_failing_test_is_named_at_the_end_with_what_it_said(self):
        """However much was printed before it, the last lines say which file and why."""
        noise = 'print("noise\\n" * 500, flush=True)\n'
        self.write(f"{self.repo}/tests/test_bad.py", noise + 'raise SystemExit("AssertionError: the kettle is cold")\n')
        self.commit("a bad test")
        out = self.run_tool("install", "mac", code=1).rstrip().splitlines()
        self.assertEqual(out[-1], "A test failed: tests/test_bad.py. Nothing live changed.")
        self.assertIn("AssertionError: the kettle is cold", "\n".join(out[-15:]))
        self.assertLess(len(out), 100)

    def test_an_install_takes_the_owners_values_along_and_stops_if_they_changed_unasked(self):
        given = {"vault": "notes", "me": "sam", "desk": "deskbot", "inbox": "areas/shed/shed inbox.md", "code_folder": "areas/code", "work_label": "office",
                 "folders": ["areas/code"], "older": "old/diaries"}
        values = f"{self.repo}/tools/at_home.json"  # beside the loader, so the made repo reads this and nothing of the owner's
        self.write(values, json.dumps(given))
        self.commit("with values")
        self.run_tool("install", "mac")
        versions = f"{self.home}/.local/share/global-inbox/versions"
        self.assertEqual(json.loads(self.read(f"{versions}/1/tools/at_home.json")), given)

        self.write(values, json.dumps(dict(given, vault="elsewhere", work_label="home")))
        self.commit("other values")
        out = self.run_tool("install", "mac", code=1)
        self.assertIn("differs from what mac-1 has in: work_label, vault.", out)
        self.assertFalse(os.path.exists(f"{versions}/2"))
        self.run_tool("install", "mac", "--new-values")
        self.assertEqual(json.loads(self.read(f"{versions}/2/tools/at_home.json"))["vault"], "elsewhere")

        self.write(values, json.dumps({k: v for k, v in given.items() if k != "older"}))
        self.commit("half")
        self.assertIn("lacks older", self.run_tool("install", "mac", code=1))
        self.assertFalse(os.path.exists(f"{versions}/3"))

        # A number from before the file had them in its code
        old = f"{versions}/2/tools"
        for folder, mode in ((old, 0o755), (f"{old}/at_home.py", 0o644), (f"{old}/at_home.json", 0o644)):
            os.chmod(folder, mode)
        os.remove(f"{old}/at_home.json")
        self.write(f"{old}/at_home.py", 'VAULT = "before"\nFOLDERS = ("areas/code",)\n')
        self.write(values, json.dumps(dict(given, vault="elsewhere")))
        self.commit("after an older number")
        self.assertIn("differs from what mac-2 has in: vault.", self.run_tool("install", "mac", code=1))

    def test_of_several_javascript_files_the_failing_one_is_named(self):
        """A stand-in for node (the tests of an install have none), printing as node 22 does: the failure first, another file's passes after."""
        said = ["not ok 1 - cold", "  ---", "  location: '/x/tests/test_a.mjs:3:1'", "  error: 'the kettle is cold'", "  ...",
                *[f"ok {i} - fine" for i in range(2, 100)], "# fail 1"]
        self.write(f"{self.home}/stand-ins/node", "#!/bin/sh\ncase \"$2\" in *test_b*) echo \"# tests 1\"; exit 0;; esac\ncat <<'END'\n" + "\n".join(said) + "\nEND\nexit 1\n", 0o755)
        for name in ("test_a.mjs", "test_b.mjs"):
            self.write(f"{self.repo}/tests/{name}", "// the stand-in reads none of it\n")
        self.commit("a bad one and a good one")
        out = self.run_tool("install", "mac", code=1).rstrip().splitlines()
        self.assertEqual(out[-1], "A test failed: tests/test_a.mjs. Nothing live changed.")
        self.assertIn("the kettle is cold", "\n".join(out[-10:]))

    def test_saving_changes_nothing_and_undo_goes_back_one_number_at_a_time(self):
        self.run_tool("install", "mac")
        self.change("two\n")
        self.assertEqual(self.live(), ["one\n"] * 3)
        self.commit("second")
        self.assertEqual(self.live(), ["one\n"] * 3)
        self.run_tool("install", "mac")
        self.assertEqual(self.live(), ["two\n"] * 3)
        self.assertFalse(os.access(f"{self.bin}/task-session", os.W_OK))
        self.assertIn("* 2 ", self.run_tool("versions"))
        self.run_tool("undo", "mac")
        self.assertEqual(self.live(), ["one\n"] * 3)
        self.assertIn("* 1 ", self.run_tool("versions"))
        self.run_tool("undo", "mac")
        self.assertEqual(os.readlink(f"{self.bin}/task-session"), f"{self.repo}/bin/task-session")
        self.assertFalse(os.path.islink(f"{self.mods}/tasks/main.js"))
        self.assertEqual(self.read(f"{self.mods}/tasks/main.js"), self.read(f"{self.repo}/screens/tasks/main.js"))
        self.assertFalse(os.path.islink(f"{self.bin}/{at_home.DESK}"))
        self.assertTrue(os.access(f"{self.bin}/{at_home.DESK}", os.X_OK))
        self.assertFalse(os.path.lexists(f"{self.mods}/questions"))
        self.assertTrue(os.path.islink(f"{self.bin}/global-inbox"))
        self.run_tool("undo", "mac", code=1)
        self.run_tool("install", "mac")  # the same commit keeps its number
        self.assertIn("* 2 ", self.run_tool("versions"))
        self.assertNotIn(" 3 ", self.run_tool("versions"))

    def test_a_screen_taken_out_of_the_repo_leaves_the_mac_and_undo_brings_it_back(self):
        screen = f"{self.mods}/your-side"
        self.write(f"{self.repo}/screens/your-side/main.js", "one\n")
        self.commit("with the screen")
        self.run_tool("install", "mac")
        self.write(f"{screen}/jsconfig.json", "{}\n")  # Herdr's own, written into every mod folder
        shutil.rmtree(f"{self.repo}/screens/your-side")
        self.commit("without it")
        out = self.run_tool("install", "mac")
        self.assertFalse(os.path.lexists(screen))
        self.assertIn("your-side", out)
        self.assertIn("check: ok.", out)
        self.run_tool("undo", "mac")
        self.assertEqual(self.read(f"{screen}/main.js"), "one\n")
        self.run_tool("install", "mac")
        self.assertFalse(os.path.lexists(screen))
        self.change("two\n")
        self.commit("a later one")
        self.run_tool("install", "mac")
        self.run_tool("undo", "mac")
        self.assertFalse(os.path.lexists(screen))

    def test_a_screen_taken_out_stays_if_the_folder_has_anything_that_is_not_ours(self):
        screen, theirs = f"{self.mods}/your-side", f"{self.home}/theirs"
        self.write(f"{theirs}/main.js", "theirs\n")
        self.write(f"{self.repo}/screens/your-side/main.js", "one\n")
        self.commit("with the screen")
        self.run_tool("install", "mac")
        shutil.rmtree(f"{self.repo}/screens/your-side")
        self.commit("without it")
        self.run_tool("install", "mac")

        def link(to, name):
            os.makedirs(screen, exist_ok=True)
            os.symlink(to, f"{screen}/{name}")
        for what, put, kept in (("a hidden file", lambda: self.write(f"{screen}/.git/config", "theirs\n"), ".git/config"),
                                ("a link to a file of theirs", lambda: link(f"{theirs}/main.js", "main.js"), "main.js"),
                                ("a link to a folder of theirs", lambda: link(theirs, "more"), "more"),
                                ("nothing of ours", lambda: os.makedirs(screen), "")):
            with self.subTest(what):
                put()
                out = self.run_tool("install", "mac")
                self.assertTrue(os.path.lexists(f"{screen}/{kept}"), out)
                self.assertIn("your-side stays", out)
                shutil.rmtree(screen)
        self.assertEqual(self.read(f"{theirs}/main.js"), "theirs\n")

    def test_an_install_that_broke_off_while_it_took_a_screen_away_is_finished_by_the_next(self):
        screen = f"{self.mods}/your-side"
        for name in ("lib.js", "main.js"):
            self.write(f"{self.repo}/screens/your-side/{name}", "one\n")
        self.commit("with the screen")
        self.run_tool("install", "mac")
        shutil.rmtree(f"{self.repo}/screens/your-side")
        self.commit("without it")
        self.run_tool("install", "mac")
        self.write(f"{screen}/main.js", "one\n")  # half of it is still there
        self.run_tool("install", "mac")
        self.assertFalse(os.path.lexists(screen))
        self.assertEqual([n for n in os.listdir(os.path.dirname(self.mods)) if n.startswith(".")], [])
        self.run_tool("undo", "mac")
        self.assertEqual([self.read(f"{screen}/{n}") for n in ("lib.js", "main.js")], ["one\n"] * 2)

    def test_undo_goes_back_across_the_tidy_to_a_number_with_the_old_folders_and_install_returns(self):
        old = {"bin/task-session": "task-session", "bin/front-desk": at_home.DESK, "bin/front-desk-hook": "front-desk-hook", "bin/cost-facts": "cost-facts",
               "bin/session-start-hook": "session-start-hook", "screens/tasks": "mod", "screens/email-review": "mod-email",
               "screens/questions": "mod-questions", "screens/task-asks": "mod-asks", "screens/task-cards": "mod-cards"}
        for new, was in old.items():
            self.git("mv", new, was)
        self.commit("as it was before the tidy")
        for path, to in ((f"{self.bin}/task-session", "task-session"), (f"{self.mods}/tasks", "mod")):
            os.remove(path)
            os.symlink(f"{self.repo}/{to}", path)
        self.run_tool("install", "mac")
        copies = f"{self.home}/.local/share/global-inbox/versions"
        self.assertEqual(os.readlink(f"{self.bin}/task-session"), f"{copies}/1/task-session")
        for new, was in old.items():
            self.git("mv", was, new)
        self.change("two\n")
        self.write(f"{self.repo}/bin/gi", "two\n", 0o755)
        self.commit("tidied")
        self.run_tool("install", "mac")
        self.assertEqual(self.live(), ["two\n"] * 3)
        self.assertEqual(os.readlink(f"{self.bin}/task-session"), f"{copies}/2/bin/task-session")
        self.assertIn("check: ok.", self.run_tool("undo", "mac"))
        self.assertEqual(self.live(), ["one\n"] * 3)
        self.assertEqual(os.readlink(f"{self.bin}/task-session"), f"{copies}/1/task-session")
        self.assertFalse(os.path.lexists(f"{self.bin}/gi"))
        self.assertEqual(os.readlink(f"{self.bin}/global-inbox"), f"{copies}/2/bin/global-inbox")
        self.run_tool("install", "mac")
        self.assertEqual(self.live(), ["two\n"] * 3)
        self.run_tool("undo", "mac")
        self.run_tool("undo", "mac")  # number 0's script named the old places in the working folder
        self.assertEqual(self.live(), ["two\n", "one\n", "two\n"])
        self.assertEqual(os.readlink(f"{self.bin}/task-session"), f"{self.repo}/bin/task-session")

    def test_a_mod_is_a_real_folder_of_file_copies_because_herdr_refuses_links(self):
        # Herdr refuses an import through a link leaving the mod folder, so each file is a real copy
        self.assertIn("changed. Herdr reloads", self.run_tool("install", "mac"))
        mod = f"{self.mods}/tasks"
        self.assertTrue(os.path.isdir(mod) and not os.path.islink(mod))
        self.assertFalse(os.path.islink(f"{mod}/main.js"))
        self.assertEqual(self.read(f"{mod}/main.js"), self.read(f"{self.home}/.local/share/global-inbox/versions/1/screens/tasks/main.js"))
        self.change("two\n")
        self.commit("second")
        self.assertIn("tasks changed", self.run_tool("install", "mac"))
        self.assertFalse(os.path.islink(f"{mod}/main.js"))
        self.assertEqual(self.read(f"{mod}/main.js"), self.read(f"{self.home}/.local/share/global-inbox/versions/2/screens/tasks/main.js"))
        self.assertIn("tasks changed", self.run_tool("undo", "mac"))
        self.assertFalse(os.path.islink(f"{mod}/main.js"))
        self.assertEqual(self.read(f"{mod}/main.js"), self.read(f"{self.home}/.local/share/global-inbox/versions/1/screens/tasks/main.js"))
        self.assertEqual([f for f in os.listdir(self.mods) if f.startswith(".")] + [f for f in os.listdir(mod) if f.startswith(".")], [])

    def test_skills_are_linked_by_number_and_undo_puts_the_old_links_back(self):
        skills = f"{self.home}/.claude/skills"
        os.makedirs(skills)
        os.symlink(f"{self.home}/old/project", f"{skills}/project")  # as before: into the old repo
        self.run_tool("install", "mac")  # A number with no skills in it leaves their links alone
        self.assertEqual(os.readlink(f"{skills}/project"), f"{self.home}/old/project")
        self.write(f"{self.repo}/skills/project/SKILL.md", "---\nname: project\n---\n")
        self.commit("skills")
        self.run_tool("install", "mac")
        self.assertEqual(self.read(f"{skills}/project/SKILL.md"), "---\nname: project\n---\n")
        self.assertFalse(os.path.lexists(f"{skills}/now"))  # not in this commit, so not linked
        self.run_tool("undo", "mac")
        self.assertEqual(os.readlink(f"{skills}/project"), f"{self.home}/old/project")
        self.run_tool("check")

    def test_gi_is_linked_when_a_number_has_it_and_undo_takes_it_out(self):
        self.run_tool("install", "mac")  # An older number, without it
        self.assertFalse(os.path.lexists(f"{self.bin}/gi"))
        for name in ("gi", "job", "items"):
            self.write(f"{self.repo}/bin/{name}", "one\n", 0o755)
        self.commit("gi")
        self.run_tool("install", "mac")
        self.assertEqual(self.read(f"{self.bin}/gi"), "one\n")
        self.run_tool("undo", "mac")
        self.assertEqual([n for n in ("gi", "job", "items") if os.path.lexists(f"{self.bin}/{n}")], [])
        self.run_tool("check")
        self.run_tool("install", "mac")
        self.assertEqual((self.read(f"{self.bin}/job"), self.read(f"{self.bin}/items")), ("one\n", "one\n"))

    def test_a_mod_a_number_adds_is_taken_out_by_undo_and_comes_back_with_the_next_install(self):
        self.run_tool("install", "mac")  # An older number, without it
        self.write(f"{self.repo}/screens/task-list/main.js", "one\n")
        self.write(f"{self.repo}/screens/task-list/mod.json", "{}\n")
        self.commit("task-list")
        self.run_tool("install", "mac")
        mod = f"{self.mods}/task-list"
        self.write(f"{mod}/gpui-kit.d.ts", "herdr's own\n")  # Herdr writes this into every mod folder it sees
        self.assertEqual(self.read(f"{mod}/main.js"), "one\n")
        self.run_tool("undo", "mac")
        self.assertFalse(os.path.lexists(mod))
        self.run_tool("check")
        self.run_tool("install", "mac")
        self.assertEqual(self.read(f"{mod}/main.js"), "one\n")

    def two_numbers(self):
        self.run_tool("install", "mac")
        self.change("two\n")
        self.commit("second")
        self.run_tool("install", "mac")

    def new_start(self):
        """The repo again with one commit and no tags, so none of the commits the numbers came from."""
        subprocess.run(["rm", "-rf", "--", f"{self.repo}/.git"], check=True)
        self.git("init", "-q")
        self.commit("a new start")

    def spoil(self, n):
        path = f"{self.home}/.local/share/global-inbox/versions/{n}/screens/tasks/main.js"
        os.chmod(path, 0o644)
        self.write(path, "edited by hand\n")

    def test_in_a_new_repo_of_one_commit_check_undo_and_install_work(self):
        self.two_numbers()
        self.new_start()
        said = self.run_tool("check")
        self.assertIn("check: ok.", said)
        self.assertIn("mac-2 came from a commit the repo doesn't have", said)
        self.assertIn("check: ok.", self.run_tool("undo", "mac"))
        self.assertEqual(self.live(), ["one\n"] * 3)
        listed = self.run_tool("versions")
        self.assertRegex(listed, r"\* 1  [0-9a-f]{7}.* first")
        self.assertRegex(listed, r"  2  [0-9a-f]{7}.* second")
        self.run_tool("install", "mac")
        self.assertEqual(self.live(), ["two\n"] * 3)
        self.assertIn("* 3 ", self.run_tool("versions"))  # a number is never given twice
        self.assertIn("check: ok.", self.run_tool("check"))

    def test_in_a_new_repo_a_number_whose_folder_is_broken_is_still_called_broken(self):
        self.two_numbers()
        self.new_start()
        self.spoil(2)
        said = self.run_tool("check", code=1)
        self.assertRegex(said, r"screens/tasks/main.js is missing or differs from the commit [0-9a-f]{7} it was installed from")

    def test_a_number_from_before_the_records_gets_one_from_its_tag_and_never_from_its_folder(self):
        self.two_numbers()
        for n in (1, 2):
            os.remove(f"{self.home}/.local/share/global-inbox/versions/{n}/.saved/commit.json")
        self.spoil(1)
        self.change("three\n")
        self.commit("third")
        self.run_tool("install", "mac")
        self.new_start()
        self.run_tool("undo", "mac")
        self.run_tool("undo", "mac", code=1)  # 1 is live again, and broken
        self.assertIn("screens/tasks/main.js is missing or differs", self.run_tool("check", code=1))

    def test_a_number_with_neither_a_tag_nor_a_record_is_called_broken(self):
        self.two_numbers()
        os.remove(f"{self.home}/.local/share/global-inbox/versions/2/.saved/commit.json")
        self.new_start()
        self.assertIn("no tag mac-2 and no record of its files", self.run_tool("check", code=1))

    def test_half_a_record_is_none(self):
        self.two_numbers()
        self.new_start()
        record = f"{self.home}/.local/share/global-inbox/versions/2/.saved/commit.json"
        with open(record) as f:
            whole = json.load(f)
        for half in ({**whole, "files": {}}, {"commit": whole["commit"]}, {**whole, "files": ["a"]}, {**whole, "commit": None}, [], "x", {}):
            with self.subTest(half=str(half)[:60]):
                self.write(record, json.dumps(half))
                self.assertIn("no tag mac-2 and no record of its files", self.run_tool("check", code=1))
        self.write(record, json.dumps(whole)[:-40])
        self.assertIn("no tag mac-2 and no record of its files", self.run_tool("check", code=1))

    def test_check_says_ok_looks_at_files_and_links_and_names_the_undo(self):
        self.run_tool("install", "mac")
        said = self.run_tool("check")
        self.assertIn("check: ok.", said)
        self.assertIn("couldn't look at `task-session board`", said)  # no Hermes here: not "broken"
        self.assertNotIn("BROKEN", said)
        copy = f"{self.home}/.local/share/global-inbox/versions/1"
        os.chmod(f"{copy}/screens/tasks", 0o755)
        os.chmod(f"{copy}/screens/tasks/main.js", 0o644)
        self.write(f"{copy}/screens/tasks/main.js", "edited by hand\n")
        said = self.run_tool("check", code=1)
        self.assertIn("BROKEN", said)
        self.assertIn("screens/tasks/main.js is missing or differs from the commit tagged mac-1", said)
        self.assertIn("global-inbox undo mac", said)
        self.assertEqual(self.read(f"{copy}/screens/tasks/main.js"), "edited by hand\n")  # it only looks
        self.write(f"{copy}/screens/tasks/main.js", "one\n")
        os.symlink(f"{self.repo}/screens/tasks/main.js", f"{self.mods}/tasks/main.js.new")
        os.replace(f"{self.mods}/tasks/main.js.new", f"{self.mods}/tasks/main.js")
        self.assertIn("tasks doesn't hold the files of", self.run_tool("check", code=1))

    def test_check_says_when_the_private_check_is_off(self):
        self.write(f"{self.repo}/.githooks/pre-commit", "#!/bin/sh\n", 0o755)
        self.commit("hooks")
        self.run_tool("install", "mac")
        self.assertIn("private check at commit and push is off", self.run_tool("check"))
        self.git("config", "core.hooksPath", f"{self.repo}/.githooks")
        self.assertNotIn("private check", self.run_tool("check"))

    def test_check_names_a_shape_that_no_longer_fits_and_the_undo(self):
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.write(f"{self.repo}/bin/task-session", "#!/bin/sh\ncat shapes/task-session-$1.json\n", 0o755)
        self.commit("a task-session that answers with the saved examples")
        self.run_tool("install", "mac")
        self.assertIn("check: ok.", self.run_tool("check"))
        self.write(f"{self.repo}/bin/task-session", "#!/bin/sh\nsed s/priority/prio/ shapes/task-session-$1.json\n", 0o755)
        self.commit("one field renamed")
        said = self.run_tool("install", "mac", code=1)
        self.assertIn("shape task-session-board", said)
        self.assertIn("columns.todo[0].priority: missing", said)
        self.assertIn("columns.todo[0].prio: not in the shape", said)
        self.assertIn("global-inbox undo mac", said)
        self.run_tool("undo", "mac")
        self.assertIn("check: ok.", self.run_tool("check"))

    def test_a_mac_installed_before_hermes_finds_nothing_broken(self):
        """A field Hermes will only have after its own install is no reason to refuse this one."""
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.write(f"{self.repo}/bin/task-session", "#!/usr/bin/env python3\nimport json, sys\nd = json.load(open(f'shapes/task-session-{sys.argv[1]}.json'))\n"
                                                    "if sys.argv[1] == 'board':\n    del d['areas']\nprint(json.dumps(d))\n", 0o755)
        self.commit("the new Mac, with an older Hermes")
        self.assertNotIn("BROKEN", self.run_tool("install", "mac"))
        self.assertIn("check: ok.", self.run_tool("check"))

    def test_check_uses_the_shapes_of_the_number_that_is_live(self):
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.write(f"{self.repo}/bin/task-session", "#!/bin/sh\ncat \"$(dirname \"$0\")/../shapes/task-session-$1.json\"\n", 0o755)
        self.commit("before the new field")
        self.run_tool("install", "mac")
        for name in ("board", "questions", "projects", "cards", "topics"):
            path = f"{self.repo}/shapes/task-session-{name}.json"
            saved = json.loads(self.read(path))
            (saved if isinstance(saved, dict) else saved[0])["brand_new"] = "x"
            self.write(path, json.dumps(saved))
        self.commit("task-session gains a field, and its shape with it")
        installed = f"{self.bin}/global-inbox"  # the copy that installs is the number before: it doesn't know the field
        self.assertIn("check: ok.", self.run_tool("install", "mac", tool=installed))
        self.assertIn("check: ok.", self.run_tool("undo", "mac", tool=installed))  # and the newer copy checks the older number

    def test_check_reads_todays_state_with_the_live_numbers_shape(self):
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.commit("shapes")
        self.run_tool("install", "mac")
        state = f"{self.home}/.local/state/task-session/state.json"
        self.write(state, json.dumps({"main": None, "in_main": [], "later": {"a": "2030-01-02"}, "answers": {"b": ["Q: x\nA: y"]}}))
        self.assertIn("check: ok.", self.run_tool("check"))
        self.write(state, json.dumps({"main": None, "in_main": [], "later": {"a": 5}, "answers": {}}))
        said = self.run_tool("check", code=1)
        self.assertIn("mac-1 can't read today's", said)
        self.assertIn("global-inbox undo mac", said)

    def test_check_names_a_skill_that_is_not_in_the_allow_list(self):
        skills = f"{self.home}/.claude/skills"
        self.write(f"{skills}/keeper/SKILL.md", "x\n")
        self.write(f"{skills}/.trash/old/SKILL.md", "x\n")  # dot-folders aren't in use
        self.write(f"{skills}/synced/bucket/docx/SKILL.md", "x\n")
        self.write(f"{skills}/synced/bucket/manifest.json", "{}\n")
        self.write(f"{skills}/synced/bucket/.staging/x/SKILL.md", "x\n")  # A sync in progress
        self.write(self.allow, "# note\n[mac]\nkeeper # writes the vault\nsynced/docx\n[hermes]\nweb/pdf\n")
        self.run_tool("install", "mac")
        self.assertIn("check: ok.", self.run_tool("check"))
        self.write(f"{skills}/surprise/SKILL.md", "x\n")
        self.write(f"{skills}/synced/bucket/morning/SKILL.md", "x\n")
        said = self.run_tool("check", code=1)
        self.assertIn("skill surprise on the Mac (~/.claude/skills) is not in", said)
        self.assertIn("skill synced/morning on the Mac", said)
        self.assertNotIn("skill keeper", said)
        self.assertNotIn(".trash", said)
        self.write(f"{self.home}/stand-ins/ssh", "#!/bin/sh\nprintf '[hermes]\\nweb/pdf\\ngame-picker\\n[hermes-claude]\\nnow\\n'\n", 0o755)
        said = self.run_tool("check", code=1)
        self.assertIn("skill game-picker on Hermes (~/.hermes/skills) is not in", said)
        self.assertIn("skill now on Hermes (~/.claude/skills) is not in", said)
        self.assertNotIn("web/pdf", said)

    def test_check_wants_every_project_note_to_have_a_slug_label_that_is_its_own(self):
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.commit("shapes")
        self.run_tool("install", "mac")
        areas = f"{self.home}/Documents/mynotes/areas"
        def note(path, label, kind="project"):
            self.write(f"{areas}/{path}", f"---\ntype: {kind}\narea: work\ntodoist-label: {label}\n---\n# x\n")
        note("work/Alpha.md", "alpha")
        note("work/code/beta/beta.md", '"beta-2"')
        self.write(f"{areas}/work/code/beta/stories/README.md", "x\n")
        note("work/Reference.md", "Not A Slug", "resource")  # not a project: not looked at
        self.assertIn("check: ok.", self.run_tool("check"))
        note("work/Gamma.md", "#Work")
        note("work/Delta.md", "alpha")
        note("work/Epsilon.md", "work")
        self.write(f"{areas}/work/code/orphan/stories/README.md", "x\n")
        said = self.run_tool("check", code=1)
        self.assertIn("Gamma.md has label '#Work', which is not a slug", said)
        self.assertIn("both have label 'alpha'", said)
        self.assertIn("Epsilon.md has label 'work', which is an area's name", said)
        self.assertIn("work/code/orphan has stories/ but no project note", said)
        self.assertNotIn("Reference.md", said)

    def test_check_compares_the_label_names_with_the_account_read_only(self):
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.commit("shapes")
        self.run_tool("install", "mac")
        with open(f"{self.repo}/shapes/label-names.json") as f:
            names = sorted(json.load(f))
        ask = f"{self.home}/asked"
        self.write(f"{self.home}/stand-ins/ssh", f"#!/bin/sh\necho \"$@\" >> {ask}\nprintf '%s\\n' '{json.dumps({'op': 'labels', 'labels': names})}'\n", 0o755)
        said = self.run_tool("check")
        self.assertIn("check: ok.", said)
        self.assertNotIn("label names not compared", said)
        self.assertIn("todoist-ops.py labels", self.read(ask))  # the read-only command, nothing else
        self.assertNotIn("create", self.read(ask))
        self.write(f"{self.home}/stand-ins/ssh", f"#!/bin/sh\nprintf '%s\\n' '{json.dumps({'op': 'labels', 'labels': names[1:]})}'\n", 0o755)
        said = self.run_tool("check")  # A note, not a break: Todoist makes a label when a task first gets it
        self.assertIn(f"1 label(s) the scripts use (shapes/label-names.json) aren't in the Todoist account right now", said)
        self.assertIn(names[0], said)
        self.assertNotIn("BROKEN", said)
        self.write(f"{self.home}/stand-ins/ssh", "#!/bin/sh\necho '{\"op\": \"labels\", \"error\": \"no token\"}'\n", 0o755)
        said = self.run_tool("check")  # An answer that isn't the list: couldn't look, not broken
        self.assertIn("couldn't read Todoist's labels", said)

    def test_check_report_leaves_the_result_on_hermes_and_says_so_when_it_cannot(self):
        self.run_tool("install", "mac")
        said = self.run_tool("check", "--report")
        self.assertIn("couldn't report to Hermes", said)  # no Hermes here: a line, not a failure
        self.write(f"{self.home}/stand-ins/ssh", f"#!/bin/sh\necho \"$@\" > {self.home}/asked\ncat > {self.home}/sent\n", 0o755)
        self.run_tool("check", "--report")
        self.assertIn("mac-check.json", self.read(f"{self.home}/asked"))
        sent = json.loads(self.read(f"{self.home}/sent"))
        self.assertEqual((sent["n"], sent["broken"]), (1, []))
        copy = f"{self.home}/.local/share/global-inbox/versions/1"
        os.chmod(f"{copy}/screens/tasks", 0o755)
        os.chmod(f"{copy}/screens/tasks/main.js", 0o644)
        self.write(f"{copy}/screens/tasks/main.js", "edited by hand\n")
        self.run_tool("check", "--report", code=1)
        self.assertIn("screens/tasks/main.js", json.loads(self.read(f"{self.home}/sent"))["broken"][0])

    def blocked_vault(self):
        """The vault as launchd sees it: there, but listing it is refused. Hermes (the ssh stand-in) has its own copy and keeps what it's sent."""
        areas = f"{self.home}/Documents/mynotes/areas"
        os.makedirs(areas)
        os.chmod(areas, 0)
        self.addCleanup(os.chmod, areas, 0o755)
        far = f"{self.home}/far"
        self.write(f"{far}/vault/areas/work/Alpha.md", "---\ntype: project\narea: work\ntodoist-label: alpha\n---\n")
        self.write(f"{self.home}/stand-ins/ssh", "#!/bin/sh\ncase \"$2\" in\n"
                   f"'python3 - vault') cd {far} && exec {sys.executable} - vault;;\n*mac-check.json*) cat > {self.home}/sent;;\n*) exit 1;;\nesac\n", 0o755)
        return far

    def test_the_nightly_check_compares_the_skills_with_hermes_copy_of_the_list(self):
        """The list is in the vault, which macOS keeps the nightly job out of: without this it would never compare them again."""
        self.run_tool("install", "mac")
        far = self.blocked_vault()
        with open(f"{self.home}/stand-ins/ssh") as f:
            stand_in = f.read()
        self.write(f"{self.home}/stand-ins/ssh", stand_in.replace("case \"$2\" in\n", f"case \"$2\" in\n'cat vault/'*skills.allow) cd {far} && exec sh -c \"$2\";;\n"), 0o755)
        self.write(f"{far}/vault/{self.allow.split('/mynotes/')[1]}", "[mac]\nkeeper\n")
        self.write(f"{self.home}/.claude/skills/keeper/SKILL.md", "x\n")
        self.run_tool("check", "--report")
        self.write(f"{self.home}/.claude/skills/surprise/SKILL.md", "x\n")
        self.assertIn("skill surprise on the Mac", self.run_tool("check", "--report", code=1))

    def test_a_blocked_vault_is_looked_at_on_hermes_and_the_check_finishes(self):
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.commit("shapes")
        self.run_tool("install", "mac")
        far = self.blocked_vault()
        said = self.run_tool("check", "--report")
        self.assertIn("project labels checked on Hermes's copy", said)
        self.assertIn("couldn't look at `task-session projects`", said)
        self.assertEqual(json.loads(self.read(f"{self.home}/sent"))["broken"], [])
        self.write(f"{far}/vault/areas/work/Gamma.md", "---\ntype: project\ntodoist-label: Not A Slug\n---\n")
        self.run_tool("check", "--report", code=1)  # A real look: what is wrong in that copy is found
        self.assertIn("areas/work/Gamma.md has label 'Not A Slug'", json.loads(self.read(f"{self.home}/sent"))["broken"][0])
        self.write(f"{self.home}/stand-ins/ssh", "#!/bin/sh\nexit 1\n", 0o755)
        said = self.run_tool("check")  # neither copy can be read: said, not broken
        self.assertIn("couldn't look at the project labels", said)

    def test_a_crash_of_the_check_is_reported_as_broken(self):
        self.run_tool("install", "mac")
        self.write(f"{self.home}/stand-ins/ssh", f"#!/bin/sh\ncat > {self.home}/sent\n", 0o755)
        skills = f"{self.home}/.claude/skills"  # A folder the check lists without a guard
        os.makedirs(skills, exist_ok=True)
        os.chmod(skills, 0)
        self.addCleanup(os.chmod, skills, 0o755)
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.write(self.allow, "[mac]\n")  # so the skills are compared
        self.commit("shapes")
        self.run_tool("install", "mac", code=1)
        said = self.run_tool("check", "--report", code=1)
        self.assertIn("Traceback", said)
        self.assertNotIn("check: ok.", said)
        self.assertIn("the check itself crashed, so it did not finish: PermissionError", json.loads(self.read(f"{self.home}/sent"))["broken"][-1])

    def test_the_saved_script_restores_without_the_tool(self):
        self.run_tool("install", "mac")
        subprocess.run(["sh", f"{self.home}/.local/share/global-inbox/versions/0/restore.sh"], check=True)
        self.assertFalse(os.path.islink(f"{self.mods}/tasks/main.js"))
        self.assertEqual(self.read(f"{self.mods}/tasks/main.js"), self.read(f"{self.repo}/screens/tasks/main.js"))
        self.assertFalse(os.path.islink(f"{self.bin}/{at_home.DESK}"))
        self.assertIn("* 0 ", self.run_tool("versions"))

    def untouched(self):
        self.assertEqual(os.readlink(f"{self.bin}/task-session"), f"{self.repo}/bin/task-session")
        self.assertFalse(os.path.islink(f"{self.bin}/{at_home.DESK}"))
        self.assertFalse(os.path.lexists(f"{self.bin}/global-inbox"))
        self.assertNotIn(" 1 ", self.run_tool("versions"))

    def test_a_panel_the_live_installer_never_heard_of_comes_in_with_the_same_install(self):
        """Batch item 20: the number that is live has the list of panels, and left a new one out while it said ok."""
        self.run_tool("install", "mac")
        live = f"{self.bin}/global-inbox"
        tool = self.read(f"{self.repo}/bin/global-inbox")
        self.assertEqual(tool.count('"view-details")}}'), 1)
        self.write(f"{self.repo}/bin/global-inbox", tool.replace('"view-details")}}', '"view-details", "made-up-panel")}}').replace('"screens/view-details")', '"screens/view-details", "screens/made-up-panel")'), 0o755)
        self.write(f"{self.repo}/screens/made-up-panel/main.js", "one\n")
        self.assertIn("uncommitted", self.run_tool("install", "mac", tool=live, code=1))
        self.assertFalse(os.path.exists(f"{self.mods}/made-up-panel"))
        self.commit("a new panel")
        self.assertIn("check: ok.", self.run_tool("install", "mac", tool=live))
        self.assertEqual(self.read(f"{self.mods}/made-up-panel/main.js"), "one\n")
        self.assertIn("check: ok.", self.run_tool("check", tool=live))
        self.run_tool("undo", "mac", tool=live)
        self.assertFalse(os.path.exists(f"{self.mods}/made-up-panel"))

    def test_a_commit_whose_installer_is_broken_stops_only_itself(self):
        """The live number hands over to it, so it must not lock the next install or the undo out."""
        self.run_tool("install", "mac")
        live, good = f"{self.bin}/global-inbox", self.read(f"{self.repo}/bin/global-inbox")
        self.change("two\n")
        self.write(f"{self.repo}/bin/global-inbox", "def (\n", 0o755)
        self.commit("a broken installer")
        self.assertIn("SyntaxError", self.run_tool("install", "mac", tool=live, code=1))
        self.assertEqual(self.live(), ["one\n"] * 3)
        self.assertIn("check: ok.", self.run_tool("check", tool=live))
        self.write(f"{self.repo}/bin/global-inbox", good, 0o755)
        self.commit("mended")
        self.assertIn("mac-2 is live", self.run_tool("install", "mac", tool=live))
        self.assertIn("1 is live again (was 2)", self.run_tool("undo", "mac", tool=live))
        self.assertIn("mac-2 is live", self.run_tool("install", "mac", tool=live))

    def test_what_is_committed_while_an_install_waits_goes_live_by_its_own_installer(self):
        self.run_tool("install", "mac")
        folder, out = f"{self.home}/.local/state/global-inbox", f"{self.home}/out"
        with open(f"{folder}/test-turn", "a") as turn, open(out, "w") as f:
            fcntl.flock(turn, fcntl.LOCK_EX)
            p = subprocess.Popen([sys.executable, f"{self.bin}/global-inbox", "install", "mac"], stdout=f, stderr=f,
                                 env={"HOME": self.home, "PATH": f"{self.home}/stand-ins:{os.environ['PATH']}", "TMPDIR": os.environ["TMPDIR"], practice_lock.MARK: "1"})
            while "waiting:" not in self.read(out):
                self.assertIsNone(p.poll(), self.read(out))
                time.sleep(0.05)
            tool = self.read(f"{self.repo}/bin/global-inbox")
            self.write(f"{self.repo}/bin/global-inbox", tool.replace('"view-details")}}', '"view-details", "made-up-panel")}}'), 0o755)
            self.write(f"{self.repo}/screens/made-up-panel/main.js", "one\n")
            self.commit("a new panel")
        self.assertEqual(p.wait(), 0, self.read(out))
        self.assertIn("a commit came in while this waited", self.read(out))
        self.assertEqual(self.read(f"{self.mods}/made-up-panel/main.js"), "one\n")

    def test_both_in_one_command_stop_at_the_first_refusal_and_the_last_line_says_so(self):
        """Batch item 23: in a script that went on after a refusal, OK stood under it."""
        self.write(f"{self.repo}/tests/test_bad.py", "raise SystemExit('broken')\n")
        self.commit("bad")
        out = self.run_tool("install", "mac", "hermes", code=1)
        self.assertEqual(out.rstrip().splitlines()[-1], "global-inbox: STOPPED at `install mac` (above: why, and if it went live). Not started: `install hermes`.")
        self.assertEqual(out.count("A test failed"), 1)
        self.untouched()
        os.remove(f"{self.repo}/tests/test_bad.py")
        self.commit("good")
        out = self.run_tool("install", "mac", "hermes", code=1)  # there is no vault in git here, so the second refuses
        self.assertIn("mac-1 is live", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "global-inbox: STOPPED at `install hermes` (above: why, and if it went live). Done before it: `install mac`.")
        for wrong in (("mac", "mac"), ("mac", "nothing"), ("hermes", "mac", "mac")):
            self.run_tool("install", *wrong, code=2)

    def test_uncommitted_changes_stop_it(self):
        self.change("two\n")
        self.assertIn("uncommitted", self.run_tool("install", "mac", code=1))
        self.untouched()

    def test_behind_a_fence_that_hides_the_owners_values_only_test_goes_on_with_made_up_ones(self):
        """`gi` runs this repo's tests behind such a fence (a file that may not be read stands for it here: locks don't nest)."""
        hidden, beside = f"{self.home}/hidden/at-home.json", f"{self.repo}/tools/at_home.json"
        with open(f"{ROOT}/tools/at_home.py", encoding="utf-8") as f:
            code, found = re.subn(r"(?m)^OUTSIDE = .*$", lambda _: f"OUTSIDE = {hidden!r}", f.read())
        self.assertEqual(found, 1)
        self.write(f"{self.repo}/tools/at_home.py", code)
        self.write(hidden, "{}", 0)
        if os.path.exists(beside):
            os.remove(beside)
        self.write(f"{self.repo}/tests/test_says.py", "import sys, unittest\nsys.path.insert(0, 'tools')\nimport at_home\n\n\n"
                   "class Says(unittest.TestCase):\n    def test_whose(self):\n        self.assertEqual(at_home.ME, 'robin')\n\n\nunittest.main()\n")

        def run(*args, code):
            r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", *args], cwd=self.repo, capture_output=True, text=True,
                               env={"HOME": self.home, "PATH": os.environ["PATH"], "TMPDIR": os.environ["TMPDIR"], practice_lock.MARK: "1"})
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
            return r.stdout + r.stderr

        for command in (("versions",), ("install", "mac"), ("test", "--tell")):  # anything else still stops, and writes nothing
            self.assertIn("(PermissionError)", run(*command, code=1))
        self.assertFalse(os.path.exists(beside))
        os.chmod(hidden, 0o644)  # there to be read and wrong: that stops `test` too
        self.assertIn("lacks me", run("test", code=1))
        self.assertFalse(os.path.exists(beside))
        os.chmod(hidden, 0)
        self.assertIn("All tests passed.", run("test", code=0))

    def test_tests_get_a_throwaway_home_and_stand_ins(self):
        self.write(f"{self.repo}/tests/test_env.py",
                   "import os, shutil\nh = os.environ['HOME']\n"
                   f"assert h != {self.home!r}\n"
                   "assert all(shutil.which(n).startswith(h) for n in ('hc', 'deskbot', 'ssh'))\n".replace('deskbot', at_home.DESK) + ONE)
        self.commit("env")
        self.run_tool("install", "mac")

    def test_the_copy_holds_the_commit_and_nothing_a_test_left(self):
        self.write(f"{self.repo}/tests/test_litter.py", "open('litter', 'w').close()\n" + ONE)
        self.commit("litter")
        self.run_tool("install", "mac")
        self.assertFalse(os.path.exists(f"{self.home}/.local/share/global-inbox/versions/1/litter"))

    def test_a_loose_deskbot_that_differs_is_never_overwritten(self):
        self.write(f"{self.bin}/{at_home.DESK}", "edited\n", 0o755)
        self.run_tool("install", "mac", code=1)
        self.assertEqual(self.read(f"{self.bin}/{at_home.DESK}"), "edited\n")


if __name__ == "__main__":
    unittest.main()
