"""The phone gets Projects: the real `task-session` on a made-up vault writes what `core/topics.py`
gives, the real road and hub take it to a made-up Hermes, and `core/feed.py` reads it there. Made-up words only."""
import json
import os
import time
import unittest

from paths import ROOT  # noqa: F401
import test_steps
from test_topics import A, B
from core import feed, hub, one_view, record, road, routes, topics

ts = test_steps.ts
C, D, E = ("33333333-3333-3333-3333-333333333333", "44444444-4444-4444-4444-444444444444", "55555555-5555-5555-5555-555555555555")


class Base(test_steps.Base):
    def setUp(self):
        super().setUp()
        self.there, self.name, self.old = f"{self.root}/there", "hermes", None
        self.link = hub.Hub(ts.book().record, self, routes.Routes(None, f"{self.root}/there-routes"), lambda text: None)

    def swap(self, batch):
        return json.loads(json.dumps(hub.take(record.Record(self.there, "hermes"), json.loads(json.dumps(batch)))))

    def old_hub(self):
        """From here on the other side is an older number, which gets the pictures as lines of the record (`core/snapshots.py`)."""
        new = self.swap
        self.swap = lambda batch: {k: v for k, v in new({k: v for k, v in batch.items() if k != "pictures"}).items() if k != "pictures"}

    def switch(self, on=True):
        ts.book().record.write(road.line(on))

    def carry(self):
        """What the Mac does in a minute: look, write what the phone gets, and sync."""
        ts.look()
        ts.phone_views()
        self.link.sync()

    def phone(self):
        copy = hub.Copy(self.there, "here")
        return feed.show(record.Record(self.there, "hermes").refresh().events, copy)

    def projects(self):
        return self.phone()["projects"]

    def the_topic(self, title):
        return next(t for p in self.projects() for t in p["topics"] if t["title"] == title)

    def on_hermes(self):
        out = []
        for folder, _, names in os.walk(self.there):
            for name in names:
                with open(f"{folder}/{name}", "rb") as f:
                    out.append(f.read().decode("utf-8", "replace"))
        return "".join(out)

    def views(self):
        return [e for e in ts.book().record.refresh().events if e["ev"] == "view"]

    def titled(self, sid, title):
        with open(f"{ts.app.PROJECTS}/p/{sid}.jsonl", "a") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": title, "sessionId": sid}) + "\n")

    def as_guarded(self, sid, run):
        """As an ordinary session does it, whose words are known not to be private."""
        self.later(1)
        self.record(sid, {"project": "proj", "role": "impl", "from": "launch", "guard": True})
        self.be(sid)
        try:
            return run()
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def card(self, text):
        return self.as_guarded(E, lambda: ts.ask("proj", text))

    def plan(self):
        """`search`'s plan filed by a guarded session, so its steps' words may go."""
        return self.as_guarded(D, lambda: ts.ask_plan("proj", "Plan is ready", ["one"], "70-search", topic="search"))

    def every_state(self):
        """One topic in each state, and a card on no topic."""
        self.plan()  # search: needs you
        for name in ("working", "sitting", "held", "next", "bare", "over", "raw"):
            self.later(1)
            ts.topic_join(name, "x", "proj")
        self.begins(A, topic="working")
        self.begins(B, topic="sitting", pid=2)
        self.status[2] = "done"
        ts.topic_blocked("held", "The paint is wet")
        ts.topic_order(["next", "bare"])
        self.note_says("## Chunk 1: Sand it\n\n## Chunk 2: Paint it\n", "71-next")
        ts.topic_steps("next", "71-next")
        ts.topic_step("next", "plan", "done")
        ts.topic_done("over")
        self.later(2 * 3600)
        self.speaks(A, "user", "still at it")
        self.card("Which roof?")


class Same(Base):
    def test_12_the_phone_has_what_the_macs_command_has(self):
        self.switch()
        self.every_state()
        self.carry()
        mac, phone = ts.glance()["projects"], self.projects()
        row = lambda t: (t["title"], t["state"], [(s["name"], s["done"]) for s in t["steps"]], [(s["name"], s["state"], s["step"]) for s in t["sessions"]])
        same = lambda ps: [(p["project"], p["done"], p["state"], [row(t) for t in p["topics"]], [s["name"] for s in p["sessions"]]) for p in ps]
        self.assertEqual(same(phone), same(mac))
        found = {t["state"] for p in phone for t in p["topics"]}
        self.assertEqual(found, set(topics.STANDS))
        lines = {t["title"]: t for p in phone for t in p["topics"]}
        for t in (t for p in mac for t in p["topics"]):
            if t["state"] != "stopped":
                self.assertEqual(lines[t["title"]]["line"], t["line"], t["title"])
        self.assertEqual((lines["Sitting"]["line"], lines["Sitting"]["since"] > 0), ("Its session has sat idle, with nothing asked", True))

    def test_a_topic_with_nothing_running_and_one_just_answered_say_so_on_the_phone_too(self):
        self.switch()
        self.begins(A, topic="working")
        self.status[1] = "done"
        self.carry()
        self.assertTrue(self.the_topic("Working")["quiet"])
        self.as_guarded(E, lambda: ts.ask("proj", "Which brush?", slug="brush", topic="search"))
        self.later(1)
        ts.answer("proj:brush", "The wide one")
        self.carry()
        t = self.the_topic("Search")
        self.assertEqual((t["state"], t["taking"]), ("stopped", True))
        self.later(11 * 60)
        self.carry()
        t = self.the_topic("Search")
        self.assertEqual((t["state"], "taking" in t), ("stopped", False))

    def test_17_a_card_on_no_topic_and_a_topics_card_are_the_pages_own(self):
        self.switch()
        self.plan()
        self.card("Which roof?")
        self.carry()
        out = self.phone()
        by = {c["id"]: c for c in out["cards"]}
        p = out["projects"][0]
        self.assertEqual((p["state"], p["first"], [by[c["id"]]["text"] for c in p["cards"]]), ("needs", "Which roof?", ["Which roof?"]))
        self.assertEqual([by[i]["kind"] for i in self.the_topic("Search")["cards"]], ["plan"])

    def test_an_answer_given_on_the_page_shows_on_the_topic(self):
        self.switch()
        self.plan()
        self.carry()
        ident = self.the_topic("Search")["cards"][0]
        hermes = record.Record(self.there, "hermes")
        self.assertEqual(feed.press(hermes, lambda: [hub.Copy(self.there, "here")], ident, "answer", "Change: smaller"), (True, None))
        t = self.the_topic("Search")
        self.assertEqual((t["cards"], t["answered"]), ([], True))

    def test_a_put_off_card_beside_an_answered_one_leaves_nothing_to_answer(self):
        self.switch()
        self.plan()
        self.carry()
        plan = self.the_topic("Search")["cards"][0]
        self.as_guarded(E, lambda: ts.ask("proj", "Which brush?", topic="search"))
        key = next(q["key"] for q in ts.open_questions() if q["kind"] != "plan")
        ts.snooze(f"q:{key}", "week")
        self.carry()
        self.assertEqual(len(self.the_topic("Search")["cards"]), 2)
        hermes = record.Record(self.there, "hermes")
        self.assertEqual(feed.press(hermes, lambda: [hub.Copy(self.there, "here")], plan, "answer", "Change: smaller"), (True, None))
        self.assertTrue(self.the_topic("Search")["answered"])

    def test_a_line_is_written_only_on_a_change_and_time_passing_is_none(self):
        self.switch()
        self.every_state()
        self.carry()
        self.carry()  # by now the hub has said which words it knows
        before = len(self.views())
        for _ in range(3):
            self.later(600)
            self.speaks(A, "user", "on")  # the builder is at work, its line isn't rewritten for this
            ts.phone_views()
        self.assertEqual(len(self.views()), before)
        ts.topic_done("held")
        self.carry()
        self.assertEqual(self.the_topic("Held")["state"], "done")
        self.assertLess(len(self.views()) - before, 3)

    def test_words_the_record_cuts_are_written_once(self):
        self.switch()
        self.as_guarded(E, lambda: (ts.topic_join("held", "x", "proj"), ts.ask("proj", "password:      Hunter" + "22", topic="held")))  # only counts once its line is squeezed
        self.carry()
        before = len(self.views())
        for _ in range(3):
            self.later(60)
            ts.phone_views()
        self.assertEqual(len(self.views()), before)
        self.assertIn("left out", self.the_topic("Held")["line"])

    def test_nothing_while_the_phone_is_off_and_off_takes_it_away(self):
        ts.topic_join("kererū", "x", "proj")
        self.carry()
        self.assertEqual((self.views(), self.projects()), ([], []))
        self.switch()
        self.carry()
        self.assertEqual([t["title"] for p in self.projects() for t in p["topics"]], [t["title"] for p in ts.glance()["projects"] for t in p["topics"]])
        self.switch(False)
        self.link.sync()
        self.assertEqual(self.projects(), [])

    def test_only_the_newest_of_what_was_before_the_switch_goes(self):
        self.switch()
        ts.topic_join("shed", "x", "proj")
        self.carry()
        ts.topic_steps("shed", "70-search")
        self.carry()
        self.switch(False)
        self.link.sync()
        self.switch()
        self.link.sync()
        copy = hub.Copy(self.there, "here")
        kept = [e["of"] for e in copy.events if e["ev"] == "view"]
        self.assertEqual(len(kept), len(set(kept)))
        self.assertEqual(len(self.the_topic("Shed")["steps"]), 4)

    def test_a_topic_that_left_its_project_is_not_shown_twice(self):
        self.switch()
        ts.topic_join("shed", "x")
        self.carry()
        self.later(1)
        self.begins(A, topic="shed")
        self.carry()
        self.assertEqual([p["project"] for p in self.projects() for t in p["topics"] if t["title"] == "Shed"], ["proj"])


class Lines(unittest.TestCase):
    """The first level of the phone's Projects: `core/one_view.py`'s lines for what the page has."""

    def card(self, ident, project="shed", until=0, private=False):
        return {"id": ident, "private": True, "until": until} if private else {"id": ident, "private": False, "until": until, "project": project}

    def project(self, label, state="planned", cards=()):
        return {"project": label, "cards": [{"id": i, "text": i} for i in cards], "sessions": [],
                "topics": [{"state": state, "title": f"{label} topic"}]}

    def test_the_lines_are_one_views_with_the_cards_that_need_the_person(self):
        got = feed.first_level([self.project("shed"), self.project("my-site", "works")],
                         [self.card("a"), self.card("later", until=200), self.card("loose", None), self.card("own", "attic")], now=100)
        by = {l["project"]: l for l in got["lines"]}
        self.assertEqual((by["shed"]["ids"], by["shed"]["state"], by["shed"]["rest"]), (["a"], "needs", "planned"))
        self.assertEqual((by[None]["ids"], by[None]["name"], by[None]["area"]), (["loose"], "No project", None))
        self.assertEqual((by["attic"]["ids"], by["my-site"]["name"]), (["own"], "my-site"))  # A label stays as it is
        self.assertEqual(sum(l["needs"] for l in got["lines"]), 3)  # the one put off isn't counted

    def test_a_card_that_is_due_again_counts(self):
        got = feed.first_level([], [self.card("a", until=50)], now=100)
        self.assertEqual(got["lines"][0]["ids"], ["a"])

    def test_a_private_card_is_on_the_private_line_and_nowhere_else(self):
        got = feed.first_level([self.project("Private")], [self.card("p", private=True)], now=100)
        self.assertEqual([(l["project"], l["ids"]) for l in got["lines"]], [("Private", ["p"])])

    def test_the_states_come_in_one_views_order_with_their_words(self):
        states = feed.first_level([], [], now=0)["states"]
        self.assertEqual([s for s, _ in states], one_view.ORDER)
        self.assertEqual(dict(states), {**topics.STANDS, "tasks": "Only tasks", "nothing": "Nothing open"})

    def test_hermes_gets_every_core_module_the_page_loads(self):
        with open(f"{ROOT}/hermes/targets", encoding="utf-8") as f:
            sent = f.read()
        for name in ("feed", "one_view", "topics", "page"):
            self.assertIn(f":../core/{name}.py:", sent)


SECRET = ("Zanzibar", "zanzibar", "Quokka", "quokka", "Kakapo", "kakapo", "Wombat", "Dingo", "Numbat", "Bilby", "Tapir", "Okapi")


class SameOrder(Base):
    def test_the_phone_has_the_projects_and_topics_in_the_macs_order(self):
        self.switch()
        self.plan()
        self.answers()
        self.begins(A, topic="search")
        ts.topic_join("shed", "Build the shed", "proj")
        ts.topic_blocked("shed", "Waits for the paint")
        self.carry()
        mac = ts.glance()["projects"]
        there = self.phone()
        here = one_view.lines(mac, [], [{"project": c.get("project"), "id": c["id"]} for c in there["cards"]], {p["project"] for p in mac})
        phone = feed.first_level(there["projects"], there["cards"], time.time())["lines"]
        self.assertTrue(here)
        self.assertEqual([(l["project"], l["state"], l["side"]) for l in phone], [(l["project"], l["state"], l["side"]) for l in here])
        titles = lambda projects: [[t["title"] for t in p["topics"]] for p in projects]
        self.assertEqual(titles(there["projects"]), titles(mac))


class Private(Base):
    def test_14_no_word_of_a_private_topic_or_session_reaches_hermes(self):
        self.switch()
        self.plan()
        self.answers()
        # A private session makes a private topic with private steps, a reason and a card
        self.note_says("## Chunk 1: Numbat\n\n## Chunk 2: Bilby\n", "72-zanzibar-note")
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("zanzibar", "Quokka matters", "proj")
        ts.topic_steps("zanzibar", "72-zanzibar-note")
        ts.topic_blocked("zanzibar", "Dingo first")
        os.environ.pop("GI_PRIVATE")
        self.titled(A, "Kakapo talk")
        self.begins(A, topic="zanzibar", step="1", guard=False)
        # A private session on an ordinary topic, and one on none
        self.titled(B, "Wombat letter")
        self.begins(B, step="1", pid=2, guard=False)
        self.titled(C, "Tapir errand")
        self.record(C, {"project": "proj", "role": "hand", "from": "folder"})
        ts.write(f"{ts.app.SESSIONS}/3.json", json.dumps({"pid": 3, "sessionId": C}))
        self.status[3] = "working"
        self.speaks(C, "user", "go")
        self.carry()
        # its report on the ordinary topic, and a card of it
        self.later(1)
        self.be(B)
        ts.report("Okapi is done", result="Okapi result", left="Okapi left")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.closed(2)
        self.carry()
        mac = ts.glance_text("proj") + json.dumps(ts.glance())
        self.assertEqual([w for w in ("Zanzibar", "Numbat", "Wombat", "Tapir") if w.lower() not in mac.lower()], [])  # the Mac has them
        there = self.on_hermes()
        self.assertEqual([w for w in SECRET if w in there], [])
        self.assertEqual([w for w in SECRET if w in json.dumps(self.phone())], [])
        out = self.projects()
        private = next(t for p in out if p["project"] == "Private" for t in p["topics"])
        self.assertEqual((private["title"], private["steps"], private["sessions"], private["cards"], private["line"]), ("A private topic", [], [], [], ""))
        search = self.the_topic("Search")
        self.assertEqual({s["name"] for s in search["sessions"]}, {"a private session"})
        self.assertNotIn("role", search["sessions"][0])
        self.assertIn("a private session", [s["name"] for p in out for s in p["sessions"]])

    def test_a_session_that_turned_private_after_its_line_is_not_named(self):
        self.switch()
        self.titled(D, "Ordinary name")
        self.begins(D, topic="search", pid=4)
        saved = ts.labelled()
        saved[D].update(private=True, private_since="2030-01-01T00:00:00+0000")
        ts.write(f"{ts.STATE}/sessions.json", json.dumps(saved))
        self.carry()
        self.assertEqual({s["name"] for s in self.the_topic("Search")["sessions"]}, {"a private session"})

    def test_a_private_session_on_no_topic_tells_no_project(self):
        self.switch()
        self.record(C, {"project": "galah", "role": "impl", "from": "launch", "private": True})
        ts.write(f"{ts.app.SESSIONS}/9.json", json.dumps({"pid": 9, "sessionId": C, "cwd": "/"}))
        self.status[9] = "working"  # Herdr can show it
        self.carry()
        labels = [p["project"] for p in self.projects()]
        self.assertNotIn("galah", labels)
        self.assertNotIn("galah", self.on_hermes())
        self.assertEqual([s["name"] for p in self.projects() if p["project"] == "Private" for s in p["sessions"]], ["a private session"])

    def test_a_picture_that_cannot_be_written_is_told_once(self):
        self.switch()
        real = ts.record_topics.views

        def broken(*_, **__):
            raise KeyError("Zanzibar")

        ts.record_topics.views = broken
        self.addCleanup(setattr, ts.record_topics, "views", real)
        ts.phone_views()
        ts.phone_views()
        told = [m["text"] for m in ts.book().log() if m["kind"] == "report"]
        self.assertEqual((len(told), "KeyError" in told[0], "Zanzibar" in told[0]), (1, True, False))

    def test_private_plain_words_for_an_ordinary_report_stay(self):
        self.switch()
        self.begins(E, pid=5)
        self.says(E, "Built the box", left="nothing")
        self.closed(5)
        report = next(m for m in ts.said_log() if m["kind"] == "report")
        self.assertFalse(report.get("private"))
        ts.topic_log("words", "search", report=report["id"], result="Zanzibar came out", left="nothing", hidden=True)
        self.carry()
        self.assertEqual((self.the_topic("Search")["state"], "Zanzibar" in self.on_hermes()), ("done", False))
        ts.HIDE = True
        self.addCleanup(setattr, ts, "HIDE", False)
        self.assertNotIn("Zanzibar", ts.glance_text("proj") + ts.topics_text(ts.topics()))


if __name__ == "__main__":
    unittest.main()
