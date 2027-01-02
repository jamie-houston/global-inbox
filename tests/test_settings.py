"""Where things are comes from `~/.config/gi/settings.json` alone (criteria 4 and 6), in made-up homes:
nothing is built in, a missing setting is named, and the guard on private notes holds whatever the settings say."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from paths import NOTES, ROOT, SETTINGS
import practice_lock

practice_lock.require()
import at_home

GUARD = f"{ROOT}/bin/private-guard"
# what may still hold one: practice's own pattern, a skill's words (text reads no settings), and the values file a clone's tests make up
MAY = {"address": ("tools/practice_hermes.py",),
       "vault": ("skills/project/bin/test_launch.py", "tools/at_home.json", "tools/one_run.py"),
       "server folder": ()}
# by shape, so that no real address is written here: a home network's, a private network's, its name
LOOKS = {"address": r"(?<![\d.])(?:10\.0\.1|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+)\.\d+|\btail[0-9a-f]{6}\b", "vault": re.escape(NOTES), "server folder": r"/home/hermes/\.hermes/scripts"}


class NothingBuiltIn(unittest.TestCase):
    def test_no_address_vault_path_or_server_folder_is_left_in_the_macs_code(self):
        found = []
        for top in ("bin", "commands", "core", "adapters", "screens", "skills", "tools"):
            for folder, dirs, files in os.walk(f"{ROOT}/{top}"):
                dirs[:] = [d for d in dirs if d != "__pycache__"]
                for name in files:
                    path = os.path.relpath(os.path.join(folder, name), ROOT)
                    with open(f"{ROOT}/{path}", encoding="utf-8", errors="replace") as f:
                        text = f.read()
                    for what, pattern in LOOKS.items():
                        if path not in MAY[what] and not (what == "vault" and name.endswith(".md")) and re.search(pattern, text):
                            found.append(f"{path}: {what}")
        self.assertEqual(found, [])

    def test_the_guards_own_vault_comes_from_the_owners_file_and_no_setting(self):
        with open(f"{ROOT}/tools/at_home.py", encoding="utf-8") as f:
            text = f.read()
        self.assertIn('VAULT = _given["vault"]', text)
        self.assertNotRegex(text, r"import settings|settings\.get")  # no setting a session could change takes its place


class Home(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.vault = f"{self.home}/Documents/mynotes"
        self.put(f"{self.vault}/areas/x/proj/proj.md", "---\ntype: project\narea: x\nstatus: active\ntodoist-label: proj\n---\n")
        self.put(f"{self.vault}/areas/x/proj/proj inbox.md", "## FOR JORDY\n\n## FROM JORDY\n")
        self.put(f"{self.vault}/areas/x/proj/stories/README.md", "")
        self.env = {"HOME": self.home, "PATH": f"{os.environ['HOME']}/.local/bin:/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], "PYTHONDONTWRITEBYTECODE": "1",
                    practice_lock.MARK: "1"}

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def settings(self, *without, text=None, **more):
        given = json.loads(json.dumps(SETTINGS))
        for name in without:
            *up, last = name.split(".")
            at = given
            for part in up:
                at = at[part]
            del at[last]
        self.put(f"{self.home}/.config/gi/settings.json", json.dumps(dict(given, **more)) if text is None else text)

    def run_it(self, name, *args, **kw):
        r = subprocess.run([sys.executable, f"{ROOT}/{name}", *args], capture_output=True, text=True, env=self.env, timeout=60, cwd=self.home, **kw)
        return r.returncode, r.stdout, r.stderr

    def stops_naming(self, name, command, *args):
        code, out, err = self.run_it(command, *args)
        self.assertEqual(code, 1, out + err)
        self.assertIn(f"no `{name}` in ", err)
        self.assertNotIn("Traceback", err)


class Missing(Home):
    def test_without_vault_task_session_says_so_and_makes_no_folder_called_None(self):
        self.settings("vault")
        for args in (("projects",), ("cards",), ("ask", "proj", "--yesno", "Paint it?")):
            self.stops_naming("vault", "bin/task-session", *args)
        self.assertEqual(self.run_it("bin/gi", "status")[0], 0)  # and what needs no notes goes on
        self.assertEqual([p for p, dirs, files in os.walk(self.home) if "None" in p or "Unset" in p], [])

    def test_without_the_server_the_command_names_it_and_the_record_still_works(self):
        for name in ("server.hosts", "server.scripts"):
            with self.subTest(name=name):
                self.settings(name)
                self.stops_naming(name, "bin/task-session", "board")
                code, out, err = self.run_it("bin/task-session", "topics")
                self.assertEqual(code, 0, err)
                self.assertIn(f"no `{name}` in ", out)
                code, out, err = self.run_it("bin/task-session", "ask", "proj", "--yesno", f"Paint it {name}?")
                self.assertEqual(code, 0, err)
                self.assertIn("https://box.invalid:8444/#proj:", out)

    def test_without_page_a_card_is_filed_and_says_why_it_has_no_link(self):
        self.settings("page")
        code, out, err = self.run_it("bin/task-session", "ask", "proj", "--yesno", "Paint it?")
        self.assertEqual(code, 0, err)
        self.assertIn("asked as proj:", out)
        self.assertIn("(no link: no `page` in ", out)

    def test_the_link_is_the_settings_page_with_or_without_a_slash(self):
        for page in ("https://other.invalid:9", "https://other.invalid:9/"):
            self.settings(page=page)
            self.assertIn("https://other.invalid:9/#proj:", self.run_it("bin/task-session", "ask", "proj", "--yesno", f"{page}?")[1])

    def test_without_repos_folder_a_folder_for_a_session_is_not_guessed(self):
        self.settings("repos_folder")
        code = ("import importlib.machinery as m, importlib.util as u, sys; l = m.SourceFileLoader('ts', sys.argv[1]); s = u.spec_from_loader('ts', l); "
                "ts = u.module_from_spec(s); l.exec_module(ts); print(ts.folder_for({'folder': 'areas/x/proj'}))")
        r = subprocess.run([sys.executable, "-c", code, f"{ROOT}/bin/task-session"], capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("no `repos_folder` in ", r.stderr)

    def test_deskbot_goes_to_the_vault_or_says_it_has_none(self):
        os.makedirs(f"{self.home}/bin")
        shutil.copytree(f"{ROOT}/core", f"{self.home}/core", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(f"{ROOT}/bin/front-desk", f"{self.home}/bin/front-desk")
        os.makedirs(f"{self.home}/tools")
        shutil.copy2(f"{ROOT}/tools/at_home.py", f"{self.home}/tools/at_home.py")
        if os.path.exists(f"{ROOT}/tools/at_home.json"):  # a clone's made-up values
            shutil.copy2(f"{ROOT}/tools/at_home.json", f"{self.home}/tools/at_home.json")
        self.put(f"{self.home}/.claude/skills/project/bin/launch", "#!/bin/sh\npwd\n")
        os.chmod(f"{self.home}/.claude/skills/project/bin/launch", 0o755)
        os.symlink(f"{self.home}/bin/front-desk", f"{self.home}/deskbot")  # run by its link, as installed
        self.settings()
        r = subprocess.run(["sh", f"{self.home}/deskbot", "--from", "t1"], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.stdout.strip(), self.vault, r.stderr)
        self.settings("vault")
        r = subprocess.run(["sh", f"{self.home}/deskbot", "--from", "t1"], capture_output=True, text=True, env=self.env)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertIn("no `vault` in ", r.stderr)

    def test_route_and_launch(self):
        self.put(f"{self.vault}/{at_home.CODE_FOLDER}/proj/stories/README.md", "## CURRENT POSITION\nNext.\n")
        self.settings("vault")
        code, out, err = self.run_it("skills/project/bin/route", "proj")
        self.assertNotEqual(code, 0)
        self.assertIn("no `vault` in ", err)
        code = ("import importlib.machinery as m, importlib.util as u, sys; l = m.SourceFileLoader('l', sys.argv[1]); s = u.spec_from_loader('l', l); "
                "x = u.module_from_spec(s); l.exec_module(x); print(sorted(x.labels()))")
        for without, want, said in ((("vault",), "[]", True), ((), "['proj']", False)):
            self.settings(*without)
            r = subprocess.run([sys.executable, "-c", code, f"{ROOT}/skills/project/bin/launch"], capture_output=True, text=True, env=self.env)
            self.assertEqual((r.returncode, r.stdout.strip(), "no `vault` in " in r.stderr), (0, want, said), r.stderr)

    def test_global_inbox_check_calls_a_folder_that_is_not_there_broken(self):
        versions = f"{self.home}/.local/share/global-inbox/versions/9"
        self.put(f"{versions}/bin/global-inbox", "")
        os.makedirs(f"{self.home}/.local/bin")
        os.symlink(f"{versions}/bin/task-session", f"{self.home}/.local/bin/task-session")
        os.makedirs(f"{self.home}/src/jordy-porters/global-inbox")
        subprocess.run(["git", "init", "-q", f"{self.home}/src/jordy-porters/global-inbox"], check=True, capture_output=True, env=self.env)
        self.put(f"{self.home}/a-file", "")
        for name, given in (("vault", "~/noets"), ("repos_folder", "~/a-file")):
            with self.subTest(name=name):
                self.settings(repo=f"{self.home}/src/jordy-porters/global-inbox", **{name: given})
                code, out, err = self.run_it("bin/global-inbox", "check")
                self.assertEqual(code, 1, out + err)
                broken = [l for l in out.splitlines() if "which isn't a folder" in l]
                self.assertEqual([l.split("`")[1] for l in broken], [name], out + err)
                self.assertIn("BROKEN", broken[0])

    def test_global_inbox_check_names_each_missing_setting_and_its_other_commands_need_none(self):
        versions = f"{self.home}/.local/share/global-inbox/versions/9"
        repo = f"{self.home}/src/jordy-porters/global-inbox"
        self.put(f"{repo}/bin/task-session", "#!/bin/sh\n")
        git = ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x", "--no-verify"], ["tag", "mac-9"]):
            subprocess.run([*git, *args], check=True, capture_output=True, env=self.env)
        self.put(f"{versions}/bin/task-session", "#!/bin/sh\n")
        self.put(f"{versions}/bin/global-inbox", "")
        os.makedirs(f"{self.home}/.local/bin")
        os.symlink(f"{versions}/bin/task-session", f"{self.home}/.local/bin/task-session")
        for without in (("vault", "dashboard"), ("server.hosts", "server.scripts", "repos_folder", "page"), ("repo",)):
            self.settings(*without, **({} if "repo" in without else {"repo": repo}))
            code, out, err = self.run_it("bin/global-inbox", "check")
            self.assertEqual(code, 1, out + err)
            for name in SETTINGS_NAMES:
                self.assertEqual(f"BROKEN: no `{name}` in " in out, name in without, f"{name}\n{out}{err}")
            self.assertNotIn("Traceback", err)
        for weeks in (None, "", "2026-12-14", "2026-12-14..", "2026-12-14..2026-13-01"):  # without it Sunday's costs stop, and only their log says so
            self.settings(repo=repo, unusual_weeks=weeks)
            self.assertIn("BROKEN: no `unusual_weeks` in ", self.run_it("bin/global-inbox", "check")[1], weeks)
        for weeks in ("none", "2026-12-14..2026-12-27"):
            self.settings(repo=repo, unusual_weeks=weeks)
            self.assertNotIn("unusual_weeks", self.run_it("bin/global-inbox", "check")[1])
        os.remove(f"{self.home}/.config/gi/settings.json")
        code, out, err = self.run_it("bin/global-inbox", "versions")
        self.assertEqual(code, 0, out + err)


class Guard(Home):
    def setUp(self):
        super().setUp()
        self.vault = f"{self.home}/Documents/{NOTES}"  # the guard goes by the folder of the owner's own file, where there is one
        self.put(f"{self.vault}/private/Diary/a.md", "hall\n")
        self.other = f"{self.home}/notes"
        self.put(f"{self.other}/private/b.md", "hall\n")
        self.put(f"{self.other}/areas/a.md", "hall\n")

    def refused(self, tool, given, cwd=None):
        call = {"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "cwd": cwd or self.home}
        r = subprocess.run([sys.executable, GUARD], input=json.dumps(call), capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return '"deny"' in r.stdout

    def check(self, vault, also=False):
        """`vault`: today's private notes are refused and its other notes open; `also`: the other folder's private notes are refused too."""
        calls = (("Read", {"file_path": f"{vault}/private/Diary/a.md"}, None), ("Bash", {"command": f"cat '{vault}/private/Diary/a.md'"}, None),
                 ("Bash", {"command": "cat private/Diary/a.md"}, vault), ("Bash", {"command": f"grep -r hall {vault}"}, None),
                 ("Grep", {"pattern": "hall", "path": self.home}, None))
        for tool, given, cwd in calls:
            self.assertTrue(self.refused(tool, given, cwd), f"{tool} {given} opened")
        self.assertFalse(self.refused("Read", {"file_path": f"{vault}/areas/x/proj/proj.md"}))
        self.assertFalse(self.refused("Bash", {"command": "cat /etc/hosts; ls /tmp"}))
        self.assertEqual(self.refused("Read", {"file_path": f"{self.other}/private/b.md"}), also)
        self.assertEqual(self.refused("Bash", {"command": "cat private/b.md"}, self.other), also)

    def test_without_a_settings_file(self):
        self.check(self.vault)

    def test_without_vault_or_with_one_that_cant_be_used(self):
        self.settings("vault")
        self.check(self.vault)
        for vault in ("", None, 5, ["x"], {"a": 1}, "notes", "./notes", "/", "~", self.home, self.home + "/", os.path.dirname(self.home), "~/.."):
            with self.subTest(vault=vault):
                self.settings(vault=vault)
                self.check(self.vault)
        for text in ("", "{not json", "[]", "null", '"x"', "\udcff"):
            with self.subTest(text=text):
                self.settings(text=text.encode("utf-8", "surrogateescape").decode("utf-8", "replace"))
                self.check(self.vault)

    def test_a_setting_that_names_another_folder_adds_it_and_takes_nothing_away(self):
        for vault in ("~/notes", self.other + "/", "~/Documents/../notes"):
            with self.subTest(vault=vault):
                self.settings(vault=vault)
                self.check(self.vault, also=True)
                self.assertFalse(self.refused("Read", {"file_path": f"{self.other}/areas/a.md"}))

    def test_the_same_folder_spelled_otherwise_changes_nothing(self):
        for vault in ("~/Documents/mynotes".replace("mynotes", NOTES), "~/documents/Mynotes/", "~/nowhere"):
            with self.subTest(vault=vault):
                self.settings(vault=vault)
                self.check(self.vault)

    def test_at_home_no_setting_takes_the_guard_away(self):
        """`"private"` in the settings is for a Mac without tools/at_home.py."""
        self.assertTrue(os.path.isfile(f"{ROOT}/tools/at_home.py"))
        for text in ("{}", '{"private": false}', '{"private": null, "vault": "~/elsewhere"}', "", "{not json"):
            with self.subTest(text=text):
                self.settings(text=text)
                self.check(self.vault)

    def test_at_home_without_its_own_file_the_guard_blocks_every_call(self):
        """tools/at_home.py gone from the owner's copy (it has bin/global-inbox, which others never get) is damage, not somebody else's Mac."""
        copy = f"{self.home}/copy"
        for name in ("bin/private-guard", "bin/global-inbox", "tools/private_rules.py", "core/__init__.py", "core/settings.py"):
            os.makedirs(os.path.dirname(f"{copy}/{name}"), exist_ok=True)
            shutil.copy2(f"{ROOT}/{name}", f"{copy}/{name}")
        call = json.dumps({"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": f"{self.vault}/areas/x/proj/proj.md"}, "cwd": self.home})
        for text in ("{}", "", json.dumps(SETTINGS)):
            with self.subTest(text=text):
                self.settings(text=text)
                r = subprocess.run([sys.executable, f"{copy}/bin/private-guard"], input=call, capture_output=True, text=True, env=self.env, timeout=60)
                self.assertNotEqual(r.returncode, 0, r.stdout)  # "onFailure": "block"
                self.assertIn("at_home.py is missing", r.stderr)

    def test_a_setting_that_is_a_link_guards_the_folder_behind_it_too(self):
        os.symlink(self.other, f"{self.home}/lo")
        self.settings(vault="~/lo")
        self.check(self.vault, also=True)
        self.assertTrue(self.refused("Read", {"file_path": f"{self.home}/lo/private/b.md"}))
        self.assertFalse(self.refused("Read", {"file_path": f"{self.other}/areas/a.md"}))

    def test_a_setting_written_with_the_data_volume_guards_the_short_path_too(self):
        self.settings(vault=f"/System/Volumes/Data{self.other}")
        self.check(self.vault, also=True)

    def test_todays_vault_as_a_link_is_guarded_behind_it_and_a_link_to_home_is_no_vault(self):
        behind = f"{self.home}/synced"
        os.rename(self.vault, behind)
        os.symlink(behind, self.vault)
        os.symlink(self.home, f"{self.home}/all")
        self.settings(vault="~/all")
        self.assertTrue(self.refused("Read", {"file_path": f"{behind}/private/Diary/a.md"}))
        self.assertTrue(self.refused("Read", {"file_path": f"{self.vault}/private/Diary/a.md"}))
        self.assertFalse(self.refused("Bash", {"command": "cat /etc/hosts; ls /tmp"}))

    def test_another_package_named_core_does_not_stop_the_guard(self):
        self.put(f"{self.home}/theirs/core/__init__.py", "")
        self.env["PYTHONPATH"] = f"{self.home}/theirs"
        self.check(self.vault)

    def test_what_came_back_from_the_other_folder_turns_a_session_private(self):
        self.settings(vault="~/notes")
        for where in (self.vault, self.other):
            call = {"session_id": f"s-{os.path.basename(where)}", "hook_event_name": "PostToolUse", "tool_name": "Bash",
                    "tool_input": {"command": "sh find.sh"}, "tool_response": {"stdout": "private/b.md:3:hall"}, "cwd": where}
            r = subprocess.run([sys.executable, GUARD], input=json.dumps(call), capture_output=True, text=True, env=self.env, timeout=60)
            self.assertIn("counts as private", r.stdout, where + r.stderr)


SETTINGS_NAMES = ("vault", "repos_folder", "server.hosts", "server.scripts", "dashboard", "page", "repo")


if __name__ == "__main__":
    unittest.main()
