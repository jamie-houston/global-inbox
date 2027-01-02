"""One run of the tests: test files side by side, each locked in a throwaway home of its own with its own
copy of the code, and one whole run at a time on this Mac, an install first in line. `bin/global-inbox` is the one caller."""
import concurrent.futures
import contextlib
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import statistics
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time

import practice_lock

# for tests where the owner's values (at_home.py) can't be had: a clone's, and a run behind the tests' fence
MADE_UP = {"me": "robin", "desk": "deskbot", "work_label": "made-up-label", "vault": "Documents/ownnotes", "older": "old-private",
           "code_folder": "areas/work/code", "inbox": "areas/work/work inbox.md", "folders": ["areas/work/code", "areas/work"]}
SIDE = 6 if (os.cpu_count() or 1) >= 10 and not os.environ.get("GITHUB_ACTIONS") else 4  # files at a time: six was tried on ten cores
ALONE_SIDE = 1  # how many of `ALONE` at a time. Two were tried: on a busy Mac two files then failed on their time limits alone
# after the others, with none of those beside them: they start many programs of their own, or their limits are in seconds
ALONE = ("test_gi.py", "test_gi_hub.py", "test_gi_page.py", "test_private_guard.py", "test_road.py", "test_said.py")
# the slowest go first, so none of them is what the others end up waiting for. Only speed depends on this list
SLOW = ("test_global_inbox.py", "test_compare.py", "test_hermes_apply.py", "test_private_word.py", "test_private_commands.py", "test_private_sessions.py", "test_private_shown.py",
        "test_gi_store.py", "test_shapes.py", "test_task_session.py")
LIMIT = 600  # seconds for one file
COUNTS = 24 * 3600  # how long a passed whole run counts for the same files
# what decides how a run runs: a pass counts only for an install whose own are the same
RUNNER = ("bin/global-inbox", "tools/github_run.py", "tools/one_run.py", "tools/practice_lock.py")

# Started by git itself (a hook, an alias, `rebase --exec`), a run is told which repo it is in, and that outranks `git -C`: in a
# worktree `give_git` then took `origin` out of the real repo. Every git call here and in `global-inbox` names its folder instead.
for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_PREFIX"):
    os.environ.pop(name, None)


def _take(f, how=fcntl.LOCK_EX):
    try:
        fcntl.flock(f, how | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


@contextlib.contextmanager
def one_install():
    """One install at a time, from its start to its end. It is not a run's turn: an install whose tests need no run waits for no run.
    Taken before the turn, never while holding it."""
    folder = f"{os.path.expanduser('~')}/.local/state/global-inbox"
    os.makedirs(folder, exist_ok=True)
    with open(f"{folder}/test-one-install", "a") as f:
        if not _take(f):
            print("waiting: another install has its turn. This one starts by itself.", flush=True)
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


@contextlib.contextmanager
def queue(what, install=False):
    """One whole run at a time: the others wait here and start by themselves. While an install waits, no other run takes the turn.
    The locks are the kernel's, so a run that is killed lets go of them. The folder is this HOME's, so the runs that a test starts
    inside its throwaway home queue among themselves."""
    folder = f"{os.path.expanduser('~')}/.local/state/global-inbox"
    os.makedirs(folder, exist_ok=True)
    with open(f"{folder}/test-turn", "a+") as turn, open(f"{folder}/test-install-waits", "a") as first:
        if install:
            fcntl.flock(first, fcntl.LOCK_SH)
        told = False
        while True:
            if install or _take(first):  # not installing: only when no install waits
                got = _take(turn)
                if not install:
                    fcntl.flock(first, fcntl.LOCK_UN)
                if got:
                    break
            if not told:
                turn.seek(0)
                print(f"waiting: another run has its turn ({turn.read().strip() or 'or an install waits for one'}). "
                      f"This one starts by itself.", flush=True)
                told = True
            time.sleep(0.5)
        turn.truncate(0)
        turn.write(f"{what}, process {os.getpid()}\n")
        turn.flush()
        yield


def version_of(node):
    return subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip() if node else ""


def _digest(root, names):
    """One hash of these files of `root`: each one's name, whether it may be run, and its bytes (a link: where it leads)."""
    h = hashlib.sha256()
    for name in sorted(names):
        path = f"{root}/{name}"
        if os.path.islink(path):
            what = f"link {os.readlink(path)}".encode()
        else:
            with open(path, "rb") as f:
                what = (b"x " if os.fstat(f.fileno()).st_mode & 0o100 else b"- ") + f.read()
        h.update(os.fsencode(name) + b"\0" + hashlib.sha256(what).digest())
    return h.hexdigest()


def fingerprint(copy, node):
    """What a run of the folder `copy` ran on: every file in it (its git's own aside), the macOS, the language, the Python and the node."""
    names = []
    for folder, folders, found in os.walk(copy):
        links = [d for d in folders if os.path.islink(f"{folder}/{d}")]
        folders[:] = [d for d in folders if d != ".git"]
        names += [os.path.relpath(f"{folder}/{f}", copy) for f in found + links]
    on = [_digest(copy, names), platform.platform(), os.environ.get("LANG", "en_US.UTF-8"), sys.version, os.path.realpath(sys.executable), node and os.path.realpath(node), version_of(node)]
    return hashlib.sha256(json.dumps(on).encode()).hexdigest()


def _runner(root):
    return _digest(root, [n for n in RUNNER if os.path.exists(f"{root}/{n}")])


def _record(key):
    return f"{os.path.expanduser('~')}/.local/state/global-inbox/passed/{key}.json"


def _seal(record):
    """Not a secret: it tells a record that a run wrote from one typed in or changed, not from one that was set out to be faked."""
    return hashlib.sha256(("a whole run passed " + json.dumps(record, sort_keys=True)).encode()).hexdigest()


def forget(key):
    """A run of these files begins: whatever passed before doesn't count unless this one passes too."""
    with contextlib.suppress(FileNotFoundError):
        os.remove(_record(key))


def write_passed(key, runner, root, count, seconds, where=None):
    """A whole run passed: `runner` is the folder of the command that ran it, `root` the one it tested."""
    os.makedirs(os.path.dirname(_record(key)), exist_ok=True)
    for old in os.scandir(os.path.dirname(_record(key))):
        if time.time() - old.stat().st_mtime > COUNTS:
            os.remove(old.path)
    record = {"at": time.time(), "key": key, "runner": _runner(runner), "root": root, "files": count, "seconds": round(seconds), **({"where": where} if where else {})}
    with open(_record(key) + ".new", "w") as f:
        json.dump({**record, "seal": _seal(record)}, f)
    os.replace(_record(key) + ".new", _record(key))


def trusted(key, runner):
    """The passed run that counts for these files, for the command in the folder `runner`: -> (record, "") or (None, why not)."""
    try:
        with open(_record(key)) as f:
            record = json.load(f)
        seal = record.pop("seal")
        if seal != _seal(record) or record["key"] != key:
            raise ValueError
    except FileNotFoundError:
        return None, ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, f"{_record(key)} wasn't written by a run, so it doesn't count."
    if not 0 <= time.time() - record["at"] < COUNTS:
        return None, "the run of these files that passed is over 24 hours old."
    if record["runner"] != _runner(runner):
        return None, "the run of these files that passed was run by another version of the test runner."
    return record, ""


def keep_seconds(took, seconds):
    """A whole run passed: a line with each file's seconds stays, as the run's own output doesn't. Only for counting
    (where the building time goes); nothing decides by it."""
    path = f"{os.path.expanduser('~')}/.local/state/global-inbox/whole-runs.jsonl"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps({"at": round(time.time()), "seconds": round(seconds), "sid": os.environ.get("CLAUDE_CODE_SESSION_ID"), "files": took}) + "\n")


def files(copy, folder, only=None):
    there = os.listdir(f"{copy}/{folder}") if os.path.isdir(f"{copy}/{folder}") else []
    return sorted(f for f in there if f.startswith("test_") and f.endswith((".py", ".mjs")) and (not only or f in only))


def part(names, seconds, i, n):
    """Part i (from 1) of these files, for a run split over n machines: the longest first, each to the part that has least to do.
    `seconds`: {file: how long it took}; one not in it counts as a middle one. Files of `ALONE` share their machine `ALONE_SIDE` at a
    time, the others `SIDE` at a time. Every machine works this out for itself, so it must come out alike on each."""
    middle = statistics.median(seconds.values()) if seconds else 1
    load, parts = [0] * n, [[] for _ in range(n)]

    def takes(name):
        return seconds.get(name, middle) / (ALONE_SIDE if name in ALONE else SIDE)

    for name in sorted(names, key=lambda f: (-takes(f), f)):
        least = load.index(min(load))
        load[least] += takes(name)
        parts[least].append(name)
    return sorted(parts[i - 1])


def copy_of(root, target):
    """The working folder `root` as an install would copy it, uncommitted changes and all: what git has or would add, links as the
    files they lead to. A folder that isn't a git repo (a number, or `gi`'s copy of one) is copied whole. -> a word on what it is."""
    r = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True)
    top = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if r.returncode or top.returncode or os.path.realpath(top.stdout.strip()) != os.path.realpath(root):
        shutil.copytree(root, target, ignore=shutil.ignore_patterns(".git", "__pycache__", ".saved"))
        return "not a git repo, copied whole"
    os.makedirs(target)
    for name in filter(None, os.fsdecode(r.stdout).split("\0")):
        source = f"{root}/{name}"
        if not os.path.exists(source):  # deleted and not yet committed
            continue
        os.makedirs(os.path.dirname(f"{target}/{name}"), exist_ok=True)
        (shutil.copytree if os.path.isdir(source) else shutil.copy2)(source, f"{target}/{name}")
    changed = subprocess.run(["git", "-C", root, "status", "--porcelain"], capture_output=True, text=True).stdout.splitlines()
    give_git(root, target)
    return f"with {len(changed)} uncommitted change(s)" if changed else "as committed"


def give_git(root, copy, commit="HEAD"):
    """A git in `copy` for the tests that run an older version: the history of the repo `root`, standing at `commit`. The objects are
    read where they are, so it is small in every test's home, and it has no remote to push to."""
    def git(at, *args):
        r = subprocess.run(["git", "-C", at, *args], capture_output=True, text=True, check=True)
        return r.stdout.strip()

    try:
        sha = git(root, "rev-parse", "--verify", "-q", f"{commit}^{{commit}}")
    except subprocess.CalledProcessError:
        return  # nothing committed yet
    common = os.path.join(root, git(root, "rev-parse", "--git-common-dir"))
    with tempfile.TemporaryDirectory() as work:
        git(work, "clone", "-q", "--shared", "--no-checkout", common, f"{work}/clone")
        shutil.move(f"{work}/clone/.git", f"{copy}/.git")
    git(copy, "remote", "remove", "origin")
    git(copy, "update-ref", "--no-deref", "HEAD", sha)
    git(copy, "reset", "-q")  # the index only: the files stay as they were copied


def skipped(name, out):
    """How many tests were skipped, from the count unittest or node ends with."""
    found = r"^(?:OK|FAILED) \(.*?\bskipped=(\d+)" if name.endswith(".py") else r"^(?:#|ℹ) skipped (\d+)$"
    return sum(int(n) for n in re.findall(found, out, re.M))


def ran_none(name, out):
    """Did no test run? A file that is empty, or has no test, or skipped every one, ends without an error too."""
    if name.endswith(".py"):
        total = sum(int(n) for n in re.findall(r"^Ran (\d+) tests? in ", out, re.M))
    else:  # node counts a file without a test as one test, named after the file
        total = sum(int(n) for n in re.findall(r"^(?:#|ℹ) tests (\d+)$", out, re.M))
        total -= len(re.findall(rf"^(?:ok \d+ -|✔) (?:\S*/)?{re.escape(os.path.basename(name))}(?: \(|$)", out, re.M))
    return total <= skipped(name, out)


@contextlib.contextmanager
def compiled_library():
    """Python's own library compiled once for the whole run, as environment for its test files. Apple's Python keeps what it compiled
    under HOME, so in every test's new home each program it started compiled the library again, three times as long. The tests' lock
    lets them read this folder, not write into it, so no test leaves anything there for another. A Python that keeps it beside its
    library instead (`pycache_prefix` unset) needs none."""
    there = practice_lock.locked() and os.environ.get("PYTHONPYCACHEPREFIX")  # a run that a test of a run started: the outer run's
    if there or not sys.pycache_prefix:
        yield {"PYTHONPYCACHEPREFIX": there} if there else {}
        return
    with tempfile.TemporaryDirectory() as folder:
        folder = os.path.realpath(folder)
        subprocess.run([sys.executable, "-I", "-X", f"pycache_prefix={folder}", "-m", "compileall", "-q", "-x", r"/(test|tests|idlelib|lib2to3|site-packages)/", sysconfig.get_paths()["stdlib"]],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # -I: nothing from the folder it was started in, or of the owner's. What isn't there is compiled as before
        yield {"PYTHONPYCACHEPREFIX": folder}


def run(copy, folder, names, node, said, stand_ins, took):
    """Run these test files of `copy`; `stand_ins`: the commands that fail in their homes. `took` is filled: {file: its seconds}. A line each as it ends. -> ({file: what `said(file, output)` gives} of those that failed, how many tests were skipped)."""
    going, failed, stopping, missed = set(), {}, threading.Event(), []

    def one(name):
        file = f"{folder}/{name}"
        with tempfile.TemporaryDirectory() as home:
            home = os.path.realpath(home)  # the lock matches real paths
            os.makedirs(f"{home}/.local/bin")
            os.mkdir(f"{home}/tmp")
            shutil.copytree(copy, f"{home}/code", symlinks=True)
            for stand_in in stand_ins:
                with open(f"{home}/.local/bin/{stand_in}", "w") as f:
                    f.write("#!/bin/sh\necho 'stand-in: not available in tests' >&2\nexit 1\n")
                os.chmod(f.name, 0o755)
            env = {"HOME": home, "PATH": f"{home}/.local/bin:/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1",
                   "LANG": os.environ.get("LANG", "en_US.UTF-8"), "TMPDIR": f"{home}/tmp", practice_lock.MARK: "1", **compiled}
            env.update({"NODE": node} if node else {})  # for a `.py` test that runs some of the screens' code: node isn't on this PATH
            env.update({k: os.environ[k] for k in ("GITHUB_ACTIONS",) if k in os.environ})  # a timing limit is wider there
            command = [sys.executable, file] if name.endswith(".py") else [node, "--test", file]
            if not practice_lock.locked():  # a test of `install` is locked already, and locks don't nest
                command = practice_lock.command(command, [home])
            if stopping.is_set():
                return
            began = time.monotonic()
            p = subprocess.Popen(command, cwd=f"{home}/code", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors="replace", start_new_session=True)
            going.add(p)
            if stopping.is_set():  # the stop came while it was starting
                _kill(p)
            why = None
            try:
                out = p.communicate(timeout=LIMIT)[0]
            except subprocess.TimeoutExpired:
                _kill(p)
                out, why = p.communicate()[0], f"ran over {LIMIT // 60} minutes"
            going.discard(p)
            if stopping.is_set():
                return
            if not (why or p.returncode) and ran_none(name, out):
                why = "ran no test"
            if why or p.returncode:
                failed[name] = (f"{file} {why}.\n" if why else "") + said(file, out)
            left_out = skipped(name, out)
            missed.append(left_out)
            took[name] = round(time.monotonic() - began, 1)
            print(f"{'FAIL' if name in failed else 'ok  '} {took[name]:6.1f}s  {file}"
                  + (f"  ({left_out} skipped)" if left_out else ""), flush=True)

    def stop(signum, _):
        raise KeyboardInterrupt

    before = {s: signal.signal(s, stop) for s in (signal.SIGTERM, signal.SIGHUP)}
    order = sorted(names, key=lambda n: (n not in SLOW, SLOW.index(n) if n in SLOW else 0, n))
    with compiled_library() as compiled:
        pool = concurrent.futures.ThreadPoolExecutor(SIDE)
        try:
            for alone, side in ((False, SIDE), (True, ALONE_SIDE)):
                pool.shutdown()
                pool = concurrent.futures.ThreadPoolExecutor(side)
                for future in concurrent.futures.as_completed([pool.submit(one, n) for n in order if (n in ALONE) == alone]):
                    future.result()
        except BaseException:
            stopping.set()
            for p in list(going):  # each is in a session of its own, so Ctrl-C doesn't reach it by itself
                _kill(p)
            raise
        finally:
            pool.shutdown(cancel_futures=True)
            for s, handler in before.items():
                signal.signal(s, handler)
    return failed, sum(missed)


def _kill(p):
    """Its whole group, again and again until none of it is left: one signal can miss a program that is just starting. Only while `p`
    isn't reaped, as till then its number is still this group's."""
    end = time.monotonic() + 5
    with contextlib.suppress(ProcessLookupError, PermissionError):  # no one left, or only what has ended
        while p.returncode is None and time.monotonic() < end:
            os.killpg(p.pid, signal.SIGKILL)
            time.sleep(0.01)
