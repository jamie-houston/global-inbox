"""Hermes's list of asks, and the address asks of the calendar job. Made-up events; nothing leaves this folder.

    python3 -m unittest test_asks      (from this folder)
"""
import contextlib, datetime as dt, importlib.util, io, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
import made_up_private  # noqa: E402,F401
sys.path[:0] = [str(HERE)]

HOME = "1 Made Up Lane"


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def event(ident, title, days, location=None, **more):
    start = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days)).replace(microsecond=0)
    return {"id": ident, "summary": title, "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": (start + dt.timedelta(hours=1)).isoformat()}, **({"location": location} if location else {}), **more}


class Call:
    def __init__(self, do):
        self.execute = do


class Calendar:
    def __init__(self, *events):
        self.items, self.patched, self.broken = {e["id"]: e for e in events}, [], False

    def events(self):
        return self

    def list(self, timeMin, timeMax, **_):
        return Call(lambda: {"items": [dict(e) for e in self.items.values() if timeMin <= e["end"]["dateTime"] and e["start"]["dateTime"] <= timeMax]})

    def get(self, calendarId, eventId):
        return Call(lambda: dict(self.items[eventId]))

    def patch(self, calendarId, eventId, body):
        def do():
            if self.broken:
                raise RuntimeError("no calendar, secret words")
            self.patched.append((eventId, body["location"]))
            self.items[eventId]["location"] = body["location"]
        return Call(do)


class Asks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        self.cal = Calendar(event("e1", "Pottery class", 3), event("e2", "Pottery class", 10))
        self.ce, self.asks = load("calendar-enrich"), load("hermes-asks")
        self.asks.STATE = f"{self.folder}/asks.json"
        self.ce.STATE, self.ce.LOG = f"{self.folder}/calendar.json", f"{self.folder}/log.md"
        self.ce.service = lambda: self.cal
        self.ce.private = {"home_address": HOME}.__getitem__
        self.asks.enrich = lambda: self.ce
        self.ce.asks = lambda: self.asks

    def run_job(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.ce.cmd_run(mock.Mock(dry_run=False))
        return json.loads(out.getvalue())

    def ask(self, title="Pottery class", guess=None):
        self.asks.add(title, guess)
        return self.asks.open_list()

    def answer(self, ident, words):
        return self.asks.answer(ident, words)

    def calendar_state(self):
        return self.ce.load_state()

    def test_the_job_asks_nothing_itself_and_stops_waking_once_asked(self):
        got = self.run_job()
        self.assertEqual([e["title"] for e in got["need_an_address"]], ["Pottery class"])
        self.assertEqual(self.asks.open_list(), [], "the job itself files nothing")
        self.assertNotIn("Pottery", json.dumps(self.calendar_state().get("asked", {})))
        with contextlib.redirect_stdout(io.StringIO()):
            self.ce.cmd_ask(mock.Mock(title=got["need_an_address"][0]["ref"], guess="12 Example St, the pottery shop"))
        card, = self.asks.open_list()
        self.assertIn('**Where is "Pottery class"?**', card["text"])
        self.assertEqual(card["choices"], ["12 Example St, the pottery shop", "At home", "No address, don't ask again"])
        self.assertEqual(self.run_job(), {"wakeAgent": False})
        self.assertFalse(hasattr(self.ce, "push"), "no push any more")

    def test_the_owners_words_for_home_come_from_the_settings(self):
        self.addCleanup(made_up_private.write)
        self.cal = Calendar(event("e1", "Tidy the made-up shed", 3))
        made_up_private.write(calendar_home_words=None)
        self.assertEqual([e["title"] for e in self.run_job()["need_an_address"]], ["Tidy the made-up shed"])
        made_up_private.write(calendar_home_words=["Made-up Shed"])
        self.run_job()
        self.assertEqual(self.cal.items["e1"]["location"], HOME)

    def test_the_likely_place_goes_on_every_event_and_counts_once(self):
        card, = self.ask(guess="12 Example St")
        first = self.answer(card["id"], "12 Example St")
        self.assertEqual(first, {"ok": True, "words": '"Pottery class" is at 12 Example St: added to 2 events.'})
        self.assertEqual(self.answer(card["id"], "12 Example St"), first)
        self.assertEqual(self.cal.patched, [("e1", "12 Example St"), ("e2", "12 Example St")])
        self.assertEqual(self.calendar_state()["known"], {"pottery class": "12 Example St"})
        self.assertEqual(self.asks.open_list(), [])

    def test_at_home_uses_the_home_address_and_never_says_it(self):
        card, = self.ask(guess=HOME)
        self.assertEqual(card["choices"], ["At home", "No address, don't ask again"])
        said = self.answer(card["id"], "At home")
        self.assertEqual(self.cal.items["e1"]["location"], HOME)
        self.assertNotIn(HOME, json.dumps([card, said]))

    def test_the_street_of_home_is_never_shown_and_a_button_typed_in_small_letters_counts(self):
        self.ce.private = {"home_address": "1 Made Up Lane, Sampletown"}.__getitem__
        card, = self.ask(guess="1 made up lane")
        self.assertEqual(card["choices"], ["At home", "No address, don't ask again"])
        said = self.answer(card["id"], "at home")
        self.assertEqual(self.cal.items["e1"]["location"], "1 Made Up Lane, Sampletown")
        self.assertNotIn("Made Up", said["words"])

    def test_no_control_character_of_a_stranger_gets_onto_a_card(self):
        self.cal = Calendar(event("e1", "Red\x1b[31m\u202e party", 3))
        card, = self.ask("Red\x1b[31m\u202e party")
        self.assertNotRegex(card["text"], "[\x00-\x1f\u202e]")

    def test_no_address_is_remembered_and_nothing_is_written(self):
        card, = self.ask()
        self.assertTrue(self.answer(card["id"], "No address, don't ask again")["ok"])
        self.assertEqual((self.cal.patched, self.calendar_state()["skip"]), ([], ["pottery class"]))
        self.assertEqual(self.run_job(), {"wakeAgent": False})

    def test_a_typed_address(self):
        card, = self.ask()
        self.answer(card["id"], "  7 Typed Road ")
        self.assertEqual(self.cal.items["e2"]["location"], "7 Typed Road")

    def test_words_of_strangers_run_nothing(self):
        title = """Party $(touch {0}/ran); `touch {0}/ran` ' " | [x]""".format(self.folder)
        self.cal = Calendar(event("e1", title, 3))
        card, = self.ask(title, guess="$(touch x) ; 'y' | [z]")
        env = {**os.environ, "PATH": os.environ["PATH"]}
        # the command line the Mac sends: the words on standard input
        code = ("import importlib.util, sys; spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); "
                "spec.loader.exec_module(m); m.STATE = sys.argv[2]; sys.argv[1:] = ['open']; sys.exit(m.main())")
        r = subprocess.run([sys.executable, "-c", code, str(HERE / "hermes-asks.py"), self.asks.STATE], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.answer(card["id"], f"; touch {self.folder}/ran $(touch {self.folder}/ran)")
        self.assertFalse(os.path.exists(f"{self.folder}/ran"))
        for choice in card["choices"]:
            self.assertFalse(set("|[]\n") & set(choice), choice)

    def test_a_failure_brings_the_card_back_with_the_reason(self):
        card, = self.ask(guess="12 Example St")
        self.cal.broken = True
        said = self.answer(card["id"], "12 Example St")
        self.assertFalse(said["ok"])
        self.assertNotIn("secret words", said["words"])
        again, = self.asks.open_list()
        self.assertNotEqual(again["id"], card["id"])
        self.assertIn(said["words"], again["text"])
        self.cal.broken = False
        self.assertEqual(self.answer(card["id"], "12 Example St"), said, "the old one says the same again")
        self.assertEqual(self.cal.patched, [])

    def test_undo_clears_only_what_the_answer_filled(self):
        card, = self.ask()
        self.cal.items["e2"]["location"] = "Already there"
        self.answer(card["id"], "7 Typed Road")
        self.cal.items["e3"] = event("e3", "Pottery class", 12, location="7 Typed Road")
        self.asks.undo("pottery class")
        self.assertEqual([self.cal.items[i].get("location") for i in ("e1", "e2", "e3")], ["", "Already there", "7 Typed Road"])
        self.assertEqual(self.calendar_state()["known"], {})

    def test_undo_of_no_address(self):
        card, = self.ask()
        self.answer(card["id"], "No address, don't ask again")
        self.asks.undo(card["id"])
        self.assertEqual(self.calendar_state()["skip"], [])

    def test_five_at_once_the_soonest_first_and_one_stays_once_shown(self):
        self.cal = Calendar(*(event(f"e{n}", f"Event {n}", n) for n in range(2, 9)))
        for n in (8, 7, 6, 5, 4, 3, 2):
            self.asks.add(f"Event {n}")
        first = self.asks.open_list()
        self.assertEqual([c["text"].split('"')[1] for c in first], [f"Event {n}" for n in (2, 3, 4, 5, 6)])
        self.cal.items["e1"] = event("e1", "Event 1", 1)
        self.asks.add("Event 1")
        self.assertEqual(self.asks.open_list(), first, "a shown one isn't pushed out")
        self.answer(first[0]["id"], "No address, don't ask again")
        self.assertIn('"Event 1"', self.asks.open_list()[0]["text"])

    def test_a_passed_event_and_one_that_got_a_place_take_their_ask_along(self):
        self.cal = Calendar(event("e1", "Soon over", 1), event("e2", "Gets a place", 2))
        self.asks.add("Soon over"), self.asks.add("Gets a place")
        self.assertEqual(len(self.asks.open_list()), 2)
        self.cal.items["e2"]["location"] = "Set by hand"
        self.run_job()
        self.assertEqual([c["text"].split('"')[1] for c in self.asks.open_list()], ["Soon over"])
        later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=2)
        self.assertEqual(self.asks.open_list(later), [])

    def test_home_written_out_is_not_shown_as_a_guess(self):
        self.ce.private = {"home_address": "1 Made Up Ln, Sampletown"}.__getitem__
        card, = self.ask(guess="1 Made Up Lane, Sampletown")
        self.assertEqual(card["choices"], ["At home", "No address, don't ask again"])

    def test_the_board_doesnt_wait_for_an_answer_that_is_being_carried_out(self):
        self.ask()
        with self.asks.asks():
            with self.assertRaises(BlockingIOError):
                self.asks.open_list()

    def test_an_answer_given_while_the_job_runs_is_kept(self):
        card, = self.ask()
        self.cal.items["e9"] = event("e9", "Chess", 4)
        refresh = self.asks.refresh

        def meanwhile(events):
            self.answer(card["id"], "No address, don't ask again")
            refresh(events)
        self.asks.refresh = meanwhile
        self.run_job()
        self.assertEqual(self.calendar_state()["skip"], ["pottery class"])

    def test_a_skip_while_an_answer_is_carried_out_is_kept(self):
        card, = self.ask()
        patch = self.ce.patch

        def meanwhile(*a):
            with contextlib.redirect_stdout(io.StringIO()):
                self.ce.cmd_skip(mock.Mock(title="Stand-in"))
            patch(*a)
        self.ce.patch = meanwhile
        self.answer(card["id"], "7 Typed Road")
        self.assertEqual((self.calendar_state()["skip"], self.calendar_state()["known"]), (["stand-in"], {"pottery class": "7 Typed Road"}))

    def test_undo_passes_over_an_event_that_was_deleted_since(self):
        card, = self.ask()
        self.answer(card["id"], "7 Typed Road")
        self.cal.items["e1"]["status"] = "cancelled"
        self.asks.undo(card["id"])
        self.assertEqual([self.cal.items[i]["location"] for i in ("e1", "e2")], ["7 Typed Road", ""])
        self.assertEqual(self.calendar_state()["known"], {})


class Board(unittest.TestCase):
    def test_the_board_can_load_the_list_of_asks(self):
        self.assertEqual(load("what-now").load_beside("hermes-asks").LIMIT, 5)


if __name__ == "__main__":
    unittest.main()
