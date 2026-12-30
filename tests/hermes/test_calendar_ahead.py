"""What calendar-ahead.py prints of the owner's main calendar: day, time, title and place, and nothing else. Made-up entries."""
import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
spec = importlib.util.spec_from_file_location("calendar_ahead", f"{HERE}/hermes/calendar-ahead.py")
ahead = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ahead)

DAY = {"start": {"dateTime": "2030-01-05T10:00:00+00:00"}, "end": {"dateTime": "2030-01-05T11:00:00+00:00"}}
ME = lambda said: [{"self": True, "email": "pat@example.com", "responseStatus": said}, {"email": "sam@example.com", "responseStatus": "accepted"}]


class Entries(unittest.TestCase):
    def one(self, **e):
        return ahead.entries([{"id": "x1", "summary": "Pottery", **DAY, **e}])

    def test_day_time_title_and_place(self):
        self.assertEqual(self.one(location="Clay Hall"), [{"start": "2030-01-05T10:00:00+00:00", "end": "2030-01-05T11:00:00+00:00",
                                                               "title": "Pottery", "place": "Clay Hall", "unanswered": False}])

    def test_no_description_guest_or_link(self):
        out = json.dumps(self.one(description="secret words", attendees=ME("accepted"), hangoutLink="https://meet.example/a", htmlLink="https://cal.example/b",
                                  conferenceData={"x": "https://meet.example/a"}, organizer={"email": "sam@example.com"}, attachments=[{"title": "plan.pdf"}],
                                  summary="Call https://zoom.example/j/1?pwd=abc", location="https://zoom.example/j/2"))
        for word in ("secret", "example", "@", "http", "pwd", "plan.pdf", "x1"):
            self.assertNotIn(word, out)
        self.assertIn("Call (link)", out)

    def test_what_was_declined_or_cancelled_is_left_out_and_not_answered_is_said(self):
        self.assertEqual(self.one(attendees=ME("declined")), [])
        self.assertEqual(self.one(status="cancelled"), [])
        self.assertTrue(self.one(attendees=ME("needsAction"))[0]["unanswered"])

    def test_a_private_one_is_only_busy(self):
        for seen in ("private", "confidential"):
            (e,) = self.one(visibility=seen, location="Clay Hall", attendees=ME("needsAction"))
            self.assertEqual(e, {"start": DAY["start"]["dateTime"], "end": DAY["end"]["dateTime"], "title": "Busy", "place": None, "unanswered": False})

    def test_one_that_names_a_private_note_anywhere_is_only_busy(self):
        for more in ({"description": "see private/diary.md"}, {"description": "obsidian://open?file=private%2Fdiary"}, {"summary": "private/diary"}, {"location": "Private/diary"}):
            (e,) = self.one(**more)
            self.assertEqual((e["title"], e["place"]), ("Busy", None), more)

    def test_a_link_without_its_beginning_is_a_link(self):
        self.assertEqual(self.one(location="Room 1/2, zoom.example/j/1?pwd=abc")[0]["place"], "Room 1/2, (link)")

    def test_a_whole_day_keeps_its_dates(self):
        (e,) = self.one(start={"date": "2030-01-05"}, end={"date": "2030-01-07"})
        self.assertEqual((e["start"], e["end"]), ("2030-01-05", "2030-01-07"))


if __name__ == "__main__":
    unittest.main()
