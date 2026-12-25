"""Antigravity without a window: Google's own `agy -p`, unmodified, on the Google sign-in it keeps itself; nothing here reads or passes it on.
Two fences. Its own settings, for this session only (they replace the saved ones, allow rules too): no shell, web or connectors, and not its
own state or the keychain files. Around it, macOS's, which is the one that keeps files in: it can start no other program (but the one it gets
its sign-in with), writes only in its run's folder and its own state, and of the home and temp folders reads only those, so no global rules,
skills or hooks reach Google. Its settings allow every other path, as `-p` drops the whole turn at the first thing it would have to ask.
All of this was tried."""
import json
import os
import re
import shutil

from adapters import fence_mac
from core import settings
import practice_lock

MODEL = "gemini-4-hydrogen-medium"
OPEN_ONLY = True
SHELL = False
CANT_ENFORCE = "that it leaves its own earlier conversations and the keychain files alone is its own rule, not macOS's; each run stays in its list of conversations"
WAITS = (f"{settings.owner(start=True)} hasn't said yet that Google may not use what it sees to improve its products: in `agy`, `/config`, Enable Telemetry off; "
         'then `"cleared": ["antigravity"]` in ~/.config/gi/settings.json')
KEEP = ("HOME", "USER", "LOGNAME", "LANG", "TERM")  # no keys
STATE = "~/.gemini/antigravity-cli"


def fence(argv, folder):
    home, state = os.path.realpath(os.path.expanduser("~")), os.path.realpath(os.path.expanduser(STATE))
    config = f"{os.path.dirname(state)}/config"
    paths = lambda kind, *names: " ".join(f"({kind} {json.dumps(n)})" for n in names)
    above, path = [], folder
    for path in (folder, state, f"{home}/Library/Keychains"):
        while path != "/":
            path = os.path.dirname(path)
            above.append(path)
    own = [f"{folder}/{n}" for n in ("work", "job", "tmp")]
    profile = "\n".join((
        "(version 1)", "(allow default)",
        "(deny file-write*)", f'(allow file-write* {paths("subpath", *own, state)} (literal "/dev/null"))',
        f'(deny file-write* {paths("literal", f"{state}/settings.json", f"{state}/history.jsonl")})',
        f'(deny file-read* {paths("subpath", *map(os.path.realpath, (home, "/tmp", "/var/folders", "/Volumes")))})',
        f'(allow file-read* {paths("subpath", *own, state, f"{config}/projects", f"{home}/Library/Keychains")} {paths("literal", config, f"{config}/config.json", f"{config}/mcp_config.json")})',
        f'(allow file-read-metadata {paths("literal", *sorted(set(above)))})',
        "(deny process-exec*)", f"(allow process-exec* {paths('literal', argv[0], '/usr/bin/security')})",  # `security`: how it gets its sign-in
        *fence_mac.others(),
        "(deny lsopen)", "(deny appleevent-send)", "(deny job-creation)", "(deny signal)", "(allow signal (target same-sandbox))"))
    return [practice_lock.SANDBOX, "-p", profile, *argv]


def start(run):
    folder = os.path.realpath(run["folder"])
    os.makedirs(f"{folder}/tmp", exist_ok=True)
    settings = {"toolPermission": "request-review", "allowNonWorkspaceAccess": False, "trustedWorkspaces": [], "statusLine": {}, "useG1Credits": False,
                "permissions": {"allow": ["read_file(*)", "write_file(*)"], "ask": [],
                                "deny": ["command(*)", "mcp(*)", "read_url(*)", "execute_url(*)", *(f"read_file({os.path.expanduser(p)})" for p in ("~/.gemini", "~/Library/Keychains"))]}}
    words = f"Read {folder}/job/task.md and do what it says. If this folder has an AGENTS.md or CLAUDE.md, read that first."
    argv = [os.path.realpath(shutil.which("agy") or "/opt/homebrew/bin/agy"), "--sandbox", "--model", MODEL, "--mode", "accept-edits",
            "--disable-slash-commands", "--settings", json.dumps(settings), "--add-dir", f"{folder}/job", "--output-format", "json", "-p", words]
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", TMPDIR=f"{folder}/tmp")
    return fence(argv, folder), env, ""


def ended(code, log):
    said = next((l for l in log.splitlines() if l.startswith('{"')), None)
    try:
        out = json.loads(said or "")
        wrong, last = out.get("error") or ("" if out.get("status") == "SUCCESS" else log), out.get("response") or log
    except ValueError:  # it stopped before it began
        wrong, last = log or "nothing printed", ""
    room = not wrong or not (said is None or re.search(r"quota|limit|capacity|credit|sign.?in|log ?in|authenticat|eligib|model selection|settings", wrong, re.I))
    return room, f"Exit code {code}. Its last words: {(wrong or last).strip()[-500:] or 'none'}"
