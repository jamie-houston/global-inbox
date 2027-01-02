"""Words whose session, topic, plan or task turned private after they were sent: the phone's page has
none of them any more, whichever way it is asked. The real `task-session` on a made-up vault, the real road and hub, and `core/feed.py` on a made-up
Hermes. Every word that must go has GONE in it. What stays in Hermes's own files is held here too, so that nobody thinks it is removed."""
import json
import os
import re
import unittest
from unittest import mock

from paths import ROOT, stand_in  # noqa: F401
import test_phone_topic
import test_road
from core import feed, hub, record, road

ts = test_phone_topic.ts
C, D, E = test_phone_topic.C, test_phone_topic.phone_projects.D, test_phone_topic.E
TURNS = (D, E)  # these turn private; A, B and C stay ordinary


class Base(test_phone_topic.Base):
    def setUp(self):
        super().setUp()
        self.batches = []

    def swap(self, batch):
        self.batches.append(json.dumps(batch, ensure_ascii=False))
        return super().swap(batch)

    def by(self, sid, run):
        """`as_guarded` for any of them."""
        self.later(1)
        self.record(sid, {"project": "proj", "role": "impl", "from": "launch", "guard": True})
        self.be(sid)
        try:
            return run()
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def turn(self, *sids):
        saved = ts.labelled()
        for sid in sids or TURNS:
            saved[sid].update(private=True, private_since="2030-01-01T00:00:00+0000")
        ts.write(f"{ts.STATE}/sessions.json", json.dumps(saved))
        self.later(60)

    def open_key(self, words):
        return next(q["key"] for q in ts.open_questions() if words in q["text"])

    def copies(self):
        return [hub.Copy(self.there, "here")]

    def ways(self, keys=()):
        """All that the phone's page can get, as it is sent there: the list, what is written on topics, each plan and note, each link."""
        page = self.phone()
        copy = self.copies()[0]
        ids = {e.get("id") or e.get("of") for e in copy.events} | {i for i in self.sent_ids}
        own = record.Record(self.there, "hermes").refresh().events
        links = {key: feed.linked(own, self.copies(), road.called(key)) for key in keys}
        opened = {i: feed.plan(self.copies(), i) for i in ids if i}
        return json.dumps({"page": page, "first": feed.first_level(page["projects"], page["cards"]), "links": links, "opened": opened}, ensure_ascii=False)

    sent_ids = ()

    def scene(self):
        """What two sessions that will turn said, and what Jordy said to them, in every kind of thing; and the same of ordinary ones."""
        self.by(E, lambda: ts.ask("proj", "GONEopen: which roof?", choices=["GONEflat", "steep"], topic="shed", slug="open"))
        self.by(E, lambda: ts.ask("proj", "GONEasked: which door?", topic="shed", slug="asked"))
        self.keys = [self.open_key("GONEopen"), self.open_key("GONEasked")]
        self.later(1)
        ts.answer(self.keys[1], "GONEanswer: the green one")
        self.by(E, lambda: ts.ask("proj", "GONEtalked: which lock?", topic="shed", slug="talked"))
        self.keys.append(self.open_key("GONEtalked"))
        self.later(1)
        ts.note_said("discuss", "GONEdiscuss: what is that?", key=self.keys[2], project="proj", private=False)
        self.by(E, lambda: ts.note_said("reply", "GONEreply: a thing", by=E, key=self.keys[2], project="proj", private=False))
        self.note_says("# Plan\n\nGONEplan text\n\n## Chunk 1: The floor\n", "80-floor")
        self.by(D, lambda: ts.ask_plan("proj", "GONEcard of the plan", ["GONEsummary"], "80-floor", topic="shed"))
        self.keys.append(self.open_key("GONEcard"))
        self.later(1)
        ts.answer(self.keys[3], "Approved")
        self.begins(D, topic="shed", pid=4)
        self.be(D)
        self.later(1)
        ts.report("GONEreport words", result="GONEresult", left="GONEleft")
        self.later(1)
        ts.topic_describe("shed", "GONEdescribed")
        ts.topic_join("held", "GONEabout", "proj")
        ts.topic_blocked("held", "GONEblocked")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        # written on the topic and on the project, answered by a run that is one of them
        for words, topic in (("GONEsay here?", "shed"), ("GONEquick one?", None)):
            self.later(1)
            mid = ts.note_said("say", words, project="proj", private=False, topic=topic)
            ts.note_passed(mid, "came", text=f"GONEcame to {words}", sid=E)
        # ordinary ones
        self.by(C, lambda: ts.ask("proj", "STAYSopen: which wall?", topic="shed", slug="stays"))
        self.by(C, lambda: ts.ask("proj", "STAYSasked: which gate?", topic="shed", slug="stays-asked"))
        self.later(1)
        ts.answer(self.open_key("STAYSasked"), "STAYSanswer")
        self.by(C, lambda: ts.report("STAYSreport", result="STAYSresult", left="nothing"))

    def gone_in(self, text):
        return sorted({w for w in re.findall(r"GONE\w+", text)})


class Turned(Base):
    def test_nothing_of_it_is_on_the_phone_any_more_and_the_rest_stays(self):
        self.scene()
        self.carry()
        before = self.ways(self.keys)
        self.assertEqual([w for w in ("GONEopen", "GONEflat", "GONEasked", "GONEanswer", "GONEtalked", "GONEdiscuss", "GONEreply", "GONEplan", "GONEcard", "GONEreport", "GONEresult",
                                      "GONEleft", "GONEdescribed", "GONEabout", "GONEblocked", "GONEsay", "GONEquick", "GONEcame") if w not in before], [])  # it was all there
        self.sent_ids = {e["id"] for e in self.copies()[0].events if e.get("id")}
        self.turn()
        self.carry()
        after = self.ways(self.keys)
        self.assertEqual(self.gone_in(after), [])
        self.assertEqual([w for w in ("STAYSopen", "STAYSasked", "STAYSanswer", "STAYSreport", "STAYSresult") if w not in after], [])
        links = json.loads(after)["links"]
        self.assertEqual({k: v["state"] for k, v in links.items()}, {k: "gone" for k in self.keys})  # as of any private card
        page = json.loads(after)["page"]
        self.assertEqual(sum(c["private"] for c in page["cards"]), 2)  # the two that are open are there, and answered on the Mac
        self.assertIn("private card", feed.press(record.Record(self.there, "hermes"), self.copies, next(c["id"] for c in page["cards"] if c["private"]), "answer", "yes")[1])

    def test_words_of_long_ago_go_too(self):
        self.scene()
        self.carry()
        self.later(40 * 86400)
        self.carry()
        said = lambda: self.gone_in(json.dumps(self.phone()["msgs"], ensure_ascii=False))
        self.assertIn("GONEreport", said())  # Messages has no limit by age
        self.assertIn("GONEquick", said())
        self.turn()
        self.carry()
        self.assertEqual((said(), self.gone_in(self.ways(self.keys))), ([], []))

    def test_what_stays_on_hermes_is_its_own_files_and_no_look_adds_a_line(self):
        self.scene()
        self.carry()
        self.turn()
        self.carry()
        self.assertIn("GONEopen", self.on_hermes())  # only deleting it there would take it away, and that isn't done here
        lines = len(ts.book().record.refresh().events)
        self.carry()
        self.carry()
        self.assertEqual(len(ts.book().record.refresh().events), lines)

    def test_sent_whole_again_it_has_none_of_the_words(self):
        self.scene()
        self.carry()
        self.turn()
        self.carry()
        self.batches.clear()
        shape = road.SHAPE
        self.addCleanup(setattr, road, "SHAPE", shape)
        road.SHAPE = shape + 1
        self.link.sync()
        sent = "".join(self.batches)
        self.assertIn("STAYSopen", sent)
        self.assertEqual(self.gone_in(sent), [])
        self.assertEqual(self.gone_in(self.ways(self.keys)), [])

    def test_a_press_that_waits_shows_no_words_and_the_push_no_card(self):
        self.scene()
        self.carry()
        hermes = record.Record(self.there, "hermes")
        ident = next(c["id"] for c in self.phone()["cards"] if "GONEopen" in c.get("text", ""))
        self.assertEqual(feed.press(hermes, self.copies, ident, "answer", "GONEtyped on the phone"), (True, None))
        self.assertIn("GONEtyped", json.dumps(self.phone()["pressed"]))
        self.turn()
        ts.phone_views()
        self.link.sync()  # the Mac fetched it and did nothing with it yet
        page = self.phone()
        self.assertEqual(self.gone_in(json.dumps(page)), [])
        self.assertEqual([(p["state"], p["private"]) for p in page["pressed"]], [("waiting", True)])
        self.assertNotIn(ident, [c["id"] for c in page["cards"] if not c["private"]])  # what the push counts: `push_list` in bin/gi

    def test_a_plan_whose_note_names_a_private_one_or_is_nowhere_any_more(self):
        """Of one that is in neither folder nobody can tell where it went, so it counts as private. A look that can't read the notes at all says nothing."""
        for n, how in enumerate(("names", "leaves")):
            note = f"9{n}-later"
            self.note_says(f"# Plan\n\nGONE{how} text\n\n## Chunk 1: x\n", note)
            self.by(C, lambda: ts.ask_plan("proj", f"Plan that {how}", ["one"], note, topic="shed", slug=how))
            self.later(1)
            ts.answer(self.open_key(f"Plan that {how}"), "Approved")
        self.carry()
        self.assertEqual(self.gone_in(self.ways()), ["GONEleaves", "GONEnames"])
        self.sent_ids = {e["id"] for e in self.copies()[0].events if e.get("id")}
        self.note_says("# Plan\n\nSee private/diary.md\n\n## Chunk 1: x\n", "90-later")
        os.rename(f"{ts.VAULT}/areas/x/proj/stories/91-later.md", f"{ts.VAULT}/91-later.md")
        with stand_in(ts, "cmd_projects", "project_notes", lambda *a, **k: []):  # as macOS's timer has it
            self.carry()
        self.assertEqual(self.gone_in(self.ways()), ["GONEleaves", "GONEnames"])
        self.carry()
        self.assertEqual(self.gone_in(self.ways()), [])
        lines = len(self.views())
        with stand_in(ts, "cmd_projects", "project_notes", lambda *a, **k: []):  # nor does the timer's next look bring it back
            self.carry()
        self.assertEqual((self.gone_in(self.ways()), len(self.views())), ([], lines))

    def test_the_steps_of_a_plan_go_with_it_and_those_of_another_stay(self):
        """Their names are the headings of its note: in the list of steps, what is next and the button Start."""
        ts.topic_join("held", "A pond", "proj")
        self.note_says("# Plan\n\nx\n\n## Chunk 1: GONEfloor\n\n## Chunk 2: GONEroof\n", "80-floor")
        self.by(D, lambda: ts.ask_plan("proj", "Plan one", ["one"], "80-floor", topic="shed"))
        self.note_says("# Plan\n\nx\n\n## Chunk 1: GONEpond\n", "81-pond")
        self.by(C, lambda: ts.ask_plan("proj", "Plan two", ["one"], "81-pond", topic="held"))
        self.note_says("# Plan\n\nx\n\n## Chunk 1: STAYSfence\n", "82-fence")
        self.by(C, lambda: ts.ask_plan("proj", "Plan three", ["one"], "82-fence", topic="shed", slug="three"))
        self.later(1)
        for words in ("Plan one", "Plan two", "Plan three"):
            ts.answer(self.open_key(words), "Approved")
        self.carry()
        self.assertEqual(self.gone_in(self.ways()), ["GONEfloor", "GONEpond", "GONEroof"])
        self.turn(D)  # the session of the first
        self.note_says("# Plan\n\nSee private/diary.md\n\n## Chunk 1: GONEpond\n", "81-pond")  # the note of the second
        self.sent_ids = {e["id"] for e in self.copies()[0].events if e.get("id")}
        self.carry()
        self.assertEqual(self.gone_in(self.ways()), [])
        self.assertIn("STAYSfence", self.ways())

    def test_the_words_of_a_picture_kept_by_hand_go_with_the_session_that_wrote_them(self):
        page = f"{self.root}/page.html"
        ts.write(page, "<p>made up</p>")
        with mock.patch.object(ts.cmd_kept, "keep_both", lambda data, private: ({"file": "a.html", "there": True}, private)):
            self.by(E, lambda: ts.topic_picture("shed", page, "GONEpicture"))
        with mock.patch.object(ts.cmd_kept, "keep_both", lambda data, private: ({"file": "b.html", "there": True}, private)):
            self.by(C, lambda: ts.topic_picture("shed", page, "STAYSpicture"))
        self.carry()
        self.assertIn("GONEpicture", self.ways())
        self.turn(E)
        self.carry()
        self.assertEqual(self.gone_in(self.ways()), [])
        self.assertIn("STAYSpicture", self.ways())

    def test_an_answer_to_an_ordinary_question_stays_whoever_took_it(self):
        """As with a session that was private from the start: the answer is the card's."""
        self.by(C, lambda: ts.ask("proj", "STAYSasked: which gate?", topic="shed", slug="gate"))
        self.later(1)
        ts.answer(self.open_key("STAYSasked"), "STAYSanswer")
        ts.note_passed(next(m["id"] for m in ts.book().log() if m["kind"] == "answer"), "sent", sid=E, start=0)
        self.by(E, lambda: None)
        self.carry()
        self.turn(E)
        self.carry()
        self.assertIn("STAYSanswer", self.ways())

    def test_what_others_reported_stays_when_the_desk_it_was_typed_to_turns(self):
        self.by(C, lambda: ts.report("STAYSreport", result="STAYSresult", left="nothing"))
        mid = next(m["id"] for m in ts.book().log() if m["kind"] == "report")
        ts.note_passed(mid, "sent", sid=D, start=0)
        self.by(D, lambda: None)
        self.turn(D)
        self.carry()
        self.assertIn("STAYSresult", self.ways())

    def test_a_visit_that_turned_is_still_known_by_the_name_hermes_gave_it(self):
        """What was pressed on it there names it so; not found, the words that were typed stayed a day."""
        self.by(E, lambda: ts.ask("proj", "GONEvisit", topic="shed", slug="visit"))
        self.carry()
        copy = self.copies()[0]
        card = next(e for e in copy.events if e["ev"] == "card")
        card["heard"] = "feedfeedfeedfeed"
        at = card["at"] + 1
        press = {"ev": "press", "id": "p1", "at": at, "card": card["heard"], "do": "answer", "text": "GONEtyped"}
        copy.events += [{**card, "n": copy.last() + n, **e} for n, e in enumerate(({"ev": "taken", "press": "p1", "how": "unused", "why": "x", "at": at}, {"ev": "cover", "of": card["id"], "at": at}), 1)]
        page = feed.show([press], copy, at + 5)
        self.assertEqual([(p["state"], p.get("private")) for p in page["pressed"]], [("unused", True)])
        self.assertEqual(self.gone_in(json.dumps(page["pressed"])), [])

    def test_a_note_that_is_away_for_a_moment_takes_nothing_from_the_phone(self):
        self.note_says("# Plan\n\nSTAYStext\n\n## Chunk 1: x\n", "92-later")
        self.by(C, lambda: ts.ask_plan("proj", "Plan three", ["one"], "92-later", topic="shed"))
        path = f"{ts.VAULT}/areas/x/proj/stories/92-later.md"
        os.rename(path, f"{path}.new")
        with mock.patch.object(ts.time, "sleep", lambda s: os.rename(f"{path}.new", path)):
            self.carry()
        self.assertIn("STAYStext", self.ways())

    def test_with_the_phone_off_nothing_is_written(self):
        self.scene()
        self.switch(False)
        self.turn()
        self.carry()
        self.assertEqual([e for e in ts.book().record.refresh().events if e["ev"] == "cover"], [])


class Resend(Base):
    def test_only_the_newest_picture_of_each_goes_and_the_page_is_the_same(self):
        """Every line keeps its number; of an older picture Hermes hears only that there was a line."""
        self.old_hub()
        self.scene()
        for n in range(6):
            self.said(f"Word number {n}")
            self.carry()
        whole, page = [e for e in ts.book().record.refresh().events], self.phone()
        self.batches.clear()
        self.addCleanup(setattr, road, "SHAPE", road.SHAPE)
        road.SHAPE += 1
        self.link.sync()
        sent = [e for b in self.batches for e in json.loads(b)["lines"]]
        self.assertEqual([e["n"] for e in sent], [e["n"] for e in whole])
        self.assertGreater(len([e for e in whole if e["ev"] == "view"]), len({e["of"] for e in whole if e["ev"] == "view"}))
        views = [e["of"] for e in sent if e["ev"] == "view"]
        self.assertEqual((len(views), len(set(views))), (len({e["of"] for e in whole if e["ev"] == "view"}),) * 2)
        self.assertEqual(self.phone(), page)
        self.assertEqual([hub.differs(a, b) for a, b in zip(hub.as_sent(ts.book().record, whole), self.copies()[0].events)], [False] * len(whole))  # the nightly comparison finds nothing


    def test_cut_off_halfway_it_goes_on_where_it_was(self):
        self.scene()
        self.carry()
        page = self.phone()
        self.addCleanup(setattr, road, "SHAPE", road.SHAPE)
        road.SHAPE += 1
        self.addCleanup(setattr, hub, "BATCH", hub.BATCH)
        hub.BATCH = 7
        swap, left = self.link.adapter.swap, [3]

        def cut(batch):
            left[0] -= 1
            if left[0] < 0:
                raise OSError("away")
            return swap(batch)
        with mock.patch.object(self.link.adapter, "swap", cut):
            with self.assertRaises(OSError):
                self.link.sync()
        self.assertEqual(self.copies()[0].last(), 21)
        self.phone()  # it can be read as it is
        self.batches.clear()
        self.link.sync()
        self.assertEqual(json.loads(self.batches[0])["lines"][0]["n"], 22)
        self.assertEqual(self.phone(), page)


for _name in [n for n in dir(test_phone_topic.Base) if n.startswith("test_")]:
    setattr(Base, _name, None)


if __name__ == "__main__":
    unittest.main()
