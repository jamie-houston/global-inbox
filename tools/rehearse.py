"""Before `install mac` switches: the new copy's reading commands run on a copy of today's data, and what they
give is held against the new copy's shapes. `bin/global-inbox` is the one caller.

The copy is a made-up home in `~/.local/state/global-inbox/rehearsal`: the state folders, the notes (never `private/`), the sessions, and
what Hermes and `hc` answer now. The commands run there locked (practice_lock.py), so they can write nowhere else and reach nothing.
Nothing they print is shown: only field names that the copy's own code writes. The folder is removed afterwards."""
import contextlib
import glob
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

import practice_lock
import settings
import shapes
import at_home  # this is only on the owner's Mac

# (shape, command, arguments)
READS = (("task-session-board", "task-session", ("board",)), ("task-session-questions", "task-session", ("questions",)),
         ("task-session-projects", "task-session", ("projects",)), ("task-session-cards", "task-session", ("cards",)),
         ("task-session-topics", "task-session", ("topics", "--json")), ("task-session-glance", "task-session", ("projects-at-a-glance", "--json")),
         ("task-session-messages", "task-session", ("messages",)), ("task-session-mail", "task-session", ("mail",)),
         ("gi-status", "gi", ("status", "--json")),
         ("gi-queue", "gi", ("queue", "--json")), ("gi-questions", "gi", ("questions", "--json")), ("gi-messages", "gi", ("messages", "--json")))


def run(new, live, home, state, host_given, private=True):
    """`new`: the copy that would go live. `live`: the folder that is live now, asked only when a command of `new` fails, to tell a
    broken command from one that can't be tried here. -> what is wrong, a line each. `private`: False leaves `gi`'s private.jsonl out."""
    reads = [r for r in READS if os.path.isfile(f"{new}/shapes/{r[0]}.json") and os.path.isfile(f"{new}/bin/{r[1]}")]
    if not reads:
        return []
    folder = f"{os.path.realpath(home)}/.local/state/global-inbox/rehearsal"  # one place: what a killed install left goes at the next one
    found = []
    with _stoppable():
        try:
            _remove(folder)
            answers = _ask_outside(state, host_given)
            made = _home(f"{folder}/new", home, state, answers, private)
            code = _strings(new)
            failed = []
            for read in reads:
                name, program, args = read
                r = _read(new, made, program, args)
                if r.returncode:
                    failed.append((read, r))
                    continue
                try:
                    found += [f"rehearsal: `{program} {args[0]}`: {line}" for line in _differs(new, name, json.loads(r.stdout), code)]
                except ValueError:
                    found.append(f"rehearsal: `{program} {args[0]}` gave something that isn't JSON")
            if failed:  # a fresh copy, so the live code doesn't read what the new one may have written
                again = _home(f"{folder}/live", home, state, answers, private)
                for (name, program, args), r in failed:
                    if os.path.isfile(f"{live}/bin/{program}") and _read(live, again, program, args).returncode == 0:
                        found.append(f"rehearsal: `{program} {args[0]}` fails on today's data ({_kind(r)}); the live one doesn't")
                    else:
                        print(f"rehearsal: couldn't try `{program} {args[0]}`: it fails, and so does the live one ({_kind(r)}).")
            saved = f"{made}/.local/state/task-session/state.json"
            if os.path.isfile(saved) and os.path.isfile(f"{new}/shapes/task-session-state.json"):
                with open(saved) as f:
                    found += [f"rehearsal: today's state.json: {line}" for line in _differs(new, "task-session-state", json.load(f), code)]
        except Exception as e:  # its words may be data: only what kind it was
            found.append(f"rehearsal: it couldn't be done ({type(e).__name__}), so the new copy wasn't tried")
        finally:
            _remove(folder)
    if not found:
        print(f"rehearsal: {len(reads)} reading command(s) of the new copy gave their shapes on a copy of today's data.")
    return found


STOPS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


@contextlib.contextmanager
def _stoppable():
    """A stop (kill, a closed window) goes the same way as Ctrl-C, so the copy is removed. Only the first one does anything: a second
    would break off what the first set going."""
    stopped = []

    def stop(signum, _):
        if not stopped:
            stopped.append(signum)
            raise KeyboardInterrupt
    before = {s: signal.signal(s, stop) for s in STOPS}
    try:
        yield
    finally:
        for s, handler in before.items():
            signal.signal(s, handler)


def _remove(folder):
    """Gone, also if something a command started is still writing into it. A stop that comes meanwhile waits until it is."""
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
    try:
        for _ in range(100):
            shutil.rmtree(folder, ignore_errors=True)
            if not os.path.lexists(folder):
                return
            time.sleep(0.2)
        print(f"rehearsal: couldn't remove {folder}: it holds a copy of today's data, remove it by hand.")
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def _output(argv, seconds=30):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=seconds, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def _ask_outside(state, host_given):
    """What Hermes and `hc` say now, both only read. Without Hermes, the tasks `task-session` read last."""
    answers = {"board": None, "ls": _output(["hc", "ls", "--json"]), "get": {}}
    for term in (json.loads(answers["ls"])["terminals"] if answers["ls"] else []):
        got = _output(["hc", "get", term["address"], "--json"]) if term.get("state") == "live" else None
        if got and re.fullmatch(r"[\w.-]+", term["address"]):
            answers["get"][term["address"]] = got
    scripts = settings.get("server.scripts")
    for host in settings.get("server.hosts") or [host_given]:
        answers["board"] = _output(["ssh", "-o", "ConnectTimeout=10", host, shlex.join(["python3", f"{scripts}/what-now.py", "board"])], 60)
        if answers["board"]:
            break
    if not answers["board"]:
        try:
            with open(f"{state}/projects-cache.json") as f:
                answers["board"] = json.dumps({"columns": json.load(f)["tasks"]["columns"]})
            print("rehearsal: Hermes gave no task list, so the one read last is used.")
        except (OSError, ValueError, KeyError, TypeError):
            print("rehearsal: Hermes gave no task list, and none was read before.")
    return answers


def _tree(source, to, ignore=None):
    """Copy a folder that others are writing in: a file that goes while it is copied is no reason to give up."""
    if os.path.isdir(source):
        try:
            shutil.copytree(source, to, symlinks=True, dirs_exist_ok=True, ignore=ignore)
        except shutil.Error as e:
            if any(os.path.lexists(one[0]) for one in e.args[0]):
                raise


def _home(made, home, state, answers, private):
    """The made-up home: every file at the same place under it as under the real one."""
    os.makedirs(made)
    os.chmod(os.path.dirname(made), 0o700)

    def there(path):
        rel = os.path.relpath(path, home)
        return f"{made}/outside{os.path.abspath(path)}" if rel.startswith("..") else f"{made}/{rel}"

    def write(path, text, mode=0o600):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", opener=lambda p, flags: os.open(p, flags, mode)) as f:
            f.write(text)

    left_out = [] if private else ["private.jsonl"]
    usual = f"{home}/.local/state/task-session"
    gi = os.environ.get("GI_STATE") or (f"{home}/.local/state/gi" if os.path.realpath(state) == os.path.realpath(usual) else f"{state}/gi")
    for source, to in ((state, f"{made}/.local/state/task-session"), (gi, f"{made}/.local/state/gi")):
        _tree(source, to, shutil.ignore_patterns("*.lock", "*.tmp", *left_out))
    vault = settings.get("vault")
    notes = there(vault)
    for top in ("areas", "resources", "_hermes"):
        for at, dirs, names in os.walk(f"{vault}/{top}"):
            dirs[:] = [d for d in dirs if d.lower() != "private"]
            for name in names:
                if name.endswith(".md"):
                    to = f"{notes}/{os.path.relpath(at, vault)}/{name}"
                    os.makedirs(os.path.dirname(to), exist_ok=True)
                    with contextlib.suppress(FileNotFoundError):  # renamed since it was listed
                        shutil.copy2(f"{at}/{name}", to)  # with its time: a note just written is left alone a while
    os.makedirs(f"{made}/.claude/projects")
    _tree(f"{home}/.claude/sessions", f"{made}/.claude/sessions")
    for project in glob.glob(f"{home}/.claude/projects/*"):
        if "-private" not in os.path.basename(project).lower():  # cloned, so a gigabyte takes seconds and no room
            subprocess.run(["/bin/cp", "-cRp", project, f"{made}/.claude/projects/"], capture_output=True)
    for name in ("projects-cache.json", "sessions.json"):  # they hold paths under the home: the copy's are under this one
        path = f"{made}/.local/state/task-session/{name}"
        if os.path.isfile(path):
            stamp = os.stat(path)
            with open(path) as f:
                text = f.read()
            write(path, text.replace(f"{home}/", f"{made}/"))
            os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    with open(settings.file()) as f:
        ours = json.load(f)
    ours["vault"] = notes
    write(f"{made}/.config/gi/settings.json", json.dumps(ours))
    for name, text in (("board.json", answers["board"]), ("ls.json", answers["ls"]), *((f"get-{a}.json", t) for a, t in answers["get"].items())):
        if text:
            write(f"{made}/answers/{name}", text)
    at = shlex.quote(f"{made}/answers")
    # A put-off that Hermes hasn't had is sent before the board is read: refused as by a server that was reached, so it takes nothing
    write(f"{made}/.local/bin/ssh", f'#!/bin/sh\ncase "$*" in *"what-now.py board") exec cat {at}/board.json;;\n'
                                    f'*"todoist-ops.py snoozes "*) echo "rehearsal: nothing is taken" >&2; exit 1;; esac\n'
                                    f"echo 'ssh: connect to host rehearsal: no network here' >&2\nexit 255\n", 0o700)
    write(f"{made}/.local/bin/hc", f'#!/bin/sh\ncase "$1" in ls) exec cat {at}/ls.json;; get) exec cat {at}/get-"$2".json;; esac\nexit 1\n', 0o700)
    for name in ("herdr", "herdr-app", "claude", at_home.DESK):
        write(f"{made}/.local/bin/{name}", "#!/bin/sh\nexit 1\n", 0o700)
    os.makedirs(f"{made}/tmp")
    return made


def _read(copy, made, program, args):
    env = {"HOME": made, "PATH": f"{made}/.local/bin:/usr/bin:/bin", "TMPDIR": f"{made}/tmp", "PYTHONDONTWRITEBYTECODE": "1",
           "LANG": os.environ.get("LANG", "en_US.UTF-8"), "TASK_SESSION_NO_FOCUS": "1", practice_lock.MARK: "1"}
    command = [sys.executable, f"{copy}/bin/{program}", *args]
    if not practice_lock.locked():  # a test of `install` is locked already, and locks don't nest
        command = practice_lock.command(command, [made])
    try:
        return subprocess.run(command, cwd=made, env=env, capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, 1, "", "TimeoutExpired: no answer in 180 seconds")


def _kind(r):
    """Of a failed command, only what kind of error: its words may be data."""
    last = (r.stderr.strip().splitlines() or [""])[-1]
    named = re.match(r"(?:\w+\.)*(\w*(?:Error|Exception|Expired|Exit|Stop))\b", last)
    return named[1] if named else f"exit {r.returncode}"


def _strings(copy):
    """Every word the copy's code has in quotes."""
    found = set()
    for path in [f"{copy}/bin/task-session", *glob.glob(f"{copy}/tools/sessions*.py"), f"{copy}/bin/gi", *glob.glob(f"{copy}/core/*.py"), *glob.glob(f"{copy}/commands/*.py")]:
        with contextlib.suppress(OSError), open(path, encoding="utf-8") as f:
            found.update(re.findall(r"""["']([A-Za-z_][\w-]*)["']""", f.read()))
    return found


def _differs(copy, name, actual, code):
    """Where `actual` differs from the copy's shape. A name in the path that the code doesn't have may be data, so it isn't said."""
    with open(f"{copy}/shapes/rules.json", encoding="utf-8") as f:
        rules = json.load(f).get(name, {})
    out = []
    for line in shapes.problems(shapes.spec(shapes.load(name, f"{copy}/shapes")), actual, "$", rules):
        path, what = line.rsplit(": ", 1)
        path = re.sub(r"\.([^.\[\]]+)", lambda m: m[0] if m[1] in code else ".(a name of its own)", path)
        out.append(f"{path}: {what}")
    return sorted(set(re.sub(r"\[\d+\]", "[]", line) for line in out))[:12]
