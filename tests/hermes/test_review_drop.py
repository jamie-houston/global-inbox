"""An earlier story (Drop the task, Label) with fake Gmail and Todoist: nothing here leaves this file.

    python3 -m unittest test_review_drop      (from this folder)
"""
import importlib.util, sys, tempfile, types, unittest, urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent)]
import made_up_private  # noqa: E402
spec = importlib.util.spec_from_file_location("reviewlib", HERE / "reviewlib.py")
rl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rl)
gmail = rl.gmail

LINK = "https://mail.google.com/mail/u/0/#all/abc"


class Call:
    def __init__(self, value):
        self.value = value

    def execute(self):
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


class Gmail:
    """One mailbox: message id -> set of label ids."""
    NAMES = {"L1": "tolls/teapot shop expenses", "L2": "Donation", "TR": "Triaged", "AC": "Action Needed"}

    def __init__(self):
        self.mail, self.down = {"abc": {"INBOX", "AC"}}, False

    def messages(self):
        def modify(userId, id, body):
            if self.down:
                return Call(RuntimeError("Gmail said no"))
            self.mail[id] = (self.mail[id] | set(body.get("addLabelIds", []))) - set(body.get("removeLabelIds", []))
            return Call({"labelIds": sorted(self.mail[id])})
        return types.SimpleNamespace(modify=modify, get=lambda userId, id, format: Call({"labelIds": sorted(self.mail[id])}))

    def labels(self):
        return types.SimpleNamespace(list=lambda userId: Call(
            {"labels": [{"id": k, "name": v, "type": "user"} for k, v in self.NAMES.items()]
                       + [{"id": "INBOX", "name": "INBOX", "type": "system"}]}))


class Drop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.gmail = Gmail()
        self.tasks = {"T1": {"id": "T1", "labels": ["gmail"], "checked": False, "description": f"{LINK}\nGmail: Form"}}
        self.ops = []

        def ops(*a):
            self.ops.append(a)
            if a[0] == "close":
                self.tasks[a[1]]["checked"] = True
            elif a[0] == "reopen":
                self.tasks[a[1]]["checked"] = False
            elif a[0] == "label":
                labels = self.tasks[a[1]]["labels"]
                labels.append(a[3]) if a[2] == "--add" else labels.remove(a[3])

        def get(path):
            if path.startswith("tasks?"):
                return {"results": [t for t in self.tasks.values() if not t["checked"]], "next_cursor": None}
            tid = path.partition("/")[2]
            if tid not in self.tasks:
                raise urllib.error.HTTPError(path, 404, "gone", {}, None)
            return dict(self.tasks[tid])

        for name, value in {"service": lambda: self.gmail, "label_ids": lambda svc: {"Action Needed": "AC", "Triaged": "TR"}}.items():
            p = mock.patch.object(gmail, name, value)
            p.start()
            self.addCleanup(p.stop)
        g = types.SimpleNamespace(ledger=lambda lines: None)
        for name, value in {"STATE": f"{tmp.name}/reviews.json", "CORRECTIONS": f"{tmp.name}/corrections.md",
                            "ops": ops, "todoist_get": get, "_triage": lambda: g, "sync": lambda kind: "none",
                            "fill_unsub": lambda: 0}.items():
            p = mock.patch.object(rl, name, value)
            p.start()
            self.addCleanup(p.stop)

    def add(self, **meta):
        base = {"title": "Form due", "link": LINK}
        rl.add("email", [{**base, "id": "dated:abc", "group": "dated", "meta": {"rec": "made", **meta}},
                         {**base, "id": "abc", "group": "followup", "meta": {"rec": "task"}}])

    def statuses(self):
        return {i["id"]: i["status"] for i in rl.load()["email"]["items"]}

    def corrections(self):
        return Path(rl.CORRECTIONS).read_text()

    def test_drop_and_undo(self):
        self.add(made_task="T1")
        res = rl.act("email", ["dated:abc", "abc"], "drop")
        self.assertEqual((res["acted"], res["errors"]), (2, []))
        self.assertEqual((self.tasks["T1"]["checked"], self.tasks["T1"]["labels"]), (True, ["gmail", "dropped"]))
        self.assertEqual(self.gmail.mail["abc"], set())
        self.assertEqual(set(self.statuses().values()), {"done"})
        self.assertIn("made → drop", self.corrections())
        res = rl.act("email", ["dated:abc", "abc"], "undo")
        self.assertEqual(res["errors"], [])
        self.assertEqual((self.tasks["T1"]["checked"], self.tasks["T1"]["labels"]), (False, ["gmail"]))
        self.assertEqual(self.gmail.mail["abc"], {"INBOX", "AC"})
        self.assertEqual(set(self.statuses().values()), {"open"})
        self.assertIn("undone", self.corrections())

    def test_a_ticked_task_stays_done(self):
        self.add(made_task="T1")
        self.tasks["T1"]["checked"] = True
        rl.act("email", ["dated:abc"], "drop")
        rl.act("email", ["dated:abc"], "undo")
        self.assertEqual(self.ops, [])
        self.assertEqual(self.gmail.mail["abc"], {"INBOX", "AC"})

    def test_old_card_finds_the_task_by_its_link_or_fails(self):
        self.add()
        self.tasks["T2"] = {**self.tasks["T1"], "id": "T2", "labels": []}
        res = rl.act("email", ["dated:abc", "abc"], "drop")
        self.assertIn("2 open tasks", res["errors"][0])
        self.assertEqual(res["failed"], ["dated:abc", "abc"])
        self.assertEqual((self.ops, set(self.statuses().values())), ([], {"open"}))
        del self.tasks["T2"]
        self.assertEqual(rl.act("email", ["dated:abc", "abc"], "drop")["errors"], [])
        self.assertTrue(self.tasks["T1"]["checked"])

    def test_gmail_failure_puts_the_task_back(self):
        self.add(made_task="T1")
        self.gmail.down = True
        res = rl.act("email", ["dated:abc", "abc"], "drop")
        self.assertEqual(res["failed"], ["dated:abc", "abc"])
        self.assertEqual((self.tasks["T1"]["checked"], self.tasks["T1"]["labels"]), (False, ["gmail"]))
        self.assertEqual(set(self.statuses().values()), {"open"})

    def test_drop_needs_a_task_card(self):
        self.add(made_task="T1")
        with self.assertRaisesRegex(ValueError, "no task to drop"):
            rl.act("email", ["abc"], "drop")

    def test_labels_existing_only_and_not_a_decision(self):
        self.add(made_task="T1")
        self.addCleanup(made_up_private.write)
        made_up_private.write(first_labels=[Gmail.NAMES["L1"]])
        got = rl.labels(["dated:abc", "abc"])
        self.assertEqual(got, {"labels": ["tolls/teapot shop expenses", "Donation"], "on": []})
        made_up_private.write(first_labels=None)  # none chosen: by name
        self.assertEqual(rl.labels(["abc"])["labels"], ["Donation", Gmail.NAMES["L1"]])
        made_up_private.write()
        self.assertEqual(rl.labels(["dated:abc", "abc"], "Donation")["on"], ["Donation"])
        self.assertEqual(self.gmail.mail["abc"], {"INBOX", "AC", "L2"})
        self.assertEqual([i["meta"]["labels"] for i in rl.load()["email"]["items"]], [["Donation"]] * 2)
        self.assertEqual(set(self.statuses().values()), {"open"})
        self.assertEqual(rl.labels(["abc"], "Donation", False)["on"], [])
        for bad in ("New label", "Triaged"):
            self.assertRaises(ValueError, rl.labels, ["abc"], bad)


if __name__ == "__main__":
    unittest.main()
