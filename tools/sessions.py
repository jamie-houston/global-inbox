"""The sessions the user sits in: list, find, open, message, label and close one, and read what was said in it. The one file that runs `hc`
and Herdr and reads what Claude keeps of its sessions. What Devin keeps of its own is read by `sessions_devin.py`, only through this one. `task-session` uses it, and `speed-facts` for where the histories are.
Another session app is another file with these functions: `tests/stand_in_sessions.py` is one, and `tests/test_sessions_swap.py` runs `task-session` on it.

A terminal is a dict as `hc get` gives it: address, name, labels, argv (what it was started with), created_ms, parent, die_with_parent. What
runs in it is asked with `state_of`, `pid_of` and `argv_of`. A session is known by its id, and what was said in it by a path. Claude's id is a
UUID, chosen before it starts; Devin picks its own, such as `copper-college`."""
import contextlib
import datetime
import glob
import json
import os
import pty
import re
import select
import subprocess
import sys
import time

sys.path.insert(1, os.path.dirname(os.path.realpath(__file__)))
import sessions_devin as devin

SESSIONS = os.path.expanduser("~/.claude/sessions")  # a file for each Claude process
PROJECTS = os.path.expanduser("~/.claude/projects")  # what was said, a file for each session
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
FOCUS = not os.environ.get("TASK_SESSION_NO_FOCUS")  # set it to test without moving the window


class Stop(Exception):
    """Something the user should be told; nothing went further."""


def run(argv, timeout=60, given=None):
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, input=given)
    if r.returncode:
        raise Stop(f"{argv[0]} failed: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


def _read(path):
    with open(path) as f:
        return f.read()


# --- terminals --------------------------------------------------------------

def own_terminal():
    """The address of the terminal this runs in, or None."""
    return os.environ.get("HC_TERMINAL_ID")


def terminal(address, wait=60):
    return json.loads(run(["hc", "get", address, "--json"], timeout=wait))


def terminals(wait=60):
    live = json.loads(run(["hc", "ls", "--json"], timeout=wait))["terminals"]
    return [terminal(t["address"], wait) for t in live if t["state"] == "live"]


def live_terminal(address):
    return next((t for t in terminals() if t["address"] == address), None)


def state_of(term):
    return (term.get("status") or {}).get("state")


def pid_of(t):
    return ((t or {}).get("foreground") or {}).get("pid")


def argv_of(t):
    """What runs in it now."""
    return ((t or {}).get("foreground") or {}).get("argv") or []


def runs_claude(t):
    """Is an AI's session in it, so that what is typed there is not run as a command?"""
    return os.path.basename((argv_of(t) or [""])[0]) in ("claude", "devin")


def label(address, *pairs):
    """`pairs`: "name=value" each; without a value the label goes."""
    run(["hc", "label", address, *pairs])


def send(address, text):
    """Type it in and press enter. Refused by a terminal that is at a dialog."""
    run(["hc", "send", address, text], timeout=200)


def send_if(state, address, text, timeout=20):
    """As `send`, but only while it is in this state, as far as hc can tell: it knows `--if` for idle and working only. For another state the caller
    has just looked; hc itself still refuses a terminal that is at a dialog."""
    run(["hc", "send", *(["--if", state] if state in ("idle", "working") else []), address, text], timeout=timeout)


def screen(address):
    """What its window shows now, nothing of what scrolled away."""
    return run(["hc", "read", address], timeout=20)


def line_free(painted):
    """Is Claude's input line there, with nothing typed in it? `painted`: the window with its colours, as what is grey there is only Claude's own suggestion."""
    rows = painted.replace("\r", "").split("\n")
    rules = [i for i, l in enumerate(rows) if re.sub(r"\x1b\[[^a-zA-Z]*[a-zA-Z]", "", l).startswith("─" * 8)][-2:]
    if len(rules) < 2:
        return False
    grey, turned, chars = False, False, []
    for codes, other, c in re.findall(r"\x1b\[([\d;:]*)m|(\x1b\[[^a-zA-Z]*[a-zA-Z])|(.)", "\n".join(rows[rules[0] + 1:rules[1]]), re.S):
        if c:
            chars.append((c, grey, turned))
        elif not other:
            codes = re.sub(r"[34]8;(2;\d*;\d*;\d*|5;\d*)", "", codes).split(";")  # a colour's own numbers
            for n in codes if any(codes) else ["0"]:
                grey = n == "2" or grey and n not in ("0", "22")
                turned = n == "7" or turned and n not in ("0", "27")
    typed = [c for i, (c, g, t) in enumerate(chars) if not c.isspace() and not g and not (t and chars[i + 1:] and chars[i + 1][1])]  # the cursor on its first letter
    return typed == ["❯"]


def input_free(address):
    """Can words be typed there without joining a half-typed line, or landing in a menu? Only watched: no key, no other size. In doubt, no."""
    ours, its = pty.openpty()
    watch, out, until = None, b"", time.monotonic() + 3
    try:
        watch = subprocess.Popen(["hc", "attach", "--observe", address], stdin=its, stdout=its, stderr=its, start_new_session=True)
        while time.monotonic() < until:
            if select.select([ours], [], [], 0.1)[0]:
                got = os.read(ours, 65536)
                if b"\x1b[c" in got:
                    os.write(ours, b"\x1b[?62c")  # it asks what it is shown on, and waits for that
                out += got
            elif line_free(out.decode(errors="replace")):
                return True
            elif len(out) > 500:  # all of it is there
                return False
    except OSError:
        pass
    finally:
        if watch:
            watch.kill()
            watch.wait()
        os.close(ours)
        os.close(its)
    return False


def quiet(address):
    """Come back once nobody types in it. Else hc holds a key back until then, for seconds, and types it into whatever stands there by that time,
    also when this command gave up on it. No keys at all wait the same way and type nothing."""
    ask = {"jsonrpc": "2.0", "id": 1, "method": "terminal.keys", "params": {"terminal": address, "keys": []}}
    if '"result"' not in run(["hc", "connect"], timeout=20, given=json.dumps(ask) + "\n"):
        raise Stop("hc did not say whether somebody is typing there")


def press(address, key):
    """One key, into whatever stands there."""
    run(["hc", "keys", address, key], timeout=20)


def send_to_dialog(address, text):
    """As `send`, but into the dialog it is at. Not held back for long: another dialog may stand there by then. One that is given up on is never typed."""
    run(["hc", "send", "--force", address, text], timeout=3)


def send_and_wait(address, text):
    """As `send`, and come back once the session is done with it."""
    run(["hc", "send", address, text, "--wait", "--timeout", "180"], timeout=300)


def wait_until_free(address):
    run(["hc", "wait", address, "--timeout", "90", "--json"], timeout=120)


def to_send(address, text):
    """The command with which a session types this into another one, for in a message to it."""
    return f'hc send {address} "{text}"'


def to_watch(names):
    """What a session is told that has to know when these get stuck or exit."""
    return (f"hc will not tell you when these get stuck or exit, so run `hc wait <name> --timeout 600` in "
            f"the background for each, and again after a timeout: {', '.join(names)}.")


# --- its window -------------------------------------------------------------

def herdr(command, **args):
    out = run(["herdr-app", "do", command, *[x for k, v in args.items() for x in (f"--{k}", v)]])
    return json.loads(out)


def pane_of(terminal):
    for space in json.loads(run(["herdr-app", "ls"]))["spaces"]:
        for tab in space["tabs"]:
            for t in tab["terminals"]:
                if t["terminal"] == terminal:
                    return t["pane"]
    return None


# A session that Start began without a tab has two labels: STARTED, which holds what its tab is called, and OPENED once the person opened it.
STARTED, OPENED = "overview", "overview-opened"


def start_hidden(name, folder, argv):
    """Start it without a tab. -> its terminal. `show` and `in_sight` give it one, and it goes on when what started it ends."""
    own = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:20] or "session"
    return json.loads(run(["hc", "run", "--bg", "--no-parent", "--json", "--name", f"{own}-{os.urandom(3).hex()}", "--cwd", folder,
                           "--label", f"{STARTED}={' '.join(name.split())[:40]}", *argv]))["address"]


def begun(t):
    """The id of the session that `start_hidden` began in this terminal, or None."""
    argv = t.get("argv") or []
    own = argv[:argv.index("--")] if "--" in argv else argv
    return own[own.index("--session-id") + 1] if STARTED in (t.get("labels") or {}) and "--session-id" in own[:-1] else None


def opened(t):
    """Did the person open this one? Then only they close it."""
    return OPENED in (t.get("labels") or {})


def called(address):
    """What the tab of a session that Start began is called, or None for any other terminal."""
    return (terminal(address).get("labels") or {}).get(STARTED)


def tab_of(terminal):
    """The tab this terminal is in, or None."""
    return next((tab for space in json.loads(run(["herdr-app", "ls"]))["spaces"] for tab in space["tabs"]
                 if any(t["terminal"] == terminal for t in tab["terminals"])), None)


def give_tab(terminal, name=None):
    """A tab for one that has none. Herdr calls it after the terminal; `name`: what it is called instead."""
    herdr("terminal.keep", terminal=terminal, place="tab")
    for _ in range(20 if name else 0):  # Herdr answers before the tab is there
        tab = tab_of(terminal)
        if tab:
            herdr("tab.rename", id=tab["id"], name=name)
            return
        time.sleep(0.1)


def in_sight(terminal):
    """A tab for one that is stuck without one. Herdr shows a new tab at once, so the one that was in front is put back there."""
    front = next((tab["id"] for space in json.loads(run(["herdr-app", "ls"]))["spaces"] if space["active"] for tab in space["tabs"] if tab["active"]), None)
    give_tab(terminal, called(terminal))
    if front:
        herdr("tab.select", id=front)


def show(terminal):
    """In front, with a tab if it has none. One that Start began is the person's from then on."""
    name = called(terminal)
    if not pane_of(terminal):
        give_tab(terminal, name)
    if name:
        label(terminal, f"{OPENED}=1")
    if FOCUS:
        herdr("agent.focus", terminal=terminal)


def before_workers(tabs):
    """The place, counted from 1, of the first of these tabs that shows a worker (a session started with `--dispatched`, in its
    own terminal or through `hc attach`); after the last when none does, or the terminals can't be read."""
    try:
        live = terminals()
    except (Stop, subprocess.TimeoutExpired):
        return len(tabs) + 1
    dispatched = lambda argv: "--dispatched" in (argv[:argv.index("--")] if "--" in argv else argv)
    names = {n for t in live if dispatched(t.get("argv") or []) for n in (t.get("name"), t["address"]) if n}
    workers = {t["address"] for t in live
               if t["address"] in names or ((t.get("argv") or [])[-3:-1] == ["hc", "attach"] and t["argv"][-1] in names)}
    return next((i for i, tab in enumerate(tabs, 1) if any(x["terminal"] in workers for x in tab["terminals"])), len(tabs) + 1)


def new_tab(name, folder, argv, focus=True):
    shown = focus and FOCUS
    made = herdr("tab.new", name=name[:40], folder=folder, argv=json.dumps(argv), focus="true" if shown else "false")
    if shown:  # a session the user opens: Herdr puts it beside the tab in front, which would part Overview from the front desk
        try:
            spaces = json.loads(run(["herdr-app", "ls"]))["spaces"]
            others = next([t for t in s["tabs"] if t["id"] != made["tab"]] for s in spaces if any(t["id"] == made["tab"] for t in s["tabs"]))
            herdr("tab.move", id=made["tab"], index=str(before_workers(others)))
        except (Stop, subprocess.TimeoutExpired):
            pass  # the session is open: where its tab is matters less than not opening a second
    return made["terminal"]


def close_tab(terminal):
    """End a terminal and take its tab out of the window."""
    pane = pane_of(terminal)
    if pane:
        herdr("pane.close", pane=pane)
    else:
        run(["hc", "kill", terminal])


# --- Devin's beside Claude's --------------------------------------------------

def is_id(text):
    """Could this be a session's id? Claude's, or Devin's."""
    return bool(UUID.fullmatch(text) or devin.ID.fullmatch(text))


def mine():
    """The id of the Devin session this command runs in, or None: Claude gives its sessions theirs, Devin doesn't."""
    return devin.mine()


def trouble():
    """Why the words of some sessions can't be read now, or None."""
    return devin.trouble()


def stamp(path):
    """A number that changes when more is said there. OSError if it is gone."""
    return devin.stamp(path) if path.startswith(devin.PATH) else os.stat(path).st_mtime_ns


def changed(path):
    """When more was said there last, in seconds. OSError if it is gone."""
    return devin.changed(path) if path.startswith(devin.PATH) else os.path.getmtime(path)


# --- which sessions run -----------------------------------------------------

def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def running(sid):
    """(is the session running, its terminal or None). Two sessions on one id must never happen."""
    pids = {}
    for f in glob.glob(f"{SESSIONS}/*.json"):
        try:
            with open(f) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if d.get("sessionId") == sid and alive(d["pid"]):
            pids[d["pid"]] = d
    pids.update(dict.fromkeys(devin.pids(sid, alive)))
    for t in terminals():
        if pid_of(t) in pids:
            return True, t
        # just launched: it has not registered itself yet
        if sid in " ".join(t.get("argv") or []) and time.time() * 1000 - t["created_ms"] < 20000:
            return True, t
    return bool(pids), None


def running_ids():
    """{session id} of the AI's processes that are there."""
    out = devin.running_ids(alive)
    for path in glob.glob(f"{SESSIONS}/*.json"):
        try:
            d = json.loads(_read(path))
            if alive(d["pid"]):
                out.add(d["sessionId"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def being_written():
    """Is a session's file unreadable and changed just now? Then Claude is writing it, and what it says is missing for the moment."""
    for path in glob.glob(f"{SESSIONS}/*.json"):
        try:
            json.loads(_read(path))
        except ValueError:
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(path) < 120:
                    return True
        except OSError:
            continue  # gone meanwhile
    return False


def running_now():
    """({session id: the pids that have it}, was there one that couldn't be read), of the processes that are there."""
    live, unsure = devin.running_now(alive), False
    for f in glob.glob(f"{SESSIONS}/*.json"):
        try:
            d = json.loads(_read(f))
            if alive(d["pid"]):
                live.setdefault(d["sessionId"], []).append(d["pid"])
        except FileNotFoundError:
            continue
        except (OSError, ValueError, KeyError, TypeError):  # Claude rewrites it in place: whose it is, and whether it is there, isn't known now
            pid = os.path.basename(f).removesuffix(".json")
            unsure = unsure or pid.isdigit() and alive(int(pid))
    return live, unsure


def open_now():
    """Running sessions by id: `open` only if Herdr can show it, else `elsewhere` says where it is."""
    live = devin.processes(alive)
    for f in glob.glob(f"{SESSIONS}/*.json"):
        try:
            d = json.loads(_read(f))
            if alive(d["pid"]):
                live.append((d["sessionId"], d["pid"], d.get("entrypoint")))
        except (OSError, ValueError, KeyError):
            continue
    try:
        shown = {pid_of(t): (state_of(t), t.get("address"))
                 for t in terminals()} if live else {}
    except (Stop, subprocess.TimeoutExpired):  # Herdr can't be asked: only the app is certainly not in it
        shown = {pid: (None, None) for _, pid, entry in live if entry != "claude-desktop"}
    out, at = {}, {}  # `at`: every window a session is open in
    for sid, pid, entry in sorted(live, key=lambda x: x[1] in shown):  # a copy Herdr has wins
        up = pid in shown
        if up and shown[pid][1]:
            at.setdefault(sid, []).append(shown[pid][1])
        out[sid] = {"open": up, "elsewhere": None if up else "app" if entry == "claude-desktop" else "other",
                    "status": shown[pid][0] if up else None, "at": at.get(sid, [])}
    return out


def folder_of(sid):
    """The folder a running session was started in, or None."""
    folder = devin.folder_of(sid)
    for f in glob.glob(f"{SESSIONS}/*.json"):
        try:
            with open(f) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if d.get("sessionId") == sid:
            folder = d["cwd"]
    return folder


def firing_claude():
    """The pid of the nearest `claude` above this process: the session whose hook this is."""
    pid = os.getppid()
    while pid > 1:
        parent, _, command = run(["ps", "-o", "ppid=,comm=", "-p", str(pid)]).strip().partition(" ")
        if os.path.basename(command.strip()) == "claude":
            return pid
        pid = int(parent)
    return None


# --- what was said in one ---------------------------------------------------

HEAD, TAIL = 2_000_000, 262_144
DESK_FIRST = "Say in a few lines what waits for me, and take in what was sent to you."  # the shared desk's first words (bin/shared-desk), and what tells it from a desk of one's own
BUILTIN = re.compile(r"<command-name>/(clear|model|login|effort|exit)<")
COMMAND = re.compile(r"(?:<command-name>)?/(project|orchestrator)\b(?:</command-name>)?"
                     r"(?:\s*<command-args>(.*?)</command-args>|[ \t]+([^\n<]*))?", re.S)
TASK_OPENING = re.compile(r"(?:^|\n)(?:Task (t[A-Za-z0-9]+)\. The text between|Run task (t[A-Za-z0-9]+) unattended)")


def history(sid):
    """Where what was said in this session is, or None. Claude's is a file; Devin's is in its database, so only this file's functions read either."""
    if devin.ID.fullmatch(sid or "") and not UUID.fullmatch(sid):  # a UUID whose first part is all letters looks like both
        return devin.history(sid)
    return next(iter(glob.glob(f"{PROJECTS}/*/{sid}.jsonl")), None)


def histories(helpers=False):
    """The path of each saved session. `helpers`: those of the helpers they started too."""
    return (glob.glob(f"{PROJECTS}/**/*.jsonl", recursive=True) if helpers else glob.glob(f"{PROJECTS}/*/*.jsonl")) + devin.histories()


def session_of(path):
    """Whose history it is; a helper's is that of the session that started it."""
    if path.startswith(devin.PATH):
        return devin.session_of(path)
    return path[len(PROJECTS) + 1:].split(os.sep)[1].removesuffix(".jsonl")


def transcript(sid):
    return bool(history(sid))


def cache_end(sid):
    """`cache_in` of a session's transcript, or None. Only Claude's: nothing is known of another agent's."""
    path = next(iter(glob.glob(f"{PROJECTS}/*/{sid}.jsonl")), None)
    try:
        with open(path or os.devnull, "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - TAIL))
            return cache_in(d for line in reversed(f.read().split(b"\n")) for d in records(line))
    except OSError:
        return None


def cache_in(newest_first):
    """When the cache of the newest call in these records ends, as a time, or None if that isn't known. An hour or five minutes, as it was billed;
    from when the call was sent."""
    call = seconds = sent = None  # from the end back: the newest call, its kind, and when it was sent
    for d in newest_first:
        if d.get("isSidechain"):
            continue
        if not call and (d.get("isCompactSummary") or d.get("subtype") == "compact_boundary"):
            return None  # summed up since: the next call reads something else
        if d.get("type") in ("user", "api-request"):  # the other kinds are also written while a call runs
            sent = sent or d.get("timestamp")
        if d.get("type") != "assistant":
            continue
        m = d.get("message") or {}
        usage = m.get("usage")
        if not usage or m.get("model") == "<synthetic>":
            continue
        if call and seconds and sent and m.get("id") != call:
            break
        if not call:
            call = m.get("id")
        if m.get("id") == call:
            sent = None  # what came between its records isn't before it
        written = usage.get("cache_creation") or {}
        seconds = seconds or (3600 if written.get("ephemeral_1h_input_tokens") else 300 if written.get("ephemeral_5m_input_tokens") else None)
    if not (seconds and sent):
        return None
    return datetime.datetime.fromisoformat(sent.replace("Z", "+00:00")).timestamp() + seconds


def records(chunk):
    for line in chunk.split(b"\n"):
        try:
            d = json.loads(line)
        except ValueError:  # a line cut in half, or still being written
            continue
        if isinstance(d, dict):
            yield d


def said(d):
    """What a `user` record says, or "" when it is not something the session was told."""
    if d.get("type") != "user" or d.get("isMeta") or d.get("isSidechain"):
        return ""
    c = (d.get("message") or {}).get("content")
    if isinstance(c, list):
        c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    c = (c or "").strip()
    if BUILTIN.search(c) or c.startswith(("<local-command", "<bash-", "[Request interrupted")):
        return ""
    return c


def local_time(stamp):
    return datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().isoformat()[:16]


def typed_by(line):
    """Who typed a transcript line: "hc" (another session), "own" (anyone else), or None (nobody typed it)."""
    d = next(records(line), {})
    if d.get("isCompactSummary") or (d.get("origin") or {}).get("kind") == "task-notification":
        return None
    content = (d.get("message") or {}).get("content")
    if d.get("type") == "user" and str(content).startswith("<bash-input>"):  # a `!` command
        return "own"
    words = said(d)
    return sender(words) if words else None


def began_shared(sid):
    """Did this session begin as the shared desk? A desk of the person's own begins with their words."""
    found = history(sid)
    if not found or found.startswith(devin.PATH):
        return False
    with open(found, "rb") as f:
        return next(filter(None, map(said, records(f.read(HEAD)))), "").strip() == DESK_FIRST


def last_typed(sid):
    """What a person typed last in this Claude session, on one line, or "": not what another session sent."""
    found, last = history(sid), ""
    if not found or found.startswith(devin.PATH):
        return last
    with open(found, "rb") as f:
        for line in f:
            if b'"user"' not in line and b'"queued_command"' not in line:
                continue
            d = next(records(line), {})
            if d.get("isSidechain") or d.get("isCompactSummary") or (d.get("origin") or {}).get("kind") == "task-notification":
                continue
            queued = d.get("attachment") or {}  # typed while it was working
            words = queued.get("prompt") if queued.get("type") == "queued_command" else said(d)
            if isinstance(words, list):
                words = " ".join(x.get("text", "") for x in words if isinstance(x, dict))
            words = " ".join((words or "").split())
            if words and not re.match(r"(?:<pasted_content[^>]*>\s*)?<(?:hc[ >]|task-notification)", words):  # a long one that was sent comes as a paste
                last = words
    return last


def sender(words):
    return "hc" if words.startswith("<hc from=") else "own"


def scan(path, start, vault, tops=("areas",)):
    """From byte `start` on: (touched private/, files under `tops` it edited, who typed in it)."""
    if path.startswith(devin.PATH):
        private, edited, words = devin.scan(path, start, vault, tops)
        return private, edited, {sender(w) for w in words}
    private, edited, typed = False, set(), set()
    vault, tops = re.escape(vault.encode()), b"|".join(re.escape(t.encode()) for t in tops)
    with open(path, "rb") as f:
        f.seek(start)
        for line in f:
            if re.search(rb'"(?:file_path|path|notebook_path)":"' + vault + rb'/private[/"]', line):
                private = True
            if b'"name":"Edit"' in line or b'"name":"Write"' in line:
                edited.update(m.decode(errors="replace") for m in
                              re.findall(rb'"file_path":"' + vault + rb'/((?:' + tops + rb')/[^"]*)"', line))
            # once someone other than `hc` has typed, there is nothing more to learn
            if "own" not in typed and b'"type":"user"' in line and b'"tool_use_id"' not in line:
                typed.add(typed_by(line))
    return private, edited, typed - {None}


def read_session(path, vault, owner, old=None, tops=("areas",)):
    """The facts matching needs, from the start and end of a transcript."""
    if path.startswith(devin.PATH):
        found = devin.read(path, vault, tops)
        return facts(vault=vault, owner=owner, **{**found, "typed": {sender(w) for w in found["typed"]}})
    size = os.path.getsize(path)
    cwd = entry = first = title = custom = last = None
    with open(path, "rb") as f:
        head = f.read(HEAD)
        f.seek(max(0, size - TAIL))
        tail = f.read()
    for d in records(head):
        cwd = cwd or d.get("cwd")
        entry = entry or d.get("entrypoint")
        first = first or said(d)
        title = d.get("aiTitle") or title
        custom = d.get("customTitle") or custom
        if first and cwd:
            break
    tail = list(records(tail))
    for d in tail:
        title = d.get("aiTitle") or title
        custom = d.get("customTitle") or custom
        if d.get("type") in ("user", "assistant") and d.get("timestamp"):
            last = d["timestamp"]
    # transcripts only grow, so what was scanned before is not scanned again
    seen = old["size"] if old and old["size"] <= size else 0
    private, edited, typed = scan(path, max(0, seen - 4096), vault, tops)
    if seen:
        private, edited = private or old["private"], edited | set(old["edited"])
        typed |= set(old["typed"])
    return {**facts(os.path.basename(path).removesuffix(".jsonl"), cwd, size, local_time(last) if last else "", custom or title, custom,
                    first, private, edited, typed, entry, vault, owner), "cache": cache_in(reversed(tail))}


def facts(sid, cwd, size, last, title, custom, first, private, edited, typed, entry, vault, owner):
    """What `read_session` gives, from what was read."""
    first = first or ""
    command = COMMAND.search(first[:4000])
    opened = TASK_OPENING.search(first[:4000])
    note = re.search(r"\nProject note folder: (.+)", first)
    words = re.sub(r"<[^>]*>", " ", first).split()
    return {"sid": sid, "cwd": cwd or "", "size": size,
            "last": last, "title": title or " ".join(words)[:80],
            "custom": custom, "private": private, "edited": sorted(edited), "typed": sorted(typed),
            "empty": not first,
            "command": command[1] if command else None,
            "arg": ((command[2] or command[3] or "").split() or [""])[0].strip(".,:;-") if command else "",
            "task": (opened[1] or opened[2]) if opened else None,
            "note_folder": os.path.relpath(note[1].strip(), vault) if note else None,
            "printed": entry == "sdk-cli",  # a `claude -p`: another session's errand
            "scheduled": first.startswith("<scheduled-task"),
            # only ever sent `hc` messages: another session's test or errand, not one of the user's
            "helper": entry == "sdk-cli" or typed == {"hc"} or "dispatched by" in first[:2000]
            or first.startswith("Background (from the session that started this one)"),
            "front_desk": f"You are {owner}'s main task session" in first[:4000]
            or "single point of contact" in first[:1000]}


def spot(sid):
    """(session, how long its transcript is now): what it gets next comes after that."""
    found = history(sid) if sid else None
    if found and found.startswith(devin.PATH):
        return sid, devin.size(found)
    return sid, os.path.getsize(found) if found else 0


def heard(path, start, mark):
    """(did the words arrive, the session's first finished answer after them or None, when that was), from its transcript.
    Words kept without a mark are not seen to arrive."""
    if not (mark or "").split():  # an empty one is in every line
        return False, None, None
    if path.startswith(devin.PATH):
        return devin.heard(path, start, mark)
    arrived, mark = False, " ".join(mark.split())
    with open(path, "rb") as f:
        f.seek(start)
        for d in records(f.read()):
            if d.get("isSidechain") or d.get("isCompactSummary"):
                continue
            if not arrived:
                queued = d.get("attachment") or {}  # typed while it was working
                words = queued.get("prompt") if queued.get("type") == "queued_command" else said(d)
                if isinstance(words, list):
                    words = " ".join(x.get("text", "") for x in words if isinstance(x, dict))
                arrived = mark in " ".join((words or "").split())
            elif d.get("type") == "assistant" and d["message"].get("stop_reason") == "end_turn":
                text = "\n".join(x["text"] for x in d["message"]["content"] if x.get("type") == "text").strip()
                if text:
                    with contextlib.suppress(KeyError, ValueError, AttributeError):
                        return True, text, datetime.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
                    return True, text, None
    return arrived, None, None


def ending(t):
    """(the session in this terminal, what was said at the end of it), or None. Each: who (ai, own, hc, or tool for a turn that isn't over), id, text,
    ends (its turn is over with this), error. Only the last part of the file is read, however long it is. Claude's only."""
    try:
        sid = json.loads(_read(f"{SESSIONS}/{pid_of(t)}.json"))["sessionId"]
        path = history(sid)
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - TAIL))
            data = f.read(TAIL)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    out = []
    for d in records(data):
        message, queued = (d.get(k) if isinstance(d.get(k), dict) else {} for k in ("message", "attachment"))
        if d.get("isSidechain") or d.get("isMeta"):
            continue
        content = message.get("content") if isinstance(message.get("content"), (str, list)) else ""
        parts = [x for x in content if isinstance(x, dict)] if isinstance(content, list) else [{"type": "text", "text": content}]
        text = "\n".join(str(x.get("text") or "") for x in parts if x.get("type") == "text").strip()
        if d.get("type") == "assistant":
            one = {"who": "ai", "id": d.get("uuid"), "text": text, "ends": message.get("stop_reason") in ("end_turn", "stop_sequence"), "error": bool(d.get("isApiErrorMessage"))}
            before = out[-1] if out else {}
            if before.get("who") == "ai" and message.get("id") and before.get("of") == message["id"]:  # each part of a message is a line of its own
                one["text"] = "\n".join(x for x in (before["text"], text) if x)
                out.pop()
            out.append({**one, "of": message.get("id")})
        elif d.get("type") == "user" and any(x.get("type") == "tool_result" for x in parts):
            out.append({"who": "tool", "id": d.get("uuid"), "text": ""})
        elif d.get("type") == "user" or queued.get("type") == "queued_command":  # the second: typed while it worked
            words = queued.get("prompt") if queued else said({**d, "message": {"content": text}})
            if isinstance(words, list):
                words = " ".join(str(x.get("text") or "") for x in words if isinstance(x, dict))
            if words:
                told = d.get("isCompactSummary") or (d.get("origin") or {}).get("kind") == "task-notification" or str(words).startswith("<task-notification")
                out.append({"who": "hc" if told else sender(str(words)), "id": d.get("uuid"), "text": ""})
    return sid, out


def edits(path, words):
    """(what it was given, its time stamp) for each Edit in this history. Not looked for in one that has none of these `words`."""
    if path.startswith(devin.PATH):
        yield from devin.edits(path, words)
        return
    with open(path, "rb") as f:
        data = f.read()
    if not any(word.encode() in data for word in words):
        return
    for d in records(data):
        content = (d.get("message") or {}).get("content") if isinstance(d.get("message"), dict) else None
        for c in content if isinstance(content, list) else []:
            given = c.get("input") if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "Edit" else None
            if isinstance(given, dict) and d.get("timestamp"):
                yield given, d["timestamp"]
