"""Stands in for Devin's CLI in a made-up home (tests/test_sessions_alone.mjs), run by a shell that is called `devin`: it keeps a lock file and a database as Devin does, runs the SessionStart hooks
of Claude's settings as Devin does, with no Claude marks and its own, and does what the skill `overview` says. What it saw is in ~/devin.log,
a JSON line each."""
import json
import os
import sqlite3
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
DATA = f"{HOME}/.local/share/devin/cli"
args = sys.argv[1:]
words = args[args.index("--") + 1] if "--" in args else ""
options = args[:args.index("--")] if "--" in args else args
resumed = "--resume" in options
os.makedirs(f"{DATA}/session_locks", exist_ok=True)


def database():
    db = sqlite3.connect(f"{DATA}/sessions.db", timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, working_directory TEXT, title TEXT, hidden INTEGER DEFAULT 0, "
               "last_activity_at INTEGER, main_chain_id INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS message_nodes (row_id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, node_id INTEGER, "
               "parent_node_id INTEGER, chat_message TEXT, created_at INTEGER)")
    return db


with database() as db:
    sid = options[options.index("--resume") + 1] if resumed else f"made-up-{db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] + 1}"
    db.execute("INSERT OR IGNORE INTO sessions VALUES (?, ?, ?, 0, ?, NULL)", (sid, os.getcwd(), words[:60], int(time.time())))


def note(**what):
    with open(f"{HOME}/devin.log", "a") as f:
        f.write(json.dumps({"sid": sid, **what}) + "\n")


def keep(role, text, **metadata):
    with database() as db:
        last = db.execute("SELECT main_chain_id FROM sessions WHERE id = ?", (sid,)).fetchone()[0]
        node = db.execute("SELECT COUNT(*) FROM message_nodes WHERE session_id = ?", (sid,)).fetchone()[0]
        db.execute("INSERT INTO message_nodes (session_id, node_id, parent_node_id, chat_message, created_at) VALUES (?, ?, ?, ?, ?)",
                   (sid, node, last, json.dumps({"role": role, "content": text, "metadata": metadata}), int(time.time())))
        db.execute("UPDATE sessions SET main_chain_id = ?, last_activity_at = ? WHERE id = ?", (node, int(time.time()), sid))


mine = f"{DATA}/session_locks/{sid}.lock"
with open(mine, "w") as f:
    f.write(str(os.getppid()))
with open(f"{HOME}/.claude/settings.json") as f:
    settings = json.load(f)
for group in settings["hooks"]["SessionStart"]:
    for hook in group["hooks"]:
        r = subprocess.run(hook["command"], shell=True, text=True, capture_output=True, env={**os.environ, "DEVIN_PROJECT_DIR": os.getcwd()},
                           input=json.dumps({"hook_event_name": "SessionStart", "source": "resume" if resumed else "startup", "session_id": sid}))
        note(hook=r.stdout)
os.environ.update(AI_AGENT="devin_0_agent", CHISEL_SESSION_DB=f"{DATA}/sessions.db")
note(began=options, folder=os.getcwd(), topic=os.environ.get("GI_TOPIC"), claude=sorted(k for k in os.environ if k.startswith("CLAUDE")))


def run(*argv):
    r = subprocess.run(argv, capture_output=True, text=True)
    note(ran=argv, code=r.returncode, out=r.stdout, err=r.stderr)
    return r.stdout


def hears(text):
    """One turn."""
    note(heard=text)
    keep("user", text, is_user_input=True)
    if "answered:" in text:
        run("task-session", "report", "Painted it.", "--result", "The gate is painted.", "--left", "nothing")
        keep("assistant", "Done and reported.", finish_reason="stop")
    elif "sent feedback on" in text and "task-session reply " in text:
        run("task-session", "reply", text.split("task-session reply ")[1].split(" ")[0], "Blue hides the dirt.")
    elif "pressed Start" in text:
        run("task-session", "topic", os.environ["GI_TOPIC"])
        run("task-session", "ask", os.environ["GI_PROJECT"], "Which colour?", "--looked", "the notes", "--choice", "Blue (recommended)", "--choice", "Green")
        keep("assistant", "I asked which colour.", finish_reason="stop")


keyboard = f"{HOME}/herdr/{os.environ['HC_TERMINAL_ID']}.in"
if words:
    hears(words)
with open(keyboard) as f:
    end = time.time() + 300  # nobody forgets one that a broken test left
    while time.time() < end:
        line = f.readline()
        if not line:
            time.sleep(0.05)
        elif json.loads(line) == "/exit":
            break
        else:
            hears(json.loads(line))
os.remove(mine)
with open(keyboard.replace(".in", ".over"), "w"):
    pass
