"""One place for decisions: a session looks before it asks, writes an answer down before it is dealt with, and
Messages says so on the Mac and the phone. Made-up sessions and notes in throwaway folders."""
import datetime
import json
import os
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock

from paths import PARTS, own, THEIRS, ROOT
import practice_lock

practice_lock.require()
from core import answers, decided, feed, road, said
from test_answers import DESK, OTHER, SECRET, WORKER, Scene

FILE = """---
type: note
---

# Decisions: paint

Dates are 2026 unless said.

## Colours

- The fence is green. Jordy, 12-20, card `paint:fence`.
- The guitar lesson is 40 minutes. Sam, 12-21, the sheet.
  Only for new people. (was: 30)

## Prices

| What | Now |
|---|---|
| Shed door | $50 |
"""


class Decided(Scene):
    def setUp(self):
        super().setUp()
        self.folder = f"{self.vault}/areas/home/paint"
        self.path = f"{self.folder}/decisions.md"

    def text(self):
        with open(self.path) as f:
            return f.read()

    def one(self, key):
        return next(c for c in self.ts.all_cards().values() if key in (c["key"], c["id"]))

    def said_of(self, key):
        """What Messages says of the answer on this card: (its word, its sentence)."""
        mid = self.one(key)["said"]
        return next((m["state"], m["says"]) for m in json.loads(self.cmd("messages"))["messages"] if m["id"] == mid)

    def filed(self, words="Which colour?", *more, by=WORKER):
        return self.ask(by, "paint", words, "--looked", "the notes; the order goes by it", *more)

    # --- the look before a question

    def test_a_question_is_stopped_once_and_filed_with_what_was_looked_at(self):
        self.put(self.path, FILE)
        self.put(f"{self.folder}/08-shed.md", "The shed is oak.\nThe guitar lesson may be 45 minutes on the live page.\n")
        out = self.cmd("ask", "paint", "How many minutes is the guitar lesson?", by=WORKER, ok=False)
        self.assertIn("Not asked yet", out)
        self.assertIn("The guitar lesson is 40 minutes.", out)
        self.assertIn("08-shed.md:2", out)
        self.assertNotIn("The shed is oak", out)
        self.assertEqual(self.ts.all_cards(), {})
        key = self.ask(WORKER, "paint", "How many minutes is the guitar lesson?", "--looked", "the live page: it isn't there")
        self.assertEqual(self.one(key)["looked"], "the live page: it isn't there")
        self.assertEqual(len(self.ts.all_cards()), 1)

    def test_what_has_no_stop(self):
        self.cmd("ask", "paint", "Try the door", "--todo", by=WORKER)
        self.cmd("ask", "t12", "On a task without a project?", by=WORKER)
        self.cmd("ask", "paint", own("Typed by Jordy?"))
        self.put(self.path, FILE)
        self.put(f"{self.folder}/07-x.md", "The plan\n" + PARTS + "\n## Choices\n\n### What colour is the fence?\n- Red (recommended)\n- Blue\n")
        out = self.cmd("ask", "paint", "Plan 7", "--plan", "--summary", "One", "--file", "07-x", by=WORKER)
        self.assertIn("filed as", out)
        self.assertIn("The fence is green.", out)
        self.assertEqual(len(self.ts.all_cards()), 4)

    def test_a_task_of_a_project_is_stopped_too(self):
        self.tasks[1]["under"] = "paint"
        self.assertIn("Not asked yet", self.cmd("ask", "t12", "Which brush?", by=WORKER, ok=False))
        self.assertEqual(self.ts.all_cards(), {})

    # --- what the page draws

    def page(self, name="paint", **how):
        return json.loads(self.cmd("decided", name, "--json", **how))

    def test_the_page_has_every_line_and_table_once_by_subject_in_the_files_order(self):
        self.put(self.path, FILE + "\n## Open\n\n- Which hinge?\n")
        got = self.page(by=WORKER)
        self.assertEqual((got["project"], got["vault"], got["note"], got["conflicts"]), ("paint", "vault", "areas/home/paint/decisions", []))
        self.assertEqual([(s["name"], s["n"]) for s in got["subjects"]], [("", 0), ("Colours", 2), ("Prices", 1), ("Open", 1)])
        self.assertEqual(got["total"], 3)  # what is open isn't decided
        intro, colours, prices, _ = (s["items"] for s in got["subjects"])
        self.assertEqual(intro, [{"text": "Dates are 2026 unless said."}])
        self.assertEqual(colours, [{"words": "The fence is green.", "src": "Jordy, 12-20, card `paint:fence`.", "was": "",
                                    "line": "The fence is green. Jordy, 12-20, card `paint:fence`."},
                                   {"words": "The guitar lesson is 40 minutes. Sam, 12-21, the sheet. Only for new people.", "src": "", "was": "30",
                                    "line": "The guitar lesson is 40 minutes. Sam, 12-21, the sheet. Only for new people. (was: 30)"}])
        self.assertEqual(prices, [{"head": ["What", "Now"], "rows": [["Shed door", "$50"]]}])

    def test_the_page_reads_smaller_headings_wrapped_lines_links_and_tables_as_they_are_written(self):
        self.put(self.path, own("# Decisions: paint\n\n- On top.\n\n## A\n\n### Under A\n\n1. Numbered. Jordy, 12-01, chat. (was: x (old))\n\nPlain words\nin two lines.\n\n"
                            "```\n## not a heading\n```\n\n| Who | Note |\n|:--|--:|\n| [[a|Sam]] | yes \\| no |\n"))
        got = self.page()
        self.assertEqual([s["name"] for s in got["subjects"]], ["", "A"])
        self.assertEqual(got["subjects"][0]["items"], [{"words": "On top.", "src": "", "was": "", "line": "On top."}])
        self.assertEqual(got["subjects"][1]["items"], [
            {"smaller": "Under A"}, {"words": "1. Numbered.", "src": own("Jordy, 12-01, chat."), "was": "x (old)"}, {"text": "Plain words\nin two lines."},
            {"text": "```\n## not a heading\n```"}, {"head": ["Who", "Note"], "rows": [["[[a|Sam]]", "yes \\| no"]]}])
        self.assertEqual(got["total"], 3)

    def test_the_page_drops_no_number_or_second_title_and_takes_no_sentence_for_who_said_it(self):
        self.put(self.path, "# Decisions: paint\n\n## A\n\n- It ends in\n  2027. No sooner.\n\nWe start in\n2026. Not before.\n\n# Later\n\n"
                            "- Never pay by debit. Use the blue card.\n- Nobody is asked. Index ground rule.\n- Two coats. Sam, sheet Q2.\n")
        items = self.page()["subjects"][0]["items"]
        self.assertEqual([i.get("words", i.get("text", i.get("smaller"))) for i in items],
                         ["It ends in", "2027. No sooner.", "We start in", "2026. Not before.", "Later",
                          "Never pay by debit. Use the blue card.", "Nobody is asked.", "Two coats."])

    def test_the_page_of_no_file_an_empty_one_and_two_versions(self):
        self.assertEqual(self.page()["file"], None)
        self.put(self.path, "")
        self.assertEqual((self.page()["total"], self.page()["subjects"]), (0, []))
        self.put(f"{self.folder}/decisions.sync-conflict-20261227-120000-ABCDEFG.md", "- x\n")
        self.assertEqual(self.page()["conflicts"], ["decisions.sync-conflict-20261227-120000-ABCDEFG.md"])
        self.assertIn("no project 'nothing'", self.cmd("decided", "nothing", "--json", ok=False))

    def test_the_glance_says_which_project_has_the_file(self):
        self.put(f"{self.vault}/areas/home/door/door.md", "---\ntype: project\narea: home\nstatus: active\n---\n")
        lines = lambda: {l["name"]: l.get("decisions") for l in json.loads(self.cmd("projects-at-a-glance", "--json"))["lines"] if l.get("project")}
        self.assertEqual(lines(), {"paint": None, "door": None})
        self.put(self.path, "")
        self.assertEqual(lines(), {"paint": True, "door": None})

    # --- writing it down

    def test_an_answer_is_dealt_with_once_it_is_written_down(self):
        key = self.filed()
        self.cmd("answer", key, "blue")
        self.assertEqual(self.said_of(key)[0], "saved")
        out = self.cmd("took", key, by=DESK, ok=False)
        self.assertIn(key, out)
        self.assertIn("--nothing-decided", out)
        self.assertIn(key, self.cmd("answers", "paint"))
        self.assertIn(key, self.cmd("decided", "paint", "--missing"))
        self.cmd("decide", "paint", "The gate is blue", "--under", "Colours", "--from", key, by=DESK)
        line = own(f"- The gate is blue. Jordy, {time.strftime('%m-%d')}, card `{key}`.")
        self.assertIn(line, self.text())
        self.cmd("took", key, by=DESK)
        self.assertNotIn(key, self.cmd("decided", "paint", "--missing"))
        self.assertEqual(self.said_of(key), ("dealt", f"Dealt with. Written down: {line[2:]}"))
        self.cmd("decide", "paint", "The gate is red", "--instead", "gate is blue", "--by", own("Jordy"), "--where", "chat", by=DESK)
        self.assertIn(own("(was: The gate is blue. Jordy, "), self.text())
        self.cmd("decide", "paint", "The gate is grey", "--instead", "gate is red", "--by", own("Jordy"), "--where", "chat", by=DESK)
        self.assertNotIn(key, self.text())  # its key went with the older line
        self.assertNotIn(key, self.cmd("decided", "paint", "--missing"))

    def test_several_at_once_are_all_taken_or_none(self):
        one, two, todo = self.filed(), self.filed("Which brush?"), self.cmd("ask", "paint", "Try it", "--todo", by=WORKER).split(" as ")[1].split(";")[0]
        for key in (one, two, todo):
            self.cmd("answer", key, "fine")
        self.cmd("decide", "paint", "The gate is blue", "--under", "Colours", "--from", one, by=DESK)
        out = self.cmd("took", one, two, todo, by=DESK, ok=False)
        self.assertEqual((one in out, two in out, todo in out), (False, True, False), out)
        self.assertEqual(self.said_of(one)[0], "saved")
        self.cmd("took", two, "--nothing-decided", by=DESK)
        self.cmd("took", one, todo, by=DESK)
        self.assertEqual([self.said_of(k) for k in (two, todo)], [("dealt", "Dealt with. Nothing was decided."), ("dealt", "Dealt with.")])
        self.assertIn("Nothing is missing", self.cmd("decided", "paint", "--missing"))

    def test_an_answer_that_was_ended_with_nothing_decided_is_dealt_with_without_the_flag(self):
        key = self.filed()
        self.cmd("answer", key, "blue")
        self.cmd("took", key, "--nothing-decided", by=DESK)
        self.assertIn("dealt with", self.cmd("took", key, by=DESK))
        self.assertEqual(self.said_of(key), ("dealt", "Dealt with. Nothing was decided."))

    def test_an_old_answer_that_is_over_already_says_dealt_with_and_can_still_be_marked(self):
        key = self.filed()
        self.cmd("answer", key, "blue")
        self.ts.note_passed(self.one(key)["said"], "over")  # as a version before this one took it
        self.assertEqual(self.said_of(key), ("dealt", "Dealt with."))
        self.assertIn(key, self.cmd("decided", "paint", "--missing"))
        self.cmd("took", key, "--nothing-decided", by=DESK)
        self.assertNotIn(key, self.cmd("decided", "paint", "--missing"))

    def test_a_plan_that_was_only_approved_needs_no_line_and_one_with_a_change_does(self):
        self.assertFalse(decided.owes({"ask": "plan"}, "Approved"))
        for text in ("Approved. Which? Red", "Change: smaller", "Approved. Changes: Part 1: smaller"):
            self.assertTrue(decided.owes({"ask": "plan"}, text), text)
        for card in ({"ask": "todo"}, {"ask": "send"}, {"ask": "choose", "change": {"room": "x"}}):
            self.assertFalse(decided.owes(card, "Red"), card)
        self.assertFalse(self.ts.owes({"ask": "choose", "hermes": "1"}, {"text": "Red"}))
        self.assertTrue(decided.owes({"ask": "heard"}, "Go ahead"))  # what the person outside answered

    def test_two_cards_of_one_key_are_told_apart_by_their_ids(self):
        key = self.filed()
        self.cmd("answer", key, "blue")
        first = self.one(key)
        self.ts.book().add({**{k: v for k, v in first.items() if k not in ("end", "said", "until", "n", "ts", "machine", "mark")}, "id": "second", "at": time.time()})
        self.cmd("answer", "second", "red")
        self.cmd("decide", "paint", "The gate is blue", "--under", "Colours", "--from", first["id"], by=DESK)
        self.assertIn(f"card `{first['id']}`", self.text())
        self.assertIn("second", self.cmd("took", "second", by=DESK, ok=False))
        self.cmd("took", first["id"], by=DESK)

    def test_a_changed_decision_is_one_line_and_names_the_note_that_is_out_of_date(self):
        self.put(self.path, FILE)
        self.put(f"{self.folder}/08-shed.md", "The guitar lesson takes 40 minutes.\nThe shed is 40 years old.\n")
        out = self.cmd("decide", "paint", "The guitar lesson is 45 minutes", "--instead", "guitar lesson", "--by", "Sam", "--where", "the live page", by=DESK)
        self.assertEqual(self.text(), FILE.replace("- The guitar lesson is 40 minutes. Sam, 12-21, the sheet.\n  Only for new people. (was: 30)",
                                                   f"- The guitar lesson is 45 minutes. Sam, {decided.day(FILE, datetime.date.today())}, the live page. (was: The guitar lesson is 40 minutes. Sam, 12-21, the sheet. Only for new people.)"))
        self.assertIn("08-shed.md:1", out)
        self.assertNotIn("08-shed.md:2", out)
        was = self.text()
        for part in ("no such words", "is"):  # none, or more than one
            self.assertIn("Nothing changed", self.cmd("decide", "paint", "It is new", "--instead", part, "--by", "desk", "--where", "x", by=DESK, ok=False))
        self.assertEqual(self.text(), was)

    def test_the_same_change_typed_twice_keeps_what_was_there_before(self):
        self.put(self.path, FILE)
        change = ("decide", "paint", "The fence is grey", "--instead", "fence is green", "--by", own("Jordy"), "--where", "chat")
        self.cmd(*change, by=DESK)
        was = self.text()
        self.assertIn("(was: The fence is green. Jordy, 12-20, card `paint:fence`.)", was)
        self.assertIn("Nothing changed", self.cmd(*change, by=DESK, ok=False))  # those words are only in what it was
        self.assertEqual(self.text(), was)
        whole = next(line for line in was.split("\n") if "is grey" in line)[2:]
        self.cmd("decide", "paint", "The fence is red", "--instead", whole, "--by", own("Jordy"), "--where", "chat", by=DESK)  # the whole line, as it stands there
        self.assertEqual(self.text().count("The fence is"), 2)

    def test_a_line_goes_under_its_own_heading_not_under_a_smaller_one_below_it(self):
        self.put(self.path, "## Colours\n\n- Green.\n\n### Inside\n\n- White.\n\n## Prices\n")
        self.cmd("decide", "paint", "The gate is blue", "--under", "Colours", "--by", own("Jordy"), "--where", "chat", by=DESK)
        self.assertEqual([h for _, _, h, words in decided.rows(self.text()) if "gate" in words], ["Colours"])

    def test_a_project_in_a_folder_of_others_has_its_own_file_and_only_its_own_note(self):
        shared = f"{self.vault}/areas/home/many"
        self.put(f"{shared}/Scraper.md", "---\ntype: project\narea: home\nstatus: active\n---\nThe gate opens at noon.\n")
        self.put(f"{shared}/other/other.md", "The gate of somebody else is purple.\n")
        out = self.cmd("ask", "Scraper", "What colour is the gate?", by=WORKER, ok=False)
        self.assertIn("opens at noon", out)
        self.assertNotIn("purple", out)
        self.cmd("decide", "Scraper", "The gate is red", "--under", "Gate", "--by", own("Jordy"), "--where", "chat", by=DESK)
        self.assertEqual(sorted(os.listdir(shared)), ["Scraper decisions.md", "Scraper.md", "other"])

    def test_looked_with_nothing_in_it_is_no_look(self):
        for empty in ("", " ", ".", "-", "yes", "12 34"):
            self.assertIn("Not asked yet", self.cmd("ask", "paint", "Which colour?", "--looked", empty, by=WORKER, ok=False), empty)
        self.assertEqual(self.ts.all_cards(), {})

    def test_a_decision_names_the_open_card_it_may_settle(self):
        key, other = self.filed("Which colour is the garden gate?"), self.filed("Who buys the brushes?")
        out = self.cmd("decide", "paint", "The garden gate is blue", "--under", "Colours", "--by", own("Jordy"), "--where", "chat", by=DESK)
        self.assertEqual((key in out, other in out), (True, False), out)
        self.assertIsNone(self.one(key)["end"])

    def test_the_first_decision_makes_the_file_and_a_heading_that_is_missing(self):
        self.assertIn("No decisions.md", self.cmd("decided", "paint"))
        self.cmd("decide", "paint", "Oil in spring", "--under", "Care", "--by", "desk", "--where", "its own choice", by=DESK)
        self.cmd("decide", "paint", "Oil twice.", "--under", "care", "--by", "desk", "--where", "its own choice", by=DESK)
        self.assertEqual(self.text().count("## Care"), 1)
        self.assertRegex(self.cmd("decided", "paint"), r"\d+: Care")
        self.cmd("decide", "paint", "Oil twice.", "--under", "care", "--by", "desk", "--where", "its own choice", by=DESK)
        self.assertEqual(self.text().count("Oil twice."), 1)

    def test_what_is_written_at_once_is_all_there(self):
        self.put(self.path, FILE)
        jobs = [threading.Thread(target=decided.change, args=(self.path, f"{self.top}/lock", lambda text, n=n: (decided.added(text or "", f"- Line {n}.", "Colours"), None))) for n in range(20)]
        [t.start() for t in jobs]
        [t.join() for t in jobs]
        self.assertEqual([n for n in range(20) if f"- Line {n}.\n" not in self.text()], [])
        turns = []

        def slow(text):  # Jordy saves the file in Obsidian after it was read
            if not turns:
                self.put(self.path, self.text() + "\n- Typed in Obsidian.\n")
            turns.append(1)
            return decided.added(text, "- From a session.", "Colours"), None
        decided.change(self.path, f"{self.top}/lock", slow)
        self.assertEqual(len(turns), 2)
        for line in ("- Typed in Obsidian.", "- From a session.", "| Shed door | $50 |"):
            self.assertEqual(self.text().count(line), 1)

    def test_a_private_answer_is_in_no_file_and_no_output(self):
        records = json.loads(self.ts.read(f"{self.top}/state/sessions.json"))
        records[OTHER].update(private=True, private_since="2026-01-01T00:00:00+0000")
        self.put(f"{self.top}/state/sessions.json", json.dumps(records))
        self.cmd("ask", "paint", f"About {SECRET}?", "--slug", "hush", "--looked", f"{SECRET} notes", by=OTHER)
        ident = self.one("paint:hush")["id"]
        self.cmd("answer", "paint:hush", f"yes {SECRET}")
        for args in (["decided", "paint", SECRET], ["decided", "paint", "--missing"], ["decided", "paint"], ["ask", "paint", f"{SECRET} again?"],
                     ["decide", "paint", "It is so", "--under", "X", "--from", ident], ["took", ident]):
            out = self.cmd(*args, by=WORKER, ok=False)
            self.assertNotIn(SECRET, out.replace(f'"{SECRET}"', ""), args)
        self.assertIn("1 private answer", self.cmd("decided", "paint", "gate", by=WORKER))
        self.assertIn("private", self.cmd("decide", "paint", "It is so", "--under", "X", "--by", own("Jordy"), "--where", "chat", by=OTHER, ok=False))
        self.assertFalse(os.path.exists(self.path))
        self.assertNotIn(SECRET, self.ts.read(f"{self.top}/state/gi/record.jsonl"))

    # --- Messages on the phone, and the versions beside this one

    def test_the_phone_gets_the_word_the_mac_has(self):
        self.ts.book().add(road.line(True))
        key = self.filed()
        self.cmd("answer", key, "blue")
        self.ts.cmd_views.write_views()

        def row():
            events = self.ts.book().record.refresh().events
            lines = [{**e, "n": n, "ts": events[0]["ts"], "machine": "mac"} for n, (_, e) in enumerate(sorted(road.outgoing(events, set()).items()), 1)]
            copy = unittest.mock.Mock(events=lines, machine="mac", heard={"road": road.VERSION})
            copy.state = lambda: unittest.mock.Mock(skipped=[])
            return next(m for m in feed.show([], copy)["msgs"] if m["kind"] == "answer")
        self.assertEqual((row()["state"], row()["says"]), self.said_of(key))
        n = len(self.ts.book().record.refresh().events)
        self.ts.cmd_views.write_views()
        self.assertEqual(len(self.ts.book().record.refresh().events), n)  # only when it changed
        self.cmd("took", key, "--nothing-decided", by=DESK)
        self.ts.cmd_views.write_views()
        self.assertEqual((row()["state"], row()["says"]), ("dealt", "Dealt with. Nothing was decided."))
        self.assertEqual(self.said_of(key), ("dealt", "Dealt with. Nothing was decided."))

    def test_an_older_version_reads_past_the_new_lines(self):
        """What `mac-160` made of the lines: `written`, `nothing` and `stands` were no words it knew."""
        m = {"ev": "said", "id": "a", "kind": "answer", "text": "x", "at": 1}
        extra = [{"ev": "passed", "said": "a", "how": how, "at": 2, "text": "t", "is": "dealt"} for how in ("written", "nothing", "stands")]
        self.assertTrue(all(said.fits(e) for e in extra))
        log = said.fold([m, *extra])[0]
        self.assertEqual((log["over"], log["came"], log["sent"]), (False, None, None))
        self.assertEqual(answers.stands({**log, "stands": None}, set(), 5)[0], "dealt")

    # --- where a session hears of it

    def test_the_start_line(self):
        self.assertEqual(self.cmd("decided", "paint", "--start"), "")
        self.put(self.path, FILE)
        out = self.cmd("decided", "paint", "--start")
        for words in (self.path, "task-session decided paint", "task-session decide paint"):
            self.assertIn(words, out)
        self.assertEqual(self.cmd("decided", "none", "--start"), "")


if __name__ == "__main__":
    unittest.main()
