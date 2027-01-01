"""Who gets the words typed on the phone's page, and what it says back. For now Hermes, over the dashboard on the
same server: the words go to its "Add a task", so they are filed like any capture, and `GET /api/capture?id=` says what became of them.
`gi`, the user the page runs as, gets no key and no other call by this, and only ids kept here are ever asked about.
Another receiver is another file here with the same two calls, `add` and `sent`, and its own name."""
import http.client
import json
import os
import re
import sys
import threading
import time

from core import unsaved

NAME = "Hermes"  # stands under each reply
LINK = "https://app.todoist.com/app/task/"
PATIENCE = 10  # seconds for the dashboard to take the words, less than the page waits for us
LOOK = 4  # seconds for it to say what became of them
AGAIN, BATCH = 60, 5  # an unsettled message is asked about at most once a minute, so many to a request
SLOW = 600  # seconds after which "not sorted" is said
UNANSWERED = 900  # seconds after which a question is said to have had no answer
TIDY = 3600  # how often words older than KEPT leave the file
KEPT, MOST = 7 * 86400, 20  # messages stay a week, the newest of them
LONGEST = 1200  # characters of a reply
ID = re.compile(r"[A-Za-z0-9]{1,40}")


class Capture:
    """The words go out, and are kept in `sent.json` in `folder` with their id. The replies stay in memory, so looking changes nothing on disk."""

    def __init__(self, port, folder):
        self.port, self.file = int(port), f"{folder}/sent.json"
        self.saved, self.one_at_a_time = [], threading.Lock()
        self.replies, self.asking, self.down = {}, threading.Lock(), False  # id -> {"got", "asked"}
        threading.Thread(target=self.tidy, daemon=True).start()  # at the start and hourly, so no GET has to write

    def add(self, words, press, task=False):
        """(code, what to say). `press`: the page's own name for this press, the same when it is sent again. `task`: pressed "Add as a task"."""
        with self.one_at_a_time:
            if (press, words) not in self.saved:
                code, got = self.send(words, task)
                if code != 200:
                    return code, got
                self.saved = [*self.saved[-199:], (press, words)]
                self.keep(got, words)
        return 200, "Sent. The reply comes here in a few minutes."

    def send(self, words, task=False):
        """(200, its id or None), or (code, what to say)."""
        there = http.client.HTTPConnection("127.0.0.1", self.port, timeout=PATIENCE)  # not urllib: no proxy setting can send it elsewhere
        try:
            try:
                there.connect()
            except OSError:
                return 502, "Not sent. Hermes's dashboard is down."
            body = json.dumps({"text": words, "from": "dashboard" if task else "page"}).encode()
            there.request("POST", "/api/capture", body, {"Content-Type": "application/json", "X-Dash": "1"})
            reply = there.getresponse()
            code = reply.status
            if code == 200:
                try:
                    number = json.loads(reply.read(10000))["id"]
                except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
                    number = None  # it was taken all the same
                return 200, number if isinstance(number, str) and ID.fullmatch(number) else None
        except (OSError, http.client.HTTPException):
            return 504, "No answer from Hermes, so it may have been sent."
        finally:
            there.close()
        print(f"a message wasn't taken: {code}", file=sys.stderr, flush=True)  # the code only: the reply may repeat the words
        if code in (400, 403):
            return 502, "Not sent. Hermes didn't take it."
        return 504, "No answer from Todoist, so it may have been sent."  # its 502 covers a Todoist that was only slow

    def on_disk(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def listed(self):
        """The messages kept, the newest last."""
        return [m for m in self.on_disk() if time.time() - m["at"] < KEPT][-MOST:]

    def keep(self, number, words):
        """Called with `one_at_a_time` held."""
        self.write([*self.listed(), {"id": number, "words": words, "at": time.time()}][-MOST:])

    def write(self, messages):
        try:
            with open(f"{self.file}.new", "w", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                json.dump(messages, f)
            os.replace(f"{self.file}.new", self.file)
        except OSError as e:
            print(f"the messages weren't kept: {type(e).__name__}", file=sys.stderr, flush=True)  # what was sent stands

    def tidy(self):
        while True:
            with self.one_at_a_time:
                if len(self.listed()) < len(self.on_disk()):
                    self.write(self.listed())
            time.sleep(TIDY)

    def sent(self):
        """{"agent": its name, "sent": [{id, words, at, state, reply, link}]}, the newest last. `state`: waiting, done, asks or answered."""
        messages = self.listed()
        self.ask(messages)
        return {"agent": NAME, "sent": [self.shown(m, n) for n, m in enumerate(messages)]}

    def ask(self, messages):
        if not self.asking.acquire(blocking=False):
            return  # another request is at it: what is known will do
        try:
            now = time.monotonic()
            self.replies = {m["id"]: self.replies.get(m["id"], {"got": None, "asked": None}) for m in messages if m["id"]}
            due = [r for r in reversed(self.replies.items()) if not settled(r[1]["got"]) and (r[1]["asked"] is None or now - r[1]["asked"] >= AGAIN)]
            for number, reply in sorted(due, key=lambda r: r[1]["asked"] is not None)[:BATCH]:  # never asked first, then the newest
                reply["asked"] = now
                try:
                    got = self.look(number)
                except (OSError, http.client.HTTPException):
                    self.down = True
                    break  # the others would only wait as long
                self.down = got is None
                reply["got"] = got or reply["got"]
        finally:
            self.asking.release()

    def look(self, number):
        """What the dashboard says became of it, or None."""
        there = http.client.HTTPConnection("127.0.0.1", self.port, timeout=LOOK)
        try:
            there.request("GET", f"/api/capture?id={number}")
            reply = there.getresponse()
            if reply.status != 200:
                return None
            got = json.loads(reply.read(100000))
            return got if isinstance(got, dict) else None
        except ValueError:
            return None
        finally:
            there.close()

    def shown(self, m, n):
        number, young = m["id"], time.time() - m["at"] < SLOW
        got = self.replies.get(number, {}).get("got")
        sorting = "Sorting it: a few minutes"
        state, text, link = "waiting", sorting, None
        if not number:
            state, text = "done", "Sent"
        elif got is None:
            text = f"Can't ask {NAME} now" if self.down else sorting if young else "Sent"  # "Sent": its turn to be asked hasn't come
        elif got.get("answer"):
            state, text = "answered", got["answer"]
        elif got.get("closed"):  # nothing more to wait for, but still asked: its log line may be a moment behind
            state, text = "done", got["closed"]
        elif got.get("answering"):
            text = "Looking it up"
            if time.time() - m["at"] >= UNANSWERED:
                text, link = "No answer came. It is still in Todoist.", opened(number)
        elif got.get("look"):  # the agent isn't sure; its question may be a moment behind the label
            if got.get("asks") or not young:
                state, text = "asks", got.get("asks") or got.get("text")
                link = opened(number)
        elif got.get("sorted"):
            state, text = "done", got.get("text")
        elif not young:
            text = "Not sorted yet: still in the Inbox"
        text = str(text or "")
        if unsaved.told(text):  # the whole of it, before it is shortened
            text, link = "There is a reply. Read it in Todoist.", opened(number) if number else None
        return {"id": number or f"n{n}", "words": m["words"], "at": m["at"], "state": state, "reply": text[:LONGEST], "link": link}


def opened(number):
    return {"url": LINK + number, "words": "Open it in Todoist"}


def settled(got):
    """Nothing more will come of it."""
    return bool(got) and bool(got.get("answer") or (got.get("sorted") and not got.get("look") and not got.get("answering")))
