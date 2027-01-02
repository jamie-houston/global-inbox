"""The phone's page: `gi page` as installed on the practice Hermes. The test plays the private network's
proxy: it writes the headers that one writes (read in Tailscale 1.98.4's `ipn/ipnlocal/serve.go`). Only the real server can prove that the
real one does, and that Linux keeps `hermes` out of the socket's folder."""
import http.client
import gzip
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import paths
from paths import summary
import practice_lock
import test_gi_hub
import test_gi_store
from core import page as phone_page
from core import record, road

practice_lock.require()

PHONE, PHONE6, MAC, SERVER = "192.0.2.7", "2001:db8::7", "192.0.2.8", "192.0.2.9"  # addresses made for examples
NAME = "server.example:8444"
ADDRESS = f"https://{NAME}"
EVIL = '<img src=x onerror="fetch(1)"></p><script>alert(1)</script> & "quotes"'


class Over(http.client.HTTPConnection):
    """HTTP over the socket file, as the proxy does it. A short path: macOS allows 104 characters."""

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(15)
        self.sock.connect("page.sock")


class Page(unittest.TestCase):
    for name in ("write", "git", "agent", "call", "gi", "json", "add", "worker", "end_workers", "until", "task"):
        locals()[name] = getattr(test_gi_hub.Hub, name)
    for name in ("todoist", "put", "there", "ssh", "set", "on_hermes", "lines", "mac", "answers", "ask", "settle"):
        locals()[name] = getattr(test_gi_hub.Hub, name)

    def setUp(self):
        test_gi_store.Store.setUp(self)
        test_gi_hub.hermes_gi(self.root)
        self.agent(test_gi_hub.ASKS)
        self.kept = f"{self.root}/.local/state/gi"
        self.folder = f"{self.home}/run"
        os.mkdir(self.folder, 0o700)
        os.chdir(self.folder)
        self.addCleanup(os.chdir, paths.ROOT)
        self.settings()
        self.on = None
        self.addCleanup(self.off)

    def settings(self, **other):
        with open(f"{self.root}/.config/gi/page.json", "w") as f:
            json.dump({"address": ADDRESS, "phones": [PHONE, PHONE6], "dashboard": 18095, **other}, f)

    def start(self):
        env = {k: v for k, v in self.env.items() if not k.startswith("GI_")}
        self.said = open(f"{self.home}/page.out", "w+")
        self.addCleanup(self.said.close)
        self.on = subprocess.Popen([f"{self.root}/.local/bin/gi", "page", "--socket", "page.sock"], cwd=self.folder, env=env, stdout=self.said, stderr=self.said)
        self.until(self.answers_at_all)

    def answers_at_all(self):
        self.assertIsNone(self.on.poll(), open(f"{self.home}/page.out").read())
        try:
            return self.send("GET", "/", {})[0]
        except OSError:
            return None

    def off(self):
        if self.on and self.on.poll() is None:
            self.on.terminate()
            self.on.wait()

    def send(self, method, path, headers, body=None):
        """(code, headers, text). `headers`: name -> value, a list to send it more than once, None to leave it out."""
        c = Over("localhost")
        c.putrequest(method, path)
        for name, value in headers.items():
            for v in value if isinstance(value, list) else [] if value is None else [value]:
                c.putheader(name, v)
        if body is not None and "Content-Length" not in headers:
            c.putheader("Content-Length", str(len(body)))
        c.endheaders(body)
        r = c.getresponse()
        out = r.status, r.headers, r.read().decode()
        c.close()
        return out

    def test_while_it_is_on_it_writes_the_list_for_the_push(self):
        self.start()
        path = f"{self.root}/gi-waits.json"  # `waits` in its settings, rewritten for the practice server
        self.until(lambda: os.path.exists(path))
        with open(path) as f:
            self.assertEqual(json.load(f), {"url": ADDRESS, "cards": [], "touched": None})

    def by_proxy(self, came=PHONE, **more):
        return {"X-Forwarded-For": came, "X-Forwarded-Host": NAME, "X-Forwarded-Proto": "https", **more}

    def by_page(self, **more):
        return {**self.by_proxy(), "Origin": ADDRESS, "Content-Type": "application/json", "X-Gi-Page": "answer", **more}

    def waiting(self, came=PHONE):
        code, _, text = self.send("GET", "/waiting", self.by_proxy(came))
        self.assertEqual(code, 200, text)
        return json.loads(text)

    def test_the_list_is_sent_packed_and_not_again_while_it_is_the_same(self):
        self.start()
        code, headers, _ = self.send("GET", "/waiting", self.by_proxy())
        tag = headers["X-Gi-Tag"]

        def the_same():  # with no dashboard here, the reading of the tasks ends once, and that is a change
            nonlocal tag
            code, headers, text = self.send("GET", "/waiting", self.by_proxy(**{"X-Gi-Have": tag}))
            had, tag = tag, headers["X-Gi-Tag"]
            return (code, text, tag) == (204, "", had)

        self.until(the_same)
        c = Over("localhost")
        c.request("GET", "/page.js", headers=self.by_proxy(**{"Accept-Encoding": "gzip, br"}))
        r = c.getresponse()
        self.assertEqual(r.headers["Content-Encoding"], "gzip")
        with open(f"{paths.ROOT}/core/page.js", "rb") as f:
            self.assertEqual(gzip.decompress(r.read()), f.read())
        c.close()
        self.assertEqual(self.send("GET", "/waiting", self.by_proxy(MAC, **{"X-Gi-Have": tag}))[0], 403)  # the lock comes first

    def answer(self, card, words, **headers):
        code, _, text = self.send("POST", "/answer", self.by_page(**headers), json.dumps({"id": card, "words": words}).encode())
        return code, text

    def forwards(self):
        return self.lines(f"{self.kept}/record.jsonl")

    def test_a_question_answered_on_the_phone_and_the_worker_goes_on_with_it_as_the_persons_own(self):
        self.start()
        self.add("one")
        w = self.worker()
        card = self.until(lambda: next(iter(self.waiting()["cards"]), None))
        self.assertEqual((card["text"], card["choices"], card["from"], card["project"], card["machine"]), ("Which one?", ["yes", "no"], "pretend", "made-up", "mac"))
        self.assertEqual(self.answer(card["id"], "yes")[0], 200)
        self.assertEqual(self.waiting()["cards"], [])
        code, text = self.answer(card["id"], "no")
        self.assertEqual(code, 409)
        self.assertIn("already answered here: yes", text)
        self.until(lambda: self.task()["ended"] == "done", 25)
        a, = self.answers()
        self.assertEqual((a["text"], a["relayed"], a["via"], a["from"]), ("yes", False, "hermes, phone", {"name": "jordy", "kind": "person"}))
        self.assertNotIn("not an approval", open(f"{self.home}/state/runs/t1-2/job/task.md").read())
        w.wait(20)
        self.gi("sync")
        done, = self.waiting(PHONE6)["cards"]  # the phone's other address
        self.assertEqual((done["kind"], done["choices"], done["proof"]), ("finished", ["close"], "Tests passed. 0 file(s) changed."))
        self.assertEqual(self.answer(done["id"], "close")[0], 200)
        self.assertEqual(self.waiting()["machines"][0]["saved"], 1)
        self.gi("sync")
        self.gi("sync")
        self.assertEqual(self.json("queue"), [])
        self.assertEqual(self.waiting()["machines"][0]["saved"], 0)

    def test_an_account_number_typed_on_the_phone_isnt_saved(self):
        """An earlier part."""
        self.ask()
        self.gi("sync")
        self.start()
        card, number = self.waiting()["cards"][0]["id"], "80417" + "26395"
        code, text = self.answer(card, f"Yes, from account {number}")
        self.assertEqual(code, 409)
        self.assertIn("Not saved. Line 1 looks like an account number. Write the last four digits, or say where it is kept.", text)
        self.assertFalse(os.path.exists(f"{self.kept}/record.jsonl"))  # nothing was written there at all
        with open(f"{self.kept}/refused.jsonl") as f:
            self.assertNotIn(number, text + self.said_so_far() + f.read())
        self.assertEqual(self.answer(card, "yes")[0], 200)

    def said_so_far(self):
        with open(f"{self.home}/page.out") as f:
            return f.read()

    def test_nothing_gets_in_that_isnt_the_phone_on_this_page(self):
        self.ask()
        self.gi("sync")
        self.start()
        card = self.waiting()["cards"][0]["id"]
        looks = {
            "no address": {"X-Forwarded-For": None}, "an empty one": {"X-Forwarded-For": ""}, "the Mac": {"X-Forwarded-For": MAC},
            "the server itself": {"X-Forwarded-For": SERVER}, "two of them": {"X-Forwarded-For": f"{PHONE}, {MAC}"},
            "two headers": {"X-Forwarded-For": [PHONE, MAC]}, "the phone twice": {"X-Forwarded-For": [PHONE, PHONE]}, "nonsense": {"X-Forwarded-For": f"{PHONE}x"},
            "the Mac with the phone's name": {"X-Forwarded-For": MAC, "Tailscale-User-Login": "jordy", "X-Real-Ip": PHONE, "Forwarded": f"for={PHONE}"},
            "another name": {"X-Forwarded-Host": "evil.example:8444"}, "the dashboard's port": {"X-Forwarded-Host": "server.example:8443"},
            "no port": {"X-Forwarded-Host": "server.example"}, "no name": {"X-Forwarded-Host": None}, "not https": {"X-Forwarded-Proto": "http"},
        }
        answers = {
            "the dashboard's page": {"Origin": "https://server.example:8443"}, "no origin": {"Origin": None}, "a hidden one": {"Origin": "null"},
            "two origins": {"Origin": [ADDRESS, ADDRESS]}, "one like it": {"Origin": f"{ADDRESS}.evil.example"}, "in capitals": {"Origin": ADDRESS.upper()},
            "without our header": {"X-Gi-Page": None}, "with a wrong one": {"X-Gi-Page": "1"}, "a plain form": {"Content-Type": "text/plain"},
            "a web form": {"Content-Type": "application/x-www-form-urlencoded"},
        }
        for what, headers in looks.items():
            with self.subTest(what):
                for path in ("/", "/waiting", "/mail", "/plan.js", "/view.js", "/page.views.js", "/page.js", "/nowhere"):
                    code, _, text = self.send("GET", path, {**self.by_proxy(), **headers})
                    more = "On the Mac: Cmd-click the link in Herdr, and it opens in Overview.\n" if path == "/" else ""  # A card's link, in a browser
                    self.assertEqual((code, text), (403, "This page is for one phone only.\n" + more))
        for what, headers in {**looks, **answers}.items():
            with self.subTest(what):
                self.assertEqual(self.answer(card, "yes", **headers)[0], 403)
        with self.subTest("a program that knows nothing"):
            self.assertEqual(self.send("POST", "/answer", {}, b"{}")[0], 403)
        self.assertEqual(self.forwards(), [])
        self.assertEqual(len(self.waiting()["cards"]), 1)
        self.said.flush()
        with open(f"{self.home}/page.out") as f:
            out = f.read()
        self.assertIn("refused: not from the phone", out)
        for words in (PHONE, MAC, "Which", "yes"):
            self.assertNotIn(words, out)

    def test_opening_changes_nothing_and_no_other_page_may_ask(self):
        self.ask()
        self.gi("sync")
        self.start()
        card = self.waiting()["cards"][0]["id"]
        for path in ("/answer", f"/answer?id={card}&words=yes", f"/?id={card}&words=yes", "/../gi", "//evil.example/", "/page.py", "/%2e%2e/record.py"):
            self.assertEqual(self.send("GET", path, self.by_page())[0], 404, path)
        for method in ("OPTIONS", "PUT", "DELETE", "HEAD", "PATCH"):
            code, headers, _ = self.send(method, "/answer", self.by_page())
            self.assertEqual(code, 501)
            self.assertFalse([h for h in headers if h.lower().startswith("access-control")])
        self.assertEqual(self.forwards(), [])
        for path in ("/", "/waiting", "/plan.js", "/view.js", "/page.views.js", "/page.js"):
            _, headers, _ = self.send("GET", path, self.by_proxy())
            self.assertFalse([h for h in headers if h.lower().startswith(("access-control", "set-cookie"))])
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
            self.assertNotIn("unsafe", headers["Content-Security-Policy"])
            self.assertEqual((headers["X-Frame-Options"], headers["X-Content-Type-Options"], headers["Cache-Control"]), ("DENY", "nosniff", "no-store"))

    def test_agents_words_are_data_and_the_page_has_no_way_to_make_them_more(self):
        self.agent(f'job("ask", {EVIL!r}, "--choice", {EVIL!r}, "--choice", "b")')
        self.ask(EVIL)
        self.gi("sync")
        self.start()
        code, headers, _ = self.send("GET", "/waiting", self.by_proxy())
        self.assertIn("application/json", headers["Content-Type"])
        card, = self.waiting()["cards"]
        self.assertEqual((card["text"], card["title"], card["choices"][0]), (EVIL, EVIL, EVIL))
        got = self.waiting()
        self.assertIn(card["id"], [i for line in got["lines"] for i in line["ids"]])  # the first level's lines, from the server
        self.assertEqual([state for state, _ in got["states"]][-3:], ["tasks", "nothing", "done"])
        for name in ("page.html", "plan.js", "view.js", "page.views.js", "page.mail.js", "page.mail-lib.js", "mail-lib.js", "page.js", "page.css"):
            with open(f"{paths.ROOT}/core/{name}") as f:
                text = f.read()
            self.assertNotRegex(text, r"innerHTML|outerHTML|insertAdjacent|document\.write|eval\(|new Function|srcdoc|DOMParser", name)
            self.assertEqual(re.findall(r"https?://(?!www\.w3\.org/2000/svg|mail\.google\.com/)", text), [], name)  # nothing from outside
            self.assertNotRegex(text, r"<script(?! src=\"/(delta|plan|view|page\.views|page\.mail|page)\.js\"| type=\"module\" src=\"/page\.mail-lib\.js\")| on\w+=\"|<style|style=", name)
        self.assertIn("planRules", self.send("GET", "/plan.js", self.by_proxy())[2])
        self.assertIn("<title>Marvin</title>", self.send("GET", "/", self.by_proxy())[2])  # the tab and the bookmark; the button stays "Needs you"

    def test_what_isnt_an_answer_or_is_too_long(self):
        self.ask()
        self.gi("sync")
        self.start()
        card = self.waiting()["cards"][0]["id"]
        for body, code in ((b"", 400), (b"{", 400), (b"[]", 400), (b'"x"', 400), (b'{"id": 1, "words": "yes"}', 400), (b'{"id": "x"}', 400), (b"\xff\xfe", 400),
                           (b"[" * 20000, 400), (json.dumps({"id": card, "words": "x" * 4001}).encode(), 413), (b"x" * 30001, 413)):
            self.assertEqual(self.send("POST", "/answer", self.by_page(), body)[0], code, body[:40])
        self.assertEqual(self.send("POST", "/elsewhere", self.by_page(), json.dumps({"id": card, "words": "yes"}).encode())[0], 400)
        for length in ("-1", "x", "1e3", "9" * 30, None):
            self.assertEqual(self.send("POST", "/answer", self.by_page(**{"Content-Length": length}), None)[0], 400, length)
        for card_id, words in ((card, "   "), (card, "\x00\x07"), ("nothing", "yes"), ("", "yes")):
            code, text = self.answer(card_id, words)
            self.assertEqual(code, 409)
            self.assertIn("Not saved", text)
        self.assertEqual(self.forwards(), [])
        self.assertEqual(self.answer(card, "x" * 4000)[0], 200)
        self.assertEqual(len(self.forwards()[0]["text"]), 4000)

    def test_a_private_task_shows_that_it_is_there_and_no_more(self):
        self.set(store=True)
        self.put("1", "Secret title", ["agent", "made-up", "gmail"], description="Secret words")
        self.agent('job("ask", "Secret question?", "--choice", "Secret a", "--choice", "b")')
        w = self.worker()
        self.until(lambda: self.json("questions"))
        w.kill()
        w.wait()
        self.gi("sync")
        self.start()
        card, = self.waiting()["cards"]
        self.assertEqual(card, {"id": card["id"], "private": True, "machine": "mac"})
        code, text = self.answer(card["id"], "b")
        self.assertEqual(code, 409)
        self.assertIn("Answer it there", text)
        self.assertEqual(self.forwards(), [])

    def test_a_due_task_an_agent_asks_about_counts_once(self):
        """As the Mac's screen has it: the open question stands for its task. A subtask counts all the same."""
        self.set(store=True)
        self.put("1", "Plain title", ["agent", "made-up", "via-claude"])
        self.put("2", "Secret title", ["agent", "made-up", "gmail"], description="Secret words")  # its card says only that it is there
        self.put("3", "A step", ["agent", "made-up", "via-claude"])
        self.agent('job("ask", "Which?", "--yesno")')
        w = self.worker()
        self.until(lambda: len(self.json("questions")) == 3)
        w.kill()
        w.wait()
        self.gi("sync")
        self.dashboard()
        due = lambda i, **more: {"id": i, "title": f"Task {i}", "area": "home", "under": None, "due": "2030-01-01", **more}
        self.became["board"] = {"today": "2030-01-01", "notes": {}, "columns": {"todo": [due("t1"), due("t2"), due("t3", step=True), due("t4")]}}
        self.start()
        got = self.until(lambda: next((w for w in [self.waiting()] if w["tasks"]["at"]), None))
        self.assertEqual([t["id"] for t in got["tasks"]["list"] if t["needs"]], ["t3", "t4"])
        self.assertEqual(len(got["cards"]), 3)
        self.assertEqual(sum(line["needs"] for line in got["lines"]), 5)  # three questions, the step and the task nobody asks about
        for card in got["cards"]:
            self.assertNotIn("ref", card)

    def test_the_first_answer_counts_and_the_phone_hears_so(self):
        self.ask()
        self.gi("sync")
        self.start()
        card = self.waiting()["cards"][0]["id"]
        self.gi("answer", "1", "no")
        self.gi("sync")
        self.assertEqual(self.waiting()["cards"], [])
        code, text = self.answer(card, "yes")
        self.assertEqual(code, 409)
        self.assertIn("already answered: no", text)

    def test_several_at_once_and_one_that_stops_halfway(self):
        self.ask()
        self.gi("sync")
        self.start()
        card = self.waiting()["cards"][0]["id"]
        slow = Over("localhost")
        slow.connect()
        slow.sock.sendall(b"POST /answer HTTP/1.1\r\nContent-Le")
        with ThreadPoolExecutor(6) as pool:
            codes = sorted(code for code, _ in pool.map(lambda n: self.answer(card, f"w{n}"), range(6)))
        slow.close()
        self.assertEqual(codes, [200] + [409] * 5)
        self.assertEqual(len(self.forwards()), 1)

    def test_many_arriving_at_the_same_moment_all_wait_their_turn(self):
        """Nobody is taken in yet, so every one of them is in the waiting line."""
        with phone_page.Server("line.sock", None) as server:
            callers = []
            for _ in range(30):
                callers.append(socket.socket(socket.AF_UNIX))
                self.addCleanup(callers[-1].close)
                callers[-1].settimeout(5)
                callers[-1].connect("line.sock")
            self.assertEqual(len(callers), 30)

    def dashboard(self, *replies):
        """A stand-in for the dashboard's `/api/capture`, and the page told where it is. Each request takes the next of `replies`, the last for good:
        a code, or "silent" for one that never says anything. Returns what it got. It numbers what it takes 9101, 9102…; what it says became of one is
        in `self.became`, and `self.asked` has the paths it was asked."""
        got, left, done = [], list(replies) or [200], threading.Event()
        became, asked = self.became, self.asked = getattr(self, "became", {}), []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                asked.append(self.path)
                key = "board" if self.path == "/api/board" else self.path.partition("id=")[2]
                data = json.dumps(became.get(key, {"sorted": False, "text": ""})).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                got.append((self.path, self.headers["X-Dash"], self.headers["Content-Type"], json.loads(body)))
                reply = left.pop(0) if len(left) > 1 else left[0]
                if reply == "silent":
                    return done.wait(30)
                time.sleep(0.2)  # long enough for a second press to arrive meanwhile
                data = json.dumps({"id": str(9100 + len(got)), "said": "Done there."} if reply == 200 else {"error": "Todoist: SECRET"}).encode()
                self.send_response(reply)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(done.set)
        self.settings(dashboard=server.server_port)
        return got

    def task_add(self, words, press="p1", **headers):
        code, _, text = self.send("POST", "/add", {**self.by_page(), **headers}, json.dumps({"words": words, "id": press}).encode())
        return code, json.loads(text) if text.startswith("{") else text

    def test_the_tasks_reach_the_page_and_no_file(self):
        """What the dashboard says is shown to the phone, and kept in memory only."""
        self.dashboard()
        self.became["board"] = {"today": "2030-01-01", "notes": {}, "columns": {"todo": [{"id": "t9105", "title": "Paint the Quokka shed", "area": "home", "under": None,
                                "description": "Zanzibar"}]}}
        self.start()
        got = self.until(lambda: next((w["tasks"] for w in [self.waiting()] if w["tasks"]["at"]), None))
        self.assertEqual([t["title"] for t in got["list"]], ["Paint the Quokka shed"])
        self.assertNotIn("Zanzibar", json.dumps(got))
        self.until(lambda: "/api/review?kind=email" in self.asked or None)  # the number beside "Mail"
        self.assertEqual(sorted(self.asked), ["/api/board", "/api/jobs", "/api/review?kind=email"])
        for folder, _, names in os.walk(self.root):
            for name in names:
                if os.path.isfile(f"{folder}/{name}"):
                    with open(f"{folder}/{name}", "rb") as f:
                        self.assertNotIn(b"Quokka", f.read(), name)
        self.assertNotIn("Quokka", self.said_so_far())

    def test_another_device_gets_no_task(self):
        self.dashboard()
        self.start()
        code, _, text = self.send("GET", "/waiting", self.by_proxy(MAC))
        self.assertEqual(code, 403, text)
        self.assertNotIn("tasks", text)

    def test_a_button_on_a_task_is_the_phones_on_this_page_and_a_listed_word_on_a_listed_id(self):
        """The lock is /answer's; then the fixed list of words and the ids of the last list."""
        got = self.dashboard()
        self.became["board"] = {"today": "2030-01-01", "notes": {}, "columns": {"todo": [{"id": "t9105", "title": "Paint", "area": "home", "under": None}]}}
        self.start()
        self.until(lambda: self.waiting()["tasks"]["at"])

        def button(body, **headers):
            code, _, text = self.send("POST", "/task", {**self.by_page(), **headers}, body if isinstance(body, bytes) else json.dumps(body).encode())
            return code, text

        good = {"id": "t9105", "do": "doing", "value": "", "press": "p1"}
        for what, headers in {
                "another device": {"X-Forwarded-For": MAC}, "no device": {"X-Forwarded-For": None}, "two": {"X-Forwarded-For": [PHONE, MAC]},
                "another address": {"X-Forwarded-Host": "evil.example:8444"}, "not https": {"X-Forwarded-Proto": "http"},
                "another page": {"Origin": "https://server.example:8443"}, "no origin": {"Origin": None}, "without our header": {"X-Gi-Page": None},
                "a plain form": {"Content-Type": "text/plain"}}.items():
            with self.subTest(what):
                self.assertEqual(button(good, **headers)[0], 403)
        for body in (b"{", b"[]", b"null", b'"done"', {}, {**good, "id": ["t9105"]}, {**good, "value": 1}, {**good, "value": None}, {**good, "do": {}},
                     {**good, "press": ""}, {**good, "press": "p" * 81}, {k: v for k, v in good.items() if k != "value"}):
            self.assertEqual(button(body)[0], 400, body)
        self.assertEqual(button(b"x" * 30001)[0], 413)  # one more than is read, as above: a longer one can break off before the reply
        for more in ({"id": "t9999"}, {"id": "9105"}, {"do": "delete"}, {"do": "off"}, {"do": "do-it"}, {"value": "x"}, {"do": "snooze", "value": "year"}):
            self.assertEqual(button({**good, **more})[0], 409, more)
        self.assertEqual(self.send("GET", "/task", self.by_proxy())[0], 404)
        self.assertEqual(got, [])
        self.assertEqual(button({**good, "path": "/api/tasks/done", "id2": "t1"}), (200, '{"ok": true, "text": "Done."}'))
        self.assertEqual(got, [("/api/tasks/move", "1", "application/json", {"id": "t9105", "to": "doing"})])

    def test_a_press_on_a_topic_is_the_phones_on_this_page_and_only_a_listed_one_is_written(self):
        """What fits which topic is `test_phone_press`'s."""
        self.start()
        record.Record(f"{self.home}/state", "mac").write(road.line(True), {"ev": "view", "of": "t1", "at": time.time(), "what": {"kind": "topic", "project": "paint", "title": "Hall", "private": False, "state": "idea",
                          "order": 0, "place": 0, "line": "", "since": None, "steps": [], "cards": [], "sessions": [], "do": ["say", "done"]}})
        self.gi("sync")
        ident = next(t["id"] for p in self.waiting()["projects"] for t in p["topics"])
        body = {"id": ident, "do": "say", "words": "Which colour?", "press": "0" * 23 + "1"}
        send = lambda body, **headers: self.send("POST", "/topic", self.by_page(**headers), body if isinstance(body, bytes) else json.dumps(body).encode())[0]
        for headers in ({"X-Gi-Page": None}, {"Origin": "https://evil.example"}, {"X-Forwarded-For": MAC}, {"Content-Type": "text/plain"}):
            self.assertEqual(send(body, **headers), 403, headers)
        for odd in (b"{", b"[]", {**body, "press": 5}, {**body, "words": None}, {k: v for k, v in body.items() if k != "do"}, {**body, "id": ""}):
            self.assertEqual(send(odd), 400, odd)
        for odd in ({**body, "do": "start"}, {**body, "do": "run"}, {**body, "id": "x"}, {**body, "press": "a"}, {**body, "words": "pin: 884422"}):
            self.assertEqual(send(odd), 409, odd)
        self.assertEqual(send({**body, "words": "x" * 4001}), 413)
        self.assertEqual(self.send("GET", "/topic", self.by_page())[0], 404)
        self.assertEqual(self.forwards(), [])
        self.assertEqual([send(body), send(body)], [200, 200])
        self.assertEqual([(e["id"], e["card"], e["do"], e["text"]) for e in self.forwards()], [(body["press"], ident, "say", "Which colour?")])

    def test_settings_has_how_many_sources_the_mac_has_and_never_their_names(self):
        """And the release notes. What the Mac sent that is no number isn't passed on."""
        kept = json.loads(open(f"{self.home}/config/settings.json").read())
        self.write("config/settings.json", json.dumps({**kept, "sources": {"made-up-secret": {"run": "sources/github"}}}))
        self.start()
        self.gi("sync")
        about = self.waiting()["about"]
        self.assertEqual(about["macs"], [{"machine": "mac", "version": None, "sources": 1}])
        self.assertTrue(about["news"][0]["title"])
        self.assertNotIn("made-up-secret", json.dumps(self.waiting()))
        at = f"{self.kept}/from/mac/heard.json"
        heard = json.loads(open(at).read())
        with open(at, "w") as f:
            json.dump({**heard, "computer": {"version": "/made/up", "sources": "an address", "token": "t"}}, f)
        self.assertEqual(self.waiting()["about"]["macs"], [{"machine": "mac", "version": None, "sources": 0}])
        with open(at, "w") as f:
            json.dump({k: v for k, v in heard.items() if k != "computer"}, f)  # an older `gi` on the Mac
        self.assertEqual(self.waiting()["about"]["macs"], [])

    def test_a_button_on_a_job_is_the_phones_on_this_page_and_one_the_job_has(self):
        """The lock is /answer's; then only a button the last list gave that job; one press sent twice is done once."""
        got = self.dashboard()
        self.became[""] = {"at": 1, "jobs": [{"id": "sorting", "name": "Sorting", "status": "ok", "press": ["run"]}]}  # "": what `/api/jobs` is asked by
        self.start()
        self.until(lambda: self.waiting()["jobs"]["server"]["list"])
        good = {"id": "sorting", "do": "run", "press": "p1"}

        def button(body, **headers):
            code, _, text = self.send("POST", "/job", {**self.by_page(), **headers}, body if isinstance(body, bytes) else json.dumps(body).encode())
            return code, text

        for headers in ({"X-Gi-Page": None}, {"Origin": "https://evil.example"}, {"X-Forwarded-For": MAC}, {"Content-Type": "text/plain"}):
            self.assertEqual(button(good, **headers)[0], 403, headers)
        for body in (b"{", b"[]", {**good, "id": ["sorting"]}, {**good, "press": ""}, {k: v for k, v in good.items() if k != "do"}):
            self.assertEqual(button(body)[0], 400, body)
        for more in ({"id": "other"}, {"do": "pause"}, {"do": "resume"}, {"do": "delete"}):
            self.assertEqual(button({**good, **more})[0], 409, more)
        self.assertEqual(self.send("GET", "/job", self.by_proxy())[0], 404)
        self.assertEqual(got, [])
        self.assertEqual([button(good), button(good)], [(200, '{"ok": true, "text": "Done there."}')] * 2)
        self.assertEqual(got, [("/api/jobs", "1", "application/json", {"name": "sorting", "do": "run"})])

    def test_words_typed_for_a_task_go_to_the_capture_road_and_nothing_else_does(self):
        """One address, one path, one field."""
        got = self.dashboard()
        self.start()
        code, _, text = self.send("POST", "/add", self.by_page(), json.dumps({"words": "  Buy a hose\nfor the shed ", "id": "p1", "area": "work", "path": "/api/tasks/done"}).encode())
        self.assertEqual((code, json.loads(text)), (200, {"ok": True, "text": "Sent. The reply comes here in a few minutes."}))
        self.assertEqual(got, [("/api/capture", "1", "application/json", {"text": "Buy a hose for the shed", "from": "page"})])
        self.assertNotIn("hose", self.said_so_far())

    def test_add_as_a_task_is_never_read_as_a_question_and_takes_no_other_field(self):
        got = self.dashboard()
        self.start()
        body = {"words": "Is the hose dry?", "id": "p1", "as": "task", "from": "desk", "path": "/api/jobs", "do": "start", "project": "work"}
        self.assertEqual(self.send("POST", "/add", self.by_page(), json.dumps(body).encode())[0], 200)
        self.assertEqual(self.send("POST", "/add", self.by_page(), json.dumps({"words": "And the tap?", "id": "p2", "as": "ask"}).encode())[0], 200)
        self.assertEqual([(path, sent) for path, _, _, sent in got], [("/api/capture", {"text": "Is the hose dry?", "from": "dashboard"}), ("/api/capture", {"text": "And the tap?", "from": "page"})])

    def test_one_press_sent_twice_makes_one_task(self):
        got = self.dashboard()
        self.start()
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual([code for code, _ in pool.map(lambda _: self.task_add("Buy a hose"), range(2))], [200, 200])
        self.assertEqual(self.task_add("Buy a hose")[0], 200)
        self.assertEqual(len(got), 1)
        self.assertEqual(self.task_add("Buy a hose", "p2")[0], 200)  # typed again another time: another task
        self.assertEqual(len(got), 2)

    def test_a_task_that_isnt_saved_says_so_and_can_be_sent_again(self):
        got = self.dashboard(400, 502, 200)
        self.start()
        self.assertEqual(self.task_add("Buy a hose"), (502, {"ok": False, "text": "Not sent. Hermes didn't take it."}))
        self.assertEqual(self.task_add("Buy a hose"), (504, {"ok": False, "text": "No answer from Todoist, so it may have been sent."}))
        self.assertEqual(self.task_add("Buy a hose")[0], 200)
        self.assertEqual(len(got), 3)
        self.assertNotIn("SECRET", self.said_so_far())

    def test_a_dashboard_that_is_down_or_silent(self):
        self.settings(dashboard=1)  # nothing listens there
        self.start()
        self.assertEqual(self.task_add("Buy a hose"), (502, {"ok": False, "text": "Not sent. Hermes's dashboard is down."}))
        self.off()
        self.dashboard("silent")
        self.start()
        self.assertEqual(self.task_add("Buy a hose"), (504, {"ok": False, "text": "No answer from Hermes, so it may have been sent."}))

    def test_a_task_is_added_by_the_phone_on_this_page_and_no_one_else(self):
        got = self.dashboard()
        self.start()
        for what, headers in {"the Mac": {"X-Forwarded-For": MAC}, "the dashboard's page": {"Origin": "https://server.example:8443"}, "no origin": {"Origin": None},
                              "without our header": {"X-Gi-Page": None}, "a plain form": {"Content-Type": "text/plain"}}.items():
            with self.subTest(what):
                self.assertEqual(self.task_add("Buy a hose", **headers)[0], 403)
        self.assertEqual(self.send("GET", "/add", self.by_proxy())[0], 404)
        self.assertEqual(got, [])

    def test_what_cant_be_a_task_is_never_sent_on(self):
        got = self.dashboard()
        self.start()
        number = "80417" + "26395"
        for words, press, code, says in (("   ", "p1", 400, "That isn't a message."), ("x" * 501, "p1", 413, "Too long: 500 characters at most."),
                                         ("Buy a hose", "", 400, "That isn't a message."), ("Buy a hose", 7, 400, "That isn't a message."),
                                         (f"Pay from account {number}", "p1", 409, "Not sent. Line 1 looks like an account number.")):
            with self.subTest(says, press=press):
                got_code, reply = self.task_add(words, press)
                self.assertEqual(got_code, code)
                self.assertIn(says, reply["text"])
        self.assertEqual(self.send("POST", "/add", self.by_page(), b"[1]")[0], 400)
        self.assertEqual(got, [])
        with open(f"{self.kept}/refused.jsonl") as f:
            self.assertNotIn(number, f.read() + self.said_so_far())

    def test_it_only_starts_where_nobody_else_can_reach_it(self):
        def fails(words):
            env = {k: v for k, v in self.env.items() if not k.startswith("GI_")}
            r = subprocess.run([f"{self.root}/.local/bin/gi", "page", "--socket", "page.sock"], cwd=self.folder, env=env, capture_output=True, text=True, timeout=20)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(words, r.stderr)
            self.assertFalse(os.path.exists(f"{self.folder}/page.sock"))

        for mode in (0o755, 0o710, 0o701):
            os.chmod(self.folder, mode)
            fails("others can open the folder")
        os.chmod(self.folder, 0o700)
        for wrong in ({"phones": []}, {"phones": PHONE}, {"phones": ["any"]}, {"address": f"http://{NAME}"}, {"address": f"{ADDRESS}/"}, {"address": ""}):
            self.settings(**wrong)
            fails("the page isn't on")
        os.remove(f"{self.root}/.config/gi/page.json")
        fails("page.json")
        self.assertIn("only the hub", self.gi("page", "--socket", "page.sock", code=1))

    def test_no_command_can_say_it_is_the_phone(self):
        self.ask()
        self.gi("sync")
        self.on_hermes("answer", "--via", "phone", "mac-1", "yes", code=2)
        with open(f"{paths.ROOT}/bin/gi") as f:
            self.assertEqual(f.read().count("phone=True"), 1)  # only in `page`
        self.on_hermes("answer", "mac-1", "yes", typed=False)
        self.assertTrue(self.forwards()[0]["relayed"])

    def sent(self, **headers):
        code, _, text = self.send("GET", "/sent", self.by_proxy(**headers))
        return (code, json.loads(text)) if text.startswith("{") else (code, text)

    def test_a_message_is_listed_with_its_reply_after_a_restart_too(self):
        """The words are kept on the server, in a file only the page's user can open; the replies are asked for."""
        self.dashboard()
        self.start()
        self.task_add("Buy a hose")
        self.became["9101"] = {"sorted": True, "text": "On your list: Home, due tomorrow"}
        code, got = self.sent()
        self.assertEqual((code, got["agent"]), (200, "Hermes"))
        one, = got["sent"]
        self.assertEqual([one["id"], one["words"], one["state"], one["reply"], one["link"]], ["9101", "Buy a hose", "done", "On your list: Home, due tomorrow", None])
        self.assertEqual(os.stat(f"{self.kept}/sent.json").st_mode & 0o777, 0o600)
        with open(f"{self.kept}/sent.json") as f:
            before = f.read()
        self.sent()
        self.assertEqual(self.asked, ["/api/capture?id=9101"])  # settled: not asked again
        with open(f"{self.kept}/sent.json") as f:
            self.assertEqual(f.read(), before)  # looking changes nothing on disk
        self.assertNotIn("hose", before.replace("Buy a hose", "") + self.said_so_far())
        record = f"{self.kept}/record.jsonl"
        if os.path.exists(record):
            with open(record) as f:
                self.assertNotIn("hose", f.read())
        self.off()
        self.start()
        self.assertEqual(self.sent()[1]["sent"][0]["reply"], "On your list: Home, due tomorrow")

    def test_the_list_takes_no_id_and_only_the_phone_gets_it(self):
        self.dashboard()
        self.start()
        self.task_add("Buy a hose")
        for what, headers in {"the Mac": {"X-Forwarded-For": MAC}, "another name": {"X-Forwarded-Host": "evil.example:8444"}, "not https": {"X-Forwarded-Proto": "http"}}.items():
            with self.subTest(what):
                self.assertEqual(self.sent(**headers)[0], 403)
        for path in ("/sent?id=1", "/sent/1", "/api/capture?id=1"):
            self.assertEqual(self.send("GET", path, self.by_proxy())[0], 404)
        self.assertEqual(self.send("POST", "/sent", self.by_page(), b'{"id": "1"}')[0], 400)
        self.assertEqual(self.asked, [])
        with open(f"{self.kept}/sent.json", "r+") as f:  # even a kept id that is no id of ours is what the page added, and nothing else is asked
            kept = json.load(f)
        self.sent()
        self.assertEqual(self.asked, [f"/api/capture?id={m['id']}" for m in kept])

    def test_with_the_dashboard_down_the_cards_load_and_no_message_disappears(self):
        self.ask()
        self.gi("sync")
        self.dashboard()
        self.start()
        self.task_add("Buy a hose")
        self.became["9101"] = {"sorted": True, "text": "On your list: Home, due tomorrow"}
        self.off()
        self.settings(dashboard=1)
        self.start()
        self.assertEqual(len(self.waiting()["cards"]), 1)
        one, = self.sent()[1]["sent"]
        self.assertEqual((one["words"], one["reply"]), ("Buy a hose", "Can't ask Hermes now"))

    def test_the_agent_asks_and_a_reply_with_a_password_isnt_shown(self):
        self.dashboard()
        self.start()
        number = "80417" + "26395"
        for words, press in (("Ask me", "p1"), ("Tell me", "p2"), ("A long one", "p3")):
            self.task_add(words, press)
        self.became.update({"9101": {"sorted": True, "text": "Needs a look: in the Inbox", "look": True, "asks": "Answer it, or keep it as a task?"},
                            "9102": {"sorted": True, "text": "A question", "answer": f"Your account number is {number}."},
                            "9103": {"sorted": True, "text": "A question", "answer": "a" * 2000}})
        ask, secret, long = self.sent()[1]["sent"]
        self.assertEqual((ask["state"], ask["reply"], ask["link"]["words"]), ("asks", "Answer it, or keep it as a task?", "Open it in Todoist"))
        self.assertTrue(ask["link"]["url"].endswith("/task/9101"), ask["link"])  # the practice copy has a made-up address for Todoist
        self.assertEqual((secret["state"], secret["reply"]), ("answered", "There is a reply. Read it in Todoist."))
        self.assertEqual(len(long["reply"]), 1200)
        self.assertNotIn(number, json.dumps(self.sent()[1]) + self.said_so_far())

    def aged(self, seconds):
        """Make the kept messages that much older."""
        with open(f"{self.kept}/sent.json") as f:
            kept = json.load(f)
        with open(f"{self.kept}/sent.json", "w") as f:
            json.dump([{**m, "at": m["at"] - seconds} for m in kept], f)

    def test_a_closed_message_says_so_and_a_question_left_unanswered_too(self):
        """Reviews 4 and 7."""
        self.dashboard()
        self.start()
        for n, words in enumerate(("Ticked", "Asked", "Asked long ago")):
            self.task_add(words, f"p{n}")
        self.aged(14 * 60)
        with open(f"{self.kept}/sent.json") as f:
            kept = json.load(f)
        kept[0]["at"] -= 120
        kept[2]["at"] -= 120
        with open(f"{self.kept}/sent.json", "w") as f:
            json.dump(kept, f)
        asking = {"sorted": True, "text": "A question", "answering": True}
        self.became.update({"9101": {"sorted": False, "text": "", "closed": "Done"}, "9102": asking, "9103": asking})
        ticked, asked, long = self.sent()[1]["sent"]
        self.assertEqual((ticked["state"], ticked["reply"]), ("done", "Done"))
        self.assertEqual((asked["reply"], asked["link"]), ("Looking it up", None))
        self.assertEqual((long["reply"], long["link"]["words"]), ("No answer came. It is still in Todoist.", "Open it in Todoist"))
        self.assertTrue(long["link"]["url"].endswith("/task/9103"), long["link"])

    def test_words_a_week_old_leave_the_file_with_nothing_new_sent(self):
        """Review 8."""
        self.dashboard()
        self.start()
        self.task_add("Buy a hose")
        self.off()
        self.aged(8 * 86400)
        self.start()

        def emptied():
            with open(f"{self.kept}/sent.json") as f:
                return json.load(f) == []

        self.until(emptied)
        self.assertEqual(os.stat(f"{self.kept}/sent.json").st_mode & 0o777, 0o600)

    def test_a_start_after_a_crash_finds_the_old_socket_and_goes_on(self):
        self.start()
        self.on.send_signal(signal.SIGKILL)
        self.on.wait()
        self.assertTrue(os.path.exists(f"{self.folder}/page.sock"))
        self.start()
        self.assertEqual(self.waiting()["cards"], [])


def main():
    """Five at a time, each in a process of its own."""
    def one(name):
        return subprocess.run([sys.executable, "-W", "ignore", os.path.realpath(__file__), f"Page.{name}"], capture_output=True, text=True)

    with ThreadPoolExecutor(5) as pool:
        done = [*pool.map(one, unittest.TestLoader().getTestCaseNames(Page))]
    failed = [r.stdout + r.stderr for r in done if r.returncode]
    if failed:
        sys.exit("\n".join(failed))
    print(f"{len(done)} tests passed")
    summary(done)


if __name__ == "__main__":
    unittest.main() if sys.argv[1:] else main()
