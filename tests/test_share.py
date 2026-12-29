"""The files `share/list.txt` names are enough, in a made-up home: `gi` takes a task from add to closed with nothing but them, the sessions take
their own launcher, and a project's stories become topics. And the word check finds each kind of private thing put into one of them.
The word list is made up. The real `gi` tests aren't run here."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from paths import ME, own, ROOT
import practice_lock
import share_list
from test_share_install import copy_to

practice_lock.require()

# stands in for Claude Code: notes what it was given, does the task, and writes the ending into the job folder
CLAUDE = f"""#!{sys.executable}
import json, os, sys
with open(os.path.expanduser("~/claude-argv.json"), "w") as f:
    json.dump(sys.argv[1:], f)
sys.stdin.read()
job = next(a.split("=", 1)[1] for a in sys.argv if a.startswith("--add-dir="))
with open("b.txt", "w") as f:
    f.write("two")
with open(job + "/said.jsonl", "a") as f:
    f.write(json.dumps({{"do": "end", "how": "done", "text": "Added b."}}) + "\\n")
print(json.dumps({{"result": "ok", "is_error": False}}))
"""


class Share(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.out = f"{self.home}/listed"
        copy_to(self.out)
        self.write(f"{self.home}/words", "# made up\nZanzibar\n*quillfeather\n")
        self.env = {"HOME": self.home, "PATH": "/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            os.remove(path)  # An installed number's files are read-only
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def add_line(self, name, line):
        with open(f"{self.out}/{name}", encoding="utf-8") as f:
            text = f.read()
        self.write(f"{self.out}/{name}", text + line + "\n")
        return text.count("\n") + 1

    def found(self):
        r = subprocess.run([sys.executable, f"{ROOT}/tools/check-private.py", self.out, "--words", f"{self.home}/words", "--fine", f"{ROOT}/share/fine.txt"],
                           capture_output=True, text=True, timeout=100)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        return r.stdout.splitlines()

    def git(self, *args, at=None):
        return subprocess.run(["git", "-C", at, *args], check=True, capture_output=True, text=True, env=self.env).stdout

    def test_the_list_names_only_what_is_there(self):
        there = [os.path.relpath(os.path.join(at, n), ROOT) for at, _, files in os.walk(ROOT) for n in files]
        with open(f"{ROOT}/share/list.txt", encoding="utf-8") as f:
            self.assertEqual(share_list.pick(there, f.read())[1], [])

    def test_a_task_goes_from_add_to_closed_with_only_the_listed_files(self):
        got = {os.path.relpath(os.path.join(at, n), self.out) for at, _, files in os.walk(self.out) for n in files}

        home = f"{self.home}/other"  # someone else's: the copy and nothing more
        shutil.copytree(self.out, f"{home}/gi", symlinks=True)
        self.write(f"{home}/bin/claude", CLAUDE, 0o755)
        repo = f"{home}/project"
        self.write(f"{repo}/a.txt", "one\n")
        self.git("init", "-q", "-b", "main", at=repo)
        self.git("add", "-A", at=repo)
        self.git("commit", "-qm", "first", at=repo)
        self.write(f"{home}/.config/gi/settings.json", json.dumps({"repos": {"made-up": {"path": repo, "test": "test -e b.txt"}}}))
        env = dict(self.env, HOME=home, PATH=f"{home}/bin:/usr/bin:/bin")

        def gi(*args):
            r = subprocess.run([sys.executable, f"{home}/gi/bin/gi", *args], capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return r.stdout

        gi("add", "Add b", "--repo", "made-up")
        self.assertIn("t1 done: Added b. Tests passed.", gi("run"))
        gi("answer", "1", "close")
        self.assertEqual((json.loads(gi("queue", "--json")), json.loads(gi("questions", "--json"))), ([], []))
        with open(f"{home}/claude-argv.json") as f:
            argv = json.load(f)
        self.assertIn("--model", argv)  # from the copy's own `launch`
        self.assertLessEqual({"bin/task-session", "bin/session-start-hook", "tools/private_rules.py", "share/skills/overview/SKILL.md"}, got)

        # their own `project` skill has a `bin/launch` of its own, which is never ours to run
        self.write(f"{home}/.claude/skills/project/bin/launch", "#!/bin/sh\nexit 1\n", 0o755)

        def launcher(extra={}, **given):
            code = "import importlib.machinery as m, sys; print(m.SourceFileLoader('ts', sys.argv[1]).load_module().LAUNCH)"
            self.write(f"{home}/.config/gi/settings.json", json.dumps({"vault": f"{home}/notes", **extra}))
            r = subprocess.run([sys.executable, "-c", code, f"{home}/gi/bin/task-session"], capture_output=True, text=True, env=dict(env, **given), timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.strip()

        own = f"{home}/gi/skills/project/bin/launch"
        self.assertEqual(launcher(), own)
        self.assertEqual(launcher({"page": "https://box.example.org"}), own)  # with a server of their own too
        self.assertEqual(launcher({"launcher": "~/bin/mine"}), f"{home}/bin/mine")
        self.assertEqual(launcher({"launcher": "~/bin/mine"}, TASK_SESSION_LAUNCH="/made/up"), "/made/up")

        # and a project with a table of stories is taken into the topics
        stories = f"{home}/notes/areas/work/made-up/stories"
        self.write(f"{home}/notes/areas/work/made-up/made-up.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: made-up\n---\n# Made up\n")
        self.write(f"{stories}/README.md", "## Stories\n\n| Story | Status |\n|---|---|\n| [[01-a-door]] | planned |\n")
        self.write(f"{stories}/01-a-door.md", "# 01: A door\n")
        launcher()
        r = subprocess.run([sys.executable, f"{home}/gi/bin/task-session", "topic", "take-in", "made-up"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("01-a-door", r.stdout)

    def test_an_address_a_key_or_a_word_is_found(self):
        at = []
        for name, line, said in (
                ("core/record.py", "# at 10.1.2.3", "IP address: 10.1.2.3"),
                ("core/record.py", "# https" "://box.a-firm.com:8443/x", "web address"),
                ("adapters/ssh.py", "# on box.tail0000.ts.net", "private network name"),
                ("bin/job", "# someone" "@a-firm.com", "email"),
                ("core/record.py", "# " + "AKIA" + "A" * 16, "key: AKIA"),
                ("bin/gi", "# /Users/someone/x", "home path"),
                ("core/record.py", "# the Zanzibar plan", "word Zanzibar"),
                ("core/record.py", own("# Jordy asked for it"), own("the owner's name: Jordy")),
                ("core/record.py", own("def waits_for_jordy():\n    pass"), own("the owner's name: jordy")),
                ("bin/task-session", own("# areas/work/making/thing.md"), own("the owner's folders: areas/work/making")),
                ("core/record.py", "# tried 2026-12-21", "dates: 2026-12-21"),
                ("core/record.py", "# on December 21", "dates: December 21"),
                ("core/record.py", "# on 2026/12/21", "dates: 2026/12/21"),
                ("core/record.py", "# at 2030-01-01T10:00:00-06:00", "time zones: 10:00:00-06:00"),
                ("core/record.py", "# in America/Nuuk", "time zones: America/Nuuk"),
                ("core/record.py", "# (story 55)", "story numbers: story 55"),
                ("core/record.py", "# story-55", "story numbers: story-55"),
                ("core/record.py", "# branch gi-55-6", "story numbers: gi-55"),
                ("core/record.py", "# as it was (50)", "story numbers: (50)"),
                ("tests/test_record.py", "# global-inbox 54, chunk 1", "story numbers: global-inbox 54"),
                ("core/record.py", "# jordy-quillfeather", "word *quillfeather"),
                ("core/record.py", "# it is at 10.1.2.3.", "IP address: 10.1.2.3"),
                ("core/record.py", "# fd7a:115c:a1e0::1234", "IPv6 address"),
                ("core/record.py", "# fe80:0:0:0:1:2:3:4", "IPv6 address"),
                ("adapters/ssh.py", "# ssh root@cellar", "server by its short name: root@cellar"),
                ("core/record.py", "# http://cellar:8090/x", "server by its short name"),
                ("core/record.py", "# in /root/notes", "home path: /root/notes"),
                ("core/record.py", "# in ~/Documents/things", "home path: ~/Documents/things"),
                ("core/record.py", "# 1234abcd-12ab-34cd-56ef-1234567890ab", "id with dashes"),
                ("core/record.py", "# wJalrXUtnFEMI/K7MDENG/bPxRfiCYzz9Qa1b2c", "key with / or +"),
                ("core/record.py", 'TOKEN = "correcthorsebattery"', "password or token"),
                ("core/record.py", "# (555)123-4567", "phone: (555)123-4567"),
                ("core/record.py", "# call_555-123-4567_now", "phone: 555-123-4567"),
                ("core/record.py", "# at 12 Maple Grove Road", "street address")):
            at.append((name, self.add_line(name, line), line, said))
        found = self.found()  # one look for all of them: each finding names its file and line, so each is still held on its own
        for name, number, line, said in at:
            with self.subTest(line=line):
                self.assertTrue([f for f in found if f.startswith(f"{name}:{number}: {said}")], f"{name}:{number} wasn't found as {said}")

    def test_an_address_in_a_file_name_is_found(self):
        self.write(f"{self.out}/core/10.1.2.3.py", "")
        self.assertIn("IP address: 10.1.2.3", "\n".join(self.found()))


class Fine(unittest.TestCase):
    def test_a_word_in_an_address_that_is_fine_is_fine_only_there(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(f"{d}/copy")
            address = own("https://example.org/jordy-quillfeather/x.git")
            for name, text in (("words", "quillfeather\n"), ("fine", f"README.md | {address} | where it is\n"),
                               ("copy/README.md", f"git clone {address} ~/.x\nask {ME}\nmr quillfeather\n{address}2\n"), ("copy/b.md", f"{address}\n")):
                with open(f"{d}/{name}", "w") as f:
                    f.write(text)
            check = [sys.executable, f"{ROOT}/tools/check-private.py", f"{d}/copy", "--words", f"{d}/words", "--fine", f"{d}/fine"]
            out = subprocess.run(check, capture_output=True, text=True).stdout
            self.assertEqual([n for n in range(1, 5) if f"README.md:{n}:" in out], [2, 3, 4], out)
            self.assertIn("b.md:1: word quillfeather", out)


class Model(unittest.TestCase):
    def test_at_home_claudes_model_still_comes_from_launch_and_without_it_from_claude_code(self):
        out = subprocess.run([sys.executable, f"{ROOT}/skills/project/bin/launch", "--list"], capture_output=True, text=True, check=True).stdout
        row = next(line.split() for line in out.splitlines() if line.startswith("unattended"))
        with tempfile.TemporaryDirectory() as bare:
            shutil.copytree(f"{ROOT}/adapters", f"{bare}/adapters")
            os.mkdir(f"{bare}/tools")
            shutil.copy(f"{ROOT}/tools/practice_lock.py", f"{bare}/tools")
            for tree, want in ((ROOT, ["--model", row[1], "--effort", row[2]]), (bare, [])):
                with self.subTest(tree=tree):
                    code = "import json, sys; sys.path[:0] = [sys.argv[1], sys.argv[1] + '/tools']; from adapters import agent_claude as c; print(json.dumps(c.start({'folder': sys.argv[2]})[0]))"
                    r = subprocess.run([sys.executable, "-c", code, tree, f"{bare}/run"], capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
                    self.assertEqual(r.returncode, 0, r.stderr)
                    argv = json.loads(r.stdout)
                    self.assertEqual([w for n, w in enumerate(argv) if w in ("--model", "--effort") or argv[n - 1] in ("--model", "--effort")], want)


if __name__ == "__main__":
    unittest.main()
