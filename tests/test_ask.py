"""The page a person answers questions on (`ask/ask.py`), over its socket file, with made-up questions. Most of it tries
to get out of the folder, or in without the key. That Linux holds the walls round it can't be shown here: docs/ask.md says how to try those."""
import concurrent.futures
import contextlib
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

import paths

sys.path.insert(1, f"{paths.ROOT}/ask")
import ask  # noqa: E402
import made_up_page as made  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"made up" * 20
LINE = "This link doesn't work any more. Ask Alex for a new one."


class Wire(http.client.HTTPConnection):
    """HTTP over the socket file, as the proxy does it. A short path: macOS allows 104 characters."""
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(15)
        self.sock.connect("ask.sock")


class Page(unittest.TestCase):
    def setUp(self):
        self.at = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.at, True)
        os.chdir(self.at)
        self.addCleanup(os.chdir, paths.ROOT)
        self.key = made.folder(self.at)
        self.start()

    def start(self):
        self.on = subprocess.Popen([sys.executable, "-I", f"{paths.ROOT}/ask/ask.py", self.at, "ask.sock"], stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop, self.on)
        for _ in range(200):
            with contextlib.suppress(OSError):
                return self.call("GET", "/")
            time.sleep(0.05)
        self.fail("it doesn't start")

    def stop(self, on):
        on.kill()
        on.wait()

    def call(self, how, path, body=None, headers=None, key=None):
        """(code, the body: JSON as data, else bytes)"""
        wire = Wire("localhost")
        try:
            wire.request(how, path, body, {"X-Ask-Key": self.key if key is None else key} if headers is None else headers)
            reply = wire.getresponse()
            data = reply.read()
            self.headers = reply.headers
            return reply.status, json.loads(data) if reply.headers["Content-Type"].startswith("application/json") else data
        finally:
            wire.close()

    def raw(self, data):
        with contextlib.closing(socket.socket(socket.AF_UNIX)) as s:
            s.settimeout(15)
            s.connect("ask.sock")
            s.sendall(data)
            s.shutdown(socket.SHUT_WR)
            got = b""
            with contextlib.suppress(OSError):
                while piece := s.recv(65536):
                    got += piece
            return got

    def keep(self, ident="a1", v=0, **more):
        return self.call("POST", "/keep", json.dumps({"id": ident, "v": v, "choice": None, "words": "", "drop": [], "send": False, **more}))

    def picture(self, name, v, ident="a1", data=JPEG):
        return self.call("POST", f"/picture/{ident}/{name}/{v}", data)

    def answer(self, ident="a1"):
        return next(q["answer"] for q in self.call("GET", "/mine")[1]["questions"] if q["id"] == ident)

    def files(self):
        return sorted(os.listdir("out/pictures"))

    def ask(self, **more):
        with open("in/questions.json", "w") as f:
            json.dump({**made.QUESTIONS, **more}, f)


class Answering(Page):
    def test_a_draft_is_there_for_the_other_device_and_still_there_after_a_restart(self):
        self.assertEqual(self.keep(words="the oak, I think\nor not"), (200, {"now": {"v": 1, "choice": None, "words": "the oak, I think\nor not", "pics": [], "sent": None}}))
        self.stop(self.on)
        self.start()
        self.assertEqual(self.answer()["words"], "the oak, I think\nor not")

    def test_two_devices_the_newer_one_stays_and_the_other_is_told(self):
        self.keep(words="from the phone")
        code, got = self.keep(words="from the laptop")  # it started from nothing too
        self.assertEqual((code, got["now"]["words"], got["now"]["v"]), (409, "from the phone", 1))
        self.assertEqual(self.answer()["words"], "from the phone")
        self.assertEqual(self.keep(v=1, words="from the laptop")[0], 200)

    def test_two_devices_at_the_same_moment_one_wins(self):
        with concurrent.futures.ThreadPoolExecutor(12) as pool:
            got = list(pool.map(lambda n: self.one(f"n{n}"), range(12)))
        self.assertEqual(sorted(got), [200] + [409] * 11)

    def one(self, words):
        wire = Wire("localhost")
        wire.request("POST", "/keep", json.dumps({"id": "a1", "v": 0, "choice": None, "words": words, "drop": [], "send": False}), {"X-Ask-Key": self.key})
        return wire.getresponse().status

    def test_answered_is_only_what_was_sent_and_it_can_be_changed_later(self):
        now = self.keep(choice="The oak one", send=True)[1]["now"]
        self.assertEqual((now["sent"]["choice"], now["sent"]["words"]), ("The oak one", ""))
        self.assertTrue(now["sent"]["at"].endswith("+00:00"))
        self.assertEqual(self.keep(v=1, choice="The oak one", send=True)[1]["now"], now)  # pressed twice: nothing new
        now = self.keep(v=1, choice="None yet")[1]["now"]
        self.assertEqual((now["choice"], now["sent"]["choice"]), ("None yet", "The oak one"))
        self.assertEqual(self.keep(v=2, choice="None yet", send=True)[1]["now"]["sent"]["choice"], "None yet")
        self.assertEqual(self.keep("a2", words="  ", send=True)[0], 400)  # nothing said

    def test_pictures_come_go_and_stay_as_long_as_the_sent_answer_needs_them(self):
        one, two = "1" * 32, "2" * 32
        self.assertEqual(self.picture(one, 0)[1]["now"]["pics"], [one])
        self.assertEqual(self.picture(one, 0)[0], 200)  # again, as the reply got lost: still one
        self.assertEqual(self.call("GET", f"/picture/{one}"), (200, JPEG))
        self.assertEqual(self.headers["Content-Type"], "image/jpeg")
        self.assertEqual(self.picture(two, 0)[0], 409)
        self.picture(two, 1)
        self.keep(v=2, send=True)
        self.keep(v=3, drop=[one])
        self.assertEqual(self.files(), [f"{one}.jpg", f"{two}.jpg"])  # the answer that was sent has it still
        self.assertEqual(self.keep(v=4, send=True)[1]["now"]["sent"]["pics"], [two])
        self.assertEqual(self.files(), [f"{two}.jpg"])
        self.assertEqual(self.call("GET", f"/picture/{one}")[0], 404)

    def test_a_picture_whose_answer_could_not_be_written_can_be_sent_again(self):
        book = ask.Book(self.at)
        with unittest.mock.patch.object(ask.Book, "write", side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError):
            book.picture("a1", "1" * 32, 0, [JPEG])
        self.assertEqual(self.picture("1" * 32, 0)[1]["now"]["pics"], ["1" * 32])
        self.assertEqual(self.call("GET", f"/picture/{'1' * 32}"), (200, JPEG))

    def test_what_goes_out_is_a_fixed_list(self):
        self.ask(card="secret-card", questions=[{"id": "a1", "text": "x", "session": "secret-session", "links": [["fine", "https://example.com"], ["bad", "javascript:alert(1)"]]}])
        code, got = self.call("GET", "/mine")
        self.assertNotIn("secret", json.dumps(got))
        self.assertEqual(got["questions"][0]["links"], [["fine", "https://example.com"]])

    def test_answers_that_cannot_be_read_are_never_written_over(self):
        self.keep(words="mine")
        with open("out/answers.json", "w") as f:
            f.write('{"a1": {"v"')
        with self.assertRaises((http.client.HTTPException, OSError)):  # no reply: to her page that is trouble, and it keeps her words
            self.keep(v=1, words="x")
        with open("out/answers.json") as f:
            self.assertEqual(f.read(), '{"a1": {"v"')
        self.assertEqual(self.call("GET", "/")[0], 200)


class Key(Page):
    def test_without_the_key_nothing_comes_out_but_the_one_line(self):
        self.keep(words="private words")
        self.picture("1" * 32, 1)
        tries = [("GET", "/mine", None), ("GET", f"/picture/{'1' * 32}", None), ("GET", "/in/questions.json", None), ("POST", "/keep", b"{}"), ("POST", f"/picture/a1/{'2' * 32}/2", JPEG)]
        bad = [{}, {"X-Ask-Key": ""}, {"X-Ask-Key": self.key[:-1]}, {"X-Ask-Key": self.key + "A"}, {"X-Ask-Key": hashlib.sha256(self.key.encode()).hexdigest()},
               {"X-Ask-Key": "\xe9" * 5000}, {"Authorization": self.key}, {"Cookie": f"key={self.key}"}]
        jobs = [(*t, h) for t in tries for h in bad]
        with concurrent.futures.ThreadPoolExecutor(ask.WRONG) as pool:
            for got in pool.map(lambda j: Page.call(Reader(self), *j), jobs):
                self.assertEqual(got, (403, {"text": LINE}))
        self.assertEqual(self.raw(f"GET /mine HTTP/1.1\r\nX-Ask-Key: {self.key}\r\nX-Ask-Key: x\r\n\r\n".encode()).split(b"\r\n\r\n")[1], json.dumps({"text": LINE}).encode())
        self.assertEqual(self.files(), [f"{'1' * 32}.jpg"])

    def test_the_page_itself_says_nothing_about_anyone(self):
        code, html = self.call("GET", "/?from=somewhere", headers={})
        self.assertEqual(code, 200)
        for word in (b"Sam", b"Alex", b"fence", self.key.encode()):
            self.assertNotIn(word, html)

    def test_the_key_is_not_in_the_folder(self):
        for folder, _, names in os.walk("."):
            for name in set(names) - {"ask.sock"}:
                with open(f"{folder}/{name}", "rb") as f:
                    self.assertNotIn(self.key.encode(), f.read())

    def test_a_new_link_stops_the_old_one_at_once_and_the_answers_stay(self):
        self.keep(words="mine")
        old, self.key = self.key, made.folder(self.at)
        self.assertEqual(self.call("GET", "/mine", key=old), (403, {"text": LINE}))
        self.assertEqual(self.answer()["words"], "mine")

    def test_no_key_or_a_broken_one_lets_nobody_in(self):
        for kept in ("", "x", hashlib.sha256(b"").hexdigest()[:-1], None):
            os.unlink("in/key")
            if kept is not None:
                with open("in/key", "w") as f:
                    f.write(kept)
            with concurrent.futures.ThreadPoolExecutor(3) as pool:
                got = list(pool.map(lambda key: Page.call(Reader(self), "GET", "/mine", key=key)[0], ("", "x", self.key)))
            self.assertEqual(got, [403] * 3)
            if kept is None:
                break

    def test_many_wrong_keys_are_slow_and_the_right_one_is_not_held_up(self):
        with concurrent.futures.ThreadPoolExecutor(30) as pool:
            begun = time.monotonic()
            wrong = [pool.submit(Page.call, Reader(self), "GET", "/mine", None, {"X-Ask-Key": f"guess{n}"}) for n in range(24)]
            time.sleep(0.3)
            asked = time.monotonic()
            self.assertEqual(self.call("GET", "/mine")[0], 200)
            self.assertLess(time.monotonic() - asked, 0.7)
            codes = [w.result() for w in wrong]
            self.assertGreaterEqual(time.monotonic() - begun, 1)
        self.assertEqual({text["text"] for _, text in codes}, {LINE})
        self.assertGreaterEqual(sum(code == 429 for code, _ in codes), 4)  # more than ten at once: not even held


    def test_a_crowd_with_wrong_keys_does_not_take_the_places_of_the_right_one(self):
        until = time.monotonic() + 4

        def stranger(_):
            while time.monotonic() < until:
                with contextlib.suppress(OSError, http.client.HTTPException):
                    Page.call(Reader(self), "GET", "/mine", key="wrong")
                time.sleep(0.1)

        with concurrent.futures.ThreadPoolExecutor(60) as pool:
            crowd = [pool.submit(stranger, n) for n in range(60)]
            time.sleep(1.5)
            good = 0
            for _ in range(40):
                with contextlib.suppress(OSError, http.client.HTTPException):
                    good += self.call("GET", "/mine")[0] == 200
                time.sleep(0.03)
            for one in crowd:
                one.result()
        self.assertGreaterEqual(good, 36)


class Reader:
    """A caller of its own, for calls side by side."""
    def __init__(self, page):
        self.key = page.key


class GettingOut(Page):
    def test_other_paths(self):
        with open("secret.txt", "w") as f:
            f.write("SECRET")
        self.picture("1" * 32, 0)
        for path in ("/in/questions.json", "/in/key", "/out/answers.json", "/../secret.txt", "/picture/../../secret.txt", "/picture/..%2f..%2fsecret.txt", "/picture/%2e%2e/answers.json",
                     "/picture//etc/passwd", f"/picture/{'1' * 32}.jpg", f"/picture/{'1' * 32}/../../answers.json", f"/picture/{'1' * 32}%00", f"/picture/{'3' * 32}", f"/picture/{'1' * 31}\u0661".encode().decode("latin-1"),
                     "/ask.py", "//example.com/", "/picture/", "/mine/", "http://example.com/mine", "*"):
            got = self.raw(f"GET {path} HTTP/1.1\r\nX-Ask-Key: {self.key}\r\n\r\n".encode("latin-1"))
            self.assertRegex(got, rb"^HTTP/1\.0 (404|400) ", path)
            self.assertNotIn(b"SECRET", got)
            self.assertNotIn(b"fence", got)

    def test_other_places_for_a_picture(self):
        for name in ("../../in/key", "..%2f..%2fin%2fkey", "A" * 32, "1" * 33, "/etc/x", ".", "1" * 31 + "\n"):
            head = f"POST /picture/a1/{name}/0 HTTP/1.1\r\nX-Ask-Key: {self.key}\r\nContent-Length: {len(JPEG)}\r\n\r\n".encode() + JPEG
            self.assertNotRegex(self.raw(head), rb"^HTTP/1\.0 200", name)
        for ident in ("..", "nope", "a1%2f.."):
            self.assertIn(self.picture("1" * 32, 0, ident)[0], (404,))
        self.assertEqual(self.files(), [])
        self.assertEqual(sorted(os.listdir("in")), ["key", "questions.json"])

    def test_links_in_the_folder_are_not_followed(self):
        with open("secret.txt", "wb") as f:
            f.write(b"\xff\xd8\xffSECRET")
        self.picture("1" * 32, 0)
        os.unlink(f"out/pictures/{'1' * 32}.jpg")
        os.symlink(f"{self.at}/secret.txt", f"out/pictures/{'1' * 32}.jpg")
        os.symlink(f"{self.at}/secret.txt", f"out/pictures/{'2' * 32}.jpg")
        with contextlib.suppress(http.client.HTTPException, OSError):
            self.assertNotIn(b"SECRET", self.call("GET", f"/picture/{'1' * 32}")[1])
        self.assertEqual(self.picture("2" * 32, 1)[0], 200)  # it takes the link's place
        self.assertFalse(os.path.islink(f"out/pictures/{'2' * 32}.jpg"))
        os.symlink(f"{self.at}/secret.txt", "out/answers.json.new")
        with contextlib.suppress(http.client.HTTPException, OSError):
            self.keep(v=2, words="x")
        with open("secret.txt", "rb") as f:
            self.assertEqual(f.read(), b"\xff\xd8\xffSECRET")
        os.unlink("in/questions.json")
        os.symlink(f"{self.at}/secret.txt", "in/questions.json")
        with contextlib.suppress(http.client.HTTPException, OSError):
            self.assertNotEqual(self.call("GET", "/mine")[0], 200)

    def test_long_and_odd_input(self):
        good = {"id": "a1", "v": 0, "choice": None, "words": "x", "drop": [], "send": False}
        for more in ({"id": "nope"}, {"id": None}, {"id": ["a1"]}, {"id": "../a1"}, {"v": "0"}, {"v": True}, {"v": 0.0}, {"v": None}, {"choice": "Another one"}, {"choice": 0},
                     {"choice": ["The oak one"]}, {"words": 5}, {"words": None}, {"words": "x" * 4001}, {"words": "\x1b[2J"}, {"words": "a\x00b"}, {"drop": "x"}, {"drop": None}, {"send": 1}):
            code, got = self.keep(**{"ident": "a1", **{("ident" if k == "id" else k): v for k, v in more.items()}})
            self.assertIn(code, (400, 404), more)
            self.assertNotIn("now", got)
        half = json.dumps({**good, "words": "@"}).replace("@", "\\ud83d")
        for body in (half, "", "{", "[]", "null", "5", '"x"', "[" * 30000, '{"id":"a1"}', b"\xff\xfe", json.dumps(good) + "x"):
            self.assertIn(self.call("POST", "/keep", body)[0], (400, 413), body[:20])
        self.assertEqual(self.answer(), ask.EMPTY)
        self.assertEqual(self.keep(words="\u202e<script>alert(1)</script>\t\U0001f600\n" + "é" * 3000)[0], 200)

    def test_a_request_that_is_too_big_or_not_what_it_says(self):
        def post(path, more, body=b""):
            return self.raw(f"POST {path} HTTP/1.1\r\nX-Ask-Key: {self.key}\r\n{more}\r\n\r\n".encode() + body)

        picture = f"/picture/a1/{'1' * 32}/0"
        for path, more in (("/keep", "Content-Length: 40001"), ("/keep", "Content-Length: -1"), ("/keep", "Content-Length: 5\r\nContent-Length: 6"), ("/keep", "X: y"), ("/keep", "Content-Length: 1e3"),
                           ("/keep", "Content-Length: 5\r\nTransfer-Encoding: chunked"), (picture, "Content-Length: 10000001"), (picture, "Content-Length: 99999999999999999999")):
            self.assertRegex(post(path, more), rb"^HTTP/1\.0 413 ", more)
        for how in ("PUT", "DELETE", "OPTIONS", "HEAD", "TRACE", "<b>X</b>"):
            got = self.raw(f"{how} /mine HTTP/1.1\r\n\r\n".encode())
            self.assertNotIn(b"fence", got)
            self.assertNotIn(b"<b>", got)
        self.assertNotIn(b"fence", self.raw(b"GET /mine\r\n"))
        self.assertNotIn(b"fence", self.raw(b"GET /mine HTTP/1.1\r\n" + b"".join(b"X%d: y\r\n" % n for n in range(200)) + b"\r\n"))
        self.assertNotIn(b"fence", self.raw(b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\n\r\n"))
        self.assertEqual(self.files(), [])

    def test_a_picture_that_is_none_and_one_that_breaks_off(self):
        for data in (b"\x89PNG\r\n\x1a\n" + b"x" * 50, b"<svg onload=alert(1)>", b"GIF89a", b"\xff\xd8", b"%PDF-1.7"):
            self.assertEqual(self.picture("1" * 32, 0, data=data)[0], 400)
        with contextlib.closing(socket.socket(socket.AF_UNIX)) as s:
            s.connect("ask.sock")
            s.sendall(f"POST /picture/a1/{'1' * 32}/0 HTTP/1.1\r\nX-Ask-Key: {self.key}\r\nContent-Length: 5000\r\n\r\n".encode() + JPEG)
            for _ in range(200):  # the half one is there first, or "nothing there" says nothing
                if self.files():
                    break
                time.sleep(0.05)
            self.assertEqual(len(self.files()), 1)
        for _ in range(200):
            if not self.files():
                break
            time.sleep(0.05)
        self.assertEqual((self.files(), self.answer()), ([], ask.EMPTY))

    def test_no_more_pictures_than_allowed(self):
        for n in range(5):
            self.assertEqual(self.picture(f"{n}" * 32, n)[0], 200)
        self.assertEqual(self.picture("9" * 32, 5), (400, {"text": "5 pictures at most."}))
        self.assertEqual(self.picture("0" * 32, 0, "a2")[0], 400)  # another question's name
        self.assertEqual(len(self.files()), 5)
        with open("out/pictures/big.jpg", "wb") as f:
            f.truncate(ask.ALL)  # no bytes on the disk
        self.assertIn("no room", self.picture("9" * 32, 0, "a2")[1]["text"])
        self.assertEqual(self.keep("a2", words="still fine")[0], 200)

    def test_callers_who_say_nothing_do_not_shut_the_page_for_long(self):
        quiet = [socket.socket(socket.AF_UNIX) for _ in range(ask.CALLERS + 5)]
        for s in quiet:
            s.connect("ask.sock")
        time.sleep(0.3)
        with contextlib.suppress(OSError, http.client.HTTPException):
            self.call("GET", "/")  # full: turned away at once, not left waiting
        for s in quiet:
            s.close()
        time.sleep(0.3)
        self.assertEqual(self.call("GET", "/mine")[0], 200)

    def test_only_its_own_script_runs_and_nothing_from_elsewhere(self):
        code, html = self.call("GET", "/")
        allow = self.headers["Content-Security-Policy"]
        self.assertTrue(allow.startswith("default-src 'none'; "))
        self.assertNotIn("unsafe", allow)
        self.assertNotRegex(html, rb"(?:https?:)?//[a-z]")
        self.assertEqual(len(re.findall(rb"<script", html)), 1)
        self.assertEqual((self.headers["X-Robots-Tag"], self.headers["X-Frame-Options"], self.headers["Cache-Control"]), ("noindex, nofollow", "DENY", "no-store"))
        with open(f"{paths.ROOT}/ask/page.js") as f:
            self.assertNotRegex(f.read(), r"innerHTML|outerHTML|insertAdjacent|document\.write|eval\(")

    def test_a_socket_others_could_reach_is_not_opened(self):
        os.chmod(self.at, 0o755)
        r = subprocess.run([sys.executable, "-I", f"{paths.ROOT}/ask/ask.py", self.at, "ask.sock"], capture_output=True, text=True, timeout=20)
        self.assertIn("others can open the folder", r.stderr)
        self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
