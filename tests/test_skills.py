"""The system's skills: each is whole, and nothing in them still points at the-ai-team's folder."""
import os, re, subprocess, sys, unittest

from paths import ROOT

HERE = ROOT
SKILLS = os.path.join(HERE, "skills")
NAMES = ("project", "orchestrator", "now", "wrap-up", "hermes", "token-audit")


class Skills(unittest.TestCase):
    def test_each_skill_has_its_skill_md_named_like_its_folder(self):
        for name in NAMES:
            with open(f"{SKILLS}/{name}/SKILL.md") as f:
                head = f.read().split("---")[1]
            self.assertRegex(head, rf"(?m)^name: {re.escape(name)}$", name)
            self.assertRegex(head, r"(?m)^description: .+", name)

    def test_nothing_else_is_installed_as_a_skill(self):
        self.assertEqual(sorted(os.listdir(SKILLS)), sorted(NAMES))

    def test_no_skill_sends_edits_to_the_old_repo(self):
        for folder, _, files in os.walk(SKILLS):
            for f in files:
                with open(os.path.join(folder, f)) as fh:
                    self.assertNotIn("the-ai-team/skills", fh.read(), os.path.join(folder, f))

    def test_the_helper_programs_are_executable_and_launch_lists(self):
        for helper in ("route", "launch", "sub"):
            self.assertTrue(os.access(f"{SKILLS}/project/bin/{helper}", os.X_OK), helper)
        r = subprocess.run([sys.executable, f"{SKILLS}/project/bin/launch", "--list"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("impl", r.stdout)

    def test_launchs_own_tests_pass(self):
        r = subprocess.run([sys.executable, f"{SKILLS}/project/bin/test_launch.py"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class HermesGetsThem(unittest.TestCase):
    """An earlier story: `install hermes` sends now, project and token-audit, file by file, with their modes."""

    def test_targets_list_every_skill_file_under_claude_skills_and_keep_executables(self):
        import importlib.machinery, importlib.util, tempfile
        loader = importlib.machinery.SourceFileLoader("gi", f"{HERE}/bin/global-inbox")
        gi = importlib.util.module_from_spec(importlib.util.spec_from_loader("gi", loader))
        loader.exec_module(gi)
        with tempfile.TemporaryDirectory() as copy:
            open(f"{copy}/targets.home", "w").close()  # the vault's list; an install stops without it
            with open(f"{copy}/targets", "w") as f:
                f.write("a:a.py:/home/hermes/.hermes/scripts/a.py:755\n")
            subprocess.run(["cp", "-R", SKILLS, f"{copy}/skills"], check=True)
            rows = {path: mode for _, _, path, mode in gi.targets(copy)}
        self.assertEqual(rows[".claude/skills/now/SKILL.md"], "644")
        self.assertEqual(rows[".claude/skills/project/bin/route"], "755")
        self.assertEqual(rows[".hermes/scripts/a.py"], "755")
        self.assertFalse([p for p in rows if "skills/hermes/" in p or "skills/wrap-up/" in p])


if __name__ == "__main__":
    unittest.main()
