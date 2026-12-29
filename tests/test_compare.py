"""The nightly comparison, the Mac's side: the real `gi` here and on the practice Hermes, `links.py` and
`task-session cards` over the stand-in ssh. Made-up records only."""
import json
import os
import shutil
import subprocess
import sys
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()
import test_gi_hub
import test_gi_store
from test_gi_feed import card
from core import compare, record, road, said

WORD = "SECRETWORD"
GONE = test_gi_hub.GONE


class Compare(unittest.TestCase):
    for name in ("write", "git", "agent", "call", "gi", "json", "add", "worker", "end_workers", "until", "task"):
        locals()[name] = getattr(test_gi_hub.Hub, name)
    for name in ("todoist", "put", "there", "ssh", "calls", "set", "lines", "mac"):
        locals()[name] = getattr(test_gi_hub.Hub, name)

    def setUp(self):
        test_gi_store.Store.setUp(self)
        self.kept, self.state = f"{self.root}/.local/state/gi", f"{self.home}/state"
        self.book = said.Said(self.state, "mac")
        self.book.record.write(road.line(True))

    # the four files: each machine's own record, and the other's copy of it
    def files(self):
        return {"mac": (f"{self.state}/record.jsonl", f"{self.kept}/from/mac/record.jsonl"),
                "hermes": (f"{self.kept}/record.jsonl", f"{self.state}/from/hermes/record.jsonl")}

    def seen(self):
        return json.loads(self.call("sync", "--compare").stdout)

    def hermes_lines(self, n=3):
        there = record.Record(self.kept, "hermes")
        for i in range(n):
            there.write({"ev": "press", "id": f"p{i}", "at": 1.0, "card": "x", "do": "discuss", "text": "why"})

    def board(self):
        """What `task-session cards` says, as `global-inbox check` asks it."""
        r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", "cards"], capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def closed(self, ids):
        r = subprocess.run(["ssh", "h@one", "exec .hermes/scripts/links.py --closed " + " ".join(ids)], capture_output=True, text=True, env=self.env, timeout=60)
        if r.returncode:
            raise OSError(r.stderr[-200:])
        return json.loads(r.stdout)["closed"]

    def check(self, gi=None, overview=None, closed=None, wait=lambda: None):
        return compare.check(gi or self.seen, overview or self.board, closed or self.closed, wait)

    def states(self, got):
        return {name: look["state"] for name, look in got["looks"].items()}

    def says(self, finds):
        return "\n".join(f["says"] for f in finds)

    ALL_SAME = dict.fromkeys(compare.LOOKS, "same")

    # --- criterion 1 -------------------------------------------------------------

    def test_a_damaged_missing_or_other_line_is_found_with_its_number_in_each_half_on_each_side(self):
        self.book.add(card("a"), card("b"), card("c"))
        self.hermes_lines()
        self.assertEqual(self.seen()["record"], [])
        self.seen()  # the hub's press lines are over
        kept = f"{self.home}/kept"
        shutil.copytree(self.state, f"{kept}/mac")
        shutil.copytree(self.kept, f"{kept}/hermes")

        def back():
            for name, folder in (("mac", self.state), ("hermes", self.kept)):
                shutil.rmtree(folder)
                shutil.copytree(f"{kept}/{name}", folder)

        def harm(path, how):
            with open(path) as f:
                rows = f.read().splitlines()
            if how == "damaged":
                rows[1] = rows[1][:len(rows[1]) // 2]
            elif how == "missing":
                del rows[1]
            else:
                rows[1] = json.dumps(dict(json.loads(rows[1]), mark="0badcafe"))
            with open(path, "w") as f:
                f.write("\n".join(rows) + "\n")

        for half, paths in self.files().items():
            for side, path in zip(("its own", "the copy"), paths):
                for how in ("damaged", "missing", "other"):
                    with self.subTest(half=half, side=side, how=how):
                        back()
                        harm(path, how)
                        finds = self.seen()["record"]
                        self.assertRegex(self.says(finds), r"\bline 2\b", self.says(finds))
                        self.assertIn(half, self.says(finds).lower())
        back()
        self.assertEqual(self.seen()["record"], [])

    def test_a_skipped_line_a_task_that_turned_private_and_a_line_from_before_marks_are_no_difference(self):
        with open(f"{self.state}/record.jsonl", "a") as f:
            f.write(json.dumps({"n": 2, "ts": "2026-12-01T10:00:00+00:00", "machine": "mac", "ev": "told", "task": "t1"}) + "\n")  # from before marks
        self.book.record.refresh()
        self.book.record.write({"ev": "message", "text": "no id, so it doesn't fit"})
        name = self.add("words that were sent")
        self.gi("sync")
        self.book.record.write({"ev": "seen", "task": name, "on": True, "private": True})
        got = self.seen()
        self.assertEqual((got["why"], got["record"]), (None, []))
        self.assertEqual(got["lines"]["mac"], len(self.mac()))

    def test_the_repair_in_the_runbook_setting_a_copy_aside(self):
        self.book.add(card("a"), card("b"), card("c"))
        self.hermes_lines()
        self.seen()
        for half, (own, copy) in self.files().items():
            with self.subTest(half=half):
                with open(copy) as f:
                    rows = f.read().splitlines()
                del rows[1]
                with open(copy, "w") as f:
                    f.write("\n".join(rows) + "\n")
                self.assertNotEqual(self.seen()["record"], [])
                folder = os.path.dirname(copy)  # from/NAME
                top = os.path.dirname(os.path.dirname(folder))
                os.makedirs(f"{top}/old", exist_ok=True)
                os.rename(folder, f"{top}/old/{os.path.basename(folder)}-by-hand")
                self.gi("sync")
                got = self.seen()
                self.assertEqual((got["why"], got["record"], got["page"]), (None, [], []))

    def test_the_comparison_writes_no_line_of_its_own(self):
        self.book.add(card("a"))
        self.gi("sync")
        def read(path):
            with open(path) as f:
                return f.read()

        before = {p: read(p) for pair in self.files().values() for p in pair if os.path.exists(p)}
        self.seen()
        self.assertEqual(before, {p: read(p) for p in before})

    # --- criterion 2 -------------------------------------------------------------

    def test_all_well(self):
        self.put("P1")
        self.put("C1", parent_id="P1")
        self.book.add(card("a", todo="tP1"), card("b", private=True, text=f"{WORD} words", key="p:hidden"), card("d", until=4e9))
        got = self.check()
        self.assertEqual(self.states(got), self.ALL_SAME, got)  # the card is about a parent task, which the board leaves out
        self.assertEqual(got["lines"]["mac"], len(self.mac()))

    def test_a_card_missing_on_the_page_and_one_too_many(self):
        self.book.add(card("a"), card("b"))
        self.gi("sync")
        there = self.files()["mac"][1]

        def lose(n):
            """The hub has line `n`, but not as what it was."""
            with open(there) as f:
                rows = [json.loads(l) for l in f]
            was, rows[n - 1] = rows[n - 1], dict(rows[n - 1], ev="other")
            with open(there, "w") as f:
                f.write("".join(json.dumps(r) + "\n" for r in rows))

        lose(2)
        page = self.seen()["page"]
        self.assertEqual(len(page), 1, page)
        self.assertRegex(page[0]["says"], r"the phone lacks a card \(paint, asked \d+ \w{3}\)")
        self.book.add({"ev": "card_end", "card": "b", "at": 1.0, "how": "settled"})
        self.gi("sync")
        lose(4)  # so the hub never heard that it closed
        extra = self.says(self.seen()["page"])
        self.assertRegex(extra, r"the phone shows a card \(paint, asked \d+ \w{3}\), which isn't open on the Mac")

    def test_an_answer_that_waits_on_the_hub_is_no_difference_and_off_means_no_card_there(self):
        self.book.add(card("a"))
        self.gi("sync")
        page = json.loads(subprocess.run(["ssh", "h@one", "exec ~/.local/bin/gi lines mac"], capture_output=True, text=True, env=self.env).stdout)
        there, = page["cards"]
        record.Record(self.kept, "hermes").write({"ev": "press", "id": "one", "at": 1.0, "card": there[0], "do": "answer", "text": "red"})
        self.assertEqual(self.seen()["page"], [])
        self.book.record.write(road.line(False))
        got = self.seen()
        self.assertEqual((got["why"], got["page"]), (None, []))

    def test_shown_twice_not_in_overview_and_about_a_closed_task(self):
        self.put("P1", checked=True)
        self.book.add(card("a", todo="tP1"), card("b", todo="tNOPE", private=True, key="p:hidden"))
        seen = self.seen()
        self.assertNotRegex(json.dumps(seen), r"SECRET|p:a|p:hidden|Which colour")  # A session may read it: no key and no word
        twice = compare.twice_phone({"cards": [["aa", True, "mac"], ["aa", True, "mac"]], "fin": ["f", "f"], "msgs": ["m"]}, {})
        self.assertEqual(len(twice), 2, twice)

        def overview():
            data = self.board()
            data["items"] += [i for i in data["items"] if i["id"] == "q:p:a"]
            data["items"] = [i for i in data["items"] if i["id"] != "q:p:hidden"]
            return data

        got = self.check(gi=lambda: dict(seen, twice=twice), overview=overview)
        self.assertEqual(self.states(got), {"record": "same", "page": "same", "closed": "differs", "twice": "differs", "overview": "differs"}, got)
        self.assertEqual(len(got["looks"]["closed"]["finds"]), 2)
        self.assertIn("a private card", self.says(got["looks"]["closed"]["finds"]))
        self.assertEqual(len(got["looks"]["twice"]["finds"]), 3)
        self.assertIn("a private card", self.says(got["looks"]["overview"]["finds"]))
        self.assertNotRegex(json.dumps(got), r"SECRET|p:a|p:hidden|hidden|Which colour")

    def test_only_what_is_there_both_times_counts(self):
        same = {"why": None, "lines": {"mac": 1, "hermes": 0}, "record": [], "page": [], "twice": [], "open": []}
        one, two = {"id": "a", "says": "one"}, {"id": "b", "says": "two"}
        for answers, state, finds, waited in (([dict(same, record=[one, two]), dict(same, record=[two])], "differs", [two], 1),
                                              ([dict(same, record=[one]), same], "same", [], 1),
                                              ([dict(same, record=[one]), {"why": "Hermes can't be reached", "open": []}], "couldn't look", [], 1),
                                              ([same], "same", [], 0)):
            waits = []
            got = compare.check(iter(answers).__next__, lambda: {"items": [], "snoozed": []}, None, lambda: waits.append(1))
            self.assertEqual((got["looks"]["record"]["state"], got["looks"]["record"]["finds"], len(waits)), (state, finds, waited))

    # --- criterion 4 -------------------------------------------------------------

    def test_hermes_away_an_older_gi_there_and_todoist_away_are_couldnt_look(self):
        self.put("P1")
        self.book.add(card("a", todo="tP1"))
        self.assertEqual(self.states(self.check()), self.ALL_SAME)
        board = self.board()
        self.ssh(GONE)
        got = self.check(overview=lambda: (_ for _ in ()).throw(OSError("away")))
        self.assertEqual(self.states(got), dict.fromkeys(compare.LOOKS, "couldn't look"), got)
        self.assertIn("can't be reached", got["looks"]["record"]["why"])
        self.ssh("")
        gi = f"{self.root}/.local/share/gi/gi"
        with open(gi) as f:
            text = f.read()
        with open(gi, "w") as f:
            f.write(text.replace('sub.add_parser("lines")', 'sub.add_parser("older")'))
        got = self.check()
        self.assertEqual((got["looks"]["record"]["state"], got["looks"]["page"]["state"]), ("couldn't look",) * 2)
        self.assertIn("older gi", got["looks"]["record"]["why"])
        self.assertEqual(got["looks"]["closed"]["state"], "same")
        with open(gi, "w") as f:
            f.write(text)
        self.server.kill()
        self.server.wait()
        got = self.check(overview=lambda: board)
        self.assertEqual((got["looks"]["closed"]["state"], got["looks"]["record"]["state"]), ("couldn't look", "same"), got)


if __name__ == "__main__":
    unittest.main()
