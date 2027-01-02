#!/usr/bin/env python3
"""Stands in for Claude Code in a made-up home (tests/test_sessions_alone.mjs): it registers itself and keeps a transcript as Claude does, runs the
SessionStart hooks of the settings it is given, and does what the skill `overview` says: asks on a card, waits, takes the answer, reports.
The words `/exit` close it. What it saw is in ~/claude.log, a JSON line each."""
import datetime
import json
import os
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
args = sys.argv[1:]
words = args[args.index("--") + 1] if "--" in args else ""
options = args[:args.index("--")] if "--" in args else args
value = lambda name: options[options.index(name) + 1] if name in options else None
sid, resumed = value("--session-id") or value("--resume"), "--resume" in options
os.environ.update(CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=sid)
transcript = f"{HOME}/.claude/projects/made-up/{sid}.jsonl"


def note(**what):
    with open(f"{HOME}/claude.log", "a") as f:
        f.write(json.dumps({"sid": sid, **what}) + "\n")


def keep(who, text):
    os.makedirs(os.path.dirname(transcript), exist_ok=True)
    at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    with open(transcript, "a") as f:
        f.write(json.dumps({"type": who, "sessionId": sid, "cwd": os.getcwd(), "timestamp": at, "entrypoint": "cli",
                            "message": {"role": who, "content": text if who == "user" else [{"type": "text", "text": text}]}}) + "\n")


def run(*argv):
    r = subprocess.run(argv, capture_output=True, text=True)
    note(ran=argv, code=r.returncode, out=r.stdout, err=r.stderr)
    return r.stdout


os.makedirs(f"{HOME}/.claude/sessions", exist_ok=True)
mine = f"{HOME}/.claude/sessions/{os.getpid()}.json"
with open(mine, "w") as f:
    json.dump({"pid": os.getpid(), "sessionId": sid, "cwd": os.getcwd(), "entrypoint": "cli"}, f)
given = value("--settings")  # a file, or as Claude also takes it, the JSON itself: then it adds to their own
added = json.loads(given) if given and given.startswith("{") else {}
with open(f"{HOME}/.claude/settings.json" if added or not given else given) as f:
    settings = {**json.load(f), **{k: v for k, v in added.items() if k != "hooks"}}
for group in settings["hooks"]["SessionStart"]:
    for hook in group["hooks"]:
        subprocess.run(hook["command"], shell=True, input=json.dumps({"session_id": sid, "cwd": os.getcwd(), "source": "resume" if resumed else "startup"}), text=True)
note(began=options, folder=os.getcwd(), settings=settings, topic=os.environ.get("GI_TOPIC"))


def hears(text):
    """One turn."""
    note(heard=text)
    keep("user", text)
    if "answered:" in text:
        run("task-session", "report", "Painted it.", "--result", "The gate is painted.", "--left", "nothing")
        keep("assistant", "Done and reported.")
    elif "sent feedback on" in text and "task-session reply " in text:  # a result's has no card to reply on
        run("task-session", "reply", text.split("task-session reply ")[1].split(" ")[0], "Blue hides the dirt.")
    elif "pressed Start" in text:
        run("task-session", "topic", os.environ["GI_TOPIC"])
        run("task-session", "ask", os.environ["GI_PROJECT"], "Which colour?", "--looked", "the notes", "--choice", "Blue (recommended)", "--choice", "Green")
        keep("assistant", "I asked which colour.")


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
