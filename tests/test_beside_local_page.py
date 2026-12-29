"""What the page on this Mac (`local_page` in the settings) may never change: what goes to a hub, who gets in to the phone's page, and that with a
hub nothing of it is there. These held before that page was made; what the phone's page sends is `test_beside_local_page.mjs`. Made-up words only."""
import email.message
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from paths import BIN, SETTINGS
import practice_lock
import test_phone_pictures
from core import hub, page

practice_lock.require()

ts = test_phone_pictures.ts
PORT = 8737


def listens():
    """Whoever holds that port of this Mac, or whoever gets it now. Only looks."""
    for kind, at in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(kind) as s:
            s.settimeout(1)
            if s.connect_ex((at, PORT)) == 0:
                return True
    return False


class WhatGoesToAHub(test_phone_pictures.Base):
    def sent_with(self, **more):
        """All that would go, after a look and a sync with these settings."""
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, GI_CONFIG=folder):
            with open(f"{folder}/settings.json", "w") as f:
                json.dump({**SETTINGS, "hub": "hub.invalid", **more}, f)
            self.carry()
            record = ts.book().record.refresh()
            return json.dumps([hub.as_sent(record, record.events), hub.pictures(record, record.events)]).encode()

    def test_the_same_byte_for_byte_with_and_without_a_page_on_this_mac(self):
        self.older(None)
        self.carry()
        ts.topic_describe("shed", "A dry place")
        self.carry()
        without = self.sent_with()
        self.assertIn(b"A dry place", without)
        self.assertEqual(self.sent_with(local_page=True), without)
        self.assertEqual(self.sent_with(), without)


class ThePhonesLock(unittest.TestCase):
    def test_a_key_of_the_page_on_this_mac_opens_nothing_there(self):
        lock = page.Lock("https://server.example:8444", ["192.0.2.7"])
        def asks(**headers):
            m = email.message.Message()
            for name, value in headers.items():
                m[name.replace("_", "-")] = value
            return lock.refuses(m, False), lock.refuses(m, True)
        key = {"X_Gi_Key": "k" * 43}
        for more in ({}, {"Host": f"localhost:{PORT}", "Origin": f"http://localhost:{PORT}", "Sec_Fetch_Site": "same-origin", "X_Gi_Page": "answer", "Content_Type": "application/json"}):
            self.assertEqual(asks(**key, **more), ("not from the phone",) * 2)
        through = {"X_Forwarded_For": "192.0.2.7", "X_Forwarded_Host": "server.example:8444", "X_Forwarded_Proto": "https"}
        self.assertEqual(asks(**key, **through), (None, "not sent by this page"))


class WithAServer(unittest.TestCase):
    def test_nothing_listens(self):
        was = listens()  # the owner of this Mac may have the page on
        for away in ({"hub": "hub.invalid"}, {"server": SETTINGS["server"]}, {"page": SETTINGS["page"]}, {"dashboard": SETTINGS["dashboard"]}, {"store": "todoist"}):
            with self.subTest(away), tempfile.TemporaryDirectory() as home:
                os.makedirs(f"{home}/.config/gi")
                with open(f"{home}/.config/gi/settings.json", "w") as f:
                    json.dump({"vault": "~/notes", "local_page": True, **away}, f)
                env = {"HOME": home, "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
                for words in (["local-page", "open"], ["local-page", "serve"]):
                    r = subprocess.run([sys.executable, f"{BIN}/task-session", *words], env=env, cwd=home, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
                    self.assertNotEqual(r.returncode, 0)
                self.assertFalse(os.path.exists(f"{home}/Library/LaunchAgents"))
                self.assertEqual(listens(), was)


if __name__ == "__main__":
    unittest.main()
