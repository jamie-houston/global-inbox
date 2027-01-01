"""Antigravity without a window: Google's own `agy -p`, unmodified, on the Google sign-in it keeps itself; nothing here reads or passes it on.
`--no-server`: else it hands the work to a server that is running, outside the fence.
Two fences. Its own settings, for this session only (they replace the saved ones, allow rules too): no shell, web or connectors, and not its
own state or the keychain files. Around it, macOS's, which is the one that keeps files in: it can start no other program (but the one it gets
its sign-in with), writes only in its run's folder and its own state, and of the home and temp folders reads only those, so no global rules,
skills or hooks reach Google. Its one way out is the gatekeeper, to HOSTS; what it reports about its use is refused there. Its settings allow every other path, as `-p` drops the whole turn at the first thing it would have to ask.
All of this was tried."""
import json
import os
import re
import shutil
import sys

from adapters import fence_mac
from core import settings
import practice_lock

HERE = os.path.dirname(os.path.realpath(__file__))
MODEL = "gemini-4-hydrogen-medium"
OPEN_ONLY = True
SHELL = False
CANT_ENFORCE = "that it leaves its own earlier conversations and the keychain files alone is its own rule, not macOS's; each run stays in its list of conversations"
WAITS = (f"{settings.owner(start=True)} hasn't said yet that Google may not use what it sees to improve its products: in `agy`, `/config`, Enable Telemetry off; "
         'then `"cleared": ["antigravity"]` in ~/.config/gi/settings.json')
KEEP = ("HOME", "USER", "LOGNAME", "LANG", "TERM")  # no keys
HOSTS = "daily-cloudcode-pa.googleapis.com,www.googleapis.com,oauth2.googleapis.com"  # the model, who is signed in, renewing that
STATE = "~/.gemini/antigravity-cli"
SIGN_INS = (f"{STATE}/antigravity-oauth-token",)  # its fence gives it all of STATE
# in there, what the user's own `agy` goes by later, outside any fence: a run that could write these would have its words run there
NOT_ITS = ("settings.json", "history.jsonl", "hooks.json", "bin", "builtin", "plugin_data", "updater")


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
        "(deny file-write*)", f'(allow file-write* {paths("subpath", *own, state)} (literal "/dev/null"))', fence_mac.stays(folder),
        f'(deny file-write* {paths("subpath", *(f"{state}/{n}" for n in NOT_ITS))})',
        f'(deny file-write-unlink {paths("literal", state)})',  # else it moves the whole folder into its own, changes them there and puts it back
        fence_mac.hidden(home),
        f'(allow file-read* {paths("subpath", *own, state, f"{config}/projects", f"{home}/Library/Keychains")} {paths("literal", config, f"{config}/config.json", f"{config}/mcp_config.json")})',
        f'(allow file-read-metadata {paths("literal", *sorted(set(above)))})',
        "(deny process-exec*)", f"(allow process-exec* {paths('literal', argv[0], '/usr/bin/security')})",  # `security`: how it gets its sign-in
        # it talks to a server of its own on this Mac; the gatekeeper's door is there too, and nothing else leads out. The rule about sockets in its folder
        # must stay: without one like it, macOS lets it call every port here, also those that `others` refuses (`gi fences` tries that)
        "(deny network*)", '(allow network-bind network-inbound (local ip "localhost:*"))', '(allow network-outbound (remote ip "localhost:*"))',
        f'(allow network-outbound (remote unix-socket {paths("subpath", f"{folder}/tmp")}))', *fence_mac.others(),
        *fence_mac.shut("com.apple.SecurityServer", "com.apple.trustd.agent")))  # the keychain's, and the one that knows which certificates are good
    return [practice_lock.SANDBOX, "-p", profile, *argv]


def start(run):
    folder = os.path.realpath(run["folder"])
    os.makedirs(f"{folder}/tmp", exist_ok=True)
    settings = {"toolPermission": "request-review", "allowNonWorkspaceAccess": False, "trustedWorkspaces": [], "statusLine": {}, "useG1Credits": False,
                "permissions": {"allow": ["read_file(*)", "write_file(*)"], "ask": [],
                                "deny": ["command(*)", "mcp(*)", "read_url(*)", "execute_url(*)", *(f"read_file({os.path.expanduser(p)})" for p in ("~/.gemini", "~/Library/Keychains"))]}}
    words = f"Read {folder}/job/task.md and do what it says. If this folder has an AGENTS.md or CLAUDE.md, read that first."
    argv = [os.path.realpath(shutil.which("agy") or "/opt/homebrew/bin/agy"), "--no-server", "--sandbox", "--model", MODEL, "--mode", "accept-edits",
            "--disable-slash-commands", "--settings", json.dumps(settings), "--add-dir", f"{folder}/job", "--output-format", "json", "-p", words]
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", TMPDIR=f"{folder}/tmp")
    return [sys.executable, "-I", f"{HERE}/gatekeeper.py", HOSTS, *fence(argv, folder)], env, ""


def ended(code, log):
    said = next((l for l in log.splitlines() if l.startswith('{"')), None)
    try:
        out = json.loads(said or "")
        wrong, last = out.get("error") or ("" if out.get("status") == "SUCCESS" else log), out.get("response") or log
    except ValueError:  # it stopped before it began
        wrong, last = log or "nothing printed", ""
    room = not wrong or not (said is None or re.search(r"quota|limit|capacity|credit|sign.?in|log ?in|authenticat|eligib|model selection|settings|connect", wrong, re.I))
    return room, f"Exit code {code}. Its last words: {(wrong or last).strip()[-500:] or 'none'}"
