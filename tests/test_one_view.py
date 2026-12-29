"""One rule for which project a task is in (`what-now.py`), the lines of Projects' left side
(`core/one_view.py`), and a task's snooze on Hermes. Made-up tasks only."""
import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest

from paths import ROOT

from adapters.store_todoist import has
from core import one_view

sys.path.insert(1, f"{ROOT}/tests/hermes")
import made_up_private  # noqa: E402  (what-now stops without its settings)
spec = importlib.util.spec_from_file_location("what_now_65", f"{ROOT}/hermes/what-now.py")
wn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wn)


class Under(unittest.TestCase):
    NOTES = {"shed": True, "attic": True, "old-roof": False}

    def under(self, *labels):
        return wn.under(list(labels), self.NOTES)

    def test_a_project_notes_label_wins_and_an_active_one_first(self):
        self.assertEqual(self.under("aardvark", "shed"), "shed")
        self.assertEqual(self.under("shed", "attic"), "attic")
        self.assertEqual(self.under("old-roof", "shed"), "shed")  # A finished note's comes after
        self.assertEqual(self.under("old-roof", "credit-cards"), "old-roof")

    def test_else_the_first_other_label_by_name_and_save_money_last(self):
        self.assertEqual(self.under("save-money", "monthly-budget", "Credit-cards"), "Credit-cards")
        self.assertEqual(self.under("save-money", "travel"), "travel")
        self.assertEqual(self.under("save-money"), "save-money")

    def test_a_label_that_says_origin_or_state_never_counts(self):
        labels = ["agent", "agent-x", "via-voice", "filed-hermes", "gmail", "calendar", "capture", "question", "health", "needs-triage",
                  "backlog", "moved-to-backlog", "dropped", "doing", "waiting", "pin", "important", "review", "ask", made_up_private.SETTINGS["employer"], "phone", "m.10"]
        self.assertIsNone(self.under(*labels))
        self.assertEqual(self.under(*labels, "travel"), "travel")

    def test_every_label_the_mac_calls_no_topic_is_none_here_too(self):
        import re
        with open(f"{ROOT}/bin/task-session", encoding="utf-8") as f:
            theirs = re.search(r'NOT_TOPIC = re\.compile\(r"([^"]+)"', f.read())[1]
        self.assertTrue(wn.NOT_UNDER.pattern.startswith(theirs))

    def test_a_saved_filter_reads_the_same_project(self):
        item = {"project": None, "topics": ["credit-cards", "review"], "under": "credit-cards", "area": "financial", "context": None,
                "priority": 4, "minutes": None, "due": None}
        got = has(item, "todo", {"shed"})
        self.assertEqual((got["project"], got["topic"]), ("credit-cards", ["credit-cards", "review"]))  # it stays a label too
        got = has({**item, "topics": ["shed", "review"], "under": "shed"}, "todo", {"shed"})
        self.assertEqual((got["project"], got["topic"]), ("shed", ["review"]))
        del item["under"]  # An older Hermes
        self.assertIsNone(has(item, "todo", {"shed"})["project"])


class Notes(unittest.TestCase):
    """The project notes as files, in a vault of their own."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, wn, "VAULT", wn.VAULT)
        wn.VAULT = folder.name

    def note(self, path, status, body="Words, and no list.\n"):
        os.makedirs(os.path.dirname(f"{wn.VAULT}/{path}"), exist_ok=True)
        with open(f"{wn.VAULT}/{path}", "w", encoding="utf-8") as f:
            f.write(f"---\ntype: project\nstatus: {status}\ntodoist-label: {os.path.basename(path)[:-3]}\n---\n{body}")

    def under(self, *labels):
        return wn.under(list(labels), wn.note_labels())

    def test_an_active_note_with_no_list_is_a_project(self):
        self.note("areas/work/shed/shed.md", "active")
        self.assertEqual(self.under("aardvark", "shed"), "shed")

    def test_a_done_and_a_someday_note_keep_their_label_and_come_after_an_active_one(self):
        self.note("areas/home/zz-done/zz-done.md", "done", "- a line\n")
        self.note("areas/home/zz-someday/zz-someday.md", "someday")
        self.note("areas/home/zzz-active/zzz-active.md", "active")
        for label in ("zz-done", "zz-someday"):
            self.assertEqual(self.under("aardvark", label), label)
            self.assertEqual(self.under(label, "zzz-active"), "zzz-active")

    def test_the_folders_that_are_left_out_stay_out(self):
        for folder in ("private", "_archive", "_templates", ".trash"):
            self.note(f"{folder}/zz-{folder.strip('._')}.md", "active")
        self.assertEqual(wn.note_labels(), {})


BAD_FILES = ('{"t9101": 17979', "", '"word"', "[1]", "null")  # half a file, an empty one, and no map at all
BAD_TIMES = ('"word"', "null", "true", "[1]", "NaN", "Infinity", "1" + "0" * 400)


class Snoozes(unittest.TestCase):
    """`snooze.json` as it might be found: what can't be read counts as not there."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, wn, "SNOOZE_STATE", wn.SNOOZE_STATE)
        wn.SNOOZE_STATE = f"{folder.name}/snooze.json"

    def read(self, text):
        with open(wn.SNOOZE_STATE, "w", encoding="utf-8") as f:
            f.write(text)
        return wn.snoozes()

    def test_a_file_that_does_not_read_is_empty(self):
        for text in BAD_FILES:
            with self.subTest(text=text):
                self.assertEqual(self.read(text), {})

    def test_a_bad_time_is_none_and_the_others_stay(self):
        for bad in BAD_TIMES:
            with self.subTest(bad=bad[:20]):
                self.assertEqual(self.read(f'{{"a": {bad}, "b": 1797900000000}}'), {"b": 1797900000000})


def topic(state):
    return {"state": state}


def project(label, *states, sessions=(), cards=()):
    return {"project": label, "topics": [topic(s) for s in states], "sessions": list(sessions), "cards": list(cards)}


def task(tid, under, area="home"):
    return {"id": tid, "under": under, "area": area}


class Lines(unittest.TestCase):
    def made(self):
        projects = [project("blocked-one", "blocked", "done"), project("finished", "done"), project("still-open", "done"),
                    project("asked", "works"), project("two", "planned", "stopped"), project("empty"), project("talk", sessions=[1]), project(None, "idea")]
        tasks = [task("t1", "still-open"), task("t2", "asked"), task("t3", "credit-cards", "financial"), task("t4", "credit-cards", "financial"),
                 task("t5", None, "financial"), task("t6", None), task("t7", None, "inbox")]
        needs = [{"project": "asked", "task": "t2"}, {"project": "asked", "task": None}, {"project": None, "task": "t5"},
                 {"project": None, "task": None}, {"project": None, "task": "t-closed"}]
        return projects, tasks, needs, one_view.lines(projects, tasks, needs)

    def test_each_line_stands_where_its_most_pressing_part_does(self):
        *_, got = self.made()
        self.assertEqual([(l["project"] or l["area"], l["state"]) for l in got], [
            ("asked", "needs"), ("two", "stopped"), ("blocked-one", "blocked"), ("still-open", "tasks"), ("credit-cards", "tasks"),
            ("finished", "done"), ("talk", "done"),
            ("home", "tasks"), ("financial", "needs"), ("inbox", "tasks"), (None, "needs")])

    def test_every_task_and_every_card_is_on_one_line(self):
        _, tasks, needs, got = self.made()
        self.assertEqual(sum(l["tasks"] for l in got), len(tasks))
        self.assertEqual(sum(l["needs"] for l in got), len(needs))

    def test_each_line_says_what_the_left_side_writes(self):
        projects = [{"project": "shed", "topics": [{"state": "done", "title": "Roof"}, {"state": "planned", "title": "Paint"}], "sessions": [], "cards": []},
                    project("talk", sessions=[1]), project(None, "idea")]
        projects[2]["topics"][0]["title"] = "Unfiled"
        tasks = [task("t1", "shed"), task("t2", "credit-cards", "financial"), task("t3", None, "home")]
        needs = [{"project": "shed", "task": "t1", "id": "t:t1"}, {"project": None, "task": "t3", "id": "t:t3"}]
        got = {l["project"] or l["area"]: l for l in one_view.lines(projects, tasks, needs, notes={"shed", "talk"})}
        self.assertEqual({k: (l["name"], l["rest"], l["state"], l["first"], l["side"], l["ids"]) for k, l in got.items()}, {
            "shed": ("shed", "planned", "needs", "Paint", "1 of 2 done", ["t:t1"]),
            "talk": ("talk", "done", "done", "", "1 session", []),
            "credit-cards": ("Credit cards", "tasks", "tasks", "", "1 task", []),
            "home": ("Home", "tasks", "needs", "", "1 task", ["t:t3"]),
            None: ("No project", "idea", "idea", "Unfiled", "0 of 1 done", [])})

    def test_the_numbers_hold_with_none_one_and_forty(self):
        for n in (0, 1, 40):
            got = one_view.lines([], [task(f"t{i}", "shed") for i in range(n)], [{"project": "shed", "task": f"t{i}"} for i in range(n)])
            self.assertEqual((sum(l["needs"] for l in got), sum(l["tasks"] for l in got)), (n, n))


class NothingOpen(unittest.TestCase):
    """A line for every active or warm project, also an empty one."""

    def got(self, projects=(), tasks=(), needs=(), **more):
        return {l["project"] or l["area"]: l for l in one_view.lines(list(projects), list(tasks), list(needs), **more)}

    def test_an_active_note_with_nothing_has_a_line_and_one_without_the_list_has_none(self):
        line = self.got(notes={"empty"}, live={"empty"})["empty"]
        self.assertEqual((line["state"], line["rest"], line["side"], line["first"], line["ids"]), ("nothing", "nothing", "", "", []))
        self.assertEqual(self.got(notes={"empty"}), {})  # as Hermes calls it today

    def test_it_stands_after_only_tasks_and_before_done(self):
        projects = [project("finished", "done"), project("going", "planned")]
        got = self.got(projects, [task("t1", "errands"), task("t2", None)], live={"empty", "Also"})
        self.assertEqual(list(got), ["going", "errands", "Also", "empty", "finished", "home"])

    def test_a_topic_a_task_or_a_card_and_it_stands_where_it_did(self):
        projects = [project("finished", "done"), project("going", "planned")]
        tasks, needs = [task("t1", "errands")], [{"project": "asked", "task": None}]
        live = {"finished", "going", "errands"}
        self.assertEqual(self.got(projects, tasks, needs, live=live), self.got(projects, tasks, needs))
        asked = self.got(needs=needs, live={"asked"})["asked"]
        self.assertEqual((asked["state"], asked["rest"]), ("needs", "nothing"))  # answered or filtered away, nothing is left

    def test_sessions_alone_are_nothing_open_and_still_counted_at_the_right(self):
        line = self.got([project("talk", sessions=[1])], live={"talk"})["talk"]
        self.assertEqual((line["state"], line["side"]), ("nothing", "1 session"))

    def test_one_whose_only_card_is_put_off_says_so(self):
        off = [{"project": "cards", "task": None}]
        line = self.got(live={"cards"}, off=off)["cards"]
        self.assertEqual((line["state"], line["side"], line["needs"], line["ids"]), ("nothing", "1 put off", 0, []))
        self.assertEqual(self.got(live={"cards"}, off=off * 2)["cards"]["side"], "2 put off")
        self.assertEqual(self.got(tasks=[task("t1", "cards")], live={"cards"}, off=off)["cards"]["side"], "1 task")
        self.assertEqual(self.got([project("cards", "done")], live={"cards"}, off=off)["cards"]["side"], "1 of 1 done")
        self.assertEqual(self.got(needs=off, live={"cards"}, off=off)["cards"]["side"], "")  # one is due: it isn't the only card

    def test_a_someday_or_done_note_gets_no_line_for_a_put_off_card_alone(self):
        self.assertEqual(self.got(notes={"later"}, off=[{"project": "later", "task": None}]), {})

    def test_the_numbers_stay_as_they_were(self):
        projects, tasks, needs = [project("asked", "works")], [task("t1", "asked"), task("t2", None)], [{"project": "asked", "task": "t1"}]
        for live in (frozenset(), {"asked", "empty", "other"}):
            got = self.got(projects, tasks, needs, live=live)
            self.assertEqual((sum(l["needs"] for l in got.values()), {k: l["tasks"] for k, l in got.items() if l["tasks"]}), (1, {"asked": 1, "home": 1}))


class Practice(unittest.TestCase):
    """`what-now.py board` and `todoist-ops.py snooze` on the made-up Todoist."""

    @classmethod
    def setUpClass(cls):
        import test_shapes
        cls.made = test_shapes.Made(None)

    @classmethod
    def tearDownClass(cls):
        cls.made.stop()

    def run_script(self, script, *args):
        return self.made.json([sys.executable, f"{self.made.root}/.hermes/scripts/{script}", *args])

    def open_ones(self):
        return {t["id"]: t for name, items in self.run_script("what-now.py", "board")["columns"].items() if name != "done" for t in items}

    def test_a_snooze_is_on_the_board_until_it_ends_and_the_task_is_unchanged(self):
        before = self.open_ones()
        self.assertEqual(before["t9101"]["under"], "bandroom-remodel")
        self.assertIsNone(before["t9101"]["asleep"])
        until = int(time.time() * 1000) + 3600000
        ranked = self.run_script("what-now.py", "--json")["items"]
        self.run_script("todoist-ops.py", "snooze", "t9101", str(until), "--via", "claude")
        self.run_script("todoist-ops.py", "snooze", "t9105", str(int(time.time() * 1000) - 1), "--via", "claude")  # over already
        after = self.open_ones()
        self.assertEqual((after["t9101"]["asleep"], after["t9105"]["asleep"]), (until, None))
        self.assertEqual({**after["t9101"], "asleep": None}, before["t9101"])
        self.assertEqual(self.run_script("what-now.py", "--json")["items"], ranked)  # `/now` and the ranking don't change
        self.run_script("todoist-ops.py", "snooze", "t9101", "none", "--via", "claude")
        self.assertIsNone(self.open_ones()["t9101"]["asleep"])

    def test_the_board_says_today_and_which_labels_have_a_note(self):
        got = self.run_script("what-now.py", "board")
        self.assertRegex(got["today"], r"^\d{4}-\d\d-\d\d$")
        self.assertTrue(all(isinstance(v, bool) for v in got["notes"].values()))

    def test_a_bad_file_leaves_the_board_and_the_next_snooze_repairs_it(self):
        path = f"{self.made.root}/.hermes/state/snooze.json"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        until = int(time.time() * 1000) + 3600000
        for text in ('{"t9101": 17979', '{"9105": "word"}'):
            with self.subTest(text=text):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                self.assertIsNone(self.open_ones()["t9101"]["asleep"])
                self.run_script("todoist-ops.py", "snooze", "t9101", str(until), "--via", "claude")
                with open(path, encoding="utf-8") as f:
                    self.assertEqual(json.load(f), {"9101": until})
                self.run_script("todoist-ops.py", "snooze", "t9101", "none", "--via", "claude")  # the other test wants it awake


if __name__ == "__main__":
    unittest.main()
