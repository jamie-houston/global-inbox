"""The page for the browsers on this Mac, for whoever has no server: what waits for the person, and on it they answer a card or a plan, or put one off. With `"local_page": true` in the
settings and no server there (`settings.local_page`); asked at every request, and it stops by itself once that is over. The phone's page
(core/page.py) has a lock of its own and nothing to do with this one, but for the files a browser draws it with.

A port of this Mac can be reached by every program here and by every web page that is open, so a request gets in only if all of this holds:
  - `Host` is `localhost` and our port, as a page that points a name of its own at this Mac can't send;
  - for anything with words, and for a press: the key of this browser, in a header no other page can add (nobody gets leave to: `OPTIONS` has no answer), and what the
    browser itself says of who asks, where it says it, is this page.
The page's own files have no words of anybody's in them, so they need no key. A browser gets its key once, for a code: Overview makes one and opens the
page with it after the `#`, which no browser sends. It is good for one browser and for a minute. On disk are only hashes of both.

What it shows went through the whole filter of what may leave this Mac (`outgoing` in core/road.py, `looked_at` in core/hub.py), with a switch and a secret
of its own: the record gets no line for it, and the ids here are no one else's. A private card is there without a word.

A press is saved by `task-session local-page press`, as an answer of the person's own and never as a press from the phone: no line in the record says that
this page wrote it, and none is trusted for that. What isn't shut out: a browser add-on, or a program of the same user, can press (docs/screens.md)."""
import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import types
from http.server import BaseHTTPRequestHandler

from core import delta, feed, guest, hub, page, road, snapshots, views
from core.record import State

CODE_LASTS, BROWSERS = 60, 20  # seconds; how many browsers may have a key: the oldest goes
IDLE, SURE = 600, 3  # seconds: unasked for this long it ends, and launchd keeps the port; and how long the settings must say no before all is taken away
FRESH, OLD = 20, 180  # seconds: when the topics are read anew, and when that has to be waited for; from then the page says how old they are (`away` in core/page.js)
TOKEN = re.compile(r"[\w-]{43}")
PRESSES = ("answer", "snooze")  # an answer, also a plan's with its notes, and put off. Every other press is refused
BESIDE = ("send", "change")  # the button beside a card's box, which sends what is typed
NOT_SAVED, MAY_BE = "It wasn't saved. Answer it in Overview.", "No reply, so it may not be saved. Look again."
FILES = {**page.FILES, "/page.local.js": ("page.local.js", "text/javascript")}


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Keys:
    """What is known of the browsers, in `folder`, which nobody else can open: this page's secret, the hash of each browser's key, and that of the one code there may be."""

    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)

    def read(self):
        try:
            with open(f"{self.folder}/keys.json", encoding="utf-8") as f:
                there = json.load(f)
            return {"browsers": [k for k in there["browsers"] if isinstance(k, str)], "code": there["code"], "secret": str(there["secret"])}
        except (OSError, ValueError, KeyError, TypeError):
            return {"browsers": [], "code": None, "secret": secrets.token_hex(16)}

    @contextlib.contextmanager
    def changed(self):
        """What is there, to change; it is written after. One at a time, also between programs."""
        with open(f"{self.folder}/keys.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            there = self.read()
            yield there
            with open(f"{self.folder}/keys.new", "w", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
                json.dump(there, f)
            os.replace(f"{self.folder}/keys.new", f"{self.folder}/keys.json")

    def code(self):
        """A new code. The one before it is worth nothing any more."""
        code = secrets.token_urlsafe(32)
        with self.changed() as there:
            there["code"] = [digest(code), time.time() + CODE_LASTS]
        return code

    def trade(self, code):
        """A browser's key for this code, or None. The code is used up with it."""
        with self.changed() as there:
            now, good = time.time(), there["code"]
            if not good or not now < good[1] <= now + CODE_LASTS or not hmac.compare_digest(good[0], digest(code)):
                return None
            key = secrets.token_urlsafe(32)
            there["code"], there["browsers"] = None, [*there["browsers"], digest(key)][-BROWSERS:]
        return key

    def knows(self, key):
        mine = digest(key)
        return any([hmac.compare_digest(mine, k) for k in self.read()["browsers"]])

    def forget(self):
        with self.changed() as there:
            there["browsers"], there["code"] = [], None

    def secret(self):
        with self.changed() as there:
            return there["secret"]

    @contextlib.contextmanager
    def pressing(self):
        """The presses that were saved, {the page's name for one: [when, what it said]}, to look in and add to. On disk, as the page ends after a while and a press
        may be sent again after that. One press is at work at a time, so one that is sent twice counts once. What is older than a week goes."""
        with open(f"{self.folder}/presses.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                with open(f"{self.folder}/presses.json", encoding="utf-8") as f:
                    there = {k: v for k, v in json.load(f).items() if v[0] > time.time() - road.WEEK}
            except (OSError, ValueError, AttributeError, KeyError, TypeError, IndexError):
                there = {}
            yield there
            with open(f"{self.folder}/presses.new", "w", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
                json.dump(there, f)
            os.replace(f"{self.folder}/presses.new", f"{self.folder}/presses.json")


# --- what shows ----------------------------------------------------------------

def beside(folder):
    """`snapshots` keeps its file beside a record; here beside the keys, so that nothing the phone or a hub reads is touched."""
    return types.SimpleNamespace(folder=folder, events=[])


def covered(folder):
    """(the ids of what turned private, as the last look at the topics found them, when that look was), or (nothing, None) before the first."""
    try:
        with open(f"{folder}/covered.json", encoding="utf-8") as f:
            there = json.load(f)
        return set(there["ids"]), float(there["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return set(), None


def unread(folder):
    """The ids of the plans whose note the last look couldn't read."""
    try:
        with open(f"{folder}/covered.json", encoding="utf-8") as f:
            return set(json.load(f)["unread"])
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def keep(folder, now, gone, unread=()):
    """What the look found: `now`, {what it is of: what shows}, and `gone`, the ids of all that turned private; `unread`: of the plans whose note it couldn't read. Those go first: a look cut off here shows less, never more."""
    was = snapshots.kept(beside(folder)) or {}
    with open(f"{folder}/covered.new", "w", encoding="utf-8") as f:
        json.dump({"ids": sorted(gone), "unread": sorted(unread), "at": time.time()}, f)
    os.replace(f"{folder}/covered.new", f"{folder}/covered.json")
    snapshots.write(beside(folder), {of: was[of] if was.get(of, {}).get("what") == what else {"of": of, "at": time.time(), "what": what} for of, what in now.items() if what})


def in_overview(card):
    """Is this card (its line in the record) one that only the person presses, in Overview: to or from somebody outside, or a change to code?"""
    return bool(card.get("change") or card.get("ask") in guest.KINDS)


def pressable(buttons, kind=None):
    """Of a card's buttons (`core/buttons.py`) those for what may be pressed here: its answers, the box with the button beside it, and Put off."""
    kept, boxed = [], False
    for b in buttons["show"]:
        if boxed and b.get("id") == "feedback":  # this page sends no talk, so beside the box it keeps the answer that is a change
            b = {"id": "change", "label": "Change"} if kind in ("plan", "send", "heard") else {"id": "send", "label": "Not right" if kind == "todo" else "Send"}
        if "box" in b or b.get("id") == "answer" or boxed and b.get("id") in BESIDE or b.get("id") == "off" and b.get("ask"):
            kept.append(b)
        boxed = "box" in b
    return {"show": kept, "more": [], "say": ""}


class Mirror:
    """This Mac's record as a hub would have it with the phone on, for `core/feed.py` to read. It is made anew for each reading and is written nowhere."""

    def __init__(self, record, folder, secret):
        gone, self.looked = covered(folder)
        switch = {"n": 0, "ts": "1970-01-01T00:00:00+00:00", "machine": record.machine, "ev": "phone", "on": True, "secret": secret}  # so old that all is after it
        mine = [e for e in record.refresh().events if e.get("ev") not in ("phone", "view", "cover")]
        last = mine[-1]["n"] if mine else 0
        now = lambda i, **more: {"n": last + i, "ts": hub.now(), "machine": record.machine, **more}
        self.in_overview = {road.changed(secret, e["id"]) for e in mine if e.get("ev") == "card" and in_overview(e)}  # by the ids this page has
        self.in_overview |= {road.changed(secret, i) for i in unread(folder)}
        covers = [now(i, ev="cover", of=ident, at=time.time()) for i, ident in enumerate(sorted(gone | road.covered(record.events)), 1)]
        self.events = hub.as_sent(record, [switch, *mine, *covers])[1:]
        self.stands = State(self.events)
        shown = hub.pictures(beside(folder), [switch]) or {}
        self.events += [{"ev": "view", **e} for e in shown.values()]
        self.machine, self.folder, self.heard = record.machine, os.devnull, {"road": road.VERSION}

    def state(self):
        return self.stands


def shows(mirror, views_file):
    """The lists as the phone's page has them, with buttons on cards only, and only for what may be pressed here: never on a private one. No presses go in (`[]`):
    none waits for anybody."""
    cards, asked = feed.own_cards(mirror.state(), mirror.machine)
    out = feed.show([], mirror)
    out["cards"] = [*cards, *out["cards"]]
    out["machines"] = [{"name": mirror.machine, "at": feed.iso(mirror.looked), "saved": 0}]
    for x in [*out["cards"], *out["fin"], *out["boxes"], *(t for p in out["projects"] for t in p["topics"])]:
        x.pop("do", None)
        buttons = x.pop("buttons", None)
        if buttons and x.get("rec") and not x["private"] and x["id"] not in mirror.in_overview and (kept := pressable(buttons, x.get("kind")))["show"]:
            x["buttons"] = kept
    try:
        there = {"views": views.shown(views.read(views_file) if os.path.lexists(views_file) else views.first([])), "views_failed": None}
    except (OSError, ValueError) as e:
        there = {"views": None, "views_failed": str(e)}
    return {**out, **feed.first_level(out["projects"], out["cards"], asked=asked), **there}


def ask_command(command, given, run=subprocess.run):
    """Run `task-session local-page press` with what was pressed. -> (was it saved, what to say): a refusal in the command's own words, and nothing else it printed."""
    try:
        done = run(command, input=json.dumps(given), capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False, MAY_BE
    if not done.returncode:
        return True, "Saved."
    why = next((line.removeprefix("task-session: ") for line in reversed(done.stderr.splitlines()) if line.startswith("task-session: ")), "")
    return False, why[0].upper() + why[1:] if why else NOT_SAVED


class Shown:
    """What the page asks for. `record()`: this Mac's, new for each reading. `look()`: the topics read anew, into `keep`, by a program of its own.
    `press(given)`: what was pressed, saved by a program of its own; -> (was it, what to say)."""

    def __init__(self, record, folder, secret, views_file, look, press):
        self.record, self.folder, self.secret, self.views_file, self.look, self.press = record, folder, secret, views_file, look, press
        self.lock, self.tried = threading.Lock(), 0

    def fresh(self):
        """A look that is long ago, or none yet, is waited for: what turned private since isn't known before it. Later ones go on beside the page. -> was there ever one?"""
        at = covered(self.folder)[1]
        behind = at is None or time.time() - at > OLD
        if time.time() - self.tried > FRESH:
            job = threading.Thread(target=self.once, args=(behind,), daemon=True)
            job.start()
            if behind:
                job.join()
        return covered(self.folder)[1] is not None

    def once(self, wait):
        """One look at a time; who has to wait for it takes the one that is under way."""
        if self.lock.acquire(blocking=wait):
            try:
                if time.time() - self.tried > FRESH:
                    self.look()
                    self.tried = time.time()
            finally:
                self.lock.release()

    def mirror(self):
        return Mirror(self.record(), self.folder, self.secret)

    def waiting(self):
        return shows(self.mirror(), self.views_file) if self.fresh() else None

    def plan(self, card):
        return feed.plan([self.mirror()], card) if self.fresh() else None

    def card(self, name):
        return feed.linked([], [self.mirror()], name) if self.fresh() else None


# --- who gets in ---------------------------------------------------------------

def refuses(headers, port, words, sending=False):
    """Why this request doesn't get in, or None, before its key is looked at. A header that is there twice never fits. `words`: it asks for more than the page's own files."""
    def only(name):
        found = headers.get_all(name) or []
        return found[0] if len(found) == 1 else "" if found else None

    here = f"http://localhost:{port}"
    if only("Host") != f"localhost:{port}":
        return "not for this address"
    if (words or sending) and only("Sec-Fetch-Site") not in (None, "same-origin"):
        return "not asked by this page"
    if (words or sending) and only("Origin") != here and (sending or only("Origin") is not None):
        return "not asked by this page"
    if sending and only("Content-Type") != "application/json":
        return "not sent by this page"
    return None


def drawn():
    """The phone's page.html, with this page's own script in place of the others: it starts them once the browser has a key (core/page.local.js)."""
    with open(f"{page.HERE}/page.html", encoding="utf-8") as f:
        text = f.read()
    text = text.replace('<script type="module" src="/page.mail-lib.js"></script>\n', "")  # mail isn't on this page
    others = re.findall(r'<script src="([^"]+)"></script>\n', text)
    return re.sub(r'(<script src="[^"]+"></script>\n)+', f'<script src="/page.local.js" data-then="{" ".join(others)}"></script>\n', text).encode()


def handler(port, shown, keys, wanted, asked):
    """`asked()`: somebody of ours did, so it isn't idle."""
    before = delta.Sent()

    class Handler(BaseHTTPRequestHandler):
        timeout = 10
        server_version, sys_version = "gi", ""

        def log_message(self, *_):
            pass

        def reply(self, code, data, kind="application/json", more={}):
            data = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
            self.send_response(code)
            for name, value in {**page.SAFE, **more, "Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(data)), "Connection": "close"}.items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def send_error(self, code, *_):  # what http.server says by itself has the caller's words in it
            self.reply(405 if code == 501 else code, b"No.\n", "text/plain")

        def shut(self, words, sending=False):
            why = "there is no such page now" if not wanted() else refuses(self.headers, port, words, sending)
            if why:
                self.reply(403, b"No.\n", "text/plain")
            return why

        def do_GET(self):
            words = self.path not in FILES
            if self.shut(words):
                return
            if not words:
                name, kind = FILES[self.path]
                if name == "page.html":
                    return self.reply(200, drawn(), kind)
                with open(f"{page.HERE}/{name}", "rb") as f:
                    return self.reply(200, f.read(), kind)
            if not self.known():
                return self.reply(401, {"ok": False})
            asked()
            if self.path == "/waiting":
                there = shown.waiting()
                if there is None:
                    return self.reply(503, {"ok": False})
                code, data, more = before.reply(self.path, there, self.headers.get("X-Gi-Have"))
                self.reply(code, data, more=more)
            elif self.path.startswith("/plan/"):
                text = shown.plan(self.path[len("/plan/"):])
                self.reply(200 if text else 404, {"plan": text})
            elif self.path.startswith("/card/"):
                found = shown.card(self.path[len("/card/"):])
                self.reply(200 if found else 404, found or {})
            else:
                self.reply(404, b"Nothing here.\n", "text/plain")

        def known(self):
            """Has who asks the key of a browser?"""
            key = self.headers.get_all("X-Gi-Key") or []
            return len(key) == 1 and bool(TOKEN.fullmatch(key[0])) and keys.knows(key[0])

        def do_POST(self):
            """The code for a key, and a press on a card. Nothing else."""
            size = self.headers.get("Content-Length") or ""
            size = int(size) if size.isascii() and size.isdigit() and len(size) < 10 else 0
            body = self.rfile.read(min(size, page.BODY))  # read first, or the caller may not get to see the reply
            if self.shut(False, sending=True):
                return
            if self.path == "/key":
                return self.traded(body)
            if self.path != "/answer":
                return self.reply(405, b"No.\n", "text/plain")
            if not self.known():
                return self.reply(401, {"ok": False})
            asked()
            if size > page.BODY:
                return self.reply(413, {"ok": False, "text": "Too long."})
            try:
                given = json.loads(body)
                given = {k: given[k] for k in ("id", "words", "do", "press")}
                if not (all(isinstance(v, str) for v in given.values()) and given["do"] in PRESSES and feed.NAME.fullmatch(given["press"]) and len(given["id"]) <= 40):
                    raise ValueError
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.reply(400, {"ok": False, "text": "That isn't an answer."})
            if len(given["words"]) > page.WORDS:
                return self.reply(413, {"ok": False, "text": f"Too long: {page.WORDS} characters at most."})
            saved, text = shown.press(given)
            self.reply(200 if saved else 409, {"ok": saved, "text": text})

        def traded(self, body):
            try:
                code = json.loads(body)["code"]
                key = keys.trade(code) if isinstance(code, str) and TOKEN.fullmatch(code) else None
            except (ValueError, KeyError, TypeError, RecursionError):
                key = None
            asked()
            self.reply(200 if key else 401, {"key": key})

    return Handler


class On(socketserver.ThreadingMixIn, socketserver.TCPServer):
    """On a socket that is open already."""
    daemon_threads = True

    def __init__(self, sock, what):
        super().__init__(("localhost", 0), what, bind_and_activate=False)
        self.socket.close()
        self.socket = sock

    def handle_error(self, *_):
        print(f"a request broke off: {sys.exc_info()[0].__name__}", file=sys.stderr, flush=True)  # the type only: no words


def serve(sockets, port, shown, keys, wanted, idle=IDLE, sure=SURE, every=1):
    """Answer on these until the settings say no for `sure` seconds, "off", or nobody asked for `idle` seconds, "idle"."""
    last = [time.monotonic()]
    what = handler(port, shown, keys, wanted, lambda: last.__setitem__(0, time.monotonic()))
    servers = [On(s, what) for s in sockets]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    no = None
    try:
        while True:
            now = time.monotonic()
            no = None if wanted() else no or now
            if no and now - no >= sure:
                return "off"
            if not no and now - last[0] >= idle:
                return "idle"
            time.sleep(every)
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
