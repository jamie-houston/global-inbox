"""The card for two tasks with the same name (global-inbox, job review). The made-up Todoist of test_task_asks.

    python3 -m unittest test_double_asks      (from this folder)
"""
import datetime as dt
import os
import unittest

import test_task_asks as base

TODAY = base.TODAY
SAME = [("Clean the garage", "Clean garage"), ("Order air filters", "order air filter"), ("Garage clean", "Clean the garage"),
        ("Replace kitchen faucet", "Replace kitchen fauect"), ("Return Amazon packages", "Return the Amazon package"),
        ("Renew passport!", "renew  passport"), ("Water the neighbour's plants", "Water neighbours plants")]
DIFFERENT = [("Clean bathroom 1", "Clean bathroom 2"), ("Paint bedroom", "Paint bathroom"), ("Call Julia", "Call Julie"),
             ("Call Anna", "Call Ana"), ("Gift for Christina", "Gift for Christine"), ("Text Maria", "Text Marta"),
             ("Pay Visa bill", "Pay Zeta bill"), ("Dentist Jan 5", "Dentist Jan 15"), ("Turn on the heater", "Turn off the heater"),
             ("Move money from savings to checking", "Move money from checking to savings"),
             ("Enable alerts", "Disable alerts"), ("Gift from Sam", "Gift for Sam"), ("Pay 1200 invoice", "Pay 1020 invoice")]


class Doubles(unittest.TestCase):
    setUp, task, http, stored, cards, night, answer = (getattr(base.Tasks, n) for n in
                                                       ("setUp", "task", "http", "stored", "cards", "night", "answer"))

    def pair(self, a=None, b=None):
        self.task("1", age=40, content="Clean the garage", **(a or {}))
        self.task("2", age=12, content="Clean garage", **(b or {}))

    def pick(self):
        self.asks.pick_doubles(self.wn.open_tasks("x"))

    def card(self):
        self.pick()
        card, = self.cards()
        return card

    def found(self):
        return [(a["id"], b["id"]) for a, b in self.asks.doubles(self.wn.open_tasks("x"))]

    def test_the_same_name_but_for_small_words_order_plural_or_a_slip(self):
        for n, (a, b) in enumerate(SAME):
            self.tasks.clear()
            self.task("1", content=a), self.task("2", age=10, content=b)
            self.assertEqual(self.found(), [("1", "2")], (a, b))

    def test_names_that_differ_in_something_that_matters(self):
        for a, b in DIFFERENT:
            self.tasks.clear()
            self.task("1", content=a), self.task("2", content=b)
            self.assertEqual(self.found(), [], (a, b))

    def test_one_name_inside_the_other_is_asked_about(self):
        for a, b in (("Call mom", "Call mom about Sunday"), ("Order air filters", "Order the air filter for the old shed"),
                     ("Fix fence gate", "Buy hinges and fix the fence gate")):
            for first, second in ((a, b), (b, a)):
                self.tasks.clear()
                self.task("1", content=first), self.task("2", age=10, content=second)
                self.assertEqual(self.found(), [("1", "2")], (first, second))

    def test_many_names_around_one_give_one_card_at_a_time(self):
        self.task("0", age=50, content="Call mom")
        for i in range(1, 9):
            self.task(str(i), age=i, content=f"CALL MOM about thing {i}")
        self.pick(), self.pick()
        self.assertEqual(len(self.cards()), 1)

    def test_a_repeating_or_private_ruled_task_with_the_name_inside_is_left_out(self):
        for more in ({"due": {"date": "2027-01-05", "is_recurring": True}}, {"labels": ["review"]}, {"project_id": "madeproject-work"}):
            self.tasks.clear()
            self.task("1", content="Call mom"), self.task("2", content="Call mom about Sunday", **more)
            self.assertEqual(self.found(), [], more)

    def test_a_name_of_one_word_or_with_its_words_apart_is_inside_nothing(self):
        for a, b in (("Taxes", "File the taxes"), ("Call the", "Call the bank"), ("Clean garage", "Clean out the garage"),
                     ("Read https://example.org/a", "Read https://example.org/b this week")):
            self.tasks.clear()
            self.task("1", content=a), self.task("2", content=b)
            self.assertEqual(self.found(), [], (a, b))

    def test_what_is_never_asked_about(self):
        for more in ({"due": {"date": "2027-01-05", "is_recurring": True}}, {"description": "cadence: monthly"},
                     {"project_id": "madeproject-work"}, {"labels": ["acme"]}, {"labels": ["via-family", "needs-triage"]},
                     {"labels": ["review"]}, {"labels": ["capture"]}, {"parent_id": "p"}):
            self.tasks.clear()
            self.pair(a=more)
            self.assertEqual(self.found(), [], more)
        self.tasks.clear()
        self.pair()
        self.task("step", parent_id="1")
        self.assertEqual(self.found(), [], "closing it would close its steps")

    def test_the_card_shows_both_and_is_made_by_the_nightly_run(self):
        self.pair(a={"due": {"date": "2027-01-05"}}, b={"labels": ["backlog"], "note_count": 2})
        self.night()
        card, = self.cards()
        self.assertEqual(card["text"], '**The same task twice?** First: "Clean the garage" (Home, added 40 days ago, due Tue Jan 5). '
                         'Second: "Clean garage" (Home, added 12 days ago, no date, in the backlog). '
                         "Closing one moves its notes, link and date to the other. The second has comments, which stay on it.")
        self.assertEqual((card["kind"], card["choices"], card["only_buttons"]),
                         ("double", ["Close the first", "Close the second", "Keep both"], True))
        self.night()
        self.assertEqual(len(self.stored()), 1, "never twice")

    def test_closing_moves_notes_link_and_date_and_undo_puts_it_back(self):
        self.pair(a={"description": "the shelf is in the shed", "due": {"date": "2027-01-05"}, "deadline": {"date": "2027-01-09"}},
                  b={"labels": ["backlog"], "description": "old words"})
        self.tasks["1"]["content"] = "Clean the garage [list](https://example.org/list)"
        self.tasks["2"]["content"] = "Clean garage list"
        said = self.answer(self.card(), "Close the first")
        self.assertIn("is closed", said)
        kept = self.tasks["2"]
        self.assertTrue(self.tasks["1"]["checked"])
        self.assertIn("dropped", self.tasks["1"]["labels"])
        self.assertEqual(kept["description"], "old words\n\nthe shelf is in the shed\n\nhttps://example.org/list")
        self.assertEqual((kept["due"], kept["deadline"], kept["labels"]), ({"date": "2027-01-05"}, {"date": "2027-01-09"}, []))
        self.asks.undo("1")
        self.assertEqual((self.tasks["1"]["checked"], self.tasks["1"]["labels"]), (False, []))
        self.assertEqual((kept["description"], kept["due"], kept["deadline"], kept["labels"]), ("old words", None, None, ["backlog"]))

    def test_undo_for_a_backlog_task_in_the_inbox_and_for_one_given_a_deadline_since(self):
        self.pair(a={"due": {"date": "2027-01-05"}}, b={"labels": ["backlog"], "project_id": "made-inbox"})
        self.answer(self.card(), "Close the first")
        self.asks.undo("1")
        self.assertEqual((self.tasks["2"]["due"], self.tasks["2"]["labels"]), (None, ["backlog"]))
        self.tasks.clear()
        os.remove(self.asks.STATE)
        self.pair(a={"due": {"date": "2027-01-05"}}, b={"labels": ["backlog"]})
        self.answer(self.card(), "Close the first")
        self.tasks["2"]["deadline"] = {"date": "2027-03-01"}
        self.asks.undo("1")
        self.assertEqual(self.tasks["2"]["labels"], [], "a task with a deadline is never in the backlog")

    def test_a_date_that_arrived_though_the_answer_was_lost_comes_off_again(self):
        self.pair(a={"due": {"date": "2027-01-05"}, "deadline": {"date": "2027-01-09"}})
        card, http = self.card(), self.wn.http

        def lost(url, token, body=None, **more):
            got = http(url, token, body, **more)
            if body and "due_date" in body:
                raise OSError("cut off")
            return got
        self.wn.http = lost
        self.assertIn("didn't take it", self.answer(card, "Close the first"))
        self.wn.http = http
        self.asks.undo("1")
        self.assertEqual((self.tasks["2"]["due"], self.tasks["2"]["deadline"]), (None, None))

    def test_a_time_shows_as_its_own_day_and_the_card_says_a_reminder_stays(self):
        self.pair(a={"due": {"date": "2027-01-06T02:00:00Z"}})
        text = self.card()["text"]
        self.assertIn("due Tue Jan 5", text)
        self.assertIn("The first has a time: a reminder on it doesn't move.", text)

    def test_the_kept_ones_own_date_stays_and_the_reply_says_so(self):
        self.pair(a={"due": {"date": "2027-01-05"}}, b={"due": {"date": "2027-02-01"}})
        said = self.answer(self.card(), "Close the first")
        self.assertEqual(self.tasks["2"]["due"], {"date": "2027-02-01"})
        self.assertIn("Tue Jan 5", said)

    def test_keep_both_is_quiet_for_90_days(self):
        self.pair()
        self.answer(self.card(), "Keep both")
        self.assertEqual(self.writes, [])
        self.pick()
        self.assertEqual(self.cards(), [])
        for a in self.stored().values():
            self.assertEqual(a["again"], str(TODAY + dt.timedelta(days=90)))

    def test_a_changed_task_is_left_alone_and_a_ticked_one_lets_the_card_go(self):
        self.pair()
        card = self.card()
        self.tasks["2"]["description"] = "new words"
        self.assertIn("changed since", self.answer(card, "Close the second"))
        self.assertEqual(self.writes, [])
        self.assertEqual(len(self.cards()), 1, "asked again")
        self.tasks["1"]["checked"] = True
        self.night()
        self.assertEqual(self.cards(), [])

    def test_cut_off_halfway_the_card_comes_back_and_nothing_is_lost(self):
        self.pair(a={"description": "keep me"})
        card = self.card()
        self.down = "close"
        self.assertIn("didn't take it", self.answer(card, "Close the first"))
        self.down = None
        again, = self.cards()
        self.answer(again, "Close the second")  # the other one this time
        self.assertEqual((self.tasks["1"]["checked"], self.tasks["2"]["checked"]), (False, True))
        self.assertEqual((self.tasks["1"]["description"], self.tasks["2"]["description"], self.tasks["1"]["labels"]), ("keep me", "", []))


if __name__ == "__main__":
    unittest.main()
