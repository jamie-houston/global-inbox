"""The owner's own values are a file outside the code (tools/at_home.py reads it). Missing, empty, half or wrong, it stops whoever asks: the guard
never guards less for it. Made-up values all of it."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(1, f"{os.path.dirname(os.path.dirname(os.path.realpath(__file__)))}/tools")
import practice_lock

practice_lock.require()

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
GOOD = {"vault": "notes", "me": "sam", "desk": "porter", "inbox": "areas/shed/shed inbox.md", "code_folder": "areas/code", "work_label": "office",
        "folders": ["areas/code", "shed-projects"], "older": "old/diaries"}
COPIED = ("bin/private-guard", "bin/global-inbox", "tools/private_rules.py", "tools/at_home.py", "core/__init__.py", "core/settings.py")


class AtHome(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.copy = f"{self.home}/copy"
        for name in COPIED:
            os.makedirs(os.path.dirname(f"{self.copy}/{name}"), exist_ok=True)
            shutil.copy2(f"{ROOT}/{name}", f"{self.copy}/{name}")

    def values(self, given):
        with open(f"{self.copy}/tools/at_home.json", "w") as f:
            f.write(given if isinstance(given, str) else json.dumps(given))

    def guard(self, path):
        call = {"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": path}, "cwd": self.home}
        env = {"HOME": self.home, "PATH": "/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
        return subprocess.run([sys.executable, f"{self.copy}/bin/private-guard"], input=json.dumps(call), capture_output=True, text=True, env=env, timeout=60)

    def stops(self, given, *words):
        self.values(given)
        r = self.guard(f"{self.home}/notes/areas/a.md")  # not private: a guard that can't tell blocks this too
        self.assertEqual(r.returncode, 2, r.stdout)  # the one code that blocks whatever the settings say; another needs "onFailure": "block"
        for word in ("at_home.json", *words):
            self.assertIn(word, r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_good_values_guard_the_vault_they_name(self):
        self.values(GOOD)
        r = self.guard(f"{self.home}/notes/private/a.md")
        self.assertIn('"deny"', r.stdout, r.stderr)
        r = self.guard(f"{self.home}/notes/areas/a.md")
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_empty_or_unreadable(self):
        for text in ("", "   ", "{}", "[]", "null", "{not json"):
            with self.subTest(text=text):
                self.stops(text)
        self.values(GOOD)
        os.chmod(f"{self.copy}/tools/at_home.json", 0)
        r = self.guard(f"{self.home}/notes/areas/a.md")
        self.assertEqual(r.returncode, 2, r.stdout)

    def test_half_and_misspelt(self):
        for key in GOOD:
            with self.subTest(without=key):
                self.stops({k: v for k, v in GOOD.items() if k != key}, key)
        self.stops(dict(GOOD, vualt="notes"), "vualt")

    def test_wrong_type_or_a_value_that_would_guard_less(self):
        for key, value in (("vault", 1), ("vault", ""), ("vault", "."), ("vault", "/"), ("vault", "~"), ("vault", "a/../.."), ("vault", "/notes"), ("older", ""),
                           ("older", ".*"), ("desk", "a b"), ("desk", ["porter"]), ("me", None), ("folders", []), ("folders", "areas"), ("folders", [""]),
                           ("work_label", ""), ("code_folder", ""), ("inbox", False)):
            with self.subTest(key=key, value=value):
                self.stops(dict(GOOD, **{key: value}), key)

    def test_a_clone_on_a_mac_that_never_had_the_values_is_somebody_elses(self):
        other = f"{self.home}/other-mac"
        with open(f"{self.copy}/tools/at_home.py") as f:
            text = f.read()
        with open(f"{self.copy}/tools/at_home.py", "w") as f:
            f.write(text.replace("pwd.getpwuid(os.getuid()).pw_dir", repr(other)))
        os.remove(f"{self.copy}/tools/at_home.json") if os.path.exists(f"{self.copy}/tools/at_home.json") else None
        r = self.guard(f"{self.home}/notes/areas/a.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        for there in ("versions", "private-words.txt"):  # one that had them still stops
            with self.subTest(there):
                os.makedirs(f"{other}/.local/share/global-inbox")
                open(f"{other}/.local/share/global-inbox/{there}", "w").close()
                r = self.guard(f"{self.home}/notes/areas/a.md")
                self.assertEqual(r.returncode, 2, r.stdout)
                shutil.rmtree(other)

    def test_the_owners_mac_never_looks_like_somebody_elses(self):
        """With settings that read and ask for nothing, as the owner's are: a stranger's guard would let everything through."""
        other, data = f"{self.home}/other-mac", ".local/share/global-inbox"
        with open(f"{self.copy}/tools/at_home.py") as f:
            text = f.read()
        with open(f"{self.copy}/tools/at_home.py", "w") as f:
            f.write(text.replace("pwd.getpwuid(os.getuid()).pw_dir", repr(other)))
        os.makedirs(f"{self.home}/.config/gi")
        with open(f"{self.home}/.config/gi/settings.json", "w") as f:
            json.dump({"me": "sam", "vault": f"{self.home}/notes"}, f)
        note = f"{self.home}/notes/private/a.md"
        self.assertEqual((self.guard(note).returncode, self.guard(note).stdout), (0, ""))  # a stranger's
        os.makedirs(f"{other}/{data}/versions")
        for closed in (data, ".local/share"):  # a sandbox, or rights that changed: it can't be told what is there
            with self.subTest(closed=closed):
                os.chmod(f"{other}/{closed}", 0)
                self.addCleanup(lambda closed=closed: os.path.exists(f"{other}/{closed}") and os.chmod(f"{other}/{closed}", 0o755))
                code = self.guard(note).returncode
                os.chmod(f"{other}/{closed}", 0o755)
                self.assertEqual(code, 2)
        os.makedirs(f"{other}/.local/bin")
        os.symlink(f"{other}/{data}/versions/7/bin/global-inbox", f"{other}/.local/bin/global-inbox")
        os.rename(f"{other}/{data}", f"{other}/{data}-old")
        with self.subTest("its folder renamed: the command's link still says so"):
            self.assertEqual(self.guard(note).returncode, 2)
        os.remove(f"{other}/.local/bin/global-inbox")
        number = f"{self.home}/{data}/versions/7"
        shutil.copytree(self.copy, number)
        self.copy = number
        with self.subTest("a numbered copy without its values, run by another account"):
            self.assertEqual(self.guard(note).returncode, 2)

    def test_no_file_at_all(self):
        with open(f"{self.copy}/tools/at_home.py") as f:
            text = f.read()
        with open(f"{self.copy}/tools/at_home.py", "w") as f:
            f.write(text.replace('"at-home.json"', '"not-there.json"').replace("pwd.getpwuid(os.getuid()).pw_dir", repr(f"{self.home}/owner")))
        os.makedirs(f"{self.home}/owner/.local/share/global-inbox/versions")  # a Mac that had the values, whichever this test runs on; nothing beside the copy
        r = self.guard(f"{self.home}/notes/areas/a.md")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("not-there.json", r.stderr)

    def test_home_cannot_point_at_other_values(self):
        """A session can set HOME; the file is looked for in the account's own home folder."""
        os.makedirs(f"{self.home}/.local/share/global-inbox")
        with open(f"{self.home}/.local/share/global-inbox/at-home.json", "w") as f:
            json.dump(GOOD, f)
        self.values(GOOD)
        r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {self.copy + '/tools'!r}); import at_home; print(at_home.OUTSIDE)"],
                           capture_output=True, text=True, env={"HOME": self.home, "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(self.home, r.stdout)


if __name__ == "__main__":
    unittest.main()
