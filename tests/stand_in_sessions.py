"""Another session app in the place of `tools/sessions.py` (tests/test_sessions_swap.py): the same functions, with no Herdr, no `hc` and nothing in
Claude's folders. A session has a seat, a file in ~/deck/seats, and what was said in it is ~/deck/said/ID.txt, a line of JSON for each turn.
The test plays the session: `turn` is it saying something, `leave` is it ending."""
import datetime
import glob
import json
import os
import re
import time

DECK = os.path.expanduser("~/deck")


class Stop(Exception):
    pass


def run(argv, timeout=60, given=None):  # `task-session` reaches the server with it
    import subprocess
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, input=given)
    if r.returncode:
        raise Stop(f"{argv[0]} failed: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


def _put(path, words, how="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, how) as f:
        f.write(json.dumps(words) + "\n")


def turn(sid, who, words, folder=None):
    _put(f"{DECK}/said/{sid}.txt", {"who": who, "words": words, "at": time.time(), "folder": folder}, "a")


def leave(sid):
    os.remove(f"{DECK}/seats/{next(t['address'] for t in terminals() if t['sid'] == sid)}.json")


# --- terminals

def own_terminal():
    return os.environ.get("DECK_SEAT")


def terminal(address, wait=60):
    with open(f"{DECK}/seats/{address}.json") as f:
        return json.load(f)


def terminals(wait=60):
    return [terminal(os.path.basename(p)[:-5]) for p in sorted(glob.glob(f"{DECK}/seats/*.json"))]


def live_terminal(address):
    return next((t for t in terminals() if t["address"] == address), None)


def state_of(t):
    return t["mood"]


def pid_of(t):
    return (t or {}).get("sid")  # this app has no processes: what it is known by does


def argv_of(t):
    return (t or {}).get("argv") or []


def runs_claude(t):
    return bool(t)


def label(address, *pairs):
    t = terminal(address)
    t["labels"].update(p.split("=", 1) for p in pairs)
    _put(f"{DECK}/seats/{address}.json", t)


def send(address, text):
    turn(terminal(address)["sid"], "person", text)


def screen(address):
    return ""  # nothing to read: no dialog


def quiet(address):
    pass


def input_free(address):
    return True


def send_if(state, address, text, timeout=20):
    send(address, text)


def press(address, key):
    raise Stop("the deck has no keys")


def send_to_dialog(address, text):
    raise Stop("the deck has no dialogs")


def send_and_wait(address, text):
    send(address, text)


def wait_until_free(address):
    pass


def to_send(address, text):
    return f'deck say {address} "{text}"'


def to_watch(names):
    return f"The deck tells you when one of these ends: {', '.join(names)}."


# --- its window

def show(address):
    if begun(terminal(address)):
        label(address, "tab=yes", "opened=1")
    _put(f"{DECK}/shown", address, "a")


def new_tab(name, folder, argv, focus=True):
    address = f"seat{len(glob.glob(f'{DECK}/seats/*')) + 1}"
    own, words = argv[:argv.index("--")] if "--" in argv else argv, argv[argv.index("--") + 1:] if "--" in argv else []
    sid = next(own[i + 1] for i, a in enumerate(own) if a in ("--session-id", "--resume"))
    _put(f"{DECK}/seats/{address}.json", {"address": address, "sid": sid, "name": name, "folder": folder, "argv": argv, "labels": {}, "mood": "idle", "created_ms": time.time() * 1000})
    for w in words:
        turn(sid, "person", w, folder)
    return address


def start_hidden(name, folder, argv):
    address = new_tab(name, folder, argv)
    label(address, f"begun={name}", "tab=no")
    return address


def begun(t):
    return t["sid"] if "begun" in t["labels"] else None


def opened(t):
    return "opened" in t["labels"]


def tab_of(address):
    return None if terminal(address)["labels"].get("tab") == "no" else {"id": address, "active": False}


def in_sight(address):
    label(address, "tab=yes")


def close_tab(address):
    os.remove(f"{DECK}/seats/{address}.json")


# --- which sessions run

def alive(pid):
    return any(t["sid"] == pid for t in terminals())


def running(sid):
    t = next((t for t in terminals() if t["sid"] == sid), None)
    return bool(t), t


def running_ids():
    return {t["sid"] for t in terminals()}


def being_written():
    return False


def running_now():
    return {t["sid"]: [t["sid"]] for t in terminals()}, False


def open_now():
    return {t["sid"]: {"open": True, "elsewhere": None, "status": t["mood"], "at": [t["address"]]} for t in terminals()}


def folder_of(sid):
    return next((t["folder"] for t in terminals() if t["sid"] == sid), None)


def firing_claude():
    return os.environ.get("DECK_SEAT")


# --- what was said in one

def is_id(text):
    return bool(re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", text))


def mine():
    return None


def trouble():
    return None


def stamp(path):
    return os.stat(path).st_mtime_ns


def changed(path):
    return os.path.getmtime(path)


def cache_end(sid):
    return None


def history(sid):
    path = f"{DECK}/said/{sid}.txt"
    return path if os.path.exists(path) else None


def histories(helpers=False):
    return glob.glob(f"{DECK}/said/*.txt")


def session_of(path):
    return os.path.basename(path)[:-4]


def transcript(sid):
    return bool(history(sid))


def began_shared(sid):
    return False  # the deck has no Front desk button


def last_typed(sid):
    return next((" ".join(t["words"].split()) for t in reversed(_turns(history(sid), 0)) if t["who"] == "person"), "") if history(sid) else ""


def records(chunk):
    for line in chunk.split(b"\n"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            yield d


def local_time(stamp):
    return datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().isoformat()[:16]


def _turns(path, start=0):
    with open(path, "rb") as f:
        f.seek(start)
        return list(records(f.read()))


def scan(path, start, vault, tops=("areas",)):
    return False, set(), {"own"}


def read_session(path, vault, owner, old=None, tops=("areas",)):
    turns = _turns(path)
    return {"sid": session_of(path), "cwd": turns[0]["folder"] or "", "size": os.path.getsize(path), "title": turns[0]["words"][:80], "custom": None,
            "last": datetime.datetime.fromtimestamp(turns[-1]["at"]).isoformat()[:16], "private": False, "edited": [], "typed": ["own"], "empty": False, "command": None, "arg": "",
            "task": None, "note_folder": None, "printed": False, "scheduled": False, "helper": False, "front_desk": False}


def spot(sid):
    path = history(sid) if sid else None
    return sid, os.path.getsize(path) if path else 0


def heard(path, start, mark):
    turns, mark = _turns(path, start), " ".join(mark.split())
    at = next((i for i, t in enumerate(turns) if t["who"] == "person" and mark in " ".join(t["words"].split())), None)
    said = next((t for t in turns[at + 1:] if t["who"] == "agent"), None) if at is not None else None
    return at is not None, said and said["words"], said and said["at"]


def ending(t):
    turns = _turns(history(t["sid"]), 0) if history(t["sid"]) else []
    return t["sid"], [{"who": {"agent": "ai", "person": "own"}.get(x["who"], "hc"), "id": str(n), "text": x["words"], "ends": True, "error": False} for n, x in enumerate(turns)]


def edits(path, words):
    return iter(())
