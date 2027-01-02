"""The page for the browsers on this Mac (`core/local_page.py`): who gets in, what shows, and that it goes when it isn't asked for. The real `task-session` on a
made-up vault, the real server on a port of its own. launchd and the browser are stand-ins here: how it is tried with them is in docs/install.md. Made-up words only."""
import contextlib
import http.client
import json
import os
import plistlib
import re
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

from paths import ROOT, stand_in  # noqa: F401
import practice_lock

practice_lock.require()
import test_phone_topic
from adapters import local_page_mac as launched
from core import local_page as local, page, record, road, settings

ts = test_phone_topic.ts
E = test_phone_topic.E


class Browser:
    """Asks as one does. `headers`: over what the page itself would send."""

    def __init__(self, port):
        self.port, self.key = port, None

    def ask(self, path, method="GET", body=None, headers=(), at="127.0.0.1"):
        sent = {"Host": f"localhost:{self.port}", "Sec-Fetch-Site": "same-origin", **({"X-Gi-Key": self.key} if self.key else {}),
                **({"Origin": f"http://localhost:{self.port}", "Content-Type": "application/json"} if method == "POST" else {}), **dict(headers)}
        link = http.client.HTTPConnection(at, self.port, timeout=10)
        link.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        body = None if body is None else json.dumps(body).encode()
        for name, value in {**sent, **({"Content-Length": str(len(body))} if body else {})}.items():
            for one in value if isinstance(value, list) else [value]:
                if one is not None:
                    link.putheader(name, one)
        link.endheaders(body)
        r = link.getresponse()
        self.headers, data = r.headers, r.read()
        link.close()
        return r.status, data

    def trade(self, code, **more):
        status, data = self.ask("/key", "POST", {"code": code}, **more)
        return json.loads(data)["key"] if status == 200 else None


class Base(test_phone_topic.Base):
    def setUp(self):
        super().setUp()
        ts.book().record.write(road.line(False))  # no phone here: the page has a switch of its own
        self.wanted = True
        p = mock.patch.object(settings, "local_page", lambda: self.wanted)
        p.start()
        self.addCleanup(p.stop)
        self.folder = f"{ts.book().record.folder}/local-page"
        self.keys = local.Keys(self.folder)

    def press(self, given):
        """What `task-session local-page press` does, in this process."""
        try:
            return True, ts.local_page("press", given)
        except ts.Stop as e:
            return False, str(e)

    def shown(self, look=None):
        s = local.Shown(lambda: record.Record(ts.book().record.folder, "here"), self.folder, self.keys.secret(), f"{self.root}/no-views.json", look or (lambda: ts.local_page("read")), self.press)
        self.addCleanup(s.lock.acquire)  # a look that still goes on beside the page ends before its folder does
        return s

    def lists(self):
        ts.look()
        ts.local_page("read")
        return json.loads(json.dumps(self.shown(lambda: None).waiting()))  # that was the look

    def on(self, **more):
        """The page, on both addresses this Mac's `localhost` has. -> (a browser, what `serve` gave, once it ends)."""
        four = socket.create_server(("127.0.0.1", 0))
        port = four.getsockname()[1]
        six = socket.create_server(("::1", port), family=socket.AF_INET6)
        ended = []
        run = threading.Thread(target=lambda: ended.append(local.serve([four, six], port, self.shown(), self.keys, lambda: self.wanted, every=0.02, **more)), daemon=True)
        run.start()
        def off():
            self.wanted = False
            run.join(20)
        self.addCleanup(off)
        return Browser(port), run, ended


class WhoGetsIn(Base):
    def test_a_code_is_good_once_for_a_minute_and_only_hashes_are_on_disk(self):
        code = self.keys.code()
        self.assertIsNone(self.keys.trade("x" * 43))
        key = self.keys.trade(code)
        self.assertTrue(self.keys.knows(key))
        self.assertFalse(self.keys.knows(code))
        self.assertIsNone(self.keys.trade(code))
        late, now = self.keys.code(), time.time()
        for other in (now + local.CODE_LASTS + 1, now - 100):  # a clock put back makes it no longer
            with mock.patch.object(time, "time", lambda other=other: other):
                self.assertIsNone(self.keys.trade(late))
        first, second = self.keys.code(), self.keys.code()
        self.assertIsNone(self.keys.trade(first))
        self.assertTrue(self.keys.trade(second))
        with open(f"{self.folder}/keys.json") as f:
            kept = f.read()
        for token in (code, key, late, first, second):
            self.assertNotIn(token, kept)
        self.assertEqual([os.stat(p).st_mode & 0o777 for p in (self.folder, f"{self.folder}/keys.json")], [0o700, 0o600])

    def test_two_browsers_at_once_get_one_key_from_one_code(self):
        code, got = self.keys.code(), []
        runs = [threading.Thread(target=lambda: got.append(local.Keys(self.folder).trade(code))) for _ in range(12)]
        [r.start() for r in runs], [r.join() for r in runs]
        self.assertEqual(len([k for k in got if k]), 1)

    def test_words_need_the_key_and_the_pages_own_files_dont(self):
        b, _, _ = self.on()
        for path in local.FILES:
            self.assertEqual(b.ask(path)[0], 200, path)
        self.assertEqual(b.headers["Content-Security-Policy"], page.SAFE["Content-Security-Policy"])
        for path in ("/waiting", "/plan/x", "/card/x", "/sent", "/nowhere", "/../bin/gi", "/keys.json"):
            self.assertEqual(b.ask(path)[0], 401, path)
        code = self.keys.code()
        self.assertEqual(b.ask("/waiting", headers={"X-Gi-Key": code})[0], 401)
        b.key = b.trade(code)
        self.assertEqual([b.ask(p)[0] for p in ("/waiting", "/plan/x", "/card/x", "/sent", "/nowhere", "/../bin/gi")], [200, 404, 404, 404, 404, 404])
        self.assertEqual(b.ask("/waiting", at="::1")[0], 200)
        for wrong in ([b.key, b.key], b.key[:-1], "", f"{b.key} "[::-1]):
            self.assertEqual(b.ask("/waiting", headers={"X-Gi-Key": wrong})[0], 401)
        self.keys.forget()
        self.assertEqual(b.ask("/waiting")[0], 401)

    def test_another_address_another_page_and_every_other_way_of_asking_are_refused(self):
        b, _, _ = self.on()
        b.key, home = b.trade(self.keys.code()), f"localhost:{b.port}"
        for host in (None, "evil.example", f"evil.example:{b.port}", f"127.0.0.1:{b.port}", "localhost", f"LOCALHOST.:{b.port}", [home, home]):
            for path in ("/", "/waiting"):
                self.assertEqual(b.ask(path, headers={"Host": host})[0], 403, (host, path))
        for more in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": f"http://127.0.0.1:{b.port}"}, {"Origin": [f"http://{home}"] * 2}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "none"}):
            self.assertEqual(b.ask("/waiting", headers=more)[0], 403, more)
            code = self.keys.code()
            self.assertIsNone(b.trade(code, headers=more))
            self.assertTrue(self.keys.trade(code), "a refused one doesn't use it up")
        self.assertEqual(b.ask("/", headers={"Sec-Fetch-Site": "none"})[0], 200)  # opened from Overview, or typed
        for more in ({"Origin": None}, {"Content-Type": "text/plain"}, {"Content-Type": None}):
            self.assertIsNone(b.trade(self.keys.code(), headers=more))
        for path in ("/topic", "/task", "/add", "/view", "/job", "/waiting", "/", "/sent", "/discuss"):
            self.assertEqual(b.ask(path, "POST", {"id": "x", "words": "yes", "do": "answer"})[0], 405, path)
        for method in ("OPTIONS", "PUT", "DELETE", "PATCH", "HEAD", "TRACE", "EVIL"):
            self.assertEqual(b.ask("/waiting", method)[0], 405, method)
            self.assertFalse([h for h in b.headers if h.lower().startswith("access-control")])

    def test_it_is_asked_at_every_request_whether_it_may_be_there_and_then_nothing_listens(self):
        b, run, ended = self.on(sure=0.6)
        b.key = b.trade(self.keys.code())
        self.wanted = False
        self.assertEqual([b.ask(p)[0] for p in ("/", "/waiting")], [403, 403])
        self.wanted = True  # a settings file being written reads as none for a moment
        time.sleep(0.1)
        self.assertEqual(b.ask("/waiting")[0], 200)
        self.wanted = False
        run.join(10)
        self.assertEqual(ended, ["off"])
        self.assertFalse(launched.taken(b.port))

    def test_unasked_it_ends_and_leaves_the_port_to_launchd(self):
        _, run, ended = self.on(idle=0.2)
        run.join(10)
        self.assertEqual(ended, ["idle"])


class WhatShows(Base):
    def test_all_that_the_phone_would_have_with_buttons_for_answers_and_put_off_only(self):
        ts.book().record.write(road.line(True))
        self.answered("Which roof?", "A flat one")
        self.card("Which colour?")
        self.plan()
        self.said("Order the wood too?")
        self.noted("Four posts.")
        self.carry()
        def bare(x):
            """Less the ids, which each has by its own secret, and what can be pressed."""
            if isinstance(x, dict):
                return {k: bare(v) for k, v in x.items() if k not in ("id", "of", "card", "cards", "buttons", "do", "asked", "topic", "talk") or k == "talk" and isinstance(v, list)}
            return [bare(v) for v in x] if isinstance(x, list) else x
        there, here = json.loads(json.dumps(self.phone())), self.lists()
        self.assertTrue(there["cards"] and there["projects"] and there["msgs"])
        for name in ("cards", "fin", "msgs", "projects", "boxes"):
            self.assertEqual(bare(here[name]), bare(there[name]), name)
        text = json.dumps(here)
        self.assertNotIn('"do"', text)
        buttons = [b for c in here["cards"] for b in c.get("buttons", {}).get("show", ())]
        self.assertEqual({b.get("id", "box") for b in buttons}, {"box", "answer", "send", "change", "off"} & {b.get("id", "box") for b in buttons})
        self.assertTrue({"box", "off"} <= {b.get("id", "box") for b in buttons})
        self.assertEqual(text.count('"buttons"'), sum("buttons" in c for c in here["cards"]))  # on cards and nowhere else
        for word in ("Which colour?", "Shed", "A flat one"):
            self.assertIn(word, text)
        plan = next(c for c in here["cards"] if c["plan"])
        self.assertIn("Chunk", self.shown().plan(plan["id"]))
        self.assertEqual(self.shown().card(plan["id"])["state"], "open")
        note = next(n for p in here["projects"] for t in p["topics"] for n in t.get("notes", ()))
        self.assertIn("Four posts", self.shown().plan(note["id"]))

    def test_the_record_and_the_phones_own_file_are_as_they_were(self):
        self.card("Which colour?")
        ts.look()
        mine = ts.book().record.refresh()
        def there():
            out = {}
            for name in sorted(os.listdir(mine.folder)):
                if os.path.isfile(f"{mine.folder}/{name}"):
                    with open(f"{mine.folder}/{name}", "rb") as f:
                        out[name] = f.read()
            return out
        before = there()
        self.assertIn("Which colour?", json.dumps(self.lists()))
        self.assertEqual({k: v for k, v in there().items() if v != before.get(k)}, {})
        self.assertIsNone(road.on(mine.refresh().events))

    def test_a_private_card_is_there_without_a_word_also_one_that_turned_so(self):
        self.later(1)
        ts.note_said("report", "SECRET one", project="proj", private=True)
        self.card("Which colour?")
        card = next(e for e in ts.book().record.refresh().events if e["ev"] == "card")
        self.assertIn("Which colour?", json.dumps(self.lists()))
        local.keep(self.folder, {}, {card["id"]})  # what a look finds once its project turned private
        now = json.loads(json.dumps(self.shown(lambda: None).waiting()))
        self.assertNotIn("Which colour?", json.dumps(now))
        self.assertNotIn("SECRET", json.dumps(now))
        self.assertEqual([c["private"] for c in now["cards"]], [True])
        self.assertLessEqual(set(now["cards"][0]), {"id", "rec", "private", "machine", "at", "until"})
        self.assertIsNone(self.shown(lambda: None).plan(now["cards"][0]["id"]))
        self.assertIn(card["id"], local.covered(self.folder)[0])
        ts.local_page("read")
        self.assertIn(card["id"], local.covered(self.folder)[0])  # for good: the next look doesn't bring it back

    def test_a_full_number_in_a_line_of_before_doesnt_show(self):
        number = "80417" + "26395"
        with mock.patch("core.unsaved.cut", lambda value: value):
            self.card(f"Pay from account {number}?")
            self.assertIn(number, json.dumps(ts.book().record.refresh().events))
        here = self.lists()
        self.assertNotIn(number, json.dumps(here))
        self.assertEqual(len(here["cards"]), 1)

    def test_before_the_first_look_at_the_topics_nothing_shows(self):
        self.card("Which colour?")
        s = self.shown(lambda: None)  # it fails
        self.assertEqual([s.waiting(), s.plan("x"), s.card("x")], [None, None, None])
        b, _, _ = self.on()
        b.key = b.trade(self.keys.code())
        with mock.patch.object(ts, "local_page", lambda what: None):
            self.assertEqual(b.ask("/waiting")[0], 503)

    def test_an_id_there_is_no_ones_else(self):
        self.card("Which colour?")
        card = next(e["id"] for e in ts.book().record.refresh().events if e["ev"] == "card")
        self.assertEqual([c["id"] for c in self.lists()["cards"]], [road.changed(self.keys.secret(), card)])


class Presses(Base):
    def setUp(self):
        super().setUp()
        self.browser, _, _ = self.on()
        self.browser.key = self.browser.trade(self.keys.code())

    def rows(self):
        ts.look()
        return json.loads(self.browser.ask("/waiting")[1])["cards"]

    def pressed(self, row, words, do="answer", name="a" * 24, **more):
        status, data = self.browser.ask("/answer", "POST", {"id": row if isinstance(row, str) else row["id"], "words": words, "do": do, "press": name}, **more)
        try:
            reply = json.loads(data)
        except ValueError:
            reply = {}
        return status, reply.get("text", "")

    def events(self, *kinds):
        return [e for e in ts.book().record.refresh().events if e["ev"] in kinds]

    def answers(self):
        return [m["text"] for m in ts.said_log() if m["kind"] == "answer"]

    def test_an_answer_is_saved_as_the_persons_own_and_the_card_is_closed(self):
        self.card("Which colour?")
        self.assertEqual(self.pressed(self.rows()[0], "Blue, please"), (200, "Saved."))
        self.assertEqual(self.answers(), ["Blue, please"])
        self.assertTrue([m for m in ts.said_log() if m["kind"] == "answer"][0]["screen"])
        self.assertEqual([e["how"] for e in self.events("card_end")], ["answered"])
        self.assertEqual(self.events("press", "taken"), [])
        self.assertEqual(self.rows(), [])

    def test_a_plans_yes_and_its_notes_are_saved(self):
        self.plan()
        row = next(c for c in self.rows() if c["plan"])
        self.assertEqual(self.pressed(row, "Change: 1. The wall: thicker")[0], 200)
        self.assertEqual(self.answers(), ["Change: 1. The wall: thicker"])

    def test_put_off(self):
        self.card("Which colour?")
        row = self.rows()[0]
        self.assertEqual(self.pressed(row, "fortnight", "snooze")[0], 409)
        self.assertEqual(self.events("snooze"), [])
        self.assertEqual(self.pressed(row, "week", "snooze")[0], 200)
        self.assertAlmostEqual(self.events("snooze")[0]["until"], time.time() + 7 * 86400, delta=600)
        self.assertEqual(self.answers(), [])

    def test_one_press_counts_once_also_after_the_page_was_started_again(self):
        self.card("Which colour?")
        row = self.rows()[0]
        self.assertEqual(self.pressed(row, "Blue"), (200, "Saved."))
        self.assertEqual(self.pressed(row, "Blue"), (200, "Saved."))
        again, _, _ = self.on()
        again.key, self.browser = self.browser.key, again
        self.assertEqual(self.pressed(row, "Blue"), (200, "Saved."))
        self.assertEqual(self.answers(), ["Blue"])
        self.assertEqual(self.pressed(row, "Green")[0], 409)  # the same name for other words
        status, why = self.pressed(row, "Green", name="b" * 24)
        self.assertEqual(status, 409)
        self.assertIn("already answered", why)
        self.assertEqual(self.answers(), ["Blue"])

    def test_without_the_key_or_from_elsewhere_nothing_is_saved(self):
        self.card("Which colour?")
        row = self.rows()[0]
        key, code = self.browser.key, self.keys.code()
        for wrong in (None, "x" * 43, code):
            self.browser.key = wrong
            self.assertEqual(self.pressed(row, "Blue")[0], 401)
        self.browser.key = key
        for more in ({"Origin": "https://evil.example"}, {"Origin": None}, {"Host": "evil.example"}, {"Content-Type": "text/plain"}, {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.pressed(row, "Blue", headers=more)[0], 403, more)
        self.assertEqual(self.answers(), [])
        self.assertEqual(self.browser.trade(code) is not None, True)  # and none of those used the code

    def test_only_the_named_presses_and_nothing_that_is_no_press(self):
        self.card("Which colour?")
        row = self.rows()[0]
        for do in ("discuss", "back", "seen", "start", ""):
            self.assertEqual(self.pressed(row, "Blue", do)[0], 400, do)
        for body in ([], {"id": row["id"], "words": "Blue", "do": "answer"}, {"id": row["id"], "words": 1, "do": "answer", "press": "a" * 24},
                     {"id": row["id"], "words": "Blue", "do": "answer", "press": "../x"}):
            self.assertEqual(self.browser.ask("/answer", "POST", body)[0], 400, body)
        self.assertEqual(self.pressed(row, "x" * (page.WORDS + 1))[0], 413)
        self.assertEqual(self.pressed(row, " ")[0], 409)
        self.assertEqual(self.answers(), [])

    def test_a_cards_real_name_is_not_taken_from_the_browser(self):
        self.card("Which colour?")
        self.rows()
        card = self.events("card")[0]
        for name in (card["id"], card["key"]):
            self.assertEqual(self.pressed(name, "Blue")[0], 409)
        self.assertEqual(self.answers(), [])

    def test_a_card_that_turned_private_since_it_was_shown_is_refused(self):
        self.card("Which colour?")
        row = self.rows()[0]
        card = self.events("card")[0]
        local.keep(self.folder, {}, {card["id"]})
        status, why = self.pressed(row, "Blue")
        self.assertEqual(status, 409)
        self.assertIn("private", why)
        self.assertEqual(self.answers(), [])
        self.assertEqual([c.get("buttons") for c in self.rows()], [None])

    def test_a_plan_that_changed_since_it_was_shown_is_refused(self):
        self.plan()
        row = next(c for c in self.rows() if c["plan"])
        real = ts.plan_fields
        with stand_in(ts, "cmd_cards", "plan_fields", lambda note: {**real(note), "plan_is": "another", "plan": "## Chunk 1: Other\n"}):
            for words, name in (("Approved", "a" * 24), ("Change: no", "b" * 24)):
                status, why = self.pressed(row, words, name=name)
                self.assertEqual(status, 409, words)
                self.assertIn("changed", why)
        self.assertEqual(self.answers(), [])

    def test_a_plan_whose_note_the_page_cant_read_is_answered_in_overview(self):
        """As macOS does it to a background program with notes in Documents."""
        self.plan()
        row = next(c for c in self.rows() if c["plan"])
        with stand_in(ts, "cmd_cards", "plan_fields", lambda note: None):
            ts.local_page("read")
            self.assertEqual([c.get("buttons") for c in self.rows() if c["plan"]], [None])
            status, why = self.pressed(row, "Approved")
        self.assertEqual(status, 409)
        self.assertIn("Overview", why)
        self.assertEqual(self.answers(), [])
        ts.local_page("read")
        self.assertTrue(next(c for c in self.rows() if c["plan"])["buttons"])  # readable again

    def test_a_card_that_only_overview_presses_has_no_buttons(self):
        self.card("Which colour?")
        row = self.rows()[0]
        with mock.patch.object(local, "in_overview", lambda e: True):
            self.assertEqual([c.get("buttons") for c in self.rows()], [None])
            status, why = self.pressed(row, "Blue")
        self.assertEqual(status, 409)
        self.assertIn("Overview", why)
        self.assertEqual(self.answers(), [])
        for e in ({"change": {"branch": "x"}}, {"ask": "send"}, {"ask": "heard"}):
            self.assertTrue(local.in_overview(e), e)
        self.assertFalse(local.in_overview({"ask": "plan"}))

    def test_a_password_or_card_number_is_not_saved(self):
        self.card("Which colour?")
        number = "80417" + "26395"
        status, why = self.pressed(self.rows()[0], f"Use account {number}")
        self.assertEqual(status, 409)
        self.assertNotIn(number, why)
        self.assertEqual(self.answers(), [])

    def test_no_session_may_press(self):
        for name in ts.SESSION_ENV:
            with mock.patch.dict(os.environ, {name: "1"}), self.assertRaisesRegex(ts.Stop, "only the page"):
                ts.local_page("press", {})

    def test_what_the_page_runs_says_the_commands_own_words(self):
        said = lambda code, out="", err="": local.ask_command(["x"], {}, run=lambda *a, **k: subprocess.CompletedProcess(a, code, out, err))
        self.assertEqual(said(0, "Saved.\n"), (True, "Saved."))
        self.assertEqual(said(1, err="noise\ntask-session: it was already answered\n"), (False, "It was already answered"))
        self.assertEqual(said(1, err="Traceback: /secret/path"), (False, "It wasn't saved. Answer it in Overview."))

        def slow(*a, **k):
            raise subprocess.TimeoutExpired("x", 60)
        self.assertEqual(local.ask_command(["x"], {}, run=slow), (False, "No reply, so it may not be saved. Look again."))


class ItsPlaceOnThisMac(Base):
    def test_the_button_is_the_persons_own_and_needs_the_setting(self):
        ran = []
        with mock.patch.object(launched, "there", lambda *a: ran.append(a)), mock.patch.object(launched, "show", ran.append):
            for place in ("session", "agent"):
                with mock.patch.object(ts.typist, "place", lambda place=place: place):
                    for what in ("open", "forget"):
                        with self.assertRaisesRegex(ts.Stop, "only you"):
                            ts.local_page(what)
            with mock.patch.object(ts.typist, "place", lambda: "screen"):
                self.wanted = False
                for what in ("open", "forget"):
                    with self.assertRaisesRegex(ts.Stop, "isn't on"):
                        ts.local_page(what)
                self.assertEqual(ran, [])
                self.wanted = True
                ts.local_page("open")
                (command, port, file), address = ran
                self.assertEqual((command[1:], port, file), (["local-page", "serve"], settings.LOCAL_PORT, settings.file()))
                code = re.fullmatch(rf"http://localhost:{settings.LOCAL_PORT}/#open/([\w-]{{43}})", address)[1]
                key = self.keys.trade(code)
                self.assertTrue(self.keys.knows(key))
                ts.local_page("forget")
                self.assertFalse(self.keys.knows(key))

    def test_off_takes_all_of_it_away(self):
        self.lists()
        gone = []
        with mock.patch.object(launched, "away", lambda: gone.append(os.path.exists(self.folder))):
            ts.local_page("off")
        self.assertEqual(gone, [False])  # the folder first: started by launchd, taking the agent away ends the program

    def test_a_look_that_is_still_going_on_then_brings_nothing_back(self):
        self.card("Which colour?")
        look = ts.shown_there
        def meanwhile(*a):
            found = look(*a)
            with mock.patch.object(launched, "away", lambda: None):
                ts.local_page("off")
            return found
        with stand_in(ts, "cmd_views", "shown_there", meanwhile), contextlib.suppress(OSError):
            ts.local_page("read")
        self.assertFalse(os.path.exists(self.folder))

    def test_launchd_holds_the_port_on_both_addresses_of_this_mac_and_no_other(self):
        agent = plistlib.loads(plistlib.dumps(launched.agent(["/x/task-session", "local-page", "serve"], 8737, "/h/settings.json")))
        self.assertEqual(sorted(s["SockNodeName"] for s in agent["Sockets"].values()), ["127.0.0.1", "::1"])
        self.assertEqual({s["SockServiceName"] for s in agent["Sockets"].values()}, {"8737"})
        self.assertEqual(agent["WatchPaths"], ["/h/settings.json"])
        self.assertFalse({"KeepAlive", "RunAtLoad"} & set(agent))
        self.assertFalse(launched.LABEL.startswith("com.global-inbox."))  # those are the jobs a person's list shows

    def test_nothing_is_opened_where_another_program_has_the_port(self):
        with socket.create_server(("127.0.0.1", 0)) as other, mock.patch.object(launched, "launchctl", lambda *a: subprocess.CompletedProcess(a, 1, "", "")):
            with self.assertRaisesRegex(launched.Cant, "another program"):
                launched.there(["x"], other.getsockname()[1], "/h/settings.json")
        self.assertFalse(os.path.exists(launched.path()))

    def test_one_from_another_home_is_left_alone(self):
        """A test or a try-out has a home of its own, and launchd has one list for all of them."""
        did = []
        def says(at):
            return lambda *a: did.append(a[0]) or subprocess.CompletedProcess(a, 0, f"x = {{\n\tpath = {at}\n", "")
        for at, calls in (("/elsewhere/com.overview.local-page.plist", ["print"]), (launched.path(), ["print", "bootout"])):
            did.clear()
            with mock.patch.object(launched, "launchctl", says(at)):
                launched.away()
            self.assertEqual(did, calls)

    def test_who_isnt_started_by_launchd_gets_no_port(self):
        with self.assertRaises(launched.Cant):
            launched.handed()


class TheSetting(unittest.TestCase):
    def test_only_true_and_only_without_a_server(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, GI_CONFIG=folder):
            def says(text):
                with open(f"{folder}/settings.json", "w") as f:
                    f.write(text)
                return settings.local_page()
            self.assertFalse(settings.local_page())
            self.assertEqual([says(t) for t in ("{}", '{"local_page": true}', '{"local_page": "yes"}', '{"local_page": 1}', '{"local_page": false}', '{"local_page": tr', "[]", *(f'{{"local_page": true, "{k}": null}}' for k in settings.AWAY))],
                             [False, True] + [False] * (5 + len(settings.AWAY)))


if __name__ == "__main__":
    unittest.main()
