"""A project comes in when work on it starts: `topic take-in`, on a made-up vault."""
import os
import subprocess
import sys
import unittest

import test_steps
from test_topics import A

ts = test_steps.ts

LEDGER = """# Ledger

| # | Story | What | Status |
|---|---|---|---|
| 01 | [[01-signup]] | Customers sign up | `done` |
| 02 | [[02-old]] | Old | **`shipped`** — promoted |
| 03 | [[03-roads]] | Roads | parked |
| 04 | [[04-traps]] | Traps | `planned` 2026-12-01 |
| 05 | [[05-trap-ai]] | The AI lays traps | planned |
| 06 | [[06-regicide]] | A king | `in-progress` — half built |
| 07 | [[07-hill]] | Hill | committed |
| 08 | [[08-flags]] | Flags | reviewed 2026-11-15 (fix owed) |
| 09 | [[09-relics]] | Relics | `reviewed` |
| 10 | [[10-help]] | Help tables | `deployed` — `2457722` |
| 11 | [[11-keys]] | Keys | deployed |
| 12 | [[12-idea]] | An idea | needs-planning |
"""
OPEN = ["04-traps", "05-trap-ai", "06-regicide", "07-hill", "08-flags", "09-relics", "10-help", "11-keys", "12-idea"]
HEAD = "| Story | Topic | In a line | Ticked | Blocked, or why left out |\n|---|---|---|---|---|\n"
LIST = HEAD + """| 04-traps | Traps | Hidden traps | plan | |
| 05-trap-ai | Traps | | plan | |
| 06-regicide | Regicide | A king can fall | plan 1 | Waits for a playtest |
| 07-hill | King of the hill | Hold the hill | plan chunks | |
| 08-flags | Waiting for release | Built, not published | plan chunks review | |
| 09-relics | Waiting for release | | plan chunks review | |
| 10-help | Waiting for a check | Live, not looked at | plan chunks review release | |
| 11-keys | Waiting for a check | | plan chunks review release | |
| 12-idea | - | | | only an idea so far |
| 03-roads | - | | | parked |
"""


class Base(test_steps.Base):
    def setUp(self):
        super().setUp()
        self.stories = f"{ts.VAULT}/areas/x/game/stories"
        os.makedirs(self.stories)
        ts.write(f"{ts.VAULT}/areas/x/game/game.md", "---\ntype: project\narea: x\nstatus: active\ntodoist-label: game\nafter-build: review, release, check\n---\n")
        ts.write(f"{self.stories}/README.md", "# game\n\n## Stories\n\nThe table is in [[ledger]].\n")
        ts.write(f"{self.stories}/ledger.md", LEDGER)
        for name in ["01-signup", "02-old", "03-roads", *OPEN]:
            ts.write(f"{self.stories}/{name}.md", f"# {name[:2]} — {name[3:].capitalize()}\n\nWords.\n")
        ts.write(f"{self.stories}/06-regicide.md", "# 06 — Regicide: rules and AI\n\n## Chunk 1: Rules\n\n## Chunk 2: The AI\n")

    def take_in(self, text=None, project="game"):
        if text is None:
            return ts.topic_take_in([project], None)
        self.later(1)
        ts.write(f"{self.root}/list.md", text)
        return ts.topic_take_in([project], f"{self.root}/list.md")

    def game(self):
        return {t["name"]: t for p in ts.glance()["projects"] if p["project"] == "game" for t in p["topics"]}

    def queued(self, label="game"):
        return next((p["queue"] for p in ts.glance()["projects"] if p["project"] == label), False)

    def rows(self, text):
        return {c[0]: c for c in ([x.strip() for x in line.strip("|").split("|")] for line in text.splitlines() if line.startswith("| 0") or line.startswith("| 1"))}


class Listing(Base):
    def test_every_open_story_is_listed_and_no_finished_one(self):
        rows = self.rows(self.take_in())
        self.assertEqual(sorted(rows), sorted([*OPEN, "03-roads"]))
        self.assertEqual((rows["03-roads"][1], rows["03-roads"][4]), ("-", "parked"))
        self.assertEqual([rows[n][3] for n in OPEN], ["plan", "plan", "plan", "plan chunks", "plan chunks review", "plan chunks review",
                                                      "plan chunks review release", "plan chunks review release", ""])
        self.assertEqual(rows["06-regicide"][1:3], ["Regicide", "rules and AI"])
        self.assertEqual({rows["08-flags"][1], rows["09-relics"][1]}, {"Game waiting for release"})
        self.assertEqual({rows["10-help"][1], rows["11-keys"][1]}, {"Game waiting for a check"})

    def test_it_changes_nothing(self):
        before = ts.topic_lines()
        self.take_in()
        self.assertEqual(ts.topic_lines(), before)

    def test_a_status_it_cannot_read_has_to_be_decided(self):
        ts.write(f"{self.stories}/ledger.md", LEDGER.replace("| needs-planning |", "| waiting on a friend |"))
        self.assertEqual(self.rows(self.take_in())["12-idea"][1], "?")

    def test_two_stories_with_one_title_do_not_share_a_topic_unsaid(self):
        ts.write(f"{self.stories}/05-trap-ai.md", "# 05 — Traps\n")
        rows = self.rows(self.take_in())
        self.assertNotEqual(rows["04-traps"][1], rows["05-trap-ai"][1])

    def test_the_list_it_prints_goes_in_as_it_is_when_nothing_is_undecided(self):
        self.take_in(self.take_in())
        self.assertIn("idea", self.game())

    def test_the_index_is_read_where_there_is_no_ledger(self):
        os.remove(f"{self.stories}/ledger.md")
        ts.write(f"{self.stories}/README.md", "# game\n\n## Stories\n\n" + LEDGER.split("# Ledger")[1])
        self.assertIn("| 04-traps |", self.take_in())


class Going(Base):
    def test_the_corrected_list_makes_the_topics_in_its_order(self):
        said = self.take_in(LIST)
        self.assertIn("topics are its queue", said.replace("topics' order", "topics are its queue"))
        self.assertTrue(self.queued())
        game = self.game()
        self.assertEqual(sorted(game), ["king-of-the-hill", "regicide", "traps", "waiting-for-a-check", "waiting-for-release"])
        ordered = sorted(game.values(), key=lambda t: t["place"])
        self.assertEqual([t["name"] for t in ordered], ["traps", "regicide", "king-of-the-hill", "waiting-for-release", "waiting-for-a-check"])
        ahead = {n: next(s["name"] for s in t["steps"] if not s["done"]) for n, t in game.items()}
        self.assertEqual(ahead, {"traps": "Build", "regicide": "The AI", "king-of-the-hill": "Review",
                                 "waiting-for-release": "Release", "waiting-for-a-check": "Check"})
        self.assertEqual((game["regicide"]["state"], game["regicide"]["line"]), ("blocked", "Waits for a playtest"))

    def test_stories_that_only_wait_share_one_set_of_steps_others_have_their_own(self):
        self.take_in(LIST)
        game = self.game()
        self.assertEqual([s["name"] for s in game["waiting-for-release"]["steps"]], ["Plan", "Build", "Review", "Release", "Check"])
        self.assertEqual(len(game["traps"]["steps"]), 1 + 2 * 4)
        kept = ts.topics_kept()[0]
        self.assertEqual(kept["waiting-for-release"]["notes"], ["08-flags", "09-relics"])
        self.assertEqual(kept["traps"]["notes"], ["04-traps", "05-trap-ai"])

    def test_a_story_that_is_on_a_topic_keeps_it_with_its_id_and_ticks(self):
        ts.topic_new("Hill game: the old one", "game")
        ts.topic_add("hill-game", "07-hill")
        ts.topic_steps("hill-game", "07-hill")
        ts.topic_step("hill-game", "plan", "done")
        before = ts.topics_work()["hill-game"]
        self.assertEqual(self.rows(self.take_in())["07-hill"][1], "hill-game")
        self.take_in(LIST)
        after = ts.topics_work()["hill-game"]
        self.assertNotIn("king-of-the-hill", ts.topics_work())
        self.assertEqual((after["id"], [(s["id"], s["done"]) for s in after["steps"]]), (before["id"], [(s["id"], s["done"]) for s in before["steps"]]))

    def test_nothing_is_in_when_one_row_is_wrong(self):
        ts.topic_join("elsewhere", "Another project's", "proj")
        wrong = {"a story twice": LIST + "| 04-traps | Traps | | plan | |\n",
                 "an open story missing": LIST.replace("| 12-idea | - | | | only an idea so far |\n", ""),
                 "left out without a why": LIST.replace("only an idea so far", ""),
                 "undecided": LIST.replace("| 12-idea | - |", "| 12-idea | ? |"),
                 "no such note": LIST + "| 99-nothing | Nothing | | | |\n",
                 "no such chunk": LIST.replace("| plan 1 |", "| plan 7 |"),
                 "a word that is no step": LIST.replace("| plan 1 |", "| plan built |"),
                 "nothing left to do": LIST.replace("plan chunks review release |", "plan chunks review release check |"),
                 "another project's topic": LIST.replace("| King of the hill |", "| Elsewhere |"),
                 "no name": LIST.replace("| King of the hill |", "| !!! |")}
        before = ts.topic_lines()
        for why, text in wrong.items():
            with self.assertRaises(ts.Stop, msg=why):
                self.take_in(text)
            self.assertEqual(ts.topic_lines(), before, why)
        self.assertFalse(self.queued())

    def test_cut_off_halfway_nothing_is_in(self):
        """Criterion 12."""
        before, calls, real = ts.topic_lines(), [], ts.step_lines

        def breaks(*a, **kw):
            calls.append(1)
            if len(calls) == 3:
                raise KeyboardInterrupt
            return real(*a, **kw)

        ts.step_lines = breaks
        self.addCleanup(setattr, ts, "step_lines", real)
        with self.assertRaises(KeyboardInterrupt):
            self.take_in(LIST)
        self.assertEqual(ts.topic_lines(), before)

    def test_run_twice_the_second_is_refused(self):
        self.take_in(LIST)
        lines = ts.topic_lines()
        with self.assertRaisesRegex(ts.Stop, "taken in already"):
            self.take_in(LIST)
        with self.assertRaisesRegex(ts.Stop, "taken in already"):
            self.take_in()
        self.assertEqual(ts.topic_lines(), lines)

    def test_the_folder_or_the_note_will_do_for_the_project(self):
        self.assertIn("| 04-traps |", self.take_in(project="game"))
        with self.assertRaises(ts.Stop):
            self.take_in(project="nothing")

    def test_a_session_takes_up_the_next_step_of_a_topic_it_made(self):
        self.take_in(LIST)
        self.begins(A, "impl", "regicide")
        self.assertEqual(self.stands("regicide"), ("works", "The AI"))

    def test_a_publish_session_takes_release_on_the_shared_topic(self):
        self.take_in(LIST)
        self.begins(A, "publish", "waiting-for-release")
        self.assertEqual(self.stands("waiting-for-release"), ("works", "Release"))


class Unwritten(Base):
    def test_a_row_of_the_table_with_no_note_yet_is_a_story_all_the_same(self):
        os.remove(f"{self.stories}/03-roads.md")
        os.remove(f"{self.stories}/04-traps.md")
        self.take_in(LIST)
        self.assertEqual(ts.topics_kept()[0]["traps"]["notes"], ["04-traps", "05-trap-ai"])


class ReviewFinds(Base):
    """The review, finds 1 to 4."""

    def test_a_word_in_another_cell_does_not_make_an_open_story_finished(self):
        for what in ("dropped flags come back", "shipped goods", "done by hand", "parked cars"):
            ts.write(f"{self.stories}/ledger.md", LEDGER.replace("| Hill | committed |", f"| {what} | committed |"))
            self.assertEqual(self.rows(self.take_in())["07-hill"][3], "plan chunks", what)
            with self.assertRaisesRegex(ts.Stop, "07-hill", msg=what):
                self.take_in(LIST.replace("| 07-hill | King of the hill | Hold the hill | plan chunks | |\n", ""))

    def test_the_finished_ones_route_cannot_read_are_named(self):
        head = self.take_in().split("| Story |")[0]
        self.assertIn("02-old", head)
        self.assertNotIn("01-signup", head)

    def done_topic(self):
        ts.topic_new("Old hill: done with", "game")
        ts.topic_add("old-hill", "07-hill")
        ts.topic_done("old-hill")

    def test_an_open_story_on_a_done_topic_is_not_taken_in_until_it_is_reopened(self):
        self.done_topic()
        row = self.rows(self.take_in())["07-hill"]
        self.assertEqual(row[1], "?")
        self.assertIn("old-hill", row[4])
        before = ts.topic_lines()
        with self.assertRaisesRegex(ts.Stop, "topic reopen old-hill"):
            self.take_in(LIST)
        self.assertEqual(ts.topic_lines(), before)
        ts.topic_reopen("old-hill")
        self.take_in(LIST)

    def there(self, plan_done):
        ts.topic_new("Traps: there already", "game")
        ts.topic_add("traps", "03-roads")
        ts.topic_steps("traps", "03-roads")
        if plan_done:
            ts.topic_step("traps", "plan", "done")

    def plan(self):
        return next(s for s in ts.topics_work()["traps"]["steps"] if not s["n"])

    def test_a_story_that_joins_never_ticks_a_plan_that_waits(self):
        self.there(False)
        before = ts.topic_lines()
        with self.assertRaisesRegex(ts.Stop, "04-traps.*plan"):
            self.take_in(LIST)
        self.assertEqual(ts.topic_lines(), before)
        self.take_in(LIST.replace("| Hidden traps | plan |", "| Hidden traps | |").replace("| 05-trap-ai | Traps | | plan |", "| 05-trap-ai | Traps | | |"))
        self.assertFalse(self.plan()["done"])

    def test_a_story_with_no_plan_does_not_join_an_approved_one(self):
        self.there(True)
        before = ts.topic_lines()
        with self.assertRaisesRegex(ts.Stop, "05-trap-ai.*plan"):
            self.take_in(LIST.replace("| 05-trap-ai | Traps | | plan |", "| 05-trap-ai | Traps | | |"))
        self.assertEqual(ts.topic_lines(), before)
        ticked = self.plan()
        self.take_in(LIST)
        self.assertEqual(self.plan(), ticked)

    def test_a_reason_to_block_a_topic_that_is_there_is_not_dropped_unsaid(self):
        self.there(True)
        with self.assertRaisesRegex(ts.Stop, "topic blocked traps"):
            self.take_in(LIST.replace("| Hidden traps | plan | |", "| Hidden traps | plan | Waits |"))

    def test_what_is_left_to_do_takes_out_the_step_word_and_keeps_the_text(self):
        said = self.take_in(LIST)
        self.assertNotIn("Status column", said)
        self.assertIn("the column with the step word", said)
        self.assertIn("Keep the text", said)


class Command(Base):
    def test_through_the_command_itself_nothing_waits_on_its_own_lock(self):
        ts.write(f"{self.root}/list.md", LIST)
        code = f"""
import importlib.machinery, sys
sys.path.insert(0, {os.path.dirname(os.path.abspath(__file__))!r})
ts = importlib.machinery.SourceFileLoader("ts", {ts.__file__!r}).load_module()
ts.VAULT, ts.STATE, ts.app.SESSIONS, ts.app.PROJECTS = {ts.VAULT!r}, {ts.STATE!r}, {ts.app.SESSIONS!r}, {ts.app.PROJECTS!r}
ts.hermes = lambda *a: '{{"columns": {{}}}}'
ts.app.terminals, ts.app.run = lambda wait=None: [], lambda argv, **kw: None
for argv in (["game"], ["game", "--go", {self.root + "/list.md"!r}]):
    assert ts.main(["topic", "take-in", *argv]) == 0
assert ts.main(["topic", "queue", "game", "--off"]) == 0
"""
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("counts again", r.stdout)


class Back(Base):
    def test_off_the_index_counts_again_and_the_topics_stay(self):
        self.take_in(LIST)
        ids = {n: t["id"] for n, t in self.game().items()}
        self.assertIn("counts again", ts.topic_queue_off("game"))
        self.assertFalse(self.queued())
        self.assertIn(ts.INDEX_COUNTS, ts.glance_text("game"))
        self.assertEqual({n: t["id"] for n, t in self.game().items()}, ids)
        with self.assertRaises(ts.Stop):
            ts.topic_queue_off("game")
        ts.topic_queue("game")
        self.assertTrue(self.queued())

    def test_taken_in_again_after_off_keeps_what_is_there(self):
        self.take_in(LIST)
        ids = {n: t["id"] for n, t in self.game().items()}
        ts.topic_queue_off("game")
        self.take_in(LIST)
        self.assertEqual({n: t["id"] for n, t in self.game().items()}, ids)
        self.assertTrue(self.queued())


if __name__ == "__main__":
    unittest.main()
