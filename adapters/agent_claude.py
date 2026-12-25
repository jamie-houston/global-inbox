"""Claude Code without a window, on the plan sign-in. Restricted mode keeps its file tools inside the working copy and the run's job
folder, and gives it no shell, web, connectors or user settings (tried: a read, a write, a search and a link out were refused)."""
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
OPEN_ONLY = False
SHELL = False
CANT_ENFORCE = "nothing known"
KEEP = ("HOME", "USER", "LOGNAME", "PATH", "LANG", "TERM", "TMPDIR", "SHELL", "CLAUDE_CONFIG_DIR")  # no keys, and nothing of a session it was started from


def settings():
    """Model and effort: the `unattended` row of the one list, `launch`, where that list is; else Claude Code's own default."""
    launch = f"{HERE}/../skills/project/bin/launch"
    if not os.path.exists(launch):
        return "default", None
    out = subprocess.run([sys.executable, launch, "--list"], capture_output=True, text=True).stdout
    row = next((l.split() for l in out.splitlines() if l.startswith("unattended")), None)
    if not row:
        sys.exit("gi: `launch --list` has no `unattended` row, so there is no model to use")
    return row[1], row[2]


MODEL, EFFORT = settings()


def start(run):
    """`run["budget"]`, if it has one: stop at that many dollars, and say each step as it comes, so that whoever started it can stop it sooner."""
    argv = ["claude", "-p", "--restricted", "--strict-mcp-config", "--permission-mode", "acceptEdits", "--permission-prompts", "none",
            "--tools", "Read,Edit,Write,Glob,Grep", *(["--model", MODEL, "--effort", EFFORT] if EFFORT else []), "--no-session-persistence",
            *(["--max-budget-usd", run["budget"], "--output-format", "stream-json", "--verbose"] if run.get("budget") else ["--output-format", "json"]), f"--add-dir={run['folder']}/job"]
    words = f"Read {run['folder']}/job/task.md and do what it says. If this folder has a CLAUDE.md or AGENTS.md, read that first."
    return argv, {k: os.environ[k] for k in KEEP if k in os.environ}, words


def ended(code, log):
    try:
        said = json.loads(log[log.index("{"):])
        text, error = str(said.get("result", "")), said.get("is_error")
    except ValueError:
        text, error = log, code != 0
    room = not (error and re.search(r"\blimit\b|log ?in|authenticat", text, re.I))
    return room, f"Exit code {code}. Its last words: {text.strip()[-500:] or 'none'}"


def cost(log):
    """What the run cost at list price, as Claude says it in the one JSON line it ends with; None if it got no such line out."""
    for line in reversed(log.splitlines()):
        if line.startswith("{"):
            try:
                usd = json.loads(line)["total_cost_usd"]
            except (ValueError, KeyError, TypeError):
                continue
            return round(usd, 4) if type(usd) in (int, float) and math.isfinite(usd) and usd >= 0 else None
    return None
