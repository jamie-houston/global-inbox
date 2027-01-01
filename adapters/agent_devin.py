"""Devin's CLI without a window: `devin -p`, unmodified, on the sign-in it keeps itself; nothing here reads or passes it on.
macOS's fence is the one that keeps files in: it writes only in its run's folder, of the home and temp folders reads only that and its sign-in, starts no
program but itself (it works in two processes), and its one way out is the gatekeeper, to HOSTS. What it reports about its use, and the copy of the
conversation it sends to a store, are refused there. Its shell tool finds no shell.
Its own rules allow every path and the shell, as `-p` drops the whole turn, without a word and with exit code 0, at the first thing they refuse; what macOS
refuses it only sees as an error, and goes on. They do refuse the web, connectors, its sign-in and its own state: a run that tries those ends there.
Its settings, state and home folder are made new in each run's folder, so the user's hooks, skills, rules, connectors and earlier sessions play no part.
It may not move its own folders either, where it could put a link.
All but that was tried on a Mac that has it, with 3000.11.234. Not the "dangerous" mode, and not `--sandbox`: that one is a preview, only for its shell, and locks don't nest."""
import json
import os
import re
import shutil
import sys

from adapters import fence_mac
from core import settings

HERE = os.path.dirname(os.path.realpath(__file__))
MODEL = "swe-2-1-medium"  # `devin models list` has the others; which there are depends on the account
OPEN_ONLY = True
SHELL = False
CANT_ENFORCE = ("what it reads goes to Cognition, and to whoever runs the model; that it doesn't search the web (that runs at Cognition, not here) and leaves its "
                "own sign-in alone are its own rules, not macOS's; settings the account's team made still count")
WAITS = (f"{settings.owner(start=True)} hasn't said yet that what it reads may go to Cognition; then "
         '`"cleared": ["devin"]` in ~/.config/gi/settings.json')
KEEP = ("USER", "LOGNAME", "LANG", "TERM")  # no keys, and not HOME: it gets one of its own
HOSTS = "server.codeium.com"  # the model, who is signed in, the team's settings
SIGN_IN = "~/.local/share/devin/credentials.toml"
SIGN_INS = (SIGN_IN,)
OTHERS = ("agents_standard", "cursor", "windsurf", "claude", "copilot", "codex", "kiro", "opencode", "zed", "cloud")  # whose settings it would take over


def fence(argv, folder):
    home, sign_in = os.path.realpath(os.path.expanduser("~")), os.path.realpath(os.path.expanduser(SIGN_IN))
    paths = lambda kind, *names: " ".join(f"({kind} {json.dumps(n)})" for n in names)
    own, above = [f"{folder}/{n}" for n in ("work", "job", "tmp")], set()
    for path in (f"{folder}/devin", argv[0], sign_in):
        while path != "/":
            path = os.path.dirname(path)
            above.add(path)
    profile = "\n".join((
        "(version 1)", "(allow default)",
        "(deny file-write*)", f'(allow file-write* {paths("subpath", *own)} (literal "/dev/null"))', fence_mac.stays(folder),
        fence_mac.hidden(home),
        f'(allow file-read* {paths("subpath", *own, f"{folder}/devin")} {paths("literal", argv[0], sign_in)})',
        f'(allow file-read-metadata {paths("literal", *sorted(above))})',
        "(deny process-exec*)", f'(allow process-exec* {paths("literal", argv[0])})',
        "(deny network*)", '(allow network-outbound (remote tcp (param "GATE")))',
        *fence_mac.shut("com.apple.trustd.agent")))  # the one that knows which certificates are good
    return fence_mac.by_rules(profile, argv, GATE="")


def start(run):
    folder, sign_in = os.path.realpath(run["folder"]), os.path.realpath(os.path.expanduser(SIGN_IN))
    own, state = f"{folder}/devin/devin", f"{folder}/tmp/data/devin"  # its settings are where it can't write
    for path in (f"{own}/cli", state, f"{folder}/tmp/home"):
        os.makedirs(path, exist_ok=True)
    os.symlink(sign_in, f"{state}/credentials.toml")  # no copy of it stays with a run that is kept
    apart = [f"{do}({path})" for do in ("Read", "Write") for path in (f"{folder}/tmp/**", f"{folder}/devin/**", sign_in)]
    with open(f"{own}/config.json", "w", encoding="utf-8") as f:
        json.dump({"version": 1, "shell": {"setup_complete": True}, "auto_update": False, "subagents_enabled": False, "attribution": False,
                   "read_config_from": dict.fromkeys(OTHERS, False),
                   "permissions": {"allow": ["exec", "Read(/**)", "Write(/**)"], "deny": ["web_search", "webfetch", "Fetch(*)", "mcp__*", *apart]}}, f)
    words = (f"Read {folder}/job/task.md and do what it says. If this folder has an AGENTS.md or CLAUDE.md, read that first. "
             "You have no shell and no web here: use only your read, grep, find, edit and write tools. Work alone. "
             # task.md says it too, and once it still wrote its ending somewhere else
             f'To finish, write the file {folder}/job/said.jsonl, at that path and no other: one JSON object per line, ending with exactly one "end" or "ask", as task.md shows.')
    argv = [os.path.realpath(shutil.which("devin") or "/opt/homebrew/bin/devin"), "--config", f"{own}/config.json", "--permission-mode", "accept-edits",
            "--respect-workspace-trust", "false", "--model", MODEL, "-p", "--", words]
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", HOME=f"{folder}/tmp/home", TMPDIR=f"{folder}/tmp", XDG_CONFIG_HOME=f"{folder}/devin",
               XDG_DATA_HOME=f"{folder}/tmp/data", XDG_CACHE_HOME=f"{folder}/tmp/cache", XDG_STATE_HOME=f"{folder}/tmp/state")
    return [sys.executable, "-I", f"{HERE}/gatekeeper.py", HOSTS, *fence(argv, folder)], env, ""


def ended(code, log):
    said = "\n".join(l for l in log.splitlines() if not l.startswith("gatekeeper: ")).strip()
    if re.search(r"^sandbox-exec: execvp\(\).*No such file", said, re.M):
        return False, "Devin's CLI isn't here: no `devin` was found to start."
    # it says what went wrong in words only, so they count only if it also ended wrong: else they can be about its work
    room = not (code and re.search(r"logged in|log ?in|authenticat|unauthorized|\blimit\b|quota|credit|capacity|model|connect|^sandbox-exec: |^Traceback", said, re.I | re.M))
    return room, f"Exit code {code}. Its last words: {said[-500:] or 'none; it stops so when it tries something its own rules refuse'}"
