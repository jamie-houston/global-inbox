"""`repo:` in a project's note: its code in a folder of another name, in a made-up home. Without it, the repo of the folder's name."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()

# `task-session` with its parts at hand; Herdr is a stand-in that says what it was asked to open
OPEN = """import json, runpy, sys
sys.path.insert(0, sys.argv[1] + "/tools")
import sessions
sessions.new_tab = sessions.start_hidden = lambda name, folder, argv, focus=True: print("OPENS", folder) or "a-terminal"
sys.argv = [sys.argv[1] + "/bin/task-session", *sys.argv[2:]]
runpy.run_path(sys.argv[0], run_name="__main__")"""
READS = """import json, runpy, sys
ts = runpy.run_path(sys.argv[1] + "/bin/task-session", run_name="ts")
print(json.dumps([ts["topic_folders"](sys.argv[2]), ts["folder_for"]({"folder": sys.argv[3]})]))"""


class Repo(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.notes, self.src = f"{self.home}/notes", f"{self.home}/code/src"
        self.env = {"HOME": self.home, "PATH": os.environ["PATH"], "TMPDIR": self.home, "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
        self.settings()

    def settings(self, **more):
        self.write(".config/gi/settings.json", json.dumps({"vault": self.notes, "repos_folder": self.src, **more}))

    def write(self, path, text):
        os.makedirs(os.path.dirname(f"{self.home}/{path}"), exist_ok=True)
        with open(f"{self.home}/{path}", "w") as f:
            f.write(text)

    def project(self, label, repo=None, folder=None):
        self.write(f"notes/{folder or f'areas/{label}'}/{label}.md",
                   f"---\ntype: project\narea: home\nstatus: active\ntodoist-label: {label}\n{f'repo: {repo}' if repo else ''}\n---\n")

    def code(self, *names):
        for name in names:
            os.makedirs(f"{self.src}/{name}/.git")

    def python(self, code, *args, fails=False):
        r = subprocess.run([sys.executable, "-c", code, ROOT, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(bool(r.returncode), fails, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr if not fails else "")
        return r.stdout + r.stderr

    def of(self, folder):
        return self.python(OPEN, "project-of", folder).strip()

    def reads(self, label, folder=None):
        """(its note's folder, its code), and where a task of it starts"""
        return json.loads(self.python(READS, label, folder or f"areas/{label}"))

    def test_without_it_the_repo_of_the_folders_name_is_its_code(self):
        self.project("garden")
        self.project("cellar")
        self.code("garden")
        self.assertEqual(self.reads("garden"), [[f"{self.notes}/areas/garden", f"{self.src}/garden"], f"{self.src}/garden"])
        self.assertEqual(self.reads("cellar"), [[f"{self.notes}/areas/cellar", None], f"{self.notes}/areas/cellar"])
        self.assertEqual(self.of(f"{self.src}/garden/beds"), "garden")

    def test_with_it_the_named_folder_is_and_the_one_of_its_name_is_not(self):
        self.code("garden", "green-things", "group/deep")
        os.makedirs(f"{self.home}/elsewhere/plot/bed")
        os.symlink(f"{self.home}/elsewhere/plot", f"{self.src}/plot")  # the way to a repo that is somewhere else
        for named, path in (("green-things", f"{self.src}/green-things"), ('"group/deep"', f"{self.src}/group/deep"), ("~/code/src/green-things", f"{self.src}/green-things"),
                            (f"{self.src}/green-things", f"{self.src}/green-things"), ("plot", f"{self.home}/elsewhere/plot"), ("plot/bed", f"{self.home}/elsewhere/plot/bed")):
            with self.subTest(named=named):
                self.project("garden", named)
                self.assertEqual(self.reads("garden"), [[f"{self.notes}/areas/garden", path], path])
                self.assertEqual([self.of(path), self.of(f"{path}/beds"), self.of(f"{self.src}/garden"), self.of(f"{self.notes}/areas/garden")], ["garden", "garden", "none", "garden"])

    def test_start_on_a_topic_and_a_projects_first_session_open_there(self):
        self.project("garden", "green-things")
        self.code("green-things")
        self.python(OPEN, "topic", "new", "Beds: dig them", "--project", "garden")
        self.assertIn(f"OPENS {self.src}/green-things\n", self.python(OPEN, "topic", "start", "beds"))
        self.assertIn(f"OPENS {self.src}/green-things\n", self.python(OPEN, "begin", "garden"))

    def test_one_that_cannot_be_used_stops_a_start_and_says_so(self):
        self.write("notes/private/x.md", "")
        for named in ("not-there", "https://example.com/a.git", ".", "~", "/", "~/notes", "~/NOTES", "~/code"):
            with self.subTest(named=named):
                self.project("garden", named)
                self.assertIn("`repo:` in the note garden names", self.python(OPEN, "begin", "garden", fails=True))
                self.assertEqual(self.of(f"{self.home}/code"), "none")  # nor does it take in every session
        self.settings(private=True)
        self.code("green-things")
        os.symlink(self.notes, f"{self.src}/all-notes")
        self.project("garden", "all-notes/private")
        self.assertIn("is private", self.python(OPEN, "begin", "garden", fails=True))

    def test_a_note_cannot_name_a_folder_outside_the_repos(self):
        """Others can write in a note, and a run that only reads may read all of that folder."""
        self.code("green-things")
        os.makedirs(f"{self.home}/elsewhere")
        os.symlink(f"{self.home}/elsewhere", f"{self.src}/green-things/keys")  # a link that came with a repo
        os.symlink(self.notes, f"{self.src}/all-notes")
        for named in ("~/elsewhere", f"{self.home}/elsewhere", "../../elsewhere", "green-things/../../../elsewhere", "green-things/keys", "/etc", "/System/Volumes/Data", "all-notes", "ALL-NOTES"):
            with self.subTest(named=named):
                self.project("garden", named)
                self.assertIn("`repo:` in the note garden names", self.python(OPEN, "begin", "garden", fails=True))
                self.assertEqual(self.of(f"{self.home}/elsewhere"), "none")

    def test_projects_in_one_folder_each_have_their_own_and_the_nearest_name_counts(self):
        self.code("green-things", "one-repo")
        os.makedirs(f"{self.src}/one-repo/packages/pond")
        self.project("garden", "green-things", folder="areas/outside")
        self.project("shed", "one-repo", folder="areas/outside")
        self.project("pond", "one-repo/packages/pond")
        self.assertEqual([self.of(f"{self.src}/{f}") for f in ("green-things", "one-repo", "one-repo/packages", "one-repo/packages/pond/fish")], ["garden", "shed", "shed", "pond"])
        self.assertEqual(self.reads("shed", "areas/outside"), [[f"{self.notes}/areas/outside", f"{self.src}/one-repo"], f"{self.notes}/areas/outside"])
        self.project("lawn", "green-things")
        self.assertEqual(self.of(f"{self.src}/green-things"), "none")  # two name it: nobody can tell

    def test_the_name_in_the_note_goes_before_a_folder_of_that_name(self):
        self.project("garden", "pond")
        self.project("pond")
        self.code("pond")
        self.assertEqual(self.of(f"{self.src}/pond"), "garden")


if __name__ == "__main__":
    unittest.main()
