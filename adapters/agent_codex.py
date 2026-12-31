"""Codex without a window, on the ChatGPT sign-in. Its own sandbox, by a profile given here: it reads the system's files and its run's
folder and nothing else of this Mac's, writes only in that folder, and has no network. Tried under `codex exec`: the home and
temp folders, `~/.codex`, a link out, this Mac's ports, ssh, the keychain and app preferences were refused, to its shell, patch and image
tools alike. `~/.codex/config.toml` is not read; `--strict-config` makes an update that drops a setting stop here, not run without it."""
import json
import os
import re
import shutil

HERE = os.path.dirname(os.path.realpath(__file__))
MODEL = "gpt-5.6-luna"  # named, as the default in ~/.codex is refused on the free plan
OPEN_ONLY = True
SHELL = True
ASKS_TESTS = True  # `job test`: `gi` runs them, its own fence stays as it is
CANT_ENFORCE = "its helper agents can't be switched off; they have the same fence"
KEEP = ("HOME", "USER", "LOGNAME", "LANG", "TERM", "SHELL", "CODEX_HOME")  # no keys
OFF = ("plugins", "remote_plugin", "apps", "hooks", "memories", "goals", "shell_snapshot", "multi_agent", "browser_use", "browser_use_external",
       "computer_use", "in_app_browser", "image_generation", "skill_search", "skill_mcp_dependency_install", "tool_suggest")
SIGN_INS = (f"{os.environ.get('CODEX_HOME') or '~/.codex'}/auth.json",)  # its tools can't read it; a second wall
HIDDEN = ("/Users", "/tmp", "/var/tmp", "/var/folders", "/Volumes", "/opt/homebrew/etc", "/opt/homebrew/var", "/usr/local/etc", "/usr/local/var")


def start(run):
    folder = run["folder"]
    for name in ("bin/core", "tmp", "codex", "told"):
        os.makedirs(f"{folder}/{name}", exist_ok=True)
    for name in ("bin/job", "core/__init__.py", "core/job.py"):  # its own copy: the installed one is under the hidden home folder
        shutil.copy(f"{HERE}/../{name}", f"{folder}/bin/{name.removeprefix('bin/')}")
    files = {":root": "read", **{os.path.realpath(p): "deny" for p in (*HIDDEN, os.path.expanduser("~"))}, f"{folder}/bin": "read", f"{folder}/told": "read",
             **{f"{folder}/{n}": "write" for n in ("work", "job", "tmp")}}
    program = shutil.which("codex")
    if program:
        program = os.path.realpath(program)
        files[os.path.dirname(program)] = "read"  # its patch tool starts it again, inside the fence
    table = lambda d: "{" + ",".join(f"{json.dumps(k)}={json.dumps(v)}" for k, v in d.items()) + "}"
    config = {
        "default_permissions": '"gi"', "permissions.gi.filesystem": table(files), "permissions.gi.network.enabled": "false",
        "approval_policy": '"never"', "web_search": '"disabled"', "model_reasoning_effort": '"medium"', "allow_login_shell": "false",
        "projects": "{" + json.dumps(run["work"]) + '={trust_level="untrusted"}}',  # settings an earlier run left in the copy don't count
        "project_doc_max_bytes": "0",  # it would read AGENTS.md from outside the fence, and that could be a link; it opens the file itself
        "check_for_update_on_startup": "false", "analytics.enabled": "false", "sqlite_home": json.dumps(f"{folder}/codex"), "log_dir": json.dumps(f"{folder}/codex")}
    argv = [program or "codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--strict-config", "--skip-git-repo-check",
            "-m", MODEL, "-C", run["work"]]
    argv += [x for k, v in config.items() for x in ("-c", f"{k}={v}")] + [x for n in OFF for x in ("--disable", n)] + ["-"]
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    env.update(PATH=f"{folder}/bin:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin", TMPDIR=f"{folder}/tmp", PYTHONDONTWRITEBYTECODE="1")
    return argv, env, ("Run `job task` and do what it says. If this folder has an AGENTS.md or CLAUDE.md, read that first. "
                       "git doesn't work here and isn't needed. Work alone: don't start other agents. "
                       "Tests that need a server or a browser may not run in your folder: `job test tests/NAME` has files of tests/ run for you and prints what they "
                       "said. Up to 10 times, 3 minutes each, so wait for it to end.")


def ended(code, log):
    wrong, last, events = [], "", 0
    for text in log.splitlines():
        try:
            e = json.loads(text)
            kind = e["type"]
        except (ValueError, TypeError, KeyError):
            continue
        events += 1
        if kind in ("error", "turn.failed"):
            wrong.append(str(e.get("message") or (e.get("error") or {}).get("message")))
        elif kind == "item.completed" and e["item"].get("type") == "agent_message":
            last = e["item"]["text"]
    if not events:  # it stopped before it began: not signed in, or a setting it doesn't know
        wrong = [log]
    said = " ".join(wrong).strip()
    room = not re.search(r"usage limit|rate limit|quota|at capacity|log ?in\b|sign(ed)? in|access token|unauthorized|not supported|loading config", said, re.I)
    return room, f"Exit code {code}. Its last words: {(said or last).strip()[-500:] or 'none'}"
