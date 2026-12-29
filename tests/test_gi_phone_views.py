"""The phone's own views: `gi view --on` from the Mac to the one installed on the practice Hermes, and POST /view of the phone's page. What may not
leave the Mac is refused before anything is sent: `calls` is every ssh there was."""
import json
import os
import shlex
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

import paths  # noqa: F401 (the folders)
import practice_lock
import test_gi_hub
import test_gi_page
from core import record, road

practice_lock.require()

GONE = test_gi_hub.GONE
SESSION = "11111111-1111-1111-1111-111111111111"


class Views(unittest.TestCase):
    for name in ("write", "git", "agent", "call", "gi", "json", "add", "worker", "end_workers", "until", "task", "todoist", "put", "there", "ssh", "set", "on_hermes", "lines", "mac", "answers",
                 "settings", "start", "answers_at_all", "off", "send", "by_proxy", "by_page", "waiting"):
        locals()[name] = getattr(test_gi_page.Page, name)

    def setUp(self):
        test_gi_page.Page.setUp(self)
        record.Record(f"{self.home}/state", "mac").write(road.line(True))
        self.may_go(f"{paths.ROOT}/bin/task-session")
        self.env["TASK_SESSION_STATE"] = f"{self.home}/sessions"
        self.ssh("")

    def may_go(self, program):
        with open(f"{self.home}/config/settings.json") as f:
            s = json.load(f)
        self.write("config/settings.json", json.dumps({**s, "may_go": program}))

    def sent(self):
        try:
            with open(f"{self.home}/calls") as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def names(self, on="mac"):
        return [v["name"] for v in (self.json("view", "--on=mac") if on == "mac" else json.loads(self.on_hermes("view", "--json")))]

    def find(self, name, on="mac"):
        return next(v for v in (self.json("view", "--on=mac") if on == "mac" else json.loads(self.on_hermes("view", "--json"))) if v["name"] == name)

    def session(self, **more):
        """An agent's session, guarded from its start."""
        os.makedirs(f"{self.home}/sessions", exist_ok=True)
        self.write("sessions/sessions.json", json.dumps({SESSION: {"guard": True, "started": "2026-01-01T00:00:00+0000", **more}}))
        self.env["CLAUDE_CODE_SESSION_ID"] = SESSION

    def test_the_start_view_that_was_taken_out_is_not_shown_and_one_the_person_changed_stays(self):
        old = {"name": "What everything did", "what": "topic", "show": "last", "group": "none", "order": "new"}
        self.assertNotIn(old["name"], self.names())  # A new list doesn't get it
        path = f"{self.home}/config/views.json"
        with open(path) as f:
            there = json.load(f)
        mine = {"name": "Mine", "what": "plan"}
        self.write("config/views.json", json.dumps([there[0], old, mine]))  # A list from before
        self.assertEqual(self.names(), [there[0]["name"], "Mine"])
        self.gi("view", "Mine", "--place=1", "--on=mac")  # A place counts what is shown
        self.assertEqual(self.names(), ["Mine", there[0]["name"]])
        with open(path) as f:
            self.assertIn(old["name"], [v["name"] for v in json.load(f)])  # nothing is deleted: an older version shows it again
        same = [f"{k}={v}" for k, v in old.items() if k != "name"]
        with self.assertRaises(AssertionError) as why:  # made again just so it would be hidden, so it says so
            self.gi("view", old["name"], *same, "--new", "--on=mac")
        self.assertIn("another name", str(why.exception))
        self.gi("view", "What came last", *same, "--new", "--on=mac")
        self.assertIn("What came last", self.names())

        self.write("config/views.json", json.dumps([{**old, "order": "old"}]))
        self.assertEqual(self.names(), [old["name"]])  # changed by the person: theirs
        self.write("config/views.json", json.dumps([old]))
        self.gi("view", old["name"], "what=plan", "--on=mac")  # the name is free again
        self.assertEqual(self.find(old["name"])["what"], "plan")

    def test_a_new_one_goes_on_both_and_one_that_is_there_is_changed_where_it_is(self):
        start = self.names()
        self.assertEqual(self.names("phone"), start)  # the hub's list starts with the same ones
        said = self.gi("view", "Reviews", "what=topic", "step=review")
        self.assertIn("On the Mac it is a button", said)
        self.assertIn("On the phone it is a button", said)
        self.assertEqual(self.find("Reviews"), self.find("Reviews", "phone"))

        self.gi("view", "Reviews", "order=new")
        self.assertEqual([self.find("Reviews", on)["order"] for on in ("mac", "phone")], ["new", "new"])
        backs = [line.partition("as it was: ")[2] for line in self.gi("view", "Reviews", "order=old").splitlines() if "as it was: " in line]
        self.assertEqual(["--on=mac" in backs[0], "--on=phone" in backs[1], len(backs)], [True, True, 2])
        self.gi(*shlex.split(backs[1])[1:])  # each side has its own way back
        self.assertEqual([self.find("Reviews", on)["order"] for on in ("mac", "phone")], ["old", "new"])

        self.gi("view", "Mac's", "what=plan", "--on", "mac")
        self.gi("view", "Phone's", "what=plan", "--on", "phone")
        self.assertNotIn("Phone's", self.names())
        self.assertNotIn("Mac's", self.names("phone"))
        self.assertIn("The phone has no view of that name", self.gi("view", "Mac's", "order=new"))
        self.assertIn("The Mac has no view of that name", self.gi("view", "Phone's", "order=new"))
        self.assertEqual([self.find("Mac's")["order"], self.find("Phone's", "phone")["order"]], ["new", "new"])
        self.assertNotIn("Phone's", self.names())
        self.assertIn("Phone's: what=plan", self.gi("view", "--on", "phone"))
        self.assertIn("no view called", self.gi("view", "Mac's", "--on", "phone", code=1))

        self.gi("view", "--on=phone", "--", "-x $(touch oops); 'q'", "what=plan")
        self.assertIn("-x $(touch oops); 'q'", self.names("phone"))
        said = self.gi("view", "Reviews", "--remove")
        self.assertEqual(said.count("To have it again"), 2)
        self.assertNotIn("Reviews", self.names() + self.names("phone"))

    def test_with_hermes_away_the_macs_is_made_and_it_says_so(self):
        self.ssh(GONE)
        said = self.gi("view", "Reviews", "what=topic")
        self.assertIn("On the Mac it is a button", said)
        self.assertRegex(said, r"Not on the phone: Hermes can't be reached\.")
        self.assertIn("Reviews", self.names())
        self.assertIn("can't be reached", self.gi("view", "Other", "what=topic", "--on", "phone", code=1))
        self.assertNotIn("Reviews", self.names("phone"))

    def test_an_older_hermes_that_knows_no_views_is_said_and_the_macs_stands(self):
        self.ssh('case "$*" in *"gi view"*) echo "gi: error: argument do: invalid choice: \'view\'" >&2; exit 2;; esac')
        said = self.gi("view", "Reviews", "what=topic")
        self.assertIn("older version", said)
        self.assertIn("Reviews", self.names())

    def test_the_phone_refuses_what_only_the_table_of_tasks_can_do(self):
        said = self.gi("view", "Mine", "what=task", "group=priority")
        self.assertIn("Not on the phone: the phone can't show a view by group=priority", said)
        self.assertIn("Mine", self.names())
        self.assertNotIn("Mine", self.names("phone"))
        self.assertIn("filters", self.gi("view", "Mine too", "what=task", 'filters=[["priority", 1]]', "--on", "phone", code=1))

    def stays(self, *args, why, **env):
        """Not on the phone, and not a word of it left the Mac."""
        before = self.sent()
        self.env.update(env)
        try:
            self.assertIn(why, self.gi("view", *args, "--on", "phone", code=1))
            self.assertIn(why, self.gi("view", *args))
        finally:
            for k in env:
                del self.env[k]
        self.assertEqual(self.sent(), before)
        self.assertNotIn(args[0], self.names("phone"))

    def test_a_name_that_names_a_private_note_never_leaves_the_mac(self):
        self.stays("private/Diary/a.md", "what=topic", why="it names a private note")
        self.assertIn("private/Diary/a.md", self.names())  # the Mac's own is made
        self.stays("Fine", "what=topic", "project=private/Diary/b", why="it names a private note")
        self.gi("view", "Plain", "what=topic")
        self.assertIn("it names a private note", self.gi("view", "Plain", "--rename", "private/Diary/c.md"))
        self.assertIn("Plain", self.names("phone"))  # there it keeps the name it had
        self.assertNotIn("Diary", self.sent())

    def test_a_private_topics_name_never_leaves_the_mac(self):
        from core import said
        book = said.Said(f"{self.home}/state", "mac")
        book.add({"ev": "topic", "id": "l1", "topic": "x1", "do": "new", "at": time.time(), "name": "quagga plan", "title": "Zebu barn", "private": True})
        for name in ("Quagga-Plan", "all of zebu barn"):
            self.stays(name, "what=topic", why="there is a private word in it")
        self.stays("Fine", "what=topic", "project=quagga plan", why="there is a private word in it")
        self.assertNotRegex(self.sent().lower(), "quagga|zebu")
        self.assertIn("On the phone it is", self.gi("view", "Quaggas", "what=topic"))  # another word

    def test_a_private_name_written_another_way_or_on_an_open_topic_stays_too(self):
        from core import said
        book = said.Said(f"{self.home}/state", "mac")
        new = {"ev": "topic", "do": "new", "at": time.time()}
        book.add({**new, "id": "l1", "topic": "x1", "name": "quagga plan", "title": "Zo\u00eb barn", "private": True}, {**new, "id": "l2", "topic": "x2", "name": "shed", "title": "Shed"},
                 {"ev": "topic", "id": "l3", "topic": "x2", "do": "note", "at": time.time(), "note": "wombat-diary", "private": True})
        for name in ("qua\u200bgga plan", "Zoe\u0308 barn", "ZOE BARN", "the wombat diary"):  # the first is saved as "quagga plan"
            self.stays(name, "what=topic", why="there is a private word in it")
        self.assertIn("On the phone it is", self.gi("view", "Shed", "what=topic"))

    def test_when_a_private_topics_words_are_gone_or_an_older_version_has_the_topics_nothing_goes(self):
        from core import said
        said.Said(f"{self.home}/state", "mac").add({"ev": "topic", "id": "l1", "topic": "x1", "do": "new", "at": time.time(), "name": "quagga plan", "private": True})
        os.rename(f"{self.home}/state/private.jsonl", f"{self.home}/aside")
        self.stays("Quagga plan", "what=topic", why="nothing here can tell if it is named")
        os.rename(f"{self.home}/aside", f"{self.home}/state/private.jsonl")
        self.assertIn("On the phone it is", self.gi("view", "Fine", "what=topic"))
        os.makedirs(f"{self.home}/sessions", exist_ok=True)
        self.write("sessions/topics.back", "")
        self.stays("Reviews", "what=topic", why="the topics aren't all in the record")

    def test_a_private_sessions_view_never_leaves_the_mac(self):
        self.session()
        self.assertIn("On the phone it is", self.gi("view", "Ordinary", "what=topic"))
        self.stays("By private", "what=topic", why="this session counts as private", GI_PRIVATE="1")
        self.session(guard=False)
        self.stays("Not guarded", "what=topic", why="this session counts as private")
        self.session(private=True, private_since="2026-01-02T00:00:00+0000")
        self.stays("Turned", "what=topic", why="this session counts as private")
        self.stays("Codex", "what=topic", why="this session counts as private", CODEX_THREAD_ID="x")

    def test_without_a_clear_yes_nothing_goes(self):
        self.write("silent", "#!/bin/sh\nexit 0\n")
        self.write("broken", "#!/bin/sh\necho yes\nexit 3\n")
        for name in ("silent", "broken"):
            os.chmod(f"{self.home}/{name}", 0o755)
        for n, program in enumerate((None, f"{self.home}/nowhere", f"{self.home}/silent", f"{self.home}/broken")):
            self.may_go(program)
            self.stays(f"View {n}", "what=topic", why="nothing here can tell")

    def test_with_the_phone_off_nothing_goes(self):
        record.Record(f"{self.home}/state", "mac").write(road.line(False))
        self.stays("Reviews", "what=topic", why="the phone is off")

    # --- the page's own way in ----------------------------------------------------

    def change(self, body, **headers):
        code, _, text = self.send("POST", "/view", self.by_page(**headers), json.dumps(body).encode() if not isinstance(body, bytes) else body)
        return code, text

    def test_the_phone_changes_its_own_with_the_mac_shut(self):
        self.ssh(GONE)
        self.start()
        first = self.waiting()
        self.assertEqual(([v["name"] for v in first["views"]], first["views_failed"]), (self.names("phone"), None))
        before = self.names()
        code, text = self.change({"name": "Mine", "new": True, "place": 1, "fields": ["what=topic", "status=needs"]})
        self.assertEqual((code, json.loads(text)["views"][0]["name"]), (200, "Mine"))
        self.assertEqual(self.change({"name": "Mine", "fields": ["order=new"]})[0], 200)
        self.assertEqual(self.change({"name": "Mine", "fields": [], "rename": "Yours", "place": 2})[0], 200)
        now = self.waiting()["views"]
        self.assertEqual((now[1]["name"], now[1]["order"]), ("Yours", "new"))
        self.assertEqual(self.change({"name": "Yours", "fields": [], "remove": True})[0], 200)
        self.assertEqual(self.waiting()["views"], first["views"])
        self.assertEqual(self.names(), before)

    def test_a_question_on_a_task_of_the_list_says_which_one(self):
        """So that the page has the two as one thing."""
        self.set(store=True)
        self.may_go(None)
        self.put("1", "Fix it")
        self.start()
        self.worker()
        card = self.until(lambda: next(iter(self.waiting()["cards"]), None))
        ref = self.json("queue")[0]["attrs"]["ref"]
        self.assertEqual(card["about"], ref)
        self.assertTrue(ref)

    def test_a_wrong_field_or_another_device_changes_nothing(self):
        self.start()
        good, was = {"name": "Mine", "new": True, "fields": ["what=topic"]}, self.waiting()["views"]
        for headers in ({"X-Forwarded-For": test_gi_page.MAC}, {"X-Forwarded-For": None}, {"Origin": "https://server.example:8443"}, {"Origin": None}, {"X-Gi-Page": None}, {"Content-Type": "text/plain"}):
            self.assertEqual(self.change(good, **headers)[0], 403, headers)
        for body in (b"", b"{", b"[]", {}, {"name": 1, "fields": []}, {"name": "Mine"}, {"name": "Mine", "fields": "what=topic"}, {"name": "Mine", "fields": [1]}, {"name": "Mine", "fields": ["x" * 201]}, {"name": "x" * 201, "fields": []},
                     {"name": "Mine", "fields": ["what=topic"] * 21}, {**good, "place": "1"}, {**good, "place": True}, {**good, "place": 0}, {**good, "rename": 3}, {**good, "rename": ["x"]}):
            self.assertEqual(self.change(body)[0], 400, body)
        for body, why in (({**good, "fields": ["colour=red"]}, "no field"), ({**good, "fields": ["what=mail"]}, "is one of"), ({**good, "name": was[0]["name"]}, "already"), ({"name": "Nope", "fields": [], "remove": True}, "no view called"),
                          ({**good, "fields": ["what=task", "group=priority"]}, "can't show"), ({**good, "name": "password: hunter2222"}, "Not saved"), ({**good, "name": " "}, "name")):
            code, text = self.change(body)
            self.assertEqual(code, 409, body)
            self.assertIn(why, json.loads(text)["text"])
        self.assertEqual(self.waiting()["views"], was)

    def test_a_list_that_does_not_read_is_said_and_keeps_nothing_else_back(self):
        path = f"{self.root}/.config/gi/views.json"
        with open(path, "w") as f:
            f.write("{")
        self.start()
        got = self.waiting()
        self.assertIsNone(got["views"])
        self.assertIn("doesn't read", got["views_failed"])
        self.assertIn("cards", got)
        self.assertEqual(self.change({"name": "Mine", "new": True, "fields": ["what=topic"]})[0], 409)
        with open(path) as f:
            self.assertEqual(f.read(), "{")


def main():
    """Side by side, each in a process of its own: most of a test is waiting for a server."""
    import subprocess
    names = [n for n in dir(Views) if n.startswith("test_")]
    one = lambda n: subprocess.run([sys.executable, __file__, f"Views.{n}"], capture_output=True, text=True)
    with ThreadPoolExecutor(5) as pool:
        done = [*pool.map(one, names)]
    failed = [r.stdout + r.stderr for r in done if r.returncode]
    if failed:
        sys.exit("\n".join(failed))
    paths.summary(done)


if __name__ == "__main__":
    unittest.main() if sys.argv[1:] else main()
