"""The SessionStart hook writes who a session is, once."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from paths import NOTES, ROOT
from core import said

HOOK = f"{ROOT}/bin/session-start-hook"


class Hook(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.realpath(d.name)
        os.makedirs(f"{self.dir}/bin")
        self.write(f"{self.dir}/bin/hc", '#!/bin/sh\necho "$@" >> "$ASKED"\n[ "$1" = get ] && echo "$TERMINAL_JSON"\nexit 0\n', 0o755)
        self.write(f"{self.dir}/bin/task-session", '#!/bin/sh\n[ "$1" = project-of ] && echo "$FOLDER_IS"\nexit 0\n', 0o755)
        self.asked = f"{self.dir}/asked"

    def write(self, path, text, mode=0o644):
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def records(self):
        with open(f"{self.dir}/state/sessions.json") as f:
            return json.load(f)

    def fire(self, sid="s1", env=None, source="startup", terminal=None, cwd="/somewhere", args=(), says=""):
        full = {"PATH": "/usr/bin:/bin", "HOME": self.dir, "TASK_SESSION_STATE": f"{self.dir}/state", "ASKED": self.asked,
                "FOLDER_IS": "none", "TERMINAL_JSON": json.dumps({"labels": {}}), **(env or {})}
        if terminal:
            full["HC_TERMINAL_ID"] = terminal
        os.makedirs(f"{self.dir}/.local", exist_ok=True)
        if not os.path.islink(f"{self.dir}/.local/bin"):
            os.symlink(f"{self.dir}/bin", f"{self.dir}/.local/bin")
        r = subprocess.run([sys.executable, HOOK, *args], input=json.dumps({"session_id": sid, "source": source, "cwd": cwd}),
                           capture_output=True, text=True, env=full)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn(says, r.stdout) if says else self.assertEqual(r.stdout, "")

    def opens(self, sid="s1"):
        return {k: v for k, v in self.records()[sid].items() if k in ("guard", "private")}

    def test_the_record_says_what_the_session_may_open(self):
        """An earlier story."""
        self.fire("before", args=["--guard"])  # the settings ask for the guard, but it isn't there
        self.assertEqual(self.opens("before"), {})
        self.write(f"{self.dir}/bin/private-guard", "#!/bin/sh\n", 0o755)
        self.fire("no-line")  # it is there, but the settings don't call it
        self.assertEqual(self.opens("no-line"), {})
        self.fire("s1", args=["--guard"])
        self.assertEqual(self.opens(), {"guard": True})
        self.fire("s1", args=["--guard"], source="resume")
        self.assertEqual(self.opens(), {"guard": True})
        self.fire("inside", args=["--guard"], cwd=f"{self.dir}/Documents/mynotes/private/Diary".replace("mynotes", NOTES))  # it is given what lies there without asking
        self.assertEqual(self.opens("inside"), {})
        self.fire("s2", args=["--guard"], env={"GI_PRIVATE": "1"}, says="may open private/")
        self.assertEqual(self.opens("s2"), {"private": True})
        self.assertRegex(self.records()["s2"]["private_since"], r"^\d{4}-")
        self.fire("s2", args=["--guard"], source="resume")  # private for good
        self.assertEqual(self.opens("s2"), {"private": True})

    def test_a_resumed_session_is_guarded_only_if_it_was_from_the_start(self):
        """An earlier story."""
        self.write(f"{self.dir}/bin/private-guard", "#!/bin/sh\n", 0o755)
        self.fire("old")
        self.fire("old", args=["--guard"], source="resume")
        self.assertEqual(self.opens("old"), {})
        self.fire("unknown", args=["--guard"], env={"GI_PROJECT": "alpha"}, source="resume")
        self.assertEqual(self.opens("unknown"), {})
        self.fire("copied", args=["--guard"], source="compact")  # A copy made with /fork: the first anyone hears of it
        self.assertEqual(self.opens("copied"), {})
        self.fire("cleared", args=["--guard"], source="clear")  # A new session, with nothing in it
        self.assertEqual(self.opens("cleared"), {"guard": True})
        self.fire("s1", args=["--guard"])
        self.fire("s1", args=["--guard"], env={"GI_PRIVATE": "1"}, source="resume", says="may open private/")
        self.assertEqual(self.opens(), {"guard": True, "private": True})
        self.fire("s3", args=["--guard"])
        self.fire("s3", source="resume")  # nothing stopped it this time
        self.assertEqual(self.opens("s3"), {"guard": True, "private": True})

    def test_a_damaged_list_is_put_aside_and_the_session_starts(self):
        """Only the damaged file says which session or topic was private."""
        os.makedirs(f"{self.dir}/state")
        for n, damaged in enumerate(('{"s0": {"private": true', "[]", '{"s0": "private"}')):
            self.write(f"{self.dir}/state/sessions.json", damaged)
            self.fire(f"s{n + 1}")
            self.assertEqual(list(self.records()), [f"s{n + 1}"])
            kept = [f"{self.dir}/state/{f}" for f in os.listdir(f"{self.dir}/state") if f.startswith("sessions.json.broken-")]
            self.assertEqual([open(f).read() for f in kept], [damaged])
            os.rename(kept[0], f"{self.dir}/seen-{n}")
        self.write(f"{self.dir}/state/sessions.json", "{}", 0o000)  # it can't be read: not written over either
        self.fire("s9")
        self.assertEqual(os.stat(f"{self.dir}/state/sessions.json").st_size, 2)

    def test_a_topic_is_written_and_labelled_and_a_resume_adds_one_only_where_there_was_none(self):
        """An earlier story."""
        self.fire(env={"GI_PROJECT": "alpha", "GI_ROLE": "impl", "GI_TOPIC": "phone-page"}, terminal="t5")
        self.assertEqual(self.records()["s1"]["topic"], "phone-page")
        with open(self.asked) as f:
            self.assertIn("topic=phone-page", f.read())
        self.fire(env={"GI_PROJECT": "alpha", "GI_ROLE": "impl", "GI_TOPIC": "other"}, source="resume")
        self.assertEqual(self.records()["s1"]["topic"], "phone-page")
        self.fire("s2", env={"GI_PROJECT": "alpha", "GI_ROLE": "plan"})
        self.assertNotIn("topic", self.records()["s2"])
        self.fire("s2", env={"GI_ROLE": "task", "GI_TOPIC": "phone-page"}, source="resume")
        self.assertEqual({k: self.records()["s2"][k] for k in ("topic", "role", "project")}, {"topic": "phone-page", "role": "plan", "project": "alpha"})

    def test_a_private_topic_is_not_put_on_the_terminal(self):
        """An earlier story: `hc ls` shows the label to any session."""
        folder = f"{self.dir}/.local/state/gi"
        os.makedirs(folder)
        said.Said(folder, "mac").add({"ev": "topic", "id": "l1", "topic": "a", "do": "new", "at": 1, "name": "zanzibar-plan", "private": True})
        self.fire(env={"GI_PROJECT": "alpha", "GI_ROLE": "impl", "GI_TOPIC": "zanzibar-plan"}, terminal="t5")
        with open(self.asked) as f:
            asked = f.read()
        self.assertIn("project=alpha", asked)
        self.assertNotIn("zanzibar", asked)

    def test_a_launched_session_is_written_with_what_launch_said(self):
        self.fire(env={"GI_PROJECT": "alpha", "GI_ROLE": "impl"})
        r = self.records()["s1"]
        self.assertEqual((r["project"], r["role"], r["from"]), ("alpha", "impl", "launch"))

    def test_a_typed_session_gets_its_folders_project_decided_once(self):
        self.fire(env={"FOLDER_IS": "beta"})
        r = self.records()["s1"]
        self.assertEqual((r["project"], r["role"], r["from"]), ("beta", "hand", "folder"))
        self.fire(env={"FOLDER_IS": "gamma"}, source="resume")  # A later start in another folder changes nothing
        self.assertEqual(self.records()["s1"]["project"], "beta")

    def test_a_session_keeps_its_record_when_started_again_with_another_project(self):
        self.fire(env={"GI_PROJECT": "alpha", "GI_ROLE": "plan"})
        self.fire(env={"GI_PROJECT": "beta", "GI_ROLE": "impl"}, source="resume")
        self.assertEqual(self.records()["s1"]["project"], "alpha")

    def test_an_old_session_resumed_without_a_record_is_left_for_the_backfill(self):
        self.fire(source="resume")
        self.assertFalse(os.path.exists(f"{self.dir}/state/sessions.json"))

    def test_the_terminal_gets_the_labels_but_a_role_already_there_is_kept(self):
        self.fire(env={"GI_PROJECT": "alpha", "GI_ROLE": "impl"}, terminal="t1")
        self.assertIn("label t1 project=alpha role=impl", open(self.asked).read())
        os.remove(self.asked)
        self.fire("s2", env={"GI_PROJECT": "none", "GI_ROLE": "desk", "TERMINAL_JSON": json.dumps({"labels": {"role": "boss"}})}, terminal="t2")
        self.assertIn("label t2 project=none\n", open(self.asked).read())  # no role: the front desk's `boss` is task-session's
        os.remove(self.asked)
        self.fire("s3", env={"GI_PROJECT": "alpha", "GI_ROLE": "impl", "TERMINAL_JSON": json.dumps({"labels": {"role": "main"}})}, terminal="t3")
        self.assertNotIn("role=impl", open(self.asked).read())

    def test_no_terminal_means_no_labels_and_a_broken_input_still_exits_0(self):
        self.fire(env={"GI_PROJECT": "alpha"})
        self.assertFalse(os.path.exists(self.asked))
        r = subprocess.run([sys.executable, HOOK], input="not json", capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


class StartLine(Hook):
    def test_a_session_on_a_project_with_decisions_is_told_where_they_are(self):
        """Whoever opened it, and by the project it was given first."""
        self.write(f"{self.dir}/bin/task-session", '#!/bin/sh\n[ "$1" = project-of ] && echo "$FOLDER_IS"\n[ "$1 $2 $3" = "decided alpha --start" ] && echo "Decided: here"\nexit 0\n', 0o755)
        self.fire("desk", env={"GI_PROJECT": "alpha"}, says="Decided: here")
        self.fire("hand", env={"FOLDER_IS": "alpha"}, says="Decided: here")
        self.fire("hand", env={"FOLDER_IS": "beta"}, source="compact", says="Decided: here")
        self.fire("other", env={"FOLDER_IS": "beta"})
        self.fire("none")


if __name__ == "__main__":
    unittest.main()
