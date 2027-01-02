"""Hermes's questions as cards: filed from the board, settled when the ask is gone, the answer sent back once.
Made-up asks in throwaway folders; Hermes is played by this file."""
import json
import os
import subprocess
import sys
import time
import unittest
import unittest.mock

from paths import ROOT  # noqa: F401  (the folders under test)
import practice_lock

practice_lock.require()
from core import feed
from test_answers import DESK, WORKER, Scene

ASK = {"id": "a1b2c3", "kind": "address", "text": '**Where is "Pottery class"?** Sat Jan 9, 14:00.', "choices": ["12 Example St", "At home", "No address, don't ask again"]}
TASK_ASK = {"id": "t1", "kind": "old", "todo": "t9101", "text": '**Still want this?** "Look at standing desks". Home, added 94 days ago.',
            "choices": ["Keep", "Do it soon", "Drop it"]}
RULE_ASK = {"id": "r1", "kind": "rule", "only_buttons": True, "choices": ["Yes", "No"],
            "text": '**Archive this mail from now on?** From offers@shop.example, with "Weekend sale" in the subject. 6 mails in the last 30 days fit.'}


DOUBLE_ASK = {"id": "d1", "kind": "double", "only_buttons": True, "choices": ["Close the first", "Close the second", "Keep both"],
              "text": '**The same task twice?** First: "Clean the garage" (Home, added 40 days ago, no date). Second: "Clean garage" (Home, added 12 days ago, no date).'}

DINNERS_ASK = {"id": "m1", "kind": "dinners", "choices": ["Looks good"], "text": "**Dinners this week?**\nThis week:\nMon tacos"}


class Asks(Scene):
    def setUp(self):
        super().setUp()
        self.asks, self.answered, self.away = [dict(ASK)], [], False
        self.reply = {"ok": True, "words": '"Pottery class" is at 12 Example St: added to 2 events.'}

    def hermes(self, script, *args, given=None):
        if self.away:
            raise self.ts.Stop("ssh: connect to host: away")
        if script == "hermes-asks.py":
            if args[1] == getattr(self, "broken", None):
                raise self.ts.Stop("Traceback: it fell over")
            self.answered.append((*args, given))
            self.asks = [a for a in self.asks if a["id"] != args[1]]
            return json.dumps(self.reply)
        out = json.loads(super().hermes(script, *args))
        return json.dumps({**out, "asks": self.asks} if script == "what-now.py" and self.asks is not None else out)

    def look(self):
        """What Overview does each minute."""
        return self.ts.cards()

    def card(self, ident="a1b2c3"):
        found = [c for c in self.ts.all_cards().values() if c.get("hermes") == ident]
        return found[-1] if found else None

    def question(self):
        return next((i for i in self.look()["items"] if i["id"] == f"q:{self.card()['key']}"), None)

    def message(self):
        return next(m for m in self.ts.messages()["messages"] if m["kind"] == "answer")

    def test_an_ask_becomes_one_card_under_no_project(self):
        self.look()
        self.look()
        self.assertEqual([c["hermes"] for c in self.ts.all_cards().values()], ["a1b2c3"])
        item = self.question()
        self.assertEqual((item["project"], item["group"], item["choices"], item["recommended"]), (None, "needs", ASK["choices"], None))
        self.assertIn("answer", item["actions"])

    def test_a_card_about_two_tasks_that_is_gone_says_so(self):
        self.asks = [dict(DOUBLE_ASK)]
        self.look()
        self.asks = []
        self.look()
        self.assertEqual(self.card("d1")["end"]["why"], self.ts.cmd_moves.DOUBLE_ASK_GONE)
        self.asks = [dict(DOUBLE_ASK)]
        self.look()
        self.assertFalse(self.card("d1")["end"])

    def test_the_board_of_an_older_hermes_says_nothing(self):
        self.look()
        self.asks = None
        self.look()
        self.assertFalse(self.card()["end"])

    def test_an_ask_that_is_gone_settles_its_card_and_one_that_is_back_gets_one(self):
        self.look()
        self.asks = []
        self.look()
        self.assertEqual(self.card()["end"]["how"], "settled")
        self.asks = [dict(ASK)]
        self.look()
        self.assertFalse(self.card()["end"])

    def test_the_answer_goes_to_hermes_once_and_what_was_done_stands_under_it(self):
        self.look()
        key = self.card()["key"]
        self.ts.answer(key, "12 Example St")
        self.look()
        self.assertEqual(self.answered, [("answer", "a1b2c3", "12 Example St")])
        m = self.message()
        self.assertEqual(m["came"]["text"], self.reply["words"])
        self.assertEqual(m["to"]["name"], "Hermes")
        self.assertNotIn("No session", m["says"])
        self.assertEqual(self.sent, [], "nothing is typed to a session")
        self.assertNotIn(key, self.ts.answers(ids=True))
        self.assertEqual(self.ts.answers(), "No answer is waiting.")

    def test_hermes_away_is_tried_again(self):
        self.look()
        self.away = True
        self.ts.answer(self.card()["key"], "At home")
        m = self.message()
        self.assertIsNone(m["came"])
        self.assertIn("each minute", m["says"])
        self.assertEqual(self.ts.answers(), "No answer is waiting.")
        self.away = False
        self.look()
        self.look()
        self.assertEqual(self.answered, [("answer", "a1b2c3", "At home")])

    def test_a_refusal_brings_a_new_card(self):
        self.look()
        self.ts.answer(self.card()["key"], "At home")
        self.asks = [{**ASK, "id": "again1", "text": ASK["text"] + " Last time it couldn't be done: no calendar."}]
        self.look()
        self.assertFalse(self.card("again1")["end"])

    def test_one_answer_that_cant_be_given_holds_no_other_up(self):
        self.asks.append({**ASK, "id": "second"})
        self.look()
        self.away = True
        self.ts.answer(self.card()["key"], "At home")
        self.ts.answer(self.card("second")["key"], "At home")
        self.away, self.broken = False, "a1b2c3"
        self.look()
        self.assertEqual([a[1] for a in self.answered], ["second"])

    def test_a_session_is_refused(self):
        self.look()
        key = self.card()["key"]
        for who in (DESK, WORKER):
            with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=who):
                with self.assertRaises(self.ts.Stop):
                    self.ts.answer(key, "At home")
                with self.assertRaises(self.ts.Stop):
                    self.ts.settle(key, "not needed")
        self.assertEqual((self.card()["end"], self.answered), (None, []))

    def test_one_the_user_settled_stays_away(self):
        self.look()
        self.ts.settle(self.card()["key"], "not needed")
        self.look()
        self.assertEqual([bool(c["end"]) for c in self.ts.all_cards().values()], [True])

    def test_hermes_away_is_asked_once_a_look_not_once_an_answer(self):
        self.asks.append({**ASK, "id": "second"})
        self.look()
        self.away = True
        self.ts.answer(self.card()["key"], "At home")
        self.ts.answer(self.card("second")["key"], "At home")
        tried = []
        with unittest.mock.patch.object(self.ts, "hermes", lambda *a, **k: tried.append(a) or self.hermes(*a, **k)):
            self.ts.send_asks()
        self.assertEqual(len(tried), 1)

    def test_an_answer_on_its_way_to_hermes_cant_be_called_dealt_with(self):
        self.look()
        self.away = True
        self.ts.answer(self.card()["key"], "At home")
        with self.assertRaises(self.ts.Stop):
            self.ts.took([self.card()["key"]])
        self.assertEqual(len(self.ts.cmd_moves.unsent_asks()), 1)

    def test_sending_leaves_the_lock_of_the_command_around_it(self):
        self.look()
        self.away = True
        self.ts.answer(self.card()["key"], "At home")
        look = ("import fcntl, sys\nf = open(sys.argv[1], 'a')\ntry: fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, int(sys.argv[2]))\n"
                "except OSError: print('held')")
        with self.ts.once("start made-up"):
            self.ts.send_asks()
            with self.ts.lock_file("doing") as f:
                name = f.name
                held = subprocess.run([sys.executable, "-c", look, name, str(self.ts.byte_of("start made-up"))], capture_output=True, text=True)
        self.assertEqual(held.stdout.strip(), "held", held.stderr)

    # asks about a task: the card is on the task, and typed words are for a person

    def on_a_task(self, *asks):
        self.asks = [*asks] or [dict(TASK_ASK)]
        self.look()

    def test_a_task_ask_is_a_card_on_its_task(self):
        self.on_a_task()
        self.assertEqual(self.card("t1")["todo"], "t9101")

    def test_a_button_goes_to_hermes(self):
        self.on_a_task()
        self.ts.answer(self.card("t1")["key"], "Keep")
        self.assertEqual(self.answered, [("answer", "t1", "Keep")])
        self.assertEqual(self.sent, [])

    def test_typed_words_on_a_task_card_are_for_the_desk_not_hermes(self):
        self.on_a_task()
        key = self.card("t1")["key"]
        self.ts.answer(key, "after the holidays")
        self.look()
        self.assertEqual(self.answered, [])
        self.assertNotEqual(self.message()["to"]["name"], "Hermes")
        self.assertIn("after the holidays", self.ts.answers())
        self.ts.took([key])

    def test_a_rule_card_sends_its_button_to_hermes(self):
        self.asks = [dict(RULE_ASK)]
        self.look()
        self.ts.answer(self.card("r1")["key"], "Yes")
        self.look()
        self.assertEqual(self.answered, [("answer", "r1", "Yes")])

    def test_typed_words_on_a_rule_card_are_for_the_desk_not_hermes(self):
        self.asks = [dict(RULE_ASK)]
        self.look()
        key = self.card("r1")["key"]
        self.ts.answer(key, "only the weekend ones")
        self.look()
        self.assertEqual(self.answered, [])
        self.assertIn("only the weekend ones", self.ts.answers())
        self.ts.took([key])

    def test_typed_words_on_the_dinner_card_go_to_hermes_and_a_replaced_one_says_so(self):
        self.asks = [dict(DINNERS_ASK)]
        self.look()
        self.ts.answer(self.card("m1")["key"], "Tue rice")
        self.look()
        self.assertEqual(self.answered, [("answer", "m1", "Tue rice")])
        self.asks = [dict(DINNERS_ASK, id="m2")]
        self.look()
        self.asks = [dict(DINNERS_ASK, id="m3")]
        self.look()
        self.assertEqual(self.card("m2")["end"]["why"], self.ts.cmd_moves.DINNERS_GONE)

    def test_a_card_whose_typed_words_go_to_hermes_offers_send_and_any_other_offers_feedback(self):
        """Hermes hears only an answer: as feedback the words would go to the desk, which may not answer the card."""
        self.asks = [dict(DINNERS_ASK), dict(ASK), dict(RULE_ASK)]
        self.look()
        for ident, beside in (("m1", "send"), ("a1b2c3", "send"), ("r1", "feedback")):
            card = self.card(ident)
            item = next(i for i in self.look()["items"] if i["id"] == f"q:{card['key']}")
            phone = feed.card_row(card, "mac", [], time.time())
            for show in (item["buttons"]["show"], phone["buttons"]["show"]):
                at = next(n for n, b in enumerate(show) if "box" in b)
                self.assertEqual(show[at + 1]["id"], beside, ident)

    def test_feedback_on_a_rule_card_tells_the_desk_that_only_the_user_presses(self):
        self.asks = [dict(RULE_ASK)]
        self.look()
        message = self.ts.discussing(self.card("r1"), "why this one?", None)[0]
        self.assertIn("Only they press its buttons", message)
        self.assertNotIn("task-session answer", message)

    def test_a_rule_ask_hermes_no_longer_has_says_so_and_may_come_back(self):
        self.asks = [dict(RULE_ASK)]
        self.look()
        self.asks = []
        self.look()
        self.assertEqual(self.card("r1")["end"]["why"], self.ts.cmd_moves.RULE_ASK_GONE)
        self.asks = [dict(RULE_ASK)]
        self.look()
        self.assertFalse(self.card("r1")["end"])

    def test_a_task_ask_hermes_no_longer_has_says_so_and_may_come_back(self):
        self.on_a_task()
        self.asks = []
        self.look()
        self.assertEqual(self.card("t1")["end"]["why"], self.ts.cmd_moves.TASK_ASK_GONE)
        self.asks = [dict(TASK_ASK)]
        self.look()
        self.assertFalse(self.card("t1")["end"])


if __name__ == "__main__":
    unittest.main()
