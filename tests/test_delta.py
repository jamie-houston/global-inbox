"""The phone's page sends only what changed (global-inbox batch item 41): what the server keeps and replies. test_delta.mjs has the
phone's side. On made-up data."""
import json
import unittest

import paths  # noqa: F401: puts the repo on the path
from core import delta

PAGE = {"cards": [{"id": "c1", "text": "Made-up question?"}], "machines": [{"name": "mac"}]}


class Delta(unittest.TestCase):
    def test_the_server_keeps_no_words(self):
        sent = delta.Sent()
        sent.reply("/waiting", PAGE, None)
        self.assertNotIn("Made-up", repr(sent.marks))

    def test_a_phone_the_server_doesnt_know_gets_all_of_it(self):
        code, body, headers = delta.Sent().reply("/waiting", PAGE, "of-before-a-restart")
        self.assertEqual((code, json.loads(body), "X-Gi-Base" in headers), (200, PAGE, False))


if __name__ == "__main__":
    unittest.main()
