"""After an undo an older number reads what a newer one wrote, and a Mac and its Hermes can be a number apart. So a reader goes
past what it doesn't know: a new kind of line, a new field, a new thing done to a topic. Made-up lines."""
import unittest

from paths import ROOT  # noqa: F401
import practice_lock

practice_lock.require()
from core import record, said, topics

TS = "2026-01-02T10:00:00+00:00"


def line(ev, **more):
    return {"n": 1, "ts": TS, "ev": ev, **more}


class Newer(unittest.TestCase):
    def test_the_record_takes_a_kind_it_does_not_know(self):
        known = [line("said", id="a", at=1, kind="report", text="Done", private=False)]
        newer = [line("said", id="a", at=1, kind="report", text="Done", private=False, colour="red"),
                 line("hologram", id="b", at=2, beam="up")]
        was, now = record.State(known), record.State(newer)
        self.assertEqual(now.skipped, [])
        self.assertEqual((now.tasks, now.cards, now.messages, now.said), (was.tasks, was.cards, was.messages, was.said))

    def test_messages_take_a_field_and_a_step_they_do_not_know(self):
        said_line = {"ev": "said", "id": "a", "at": 1, "kind": "report", "text": "Done"}
        newer = [{**said_line, "colour": "red"}, {"ev": "passed", "said": "a", "how": "beamed", "at": 2}]
        was, now = said.fold([said_line])[0], said.fold(newer)[0]
        self.assertEqual({k: v for k, v in now.items() if k != "colour"}, was)

    def test_topics_take_a_thing_done_that_they_do_not_know(self):
        new = {"ev": "topic", "topic": "t", "do": "new", "at": 1, "id": "e1", "name": "hall", "title": "Hall"}
        newer = [{**new, "colour": "red"}, {"ev": "topic", "topic": "t", "do": "beam", "at": 2, "id": "e2"}]
        self.assertEqual(topics.fold(newer), topics.fold([new]))


if __name__ == "__main__":
    unittest.main()
