"""A review card goes as soon as its task is closed. Nothing here leaves this file.

    python3 -m unittest test_card_closed      (from this folder)
"""
import http.server, importlib.util, io, json, sys, tempfile, threading, time, unittest, urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
import made_up_private  # noqa: E402,F401
sys.path[:0] = [str(HERE), str(HERE / "alerts")]
import reviewlib as rl  # noqa: E402
import test_gmail_calls as calls  # noqa: E402


def server():
    with mock.patch.object(http.server.ThreadingHTTPServer, "serve_forever", lambda self: None), \
            mock.patch.object(http.server.ThreadingHTTPServer, "__init__", lambda self, *a: None):  # it serves on import
        return load_server()


def load_server():
    spec = importlib.util.spec_from_file_location("server_card", HERE / "dashboard-server.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Closed(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tasks, self.down, self.synced, self.broken = {"T1": {"id": "T1", "checked": False}}, False, [], set()

        def get(path):
            if self.down:
                raise urllib.error.URLError("no Todoist")
            if path.startswith("tasks?"):
                return {"results": [t for t in self.tasks.values() if not t["checked"]], "next_cursor": None}
            tid = path.partition("/")[2]
            if tid in self.broken:
                raise urllib.error.HTTPError(path, 500, "no", {}, None)
            if tid not in self.tasks:
                raise urllib.error.HTTPError(path, 404, "gone", {}, None)
            return dict(self.tasks[tid])

        for name, value in {"STATE": f"{tmp.name}/reviews.json", "todoist_get": get, "fill_unsub": lambda: 0,
                            "sync": lambda kind: self.synced.append(kind)}.items():
            p = mock.patch.object(rl, name, value)
            p.start()
            self.addCleanup(p.stop)
        # the two cards triage makes of one dated email: only the dated one names the task
        rl.add("email", [{"id": "dated:abc", "group": "dated", "title": "Bill", "meta": {"made_task": "T1"}},
                         {"id": "abc", "group": "followup", "title": "Bill"},
                         {"id": "other", "group": "followup", "title": "Unrelated"}])

    def statuses(self):
        return {i["id"]: i["status"] for i in rl.load()["email"]["items"]}

    def test_both_cards_of_the_email_go_when_its_task_is_closed(self):
        self.assertEqual(rl.settle_closed(), 0)
        self.tasks["T1"]["checked"] = True
        self.assertEqual(rl.settle_closed(), 2)
        self.assertEqual(self.statuses(), {"dated:abc": "handled", "abc": "handled", "other": "open"})

    def test_an_okayed_dated_card_still_settles_the_follow_up(self):
        data = rl.load()
        data["email"]["items"][0]["status"] = "done"
        rl.save(data)
        del self.tasks["T1"]  # deleted
        self.assertEqual(rl.settle_closed(), 1)
        self.assertEqual(self.statuses()["abc"], "handled")

    def test_a_to_delete_card_stays(self):
        data = rl.load()
        data["email"]["items"][1].update(group="delete", meta={"made_task": "T1"})
        rl.save(data)
        self.tasks["T1"]["checked"] = True
        self.assertEqual(rl.settle_closed(), 1)
        self.assertEqual(self.statuses(), {"dated:abc": "handled", "abc": "open", "other": "open"})

    def test_a_card_with_undo_on_it_stays_and_can_be_decided_again(self):
        self.assertEqual(rl.act("email", ["dated:abc"], "ok")["errors"], [])
        self.assertEqual(rl.act("email", ["dated:abc"], "undo")["errors"], [])
        self.tasks["T1"]["checked"] = True
        rl.settle_closed()
        self.assertEqual(self.statuses()["dated:abc"], "open")
        self.assertEqual(rl.act("email", ["dated:abc"], "ok")["errors"], [])

    def test_each_closed_card_is_one_line_in_a_log(self):
        self.tasks["T1"]["checked"] = True
        rl.settle_closed()
        lines = Path(rl.STATE).with_name("settled-cards.log").read_text().splitlines()
        self.assertEqual(sorted(l.split("\t", 1)[1] for l in lines), ["email\tabc\topen -> handled", "email\tdated:abc\topen -> handled"])

    def test_one_task_todoist_wont_give_does_not_hold_the_others(self):
        rl.add("email", [{"id": "dated:def", "group": "dated", "title": "Fee", "meta": {"made_task": "T2"}}])
        self.broken = {"T1"}
        self.tasks["T1"]["checked"] = self.tasks.setdefault("T2", {"id": "T2", "checked": True})["checked"] = True
        self.assertEqual(rl.settle_closed(), 1)
        self.assertEqual(self.statuses(), {"dated:abc": "open", "abc": "open", "other": "open", "dated:def": "handled"})

    def test_no_answer_from_todoist_closes_nothing(self):
        self.down = True
        self.assertRaises(urllib.error.URLError, rl.settle_closed)
        self.assertEqual(set(self.statuses().values()), {"open"})

    def test_opening_the_review_does_not_show_the_closed_ones(self):
        self.tasks["T1"]["checked"] = True
        mod, sent = server(), []
        fake = mock.Mock(path="/api/review?kind=email", _send=lambda code, body: sent.append((code, body)))
        mod.H.do_GET(fake)
        shown = [i["id"] for g in sent[0][1]["groups"] for i in g["items"]]
        self.assertEqual((sent[0][0], shown, self.synced), (200, ["other"], ["email"]))

    def test_the_review_opens_when_todoist_is_down(self):
        self.down = True
        mod, sent = server(), []
        with mock.patch("sys.stderr", io.StringIO()):
            mod.H.do_GET(mock.Mock(path="/api/review?kind=email", _send=lambda code, body: sent.append((code, body))))
        self.assertEqual((sent[0][0], sum(len(g["items"]) for g in sent[0][1]["groups"])), (200, 3))

    def test_a_todoist_that_hangs_does_not_hold_the_review(self):
        hang, sent = threading.Event(), []
        self.addCleanup(hang.set)  # let the waiting look end
        mod = server()
        before = set(threading.enumerate())
        with mock.patch.object(rl, "todoist_get", lambda path: hang.wait(20) and {"results": []}), mock.patch.object(mod, "SETTLE_WAIT", 0.2, create=True):
            began = time.monotonic()
            mod.H.do_GET(mock.Mock(path="/api/review?kind=email", _send=lambda code, body: sent.append((code, body))))
            took = time.monotonic() - began
            hang.set()
            # the look goes on by itself, and left running it closed the next test's cards: it ends here, on this test's Todoist
            for look in set(threading.enumerate()) - before:
                look.join(20)
                self.assertFalse(look.is_alive())
        self.assertLess(took, 5)
        self.assertEqual((sent[0][0], sum(len(g["items"]) for g in sent[0][1]["groups"])), (200, 3))


class Linked(unittest.TestCase):
    def test_triage_writes_the_task_on_the_follow_up_card_too(self):
        with tempfile.TemporaryDirectory() as tmp, calls.utc():
            with mock.patch.dict(sys.modules):
                calls.transcript(tmp)
            items = {i["id"]: i["meta"] for i in json.loads(Path(f"{tmp}/reviews.json").read_text())["email"]["items"]}
        self.assertEqual(items[calls.DATED].get("made_task"), "T9")
        self.assertEqual(items[calls.URGENT].get("made_task"), "T9")
        self.assertIsNone(items[calls.FLAG].get("made_task"))


if __name__ == "__main__":
    unittest.main()
