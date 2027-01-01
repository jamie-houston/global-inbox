"""Every button of a topic, in every state a topic can be in, pressed: the real `task-session` on a made-up vault. None is refused, and
each changes what the topic's line says or where it stands. What the hub lets through is the same list."""
import unittest

from paths import ROOT  # noqa: F401
import test_phone_press
from test_steps import A, MIN, ts
from core import buttons


class EveryButton(test_phone_press.Base):
    def row(self, name="shed"):
        ts.look()
        return next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == name)

    def planned(self):
        ts.topic_steps("shed", "70-search")
        ts.topic_step("shed", "plan", "done")

    def built(self):
        self.planned()
        for step in [s for s in self.row()["steps"] if not s["done"]]:
            ts.topic_step("shed", str(step["n"] or step["name"].lower()), "done")

    def works(self):
        self.planned()
        self.begins(A, topic="shed", step="1")

    def ended(self):
        self.works()
        self.closed()

    def sits(self):
        self.works()
        self.status[1] = "done"
        self.later(120 * MIN)

    def states(self):
        """{the table's state: what brings a topic there}"""
        after = lambda *does: lambda: [f() for f in does]
        return {
            "idea": lambda: None,
            "planned": self.planned,
            "room": after(self.planned, lambda: ts.topic_room("shed")),
            "works": self.works,
            "open": self.sits,
            "ended": self.ended,
            "blocked": after(self.planned, lambda: ts.topic_blocked("shed", "The paint is wet")),
            "all steps done": after(self.built, lambda: ts.topic_reopen("shed")),
            "done": after(self.planned, lambda: ts.topic_done("shed")),
            "signed": after(self.planned, lambda: ts.topic_done("shed"), lambda: self.later(1), lambda: ts.topic_ok("shed")),
            "plan, no card": after(lambda: ts.topic_steps("shed", "70-search"), lambda: ts.topic_blocked("shed", "Your yes", needs_me="70-search")),
            "you": after(self.planned, lambda: ts.topic_blocked("shed", "Somebody has to agree", needs_me="")),
            "plan": after(lambda: ts.topic_steps("shed", "70-search"), lambda: ts.ask_plan("proj", "Plan is ready", ["one"], "70-search", topic="shed")),
            "question": after(self.planned, lambda: ts.ask("proj", "Which colour?", topic="shed")),
        }

    def press(self, b, value=None):
        """As Overview's button does (`topicCommand` in lib.js)."""
        day = (ts.datetime.date.fromtimestamp(ts.time.time()) + ts.datetime.timedelta(days=int(value))).isoformat() if value else None
        {"start": lambda: ts.topic_start("shed"), "start-here": lambda: ts.topic_start("shed", here=True), "done": lambda: ts.topic_done("shed"), "reopen": lambda: ts.topic_reopen("shed"), "unblock": lambda: ts.topic_unblock("shed"),
         "room": lambda: ts.topic_room("shed"), "room-now": lambda: ts.topic_room("shed", now=True), "room-off": lambda: ts.topic_room("shed", off=True),
         "first": lambda: ts.topic_order(["shed"]), "off": lambda: ts.topic_blocked("shed", "Put off", until=day),
         "hand-off": lambda: ts.topic_hand_off("shed"),
         "show-plan": lambda: ts.ask_plan("proj", "Plan for: Shed", ["Read it"], "70-search", topic="shed"),
         "ok": lambda: ts.topic_ok("shed"), "ok-off": lambda: ts.topic_ok("shed", off=True), "not-right": lambda: ts.topic_not_right("shed", "It leans")}[b["id"]]()

    def test_none_is_refused_and_each_does_something(self):
        for state in self.states():
            with self.subTest(state):
                self.again(state)
                row = self.row()
                self.assertEqual(buttons.topic({**row, "project": "proj"}, False)[0], state)
                for b in [*row["buttons"]["show"], *row["buttons"]["more"]]:
                    if b["id"] in ("go", "reopen-session"):
                        self.assertTrue(b["args"], b)  # it opens a window
                        continue
                    for _, value in b.get("ask") or [[None, None]]:
                        with self.subTest(state, button=b["label"], value=value):
                            self.again(state)
                            was = self.row()
                            self.later(1)
                            self.press(b, value)
                            now = self.row()
                            seen = lambda t: (t["state"], t["line"], t["place"], len(t["cards"]), t.get("signed"), t.get("handed"), t.get("handing"))
                            self.assertTrue(self.opened if b["id"] == "start-here" else seen(was) != seen(now), (state, b, seen(was)))

    def test_done_is_not_offered_while_a_card_of_it_is_open(self):
        """`topic done` refuses then, so there is no button for it: also with the card put off, which asks nothing now."""
        self.planned()
        ts.ask("proj", "Which colour?", topic="shed")
        ts.snooze("q:" + ts.open_questions()[0]["key"], "week")
        self.later(1)
        self.assertRaises(ts.Stop, ts.topic_done, "shed")
        row = self.row()
        ids = [b["id"] for b in [*row["buttons"]["show"], *row["buttons"]["more"]]]
        self.assertEqual((row["state"], "done" in ids, "start" in ids), ("planned", False, True))

    def ids(self, name="shed"):
        row = self.row(name)
        return row["state"], [b["id"] for half in ("show", "more") for b in row["buttons"][half]]

    def test_no_second_plan_is_offered_while_one_waits_beside_a_question(self):
        """The question was asked first, so the topic says that one: its plan waits all the same, with a card or without."""
        for plan in (lambda: ts.ask_plan("proj", "Plan is ready", ["one"], "70-search", topic="shed"), lambda: ts.topic_blocked("shed", "Your yes", needs_me="70-search")):
            self.doCleanups()
            self.setUp()
            ts.topic_steps("shed", "70-search")
            ts.ask("proj", "Which colour?", topic="shed")
            self.later(5)
            plan()
            self.later(1)
            self.assertEqual(self.ids(), ("needs", []))

    def test_a_plan_that_waits_on_a_topic_of_no_project_has_its_way_out(self):
        """No card can be made of it, so Show me the plan isn't there: Bring it back is, on the topic as on its line under Needs you."""
        self.planned()
        ts.topic_new("loner: On no project", None)
        ts.topic_blocked("loner", "Your yes", needs_me="70-search")
        self.later(1)
        self.assertEqual(self.ids("loner"), ("needs", ["unblock"]))
        ts.topic_unblock("loner")
        self.assertEqual(self.ids("loner")[0], "idea")

    def again(self, state):
        """A new vault, with the topic in this state and another one in the queue before it."""
        self.doCleanups()
        self.setUp()
        ts.topic_new("other: Another one", "proj")
        ts.topic_order(["other"])
        self.states()[state]()
        self.later(1)


if __name__ == "__main__":
    unittest.main()
