import importlib.util
import json
import os
import tempfile
import unittest
from importlib.machinery import SourceFileLoader

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "launch")
loader = SourceFileLoader("launch", path)
launch = importlib.util.module_from_spec(importlib.util.spec_from_loader("launch", loader))
loader.exec_module(launch)


class Command(unittest.TestCase):
    def test_a_new_session_gets_its_row(self):
        cmd, env = launch.command("unattended", ["--session-id", "a", "--", "go"], {"HOME": "/h"})
        self.assertEqual(cmd, ["claude", "--disallowedTools=Agent,AskUserQuestion", "--model", "sonnet", "--effort", "high", "--no-chrome",
                               "--session-id", "a", "--", "go"])  # nobody is there to answer: no AskUserQuestion
        self.assertEqual(env, {"HOME": "/h", "CLAUDE_CODE_PROMPT_CACHE_TTL": "5m"})

    def test_the_callers_model_and_effort_win(self):
        cmd, _ = launch.command("impl", ["--model", "opus", "--effort=high", "brief"], {})
        self.assertEqual(cmd, ["claude", "--disallowedTools=Agent", "--no-chrome", "--model", "opus", "--effort=high", "brief"])

    def test_resume_keeps_the_sessions_own_model(self):
        for flag in ("--resume", "-r", "--continue", "-c"):
            cmd, env = launch.command("desk", [flag, "a"], {})
            self.assertEqual(cmd, ["claude", "--no-chrome", flag, "a"])
            self.assertEqual(env["CLAUDE_CODE_PROMPT_CACHE_TTL"], "1h")

    def test_words_in_the_prompt_are_not_options(self):
        cmd, _ = launch.command("task", ["--", "--resume"], {})
        self.assertEqual(cmd[2:6], ["--model", "sonnet", "--effort", "medium"])

    def test_inherited_cache_settings_are_dropped(self):
        _, env = launch.command("impl", [], {"CLAUDE_CODE_PROMPT_CACHE_TTL": "1h",
                                              "ENABLE_PROMPT_CACHING_1H": "1", "FORCE_PROMPT_CACHING_5M": "1"})
        self.assertEqual(env, {"CLAUDE_CODE_PROMPT_CACHE_TTL": "5m"})


class Lanes(unittest.TestCase):
    def test_a_dispatched_session_is_marked_and_no_other_inherits_the_mark(self):
        self.assertEqual(launch.command("impl", ["go"], {}, dispatched=True)[1].get("GI_DISPATCHED"), "1")
        self.assertNotIn("GI_DISPATCHED", launch.command("impl", ["go"], {"GI_DISPATCHED": "1"})[1])

    def test_only_a_run_that_only_reads_is_marked_for_the_guard(self):
        for kind in launch.READS_ONLY:
            self.assertEqual(launch.command(kind, ["-p", "go"], {})[1].get("GI_READS_ONLY"), "1", kind)
        self.assertNotIn("GI_READS_ONLY", launch.command("impl", ["go"], {"GI_READS_ONLY": "1"})[1])

    def test_a_lane_has_no_agent_tool_and_asks_nobody_only_when_dispatched(self):
        self.assertEqual(launch.command("impl", ["go"], {})[0][1], "--disallowedTools=Agent")
        self.assertEqual(launch.command("impl", ["go"], {}, dispatched=True)[0][1], "--disallowedTools=Agent,AskUserQuestion")
        self.assertEqual(launch.command("unattended", ["go"], {})[0][1], "--disallowedTools=Agent,AskUserQuestion")

    def test_the_front_desk_and_hand_sessions_keep_every_tool(self):
        for kind in ("desk", "orchestrator", "hand"):
            self.assertFalse([a for a in launch.command(kind, ["go"], {}, dispatched=True)[0] if a.startswith("--disallowedTools")])

    def test_chrome_is_off_unless_asked_for(self):
        self.assertIn("--no-chrome", launch.command("hand", [], {})[0])
        self.assertNotIn("--no-chrome", launch.command("hand", ["--chrome"], {})[0])

    def test_dispatched_is_taken_out_of_the_options(self):
        # main() strips it; its prompt words after `--` are never read
        args = ["--project", "x", "--", "--dispatched"]
        self.assertEqual(args[:args.index("--")].count("--dispatched"), 0)

    def test_a_lanes_window_is_not_handed_on_to_the_session_it_starts(self):
        # inherited, the variable would beat the next session's own window
        for kind in ("desk", "hand", "impl"):
            self.assertNotIn("CLAUDE_CODE_AUTO_COMPACT_WINDOW", launch.command(kind, [], {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000"})[1])
        own = {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "600000"}  # somebody's own choice stays
        self.assertEqual(launch.command("desk", [], own)[1]["CLAUDE_CODE_AUTO_COMPACT_WINDOW"], "600000")


class Overlay(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        for name in ("project", "wrap-up", "token-audit", "synced-thing"):
            os.makedirs(f"{self.home}/skills/{name}")
            open(f"{self.home}/skills/{name}/SKILL.md", "w").close()
        self.out = launch.lane_overlay({"model": "sonnet", "skillOverrides": {"morning": "off"}, "enabledPlugins": {"i-have-adhd@x": True},
                                        "modelSettings": {"claude-sonnet-5-5": {"effortLevel": "medium", "autoCompactWindow": 400000}}}, self.home)

    def test_memory_is_off_and_the_users_other_settings_stay(self):
        self.assertIs(self.out["autoMemoryEnabled"], False)
        self.assertEqual(self.out["model"], "sonnet")
        self.assertEqual(self.out["skillOverrides"]["morning"], "off")

    def test_only_the_four_skills_stay_on(self):
        off = self.out["skillOverrides"]
        for name in launch.KEEP_SKILLS:
            self.assertNotIn(name, off)
        for name in ("token-audit", "synced-thing", "code-review", "loop"):
            self.assertEqual(off[name], "off")

    def test_plugins_with_skills_are_off_and_the_hook_plugins_stay(self):
        self.assertTrue(self.out["enabledPlugins"]["i-have-adhd@x"])
        self.assertIs(self.out["enabledPlugins"]["mattpocock-skills@claude-plugins-official"], False)

    def test_compact_window_is_200k_for_whatever_model_runs(self):
        # the variable beats every model's own window, so no model's name has to be known
        self.assertEqual(self.out["env"], {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000"})
        self.assertEqual(self.out["modelSettings"], {"claude-sonnet-5-5": {"effortLevel": "medium", "autoCompactWindow": 400000}})
        self.assertEqual(launch.lane_overlay({"env": {"A": "1"}}, self.home)["env"],
                         {"A": "1", "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000"})

    def test_long_command_output_is_cut_but_what_route_prints_still_fits(self):
        # past the limit a session gets a 2 KB preview; `route`, a lane's first command, prints 16,400 for global-inbox
        self.assertEqual(self.out["bashOutputMaxChars"], 20000)

    def test_only_a_global_inbox_lane_goes_without_the_connectors(self):
        self.assertIs(launch.lane_overlay({}, self.home, "global-inbox")["disableClaudeAiConnectors"], True)
        for project in ("otherproject", "none", None):
            self.assertNotIn("disableClaudeAiConnectors", launch.lane_overlay({}, self.home, project))

    def test_a_started_lane_gets_them_and_a_desk_does_not(self):
        cfg = f"{self.home}/cfg"
        os.makedirs(cfg)
        with open(f"{cfg}/settings.json", "w") as f:
            json.dump({"modelSettings": {"claude-opus-5-6": {"autoCompactWindow": 400000}}}, f)
        env = {"CLAUDE_CONFIG_DIR": cfg, "TMPDIR": f"{self.home}/tmp", "GI_SKILLS_HOME": f"{self.home}/sh", "GI_PROJECT": "global-inbox"}
        was = launch.alone
        launch.alone = lambda: False
        self.addCleanup(setattr, launch, "alone", was)
        for n, kind in enumerate(("impl", "plan", "desk")):
            with open(launch.pin([], env, now=1e9 + n, kind=kind)[1]) as f:
                got = json.load(f) if kind != "desk" else json.loads(f.read())
            for key in ("env", "bashOutputMaxChars", "disableClaudeAiConnectors"):
                self.assertEqual(key in got, kind != "desk", (kind, key))

    def test_pin_writes_the_overlay_for_a_lane_and_a_plain_copy_for_a_hand_session(self):
        cfg = f"{self.home}/cfg"
        os.makedirs(f"{cfg}/skills")
        with open(f"{cfg}/settings.json", "w") as f:
            f.write('{"a": 1}')
        env = {"CLAUDE_CONFIG_DIR": cfg, "TMPDIR": f"{self.home}/tmp", "GI_SKILLS_HOME": f"{self.home}/sh"}
        lane = launch.pin([], env, kind="impl")
        with open(lane[1]) as f:
            self.assertIs(json.load(f)["autoMemoryEnabled"], False)
        hand = launch.pin([], env, now=lane and 1e10, kind="hand")
        with open(hand[1]) as f:
            self.assertEqual(f.read(), '{"a": 1}')
        # user skills stay reachable although the user settings source is left out
        self.assertEqual(lane[-2:], ["--add-dir", f"{self.home}/sh"])
        self.assertEqual(os.path.realpath(f"{self.home}/sh/.claude/skills"), os.path.realpath(f"{cfg}/skills"))


class Identity(unittest.TestCase):
    KNOWN = {"alpha", "beta"}

    def test_the_project_and_role_are_taken_out_and_set_as_variables(self):
        args, env = launch.identity("impl", ["--project", "alpha", "--session-id", "a", "--", "--project"], self.KNOWN)
        self.assertEqual(args, ["--session-id", "a", "--", "--project"])  # the prompt's words are not options
        self.assertEqual(env, {"GI_ROLE": "impl", "GI_PROJECT": "alpha"})
        _, env = launch.identity("task", ["--role=plan", "--project=none"], self.KNOWN)
        self.assertEqual(env, {"GI_ROLE": "plan", "GI_PROJECT": "none"})

    def test_no_project_is_none_except_for_a_hand_typed_session(self):
        self.assertEqual(launch.identity("desk", [], self.KNOWN)[1], {"GI_ROLE": "desk", "GI_PROJECT": "none"})
        self.assertEqual(launch.identity("hand", [], self.KNOWN)[1], {"GI_ROLE": "hand"})  # the hook decides from the folder

    def test_a_resumed_session_is_not_given_a_project_it_did_not_ask_for(self):
        self.assertEqual(launch.identity("task", ["--resume", "a"], self.KNOWN)[1], {"GI_ROLE": "task"})
        self.assertEqual(launch.identity("task", ["--project", "alpha", "-r", "a"], self.KNOWN)[1]["GI_PROJECT"], "alpha")

    def test_a_topic_is_taken_out_of_the_options_and_never_out_of_the_prompt(self):
        """A topic is an option of the launch, not words of the prompt."""
        args, found = launch.own_options(["--topic", "Phone page", "--about=What it is", "--model", "opus", "--", "say --topic x"], ("--topic", "--about"))
        self.assertEqual((args, found), (["--model", "opus", "--", "say --topic x"], {"topic": "Phone page", "about": "What it is"}))
        self.assertEqual(launch.own_options(["go"], ("--topic", "--about")), (["go"], {}))
        self.assertNotIn("GI_TOPIC", launch.identity("impl", [], self.KNOWN)[1])

    def test_an_unknown_label_is_refused_and_the_known_ones_listed(self):
        with self.assertRaises(SystemExit) as stopped:
            launch.identity("impl", ["--project", "gamma"], self.KNOWN)
        self.assertIn("alpha, beta", str(stopped.exception))
        launch.identity("impl", ["--project", "gamma"], None)  # no vault to read: nothing to check against

    def test_the_labels_are_the_project_notes_labels(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(f"{d}/areas/work")
            with open(f"{d}/areas/work/A.md", "w") as f:
                f.write('---\ntype: project\ntodoist-label: "alpha"\n---\n')
            with open(f"{d}/areas/work/B.md", "w") as f:
                f.write("---\ntype: resource\ntodoist-label: beta\n---\n")
            self.assertEqual(launch.labels(d), {"alpha"})


class ProjectServer(unittest.TestCase):
    """A project's own server, by the setting `project_servers`: its address never on the command line."""
    ADDRESS = "http://made-up.invalid/the-secret-key"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.realpath(d.name)
        for name, said in (("settings.json", {}), (".claude.json", {"mcpServers": {"lamps": {"type": "http", "url": self.ADDRESS}, "other": {"type": "http", "url": "x"}}})):
            with open(f"{self.dir}/{name}", "w") as f:
                json.dump(said, f)
        was = launch.os.execvpe, dict(os.environ)
        self.addCleanup(lambda: (setattr(launch.os, "execvpe", was[0]), os.environ.clear(), os.environ.update(was[1])))
        launch.os.execvpe = lambda program, cmd, env: setattr(self, "cmd", cmd)
        os.environ.update({"CLAUDE_CONFIG_DIR": self.dir, "TMPDIR": self.dir, "GI_CONFIG": f"{self.dir}/gi"})
        os.makedirs(f"{self.dir}/gi")

    def names(self, server):
        with open(f"{self.dir}/gi/settings.json", "w") as f:  # one that names a server: without, the user's own settings stay as they are
            json.dump({"server": {}, "project_servers": {"porch": server}}, f)

    def started(self, kind, project):
        launch.main([kind, "--project", project, "--", "go"])
        return [a.partition("=")[2] for a in self.cmd if a.startswith("--mcp-config=")]

    def test_the_projects_session_gets_that_server_alone_from_a_file_of_the_users_own(self):
        self.names("lamps")
        for kind in ("plan", "impl", "hand"):
            path, = self.started(kind, "porch")
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            with open(path) as f:
                self.assertEqual(json.load(f), {"mcpServers": {"lamps": {"type": "http", "url": self.ADDRESS}}})
            self.assertNotIn(self.ADDRESS, " ".join(self.cmd))
            self.assertLess(self.cmd.index(f"--mcp-config={path}"), self.cmd.index("--settings"))  # an option follows, so the prompt isn't taken as a file

    def test_no_other_project_no_run_that_only_reads_or_has_nobody_there_and_no_unknown_server_get_one(self):
        self.names("lamps")
        self.assertEqual([self.started(*x) for x in (("impl", "shed"), ("impl", "none"), ("answer", "porch"), ("room", "porch"), ("unattended", "porch"))], [[]] * 5)
        self.names("gone")
        self.assertEqual(self.started("impl", "porch"), [])


class Pin(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.realpath(d.name)
        os.makedirs(f"{self.dir}/cfg")
        self.env = {"CLAUDE_CONFIG_DIR": f"{self.dir}/cfg", "TMPDIR": f"{self.dir}/tmp"}

    def test_a_session_gets_a_copy_that_later_edits_cannot_reach(self):
        with open(f"{self.dir}/cfg/settings.json", "w") as f:
            f.write('{"a": 1}')
        extra = launch.pin(["--", "go"], self.env)
        self.assertEqual((extra[0], extra[2:]), ("--settings", ["--setting-sources", "project,local"]))
        with open(f"{self.dir}/cfg/settings.json", "w") as f:
            f.write('{"a": 2}')
        with open(extra[1]) as f:
            self.assertEqual(f.read(), '{"a": 1}')

    def test_a_private_session_gets_the_mark_and_loses_only_the_rule_that_keeps_it_out(self):
        """Only a session the owner asked for may open `private/`."""
        with tempfile.TemporaryDirectory() as home:
            source = os.path.join(home, "settings.json")
            mine = {"hooks": {"a": 1}, "permissions": {"allow": ["x"], "deny": ["ListAgents", f"Read(~/Documents/{launch.vault_name()}/private/**)", "Read(~/other/private/**)"]}}
            with open(source, "w") as f:
                json.dump(mine, f)
            seen = {}
            was = launch.os.execvpe, dict(os.environ)
            launch.os.execvpe = lambda program, cmd, env: seen.update(cmd=cmd, env=env)
            try:
                os.environ.update({"CLAUDE_CONFIG_DIR": home, "TMPDIR": home, "GI_PRIVATE": "1"})  # it was itself started by a private one
                for kind in ("hand", "impl"):
                    for args, may in ((["--private", "--project", "none", "--", "go", "--private"], True), (["--project", "none", "--", "--private"], False)):
                        launch.main([kind, *args])
                        self.assertEqual(seen["env"].get("GI_PRIVATE"), "1" if may else None)
                        self.assertNotIn("--private", seen["cmd"][:seen["cmd"].index("--")])
                        self.assertEqual(seen["cmd"][-1], "--private")
                        with open(seen["cmd"][seen["cmd"].index("--settings") + 1]) as f:
                            copy = json.load(f)
                        self.assertEqual(copy["permissions"]["deny"], [mine["permissions"]["deny"][n] for n in ((0, 2) if may else (0, 1, 2))])
                        self.assertEqual((copy["hooks"], copy["permissions"]["allow"]), (mine["hooks"], ["x"]))
            finally:
                launch.os.execvpe = was[0]
                os.environ.clear()
                os.environ.update(was[1])

    def test_nothing_is_added_without_a_settings_file_or_when_the_caller_chose(self):
        self.assertEqual(launch.pin([], self.env), [])
        with open(f"{self.dir}/cfg/settings.json", "w") as f:
            f.write("{}")
        self.assertEqual(launch.pin(["--settings", "x"], self.env), [])
        self.assertEqual(launch.pin(["--setting-sources=user"], self.env), [])
        self.assertNotEqual(launch.pin(["--", "--settings"], self.env), [])  # in the prompt, not an option

    def test_old_copies_are_removed(self):
        with open(f"{self.dir}/cfg/settings.json", "w") as f:
            f.write("{}")
        os.makedirs(f"{self.dir}/tmp/launch-settings")
        old = f"{self.dir}/tmp/launch-settings/old.json"
        open(old, "w").close()
        os.utime(old, (1, 1))
        launch.pin([], self.env)
        self.assertFalse(os.path.exists(old))


if __name__ == "__main__":
    unittest.main()
