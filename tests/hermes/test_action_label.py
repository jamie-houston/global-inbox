"""A review card closed because Jordy handled the mail in Gmail also loses the Gmail label "Action Needed".

    python3 -m unittest test_action_label      (from this folder)
"""
import importlib.util, sys, tempfile, types, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "alerts"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Call:
    def __init__(self, value=None, fail=False):
        self.value, self.fail = value, fail

    def execute(self):
        if self.fail:
            raise RuntimeError("Gmail said no")
        return self.value


class ActionLabel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        import reviewlib as rl
        import source_gmail
        self.rl, self.gt = rl, load("gmail_triage", "gmail-triage.py")
        self.mail = {"gone": {"AC"}, "gone2": {"AC"}, "still": {"INBOX", "AC"}, "arch": {"TR"}}
        self.fail_on = set()

        def modify(userId, id, body):
            if id in self.fail_on:
                return Call(fail=True)
            self.mail[id] = (self.mail[id] | set(body.get("addLabelIds", []))) - set(body.get("removeLabelIds", []))
            return Call({})

        def lst(userId, labelIds, maxResults, pageToken):
            return Call({"messages": [{"id": k} for k, v in self.mail.items() if "INBOX" in v]})
        self.svc = types.SimpleNamespace(messages=lambda: types.SimpleNamespace(modify=modify, list=lst))
        for obj, name, value in [(rl, "STATE", f"{tmp.name}/reviews.json"),
                                 (rl, "sync", lambda kind: "none"),
                                 (source_gmail, "label_ids", lambda svc: {"Action Needed": "AC", "Triaged": "TR"})]:
            p = mock.patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        item = lambda i, g: {"id": i, "group": g, "title": i, "detail": "", "link": "", "meta": {}, "added": "x", "status": "open"}
        rl.save({"email": {"items": [item("gone", "followup"), item("gone2", "delete"), item("still", "followup"),
                                     item("arch", "archive")]}})

    def statuses(self):
        return {i["id"]: i["status"] for i in self.rl.load()["email"]["items"]}

    def test_closed_cards_lose_the_label(self):
        self.gt.publish_reviews([], [], self.svc)
        self.assertEqual(self.statuses(), {"gone": "handled", "gone2": "handled", "still": "open", "arch": "open"})
        self.assertEqual((self.mail["gone"], self.mail["gone2"]), (set(), set()))
        self.assertEqual((self.mail["still"], self.mail["arch"]), ({"INBOX", "AC"}, {"TR"}))

    def test_a_gmail_failure_leaves_the_card_closed_and_the_rest_going(self):
        self.fail_on = {"gone"}
        self.gt.publish_reviews([], [], self.svc)
        self.assertEqual(self.statuses()["gone"], "handled")
        self.assertEqual(self.mail["gone2"], set())


if __name__ == "__main__":
    unittest.main()
