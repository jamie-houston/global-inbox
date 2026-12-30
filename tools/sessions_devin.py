"""What Devin keeps of its sessions, with 3000.11.234: a database of what was said, only ever read, and a lock file with the process id for each
session. Neither layout is documented, so an update can change them. Then a session still shows with its state, without its words, and
`trouble` says why. Only `sessions.py` asks this file. A "path" here is `devin:ID`, as there is no file for one session."""
import contextlib
import ctypes
import datetime
import json
import os
import re
import sqlite3
import sys

ID = re.compile(r"[a-z]+(?:-[a-z0-9]+)+")  # two or three words, picked by Devin
PATH = "devin:"


def data():
    return f"{os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')}/devin/cli"


class Gone(OSError):
    """The database, or this session in it, can't be read."""


def query(sql, *args):
    """The rows. None when there is no database: somebody without Devin."""
    path = f"{data()}/sessions.db"
    if not os.path.isfile(path):
        return None
    try:
        with contextlib.closing(sqlite3.connect(f"file:{_quoted(path)}?mode=ro", uri=True, timeout=2)) as db:
            return db.execute(sql, args).fetchall()
    except sqlite3.Error as e:
        raise Gone(str(e)) from e


def _quoted(path):
    return path.replace("%", "%25").replace("?", "%3f").replace("#", "%23")


def rows(sql, *args):
    """As `query`, with nothing where it can't be read: `trouble` says that."""
    try:
        return query(sql, *args) or []
    except Gone:
        return []


def trouble():
    try:  # what is asked of it here is all that is asked of it anywhere
        query("SELECT s.id, s.working_directory, s.title, s.hidden, s.last_activity_at, s.main_chain_id, m.row_id, m.node_id, m.parent_node_id, "
              "m.chat_message, m.created_at FROM sessions s JOIN message_nodes m ON m.session_id = s.id LIMIT 1")
    except Gone as e:
        return f"Devin's database can't be read ({str(e)[:120]}), so its sessions show without their words. A newer Devin may keep them differently."
    return None


# --- which sessions run -----------------------------------------------------

class _Process(ctypes.Structure):
    """The start of macOS's `proc_bsdinfo`, as far as the parent's pid, and room for the rest of its 136 bytes."""
    _fields_ = [(n, ctypes.c_uint32) for n in ("flags", "status", "xstatus", "pid", "ppid")] + [("rest", ctypes.c_char * 116)]


def process(pid):
    """(its parent's pid, the full path of its program), or None if it can't be told. Not with `ps`, which a locked test may not run."""
    try:
        if sys.platform != "darwin":
            with open(f"/proc/{pid}/stat") as f:
                return int(f.read().rsplit(")", 1)[1].split()[1]), os.readlink(f"/proc/{pid}/exe")
        lib, info, path = ctypes.CDLL("/usr/lib/libproc.dylib"), _Process(), ctypes.create_string_buffer(4096)
        if lib.proc_pidinfo(pid, 3, ctypes.c_uint64(0), ctypes.byref(info), ctypes.sizeof(info)) != ctypes.sizeof(info):
            return None
        n = lib.proc_pidpath(pid, path, len(path))
        return (info.ppid, os.fsdecode(path.value)) if n > 0 else None
    except (OSError, ValueError, IndexError, AttributeError):
        return None


def is_devin(found):
    return bool(found) and os.path.basename(found[1]) == "devin"

def locks():
    """{pid: session id} from the lock files. A file stays when its Devin ends, so whoever asks also looks at the pid."""
    out, folder = {}, f"{data()}/session_locks"
    with contextlib.suppress(OSError):
        for name in sorted(os.listdir(folder), key=lambda n: os.path.getmtime(f"{folder}/{n}")):
            sid = name.removesuffix(".lock")
            if sid == name or not ID.fullmatch(sid):
                continue
            with contextlib.suppress(OSError, ValueError), open(f"{folder}/{name}") as f:
                out[int(f.read().strip())] = sid  # of two on one pid, the newer
    return out


def processes(alive):
    """(session id, pid, None) of each one that runs. A pid that now is another program's is not one."""
    return [(sid, started(pid), None) for pid, sid in locks().items() if pid > 1 and alive(pid) and is_devin(process(pid))]


def started(pid):
    """The `devin` that was started. With a window it runs a second one, which holds the lock, and the terminal sees the first."""
    found = process(pid)
    while found and found[0] > 1 and is_devin(process(found[0])):
        pid = found[0]
        found = process(pid)
    return pid


def pids(sid, alive):
    return {pid for other, pid, _ in processes(alive) if other == sid}


def running_ids(alive):
    return {sid for sid, _, _ in processes(alive)}


def running_now(alive):
    out = {}
    for sid, pid, _ in processes(alive):
        out.setdefault(sid, []).append(pid)
    return out


def folder_of(sid):
    return next((folder for folder, in rows("SELECT working_directory FROM sessions WHERE id = ?", sid)), None)


def mine():
    """The session of the nearest `devin` above this process, or None; also None under a `claude`, which is then whose command this is."""
    held, pid = locks(), os.getppid()
    while held and pid > 1:
        found = process(pid)
        if not found or os.path.basename(found[1]).startswith("claude") or "/claude" in found[1]:  # its program may be called by its version
            return None
        if pid in held and is_devin(found):
            return held[pid]
        pid = found[0]
    return None


# --- what was said in one ---------------------------------------------------

def history(sid):
    return PATH + sid if ID.fullmatch(sid) and rows("SELECT 1 FROM sessions WHERE id = ?", sid) else None


def histories():
    return [PATH + sid for sid, in rows("SELECT id FROM sessions WHERE hidden = 0") if ID.fullmatch(sid)]


def session_of(path):
    return path.removeprefix(PATH)


def size(path):
    """The number of the last message, over all sessions, so that what comes later has a higher one."""
    return next((n or 0 for n, in rows("SELECT MAX(row_id) FROM message_nodes WHERE session_id = ?", session_of(path))), 0)


def stamp(path):
    found = size(path)
    if not history(session_of(path)):
        raise Gone(path)
    return found


def changed(path):
    for at, in rows("SELECT last_activity_at FROM sessions WHERE id = ?", session_of(path)):
        return at
    raise Gone(path)


def messages(path):
    """(number, when, the message) of the conversation as it stands now, oldest first: from its last message back to the first. Devin
    keeps other branches beside it, such as a turn that was tried again."""
    sid = session_of(path)
    nodes = {node: (parent, row, at, text) for node, parent, row, at, text in
             rows("SELECT node_id, parent_node_id, row_id, created_at, chat_message FROM message_nodes WHERE session_id = ?", sid)}
    node = next((n for n, in rows("SELECT main_chain_id FROM sessions WHERE id = ?", sid)), None)
    out, seen = [], set()
    while node in nodes and node not in seen:
        seen.add(node)
        parent, row, at, text = nodes[node]
        with contextlib.suppress(ValueError, TypeError):
            m = json.loads(text)
            if isinstance(m, dict):
                out.append((row, at, m))
        node = parent
    return out[::-1]


def said(m):
    """What was typed to it, or "": what Devin puts in by itself is not."""
    if m.get("role") != "user" or not (m.get("metadata") or {}).get("is_user_input"):
        return ""
    words = m.get("content")
    return words.strip() if isinstance(words, str) else ""


def calls(m):
    """(tool, what it was given) for each one this message asks for."""
    for c in m.get("tool_calls") or []:
        if isinstance(c, dict):
            yield c.get("name"), c.get("arguments")


def scan(path, start, vault, tops=("areas",)):
    """(touched private/, files under `tops` it edited, what was typed to it)."""
    private, edited, typed = False, set(), []
    under = tuple(f"{vault}/{t}/" for t in tops)
    for row, _, m in messages(path):
        if row <= start:
            continue
        for name, given in calls(m):
            if isinstance(given, dict):
                where = str(given.get("file_path") or given.get("path") or "")
                private = private or where == f"{vault}/private" or where.startswith(f"{vault}/private/")
                if name in ("edit", "write") and where.startswith(under):
                    edited.add(where.removeprefix(f"{vault}/"))
        words = said(m)
        if words:
            typed.append(words)
    return private, edited, typed


def local_time(seconds):
    return datetime.datetime.fromtimestamp(seconds).astimezone().isoformat()[:16]


def read(path, vault, tops=("areas",)):
    """What `sessions.facts` needs of this session, but for what it gets from the settings."""
    sid = session_of(path)
    found = rows("SELECT working_directory, title, last_activity_at FROM sessions WHERE id = ?", sid)
    if not found:
        raise Gone(path)
    cwd, title, last = found[0]
    private, edited, typed = scan(path, 0, vault, tops)
    first = next(filter(None, (said(m) for _, _, m in messages(path))), "")
    return {"sid": sid, "cwd": cwd, "size": size(path), "last": local_time(last) if last else "", "title": title, "custom": None,
            "first": first, "private": private, "edited": edited, "typed": typed, "entry": "cli"}


def heard(path, start, mark):
    arrived, mark = False, " ".join(mark.split())
    for row, at, m in messages(path):
        if row <= start:
            continue
        if not arrived:
            arrived = mark in " ".join(said(m).split())
        elif m.get("role") == "assistant" and (m.get("metadata") or {}).get("finish_reason") == "stop":
            text = m.get("content")
            if isinstance(text, str) and text.strip():
                return True, text.strip(), at
    return arrived, None, None


def edits(path, words):
    for _, at, m in messages(path):
        for name, given in calls(m):
            if name == "edit" and isinstance(given, dict) and any(word in json.dumps(given, ensure_ascii=False) for word in words):
                yield given, datetime.datetime.fromtimestamp(at, datetime.timezone.utc).isoformat()
