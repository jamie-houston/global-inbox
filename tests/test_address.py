"""One address for a card, a talk, a topic, a project and a decision. Made-up vault."""
import os
import unittest
from unittest import mock

import test_talks
from core import feed, road
from test_steps import ts

PAGE = "https://page.example:8444"


class Address(test_talks.Base):
    def setUp(self):
        super().setUp()
        page = mock.patch.object(ts, "PAGE", PAGE)
        page.start()
        self.addCleanup(page.stop)

    def switched_on(self):
        ts.book().record.write(road.line(True))
        return road.on(ts.book().record.refresh().events)["secret"]

    def topic(self):
        self.writes()
        self.answered()
        return next(iter(ts.topics_kept()[0].items()))

    def reads(self, url, shut=False):
        with mock.patch.object(ts, "HIDE", shut):
            return ts.read_link(url)

    def test_each_kind_has_the_same_form_and_is_read_back(self):
        secret = self.switched_on()
        first = self.asks("Which colour is it?")
        self.answered()
        url = ts.url_of("talk", first)
        self.assertEqual(url, f"{PAGE}/#talk/{road.changed(secret, first)}")
        self.assertIn("Which colour is it?", self.reads(url))
        self.assertEqual(ts.url_of("project", "proj"), f"{PAGE}/#project/proj")
        self.assertIn("proj", self.reads(ts.url_of("project", "proj")))
        name, t = self.topic()
        self.assertEqual(ts.url_of("topic", name), f"{PAGE}/#topic/{road.changed(secret, t['id'])}")
        self.assertIn(name, self.reads(ts.url_of("topic", name)).lower())

    def test_the_tab_is_told_where_a_link_leads(self):
        self.switched_on()
        first = self.asks()
        self.answered()
        got = ts.json.loads(ts.linked(ts.url_of("talk", first).split("#")[1]))
        self.assertEqual((got["kind"], got["state"], got["id"], got["key"]), ("talk", "open", first, "proj"))
        name, _ = self.topic()
        got = ts.json.loads(ts.linked(ts.url_of("topic", name).split("#")[1]))
        self.assertEqual((got["kind"], got["name"], got["key"]), ("topic", name, "proj"))

    def test_a_card_by_the_new_form_and_by_the_old(self):
        self.switched_on()
        ts.ask("proj", "Paint it red?", slug="paint")
        card = next(c for c in ts.all_cards().values() if c["key"] == "proj:paint")
        new = ts.url_of("card", "proj:paint")
        self.assertRegex(new, rf"^{PAGE}/#card/[0-9a-f]{{16}}$")
        for url in (new, f"{PAGE}/#proj:paint", "#proj:paint", "proj:paint"):
            self.assertIn("Paint it red?", self.reads(url), url)
        got = ts.json.loads(ts.linked(new.split("#")[1]))
        self.assertEqual((got["state"], got["key"]), ("open", card["key"]))

    def test_without_the_phone_a_link_still_leads_there(self):
        first = self.asks("Which colour is it?")
        self.answered()
        self.assertIn("Which colour is it?", self.reads(ts.url_of("talk", first)))

    def test_private_says_so_and_nothing_of_it(self):
        self.switched_on()
        first = self.asks("See private/lighthouse.md")
        ts.note_reply(first, "It is the keeper's zzhush.", private=True)
        said = self.reads(ts.url_of("talk", first), shut=True)
        self.assertIn("private", said)
        self.assertNotIn("zzhush", said)
        self.assertNotIn("lighthouse", said)

    def test_a_private_topic_has_no_name_for_a_session(self):
        self.switched_on()
        name, t = self.topic()
        at, kept = ts.url_of("topic", name).split("#")[1], ts.topics_kept()
        with mock.patch.object(ts, "topics_kept", lambda: ({name: {**t, "private": True}}, *kept[1:])):
            with mock.patch.object(ts, "HIDE", True):
                self.assertEqual(ts.json.loads(ts.linked(at)), {"kind": "topic", "state": "private"})
            self.assertEqual(ts.json.loads(ts.linked(at))["name"], name)  # Overview still opens it

    def test_gone_says_so(self):
        self.switched_on()
        for url in ("#talk/0123456789abcdef", "#topic/0123456789abcdef", "#card/0123456789abcdef", "#project/nothing", "#decision/proj/0123456789abcdef", "#nothing:at-all"):
            self.assertIn("nothing there", self.reads(url).lower(), url)

    def test_a_decision_by_its_words(self):
        os.makedirs(f"{ts.VAULT}/areas/proj", exist_ok=True)
        ts.decide("proj", "The lid is blue.", under="Colours", by="Jo", where="chat")
        url = ts.url_of("decision", "proj", "The lid is blue.")
        self.assertRegex(url, rf"^{PAGE}/#decision/proj/[0-9a-f]{{16}}$")
        self.assertIn("The lid is blue.", self.reads(url))


if __name__ == "__main__":
    unittest.main()
