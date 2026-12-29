"""Your own tasks in Overview on a computer without a server: `"tasks": "local"`, adapters/own_tasks.py. The real `task-session` over the real source; all data is made up."""
import datetime
import json
import os
import unittest

import paths  # noqa: F401: it says where the code is
import practice_lock
import shapes
from adapters import own_tasks
from core import buttons, settings
from test_items import item
from test_local import Local

practice_lock.require()

TODAY = datetime.date.today()
NOTE = "---\ntype: project\narea: home\nstatus: active\ntodoist-label: garden\n---\n"


def day(n):
    return str(TODAY + datetime.timedelta(n))


class Own(Local):
    def setUp(self):
        super().setUp()
        os.makedirs(f"{self.home}/areas/home/garden")
        with open(f"{self.home}/areas/home/garden/garden.md", "w") as f:
            f.write(NOTE)
        self.on(keep=True)

    def settings(self, **more):
        super().settings(**{"tasks": "local", **more})

    def run_(self, *args, who="person", **k):
        return self.items(*args, who=who, name="task-session", **k)

    def board(self, *args, **k):
        said = self.run_("board", *args, **k)
        return json.loads(said[said.index("{"):])

    def where(self, tid):
        """(its column, the task) on the board now."""
        return next(((c, t) for c, some in self.board()["columns"].items() for t in some if t["id"] == tid), (None, None))

    def new(self, title="Order the seeds", **more):
        return "t" + self.add(title, **more)[len("local:"):]


class Board(Own):
    def test_it_has_the_shape_of_the_servers_board(self):
        self.new("Plain")
        self.new("Whole", text="Two lines\nLeft off: at the gate", due=day(0), deadline=day(3), area="home", project="garden", priority=1, minutes=30, place="errands")
        self.new("Later", state="later", project="garden")
        self.new("Mine", state="doing")
        self.new("Theirs", state="waiting", due=day(4))
        self.run_("snooze", "t:" + self.new("Asleep"), "week")
        self.run_("done", self.new("Finished"))
        got = self.board()
        self.assertTrue(all(got["columns"].values()), "a task in each column")
        shapes.check("task-session-board", got)

    def test_the_words_the_order_and_the_columns(self):
        self.new("No date")
        self.new("Late", due=day(-2))
        self.new("Pressing", deadline=day(1))
        self.new("Kept", state="later", project="garden")
        got = self.board()
        self.assertEqual([t["title"] for t in got["columns"]["todo"]], ["Pressing", "Late", "No date"])
        kept = got["columns"]["backlog"][0]
        self.assertEqual((kept["source"], kept["project"], kept["note"], kept["under"], kept["area"]), ("backlog", "garden", "garden", "garden", "home"))
        self.assertEqual(got["facets"]["projects"], [{"value": "garden", "label": "garden"}])  # also with no task in it, so that one can be put there
        self.assertEqual([t["title"] for t in self.board("--project", "garden")["columns"]["backlog"]], ["Kept"])
        self.assertEqual(self.board("--project", "garden")["columns"]["todo"], [])

    def test_only_buttons_that_it_can_serve(self):
        self.new()
        self.new("Mine", state="doing")
        self.new("Kept", state="later")
        self.new("Theirs", state="waiting")
        for column, some in self.board()["columns"].items():
            for t in some:
                ids = {b["id"] for half in ("show", "more") for b in t["buttons"][half]}
                self.assertEqual(ids & {"start", "go", "pause", "desk", "unattended", "discuss", "store"}, set(), column)
                self.assertIn("done", ids)
                self.assertEqual(set(t["actions"]) & {"start", "go", "pause"}, set())
        self.assertIn("backlog", {b["id"] for b in self.board()["columns"]["todo"][0]["buttons"]["more"]})

    def test_what_has_no_button_is_refused_and_changes_nothing(self):
        tid = self.new()
        before = self.bytes()
        for args in (("open", tid), ("pause", tid), ("unattended", tid), ("request", tid, "do-it"), ("talk-task", tid, "x"), ("leftoff", tid, "x"), ("set", tid, "topic", "x"), ("set", tid, "agent", "agent")):
            with self.subTest(args=args):
                self.assertNotRegex(self.run_(*args, code=1, both=True), "Todoist|Traceback")
        self.assertEqual(self.bytes(), before)

    def test_a_projects_box_offers_a_task_only_here(self):
        words = lambda own, alone: {b.get("id") for b in box_buttons({"own": own}, alone)}
        self.assertIn("task", words(True, True))
        self.assertNotIn("room", words(True, True))
        self.assertNotIn("task", words(False, True))
        self.assertIn("task", words(False, False))


def box_buttons(thing, alone):
    got = buttons.of("project", thing, alone)
    return got["show"] + got["more"]


class Changes(Own):
    def test_add_change_finish_put_off_and_back(self):
        self.person("add", "Paint the gate", "project=garden", "--in", "local")
        tid = self.board()["columns"]["todo"][0]["id"]
        for what, value, field, there in (("priority", "1", "priority", 1), ("minutes", "30", "minutes", 30), ("context", "errands", "context", "errands"), ("area", "work", "area", "work"),
                                          ("due", day(5), "due", day(5)), ("due", "none", "due", None), ("project", "none", "under", None), ("project", "garden", "under", "garden"), ("minutes", "60", "minutes", 60)):
            with self.subTest(what=what, value=value):
                self.run_("set", tid, what, value)
                self.assertEqual(self.where(tid)[1][field], there)
        self.run_("doing", tid)
        self.assertEqual(self.where(tid)[0], "doing")
        self.run_("doing", tid, "--off")
        self.run_("not-now", tid)
        self.assertEqual(self.where(tid)[0], "backlog")
        self.run_("bring-back", tid)
        self.run_("waiting", tid, day(3))
        self.assertEqual([self.where(tid)[0], self.where(tid)[1]["due"]], ["waiting", day(3)])
        self.run_("bring-back", tid)
        self.assertEqual(self.where(tid)[0], "todo")
        self.run_("done", tid)
        self.assertEqual(self.where(tid)[0], "done")
        self.assertEqual(self.where(tid)[1]["title"], "Paint the gate")

    def test_a_put_off_task_is_put_off_in_its_own_file(self):
        """One place knows it: the list here is only a copy of that."""
        tid = self.new()
        self.run_("snooze", "t:" + tid, "week")
        until = self.where(tid)[1]["asleep"]
        self.assertAlmostEqual(until / 1000, datetime.datetime.now().timestamp() + 7 * 86400, delta=2 * 86400)
        self.assertIn("until", self.one(own_tasks.ref_of(tid)))
        self.assertIn("back", {b["id"] for b in self.where(tid)[1]["buttons"]["show"]})
        self.person("change", own_tasks.ref_of(tid), "until=")  # woken elsewhere
        self.assertIsNone(self.where(tid)[1]["asleep"])
        self.run_("snooze", "t:" + tid, "day")
        self.run_("unsnooze", "t:" + tid)
        self.assertNotIn("until", self.one(own_tasks.ref_of(tid)))

    def test_a_list_that_does_not_read_says_so_and_closes_nothing(self):
        tid = self.new()
        self.board()
        with open(self.file, "w") as f:
            f.write("{")
        self.assertIn("doesn't read", self.run_("board", code=1, both=True))
        self.assertIn("doesn't read", self.run_("done", tid, code=1, both=True))
        self.assertIn("doesn't read", self.run_("snooze", "t:" + tid, "day", code=1, both=True))
        self.assertEqual(self.bytes(), b"{")

    def test_a_put_off_it_will_never_take_does_not_stop_the_list(self):
        """Of a task that was forgotten, of mail, or left from a server this computer once had."""
        gone, stays = self.new(), self.new("Stays")
        self.person("forget", own_tasks.ref_of(gone))
        self.assertIn("isn't there", self.run_("snooze", "t:" + gone, "day", code=1, both=True))
        self.assertEqual([t["title"] for t in self.board()["columns"]["todo"]], ["Stays"])
        with open(f"{self.home}/sessions/state.json", "w") as f:
            json.dump({"in_main": [], "snoozed": {"e:abc": 4102444800000, "t6X7": 4102444800000}}, f)
        self.assertEqual([t["title"] for t in self.board()["columns"]["todo"]], ["Stays"])
        self.run_("snooze", "t:" + stays, "day")
        self.assertIsNotNone(self.where(stays)[1]["asleep"])

    def test_a_source_that_keeps_no_finished_ones_gives_a_list_without_them(self):
        self.source("plain", listed=[item(ref="local:abcdefgh", title="Order the seeds")], read={"local:abcdefgh": item(ref="local:abcdefgh", title="Order the seeds")}, level="personal")
        self.set = {"local": {**self.set["plain"], "keep": True}}
        self.settings()
        got = self.board()["columns"]
        self.assertEqual(([t["title"] for t in got["todo"]], got["done"]), (["Order the seeds"], []))


class Kept(Own):
    """The last list that Overview read, in a file."""

    def setUp(self):
        super().setUp()
        self.kept = f"{self.home}/sessions/projects-cache.json"
        self.ref = own_tasks.ref_of(self.new("Zebra", due=day(0), project="garden", text="Left off: Zebra"))
        self.run_("projects")
        self.assertIn("Zebra", self.words())

    def words(self):
        with open(self.kept) as f:
            return f.read()

    def test_only_its_user_can_read_the_file(self):
        self.assertEqual(os.stat(self.kept).st_mode & 0o777, 0o600)

    def test_another_agent_gets_nothing_from_it(self):
        for who in ("other", "worker", "cursor", "antigravity"):
            for args in (("projects",), ("projects-at-a-glance", "--json"), ("topics",)) if who == "other" else (("projects",),):
                with self.subTest(who=who, args=args):
                    self.run_("projects")
                    self.assertNotIn("Zebra", self.any(*args, who=who))

    def any(self, *args, who):
        """What it says, whether it does it or not."""
        try:
            return self.run_(*args, who=who, both=True)
        except AssertionError as e:
            self.assertNotIn("Traceback", str(e))
            return str(e)

    def test_it_goes_with_the_setting(self):
        self.assertIn("Zebra", self.any("projects", who="person"))
        for more in ({"tasks": None}, {"tasks": "elsewhere"}, {"server": {"hosts": ["box.invalid"], "scripts": "/x"}}):
            with self.subTest(more=more):
                self.settings()
                self.run_("projects")
                self.settings(**more)
                self.assertNotIn("Zebra", self.any("projects", who="person"))
        self.settings()
        self.run_("projects")
        self.on(keep=True, level="private")
        self.assertNotIn("Zebra", self.any("projects", who="person"))

    def test_a_forgotten_task_is_not_in_it(self):
        self.person("forget", self.ref)
        self.assertNotIn("Zebra", self.words())
        self.assertEqual(os.stat(self.kept).st_mode & 0o777, 0o600)
        self.assertNotIn("Zebra", self.files())


class Who(Own):
    def test_a_session_finishes_one_where_the_setting_says_so_and_changes_nothing_else(self):
        tid = self.new()
        before = self.bytes()
        for args in (("doing", tid), ("set", tid, "priority", "1"), ("not-now", tid), ("waiting", tid, day(2)), ("snooze", "t:" + tid, "day"), ("snooze", tid, "day"), ("unsnooze", "t:" + tid),
                     ("snoozes", json.dumps({tid: 4102444800000}))):
            with self.subTest(args=args):
                self.run_(*args, who="session", code=1)
        self.board()  # nothing waits to be sent by the next one that looks either
        self.assertEqual(self.bytes(), before)
        self.run_("done", tid, who="session")
        self.assertEqual(self.where(tid)[0], "done")
        other = self.new("Second")
        self.on(keep=True, sessions=["add"])
        self.assertIn("nothing was changed", self.run_("done", other, who="session", code=1, both=True))

    def test_a_private_session_and_another_agent_change_nothing(self):
        tid = self.new()
        for who in ("other", "worker", "cursor"):
            with self.subTest(who=who):
                self.run_("done", tid, who=who, code=1)
        self.session(private=True, guard=False)
        self.run_("done", tid, who="session", code=1)
        self.assertEqual(self.where(tid)[0], "todo")

    def test_another_agent_does_not_get_to_read_them(self):
        self.new("Zebra")
        for who in ("other", "worker", "cursor", "antigravity"):
            with self.subTest(who=who):
                self.assertNotIn("Zebra", self.run_("board", who=who, code=1, both=True))
        self.assertIn("Zebra", self.run_("board", who="session"))


class Setting(Own):
    def refused(self, words, *, code=1):
        self.assertRegex(own_tasks.refused(), words)
        self.assertRegex(self.run_("board", code=code, both=True), words)

    def test_it_is_refused_with_a_server_or_a_store_and_that_one_is_asked_as_before(self):
        self.new("Zebra")
        for name, value in (("server", {"hosts": ["box.invalid"], "scripts": "/x"}), ("store", "x"), ("hub", {"name": "x"}), ("page", "https://box.invalid")):
            with self.subTest(name=name):
                self.settings(**{name: value})
                self.assertFalse(own_tasks.wanted())
                said = self.run_("board", code=1, both=True)
                self.assertIn("isn't followed", said)
                self.assertNotIn("Zebra", said)

    def test_it_is_refused_where_it_is_set_up_wrong(self):
        self.settings(tasks="elsewhere")
        self.refused('can only be "local"')
        self.settings(tasks=True)
        self.refused('can only be "local"')
        self.on(level="private")
        self.refused("keeps the last task list")
        self.on(keep=False)
        self.refused("keeps the last task list")
        self.set.clear()
        self.settings()
        self.refused("no `local` under `sources`")

    def test_without_it_there_is_no_list_and_nothing_is_made(self):
        self.new("Zebra")
        with open(f"{self.config}/settings.json", "w") as f:
            json.dump({"vault": self.home, "sources": self.set}, f)
        self.assertIsNone(settings.tasks())
        self.assertIsNone(own_tasks.refused())
        self.assertEqual({k: v for k, v in self.board()["columns"].items() if v}, {})
        self.assertIn("no task list on this Mac", self.run_("done", "tabcdefgh", code=1, both=True))


if __name__ == "__main__":
    unittest.main()
