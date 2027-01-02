"""Hermes's mail for the phone's page: the Review's list, the senders to leave and the learned rules, from its dashboard, and what is pressed on
them. Mail is private, so nothing here is written down or logged: the list is read when the page shows it and handed on, and only the number of
lines is kept, in memory, and of a press a hash and Hermes's reply, for some minutes. Only the fields named here go on, and words that look
like a value which may not be saved don't."""
import hashlib
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

from adapters import jobs_dashboard
from adapters.jobs_dashboard import OPENER, SAME, clean

AGAIN = 300  # seconds before the number is asked anew: each reading also has Hermes look at the review tasks
PATIENCE, PRESS, MOST = 30, 180, 4_000_000  # seconds a reading may take, a press (Hermes asks Gmail once per email), bytes of a reply
LOOKS = ("titles", "labels")  # presses that only read
ID = re.compile(r"[\w.@:-]{1,120}")
ACTIONS = ("archive", "trash", "task", "keep", "ok", "restore", "drop", "undo")
WHEN = ("hour", "day", "week", "month", "back")
BUCKET = ("archive", "delete", "flag", "keep")
RANK = {"now": 0, "know": 1, "routine": 2}
DOWN = "Not done. Hermes's dashboard is down."
UNSURE = "No answer from Hermes, so it may have been done. Look again."


def link(url):
    """An https address; the page opens it only if it is the mail's own (`mailLink` of screens/task-list/mail-lib.js)."""
    return url if str(url or "").startswith("https://") else ""


def item(i, group):
    unsub = i.get("unsub") or {}
    url = str(unsub.get("url") or "")
    return {"id": str(i["id"]), "group": group, **{k: clean(i.get(k)) for k in ("title", "summary", "why", "sender", "detail")},
            **{k: str(i.get(k) or "") for k in ("added", "sent", "rec", "level", "addr", "type")}, "link": link(i.get("link")),
            "labels": [str(x) for x in i.get("labels") or []],
            **({"unsub": {"kind": str(unsub.get("kind") or ""), "url": url if url.startswith(("https:", "mailto:")) else "",
                          "done": bool(unsub.get("done"))}} if unsub else {})}


def request(url, path, body=None, method=None, patience=PATIENCE):
    """(code, what came back as a dict). Raises where there is no answer to read."""
    asked = urllib.request.Request(url.rstrip("/") + path, None if body is None else json.dumps(body).encode(),
                                   {"Content-Type": "application/json", "X-Dash": "1"}, method=method)
    try:
        with OPENER.open(asked, timeout=patience) as reply:
            return reply.status, json.loads(reply.read(MOST))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read(10000))


def review(url, kind):
    code, data = request(url, f"/api/review?kind={kind}")
    if code != 200:
        raise ValueError(f"HTTP {code}")
    return data, [item(i, g["group"]) for g in data["groups"] for i in g["items"]]


def email(url):
    data, items = review(url, "email")
    asleep = {str(k): v for k, v in (data.get("asleep") or {}).items() if type(v) in (int, float)}
    n = data.get("archived_today")
    return {"items": items, "asleep": asleep, "archived_today": n if type(n) is int else None}


def at(i):
    try:
        return datetime.fromisoformat((i["sent"] or i["added"]).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0


def lines(items, asleep={}):
    """How many lines the list has: `build()` of screens/task-list/mail-lib.js, which groups them, counted (tests/test_phone_mail.py).
    A line is put off while every email on it is (`asleep`: {id: until, ms})."""
    items = sorted(items, key=lambda i: (RANK.get(i["level"], 2), -at(i)))
    by, cards, dated, now = {}, [], {}, time.time() * 1000
    for i in items:
        if i["group"] == "dated":
            cards.append([i])
            dated[i["id"]] = cards[-1]
    for i in items:
        if i["group"] == "dated":
            continue
        if "dated:" + i["id"] in dated:
            dated["dated:" + i["id"]].append(i)
            continue
        subject = re.sub(r"[^a-z]+", " ", re.sub(r"^ *((re|fw|fwd) *: *)+", "", i["title"].lower())).strip()
        keys = ["thread " + i["link"]]
        if i["addr"] and subject:
            keys.append(f"subject {i['addr']} {subject}")
        if i["addr"] and i["level"] == "routine":
            keys.append(f"routine {i['addr']} {i['rec']}")
        card = next((by[k] for k in keys if k in by), None)
        if card is None:
            cards.append(card := [])
        card.append(i)
        for k in keys:
            by.setdefault(k, card)
    return sum(any(asleep.get(i["id"], 0) <= now for i in card) for card in cards)


def waiting(mail):
    return lines(mail["items"], mail["asleep"])


class Mail:
    def __init__(self, url):
        self.url, self.lock, self.asked, self.n = url, threading.Lock(), None, None
        self.pressing, self.done = threading.Lock(), {}

    def count(self):
        """The number beside "Mail", at once, from what was read last; None until something was."""
        with self.lock:
            if self.asked is None or time.monotonic() - self.asked >= AGAIN:
                self.asked = time.monotonic()
                threading.Thread(target=self.look, daemon=True).start()
        return None if self.n is None else {"n": self.n}

    def look(self):
        try:
            self.n = waiting(email(self.url))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException) as e:
            print(f"the mail wasn't counted: {type(e).__name__}", flush=True)  # the type only

    def read(self):
        """The list as it is now: (code, it)."""
        try:
            mail = email(self.url)
            leave = review(self.url, "unsub")[1]
            code, data = request(self.url, "/api/rules")
            if code != 200:
                raise ValueError(f"HTTP {code}")
            rules = [{**{k: clean(r.get(k)) for k in ("subject_contains", "example")},
                      **{k: str(r.get(k) or "") for k in ("id", "addr", "bucket", "added")}} for r in data["rules"]]
        except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException) as e:
            print(f"the mail wasn't read: {type(e).__name__}", flush=True)
            return 502, {"ok": False, "text": "Can't read your mail from Hermes now."}
        self.n = waiting(mail)
        return 200, {**mail, "leave": [{k: i[k] for k in ("id", "title", "link", "addr")} for i in leave], "rules": rules}

    def press(self, given):
        """A button on the phone's page: (code, reply). `given["press"]` is the page's own name for it, the same when it is sent again."""
        name = given.get("press")
        if not (isinstance(name, str) and 0 < len(name) <= 80):
            return 400, {"ok": False, "text": "That isn't a button."}
        asked = hashlib.sha256(json.dumps({k: v for k, v in given.items() if k != "press"}, sort_keys=True).encode()).hexdigest()
        with self.pressing:
            self.done = {k: v for k, v in self.done.items() if time.monotonic() - v[2] < SAME}
            if name in self.done and self.done[name][0] == asked:
                return self.done[name][1]
            answer = self.send(given)
            if answer[0] == 200 and given["do"] not in LOOKS:  # their replies have mail in them, and may be asked twice
                self.done[name] = asked, answer, time.monotonic()
                with self.lock:
                    self.asked = None  # counted anew at the next look
        return answer

    def send(self, given):
        do, ident, ids, action = (given.get(k) for k in ("do", "id", "ids", "action"))
        one = isinstance(ident, str) and ID.fullmatch(ident)
        many = isinstance(ids, list) and 0 < len(ids) <= 500 and all(isinstance(i, str) and ID.fullmatch(i) for i in ids)
        method = None
        if do == "act" and many and action in ACTIONS:
            path, body = "/api/review", {"kind": "email", "ids": ids, "action": action}
        elif do == "correct" and many:
            path, body = "/api/review", {"kind": "email", "ids": ids, "action": "correct"}
        elif do == "unsubscribe" and one:
            path, body = "/api/review", {"kind": "email", "id": ident, "action": "unsub"}
        elif do == "leave" and one and action in ("done", "skip"):
            path, body = "/api/review", {"kind": "unsub", "id": ident, "action": action}
        elif do == "titles" and one:
            path, body = f"/api/rules?id={ident}", None
        elif do == "rule" and one and action in ACTIONS and (given.get("subject") is None or isinstance(given["subject"], str) and len(given["subject"]) <= 120):
            path, body = "/api/rules", {"id": ident, "action": action, "subject": given.get("subject")}
        elif do == "forget" and isinstance(ident, str) and re.fullmatch(r"[0-9a-f]{6}", ident):
            path, body, method = f"/api/rules/{ident}", None, "DELETE"
        elif do == "labels" and many:
            path, body = f"/api/labels?ids={','.join(ids)}", None
        elif do == "label" and many and isinstance(given.get("label"), str) and 0 < len(given["label"]) <= 225 and isinstance(given.get("on"), bool):
            path, body = "/api/labels", {"ids": ids, "label": given["label"], "on": given["on"]}
        elif do == "snooze" and many and given.get("when") in WHEN:
            path, body = "/api/mail/snooze", {"ids": ids, "when": given["when"]}
        elif do == "check":
            path, body = "/api/triage-now", {}
        else:
            return 400, {"ok": False, "text": "That isn't a button."}
        try:
            code, data = request(self.url, path, body, method, PRESS)
            errors = [str(data["error"])] if data.get("error") else [str(e) for e in data.get("errors") or []]
            more = {k: data[k] for k in ("failed", "tasks", "labels", "on", "titles") if k in data}
        except urllib.error.URLError as e:
            down = isinstance(e.reason, ConnectionRefusedError)
            return (502, {"ok": False, "text": DOWN}) if down else (504, {"ok": False, "text": UNSURE})
        except (OSError, ValueError, AttributeError, TypeError, http.client.HTTPException):
            return 504, {"ok": False, "text": UNSURE}
        if code == 200 and not errors:
            return 200, {"ok": True, "text": "", **more}
        text = jobs_dashboard.BARE.sub("…", clean("; ".join(errors)))[:jobs_dashboard.CUT]
        return code if code != 200 else 502, {"ok": False, "text": text or jobs_dashboard.NOT_DONE, **more}
