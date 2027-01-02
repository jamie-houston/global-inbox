"""The phone's page: what waits for the person, in one list, and a box that sends a message to an agent. An answer given here counts as their own, so
this file is mostly a lock. A request gets in only if all of this holds:
  - it came over the socket file, which sits in a folder nobody else can open; there is no port;
  - the private network's own proxy, the only thing that connects there, says it came from an address on the list. It writes that header
    itself, over whatever the caller sent. The name on the account is not looked at: every device shares one;
  - it was meant for exactly our address, and an answer was also sent by our own page.
Nothing here says yes to a request because of something the request says about itself."""
import gzip
import html
import ipaddress
import json
import os
import socketserver
import stat
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

if __package__:
    from . import delta
else:
    import delta

HERE = os.path.dirname(os.path.realpath(__file__))
FILES = {"/": ("page.html", "text/html"), "/plan.js": ("plan.js", "text/javascript"), "/view.js": ("view.js", "text/javascript"), "/page.views.js": ("page.views.js", "text/javascript"), "/delta.js": ("delta.js", "text/javascript"), "/mail-lib.js": ("mail-lib.js", "text/javascript"), "/page.mail-lib.js": ("page.mail-lib.js", "text/javascript"), "/page.mail.js": ("page.mail.js", "text/javascript"), "/page.js": ("page.js", "text/javascript"), "/page.css": ("page.css", "text/css")}
WORDS, BODY = 4000, 30000  # characters in an answer (what the record keeps), bytes in a request
ON_THE_MAC = "On the Mac: Cmd-click the link in Herdr, and it opens in Overview.\n".encode()
MESSAGE = 500  # characters in a message
SAFE = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
    "Referrer-Policy": "same-origin",  # not `no-referrer`: that can turn our own page's Origin into `null`
    "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin",
}


class Lock:
    """`address`: the page's own, like https://name:port. `phones`: the addresses that may use it."""

    def __init__(self, address, phones):
        url = urlsplit(address)
        if url.scheme != "https" or not url.netloc or address != f"https://{url.netloc}":
            raise ValueError("the page's address must be https://NAME:PORT and nothing more")
        if not isinstance(phones, list) or not phones:
            raise ValueError("no phone on the list")
        self.address, self.host, self.phones = address, url.netloc, {ipaddress.ip_address(p) for p in phones}

    def refuses(self, headers, answering):
        """Why this request doesn't get in, or None. A header that is missing or there twice never fits."""
        def only(name):
            found = headers.get_all(name) or []
            return found[0] if len(found) == 1 else None

        try:
            came = ipaddress.ip_address(only("X-Forwarded-For") or "")
            came = getattr(came, "ipv4_mapped", None) or came  # the same address, written the longer way
        except ValueError:
            came = None
        if came not in self.phones:
            return "not from the phone"
        if only("X-Forwarded-Host") != self.host or only("X-Forwarded-Proto") != "https":  # the proxy puts `localhost` in Host itself
            return "not for this address"
        if answering and only("Origin") != self.address:
            return "not sent by this page"
        if answering and (only("X-Gi-Page") != "answer" or only("Content-Type") != "application/json"):  # another page can't add these
            return "not sent by this page"
        return None


def handler(lock, waiting, answer, plan, add, sent, task, act, title=None, view=None, card=None, job=None, mail=None):
    before = delta.Sent()

    class Handler(BaseHTTPRequestHandler):
        timeout = 10  # for a caller that stops halfway
        server_version, sys_version = "gi", ""

        def log_message(self, *_):
            pass  # no address and no words in a log

        def reply(self, code, data, kind="application/json", more={}):
            data = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
            if len(data) > 1000 and "gzip" in (self.headers.get("Accept-Encoding") or ""):  # on mobile data
                data, more = gzip.compress(data, 6), {**more, "Content-Encoding": "gzip"}
            self.send_response(code)
            for name, value in {**SAFE, **more, "Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(data))}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def changed(self, value):
            """A list the page asks for again and again: of it only what changed since the one the phone says it has."""
            code, data, more = before.reply(self.path, value, self.headers.get("X-Gi-Have"))
            self.reply(code, data, more=more)

        def shut(self, answering):
            why = lock.refuses(self.headers, answering)
            if why:
                print(f"refused: {why}", file=sys.stderr, flush=True)
                card = self.path == "/" and not answering  # a card's link, pressed in a browser: the name after `#` never comes here
                self.reply(403, b"This page is for one phone only.\n" + (ON_THE_MAC if card else b""), "text/plain; charset=utf-8" if card else "text/plain")
            return why

        def do_GET(self):
            """Only ever looks."""
            if self.shut(False):
                return
            if self.path == "/waiting":
                self.changed(waiting())
            elif self.path == "/sent":  # its own request: whoever is slow to reply must not hold up the cards. It takes nothing from the caller
                self.changed(sent())
            elif self.path == "/mail" and mail:  # only while the page shows Mail; nothing of it is kept
                self.reply(*mail.read())
            elif self.path.startswith("/plan/"):  # a plan's text comes when it is opened, not with the list
                text = plan(self.path[len("/plan/"):])
                self.reply(200 if text else 404, {"plan": text})
            elif self.path.startswith("/card/") and card:  # what a card's link leads to, by what the page worked out from its name
                found = card(self.path[len("/card/"):])
                self.reply(200 if found else 404, found or {})
            elif self.path in FILES:
                name, kind = FILES[self.path]
                with open(f"{HERE}/{name}", "rb") as f:
                    data = f.read()
                if name == "page.html" and title:
                    data = data.replace(b"<title>Overview</title>", f"<title>{html.escape(title)}</title>".encode())
                self.reply(200, data, kind)
            else:
                self.reply(404, b"Nothing here.\n", "text/plain")

        def do_POST(self):
            size = self.headers.get("Content-Length") or ""
            size = int(size) if size.isascii() and size.isdigit() and len(size) < 10 else 0
            body = self.rfile.read(min(size, BODY))  # read first, or the caller may not get to see the reply
            if self.shut(True):
                return
            if size > BODY:
                return self.reply(413, {"ok": False, "text": "Too long."})
            if self.path == "/add":
                return self.message(body)
            if self.path == "/task":
                return self.button(body)
            if self.path == "/topic":
                return self.on_topic(body)
            if self.path == "/job" and job:
                return self.on_job(body)
            if self.path == "/mail" and mail:
                return self.on_mail(body)
            if self.path == "/view" and view:
                return self.on_view(body)
            try:
                if self.path != "/answer":
                    raise ValueError
                given = json.loads(body)
                card, words, do = given["id"], given["words"], given.get("do", "answer")
                if not (isinstance(card, str) and isinstance(words, str) and do in ("answer", "discuss", "snooze", "back", "seen")):
                    raise ValueError
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.reply(400, {"ok": False, "text": "That isn't an answer."})
            if len(words) > WORDS:
                return self.reply(413, {"ok": False, "text": f"Too long: {WORDS} characters at most."})
            why = answer(card, words, do)
            self.reply(409 if why else 200, {"ok": not why, "text": why or "Saved."})

        def button(self, body):
            """A button on a task: an id, a word and its value, each a short string. Whether they fit is `task`'s."""
            try:
                given = json.loads(body)
                ident, do, value, press = (given[k] for k in ("id", "do", "value", "press"))
                if not (all(isinstance(x, str) and len(x) <= 80 for x in (ident, do, value, press)) and press):
                    raise ValueError
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.reply(400, {"ok": False, "text": "That isn't a button."})
            code, text = task(ident, do, value, press)
            self.reply(code, {"ok": code == 200, "text": text})

        def on_job(self, body):
            """Run now, Off, Turn on again or How often on a job: its id, the word and the press's own name, and for `often` the choice and the
            time that was shown. Whether the job has that button, and may have that time, is `job`'s."""
            try:
                given = json.loads(body)
                ident, do, press = (given[k] for k in ("id", "do", "press"))
                if not all(isinstance(x, str) and 0 < len(x) <= 80 for x in (ident, do, press)):
                    raise ValueError
                more = (given["often"], given["was"]) if do == "often" else ()
                if more and not (isinstance(more[0], dict) and len(json.dumps(more[0])) <= 200 and isinstance(more[1], str) and len(more[1]) <= 80):
                    raise ValueError
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.reply(400, {"ok": False, "text": "That isn't a button."})
            code, text = job(ident, do, press, *more)
            self.reply(code, {"ok": code == 200, "text": text})

        def on_mail(self, body):
            """A button on an email, a rule or a sender to leave. Whether it is one is `mail`'s."""
            try:
                given = json.loads(body)
                if not isinstance(given, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                return self.reply(400, {"ok": False, "text": "That isn't a button."})
            self.reply(*mail.press(given))

        def on_topic(self, body):
            """A button or words on a topic's page or a project's: its id, a word, what was typed and the press's own name. Whether they fit is `act`'s."""
            try:
                given = json.loads(body)
                ident, do, words, press = (given[k] for k in ("id", "do", "words", "press"))
                if not (isinstance(words, str) and all(isinstance(x, str) and 0 < len(x) <= 80 for x in (ident, do, press))):
                    raise ValueError
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.reply(400, {"ok": False, "text": "That isn't a button."})
            if len(words) > WORDS:
                return self.reply(413, {"ok": False, "text": f"Too long: {WORDS} characters at most."})
            why = act(ident, do, words, press)
            self.reply(409 if why else 200, {"ok": not why, "text": why or "Saved."})

        def on_view(self, body):
            """A change of the phone's own list of views: a name, fields as `gi view` has them, and what else that command may do. What fits is `view`'s."""
            try:
                given = json.loads(body)
                name, fields, rename, place, new, remove = (given.get(k) for k in ("name", "fields", "rename", "place", "new", "remove"))
                if not (isinstance(name, str) and isinstance(fields, list) and len(fields) <= 20 and all(isinstance(x, str) and len(x) <= 200 for x in (name, *fields, rename or ""))
                        and (place is None or type(place) is int and 0 < place < 1000)):
                    raise ValueError
            except (ValueError, TypeError, AttributeError, RecursionError):
                return self.reply(400, {"ok": False, "text": "That isn't a view."})
            why, there = view(name, fields, rename or None, place, bool(new), bool(remove))
            self.reply(409 if why else 200, {"ok": not why, "text": why or "Saved.", **there})

        def message(self, body):
            try:
                given = json.loads(body)
                words, press = given["words"], given["id"]
                words = " ".join(words.split())
                if not (words and isinstance(press, str) and 0 < len(press) <= 80):
                    raise ValueError
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                return self.reply(400, {"ok": False, "text": "That isn't a message."})
            if len(words) > MESSAGE:
                return self.reply(413, {"ok": False, "text": f"Too long: {MESSAGE} characters at most."})
            code, text = add(words, press, task=True) if given.get("as") == "task" else add(words, press)  # "Add as a task": never read as a question
            self.reply(code, {"ok": code == 200, "text": text})

    return Handler


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    request_queue_size = 64  # waiting to be taken in; with the usual 5, a sixth at the same moment is refused

    def handle_error(self, *_):
        print(f"a request broke off: {sys.exc_info()[0].__name__}", file=sys.stderr, flush=True)  # the type only: no words


def serve(path, lock, waiting, answer, plan, add, sent, task, act, title=None, view=None, card=None, job=None, mail=None):
    """`waiting()`: what to show. `answer(card's id, words, "answer" or "discuss")`: why it wasn't taken, or None. `plan(card's id)`: its text or None.
    `add(a message's words, the press)`: (code, what to say). `sent()`: the messages added here and their replies, with the agent's name.
    `task(a task's id, a word, its value, the press)`: (code, what to say), for a button on a task.
    `act(a topic's or project's id, a word, what was typed, the press)`: why it wasn't taken, or None.
    `view(name, fields, rename, place, new, remove)`: (why the list of views wasn't changed or None, {the list as it is now}).
    `title`: what the browser calls the page. `card(what its link is known by)`: what became of that card, or None.
    `job(a job's id, a word, the press)`: (code, what to say), for a button on a job."""
    folder = os.stat(os.path.dirname(path) or ".")
    if folder.st_uid != os.getuid() or stat.S_IMODE(folder.st_mode) & 0o077:
        raise ValueError("others can open the folder the socket would be in, so it isn't opened")
    if os.path.lexists(path):
        os.unlink(path)  # left by the last run
    with Server(path, handler(lock, waiting, answer, plan, add, sent, task, act, title, view, card, job, mail)) as server:
        server.serve_forever()
