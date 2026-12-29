"""A topic's cards say when they were made, whatever order they stand in: Overview marks the new one by it. All data is made up."""
import unittest

from paths import ROOT  # noqa: F401 (the folders)
from core import topics


class Cards(unittest.TestCase):
    def test_each_card_has_its_own_time(self):
        def item(n, **more):
            return {"id": f"q:{n}", "kind": "question", "topic": "beds", "title": f"Card {n}", "text": f"Card {n}", "needs": True, "waits_for_reply": False, **more}
        out = topics.listed(100, {}, {}, {}, [item(1, at="2030-01-03T10:00:00+00:00"), item(2)], [item(3, at="2030-01-01T10:00:00+00:00", until=200)], {}, [], [], {}, {}, lambda e: False)
        self.assertEqual({c["id"]: c.get("at") for c in out[0]["cards"]}, {"q:1": "2030-01-03T10:00:00+00:00", "q:2": None, "q:3": "2030-01-01T10:00:00+00:00"})


if __name__ == "__main__":
    unittest.main()
