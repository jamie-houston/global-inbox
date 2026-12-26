"""Your tasks, for the phone's page. For now they are Todoist's, which Hermes on the same server has:
its dashboard says what is open, as `what-now.py board` prints it. `gi`, the user the page runs as, gets no key by this.
What is read stays in memory: never in the record or a file, so it reaches no other machine and no backup. Only what is named here leaves this
file, every other field is dropped. Another list is another file here with the same `read` and `press`.
A button is one of a fixed list of words, on an id that is in the last list read, and only a word that fits that task
(`core/one_view.py`). The dashboard is asked to do it; what it asks Todoist is `todoist-ops.py`'s."""
import datetime
import http.client
import json
import re
import sys
import threading
import time

from adapters.capture_dashboard import LINK
from core import one_view, unsaved

FIELDS = ("under", "area", "context", "minutes", "priority", "due", "deadline", "step", "recurring", "asleep")  # beside id, title, state, request
SECRET = "A task to read in Todoist"  # for a title that looks like a password or account number
OPEN = "Open in Todoist"
SNOOZE = ("hour", "day", "week", "month")
CONTINUE = re.compile(r"(?m)^Continue: \S")  # as `task-session` writes it on a task
PRIVATE = re.compile(r"(?i)\bprivate(/|%2f)")  # a note under private/
AGAIN = 60  # seconds before the dashboard is asked anew
PATIENCE, MOST = 30, 5_000_000  # seconds and bytes a reading may take
DOING = 30  # seconds for the dashboard to do what a button asks
REMEMBERED = 200  # presses that were done, so that one sent twice is done once
GONE = "That task isn't in the list any more. Nothing was changed."
CANT = "That can't be done to this task. Nothing was changed."


def day(words):
    """The date these words are, or None: only YYYY-MM-DD."""
    try:
        return words if datetime.date.fromisoformat(words).isoformat() == words else None
    except ValueError:
        return None


def asked(t, do, value, today):
    """(the dashboard's path, what it is sent) for one of the words on a task, or None if the value doesn't fit."""
    ident = t["id"]
    if t.get("request"):
        return None if value else ("/api/request", {"id": ident.removeprefix("t"), "action": do})
    if do == "done":  # `value`: the date a recurring task showed, so it is closed for that date and no other
        if t.get("recurring"):
            return ("/api/tasks/close", {"id": ident, "was": value}) if day(value) and value == (t.get("due") or t.get("repeats_on")) else None
        return None if value else ("/api/tasks/done", {"id": ident})
    if do in ("doing", "off"):
        return None if value else ("/api/tasks/move", {"id": ident, "to": "doing" if do == "doing" else "todo"})
    if do == "snooze":
        return ("/api/tasks/snooze", {"id": ident, "when": value}) if value in SNOOZE else None
    if do == "back":
        return None if value else ("/api/tasks/back", {"id": ident})
    if do == "backlog":
        return None if value else ("/api/tasks/not-now", {"id": ident})
    if do == "wait":
        return ("/api/tasks/waiting", {"id": ident, "date": value}) if day(value) and value >= today else None
    if do == "due":
        fits = value in ("today", "tomorrow", "week", "none") or day(value) and value >= today
        return ("/api/tasks/set", {"id": ident, "what": "due", "value": value}) if fits else None
    if do == "context":
        return ("/api/tasks/set", {"id": ident, "what": "context", "value": value}) if value in one_view.PLACES else None
    return None


def clean(words):
    return SECRET if unsaved.told(str(words)) else str(words)


def task(item, state):
    out = {"id": str(item["id"]), "title": clean(item["title"]), "state": state, **{k: item.get(k) for k in FIELDS}}
    if item.get("repeats_on"):  # a repeating task in the backlog: the date it isn't shown with
        out["repeats_on"] = item["repeats_on"]
    if item.get("request"):  # a family request, and from whom
        out["request"] = clean(item["request"])
    if CONTINUE.search(item.get("description") or "") and not PRIVATE.search(f"{item['title']}\n{item['description']}"):
        out["session"] = True  # that one is on it, never which: the line itself stays here
    return out


def listed(board):
    """The open tasks in rank order."""
    found = [(item.get("n", 0), state, item) for state, items in board["columns"].items() if state != "done" for item in items]
    return [task(item, state) for _, state, item in sorted(found, key=lambda x: x[0])]


def reason(data):
    """What `todoist-ops.py` said was wrong, without its ids, or None. Its words come inside the dashboard's `error`."""
    try:
        error = str(json.loads(data)["error"])
        error = str(json.loads(error.strip().splitlines()[-1])["error"])
    except (ValueError, KeyError, TypeError, IndexError):
        return None
    if unsaved.told(error):  # the whole of it, before anything is cut off
        return None
    return re.sub(r"^t?(?=[A-Za-z]*[0-9])[A-Za-z0-9]{6,}: ", "", error)[:160]


class Tasks:
    def __init__(self, port):
        self.port, self.lock = int(port), threading.Lock()
        self.got = {"at": None, "failed": False, "today": None, "notes": {}, "areas": {}, "list": []}
        self.asked, self.reading = None, False
        self.started, self.taken = 0, 0  # readings are numbered: one that began before the list was last changed doesn't replace it
        self.pressing, self.done = threading.Lock(), {}  # one button at a time; press -> what it asked

    def read(self):
        """What was read last, at once; if that is older than a minute a new reading starts. `at`: when it was read, or None."""
        with self.lock:
            if not self.reading and (self.asked is None or time.monotonic() - self.asked >= AGAIN):
                threading.Thread(target=self.fetch, args=(self.begin(),), daemon=True).start()
            return {**self.got, "reading": self.reading, "link": LINK, "words": OPEN}

    def begin(self):
        """The number of a new reading. Called with `lock` held."""
        self.reading, self.asked, self.started = True, time.monotonic(), self.started + 1
        return self.started

    def fetch(self, number):
        there = http.client.HTTPConnection("127.0.0.1", self.port, timeout=PATIENCE)  # not urllib: no proxy setting can send it elsewhere
        got = {"failed": True}
        try:
            there.request("GET", "/api/board")
            reply = there.getresponse()
            if reply.status != 200:
                raise ValueError(reply.status)
            board = json.loads(reply.read(MOST))
            got = {"at": time.time(), "failed": False, "today": board.get("today") or datetime.date.today().isoformat(),
                   "notes": {str(k): bool(v) for k, v in (board.get("notes") or {}).items()},
                   "areas": {str(k): str(v).lower() for k, v in (board.get("areas") or {}).items()}, "list": listed(board)}
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"the tasks weren't read: {type(e).__name__}", file=sys.stderr, flush=True)  # the type only: no words
        finally:
            there.close()
            with self.lock:
                if number > self.taken:
                    self.got, self.taken = {**self.got, **got}, number  # a reading that failed leaves the last list
                if number == self.started:
                    self.reading = False

    def press(self, ident, do, value, press):
        """A button on a task: (code, what to say). `press`: the page's own name for this press, the same when it is sent again."""
        with self.pressing:
            if press in self.done:
                return (200, "Done.") if self.done[press] == (ident, do, value) else (409, CANT)
            with self.lock:
                t = next((t for t in self.got["list"] if t["id"] == ident), None)
                today = self.got["today"]
            if not t:
                return 409, GONE
            what = do in one_view.buttons(t, time.time()) and asked(t, do, value, today)
            if not what:
                return 409, CANT
            code, text = self.send(*what)
            if code != 200:
                return code, text
            self.done[press] = (ident, do, value)
            while len(self.done) > REMEMBERED:
                del self.done[next(iter(self.done))]
            with self.lock:  # the list is read anew before we answer, so the next one the page gets has the change
                if do in ("done", "cant"):  # gone even if that reading fails
                    self.got = {**self.got, "list": [x for x in self.got["list"] if x["id"] != ident]}
                self.taken = self.started
                number = self.begin()
            self.fetch(number)
            return 200, "Done."

    def send(self, path, body):
        """Ask the dashboard: (200, "") or (code, why not, as the page shows it)."""
        there = http.client.HTTPConnection("127.0.0.1", self.port, timeout=DOING)
        try:
            try:
                there.connect()
            except OSError:
                return 502, "Not done. Hermes's dashboard is down."
            there.request("POST", path, json.dumps(body).encode(), {"Content-Type": "application/json", "X-Dash": "1"})
            reply = there.getresponse()
            if reply.status == 200:
                return 200, ""
            why = reason(reply.read(10000))
        except (OSError, http.client.HTTPException):
            return 504, "No answer from Hermes, so it may have been done. Look again."
        finally:
            there.close()
        print(f"a button wasn't taken: {reply.status}", file=sys.stderr, flush=True)  # the code only: the reply may have words
        return 502, f"Not done: {why}" if why else "Not done. Hermes didn't take it."
