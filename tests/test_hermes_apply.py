"""`global-inbox install hermes` end to end, offline: `ssh` is a stand-in that runs in a folder playing Hermes."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from paths import made_up_settings, ROOT
import practice_lock

practice_lock.require()
import at_home

HERE = ROOT
RULES = f"{os.path.dirname(at_home.INBOX)}/hermes"  # the vault half: rules, prompts, skills
RULE = ".hermes/scripts/r.md"
SCRIPT, OTHER, NEW = ".hermes/scripts/a.py", ".hermes/scripts/b.sh", ".hermes/alerts/modules/c.py"


class Hermes(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root = os.path.realpath(d.name)
        self.addCleanup(subprocess.run, ["chmod", "-R", "u+w", root])
        self.mac, self.server = f"{root}/mac", f"{root}/server"
        self.vault = f"{self.mac}/Documents/mynotes"
        made_up_settings(self.mac, repo=f"{self.mac}/src/jordy-porters/global-inbox")
        self.repo = f"{self.mac}/src/jordy-porters/global-inbox"
        self.source = f"{self.repo}/hermes"
        self.rules = f"{self.vault}/{RULES}"
        self.write(f"{root}/bin/ssh", f'#!/bin/sh\nshift\ncd {self.server} && HOME={self.server} exec sh -c "$1"\n', 0o755)
        self.write(f"{root}/bin/systemctl", f'#!/bin/sh\necho "$*" >> {root}/systemctl.log\n', 0o755)
        self.env = {"HOME": self.mac, "PATH": f"{root}/bin:{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1",
                    "TMPDIR": os.environ["TMPDIR"], practice_lock.MARK: "1"}
        self.log = f"{root}/systemctl.log"
        os.makedirs(self.server)
        self.write(f"{self.server}/{SCRIPT}", "one\n", 0o755)
        self.write(f"{self.server}/{OTHER}", "same\n", 0o644)
        self.write(f"{self.server}/.hermes/state/s.json", "{}")
        os.makedirs(self.source)
        os.makedirs(self.rules)
        subprocess.run(["git", "-C", self.repo, "init", "-q"], check=True)
        subprocess.run(["git", "-C", self.vault, "init", "-q"], check=True)
        self.write(f"{self.rules}/r.md", "rule one\n")
        self.home_targets()
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("b", "b.sh", OTHER, "644"))
        self.write(f"{self.source}/a.py", "one\n")
        self.write(f"{self.source}/b.sh", "same\n")
        self.commit("first")
        self.commit("first rules", self.vault)

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def read(self, path):
        with open(f"{self.server}/{path}") as f:
            return f.read()

    def list_targets(self, *rows):
        lines = "".join(f"{n}:{f}:/home/hermes/{p}:{m}\n" for n, f, p, m in rows + (("r", "r.md", RULE, "644"),))
        self.write(f"{self.source}/targets", f"# the list\n{lines}")

    def home_targets(self, *rows):
        """The vault's half of the list: what is about money and the house."""
        self.write(f"{self.rules}/targets.home", "# mine\n" + "".join(f"{n}:{f}:/home/hermes/{p}:{m}\n" for n, f, p, m in rows))

    def commit(self, message, repo=None):
        for args in (["add", "-A"], ["commit", "-qm", message]):
            subprocess.run(["git", "-C", repo or self.repo, "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True)

    def second(self):
        """Change one file and add a new one."""
        self.write(f"{self.source}/a.py", "two\n")
        self.write(f"{self.source}/c.py", "new\n")
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("b", "b.sh", OTHER, "644"), ("c", "c.py", NEW, "644"))
        self.commit("second")

    def run_tool(self, *args, code=0):
        r = subprocess.run([sys.executable, f"{HERE}/bin/global-inbox", *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_install_and_undo(self):
        self.run_tool("install", "hermes")
        self.second()
        self.run_tool("install", "hermes")
        self.assertEqual([self.read(SCRIPT), self.read(OTHER), self.read(NEW)], ["two\n", "same\n", "new\n"])
        self.assertTrue(os.access(f"{self.server}/{SCRIPT}", os.X_OK))
        self.assertEqual(self.read(".hermes/releases/2/saved/.hermes/state/s.json"), "{}")
        self.assertIn("* 2 ", self.run_tool("versions"))
        # undo from a shell on Hermes, with the Mac out of it
        subprocess.run([f"{self.server}/.hermes/releases/apply", "undo"], check=True, capture_output=True,
                       env={**self.env, "HOME": self.server})
        self.assertEqual(self.read(SCRIPT), "one\n")
        self.assertFalse(os.path.exists(f"{self.server}/{NEW}"))
        self.run_tool("undo", "hermes")
        self.assertIn("* 0 ", self.run_tool("versions"))
        self.run_tool("undo", "hermes", code=1)
        self.run_tool("install", "hermes")  # the same commit keeps its number
        versions = self.run_tool("versions")
        self.assertIn("* 2 ", versions)
        self.assertNotIn(" 3 ", versions)
        self.assertFalse(os.path.exists(self.log))  # nothing task-dashboard loads changed

    def test_from_a_new_repo_of_one_commit_install_check_and_undo_work(self):
        self.run_tool("install", "hermes")
        self.second()
        subprocess.run(["rm", "-rf", "--", f"{self.repo}/.git"], check=True)
        subprocess.run(["git", "-C", self.repo, "init", "-q"], check=True)
        self.commit("a new start")
        self.run_tool("install", "hermes")
        self.assertEqual((self.read(SCRIPT), self.read(NEW)), ("two\n", "new\n"))
        self.assertRegex(self.run_tool("versions"), r"\* 2 ")
        self.run_tool("undo", "hermes")
        self.assertEqual(self.read(SCRIPT), "one\n")
        self.assertFalse(os.path.exists(f"{self.server}/{NEW}"))

    def test_a_file_dropped_from_the_list_goes_and_undo_puts_it_back(self):
        self.run_tool("install", "hermes")
        self.second()
        self.run_tool("install", "hermes")
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("b", "b.sh", OTHER, "644"))
        os.remove(f"{self.source}/c.py")
        self.commit("third")
        self.run_tool("install", "hermes")
        self.assertFalse(os.path.exists(f"{self.server}/{NEW}"))
        self.run_tool("undo", "hermes")
        self.assertEqual(self.read(NEW), "new\n")

    def test_gi_comes_from_the_top_of_the_repo_and_only_what_is_listed(self):
        for file in ("bin/gi", "core/record.py", "adapters/person.py", "adapters/fence_mac.py"):
            self.write(f"{self.repo}/{file}", f"{file}\n")
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("gi", "../bin/gi", ".local/share/gi/gi", "755"), ("rec", "../core/record.py", ".local/share/gi/core/record.py", "644"))
        self.run_tool("install", "hermes", code=1)  # uncommitted: stops
        self.commit("gi")
        self.run_tool("install", "hermes")
        self.assertEqual(self.read(".local/share/gi/core/record.py"), "core/record.py\n")
        self.assertTrue(os.access(f"{self.server}/.local/share/gi/gi", os.X_OK))
        self.assertFalse(os.path.exists(f"{self.server}/.local/share/gi/adapters"))
        self.write(f"{self.repo}/core/record.py", "newer\n")
        self.commit("only the core changed")
        self.run_tool("install", "hermes")
        self.assertEqual(self.read(".local/share/gi/core/record.py"), "newer\n")
        self.run_tool("undo", "hermes")
        self.assertEqual(self.read(".local/share/gi/core/record.py"), "core/record.py\n")

    def test_a_hermes_file_that_takes_one_from_the_top_of_the_repo_is_tried_with_it_and_only_if_it_is_listed(self):
        self.write(f"{self.repo}/adapters/notes.py", "WORDS = 'made up'\n")
        self.write(f"{self.source}/a.py", "import sys\nfrom pathlib import Path\nsys.path.append(str(Path(__file__).resolve().parent.parent))\nfrom adapters import notes\n")
        self.write(f"{self.repo}/tests/hermes/test_a.py", "import sys, unittest\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'hermes'))\nimport a\n"
                   "class T(unittest.TestCase):\n    def test_it(self):\n        self.assertEqual(a.notes.WORDS, 'made up')\nunittest.main()\n")
        self.commit("a takes notes, and no row has them")
        self.stops("No module named 'adapters'", "test_a.py")
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("notes", "../adapters/notes.py", NEW, "644"))
        self.commit("the row")
        self.assertIn("1 test file(s)", self.run_tool("install", "hermes"))
        self.assertEqual(self.read(NEW), "WORDS = 'made up'\n")

    def with_a_private_module(self):
        self.write(f"{self.rules}/alerts/modules/money.py", "made up\n")
        self.write(f"{self.rules}/tests/test_money.py", self.a_test("alerts/modules/money.py"))
        self.home_targets(("money", "alerts/modules/money.py", NEW, "644"))
        self.commit("money", self.vault)

    def a_test(self, file):
        return ("import unittest\nfrom pathlib import Path\nclass T(unittest.TestCase):\n    def test_it(self):\n"
                f"        self.assertTrue((Path(__file__).resolve().parents[2] / 'hermes' / {file!r}).read_text().startswith('made up'))\nunittest.main()\n")

    def stops(self, *said):
        """Refused, with these words, and Hermes as it was."""
        out = self.run_tool("install", "hermes", code=1)
        for words in said:
            self.assertIn(words, out)
        self.assertEqual([self.read(SCRIPT), os.path.exists(f"{self.server}/{NEW}"), os.path.exists(f"{self.server}/.hermes/releases")],
                         ["one\n", False, False])

    def test_a_private_file_goes_from_the_vault_and_its_test_runs(self):
        self.with_a_private_module()
        self.assertIn("1 test file(s)", self.run_tool("install", "hermes"))
        self.assertEqual(self.read(NEW), "made up\n")

    def test_a_private_test_that_fails_stops_the_install(self):
        self.with_a_private_module()
        self.write(f"{self.rules}/alerts/modules/money.py", "something else\n")
        self.commit("broken", self.vault)
        self.stops("tests/hermes/test_money.py")

    def test_a_private_module_that_is_missing_stops_the_install(self):
        self.with_a_private_module()
        os.remove(f"{self.rules}/alerts/modules/money.py")
        self.commit("gone", self.vault)
        self.stops("alerts/modules/money.py", "missing")

    def test_without_the_private_list_nothing_is_sent(self):
        os.remove(f"{self.rules}/targets.home")
        self.commit("no list", self.vault)
        self.stops("targets.home", "missing")

    def test_a_damaged_private_list_stops_the_install(self):
        """A line that can't be read, or is gone, would take that alert off Hermes without a word."""
        self.with_a_private_module()
        for text, said in (("", "alerts/modules/money.py"), ("# mine\n", "alerts/modules/money.py"),
                           (f"money:alerts/modules/money.py:/home/hermes/{NEW}\n", "can't be read")):
            self.write(f"{self.rules}/targets.home", text)
            self.commit("damaged", self.vault)
            self.stops(said)

    def test_a_damaged_list_of_the_private_jobs_stops_the_install(self):
        place = ".hermes/scripts/jobs.about.json"
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("b", "b.sh", OTHER, "644"), ("j", "jobs.about.json", place, "644"))
        self.write(f"{self.source}/jobs.about.json", '{\n "a": {"group": "do"}\n}\n')
        self.commit("jobs")
        for text in ("", '{"m": {"group": "do"},\n "n": {"group": "do"}\n}\n'):  # nothing, and one on the line of the bracket
            self.write(f"{self.rules}/jobs.about.home.json", text)
            self.commit("damaged", self.vault)
            self.stops("jobs.about.home.json", "can't be read")

    def test_an_installer_from_before_the_private_list_is_stopped(self):
        """It reads only the repo's list, so it would take the private files off Hermes. It does run the repo's tests: one of them refuses."""
        shutil.copy(f"{ROOT}/tests/hermes/test_installer.py", self.a_folder(f"{self.repo}/tests/hermes"))
        self.commit("the guard")
        self.with_a_private_module()
        self.run_tool("install", "hermes")
        self.assertEqual(self.read(NEW), "made up\n")
        with open(f"{HERE}/bin/global-inbox") as f:
            tool = f.read()
        old = tool.replace('for name in ("targets", HOME_LIST):', 'for name in ("targets",):').replace('/{CODE}/tests/*"', '/{CODE}/none/*"')
        old = old.replace("            join_home(f\"{work}/{folder}\", *archives)\n", "            for archive in archives:\n"
                          "                subprocess.run([\"tar\", \"-x\", \"-C\", f\"{work}/{folder}\"], input=archive, check=True)\n")
        self.assertEqual(old.count("join_home("), 1)  # its definition: the changes above took hold
        self.assertNotIn('/{CODE}/tests/*"', old)
        self.a_folder(f"{self.mac}/before")
        for part in ("tools", "core", "adapters", "tests"):
            os.symlink(f"{HERE}/{part}", f"{self.mac}/before/{part}")
        self.write(f"{self.mac}/before/bin/global-inbox", old, 0o755)
        for vault in ("both", "not moved in yet"):
            if vault != "both":
                subprocess.run(["git", "-C", self.vault, "rm", "-rq", f"{RULES}/targets.home", f"{RULES}/tests", f"{RULES}/alerts"], check=True)
                self.commit("back", self.vault)
            r = subprocess.run([sys.executable, f"{self.mac}/before/bin/global-inbox", "install", "hermes"], capture_output=True, text=True, env=self.env)
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("test_installer.py", r.stdout + r.stderr)
            self.assertEqual(self.read(NEW), "made up\n")

    def a_folder(self, path):
        os.makedirs(path, exist_ok=True)
        return path + "/"

    def test_a_file_in_both_folders_stops_the_install(self):
        self.write(f"{self.rules}/a.py", "one\n")
        self.commit("twice", self.vault)
        self.stops("a.py", "both")

    def test_a_test_in_both_folders_stops_the_install(self):
        self.with_a_private_module()
        self.write(f"{self.repo}/tests/hermes/test_money.py", self.a_test("alerts/modules/money.py"))
        self.commit("the same test")
        self.stops("test_money.py", "both")

    def test_a_place_on_hermes_listed_twice_stops_the_install(self):
        self.write(f"{self.rules}/z.py", "z\n")
        self.home_targets(("z", "z.py", SCRIPT, "755"))
        self.commit("the same place", self.vault)
        self.stops(SCRIPT, "twice")

    def test_the_jobs_words_are_joined_each_after_the_last_of_its_group(self):
        place = ".hermes/scripts/jobs.about.json"
        line = lambda name, group: f'"{name}": {{"group": "{group}"}}'
        words = lambda *rows: "{\n" + ",\n".join(line(*r) for r in rows) + "\n}\n"
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("b", "b.sh", OTHER, "644"), ("j", "jobs.about.json", place, "644"))
        self.write(f"{self.source}/jobs.about.json", words(("a", "tell"), ("b", "do"), ("c", "keep")))
        self.commit("jobs")
        self.stops("jobs.about.home.json", "missing")
        self.write(f"{self.rules}/jobs.about.home.json", words(("m", "do"), ("n", "do")))
        self.commit("home jobs", self.vault)
        self.run_tool("install", "hermes")
        self.assertEqual(self.read(place), words(("a", "tell"), ("b", "do"), ("m", "do"), ("n", "do"), ("c", "keep")))
        self.write(f"{self.rules}/jobs.about.home.json", words(("b", "do")))
        self.commit("twice", self.vault)
        self.assertIn("both", self.run_tool("install", "hermes", code=1))

    def test_the_install_looks_at_hermes_with_the_system_check_module(self):
        module = f"{self.server}/.hermes/alerts/modules/system-check.py"
        self.assertIn("couldn't look at Hermes", self.run_tool("install", "hermes"))  # no module yet: not broken
        self.write(module, "print('job-missing-x\\tJob x is gone')\nprint('mac-never\\tno Mac\\tlog')\n")
        self.second()
        said = self.run_tool("install", "hermes", code=1)
        self.assertIn("BROKEN: Hermes: Job x is gone", said)
        self.assertIn("global-inbox undo hermes", said)
        self.assertNotIn("no Mac", said)  # the Mac's lines are the Mac's
        self.write(module, "print('#status fine')\n")
        self.assertIn("check: Hermes ok.", self.run_tool("undo", "hermes"))

    def test_a_file_edited_on_hermes_stops_the_install_and_shows_it(self):
        self.run_tool("install", "hermes")
        self.second()
        self.write(f"{self.server}/{OTHER}", "edited there\n")
        out = self.run_tool("install", "hermes", code=1)
        self.assertIn("+edited there", out)
        self.assertEqual([self.read(SCRIPT), self.read(OTHER)], ["one\n", "edited there\n"])
        self.assertFalse(os.path.exists(f"{self.server}/{NEW}"))

    def test_an_edited_skill_and_an_edited_job_text_are_named_and_the_skill_is_not_overwritten(self):
        """Criterion 3: both have their source in the vault; the job's own text is in Hermes's job list."""
        skill, prompt, jobs = ".hermes/skills/x/s/SKILL.md", ".hermes/prompts/tidy.prompt", f"{self.server}/.hermes/cron/jobs.json"
        def job(text, name="tidy"):
            self.write(jobs, json.dumps({"jobs": [{"id": "abc123", "name": name, "prompt": text}, {"id": "d", "name": "other", "prompt": None}]}))
        def drift():
            r = subprocess.run([sys.executable, f"{HERE}/hermes/alerts/modules/deploy-drift.py"], capture_output=True, text=True, env={**self.env, "HOME": self.server})
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout
        self.write(f"{self.server}/{skill}", "as it was\n", 0o600)
        job("Say \"hi\", $HOME.\n\nTwo lines.")
        before = self.read(".hermes/cron/jobs.json")
        self.write(f"{self.rules}/s.SKILL.md", "as it was\n")
        self.write(f"{self.rules}/tidy.prompt", "Say \"hi\", $HOME.\n\nTwo lines.\n")
        self.commit("texts", self.vault)
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("s", "s.SKILL.md", skill, "600"), ("p", "tidy.prompt", prompt, "644"))
        self.commit("rows")
        self.run_tool("install", "hermes")
        self.assertEqual(drift(), "")
        self.assertEqual(self.read(".hermes/cron/jobs.json"), before)

        self.write(f"{self.server}/{skill}", "edited there\n", 0o600)
        self.assertIn(f"\t{skill} on Hermes differs from install 1", drift())
        self.write(f"{self.rules}/s.SKILL.md", "newer\n")
        self.commit("a newer skill", self.vault)
        self.assertIn("+edited there", self.run_tool("install", "hermes", code=1))
        self.assertEqual(self.read(skill), "edited there\n")
        self.write(f"{self.server}/{skill}", "as it was\n", 0o600)
        self.assertEqual(drift(), "")

        job("Say \"hi\", $HOME. \r\n\r\nTwo lines. \n\n")  # only line ends and spaces at an end
        self.assertEqual(drift(), "")
        job("Say something else.")
        said = drift()
        self.assertLess(said.index('.prompt)"'), 300 - len("task-weekly-review" * 3))  # the alerts keep 300 characters: the command is whole
        self.assertEqual(said.count("\n"), 1, said)
        self.assertRegex(said, r"^job-text-tidy-[0-9a-f]{8}\t")
        self.assertIn('cron edit abc123 --prompt "$(cat ~/.hermes/prompts/tidy.prompt)"', said)
        job("x", name="renamed")
        self.assertIn("No job on Hermes is called tidy", drift())
        self.run_tool("install", "hermes")
        self.assertEqual(self.read(skill), "newer\n")
        self.run_tool("undo", "hermes")
        self.assertEqual(self.read(skill), "as it was\n")
        self.run_tool("undo", "hermes")
        self.assertFalse(os.path.exists(f"{self.server}/{prompt}"))
        self.assertEqual([self.read(skill), drift()], ["as it was\n", ""])

    def test_a_new_file_never_overwrites_one_already_there(self):
        self.run_tool("install", "hermes")
        self.second()
        self.write(f"{self.server}/{NEW}", "someone's\n")
        self.run_tool("install", "hermes", code=1)
        self.assertEqual([self.read(SCRIPT), self.read(NEW)], ["one\n", "someone's\n"])

    def test_undo_leaves_a_file_that_was_there_before_it_was_listed(self):
        self.run_tool("install", "hermes")
        self.second()
        self.write(f"{self.server}/{NEW}", "new\n")
        self.run_tool("install", "hermes")
        self.run_tool("undo", "hermes")
        self.assertEqual(self.read(NEW), "new\n")

    def test_a_rules_change_in_the_vault_is_a_new_number_and_joins_the_code(self):
        self.run_tool("install", "hermes")
        self.assertEqual(self.read(RULE), "rule one\n")
        self.write(f"{self.rules}/r.md", "rule two\n")
        self.run_tool("install", "hermes", code=1)  # uncommitted: stops
        self.commit("rules", self.vault)
        self.run_tool("install", "hermes")
        self.assertEqual([self.read(RULE), self.read(SCRIPT)], ["rule two\n", "one\n"])
        self.assertIn("* 2 ", self.run_tool("versions"))

    def test_the_dashboard_restarts_only_for_what_it_loads(self):
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("t", "b.sh", ".hermes/scripts/tasklines.py", "644"))
        self.commit("loads")
        self.run_tool("install", "hermes")
        with open(self.log) as f:
            self.assertEqual(f.read(), "--user restart task-dashboard\n")

    def test_new_gmail_code_alone_restarts_the_dashboard(self):
        """It holds source_gmail.py through reviewlib: without a restart the Mail buttons go on with the old code."""
        self.list_targets(("g", "b.sh", ".hermes/scripts/source_gmail.py", "644"))
        self.commit("gmail")
        self.run_tool("install", "hermes")
        self.assertTrue(os.path.exists(self.log), "task-dashboard was not restarted")

    def test_new_job_reading_code_alone_restarts_the_dashboard(self):
        self.list_targets(("j", "b.sh", ".hermes/scripts/jobslist.py", "644"))
        self.commit("jobs")
        self.run_tool("install", "hermes")
        self.assertTrue(os.path.exists(self.log), "task-dashboard was not restarted")

    def test_new_note_reading_code_alone_restarts_the_dashboard(self):
        self.list_targets(("n", "b.sh", ".hermes/scripts/job_notes.py", "644"))
        self.commit("notes")
        self.run_tool("install", "hermes")
        self.assertTrue(os.path.exists(self.log), "task-dashboard was not restarted")

    def test_the_phones_page_restarts_only_if_it_is_on_and_stops_with_a_number_that_has_none(self):
        unit, code = ".config/systemd/user/gi-page.service", ".local/share/gi/core/page.py"
        on = f"{os.path.dirname(self.server)}/page-is-on"
        self.write(f"{os.path.dirname(self.server)}/bin/systemctl", f'#!/bin/sh\ncase "$*" in *is-active*) [ -e {on} ]; exit;; esac\necho "$*" >> {self.log}\n', 0o755)
        self.run_tool("install", "hermes")
        self.write(f"{self.source}/page.py", "one\n")
        self.write(f"{self.source}/page.service", "x\n")
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("gi-page", "page.py", code, "644"), ("gi-page-service", "page.service", unit, "644"))
        self.commit("a page")
        self.run_tool("install", "hermes")
        self.assertFalse(os.path.exists(self.log))  # not on: left alone
        self.write(on, "")
        self.write(f"{self.source}/page.py", "two\n")
        self.commit("a newer page")
        self.run_tool("install", "hermes")
        self.run_tool("undo", "hermes")
        self.run_tool("undo", "hermes")
        with open(self.log) as f:
            self.assertEqual(f.read().splitlines(), [f"--user {x}" for x in ("daemon-reload", "restart gi-page") * 2 + ("daemon-reload", "stop gi-page")])
        self.assertFalse(os.path.exists(f"{self.server}/{unit}"))

    def test_uncommitted_or_failing_stops_before_hermes_is_touched(self):
        self.write(f"{self.source}/a.py", "two\n")
        self.assertIn("uncommitted", self.run_tool("install", "hermes", code=1))
        self.write(f"{self.repo}/tests/hermes/test_bad.py", "raise SystemExit('broken')\n")
        self.commit("bad")
        self.assertIn("broken", self.run_tool("install", "hermes", code=1))
        self.assertFalse(os.path.exists(f"{self.server}/.hermes/releases"))

    def test_once_gi_has_a_user_its_files_go_there_and_leave_hermes(self):
        gi, bin = f"{os.path.dirname(self.server)}/gi", f"{os.path.dirname(self.server)}/bin"
        for file in ("bin/gi", "core/record.py", "adapters/person.py"):
            self.write(f"{self.repo}/{file}", f"{file}\n")
        with open(f"{HERE}/hermes/gi.sh") as f:
            self.write(f"{self.source}/gi.sh", f.read(), 0o755)
        self.write(f"{self.repo}/bin/gi", "import os\nprint(os.environ['GI_STATE'])\n")
        self.list_targets(("a", "a.py", SCRIPT, "755"), ("gi-command", "gi.sh", ".local/bin/gi", "755"), ("gi", "../bin/gi", ".local/share/gi/gi", "755"))
        self.commit("gi")
        self.run_tool("install", "hermes")  # no such user: all in hermes's home, as before
        self.assertTrue(os.path.exists(f"{self.server}/.local/bin/gi"))

        os.makedirs(gi)
        self.write(f"{bin}/getent", "#!/bin/sh\necho gi:x:1001:1001::/home/gi:/bin/bash\n", 0o755)
        self.write(f"{bin}/ssh", f'#!/bin/sh\ncase $1 in gi@*) h={gi};; *) h={self.server};; esac\ncd $h && HOME=$h exec sh -c "$2"\n', 0o755)
        said = self.run_tool("install", "hermes")
        self.assertIn(f"{gi}/.local/state/gi\n", said)  # its own folders, whoever calls it and from where
        self.assertFalse(os.path.exists(f"{self.server}/.local/bin/gi"))
        self.assertFalse(os.path.exists(f"{self.server}/.local/share/gi/gi"))
        self.assertFalse(os.path.exists(f"{gi}/{SCRIPT}"))
        self.assertEqual(self.read(SCRIPT), "one\n")

        said = self.run_tool("undo", "hermes")
        self.assertIn("gi keeps its number", said)
        self.assertTrue(os.path.exists(f"{gi}/.local/bin/gi"))

        os.remove(f"{bin}/getent")  # the user is gone again
        self.run_tool("install", "hermes")
        self.assertTrue(os.path.exists(f"{self.server}/.local/bin/gi"))


if __name__ == "__main__":
    unittest.main()

    def test_a_shape_that_no_longer_fits_stops_install_hermes_before_hermes_is_touched(self):
        """The repo's own `test_shapes.py` runs on the whole commit; here a stand-in for it fails the way it does."""
        self.write(f"{self.repo}/tests/test_shapes.py", "import unittest\nclass S(unittest.TestCase):\n    def test_x(self):\n        raise AssertionError('shape what-now-board: $.columns.todo[0].priority: missing')\n")
        self.commit("a field renamed")
        said = self.run_tool("install", "hermes", code=1)
        self.assertIn("shape what-now-board", said)
        self.assertEqual([self.read(SCRIPT), self.read(OTHER)], ["one\n", "same\n"])
        self.assertFalse(os.path.exists(f"{self.server}/.hermes/releases"))
        self.write(f"{self.repo}/tests/test_shapes.py", "import unittest\nclass S(unittest.TestCase):\n    def test_x(self):\n        pass\n")
        self.commit("fixed")
        self.run_tool("install", "hermes")
        self.assertTrue(os.path.exists(f"{self.server}/.hermes/releases/apply"))
