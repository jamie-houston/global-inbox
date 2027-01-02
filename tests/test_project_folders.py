"""`project_folders`: projects and plans in folders of another name, in a made-up home. Without it everything is looked for where it was."""
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from paths import PARTS, ROOT
import practice_lock
import sessions
from core import settings

practice_lock.require()

SESSION = "00000000-0000-4000-8000-000000000001"
PLAN = "# Beds\n\n## Chunk 1: Dig\n\nDig.\n\n## Chunk 2: Sow\n\nSow.\n" + PARTS


class Folders(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.notes = f"{self.home}/notes"
        self.env = {"HOME": self.home, "PATH": os.environ["PATH"], "TMPDIR": self.home, "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
        p = mock.patch.dict(os.environ, self.env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.settings()

    def settings(self, **more):
        self.write(".config/gi/settings.json", json.dumps({"vault": self.notes, "repos_folder": f"{self.home}/src", **more}))

    def write(self, path, text):
        os.makedirs(os.path.dirname(f"{self.home}/{path}"), exist_ok=True)
        with open(f"{self.home}/{path}", "w") as f:
            f.write(text)

    def project(self, folder, label):
        self.write(f"notes/{folder}/{label}.md", f"---\ntype: project\narea: home\nstatus: active\ntodoist-label: {label}\n---\n")

    def run_(self, *args, code=0):
        r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout + r.stderr

    def of(self, folder):
        return self.run_("project-of", f"{self.notes}/{folder}").strip()

    def plan(self, code=0):
        return self.run_("ask", "garden", "Beds", "--plan", "--summary", "Dig, then sow", "--file", "Beds plan", "--topic", "beds", code=code)

    def test_without_it_projects_are_in_areas_and_plans_in_resources_too(self):
        self.project("areas/home/garden", "garden")
        self.project("resources/kitchen", "kitchen")
        self.project("projects/cellar", "cellar")
        self.write("notes/resources/Beds plan.md", PLAN)
        self.assertEqual([self.of(f) for f in ("areas/home/garden", "resources/kitchen", "projects/cellar")], ["garden", "none", "none"])
        self.run_("topic", "new", "Beds: dig them", "--project", "garden")
        self.assertIn("filed as", self.plan())
        self.assertIn("under areas/ or resources/", self.run_("topic", "steps", "beds", "Not there", code=1))

    def test_with_it_projects_and_plans_are_in_those_folders_and_no_others(self):
        self.settings(project_folders=["Work [now]/projects", "plans"])
        self.project("Work [now]/projects/garden", "garden")
        self.project("areas/kitchen", "kitchen")
        os.makedirs(f"{self.notes}/plans")
        self.write("notes/areas/Old plan.md", PLAN)
        self.assertEqual([self.of(f) for f in ("Work [now]/projects/garden", "Work [now]/projects/garden/deeper", "areas/kitchen")], ["garden", "garden", "none"])
        self.run_("topic", "new", "Beds: dig them", "--project", "garden")
        self.assertIn("under Work [now]/projects/ or plans/", self.plan(code=1))
        self.write("notes/plans/2030/Beds plan.md", PLAN)
        self.assertIn("filed as", self.plan())
        self.assertIn("Dig", self.run_("topic", "beds"))
        self.run_("topic", "add", "beds", "Beds plan")
        self.assertIn("Sow.", self.run_("topic", "note", "beds", "Beds plan"))
        self.run_("topic", "steps", "beds", "Old plan", code=1)

    def test_a_folder_inside_another_or_named_twice_finds_no_note_twice(self):
        self.project("projects/home/garden", "garden")
        for named in (["projects", "projects/home"], ["projects/home", "projects/"], ["projects", "Projects", "./projects"]):
            with self.subTest(named=named):
                self.settings(project_folders=named)
                self.assertEqual(self.of("projects/home/garden"), "garden")  # found twice, its folder would count as shared
                self.assertEqual(len(settings.project_folders()), 1)

    def test_one_that_cannot_be_used_is_named_and_nothing_else_is_looked_in(self):
        self.project("areas/garden", "garden")
        for named in ([], "projects", None, {"a": 1}, [""], [3], ["."], ["projects/.."], ["../elsewhere"], ["/tmp"], ["~/notes"], ["private"], ["Private/projects"], [".trash"], ["ok", "private"]):
            with self.subTest(named=named):
                self.settings(project_folders=named)
                self.assertIn("`project_folders` in", self.run_("project-of", f"{self.notes}/areas/garden", code=1))

    def test_a_link_or_a_folder_that_is_not_there_is_named_too(self):
        self.project("projects/garden", "garden")
        os.makedirs(f"{self.home}/elsewhere/deep")
        os.symlink(f"{self.home}/elsewhere", f"{self.notes}/plans")
        os.symlink(f"{self.notes}/projects/garden", f"{self.notes}/beds")
        for named, why in (("plans", "a link"), ("plans/deep", "a link"), ("beds", "a link"), ("projcts", "isn't a folder"), ("projects/garden/garden.md", "isn't a folder")):
            with self.subTest(named=named):
                self.settings(project_folders=["projects", named])
                self.assertIn(why, self.run_("project-of", f"{self.notes}/projects/garden", code=1))
        self.settings(project_folders=["projects"], vault=f"{self.home}/not-there-now")
        self.assertEqual(self.of("projects/garden"), "none")  # notes that can't be read now: no word on the setting

    def test_launch_checks_a_projects_name_against_those_folders(self):
        labels = runpy.run_path(f"{ROOT}/skills/project/bin/launch", run_name="launch")["labels"]
        self.project("areas/kitchen", "kitchen")
        self.project("projects/garden", "garden")
        self.assertEqual(labels(), {"kitchen"})
        self.settings(project_folders=["projects"])
        self.assertEqual(labels(), {"garden"})

    def test_what_a_session_edited_there_is_seen_and_read_again_when_the_setting_changes(self):
        line = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": f"{self.notes}/projects/garden/garden.md"}}]}}
        path = f".claude/projects/x/{SESSION}.jsonl"
        os.makedirs(f"{self.notes}/projects")
        self.write(path, json.dumps(line, separators=(",", ":")) + "\n")
        self.assertEqual(sessions.scan(f"{self.home}/{path}", 0, self.notes)[1], set())
        self.assertEqual(sessions.scan(f"{self.home}/{path}", 0, self.notes, ["plans", "projects"])[1], {"projects/garden/garden.md"})
        ts = runpy.run_path(f"{ROOT}/bin/task-session", run_name="ts")
        ts["save_cache"]({**ts["load_cache"](), "sessions": {"a": 1}})
        self.assertEqual(ts["load_cache"](), {"version": ts["cmd_projects"].CACHE_VERSION, "sessions": {"a": 1}, "tasks": None})
        self.settings(project_folders=["projects"])
        self.assertEqual(ts["load_cache"]()["sessions"], {})
        ts["save_cache"]({**ts["load_cache"](), "sessions": {"b": 1}})
        self.assertEqual(ts["load_cache"]()["sessions"], {"b": 1})
        self.settings()
        self.assertEqual(ts["load_cache"]()["sessions"], {})


if __name__ == "__main__":
    unittest.main()
