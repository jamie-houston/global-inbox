"""The `nightly-comparison` alert module: what it says of the Mac's result, once through the real runner, and the
links: the real `links.py` and `reviewlib.py` over a made-up Todoist, Gmail, vault and review cards.

    python3 -m unittest test_nightly_comparison      (from this folder)
"""
import fcntl, json, os, runpy, shutil, subprocess, sys, tempfile, types, unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import made_up_private
import test_reaching
from test_reaching import HERE, alertlib

MODULE = HERE / "alerts/modules/nightly-comparison.py"
LOOKS = ("record", "page", "closed", "twice", "overview")
TAIL = "Nothing was changed. Tell the front desk: nightly comparison."
CARD = {"id": "page:missing:7", "says": "the phone lacks a card (paint, asked 22 Dec)"}


class Nights:
    """A made-up HOME with the Mac's result in it, a new one each night."""

    def home_(self, folder):
        self.home, self.night = Path(folder), datetime(2026, 12, 22, 3, 0).astimezone()
        (self.home / ".hermes/state").mkdir(parents=True)
        (self.home / ".hermes/scripts").mkdir()
        (self.home / ".hermes/scripts/links.py").write_text('print(\'{"finds": []}\')')  # no broken link; `Links` below has the real one

    def mac(self, **looks):
        """`record=[find]` differs, `record="why"` couldn't look, else the same."""
        self.night += timedelta(days=1)
        out = {}
        for name in LOOKS:
            v = looks.get(name, [])
            out[name] = {"state": "couldn't look", "finds": [], "why": v} if isinstance(v, str) else {"state": "differs" if v else "same", "finds": v}
        (self.home / ".hermes/state/mac-check.json").write_text(json.dumps(
            {"ts": self.night.isoformat(), "n": 3, "broken": [], "compared": {"looks": out, "lines": {"mac": 393, "hermes": 3}}}))


class Module(unittest.TestCase, Nights):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home_(tmp.name)

    def run_module(self):
        r = subprocess.run([sys.executable, str(MODULE)], capture_output=True, text=True, env={"HOME": str(self.home), "PATH": os.environ["PATH"]})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.status = next(l for l in r.stdout.splitlines() if l.startswith("#status"))
        return [l.split("\t") for l in r.stdout.splitlines() if not l.startswith("#status ")]

    def test_told_once_and_again_only_after_it_was_gone(self):
        self.mac(page=[CARD])
        (key, msg), = self.run_module()
        self.assertEqual(msg, f"Nightly comparison: the phone lacks a card (paint, asked 22 Dec). {TAIL}")
        self.assertEqual(self.run_module(), [])  # each result is used once
        self.mac(page=[CARD])
        self.assertEqual(self.run_module(), [])
        self.mac()
        self.assertEqual(self.run_module(), [])
        self.mac(page=[CARD])
        (again, _), = self.run_module()
        self.assertNotEqual(again, key)

    def test_a_look_that_fails_is_said_the_seventh_time_in_a_row_and_keeps_what_it_knew(self):
        self.mac(page=[CARD])
        self.assertEqual(len(self.run_module()), 1)
        for _ in range(6):
            self.mac(page="Hermes can't be reached", closed="Hermes can't be reached")
            self.assertEqual(self.run_module(), [])
        self.mac(page="Hermes can't be reached")
        (_, msg), = self.run_module()
        self.assertIn("couldn't look at the phone's page 7 times in a row (Hermes can't be reached)", msg)
        self.assertNotIn("closed", msg)  # it looked again the last time
        self.mac(page="Hermes can't be reached")
        self.assertEqual(self.run_module(), [])
        self.mac(page=[CARD])
        self.assertEqual(self.run_module(), [])  # it was never gone

    def test_the_status_says_what_was_looked_at_how_many_lines_and_how_old(self):
        self.run_module()
        self.assertIn("no comparison from the Mac yet", self.status)
        self.night = datetime.now().astimezone() - timedelta(days=1, hours=5)
        self.mac(twice="the board can't be read", page=[CARD])
        self.run_module()
        for part in ("record same", "page differs (1)", "twice couldn't look (the board can't be read)", "393 lines of the Mac's, 3 of Hermes's", "5 h ago"):
            self.assertIn(part, self.status)

    def test_a_long_message_keeps_its_end(self):
        self.mac(record=[{"id": f"record:mac:{i}", "says": f"line {i} of the Mac's record is missing or damaged on Hermes"} for i in range(30)])
        (_, msg), = self.run_module()
        self.assertLessEqual(len(msg), 300)
        self.assertTrue(msg.endswith(TAIL), msg)
        self.assertRegex(msg, r"\+\d+ more")

    def test_an_older_mac_and_a_half_written_file_say_nothing(self):
        for text in (json.dumps({"ts": self.night.isoformat(), "broken": []}), "half a fi"):
            (self.home / ".hermes/state/mac-check.json").write_text(text)
            self.assertEqual(self.run_module(), [])


class Runner(test_reaching.Base, Nights):
    def test_one_push_and_one_task_and_a_second_after_it_was_gone(self):
        self.home_(self.tmp / "home")
        (self.tmp / "modules").mkdir()
        shutil.copy(MODULE, self.tmp / "modules")
        real = subprocess.run
        run = lambda cmd, **kw: real([sys.executable, cmd[1]], **dict(kw, env=dict(kw["env"], HOME=str(self.home))))
        with mock.patch.object(subprocess, "run", run), mock.patch.dict(sys.modules, {"reviewlib": types.SimpleNamespace(sync=lambda k: None)}):
            def night(**looks):
                self.mac(**looks)
                self.clock += timedelta(days=1)
                runpy.run_path(str(HERE / "alerts/alert-runner.py"))
                return len(self.pushes), len(self.created)

            self.assertEqual(night(page=[CARD]), (1, 1))
            self.assertEqual(night(page=[CARD]), (1, 1))
            self.assertEqual(night(), (1, 1))
            self.assertEqual(night(page=[CARD]), (2, 2))
            for _ in range(6):
                self.assertEqual(night(page="Hermes can't be reached"), (2, 2))
            self.assertEqual(night(page="Hermes can't be reached"), (3, 3))


WHAT_NOW = """
import json, os, urllib.error
TODOIST, LINK = "https://todoist.test", "https://app.todoist.test/task/"
def world(): return json.load(open(os.environ["WORLD"]))
def key(): return "k"
def open_tasks(token):
    if world().get("todoist_down"): raise OSError("refused")
    return [dict(t, id=i) for i, t in world()["tasks"].items() if not t.get("checked")]
def http(url, token):
    w, tid = world(), url.rsplit("/", 1)[1]
    if w.get("todoist_down") or tid in w.get("unreadable", []): raise urllib.error.HTTPError(url, 500, "no", None, None)
    if tid in w.get("empty", []): return {}
    if tid not in w["tasks"]: raise urllib.error.HTTPError(url, 404, "gone", None, None)
    return dict(w["tasks"][tid], id=tid)
"""
GOOGLE = """
import json, os, types
class Refused(Exception):
    def __init__(self, status): self.resp = types.SimpleNamespace(status=status)
class Get:
    def __init__(self, mid): self.mid = mid
    def execute(self):
        w = json.load(open(os.environ["WORLD"]))
        if w.get("gmail_down"): raise Refused(503)
        if self.mid in w["gone_mail"]: raise Refused(404)
        return {}
class Box:
    def get(self, userId, id, format): return Get(id)  # no other call: the email can't be touched
class Users:
    def messages(self): return Box()
    def threads(self): return Box()
def build_service(name, version): return types.SimpleNamespace(users=Users)
"""
OPS = """
import json, os, signal, sys
world = json.load(open(os.environ["WORLD"]))
if world.get("ops_down"): sys.exit(print(json.dumps({"error": "refused: Buy paint"})))
if world.get("ops_hangs"): sys.exit(os.kill(os.getppid(), signal.SIGKILL))  # as the runner does to a module that takes too long
open(os.environ["WORLD"] + ".ops", "a").write(sys.argv[1] + "\\n")
print(json.dumps({"task_id": "R1"}))
"""
MAIL = "https://mail.google.com/mail/u/0/#all/"
GONE_MAIL, DATED_MAIL = "aaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbb"
TICKED, TIDIED = "Cccccccccccccccc", "Tttttttttttttttt"


class Links(unittest.TestCase, Nights):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home_(tmp.name)
        scripts = self.home / ".hermes/scripts"
        shutil.copy(HERE / "links.py", scripts)
        shutil.copy(HERE / "reviewlib.py", scripts)
        shutil.copy(HERE / "source_gmail.py", scripts)
        (scripts / "private_settings.py").write_text((HERE / "private_settings.py").read_text().replace("/home/hermes", str(self.home)))
        (self.home / ".hermes/state/private.json").write_text(json.dumps(made_up_private.SETTINGS))
        for name, text in (("what-now.py", WHAT_NOW), ("google_api.py", GOOGLE), ("todoist-ops.py", OPS)):
            (scripts / name).write_text(text)
        (self.home / "vault/areas/home").mkdir(parents=True)
        (self.home / "vault/areas/home/Shed.md").write_text("---\ntype: project\nstatus: done\ntodoist-label: shed\n---\n")
        self.world = {"gone_mail": [], "tasks": {TICKED: {"content": "Buy paint", "checked": True}, TIDIED: {"content": "Old one", "checked": True}}}
        self.reviews = {"email": {"task": "R1", "title": "", "items": []}, "cleanup": {"task": "R1", "title": "", "items": []}}
        self.put()

    def put(self):
        (self.home / "world.json").write_text(json.dumps(self.world))
        (self.home / "reviews.json").write_text(json.dumps(self.reviews))

    def card(self, kind, ident, title, group, **more):
        self.reviews[kind]["items"].append({"id": ident, "title": title, "group": group, "status": "open", "meta": {}, "link": "", **more})
        self.put()

    def cards(self):
        data = json.loads((self.home / "reviews.json").read_text())
        return {i["id"]: i["status"] for k in data.values() for i in k["items"]}

    def two_closed_cards(self):
        self.world["tasks"]["R1"] = {"content": "Review"}  # both kinds' review task, open
        self.card("email", "m1", "Paint order", "followup", meta={"made_task": TICKED}, link=MAIL + "cccccccccccccccc")
        self.card("cleanup", TIDIED, "Old one", "stale", link="https://app.todoist.test/task/" + TIDIED)

    def run_night(self, older=True, code=0):
        """One run of the module; then everything it knows is a day older."""
        env = {"HOME": str(self.home), "PATH": os.environ["PATH"], "PYTHONPATH": f"{HERE / 'alerts'}:{self.home / '.hermes/scripts'}", "WORLD": str(self.home / "world.json"),
               "REVIEWLIB_STATE": str(self.home / "reviews.json"), "WHAT_NOW_VAULT": str(self.home / "vault")}
        r = subprocess.run([sys.executable, str(MODULE)], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, code, r.stderr)
        if code:
            return
        self.status = next(l for l in r.stdout.splitlines() if l.startswith("#status"))
        state = self.home / ".hermes/state/nightly-comparison.json"
        said = json.loads(state.read_text())
        before = lambda d: (datetime.fromisoformat(d) - timedelta(days=1)).date().isoformat()
        said["links"].update(day=before(said["links"]["day"]), seen={k: before(v) for k, v in said["links"].get("seen", {}).items()})
        if older:
            state.write_text(json.dumps(said))
        return [l.split("\t", 1)[-1] for l in r.stdout.splitlines() if not l.startswith("#status ")]

    def test_each_link_is_told_on_the_second_night_once(self):
        self.world["tasks"].update({"Eeeeeeeeeeeeeeee": {"content": "Reply to the roofer", "description": MAIL + GONE_MAIL},
                                    "Ssssssssssssssss": {"content": "Paint the shed", "labels": ["shed"]},
                                    "Nnnnnnnnnnnnnnnn": {"content": "Not a project", "labels": ["important", "whatever"]}})
        self.world["gone_mail"] = [GONE_MAIL]
        self.card("email", "dated:m2", "Pay the water bill [now](https://x.test) 123456789", "dated", link=MAIL + DATED_MAIL)
        self.assertEqual(self.run_night(), [])
        self.assertIn("links differs (3), 3 to be seen a second night", self.status)
        (msg,) = self.run_night()
        for part in ("a dated email has no task: “Pay the water bill", "the email of task “Reply to the roofer” was deleted for good",
                     "task “Paint the shed” belongs to a project marked done", "Nothing was changed."):
            self.assertIn(part, msg)
        for part in ("x.test", "123456789", "Not a project"):
            self.assertNotIn(part, msg)
        self.assertEqual(self.run_night(), [])
        self.world["tasks"]["Ssssssssssssssss"]["checked"] = True
        self.put()
        self.assertEqual(self.run_night(), [])
        del self.world["tasks"]["Ssssssssssssssss"]["checked"]  # back again: new, and again on its second night
        self.put()
        self.assertEqual(self.run_night(), [])
        self.assertIn("Paint the shed", self.run_night()[0])

    def test_a_card_of_a_closed_task_is_closed_on_the_second_night_and_nothing_is_said(self):
        self.two_closed_cards()
        self.card("email", "m3", "Still open", "followup", meta={"made_task": "Oooooooooooooooo"})
        self.world["tasks"]["Oooooooooooooooo"] = {"content": "open"}
        self.put()
        self.assertEqual(self.run_night(), [])
        self.assertEqual(self.cards(), {"m1": "open", "m3": "open", TIDIED: "open"})
        self.assertEqual(self.run_night(), [])
        self.assertEqual(self.cards(), {"m1": "handled", "m3": "open", TIDIED: "handled"})
        self.assertIn("closed 2 review cards", self.status)
        log = (self.home / ".hermes/state/nightly-comparison.log").read_text()
        for part in ("email\tm1\topen -> handled", f"cleanup\t{TIDIED}\topen -> handled"):
            self.assertIn(part, log)
        self.assertIn("edit", (self.home / "world.json.ops").read_text().split())  # the review task's count
        self.assertEqual(self.run_night(), [])
        self.assertIn("links same", self.status)

    def put_back(self):
        """The runbook's way back: the cards the comparison closed are open again."""
        self.reviews = json.loads((self.home / "reviews.json").read_text())
        for kind in self.reviews.values():
            for item in kind["items"]:
                item["status"] = "open"
        self.put()

    def test_a_card_put_back_stays_open(self):
        self.two_closed_cards()
        self.run_night()
        self.run_night()
        self.run_night()  # no longer a find: it must be remembered all the same
        self.put_back()
        for _ in range(3):
            self.assertEqual(self.run_night(), [])
            self.assertEqual(self.cards(), {"m1": "open", TIDIED: "open"})

    def test_a_to_delete_card_and_one_with_undo_on_it_are_left(self):
        self.two_closed_cards()
        self.card("email", "m5", "Old offer", "delete", meta={"made_task": TICKED})
        self.card("email", "m6", "Paint again", "followup", meta={"made_task": TICKED, "undone": True})
        for _ in range(3):
            self.assertEqual(self.run_night(), [])
        self.assertEqual(self.cards(), {"m1": "handled", "m5": "open", "m6": "open", TIDIED: "handled"})

    def test_a_card_put_back_with_undo_stays_open(self):
        self.card("email", "m4", "Ask the bank", "followup", meta={"task": TICKED}, link=MAIL + "cccccccccccccccc")  # the Task button, then Undo
        for _ in range(3):
            self.assertEqual(self.run_night(), [])
        self.assertEqual(self.cards(), {"m4": "open"})
        self.assertIn("links same", self.status)

    def test_a_review_task_that_cant_be_written_is_said_on_the_page_only(self):
        self.two_closed_cards()
        self.run_night()
        self.world["ops_down"] = True
        self.put()
        self.assertEqual(self.run_night(), [])  # no line that would be a push and a task, and none of the error's words
        self.assertIn("review task not updated", self.status)
        self.assertNotIn("Buy paint", self.status)

    def test_a_run_stopped_at_the_review_task_remembers_what_it_closed_and_says_the_rest_next_time(self):
        self.two_closed_cards()
        self.run_night()
        self.world["ops_hangs"] = True
        self.put()
        self.mac(page=[CARD])
        self.run_night(code=-9)
        del self.world["ops_hangs"]
        self.put_back()
        (msg,) = self.run_night()
        self.assertIn(CARD["says"], msg)
        self.assertEqual(self.cards(), {"m1": "open", TIDIED: "open"})

    def test_links_py_is_given_less_than_the_runner_gives_the_module(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}), mock.patch.object(subprocess, "run") as run, mock.patch("builtins.print"), \
                mock.patch.dict(sys.modules, {"alertlib": alertlib}):
            run.return_value = types.SimpleNamespace(returncode=0, stdout='{"finds": []}')
            runpy.run_path(str(MODULE))
        self.assertEqual(run.call_args.kwargs["timeout"], 100)

    def test_a_damaged_list_of_cards_is_left_as_it_is(self):
        (self.home / "reviews.json").write_text("half a fi")
        with mock.patch.dict(os.environ, {"REVIEWLIB_STATE": str(self.home / "reviews.json")}):
            reviewlib = runpy.run_path(str(HERE / "reviewlib.py"))
        self.assertEqual(reviewlib["close_task_gone"](["email:m1"]), [])
        self.assertEqual((self.home / "reviews.json").read_text(), "half a fi")

    def test_cards_are_closed_under_the_lists_lock(self):
        self.two_closed_cards()
        with open(self.home / "reviews.json.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            code = "import reviewlib; reviewlib.close_task_gone(['email:m1'])"
            env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(HERE), "REVIEWLIB_STATE": str(self.home / "reviews.json")}
            with self.assertRaises(subprocess.TimeoutExpired):
                subprocess.run([sys.executable, "-c", code], env=env, timeout=2)
        self.assertEqual(self.cards()["m1"], "open")

    def test_the_links_are_looked_at_once_a_day(self):
        self.world["gmail_down"] = True
        self.world["tasks"]["Eeeeeeeeeeeeeeee"] = {"content": "Has mail", "description": MAIL + GONE_MAIL}
        self.put()
        for _ in range(7):
            self.assertEqual(self.run_night(older=False), [])  # one bad day, not seven

    def test_an_empty_answer_from_todoist_is_not_a_closed_task(self):
        self.two_closed_cards()
        self.world["empty"] = [TICKED]
        self.put()
        self.run_night()
        self.run_night()
        self.assertEqual(set(self.cards().values()), {"open"})
        self.assertIn("links couldn't look (Todoist can't be read", self.status)

    def test_a_message_from_a_run_that_closed_cards_doesnt_say_nothing_was_changed(self):
        self.two_closed_cards()
        self.run_night()
        self.mac(page=[CARD])
        (msg,) = self.run_night()
        self.assertIn(CARD["says"], msg)
        self.assertNotIn("Nothing was changed", msg)

    def test_a_task_opened_again_in_between_keeps_its_card(self):
        self.two_closed_cards()
        self.run_night()
        del self.world["tasks"][TICKED]["checked"]
        self.put()
        self.run_night()
        self.assertEqual(self.cards(), {"m1": "open", TIDIED: "handled"})

    def test_with_gmail_or_todoist_refusing_no_card_changes_and_it_is_said_the_seventh_time(self):
        for down, why, extra in (("gmail_down", "Gmail can't be read", {}), ("todoist_down", "Todoist can't be read", {}),
                                 ("unreadable", "Todoist can't be read", {"unreadable": [TICKED]})):
            with self.subTest(down=down, why=why):
                self.setUp()
                self.two_closed_cards()
                self.world["tasks"]["Eeeeeeeeeeeeeeee"] = {"content": "Has mail", "description": MAIL + GONE_MAIL}
                self.put()
                self.run_night()  # seen once
                self.world.update(extra or {down: True})
                self.put()
                self.mac(page=[CARD])
                (msg,) = self.run_night()
                self.assertIn(CARD["says"], msg)  # the Mac's half is still judged
                self.assertIn(f"links couldn't look ({why}", self.status)
                for _ in range(5):
                    self.assertEqual(self.run_night(), [])
                (msg,) = self.run_night()
                self.assertIn(f"couldn't look at the links 7 times in a row ({why}", msg)
                self.assertEqual(set(self.cards().values()), {"open"})

    def test_a_missing_vault_is_not_looked_at_and_cards_that_cant_be_closed_are_told(self):
        self.two_closed_cards()
        shutil.rmtree(self.home / "vault")
        self.run_night()
        self.assertIn("links couldn't look (the vault can't be read)", self.status)
        (self.home / "vault/areas").mkdir(parents=True)
        (self.home / ".hermes/scripts/reviewlib.py").write_text("raise RuntimeError('broken')")
        self.run_night()
        (msg,) = self.run_night()
        self.assertIn("a review card's task is closed: “Paint order”", msg)
        self.assertEqual(set(self.cards().values()), {"open"})


if __name__ == "__main__":
    unittest.main()
