"""A page where one person answers questions, with a link and nothing else. It is meant for the open internet, on a
machine that holds other things, so it knows only its own folder, has no port, and starts nothing:

    python3 -I ask.py FOLDER SOCKET

FOLDER/in/   written by `gi`, only read here
  key              the SHA-256 of the link's key, in hex. The key itself is kept nowhere here
  questions.json   {"for", "from", "note", "questions": [{"id", "group", "title", "text", "choices", "why", "links": [[words, address]]}],
                   "closed": {a question's id: the second it was taken back}}. `closed` is for `clear` and never leaves this machine
FOLDER/out/  written here; whoever reads it reads a stranger's data
  answers.json     {a question's id: {"v", "choice", "words", "pics", "sent": null or {"choice", "words", "pics", "at"}}}
  pictures/        NAME.jpg, as they came. Never opened here

The key is what follows `#` in the link. A browser doesn't send that, so the page's script sends it as a header. `v` goes up with every change: one
that started from an older `v` is refused with the newer answer, so two devices never write over each other unseen."""
import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import socketserver
import stat
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.realpath(__file__))
WORDS, BODY, FILE = 4000, 40_000, 1_000_000  # characters in an answer, bytes in a request, bytes in a file of ours
PICTURE, PICTURES, ALL = 10_000_000, 5, 200_000_000  # bytes in one, how many to an answer, bytes in all
CALLERS, WRONG, WAIT = 32, 10, 1  # requests at a time, how many of them with a wrong key, and the seconds each of those is held
KEPT, OFTEN = 30 * 86400, 3600  # seconds the pictures of a closed question stay, and between two looks at that
SLOW = 180  # seconds a request's body may take
EMPTY = {"v": 0, "choice": None, "words": "", "pics": [], "sent": None}
NAME = re.compile(r"[0-9a-f]{32}")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")  # all but tab and new line


class Refuse(Exception):
    """(code, what to say)"""


def read(path, limit=FILE):
    """A plain file's bytes. A link, a folder, a pipe or a file that is too big raises OSError."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with open(fd, "rb") as f:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise OSError("not a plain file, or too big")
        return f.read(limit)


def load(path, limit=FILE):
    try:
        return json.loads(read(path, limit))
    except ValueError as e:  # our own file is broken: not the caller's fault, so never a ValueError
        raise OSError("not JSON") from e


def text(value):
    if not isinstance(value, str):
        raise ValueError("not text")
    return value


def question(q):
    """The fields that go out, and no other."""
    return {**{k: text(q.get(k, "")) for k in ("id", "group", "title", "text", "why")}, "choices": [text(c) for c in q.get("choices", [])],
            "links": [[text(w), a] for w, a in q.get("links", []) if text(a).startswith(("https://", "http://"))]}


class Book:
    """The folder: what is asked, and what was answered."""

    def __init__(self, folder):
        self.into, self.out, self.pictures = f"{folder}/in", f"{folder}/out", f"{folder}/out/pictures"
        self.lock = threading.Lock()
        os.makedirs(self.pictures, 0o750, exist_ok=True)
        for name in os.listdir(self.pictures):
            if name.startswith("."):  # half a picture, from before a crash
                os.unlink(f"{self.pictures}/{name}")

    def fits(self, key):
        """Read anew each time: a new link counts at once."""
        try:
            kept = read(f"{self.into}/key", 100).decode().strip()
        except (OSError, ValueError):
            return False
        return bool(re.fullmatch("[0-9a-f]{64}", kept)) and hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), kept)

    def asked(self):
        got = load(f"{self.into}/questions.json")
        try:
            return {**{k: text(got.get(k, "")) for k in ("for", "from", "note")}, "questions": [question(q) for q in got["questions"]]}
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise OSError("questions.json isn't as it should be") from e

    def answers(self):
        try:
            return load(f"{self.out}/answers.json", 10 * FILE)
        except FileNotFoundError:
            return {}  # one that is there but can't be read raises: it is never written over

    def mine(self):
        asked, answers = self.asked(), self.answers()
        return {**asked, "questions": [{**q, "answer": answers.get(q["id"], EMPTY)} for q in asked["questions"]]}

    def change(self, ident, v, edit, done=lambda old: False):
        """Let `edit(question, answer)` change the answer it is given. -> (code, the answer as it is now). `done(answer)`: it has been, the reply got lost."""
        with self.lock:
            asked = next((q for q in self.asked()["questions"] if q["id"] == ident), None)
            if not asked:
                raise Refuse(404, "This question isn't asked any more.")
            answers = self.answers()
            old = answers.get(ident, EMPTY)
            if done(old):
                return 200, old
            if v != old["v"]:
                return 409, old
            new = json.loads(json.dumps(old))
            edit(asked, new)
            if new != old:
                new["v"] += 1
                self.write({**answers, ident: new})
                for name in held(old) - held(new):
                    os.unlink(f"{self.pictures}/{name}.jpg")
            return 200, new

    def clear(self, now=None):
        """Take away the pictures of questions that were closed long enough ago. The words stay."""
        with self.lock:
            closed, answers = load(f"{self.into}/questions.json").get("closed") or {}, self.answers()
            for ident, at in closed.items():
                for name in held(answers.get(ident, EMPTY)) if at < (now or time.time()) - KEPT else ():
                    if os.path.lexists(f"{self.pictures}/{name}.jpg"):
                        os.unlink(f"{self.pictures}/{name}.jpg")

    def write(self, answers):
        path = f"{self.out}/answers.json"
        with open(os.open(f"{path}.new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o640), "w") as f:
            json.dump(answers, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f"{path}.new", path)

    def keep(self, given):
        """A draft, and with `send` the answer."""
        ident, v, choice, words, drop, send = (given[k] for k in ("id", "v", "choice", "words", "drop", "send"))
        if not (isinstance(ident, str) and type(v) is int and isinstance(words, str) and type(send) is bool and isinstance(drop, list)):
            raise ValueError
        words.encode()  # half a character raises ValueError
        if len(words) > WORDS or CONTROL.search(words):
            raise Refuse(400, f"That can't be kept: {WORDS} characters at most.")

        def edit(asked, new):
            if choice is not None and choice not in asked["choices"]:
                raise Refuse(400, "That isn't one of the choices.")
            new.update(choice=choice, words=words, pics=[p for p in new["pics"] if p not in drop])
            said = {k: new[k] for k in ("choice", "words", "pics")}
            if send and said != {k: v for k, v in (new["sent"] or {}).items() if k != "at"}:
                if choice is None and not words.strip() and not new["pics"]:
                    raise Refuse(400, "There is no answer yet.")
                new["sent"] = {**said, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}

        return self.change(ident, v, edit)

    def picture(self, ident, name, v, chunks):
        """`chunks`: its bytes, piece by piece. The browser makes the name, so the same picture sent twice is one."""
        fd, half = tempfile.mkstemp(prefix=".", dir=self.pictures)
        try:
            with open(fd, "wb") as f:
                for chunk in chunks:
                    f.write(chunk)
                os.fchmod(fd, 0o640)
                f.flush()
                os.fsync(fd)
            with open(half, "rb") as f:
                if f.read(3) != b"\xff\xd8\xff":  # how every JPEG begins
                    raise Refuse(400, "That isn't a picture this page can take.")

            def edit(asked, new):
                if len(new["pics"]) >= PICTURES or len(held(new)) >= 2 * PICTURES:
                    raise Refuse(400, f"{PICTURES} pictures at most.")
                if any(name in held(a) for a in self.answers().values()):  # a file no answer names is left from a full disk or a crash: written over
                    raise Refuse(400, "That picture is here already.")
                if sum(e.stat(follow_symlinks=False).st_size for e in os.scandir(self.pictures)) > ALL:  # with this one in it
                    raise Refuse(400, "There is no room for more pictures. Your words are fine.")
                os.replace(half, f"{self.pictures}/{name}.jpg")
                new["pics"].append(name)

            return self.change(ident, v, edit, done=lambda old: name in old["pics"])
        finally:
            if os.path.lexists(half):
                os.unlink(half)


def held(answer):
    """The names of the pictures an answer needs: the draft's, and those of what was sent."""
    return {*answer["pics"], *(answer["sent"] or {}).get("pics", [])}


def page():
    """(the page, with its style and script in it; the headers that let these two run and nothing else)."""
    html, *parts = (open(f"{HERE}/page.{kind}", encoding="utf-8").read() for kind in ("html", "css", "js"))
    allow = ["'sha256-" + base64.b64encode(hashlib.sha256(p.encode()).digest()).decode() + "'" for p in parts]
    return html.replace("{css}", parts[0]).replace("{js}", parts[1]).encode(), {
        "Content-Security-Policy": f"default-src 'none'; style-src {allow[0]}; script-src {allow[1]}; connect-src 'self'; img-src blob:; "
                                   "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store", "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin"}


def handler(book):
    html, safe = page()
    wrong = threading.BoundedSemaphore(WRONG)

    class Handler(BaseHTTPRequestHandler):
        timeout = 20  # for a caller that stops halfway
        server_version, sys_version = "ask", ""

        def log_message(self, *_):
            pass  # no address and no words in a log

        def reply(self, code, data, kind="application/json; charset=utf-8"):
            data = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
            self.send_response(code)
            for name, value in {**safe, "Content-Type": kind, "Content-Length": str(len(data))}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def send_error(self, code, *_):
            """What http.server itself refuses. Its own page would repeat what was sent."""
            self.reply(code, {"text": "That can't be done here."})

        def only(self, name):
            found = self.headers.get_all(name) or []
            return found[0] if len(found) == 1 else ""

        def knows(self):
            """Does this caller have the key? One who doesn't is held a second and gets one line. The right key never waits for the wrong ones, or
            anyone could shut the page; what makes guessing hopeless is the key's length."""
            if book.fits(self.only("X-Ask-Key")):
                return True
            held_up = wrong.acquire(blocking=False)
            try:
                if held_up:  # the others leave at once: one that lingers takes a place the right key may need
                    time.sleep(WAIT)
                    self.connection.settimeout(0.1)
                    try:
                        self.rfile.read1(BODY)  # what came along, unread, would cut off the reply
                    except OSError:
                        pass
                try:
                    who = " Ask " + (book.asked()["from"] or "whoever sent it") + " for a new one."
                except OSError:
                    who = ""
                self.reply(403 if held_up else 429, {"text": f"This link doesn't work any more.{who}"})
            finally:
                if held_up:
                    wrong.release()

        def body(self, limit):
            """Its bytes, piece by piece."""
            size = self.only("Content-Length")
            left = int(size) if re.fullmatch("[0-9]{1,9}", size) else 0
            if not 0 < left <= limit or self.headers.get("Transfer-Encoding"):
                raise Refuse(413, "That is empty or too big.")
            end = time.monotonic() + SLOW
            while left:
                chunk = self.rfile.read1(min(left, 65536))
                if not chunk or time.monotonic() > end:
                    raise ConnectionError
                left -= len(chunk)
                yield chunk

        def do_GET(self):
            path = self.path.split("?")[0]  # some apps add to a link they send on
            if path == "/":
                return self.reply(200, html, "text/html; charset=utf-8")  # the same for everyone: it holds no question and no name
            if not self.knows():
                return
            name = path[len("/picture/"):] if path.startswith("/picture/") else ""
            if path == "/mine":
                self.reply(200, book.mine())
            elif NAME.fullmatch(name) and any(name in held(a) for a in book.answers().values()):
                self.reply(200, read(f"{book.pictures}/{name}.jpg", PICTURE), "image/jpeg")
            else:
                self.reply(404, {"text": "Nothing here."})

        def do_POST(self):
            if not self.knows():
                return
            try:
                picture = re.fullmatch(r"/picture/([0-9A-Za-z_-]{1,64})/([0-9a-f]{32})/([0-9]{1,9})", self.path)
                if picture:
                    ident, name, v = picture.groups()
                    code, now = book.picture(ident, name, int(v), self.body(PICTURE))
                elif self.path == "/keep":
                    code, now = book.keep(json.loads(b"".join(self.body(BODY))))
                else:
                    raise Refuse(404, "Nothing here.")
            except Refuse as e:
                return self.reply(e.args[0], {"text": e.args[1]})
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.reply(400, {"text": "That isn't an answer."})
            self.reply(code, {"now": now})

    return Handler


class Crowd(socketserver.ThreadingMixIn):
    """So many at a time and no more."""
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, *args):
        self.room = threading.BoundedSemaphore(CALLERS)
        super().__init__(*args)

    def process_request(self, request, address):
        if self.room.acquire(blocking=False):
            super().process_request(request, address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.room.release()

    def handle_error(self, *_):
        print(f"a request broke off: {sys.exc_info()[0].__name__}", file=sys.stderr, flush=True)  # the type only: no words


class Server(Crowd, socketserver.UnixStreamServer):
    pass


def main(folder, path):
    where = os.stat(os.path.dirname(path) or ".")
    if where.st_uid != os.getuid() or stat.S_IMODE(where.st_mode) & 0o077:
        sys.exit("others can open the folder the socket would be in, so it isn't opened")
    if os.path.lexists(path):
        os.unlink(path)  # left by the last run
    book = Book(folder)

    def clearing():
        while True:
            try:
                book.clear()
            except (OSError, TypeError, AttributeError) as e:  # no questions yet, or a file that isn't as it should be
                print(f"no pictures were cleared: {type(e).__name__}", file=sys.stderr, flush=True)
            time.sleep(OFTEN)

    threading.Thread(target=clearing, daemon=True).start()
    with Server(path, handler(book)) as server:
        server.serve_forever()


if __name__ == "__main__":
    main(*sys.argv[1:])
