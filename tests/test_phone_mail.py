"""Mail on the phone's page: what `gi page` reads from Hermes's dashboard for it, what a button sends there, and the number beside "Mail".
Made-up mail and a made-up dashboard on this machine."""
import contextlib
import http.server
import io
import json
import os
import shutil
import subprocess
import threading
import time
import unittest

from paths import ROOT
from adapters import mail_dashboard

NODE = os.environ.get("NODE") or shutil.which("node")  # a whole run names it (tools/one_run.py)
BUILD = f"""import {{ build }} from "{ROOT}/screens/task-list/mail-lib.js";
import {{ ITEMS }} from "{ROOT}/tests/mail_fixture.mjs";
const asleep = JSON.parse(process.argv[1] ?? "{{}}");
console.log(JSON.stringify({{ items: ITEMS, n: build(ITEMS).filter((c) => !c.items.every((i) => asleep[i.id] > Date.now())).length }}));"""


def mail(ident, group="followup", **more):
    return {"id": ident, "title": f"Subject {ident}", "summary": "", "why": "", "sender": ident, "addr": f"{ident}@example.com",
            "added": "2026-12-19T10:00:00", "sent": "2026-12-19T09:00:00+00:00", "rec": "archive", "level": "know", "type": "",
            "link": f"https://mail.google.com/mail/u/0/#all/{ident}", **more}


class Dashboard(http.server.BaseHTTPRequestHandler):
    sent, answer, items = [], (200, {"errors": [], "failed": [], "tasks": []}), []

    def reply(self, code, data):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        if self.path == "/api/review?kind=email":
            self.reply(200, {"groups": [{"group": "followup", "items": self.items}], "asleep": {"b": 9e15, "x": "soon"}, "archived_today": 3})
        elif self.path == "/api/review?kind=unsub":
            self.reply(200, {"groups": [{"group": "unsub", "items": [mail("shop.example")]}]})
        elif self.path == "/api/rules":
            self.reply(200, {"rules": [{"id": "0a1b2c", "addr": "a@example.com", "bucket": "archive", "added": "2026-12-01", "more": "not for a screen"}]})
        elif self.path in ("/api/rules?id=a", "/api/labels?ids=a"):
            self.reply(*self.answer)
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self):
        self.sent.append((self.command, self.path, self.headers["X-Dash"], json.loads(self.rfile.read(int(self.headers["Content-Length"] or 0)) or b"null")))
        self.reply(*self.answer)

    do_DELETE = do_POST

    def log_message(self, *_):
        pass


class Mail(unittest.TestCase):
    def setUp(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Dashboard)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.mail = mail_dashboard.Mail(f"http://127.0.0.1:{server.server_address[1]}")
        Dashboard.sent, Dashboard.answer, Dashboard.items = [], (200, {"errors": [], "failed": [], "tasks": []}), [mail("a"), mail("b")]

    def press(self, name="p1", **given):
        return self.mail.press({**given, "press": name})

    def test_only_named_fields_and_no_value_that_may_not_be_saved(self):
        secret = "sk-ant-" + "a1B2c3D4" * 6  # made up
        Dashboard.items = [mail("a", summary=f"key {secret}", body="the whole mail", link="http://made-up.example/", labels=["Bills"])]
        code, got = self.mail.read()
        self.assertEqual(code, 200)
        text = json.dumps(got)
        for words in (secret, "the whole mail", "not for a screen", "made-up.example"):
            self.assertNotIn(words, text)
        self.assertEqual((got["items"][0]["labels"], got["asleep"], got["archived_today"]), (["Bills"], {"b": 9e15}, 3))
        self.assertEqual(([i["id"] for i in got["leave"]], got["rules"][0]["id"]), (["shop.example"], "0a1b2c"))

    def test_the_number_is_the_lines_of_the_list_without_those_put_off(self):
        self.assertIsNone(self.mail.count())  # it looks beside, so no card waits for Hermes
        for _ in range(100):
            if self.mail.n is not None:
                break
            time.sleep(0.05)
        self.assertEqual(self.mail.count(), {"n": 1})  # b is put off

    @unittest.skipUnless(NODE, "no node")
    def test_the_lines_are_counted_as_the_mac_groups_them(self):
        for asleep in ({}, {"shop1": 9e15}, {"shop1": 9e15, "shop2": 9e15, "bank": 9e15, "form": 9e15}, {"dated:form": 9e15, "form": 9e15}):
            run = subprocess.run([NODE, "--input-type=module", "-e", BUILD, json.dumps(asleep)], capture_output=True, text=True, check=True)
            got = json.loads(run.stdout)
            items = [mail_dashboard.item(i, i["group"]) for i in got["items"]]
            self.assertEqual(mail_dashboard.lines(items, asleep), got["n"], asleep)

    def test_each_button_is_one_request_and_the_same_press_again_is_none(self):
        buttons = [({"do": "act", "ids": ["a"], "action": "drop"}, "POST", "/api/review", {"kind": "email", "ids": ["a"], "action": "drop"}),
                   ({"do": "correct", "ids": ["a"]}, "POST", "/api/review", {"kind": "email", "ids": ["a"], "action": "correct"}),
                   ({"do": "unsubscribe", "id": "a"}, "POST", "/api/review", {"kind": "email", "id": "a", "action": "unsub"}),
                   ({"do": "leave", "id": "shop.example", "action": "skip"}, "POST", "/api/review", {"kind": "unsub", "id": "shop.example", "action": "skip"}),
                   ({"do": "snooze", "ids": ["a"], "when": "day"}, "POST", "/api/mail/snooze", {"ids": ["a"], "when": "day"}),
                   ({"do": "forget", "id": "0a1b2c"}, "DELETE", "/api/rules/0a1b2c", None)]
        for n, (given, method, path, body) in enumerate(buttons):
            for _ in range(2):
                self.assertEqual(self.press(f"p{n}", **given)[0], 200, given)
            self.assertEqual(Dashboard.sent[n:], [(method, path, "1", body)], given)

    def test_no_words_of_the_mail_stay_after_a_press(self):
        Dashboard.answer = (200, {"titles": ["Subject Quokka"], "labels": ["Zanzibar"], "on": []})
        self.assertEqual(self.press("p1", do="titles", id="a")[1]["titles"], ["Subject Quokka"])
        self.assertEqual(self.press("p2", do="labels", ids=["a"])[1]["labels"], ["Zanzibar"])
        Dashboard.answer = (200, {"ok": True})
        self.assertEqual(self.press("p3", do="rule", id="a", action="trash", subject="Quokka")[0], 200)
        self.assertEqual(list(self.mail.done), ["p3"])
        self.assertNotRegex(repr(vars(self.mail)), "Quokka|Zanzibar")

    def test_what_is_no_button_sends_nothing(self):
        for given in ({"do": "act", "ids": ["a"], "action": "send"}, {"do": "act", "ids": [], "action": "trash"}, {"do": "act", "ids": ["../x"], "action": "trash"},
                      {"do": "forget", "id": "../jobs"}, {"do": "leave", "id": "a", "action": "trash"}, {"do": "snooze", "ids": ["a"], "when": "ever"}, {"do": "reply", "id": "a"}):
            self.assertEqual(self.press(**given)[0], 400, given)
        self.assertEqual(self.mail.press({"do": "check"})[0], 400)  # no name of its own
        self.assertEqual(Dashboard.sent, [])

    def test_what_failed_is_said_and_may_be_pressed_again(self):
        Dashboard.answer = (200, {"errors": ["no open item"], "failed": ["a"], "tasks": []})
        code, got = self.press(do="act", ids=["a"], action="archive")
        self.assertEqual((code, got["ok"], got["text"], got["failed"]), (502, False, "no open item", ["a"]))
        self.press(do="act", ids=["a"], action="archive")
        self.assertEqual(len(Dashboard.sent), 2)

    def test_a_server_that_is_away_is_said_without_any_of_the_mail(self):
        away = mail_dashboard.Mail("http://127.0.0.1:9")
        with contextlib.redirect_stdout(io.StringIO()) as log:
            self.assertEqual(away.read()[0], 502)
        self.assertEqual(log.getvalue(), "the mail wasn't read: URLError\n")
        self.assertEqual(away.press({"do": "check", "press": "p"})[1]["text"], mail_dashboard.DOWN)


if __name__ == "__main__":
    unittest.main()
