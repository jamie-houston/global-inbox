"""Hermes's jobs for a screen, from its dashboard's `GET /api/jobs`: the phone's page asks on the server itself, the Mac's
Overview through `gi jobs`. Only the fields named here leave this file, and words that look like a value which may not be saved don't.
What is read stays in memory.
Run now, Off, Turn on again and How often go the same way (`send`): the dashboard decides whether the job has that button, and what is said is what it
answered."""
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.request

from core import often, unsaved

PATH = "/api/jobs"
AGAIN = 60  # seconds before the dashboard is asked anew
PATIENCE, MOST, CUT = 30, 1_000_000, 120  # seconds and bytes a reading may take, characters of an error
SAID = 300  # characters of a sentence a job's words say
WORDS = ("id", "name", "group", "what", "result", "link", "when")
STATUS = ("ok", "failed", "undelivered", "behind", "off", "new")
DOES = ("run", "pause", "resume", "often")
AT_DESK = ("sent", "tonight", "runs")  # what `core/reviews.py` says of a review
BY = ("you", "hand", "clock")  # who started a job's last run; `hand`: a session or a command
HOW = ("ok", "failed", "stopped", "cancelled")  # how it ended
NOTES = 60  # runs and notes of a job that are passed on
DOING = 30  # seconds for the dashboard to do what a button asks
SAME = 600  # seconds in which a press sent again is the same press and is done once
CANT = "That job has no such button now. Nothing was done."
NOT_DONE = "Not done. Hermes didn't take it."
HIDDEN = "Not shown: it may hold a password or a number"
# what an error may hold that isn't for a screen: a mail or web address, a machine's, a folder with a name in it, a channel's number, a long key
BARE = re.compile(r"\S*(?:@|://|/(?:Users|home)/|\d{9,}|\d+\.\d+\.\d+\.\d+)\S*|(?=[\w-]*\d)[\w-]{20,}")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # no proxy setting can send it elsewhere


def clean(words):
    words = str(words or "")
    return HIDDEN if unsaved.told(words) else words  # the whole of it, before anything is cut off


def ran(item):
    """One earlier run or note: when, its one line, the note's path in the vault, and whether it failed."""
    note = clean(item.get("note"))
    if note == HIDDEN or note.startswith("/") or {"..", "private"} & {part.casefold() for part in note.split("/")}:
        note = ""
    return {"at": item.get("at") if type(item.get("at")) in (int, float) else None, "line": BARE.sub("…", clean(item.get("line")))[:220],
            "note": note, "failed": item.get("failed") is True}


def starts(item):
    """How often it may run and does, with nothing but the parts of `core/often.py` in it. `word`: a job of the Mac's own whose kinds are
    each a button's word, with no time to pick."""
    if not isinstance(item, dict):
        return None
    kinds = [k for k in item.get("kinds") or [] if isinstance(k, str) and k in often.PARTS]
    word = item.get("word") is True
    one = lambda c: (({"kind": c["kind"]} if isinstance(c, dict) and c.get("kind") in kinds else None) if word else often.clean(c))
    return {"kinds": kinds, "mins": [m for m in item.get("mins") or [] if type(m) is int], "now": one(item.get("now")), "usual": one(item.get("usual")),
            "usual_line": clean(item.get("usual_line"))[:CUT], **({"only_day": item["only_day"]} if type(item.get("only_day")) is int else {}),
            **({"word": True} if word else {})} if kinds else None


def job(item):
    number = lambda n: n if type(n) in (int, float) else None
    cost = item.get("cost")
    cost = {k: number(cost.get(k)) for k in ("run", "month")} if isinstance(cost, dict) else None
    return {**{k: clean(item.get(k)) for k in WORDS}, "error": BARE.sub("…", clean(item.get("error")))[:CUT], "last": number(item.get("last")),
            "status": item.get("status") if item.get("status") in STATUS else "new", "ai": bool(item.get("ai")),
            "cost": cost if cost and None not in cost.values() else None,
            "press": [do for do in DOES if do in (item.get("press") or [])], "next": number(item.get("next")),
            "before": [ran(r) for r in (item.get("before") or [])[:NOTES] if isinstance(r, dict)],
            **({"desk": item["desk"], "since": number(item.get("since"))} if item.get("desk") in AT_DESK else {}),  # a review pressed here
            **({"price": clean(item["price"])[:CUT]} if item.get("price") else {}),
            **{k: clean(item[k])[:SAID] for k in ("why", "stop", "told") if item.get(k)},
            **({"asks": item["asks"]} if item.get("asks") in ("each run", "when there is something") else {}),
            **({"often": how} if (how := starts(item.get("often"))) else {}),
            **{k: v for k, v in (("running", item.get("running") is True), ("by", item.get("by") if item.get("by") in BY else ""),
                                 ("how", item.get("how") if item.get("how") in HOW else ""),
                                 *((k, number(item.get(k))) for k in ("since", "ended", "usual"))) if v not in (False, "", None)}}


def fetch(url):
    """{at, list} from the dashboard at `url`; raises where it can't be had."""
    with OPENER.open(url.rstrip("/") + PATH, timeout=PATIENCE) as reply:
        data = json.loads(reply.read(MOST))
    return {"at": data["at"], "list": [job(item) for item in data["jobs"]]}


def send(url, ident, do, choice=None, was=None):
    """Ask the dashboard for one press: (code, what to say). `choice` and `was` go with `often`."""
    more = {"often": choice, "was": was} if do == "often" else {}
    asked = urllib.request.Request(url.rstrip("/") + PATH, json.dumps({"name": ident, "do": do, **more}).encode(),
                                   {"Content-Type": "application/json", "X-Dash": "1"}, method="POST")
    try:
        with OPENER.open(asked, timeout=DOING) as reply:
            code, data = reply.status, reply.read(10000)
    except urllib.error.HTTPError as e:
        code, data = e.code, e.read(10000)
    except (OSError, ValueError, http.client.HTTPException) as e:
        if isinstance(getattr(e, "reason", None), ConnectionRefusedError):
            return 502, "Not done. Hermes's dashboard is down."
        return 504, "No answer from Hermes, so it may have been done. Look again."
    try:
        said = clean(json.loads(data)["said" if code == 200 else "error"])[:CUT]
    except (ValueError, KeyError, TypeError):
        return 502, NOT_DONE
    return code, said


class Jobs:
    def __init__(self, url):
        self.url, self.lock, self.asked = url, threading.Lock(), None
        self.got = {"at": None, "failed": False, "list": []}
        self.pressing, self.done = threading.Lock(), {}

    def read(self):
        """What was read last, at once; if that is older than a minute a new reading starts."""
        with self.lock:
            if self.asked is None or time.monotonic() - self.asked >= AGAIN:
                self.asked = time.monotonic()
                threading.Thread(target=self.fetch, daemon=True).start()
            return self.got

    def fetch(self):
        try:
            self.got = {**fetch(self.url), "failed": False}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException) as e:
            print(f"the jobs weren't read: {type(e).__name__}", flush=True)  # the type only
            self.got = {**self.got, "failed": True}

    def press(self, ident, do, press, choice=None, was=None):
        """A button on the phone's page: (code, what to say). Only one that is on the list read last. `press`: the page's own name for this
        press, the same when it is sent again. `choice` and `was` go with `often`."""
        with self.pressing:
            self.done = {k: v for k, v in self.done.items() if time.monotonic() - v[2] < SAME}
            if press in self.done:
                asked, answer, _ = self.done[press]
                return answer if asked == (ident, do, choice, was) else (409, CANT)
            if not any(j["id"] == ident and do in j["press"] for j in self.got["list"]):
                return 409, CANT
            answer = send(self.url, ident, do, choice, was)
            self.done = {k: v for k, v in self.done.items() if v[0][0] != ident}  # what was said of this job before no longer holds
            if answer[0] != 504:  # no answer: sent again, the dashboard says what it knows
                self.done[press] = (ident, do, choice, was), answer, time.monotonic()
            self.fetch()  # read before we answer, so the page's next list has the change
            return answer
