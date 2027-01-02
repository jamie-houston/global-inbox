"""The one list of settings (core/settings_list.py): that none is read which it lacks, what is told after an update, and what the screen may write.
Made-up homes and settings only."""
import ast
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from paths import ROOT
import practice_lock
import test_news_mac
from adapters import jobs_mac, news_mac
from core import settings, settings_list, starts

practice_lock.require()

# --- the settings the code reads ---------------------------------------------------------------------------------------------------------

# Who opens the settings file, or names it. A new one fails here: add the ways it reads a name to `PATTERNS`, then add it.
READERS = {
    "adapters/agent_antigravity.py", "adapters/agent_devin.py", "adapters/own_tasks.py", "adapters/local_page_mac.py",
    "adapters/shared_mac.py",
    "bin/front-desk", "bin/gi", "bin/global-inbox", "bin/items", "bin/task-session",
    "commands/cmd_person.py", "commands/cmd_room.py", "commands/cmd_views.py",
    "core/personality.py", "core/settings.py", "core/settings_list.py", "core/sources.py",
    "screens/email-review/lib.js", "screens/email-review/main.js", "screens/task-list/jobs.js", "screens/task-list/lib.js",
    "screens/task-list/link.js", "screens/task-list/main.js", "screens/tasks/lib.js", "screens/tasks/main.js",
    "share/install.py", "skills/project/bin/launch", "tools/practice_hermes.py", "tools/rehearse.py", "tools/move_rehearsal.py",
    "tools/github_run.py", "tools/hermes-apply", "tools/room_change.py",  # they name the file, and read no setting
}
MENTIONS = re.compile(r"settings\.file\(\)|settings\.json|settings\.py\b|\bSETTINGS\b")
NOT_OURS = {"hooks", "permissions", "env", "enabledPlugins", "skillOverrides", "command", "SessionStart", "NAME"}  # keys of Claude's own settings, and the word in a usage line
NAME = r"([A-Za-z_]+)"
PATTERNS = [  # (where, what a read looks like)
    (r"", rf"\b(?:\w*settings)\.(?:get|value|under)\(\s*f?[\"']{NAME}"),
    (r"", rf"\bsettings\(\)\.get\([\"']{NAME}"),
    (r"", rf"settings\.py\"?\s+{NAME}"),  # a shell script
    (r"", rf"settings\.file\(\)\)\)(?:\.get\(|\[)[\"']{NAME}"),
    (r"", rf"[\"']settings\.json[\"']\)\)\)\.get\([\"']{NAME}"),
    (r"^core/settings\.py$", rf"\b(?:get|value|under)\(\s*f?\"{NAME}"),
    (r"^core/settings\.py$", rf"given(?:\.get\(|\[)\"{NAME}"),
    (r"^core/settings\.py$", rf"json\.load\(f\)\.get\(\"{NAME}"),
    (r"^core/settings\.py$", rf"\"{NAME}\" (?:not )?in given"),
    (r"^core/sources\.py$", rf"given = given\.get\(\"{NAME}"),
    (r"^(bin/gi|core/worker\.py)$", rf"\b(?:s|self\.settings|at_settings)(?:\.get\(|\[)[\"']{NAME}"),
    (r"^screens/", rf"\bsetting\(.*,\s*\"{NAME}\"\)"),
    (r"^screens/", rf"JSON\.parse\(text\)\??\.{NAME}"),
    (r"^screens/", rf"\baddress\(\"{NAME}\"\)"),
]


def code():
    """(name, text) of every file of the code, a link once: a run's copy has files in their place."""
    had = set()
    for top in ("adapters", "ask", "bin", "commands", "core", "room", "screens", "share", "skills", "sources", "tools", "install.sh"):
        top = f"{ROOT}/{top}"
        files = [top] if os.path.isfile(top) else [f"{d}/{n}" for d, _, names in sorted(os.walk(top)) for n in names]
        for path in files:
            if os.path.islink(path) or path.endswith((".md", ".txt", ".pyc", ".png", ".svg")) or "__pycache__" in path or "/test_" in path:
                continue
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
            if text not in had:
                had.add(text)
                yield os.path.relpath(path, ROOT), text


def read_in_code():
    """{setting: a file that reads it}"""
    found = {}
    for name, text in code():
        for where, what in PATTERNS:
            if re.search(where, name):
                for got in re.findall(what, text):
                    if got not in NOT_OURS:
                        found.setdefault(got, name)
    for got in (*settings.FOLDERS, *settings.ADDRESSES, *settings.AWAY, *(n.split(".")[0] for n in settings.NEEDED)):
        found.setdefault(got, "core/settings.py")
    return found


class Listed(unittest.TestCase):
    def test_no_setting_is_read_that_the_list_lacks(self):
        listed = {s["name"] for s in settings_list.SETTINGS}
        self.assertEqual({k: v for k, v in read_in_code().items() if k not in listed}, {}, "add these to core/settings_list.py and docs/install.md")

    def test_the_patterns_see_the_kinds_of_read_there_are(self):
        found = read_in_code()
        for name in ("vault", "sources", "tasks", "local_page", "private", "project_folders", "machine", "may_go", "page", "dashboard", "launcher"):
            self.assertIn(name, found)

    def test_who_reads_the_file_itself_is_known(self):
        self.assertEqual({name for name, text in code() if MENTIONS.search(text)} - READERS, set())

    def test_the_defaults_are_those_the_code_has(self):
        with open(f"{ROOT}/bin/gi", encoding="utf-8") as f:
            has = ast.literal_eval(re.search(r"^DEFAULTS = (\{.*\})$", f.read(), re.M)[1])
        listed = {s["name"]: s["default"] for s in settings_list.SETTINGS}
        has.pop("agent")  # core/ names no agent: a new default there isn't told
        self.assertEqual({name: listed.get(name, "not in the list") for name in has}, has)
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"GI_CONFIG": d}):
            with open(f"{d}/settings.json", "w", encoding="utf-8") as f:
                f.write("{}")
            self.assertEqual((settings.local_page(), settings.tasks(), not settings.no_private(), settings.at_once(starts.MOST)), (listed["local_page"], listed["tasks"], listed["private"], listed["at_once"]))
            self.assertEqual({n: settings.get(n) for n in listed if n not in has and n not in ("local_page", "private", "agent", "at_once")},
                             {n: v for n, v in listed.items() if n not in has and n not in ("local_page", "private", "agent", "at_once")})

    def test_how_many_at_once_is_a_number_from_1_to_9(self):
        self.assertEqual([v for v, _ in settings_list.AT_ONCE], list(range(1, starts.NO_LIMIT + 1)))
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"GI_CONFIG": d}):
            for given, counts in ((1, 1), (9, 9), (0, 2), (10, 2), (True, 2), ("3", 2), (2.5, 2)):
                with open(f"{d}/settings.json", "w", encoding="utf-8") as f:
                    json.dump({"at_once": given}, f)
                self.assertEqual(settings.at_once(starts.MOST), counts, given)

    def test_every_name_is_in_the_install_page(self):
        with open(f"{ROOT}/docs/install.md", encoding="utf-8") as f:
            text = f.read()
        self.assertEqual([s["name"] for s in settings_list.SETTINGS if not re.search(rf"[`\"]{s['name']}[`\"]", text)], [])

    def test_only_these_are_written_from_the_screen(self):
        """What runs a program, names a folder or a server, or widens what an agent may see or do is never one of them, but for `front_desk`."""
        self.assertEqual({s["name"] for s in settings_list.SETTINGS if s["screen"]}, {"local_page", "tasks", "at_once", "front_desk"})
        for s in settings_list.SETTINGS:
            self.assertEqual(bool(s["values"]), s["screen"], s["name"])
            self.assertTrue(s["what"] and s["kind"] and s["holds"] and s["where"] in ("both", "server", "alone"), s["name"])
            self.assertTrue(s["screen"] or s["add"], s["name"])


class Every(unittest.TestCase):
    """All that counts on this computer, as the screen and `task-session setting` say it."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "AI_AGENT", "CODEX_THREAD_ID")}
        for patch in (mock.patch.dict(os.environ, {**env, "GI_CONFIG": self.folder}, clear=True),
                      mock.patch.object(settings_list.news_mac, "made", lambda: f"{self.folder}/made")):
            patch.start()
            self.addCleanup(patch.stop)
        self.file = f"{self.folder}/settings.json"

    def write(self, text):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text)

    def text(self):
        with open(self.file, encoding="utf-8") as f:
            return f.read()

    def rows(self):
        return {r["name"]: r for g in settings_list.every()["groups"] for r in g["rows"]}

    def press(self, name, shown, value):
        return settings_list.press(f"mac-setting-turn-{name}", json.dumps([shown, value]))

    def test_every_name_is_in_one_group(self):
        grouped = [n for _, names in settings_list.GROUPS for n in names]
        self.assertEqual(sorted(grouped), sorted(s["name"] for s in settings_list.SETTINGS))

    def test_a_mac_without_a_server_is_shown_what_counts_there(self):
        self.write('{"vault": "~/notes", "sources": {"orchard": {"run": "x", "token": "made-up"}}}')
        rows = self.rows()
        self.assertNotIn("page", rows)
        self.assertEqual((rows["vault"]["now"], rows["vault"]["add"]), ("~/notes", ""))
        self.assertEqual(rows["sources"]["now"], "orchard")
        self.assertNotIn("made-up", json.dumps(settings_list.every()))
        self.assertEqual([(c["label"], c["on"]) for c in rows["front_desk"]["choices"]], [("Off", True), ("On", False)])
        self.assertEqual([c["on"] for c in rows["local_page"]["choices"]], [True, False])

    def test_the_front_desk_is_switched_by_a_press_and_a_name_of_ones_own_counts_as_on(self):
        self.write('{"vault": "~/notes"}')
        self.assertEqual(self.press("front_desk", None, "desk"), (200, "Saved"))
        self.assertEqual(json.loads(self.text()), {"vault": "~/notes", "front_desk": "desk"})
        row = self.rows()["front_desk"]
        self.assertEqual((row["now"], [c["on"] for c in row["choices"]]), ("On", [False, True]))
        self.assertEqual(self.press("front_desk", row["shown"], None), (200, "Saved"))
        self.assertEqual(json.loads(self.text()), {"vault": "~/notes"})
        self.write('{"vault": "~/notes", "front_desk": "pip"}')
        row = self.rows()["front_desk"]
        self.assertEqual((row["now"], [c["on"] for c in row["choices"]]), ("On", [False, True]))
        self.assertEqual(self.press("front_desk", row["shown"], None), (200, "Saved"))
        self.assertEqual(json.loads(self.text()), {"vault": "~/notes"})

    def test_no_session_switches_the_front_desk_on(self):
        self.write('{"vault": "~/notes"}')
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
            self.assertEqual(self.press("front_desk", None, "desk")[0], 403)
        self.assertEqual(self.text(), '{"vault": "~/notes"}')

    def test_nothing_of_a_server_is_said(self):
        self.write('{"server": {"hosts": ["sam@made.up"]}, "dashboard": "https://made.up:1"}')
        self.assertNotIn("made.up", json.dumps(settings_list.every()))
        self.assertEqual(self.rows()["dashboard"]["now"], "set")
        self.assertNotIn("local_page", self.rows())

    def test_what_isnt_followed_or_cant_be_written_has_no_switch(self):
        self.write('{"server": {}, "local_page": true, "tasks": "local", "ask": "made.up", "waits": "/made.up", "page_title": "made.up"}')
        rows = self.rows()
        for name in ("local_page", "tasks"):
            self.assertEqual((rows[name]["now"], rows[name]["choices"], rows[name]["add"]), ("not followed on a Mac with a server", [], ""))
        self.assertNotIn("made.up", json.dumps(settings_list.every()))
        self.write('{"tasks": null}')  # a name in the file, so no press that says "not set" gets through
        self.assertEqual(self.rows()["tasks"]["choices"], [])

    def test_odd_layout_and_notes_in_the_file_stay(self):
        for before, after in (
                ('\n{ "_why" : "a \\"tasks\\": {note}" ,\r\n\t"tasks":"local" , "x": {"tasks": "local"},\r\n\r\n "me":"s\u00e4m" }\n\n',
                 '\n{ "_why" : "a \\"tasks\\": {note}" , "x": {"tasks": "local"},\r\n\r\n "me":"s\u00e4m" }\n\n'),
                ('{\n  "tasks": "local",\n  "_why": "note"\n}', '{\n  "_why": "note"\n}')):
            with open(self.file, "w", encoding="utf-8", newline="") as f:
                f.write(before)
            self.assertEqual(self.press("tasks", "local", None), (200, "Saved"))
            with open(self.file, encoding="utf-8", newline="") as f:
                self.assertEqual(f.read(), after)

    def test_a_switch_goes_on_and_off_again_and_the_rest_stays(self):
        self.write('{\n  "me":  "sam",\n  "local_page": false\n}\n')
        self.assertEqual(self.press("local_page", False, True), (200, "Saved"))
        self.assertEqual(self.text(), '{\n  "me":  "sam",\n  "local_page": true\n}\n')
        self.assertEqual(self.press("local_page", True, False), (200, "Saved"))
        self.assertEqual(self.text(), '{\n  "me":  "sam",\n  "local_page": false\n}\n')

    def test_a_choice_of_nothing_takes_the_line_out(self):
        for before in ('{"tasks": "local", "me": "sam"}', '{"me": "sam", "tasks": "local"}'):
            self.write(before)
            self.assertEqual(self.press("tasks", "local", None), (200, "Saved"))
            self.assertEqual(json.loads(self.text()), {"me": "sam"}, before)
        self.write('{"tasks": "local"}')
        self.assertEqual(self.press("tasks", "local", None)[0], 200)
        self.assertEqual(json.loads(self.text()), {})

    def test_what_changed_since_it_was_shown_is_not_written_over(self):
        self.write('{"local_page": true}')
        for shown in (None, False):
            self.assertEqual(self.press("local_page", shown, False)[0], 409)
        self.assertEqual(self.text(), '{"local_page": true}')

    def test_a_value_it_cant_be_is_left_alone(self):
        self.write('{"local_page": "yes"}')
        self.assertEqual(self.rows()["local_page"]["choices"], [])
        self.assertEqual(self.press("local_page", "yes", True)[0], 409)

    def test_a_file_that_doesnt_read_is_said(self):
        self.write("{")
        self.assertIsNone(settings_list.every()["groups"])

    def command(self, *args, **env):
        return subprocess.run([sys.executable, "-B", f"{ROOT}/bin/task-session", "setting", *args], capture_output=True, text=True, timeout=60,
                              env={**os.environ, **env})

    def test_the_command_lists_changes_and_refuses(self):
        self.write('{"me": "sam"}')
        got = self.command()
        self.assertIn("local_page: off.", got.stdout, got.stderr)
        self.assertEqual(self.command("local_page", "on").stdout.strip(), "Saved")
        self.assertIs(json.loads(self.text())["local_page"], True)
        got = self.command("vault", "/tmp")
        self.assertEqual(got.returncode, 1)
        self.assertIn('"vault": "FOLDER"', got.stderr)
        self.assertEqual(self.command("no_such").returncode, 1)
        got = self.command("local_page", "off", CLAUDECODE="1")
        self.assertEqual(got.returncode, 1)
        self.assertIs(json.loads(self.text())["local_page"], True)

    def test_the_sample_names_what_is_there_and_switches_no_server_on(self):
        with open(f"{ROOT}/share/settings.example.json", encoding="utf-8") as f:
            sample = json.load(f)
        names = set(sample) - {"_read_me"}
        self.assertEqual(names, {s["name"] for s in settings_list.SETTINGS if s["where"] != "server"} - {"private"})
        self.assertFalse(names & set(settings.AWAY))
        self.assertTrue(sample["sources"]["local"]["keep"], "`tasks` needs it")


# --- what is told and what is written ----------------------------------------------------------------------------------------------------

def made_up(name, default=None, screen=False, where="both", values=()):
    return {"name": name, "what": f"what {name} does", "kind": "switch" if screen else "text", "default": default, "holds": "off",
            "where": where, "screen": screen, "values": list(values), "add": f'"{name}": "..."', "note": ""}


SWITCH = ((False, "Off"), (True, "On"))
OLD = [made_up("me", "me"), made_up("local_page", False, True, "alone", SWITCH)]
NEW = [*OLD, made_up("lamps", False, True, "both", SWITCH), made_up("orchard")]


class Home(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        env = mock.patch.dict(os.environ, {"HOME": self.home})
        env.start()
        self.addCleanup(env.stop)
        for k in ("GI_CONFIG", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "AI_AGENT", "CODEX_THREAD_ID", "CURSOR_AGENT", "ANTIGRAVITY_CONVERSATION_ID",
                  "GI_JOB", "CHISEL_SESSION_DB", "DEVIN_TRACEPARENT", "DEVIN_PROJECT_DIR"):
            os.environ.pop(k, None)
        self.path = f"{self.home}/.config/gi/settings.json"
        os.makedirs(os.path.dirname(self.path))
        self.write({})

    def write(self, given):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(given if isinstance(given, str) else json.dumps(given))

    def text(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def version(self, entries):
        """An update to a version with these settings."""
        patch = mock.patch.object(settings_list, "SETTINGS", entries)
        patch.start()
        self.addCleanup(patch.stop)

    def names(self):
        return [r["name"] for r in settings_list.fresh()]

    def press(self, ident, do):
        return settings_list.press(ident, do)

    def choose(self, name, value, shown=None):
        return self.press(f"mac-setting-{name}", json.dumps([shown, value]))


class Told(Home):
    def test_the_first_look_fills_the_file_and_asks_nothing(self):
        self.version(NEW)
        self.assertEqual(self.names(), [])
        self.assertIsNone(settings_list.line())

    def test_a_new_one_is_told_chosen_and_not_asked_again(self):
        self.write({"vault": "made-up-notes"})
        self.version(OLD)
        self.assertEqual(self.names(), [])
        self.version(NEW)
        self.assertEqual(self.names(), ["lamps", "orchard"])
        got = settings_list.line()
        self.assertEqual((got["head"], got["said"]), ("2 new settings", "what lamps does, and 1 more"))
        self.assertEqual(got["act"], [["choose", "Choose"], ["later", "Put off"]])
        self.assertEqual(self.choose("lamps", True)[0], 200)
        self.assertEqual(json.loads(self.text()), {"vault": "made-up-notes", "lamps": True})
        self.assertEqual(self.names(), ["orchard"])
        self.assertEqual(self.press("mac-setting-orchard", "got")[0], 200)
        self.assertEqual(self.names(), [])
        self.assertIsNone(settings_list.line())

    def test_choosing_what_holds_already_ends_the_asking(self):
        self.version(OLD)
        self.names()
        self.version(NEW)
        self.assertEqual(self.choose("lamps", False)[0], 200)
        self.assertEqual(self.names(), ["orchard"])

    def test_one_added_by_hand_is_not_asked_about(self):
        self.version(OLD)
        self.names()
        self.write({"orchard": "a-secret-value", "lamps": False})
        self.version(NEW)
        self.assertEqual(self.names(), [])
        self.write({})
        self.assertEqual(self.names(), [], "taken out again by hand: it was seen")

    def test_a_changed_default(self):
        self.version(NEW)
        self.names()
        changed = [made_up("me", "the owner"), *NEW[1:]]
        self.version(changed)
        row, = settings_list.fresh()
        self.assertEqual((row["name"], row["head"], row["was"]), ("me", "changed", "me"))
        self.assertIn("the owner", row["now"])
        self.assertEqual(settings_list.line()["head"], "1 setting has a new default")

    def test_a_changed_default_leaves_a_value_of_ones_own_alone(self):
        self.version(NEW)
        self.write({"me": "sam"})
        self.names()
        self.version([made_up("me", "the owner"), *NEW[1:]])
        self.assertEqual(self.names(), [])
        self.assertEqual(json.loads(self.text()), {"me": "sam"})

    def test_two_updates_before_one_look(self):
        self.version(OLD)
        self.names()
        self.version([*OLD, made_up("lamps")])
        self.version(NEW)
        self.assertEqual(self.names(), ["lamps", "orchard"])

    def test_a_setting_that_went_is_not_told(self):
        self.version(OLD)
        self.names()
        self.version(NEW)
        self.assertEqual(self.names(), ["lamps", "orchard"])
        self.version(OLD)
        self.assertEqual(self.names(), [])
        self.assertIsNone(settings_list.line())

    def test_put_off_the_line_goes_and_settings_keeps_it_until_another_comes(self):
        self.version(OLD)
        self.names()
        self.version(NEW)
        self.assertEqual(self.press(settings_list.ID, "later"), (200, "Put off"))
        self.assertIsNone(settings_list.line())
        self.assertEqual(self.names(), ["lamps", "orchard"])
        self.version([*NEW, made_up("pond")])
        self.assertEqual(settings_list.line()["head"], "3 new settings")

    def test_one_for_the_other_kind_of_mac_is_not_told(self):
        self.version(OLD)
        self.names()
        self.version([*OLD, made_up("for_alone", where="alone"), made_up("for_server", where="server")])
        self.assertEqual(self.names(), ["for_alone"])
        self.write({"server": {}})
        self.assertEqual(self.names(), ["for_server"], "a Mac with a server is told too")

    def test_settings_that_dont_read_say_nothing_and_spoil_nothing(self):
        self.version(OLD)
        self.names()
        self.version(NEW)
        self.write("{ not json")
        self.assertEqual(settings_list.fresh(), [])
        self.assertIsNone(settings_list.line())
        self.write({})
        self.assertEqual(self.names(), ["lamps", "orchard"])

    def test_the_kept_file_holds_no_value_of_the_persons(self):
        self.version(NEW)
        self.write({"me": "a-private-name", "orchard": "a-secret-value"})
        self.names()
        with open(settings_list.state_file(), encoding="utf-8") as f:
            kept = f.read()
        self.assertNotIn("a-private-name", kept)
        self.assertNotIn("a-secret-value", kept)

    def test_the_line_of_an_update_says_it_too(self):
        self.version(OLD)
        self.names()
        done = news_mac.told("done", "Updated: 3 things new", "A title", act=[["ok", "OK"]])
        self.assertEqual(settings_list.with_line(done), done)
        self.version([*OLD, made_up("lamps")])
        got = settings_list.with_line(done)
        self.assertEqual((got["id"], got["head"], got["said"]), (done["id"], "Updated. 1 new setting", "A title"))
        self.assertEqual(got["act"], [["choose", "Choose"], ["ok", "OK"]])
        self.assertEqual(settings_list.with_line(None)["id"], settings_list.ID)
        self.press(settings_list.ID, "later")
        self.assertEqual(settings_list.with_line(done), done, "put off: another update that brings none doesn't tell it again")
        self.press("mac-setting-lamps", "got")
        self.version(NEW)
        other = news_mac.told("new", "A new version of Overview: 1 thing new", "A title")
        self.assertEqual(settings_list.with_line(other), other, "an update that waits comes first")


class Written(Home):
    def setUp(self):
        super().setUp()
        self.version(OLD)
        self.names()
        self.version(NEW)

    def refused(self, got, words):
        before = self.text() if os.path.exists(self.path) else None
        self.assertEqual(got[0], 409 if "Only you" not in got[1] else 403, got)
        self.assertIn(words, got[1])
        self.assertEqual(self.text() if os.path.exists(self.path) else None, before)

    def test_an_ai_session_is_refused(self):
        for mark in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CURSOR_AGENT", "GI_JOB"):
            with mock.patch.dict(os.environ, {mark: "1"}):
                for do in (self.choose("lamps", True), self.press("mac-setting-orchard", "got"), self.press(settings_list.ID, "later")):
                    self.assertEqual(do[0], 403, mark)
        self.assertEqual(self.text(), "{}")
        self.assertEqual(self.names(), ["lamps", "orchard"])

    def test_only_what_the_list_allows(self):
        for name, value in (("orchard", "x"), ("sources", {}), ("launcher", "/bin/sh"), ("cleared", ["devin"]), ("no_such", True)):
            self.assertEqual(self.choose(name, value)[0], 409, name)
        for value in ("yes", 1, None, ["x"]):
            self.assertEqual(self.choose("lamps", value)[0], 409, value)
        for do in ("true", "[true]", "not json", "[1, 2, 3]"):
            self.assertEqual(self.press("mac-setting-lamps", do)[0], 409, do)
        self.assertEqual(self.text(), "{}")

    def test_not_where_it_doesnt_apply(self):
        self.write({"server": {}})
        self.assertEqual(self.choose("local_page", True)[0], 409)

    def test_what_changed_since_it_was_shown_is_not_written_over(self):
        self.write({"lamps": True})
        self.refused(self.choose("lamps", False, shown=None), "changed")

    def test_a_file_that_doesnt_read_is_never_written(self):
        for text in ("{ not json", "[1]", '{"me": "a", "me": "b"}', "\ufeff{}"):
            self.write(text)
            self.refused(self.choose("lamps", True), "doesn't read")
        os.remove(self.path)
        self.refused(self.choose("lamps", True), "doesn't read")
        self.assertFalse(os.path.exists(self.path))

    def test_whole_or_not_at_all(self):
        self.write({"vault": "made-up-notes"})
        before = self.text()
        with mock.patch("os.replace", side_effect=OSError("no room")):
            self.assertEqual(self.choose("lamps", True)[0], 409)
        self.assertEqual(self.text(), before)
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["settings.json"])
        self.assertEqual(self.names(), ["lamps", "orchard"], "not chosen, so still asked")

    def test_a_link_stays_a_link_and_the_mode_stays(self):
        kept = f"{self.home}/dotfiles/gi.json"
        os.makedirs(os.path.dirname(kept))
        os.rename(self.path, kept)
        os.symlink(kept, self.path)
        os.chmod(kept, 0o600)
        self.assertEqual(self.choose("lamps", True)[0], 200)
        self.assertTrue(os.path.islink(self.path))
        self.assertEqual(stat.S_IMODE(os.stat(kept).st_mode), 0o600)
        self.assertEqual(json.loads(self.text()), {"lamps": True})

    def test_the_value_that_means_none_writes_nothing_and_ends_the_asking(self):
        self.version([*OLD, made_up("tasks", None, True, "alone", ((None, "Off"), ("local", "On this Mac")))])
        self.write('{"me":   "sam"}')
        self.assertEqual(self.choose("tasks", None)[0], 200)
        self.assertEqual(self.text(), '{"me":   "sam"}')
        self.assertEqual(self.names(), [])

    def test_a_name_that_is_in_the_file_is_never_written_over(self):
        for theirs in (True, False, None, "x"):
            self.write({"lamps": theirs})
            for shown in (None, theirs):
                for value in (True, False):
                    self.refused(self.choose("lamps", value, shown=shown), "")

    def test_every_other_letter_of_the_file_stays(self):
        line = '"lamps": true'
        for before, after in (
            ('{\n    "b": {"x": [1, 2]},\n\n    "odd_name": 1.10,\n    "a": "\\u00e9é"\n}', '{\n    "b": {"x": [1, 2]},\n\n    "odd_name": 1.10,\n    "a": "\\u00e9é",\n    %s\n}'),
            ('{"b": 1, "a": {"c": 2}}\n\n', '{"b": 1, "a": {"c": 2}, %s}\n\n'),
            ('{\r\n\t"b": "}"\r\n}\r\n', '{\r\n\t"b": "}",\r\n\t%s\r\n}\r\n'),
            ("{}\n", "{\n  %s\n}\n"), ("{\n}\n", "{\n  %s\n}\n"),
        ):
            with open(self.path, "wb") as f:
                f.write(before.encode())
            self.assertEqual(self.choose("lamps", True)[0], 200, before)
            with open(self.path, "rb") as f:
                self.assertEqual(f.read().decode(), after % line)

    def test_a_file_with_comments_is_left_alone(self):
        self.write('{\n  // mine\n  "me": "sam"\n}')
        self.refused(self.choose("lamps", True), "doesn't read")

    def test_one_that_changes_in_the_same_moment_is_left_as_it_became(self):
        real = os.fsync

        def other(fd):
            real(fd)
            self.write({"me": "typed just now"})

        with mock.patch("os.fsync", other):
            got = self.choose("lamps", True)
        self.assertEqual((got[0], json.loads(self.text())), (409, {"me": "typed just now"}), got)
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["settings.json"])
        self.assertEqual(self.names(), ["lamps", "orchard"])

    def test_a_read_only_file_is_left_alone(self):
        os.chmod(self.path, 0o400)
        self.refused(self.choose("lamps", True), "read-only")

    def test_two_presses_at_once_both_hold(self):
        many = [made_up(f"lamp_{'abcdefgh'[n]}", False, True, "both", SWITCH) for n in range(8)]
        self.version([*NEW, *many])
        threads = [threading.Thread(target=self.choose, args=(s["name"], True)) for s in many]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(json.loads(self.text()), {s["name"]: True for s in many})

    def test_where_what_was_seen_cant_be_kept_it_says_so(self):
        made = news_mac.made()
        os.chmod(made, 0o500)
        self.addCleanup(os.chmod, made, 0o700)
        os.remove(f"{made}/settings.lock") if os.access(made, os.W_OK) else os.chmod(f"{made}/settings.lock", 0o400)
        for got in (self.choose("lamps", True), self.press("mac-setting-orchard", "got"), self.press(settings_list.ID, "later")):
            self.assertEqual(got[0], 409)
            self.assertIn("can't be written", got[1])
        self.assertEqual(self.text(), "{}")

    def test_the_press_comes_through_the_jobs(self):
        self.assertEqual(jobs_mac.press("mac-setting-lamps", "[null, true]", None)[0], 200)
        self.assertEqual(json.loads(self.text()), {"lamps": True})
        self.assertEqual(jobs_mac.press(settings_list.ID, "later", None)[0], 200)

    def test_gi_says_the_line_and_takes_the_press(self):
        self.write({"me": "sam"})
        os.remove(settings_list.state_file())

        def gi(*args):
            env = {**os.environ, "GI_STATE": f"{self.home}/state"}
            got = subprocess.run([sys.executable, "-B", f"{ROOT}/bin/gi", "jobs", "--json", *args], capture_output=True, text=True, env=env, check=True)
            return json.loads(got.stdout)

        self.assertNotIn("news", gi())  # the first look fills the file
        with open(settings_list.state_file(), encoding="utf-8") as f:
            kept = json.load(f)
        del kept["seen"]["local_page"]  # as after an update that brought it
        with open(settings_list.state_file(), "w", encoding="utf-8") as f:
            json.dump(kept, f)
        self.assertEqual(gi()["news"]["head"], "1 new setting")
        self.assertTrue(gi("--press", "mac-setting-local_page", "[null, false]")["ok"])
        self.assertNotIn("news", gi())


class Done(unittest.TestCase):
    """Done when: a made-up Mac updates to a version with a new setting, is told, chooses, and isn't asked again."""
    setUp, git, put, release = test_news_mac.News.setUp, test_news_mac.News.git, test_news_mac.News.put, test_news_mac.News.release

    def test_update_told_choose_not_asked_again(self):
        def of(name):
            with open(f"{ROOT}/{name}", encoding="utf-8") as f:
                return f.read()

        listing = of("core/settings_list.py")
        copied = ("core/settings.py", "core/share_list.py", "adapters/news_mac.py", "adapters/person.py")
        self.release({"share/list.txt": "core/*.py\n", "core/__init__.py": "", "core/computer.py": "", "adapters/__init__.py": "",
                      "core/settings_list.py": listing, **{name: of(name) for name in copied}})
        self.git(self.clone, "pull", "--quiet", "--ff-only")

        def look(*args):
            env = {k: v for k, v in os.environ.items() if k not in ("GI_CONFIG", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "AI_AGENT", "CODEX_THREAD_ID")}
            run = "import json,sys; from core import settings_list as l; print(json.dumps(l.press(*sys.argv[1:]) if sys.argv[1:] else l.line()))"
            got = subprocess.run([sys.executable, "-B", "-c", run, *args], cwd=self.clone, env=env, capture_output=True, text=True, check=True)
            return json.loads(got.stdout)

        self.assertIsNone(look())
        added = ('SETTINGS = (*SETTINGS, {"name": "lamps", "what": "Lamps.", "kind": "switch", "default": False, "holds": "off", "where": "both",\n'
                 '    "screen": True, "values": [(False, "Off"), (True, "On")], "add": "", "note": ""})\n')
        self.release({"core/settings_list.py": f"{listing}\n{added}"})
        self.git(self.clone, "pull", "--quiet", "--ff-only")
        self.assertEqual(look()["head"], "1 new setting")
        self.assertEqual(look("mac-setting-lamps", "[null, true]")[0], 200)
        self.assertIsNone(look())

    def test_a_server_without_the_mac_s_reader_takes_the_list_and_says_nothing(self):
        # Hermes gets core/settings_list.py with `gi` (hermes/targets), and not core/settings.py
        script = ("import sys; sys.modules['core.settings'] = None; sys.platform = 'linux'\n"
                  "from core import settings_list\nprint(settings_list.with_line(None))")
        got = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual((got.returncode, got.stdout.strip()), (0, "None"), got.stderr)


class OneJob(unittest.TestCase):
    """`put_job`: what a shared job's add and take off write (adapters/shared_mac.py)."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.file = f"{self.folder}/settings.json"
        mine = mock.patch.object(settings_list.news_mac, "made", lambda: f"{self.folder}/made")
        mine.start()
        self.addCleanup(mine.stop)

    def put(self, text, label, value):
        with open(self.file, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        why = settings_list.put_job(self.file, label, value)
        with open(self.file, encoding="utf-8", newline="") as f:
            return why, f.read()

    def test_in_and_out_again_leaves_every_letter(self):
        for text in ('{"jobs": {"a": {"x": "}, {"}}, "me": "j\u00e9"}', '{\r\n  "jobs": {\r\n    "a": {}\r\n  }\r\n}\r\n', '{ "me" : 1 , "jobs" : { "a" : [ 1 , 2 ] , "b" : null } }',
                     '{\n\t"jobs": {\n\t\t"a": {"jobs": {"new": 1}}\n\t}\n}'):
            with self.subTest(text):
                why, now = self.put(text, "new", {"name": "N"})
                self.assertIsNone(why)
                self.assertEqual(json.loads(now)["jobs"], {**json.loads(text)["jobs"], "new": {"name": "N"}})
                self.assertEqual(self.put(now, "new", None), (None, text))

    def test_the_first_one_another_and_none(self):
        for text in ("{}", '{"jobs": {}}', '{"me": "j", "jobs": {\n}}'):
            with self.subTest(text):
                why, now = self.put(text, "new", {"name": "N"})
                self.assertEqual((why, json.loads(now)["jobs"]), (None, {"new": {"name": "N"}}))
                self.assertEqual(json.loads(self.put(now, "new", None)[1])["jobs"], {})
        text = '{"jobs": {"a": 1,  "new": {"name": "N"},  "b": 2}}'
        self.assertEqual(self.put(text, "new", "M"), (None, text.replace('{"name": "N"}', '"M"')))
        self.assertEqual(self.put(text, "new", None), (None, '{"jobs": {"a": 1,  "b": 2}}'))
        self.assertEqual(self.put(text, "other", None), (None, text))

    def test_what_isnt_written(self):
        for text in ("{", '{"jobs": []}', '{"jobs": {"a": 1, "a": 2}}', "[]"):
            with self.subTest(text):
                why, now = self.put(text, "new", {})
                self.assertTrue(why)
                self.assertEqual(now, text)


if __name__ == "__main__":
    unittest.main()
