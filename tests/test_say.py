"""Writing in a topic: who gets the words, the run that only reads, what the page says of each, a
topic's description and its notes. On a made-up vault and clock, with a stand-in for `claude`."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401 (first: it says where the code is, and makes the settings)
import test_topic_page
from test_steps import A, B, MIN, ts
from core import road

# Stands for `launch answer -p …`: writes down how it was called, then does what the file beside it says
FAKE = '''#!{python}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(here + "/calls.jsonl", "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd(), "env": sorted(os.environ)}}) + "\\n")
how = json.load(open(here + "/how.json"))
resumed = "--resume" in sys.argv
if resumed and how.get("gone"):
    sys.exit(1)
print(json.dumps({{"type": "system", "subtype": "init", "tools": how.get("tools", ["Glob", "Grep", "Read"]), "mcp_servers": how.get("mcp", []), "apiKeySource": how.get("key", "none")}}), flush=True)
time.sleep(how.get("sleep", 0))
if how.get("die"):
    sys.exit(1)
print(json.dumps({{"type": "result", "subtype": how.get("subtype", "success"), "is_error": how.get("error", False), "result": how.get("reply", "It is blue."),
                  "session_id": "run-1", "total_cost_usd": 0.07 if resumed else 0.05}}))
'''


class Talk(test_topic_page.Page):
    def setUp(self):
        super().setUp()
        for where, name in ((ts, "LAUNCH"), (ts.cmd_say, "ANSWER_MOST")):
            self.addCleanup(setattr, where, name, getattr(where, name))
        ts.LAUNCH = f"{self.root}/launch"
        with open(ts.LAUNCH, "w") as f:
            f.write(FAKE.format(python=sys.executable))
        os.chmod(ts.LAUNCH, 0o755)
        self.record("run-1", {"project": "none", "role": "answer", "from": "launch", "guard": True})  # what the hook writes of a real run
        self.does()
        self.spawned = []
        popen = subprocess.Popen

        def start(argv, **kw):  # the run of its own is noted here and made by `answered`, in this process
            if argv[2:3] == ["answer-run"]:
                return self.spawned.append(argv[3])
            return popen(argv, **kw)
        patch = mock.patch.object(ts.subprocess, "Popen", start)
        patch.start()
        self.addCleanup(patch.stop)

    def does(self, **how):
        ts.write(f"{self.root}/how.json", json.dumps(how))

    def calls(self):
        try:
            return [json.loads(x) for x in ts.read(f"{self.root}/calls.jsonl").splitlines()]
        except FileNotFoundError:
            return []

    def writes(self, words="Which colour is it?", topic="search"):
        self.later(1)
        return ts.topic_say(topic, words)

    def answered(self):
        self.later(1)
        while self.spawned:
            ts.answer_run(self.spawned.pop(0))

    def talk(self, name="search"):
        return self.page(name)["talk"]

    def typed(self):
        return [a for a in self.sent if a[:2] == ["hc", "send"]]


class NoSession(Talk):
    def test_a_run_answers_knows_the_last_result_and_nothing_goes_to_the_desk(self):
        self.planned()
        self.begins(A)
        self.says(A, "All of it", result="The box is painted blue")
        self.closed()
        desk = []
        ts.to_main = lambda message, focus=True: desk.append(message)
        self.assertEqual(self.writes(), "on its way")
        self.assertEqual([(x["state"], x["reply"]) for x in self.talk()], [("way", "")])
        self.answered()
        self.assertEqual([(x["state"], x["reply"]) for x in self.talk()], [("done", "It is blue.")])
        (call,) = self.calls()
        self.assertIn("The box is painted blue", call["argv"][-1])
        self.assertTrue(call["argv"][-1].endswith("Jordy writes now: Which colour is it?"))
        self.assertEqual((desk, self.typed()), ([], []))

    def test_the_command_the_press_starts_makes_the_run(self):
        self.writes()
        self.assertEqual((self.spawned, ts.main(["answer-run", "search"])), (["search"], 0))
        self.assertEqual(self.talk()[0]["state"], "done")

    def test_a_follow_up_within_five_minutes_goes_on_and_costs_only_what_it_added(self):
        self.writes()
        self.answered()
        self.later(MIN)
        ts.topic_more(ts.book().log()[-1]["id"], "And the lid?")
        self.answered()
        second = self.calls()[1]["argv"]
        self.assertEqual((second[second.index("--resume") + 1], second[-1]), ("run-1", "And the lid?"))
        self.assertEqual([m["came"]["usd"] for m in ts.book().log() if m["kind"] == "say"], [0.05, 0.02])
        self.later(6 * MIN)
        self.writes("The handle?")
        self.answered()
        self.assertNotIn("--resume", self.calls()[2]["argv"])

    def test_a_run_that_is_gone_is_started_fresh(self):
        self.writes()
        self.answered()
        self.does(gone=True)
        self.writes("And the lid?")
        self.answered()
        self.assertEqual(self.talk()[-1]["state"], "done")

    def test_the_run_is_started_to_read_only_on_the_plan_and_never_from_the_vaults_top(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up", "GI_PRIVATE": "", "HC_TERMINAL_ID": "t9"}):
            os.environ.pop("GI_PRIVATE")
            self.writes()
            self.answered()
        (call,) = self.calls()
        argv = call["argv"]
        for flag in ("-p", "--tools=Glob,Grep,Read", "--strict-mcp-config", "--disable-slash-commands"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(argv[argv.index("--max-budget-usd") + 1], "0.25")
        self.assertEqual(argv[0], "answer")
        self.assertFalse({"ANTHROPIC_API_KEY", "HC_TERMINAL_ID", "GI_PRIVATE"} & set(call["env"]))
        self.assertIn("GI_READS_ONLY", call["env"])  # by itself: a launcher of somebody's own may not set it
        self.assertEqual(call["cwd"], os.path.realpath(f"{ts.VAULT}/areas/x/proj"))

    def test_a_run_with_more_than_reading_or_an_api_key_is_stopped(self):
        for n, how in enumerate(({"tools": ["Read", "Bash"]}, {"mcp": [{"name": "gmail"}]}, {"key": "ANTHROPIC_API_KEY"})):
            self.does(sleep=30, **how)
            self.writes(f"Number {n}?")
            self.answered()
            self.assertEqual((self.talk()[-1]["state"], "wasn't shut to reading" in self.talk()[-1]["why"]), ("none", True), how)


class AtWork(Talk):
    def test_the_session_at_work_gets_it_and_no_run_starts_and_two_presses_are_one(self):
        self.planned()
        self.begins(A)
        self.assertEqual(self.writes(), "sent to the session at work on it")
        self.assertEqual(self.writes(), "already on its way")
        (sent,) = self.typed()
        ident = self.talk()[0]["id"]
        self.assertIn(f"task-session reply say:{ident}", sent[-1])
        self.assertIn("Which colour is it?", sent[-1])
        self.assertEqual((self.spawned, self.calls()), ([], []))
        self.be(A)
        self.assertEqual(ts.reply(f"say:{ident}", "Blue"), "on the topic's page")
        with self.assertRaises(ts.Stop):
            ts.reply(f"say:{ident}", "Green")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertEqual([(x["state"], x["reply"]) for x in self.talk()], [("done", "Blue")])

    def test_one_stopped_at_a_dialog_is_not_typed_into(self):
        self.planned()
        self.begins(A)
        self.status[1] = "blocked"
        ts.look()
        self.assertEqual(self.writes(), "on its way")
        self.assertEqual(self.typed(), [])

    def test_one_that_sat_idle_and_asked_nothing_is_left_alone(self):
        self.planned()
        self.begins(A)
        self.status[1] = "idle"
        self.later(45 * MIN)
        ts.look()
        self.assertEqual(self.writes(), "on its way")

    def test_one_that_asked_there_gets_it_however_long_it_waits(self):
        self.planned()
        self.begins(A)
        self.be(A)
        ts.ask("proj", "Which box?", topic="search")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.status[1] = "idle"
        self.later(45 * MIN)
        ts.look()
        self.assertEqual(self.writes(), "sent to the session at work on it")


class NoAnswer(Talk):
    def test_killed_halfway_the_page_says_so_and_send_again_works(self):
        self.writes()
        ident = self.talk()[0]["id"]
        ts.note_passed(ident, "taken", pid=4242)  # the run took it, and was killed
        self.assertEqual(self.talk()[0]["state"], "way")
        ts.app.alive = lambda pid: pid != 4242
        self.assertEqual(self.talk()[0]["state"], "none")
        self.spawned.clear()
        self.assertEqual(self.writes(), "on its way")
        self.answered()
        self.assertEqual([(x["state"], x["reply"]) for x in self.talk()], [("done", "It is blue.")])  # the one sent again isn't listed

    def test_a_run_that_fails_or_takes_too_long_and_no_reply_in_five_minutes(self):
        self.does(die=True)
        self.writes("One?")
        self.answered()
        self.does(subtype="error_max_budget_usd", error=True)
        self.writes("Two?")
        self.answered()
        ts.cmd_say.ANSWER_MOST = 0.3
        self.does(sleep=30)
        self.writes("Three?")
        self.answered()
        self.assertEqual([x["state"] for x in self.talk()], ["none"] * 3)
        self.assertIn("$0.25", self.talk()[1]["why"])
        self.assertIn("No answer within", self.talk()[2]["why"])
        self.writes("Four?")
        self.assertEqual(self.talk()[-1]["state"], "way")
        self.later(6 * MIN)
        self.assertEqual(self.talk()[-1]["state"], "none")


class Words(Talk):
    def test_only_jordy_writes_or_starts(self):
        self.be(A)
        for call in (lambda: ts.topic_say("search", "hi"), lambda: ts.topic_start("search")):
            with self.assertRaises(ts.Stop):
                call()

    def test_a_reply_is_new_until_looked_at(self):
        self.writes()
        self.seen()
        self.assertEqual(self.page()["new"], 0)
        self.answered()
        self.assertEqual(self.page()["new"], 1)

    def test_needs_work_is_taken_off_the_reply_and_offers_a_session(self):
        self.planned()
        self.does(reply="I can't run it.\n\nNEEDS WORK: run the tests")
        self.writes()
        self.answered()
        self.assertEqual((self.talk()[0]["reply"], self.talk()[0]["needs"]), ("I can't run it.", "run the tests"))
        opened = []
        real = ts.app.new_tab
        self.addCleanup(setattr, ts.app, "new_tab", real)
        ts.app.new_tab = lambda name, folder, argv, focus=True: opened.append(argv) or "t9"
        self.assertEqual(ts.topic_start("search", here=True), "started a session on search (t9)")
        argv = opened[0]
        self.assertEqual((argv[1], argv[argv.index("--topic") + 1]), ("impl", "search"))
        self.assertIn("run the tests", argv[-1])

    def test_it_is_in_messages_and_its_line_stays_off_the_phone(self):
        self.writes("lighthouse?")
        self.answered()
        self.assertEqual([(m["kind"], m["text"]) for m in ts.messages()["messages"]], [("say", "lighthouse?")])  # An earlier story; the phone has it from the topic's picture
        book = ts.book()
        events = book.record.refresh().events
        ids = {e["id"] for e in events if e.get("ev") == "said" and e.get("kind") == "say"}
        self.assertTrue(ids)
        switch = {"ev": "phone", "do": "on", "secret": "s", "ts": "2026-12-01T00:00:00-06:00"}
        with mock.patch.object(road, "on", lambda all_: switch):
            gone = road.outgoing([switch, *events], set())
        self.assertFalse([x for x in gone.values() if x.get("kind") == "say" or x.get("said") in ids])

    def test_a_private_description_on_an_ordinary_topic_is_not_told_to_the_run(self):
        self.be(B)
        ts.topic_log("describe", "search", text="the lighthouse plan", hidden=True)
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.writes()
        self.answered()
        self.assertNotIn("lighthouse", self.calls()[0]["argv"][-1])


NAMING = "What does private/lighthouse.md say?"  # words that name a private note


class Private(Talk):
    """Words of a private topic, or that name a private note: no ordinary session and no run gets them."""

    def hush(self):
        with mock.patch.dict(os.environ, {"GI_PRIVATE": "1"}):
            ts.topic_join("hush", "a secret thing", "proj")

    def held(self, topic, words):
        self.assertIn("given to nobody", self.writes(words, topic=topic))
        self.assertEqual((self.spawned, self.typed(), self.calls()), ([], [], []))
        last = self.talk(topic)[-1]
        self.assertEqual((last["state"], "launch task --private" in last["why"]), ("none", True))

    def test_a_private_topic_or_private_words_reach_no_run(self):
        self.hush()
        self.held("hush", "Is the lighthouse done?")
        self.held("search", NAMING)

    def test_nor_an_ordinary_session_at_work_there(self):
        self.planned()
        self.begins(A)
        self.held("search", NAMING)
        self.hush()
        self.begins(B, topic="hush", pid=2)
        self.held("hush", "Is the lighthouse done?")

    def test_a_session_started_with_private_does_get_them(self):
        self.planned()
        self.begins(A, guard=False)
        record = self.saved()
        record[A] = {**record[A], "private": True, "private_since": record[A]["started"]}
        ts.write(f"{ts.STATE}/sessions.json", json.dumps(record))
        self.assertEqual(self.writes(NAMING), "sent to the session at work on it")

    def test_start_is_refused_on_a_private_topic_and_gives_no_private_line(self):
        opened = []
        self.addCleanup(setattr, ts.app, "new_tab", ts.app.new_tab)
        ts.app.new_tab = lambda name, folder, argv, focus=True: opened.append(argv) or "t9"
        self.hush()
        with self.assertRaises(ts.Stop):
            ts.topic_start("hush")
        self.does(reply="No.\n\nNEEDS WORK: read private/lighthouse.md")
        self.writes()
        self.answered()
        ts.topic_start("search", here=True)
        self.assertNotIn("lighthouse", " ".join(opened[0]))

    def test_no_follow_up_goes_on_after_a_private_reply(self):
        self.does(reply="It is in private/lighthouse.md")
        self.writes()
        self.answered()
        self.does()
        self.writes("And the lid?")
        self.answered()
        self.assertNotIn("--resume", self.calls()[-1]["argv"])


class Waiting(Talk):
    def test_what_no_run_took_in_time_is_left_and_what_was_sent_again_runs_once(self):
        self.writes("Old one?")
        self.spawned.clear()  # its run never began: the Mac was shut down
        self.later(3 * 86400)
        self.writes("New one?")
        self.answered()
        self.assertEqual([c["argv"][-1].rsplit(": ", 1)[1] for c in self.calls()], ["New one?"])

    def test_sent_again_after_five_minutes_runs_once(self):
        self.writes()
        self.later(6 * MIN)
        self.writes()
        self.answered()
        self.assertEqual(len(self.calls()), 1)

    def test_only_two_run_at_once(self):
        holder = ("import fcntl, sys, time\nfs = [open(f'{sys.argv[1]}/answering-slot-{n}', 'a') for n in (0, 1)]\n"
                  "[fcntl.lockf(f, fcntl.LOCK_EX) for f in fs]\nprint('held', flush=True)\nsys.stdin.read()\n")
        other = subprocess.Popen([sys.executable, "-I", "-c", holder, ts.STATE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (other.kill(), other.wait(), other.stdin.close(), other.stdout.close()))
        other.stdout.readline()
        self.writes()
        waited = []

        def sleep(seconds):
            waited.append(len(self.calls()))
            other.kill()
            other.wait()
        with mock.patch.object(ts.time, "sleep", sleep):
            self.answered()
        self.assertEqual((waited[:1], len(self.calls())), ([0], 1))

    def test_a_run_that_took_too_long_is_not_started_again(self):
        self.writes()
        self.answered()
        ts.cmd_say.ANSWER_MOST = 0.3
        self.does(sleep=30)
        self.writes("And the lid?")
        self.answered()
        self.assertEqual(len(self.calls()), 2)


class Guard(Talk):
    def test_the_answer_kind_keeps_the_guard_on_private_notes(self):
        """Its copy of the settings has the hook and the rule that keep private/ shut, as every session but a `--private` one has."""
        config = f"{self.root}/config"
        rule, hook = "Read(//made-up/mynotes/private/**)", {"PreToolUse": [{"hooks": [{"type": "command", "command": "private-guard"}]}]}
        os.makedirs(config)
        ts.write(f"{self.root}/config/settings.json", json.dumps({"permissions": {"deny": [rule]}, "hooks": hook}))
        argv = self.launch.pin([], {"CLAUDE_CONFIG_DIR": config, "TMPDIR": self.root, "GI_SKILLS_HOME": f"{self.root}/skills-home"}, kind="answer")
        got = json.loads(ts.read(argv[argv.index("--settings") + 1]))
        self.assertEqual((got["permissions"]["deny"][0], got["hooks"], got["autoMemoryEnabled"]), (rule, hook, False))

    def test_its_settings_allow_nothing_by_themselves(self):
        config = f"{self.root}/config"
        os.makedirs(config)
        wide = {"allow": ["Read(//Users/made-up/**)"], "additionalDirectories": ["/tmp"], "deny": ["ListAgents"], "defaultMode": "auto"}
        ts.write(f"{config}/settings.json", json.dumps({"permissions": wide}))
        env = {"CLAUDE_CONFIG_DIR": config, "TMPDIR": self.root, "GI_SKILLS_HOME": f"{self.root}/skills-home"}
        argv = self.launch.pin([], env, kind="answer")
        got = json.loads(ts.read(argv[argv.index("--settings") + 1]))["permissions"]
        self.assertEqual(got, {"deny": ["ListAgents", "Read(**/.env)", "Read(**/.env.*)"]})
        self.assertEqual((argv[argv.index("--setting-sources") + 1], "--add-dir" in argv), ("", False))
        self.assertIs(json.loads(ts.read(argv[argv.index("--settings") + 1]))["includeGitInstructions"], False)  # its list of changed files names private ones, and no guard sees it

    def test_a_note_outside_the_runs_folders_is_allowed_by_name(self):
        ts.write(f"{ts.VAULT}/areas/x/proj/inside.md", "in")
        os.makedirs(f"{ts.VAULT}/resources/x")
        ts.write(f"{ts.VAULT}/resources/x/a far note.md", "out")
        ts.topic_add("search", "inside")
        ts.topic_add("search", "a far note")
        self.writes()
        self.answered()
        allowed = [a for a in self.calls()[0]["argv"] if a.startswith("--allowedTools=")]
        self.assertEqual(allowed, [f"--allowedTools=Read(/{os.path.realpath(ts.VAULT)}/resources/x/a far note.md)"])


class Description(Talk):
    def test_one_command_sets_and_changes_it(self):
        ts.topic_describe("search", "Finds a recipe.  You ask, it looks.")
        row = lambda: next(t for p in ts.glance()["projects"] for t in p["topics"] if t["name"] == "search")
        self.assertEqual(row()["description"], "Finds a recipe. You ask, it looks.")
        self.later(1)
        ts.topic_describe("search", "Finds one.")
        self.assertEqual(row()["description"], "Finds one.")
        self.assertIn("What it is: Finds one.", ts.record_topics.brief(next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"] if t["name"] == "search"), "Planned", []))
        for bad in ("", "x" * 701):
            with self.assertRaises(ts.Stop):
                ts.topic_describe("search", bad)

    def test_a_new_topic_without_one_says_so(self):
        self.be(A)
        self.assertIn("topic describe oven", ts.topic_new("Oven: bake", "proj"))
        self.assertIn("topic describe lid", ts.topic_enter("lid", "a lid", "proj"))
        self.assertNotIn("describe", ts.topic_enter("lid"))


class Note(Talk):
    def test_a_note_on_the_topic_is_read_and_no_other(self):
        ts.write(f"{ts.VAULT}/areas/x/proj/retro.md", "---\ntype: note\n---\n# Retro\n\nIt went well.\n")
        ts.topic_add("search", "retro")
        self.assertEqual(ts.topic_note("search", "retro"), "# Retro\n\nIt went well.")
        for note in ("proj", "../private/x"):
            with self.assertRaises(ts.Stop):
                ts.topic_note("search", note)
        os.makedirs(f"{ts.VAULT}/private")
        ts.write(f"{ts.VAULT}/private/diary.md", "lighthouse")
        ts.topic_log("note", "search", note="diary")
        with self.assertRaises(ts.Stop) as no:
            ts.topic_note("search", "diary")
        self.assertIn("private", str(no.exception))

    def test_no_name_or_link_leads_out_of_areas_and_resources(self):
        os.makedirs(f"{ts.VAULT}/private")
        os.makedirs(f"{self.root}/elsewhere")
        ts.write(f"{ts.VAULT}/private/diary.md", "lighthouse")
        ts.write(f"{self.root}/elsewhere/far.md", "far")
        os.symlink(f"{ts.VAULT}/private/diary.md", f"{ts.VAULT}/areas/x/proj/linked.md")
        os.symlink(f"{self.root}/elsewhere/far.md", f"{ts.VAULT}/areas/x/proj/out.md")
        for name in ("../private/diary", "linked", "out"):
            ts.topic_log("note", "search", note=name)
            with self.assertRaises(ts.Stop, msg=name):
                ts.topic_note("search", name)


if __name__ == "__main__":
    unittest.main()
