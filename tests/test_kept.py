"""The plan and the picture the user decided on: the real `task-session` on a made-up vault, the server's own
script on a made-up folder of pages, and the phone's page over the real road."""
import importlib.util
import io
import json
import os
import sys
import types
import unittest
from unittest import mock

from paths import ROOT, stand_in, stand_in
import test_phone_press
from test_steps import A, PLAN, ts
from core import feed, hub, road, said, topics

SITE = "https://box.invalid:8443"
HERMES = ts.hermes  # as it is, before a test puts its own in its place
spec = importlib.util.spec_from_file_location("keep_picture", f"{ROOT}/hermes/keep-picture.py")


class Base(test_phone_press.Base):
    def setUp(self):
        super().setUp()
        self.kp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.kp)
        self.kp.PAGES, ts.KEPT = f"{self.root}/pages", f"{self.root}/kept"
        os.makedirs(self.kp.PAGES)
        self.addCleanup(setattr, ts, "DASHBOARD", ts.DASHBOARD)
        ts.DASHBOARD = SITE
        self.asked, self.at_ = [], {}
        plain = ts.hermes
        ts.hermes = lambda script, *a, **k: self.server(*a, **k) if script == "keep-picture.py" else plain(script, *a)
        self.page("shed", "<p>Red</p>")

    def server(self, *args, given=None):
        self.asked.append(args)
        if self.away:
            raise ts.Stop("ssh: connect to host box port 22: No route to host")
        at = self.at_.get(args[1] if len(args) > 1 else "", 0)
        with mock.patch.object(sys, "stdin", io.StringIO(given or "")), mock.patch.object(self.kp.os, "fstat", lambda fd: types.SimpleNamespace(st_mtime=at, st_ctime=at)):
            return json.dumps(self.kp.main(list(args)))

    def page(self, name, words):
        """A mock-up is put on the server now."""
        with open(f"{self.kp.PAGES}/mockup-{name}.html", "w") as f:
            f.write(words)
        self.at_[f"mockup-{name}.html"] = ts.time.time()

    def plans(self, words=f"Look at {SITE}/mockup-shed.html first.", note="80-shed", topic="shed", **more):
        self.note_says(f"{words}\n\n{PLAN}", note)
        self.later(1)
        self.as_guarded(A, lambda: ts.ask_plan("proj", "The plan for the shed", ["one"], note, topic=topic, **more))
        self.later(1)
        return next(c for c in ts.all_cards().values() if c.get("note") == note and not c["end"])

    def yes(self, card, words="Approved"):
        self.later(1)
        ts.answer(card["key"], words)

    def look(self):
        """The once-a-minute one."""
        self.later(60)
        ts.look()
        ts.phone_views()
        if ts.keep_pictures():
            ts.phone_views()
        self.link.sync()

    def row(self, name="shed"):
        return next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == name)

    def decided(self, name="shed"):
        return [(d["kind"], d["kept"], d["why"]) for d in self.row(name)["decided"]]

    def here(self):
        return sorted(os.listdir(ts.KEPT)) if os.path.isdir(ts.KEPT) else []

    def on_server(self):
        return sorted(n for n in os.listdir(self.kp.PAGES) if "kept" in n)

    def copies(self):
        return [hub.Copy(self.there, "here")]

    def reports(self):
        return [m for m in ts.book().log() if m["kind"] == "report" and "isn't kept" in m["text"]]


class Keeps(Base):
    def test_8_a_yes_on_the_mac_in_chat_and_on_the_phone_each_keep_it_and_it_stays_as_it_was(self):
        for n, where in enumerate(("mac", "chat", "phone")):
            with self.subTest(where):
                name = f"part-{where}"
                self.page(name, f"<p>{where}</p>")
                ts.topic_new(f"{name}: What it is", "proj")
                card = self.plans(f"Look at {SITE}/mockup-{name}.html.", f"8{n}-plan", name)
                self.look()
                self.assertEqual(self.decided(name), [])  # not before the yes
                if where == "mac":
                    self.yes(card)
                elif where == "chat":
                    self.as_guarded(A, lambda: self.yes(card))
                else:
                    self.later(1)
                    self.link.sync()
                    ident = road.changed(road.on(ts.book().record.events)["secret"], card["id"])
                    self.assertTrue(feed.press(self.on_there(), self.copies, ident, "answer", "Approved")[0])
                    self.link.sync()
                    ts.take_presses()
                self.look()
                plan, picture = self.row(name)["decided"]
                self.assertEqual((plan["kept"], plan["said"], picture["kept"], picture["there"]), (True, "Approved", True, True))
                self.assertIn(picture["file"], self.here())
                self.assertIn(picture["file"], self.on_server())
                self.page(name, "<p>Made anew</p>")
                self.look()
                self.assertEqual([d["file"] for d in self.row(name)["decided"]], ["", picture["file"]])
                for folder in (ts.KEPT, self.kp.PAGES):
                    with open(f"{folder}/{picture['file']}") as f:
                        self.assertEqual(f.read(), f"<p>{where}</p>")
                    self.assertEqual(os.stat(f"{folder}/{picture['file']}").st_mode & 0o777, 0o444)

    def test_9_with_the_server_away_the_yes_is_saved_and_the_picture_comes_later(self):
        card = self.plans()
        self.look()
        self.away = True
        self.yes(card)
        for _ in range(3):
            self.look()
        self.assertEqual((ts.all_cards()[card["id"]]["end"]["how"], self.decided(), len(self.asked)), ("answered", [("plan", True, "")], 3))
        self.away = False
        self.look()
        self.assertEqual((self.decided(), self.reports()), ([("plan", True, ""), ("picture", True, "")], []))
        n = len(self.asked)
        self.look()
        self.assertEqual(len(self.asked), n)

    def test_9_gone_too_big_or_changed_since_the_yes_is_said_once_and_not_tried_again(self):
        big = "x" * (self.kp.MOST + 1)
        for n, why in enumerate(("gone", "big", "changed")):
            with self.subTest(why):
                name = f"part-{why}"
                ts.topic_new(f"{name}: What it is", "proj")
                if why != "gone":
                    self.page(name, big if why == "big" else "<p>First</p>")
                self.yes(self.plans(f"{SITE}/mockup-{name}.html", f"8{n}-plan", name))
                if why == "changed":
                    self.later(1)
                    self.page(name, "<p>Second</p>")
                for _ in range(3):
                    self.look()
                self.assertEqual(self.decided(name), [("plan", True, ""), ("picture", False, why)])
                self.assertEqual((len([a for a in self.asked if name in a[1]]), len(self.reports())), (1, n + 1))
        self.assertEqual((self.here(), self.on_server()), ([], []))
        self.assertEqual(len([m for m in ts.waiting_reports() if "isn't kept" in m["text"]]), 3)

    def test_pressed_on_the_phone_long_before_the_mac_heard_of_it_a_page_changed_in_between_is_not_the_picture(self):
        card = self.plans()
        self.look()
        ident = road.changed(road.on(ts.book().record.events)["secret"], card["id"])
        self.assertTrue(feed.press(self.on_there(), self.copies, ident, "answer", "Approved")[0])
        self.later(600)
        self.page("shed", "<p>Blue</p>")
        self.later(600)
        self.link.sync()
        ts.take_presses()
        self.look()
        self.assertEqual(self.decided(), [("plan", True, ""), ("picture", False, "changed")])

    def test_only_an_address_on_the_server_counts_and_only_after_a_yes(self):
        self.plans("mockup-shed.html, https://other.invalid/mockup-shed.html, " + SITE + "/mockup-shed.html.bak and " + SITE + "/index.html")
        self.yes(next(c for c in ts.all_cards().values() if c.get("note") == "80-shed"))
        self.look()
        self.assertEqual((self.asked, self.decided()), ([], [("plan", True, "")]))
        self.yes(self.plans(note="81-other"), "Change: make it blue")
        self.look()
        self.assertEqual((self.asked, len(self.decided())), ([], 1))

    def test_a_yes_in_other_words_counts_once_plan_is_ticked_and_the_newest_of_a_note(self):
        self.yes(self.plans(), "yes, but with the door on the left")
        self.look()
        self.assertEqual(self.decided(), [])
        self.later(1)
        ts.topic_step("shed", "plan", "done")
        self.look()
        self.assertEqual(self.decided(), [("plan", True, ""), ("picture", True, "")])
        card = self.plans(f"Now {SITE}/mockup-shed.html is blue.")
        self.yes(card)
        self.look()
        self.assertEqual([d["id"] for d in self.row()["decided"] if d["kind"] == "plan"], [card["id"]])

    def test_a_yes_in_other_words_on_a_topic_closed_by_hand_counts_and_a_change_doesnt(self):
        self.yes(self.plans(), "Approved with version C")
        for n, words in enumerate(("Change: make it blue", "Not like this", "Don’t build it", "Stop, throw it away")):
            self.yes(self.plans(note=f"8{n + 1}-other"), words)
        self.assertEqual(self.decided(), [])
        self.later(1)
        ts.topic_done("shed")
        self.assertEqual(self.decided(), [("plan", True, "")])

    def test_a_quick_look_at_the_start_of_a_session_doesnt_wait_for_the_server(self):
        self.yes(self.plans())
        with mock.patch.object(ts, "keep_pictures", side_effect=AssertionError("asked")):
            ts.main(["look", "--quick"])


class Opens(Base):
    def test_10_the_text_and_the_picture_open_on_both_also_when_done(self):
        card = self.plans()
        self.yes(card)
        self.note_says("# Something else by now", "80-shed")
        self.later(1)
        ts.topic_done("shed")
        self.look()
        row = self.row()
        self.assertEqual((row["state"], row["decided"][1]["url"]), ("done", f"file://{ts.KEPT}/{row['decided'][1]['file']}"))
        self.assertTrue(ts.plan_of(card["id"]).startswith(f"Look at {SITE}/mockup-shed.html first."))
        self.assertRaises(ts.Gone, ts.plan_of, card["key"])  # by its key only an open one
        phone = self.the_topic("Shed")
        plan, picture = phone["decided"]
        self.assertEqual((plan["kept"], plan["said"], picture["kept"], picture["url"]), (True, "Approved", True, f"{SITE}/{row['decided'][1]['file']}"))
        self.assertNotEqual(plan["id"], card["id"])
        self.assertEqual(feed.plan(self.copies(), plan["id"]), ts.plan_of(card["id"]))
        os.remove(f"{ts.KEPT}/{picture['file']}")
        self.assertEqual(self.row()["decided"][1]["url"], picture["url"])  # gone here: the server's

    def test_10_a_private_plan_or_picture_never_reaches_the_server_or_the_phone(self):
        with mock.patch.object(ts, "private_caller", lambda: True):
            ts.topic_new("secret: Secret", "proj")
        self.page("cellar", "<p>Cellar</p>")
        self.yes(self.plans(f"{SITE}/mockup-shed.html cellarword", mac_only=True))
        self.yes(self.plans(f"{SITE}/mockup-cellar.html cellarword", "81-secret", "secret"))
        self.look()
        self.look()
        self.assertEqual((self.decided(), self.on_server(), len(self.here())), ([("plan", True, ""), ("picture", True, "")], [], 2))
        self.assertNotIn(("put",), self.asked)
        self.assertEqual(self.the_topic("Shed")["decided"], [])
        for word in ("cellarword", "kept-", "cellar"):
            self.assertNotIn(word, self.on_hermes())
        with mock.patch.object(ts, "HIDE", True):
            self.assertNotIn("cellar", json.dumps(ts.overview()))

    def test_10_a_page_that_names_a_private_note_is_kept_on_the_mac_only(self):
        self.page("cellar", "<p>See private/cellar.md</p>")
        self.yes(self.plans(f"{SITE}/mockup-cellar.html"))
        self.look()
        self.assertEqual((self.decided(), len(self.here()), self.on_server()), ([("plan", True, ""), ("picture", True, "")], 1, []))
        self.assertEqual([d["kind"] for d in self.the_topic("Shed")["decided"]], ["plan"])
        self.assertNotIn("kept-", self.on_hermes())
        self.later(1)
        self.assertIn("on this Mac only", ts.topic_picture("shed", f"{SITE}/mockup-cellar.html", "By hand"))
        self.assertEqual(self.on_server(), [])

    def test_10_a_plan_whose_session_turned_private_since_goes_from_the_phone_and_its_picture_stays_here(self):
        card = self.plans()
        turned = {**ts.labelled(), card["by"]: {**ts.labelled().get(card["by"], {}), "private": True}}
        self.yes(card)
        with stand_in(ts, "cmd_projects", "labelled", lambda: turned):
            self.look()
            self.assertEqual((self.decided(), len(self.here()), self.on_server()), ([("plan", True, ""), ("picture", True, "")], 1, []))
            self.assertEqual(self.the_topic("Shed")["decided"], [])
        self.page("bench", "<p>Bench</p>")  # and one that turns once the picture is there: neither is on the phone any more
        ts.topic_new("bench: What it is", "proj")
        self.yes(self.plans(f"{SITE}/mockup-bench.html", "82-bench", "bench"))
        self.look()
        ident = self.the_topic("Bench")["decided"][0]["id"]
        self.assertEqual((len(self.the_topic("Bench")["decided"]), bool(feed.plan(self.copies(), ident))), (2, True))
        with stand_in(ts, "cmd_projects", "labelled", lambda: turned):
            self.look()
            self.assertEqual((self.the_topic("Bench")["decided"], feed.plan(self.copies(), ident)), ([], None))

    def test_a_long_answer_is_there_whole(self):
        words = f"Approved. Questions: part 2, ask: {'which colour, and why? ' * 40}the end"
        self.yes(self.plans(), words)
        self.look()
        self.assertEqual([self.row()["decided"][0]["said"], self.the_topic("Shed")["decided"][0]["said"]], [words, words])

    def test_10_a_plan_from_before_the_phone_was_on_says_it_is_on_the_mac(self):
        self.yes(self.plans())
        self.switch(False)
        self.later(1)
        self.switch()
        self.look()
        self.assertEqual([d["kept"] for d in self.the_topic("Shed")["decided"]], [False, True])

    def test_a_plan_whose_card_kept_no_text_opens_its_note_as_it_is_now(self):
        card = self.plans()
        self.yes(card)
        with stand_in(ts, "cmd_cards", "all_cards", lambda was=ts.all_cards: {i: {k: v for k, v in c.items() if k != "plan"} for i, c in was().items()}):
            self.note_says("The note now", "80-shed")
            self.assertEqual((self.decided()[0], ts.plan_of(card["id"])), (("plan", False, ""), "The note now"))


class ByHand(Base):
    def test_11_a_file_here_and_a_page_there_are_kept_the_same_way(self):
        path = f"{self.root}/old.html"
        ts.write(path, "<p>Version 4</p>")
        self.assertIn("kept for shed", ts.topic_picture("shed", path, "Version 4"))
        self.later(1)
        ts.topic_picture("shed", f"{SITE}/mockup-shed.html", "The red one")
        self.look()
        self.assertEqual([(d["text"], d["kept"]) for d in self.row()["decided"]], [("Version 4", True), ("The red one", True)])
        self.assertEqual((self.here(), len(self.here())), (self.on_server(), 2))
        self.assertEqual(len(self.the_topic("Shed")["decided"]), 2)
        self.assertIn("Picture: Version 4", ts.topic_text("shed"))

    def test_it_refuses_and_then_keeps_nothing(self):
        self.away = True
        path = f"{self.root}/old.html"
        ts.write(path, "<p>Version 4</p>")
        os.makedirs(f"{ts.VAULT}/private")
        ts.write(f"{ts.VAULT}/private/x.html", "<p>Mine</p>")
        with mock.patch.object(ts.private_rules, "is_private", lambda p: "/private/x" in p):
            for where in (path, f"{self.root}/none.html", f"{ts.VAULT}/private/x.html", f"{SITE}/mockup-shed.html", f"{SITE}/index.html", "https://other.invalid/mockup-shed.html"):
                self.assertRaises(ts.Stop, ts.topic_picture, "shed", where, "It")
        self.assertRaises(ts.Stop, ts.topic_picture, "shed", path, " ")
        self.assertEqual((self.here(), self.on_server(), self.decided()), ([], [], []))

    def test_a_private_topics_file_stays_here(self):
        with mock.patch.object(ts, "private_caller", lambda: True):
            ts.topic_new("secret: Secret", "proj")
        ts.write(f"{self.root}/old.html", "<p>Mine</p>")
        self.assertIn("on this Mac only", ts.topic_picture("secret", f"{self.root}/old.html", "It"))
        self.assertEqual((self.asked, len(self.here())), ([], 1))


class OverSsh(Base):
    def test_take_and_put_go_over_the_real_command_line(self):
        root = f"{self.root}/box"
        os.makedirs(f"{root}/.hermes/scripts")
        os.makedirs(f"{root}/dashboard")
        with open(f"{ROOT}/hermes/keep-picture.py") as f:
            ts.write(f"{root}/.hermes/scripts/keep-picture.py", f.read().replace("/home/hermes", root))
        os.makedirs(f"{self.root}/bin")
        ts.write(f"{self.root}/bin/ssh", f'#!/bin/sh\nexec "{sys.executable}" "{ROOT}/tools/practice_hermes.py" ssh "{root}" "$@"\n')
        os.chmod(f"{self.root}/bin/ssh", 0o755)
        os.environ["PATH"] = f"{self.root}/bin:{os.environ['PATH']}"
        page = "<p>Größe “M”</p>" + "x" * 300000  # more than a pipe holds
        ts.write(f"{root}/dashboard/mockup-shed.html", page)
        ts.write(f"{self.root}/old.html", page + "old")
        with mock.patch.object(ts, "hermes", HERMES), mock.patch.object(ts, "SCRIPTS", "/home/hermes/.hermes/scripts"):
            got, _ = ts.cmd_kept.take_picture("mockup-shed.html", False, ts.time.time() + 60)
            self.assertEqual(ts.cmd_kept.take_picture("mockup-shed.html", False, 5), ({"why": "changed"}, False))
            self.assertIn("kept for", ts.topic_picture("shed", f"{self.root}/old.html", "The old one"))
        self.assertEqual((sorted(n for n in os.listdir(f"{root}/dashboard") if "kept" in n), len(self.here())), (self.here(), 2))
        with open(f"{ts.KEPT}/{got['file']}", encoding="utf-8") as f:
            self.assertEqual(f.read(), page)


class Older(Base):
    def test_a_topic_from_an_older_mac_has_nothing_to_open(self):
        self.carry()
        with mock.patch.object(topics, "decided", lambda t, cover: []):
            self.carry()
        self.assertEqual(self.the_topic("Shed").get("decided") or [], [])


if __name__ == "__main__":
    unittest.main()
