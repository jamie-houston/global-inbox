"""What a test run made goes when it ends, however it ends: done, failed, Ctrl-C or killed. `paths.py` imports this, so
it holds for every Python test. A copy of this process stands beside it and waits for a pipe to close, which the system does when a process
dies. Then it ends what still runs in the folders this process made with `tempfile`, removes them, and stops the practice `hc` if this run
started it. Only inside the practice lock: that lets no signal out of the run, so a process number used again can never be somebody else's."""
import atexit
import contextlib
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import practice_lock
import still_running

ME = os.getpid()
HC = f"{os.path.expanduser('~')}/.local/bin/hc" if os.environ.get("HC_SESSION") == "p" else None  # practice has one of its own


def _run(*argv):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(argv, 1, "", str(e))


def _served():
    return bool(HC) and _run("/usr/bin/pgrep", "-f", f"^{HC} serve$").returncode == 0  # not `hc`: any command of it starts one


def _stop_hc():
    """Not one that somebody has a terminal in. That of a test that failed or was killed ends within a minute by itself."""
    end, waits = time.monotonic() + 70, False
    while _served() and time.monotonic() < end:
        if json.loads(_run(HC, "ls", "--json").stdout or "{}").get("terminals") == []:
            _run(HC, "server", "stop")
            return
        if not waits and os.fork():  # the test needn't wait for that
            return
        waits = True
        time.sleep(1)


def starts_hc():
    """Say so before starting the practice `hc`. Every run by hand shares it, so one that didn't start it leaves it alone."""
    if _pipe is not None and HC and not _served():
        os.write(_pipe, b"hc\n")


def _after(pipe):
    with open(pipe) as f:
        said = f.read().split("\n")[:-1]  # until the test is gone
    folders = [x for x in said if x != "hc"]
    for folder in folders:
        for _ in range(20):  # A `gi run` may start another program while it is being ended
            if not os.path.isdir(f"{folder}/alive") or not still_running.running(f"{folder}/alive"):
                break
            still_running.stop(f"{folder}/alive")
            time.sleep(0.1)
    if folders:  # A server or an agent with the folder in its command
        _run("/usr/bin/pkill", "-9", "-f", "|".join(x.replace(".", r"\.") for x in folders))
    for folder in folders:
        for path in (folder, *glob.glob(f"{glob.escape(folder)}-*")):  # some tests put a second one beside it, by that name
            shutil.rmtree(path, ignore_errors=True)
    if "hc" in said:
        _stop_hc()


def _start():
    sys.stdout.flush()
    mine, ours = os.pipe()
    beside = os.fork()
    if beside:
        os.close(mine)
        return beside, ours
    try:
        os.setsid()  # what kills the test's group leaves this one
        null = os.open(os.devnull, os.O_RDWR)
        for n in (0, 1, 2):
            os.dup2(null, n)
        os.closerange(3, mine)
        os.closerange(mine + 1, 256)
        _after(mine)
    finally:
        os._exit(0)


_beside, _pipe = _start() if practice_lock.locked() else (None, None)
_mkdtemp = tempfile.mkdtemp


def mkdtemp(*args, **how):
    folder = _mkdtemp(*args, **how)
    with contextlib.suppress(OSError):  # no helper: the test itself goes on
        os.write(_pipe, f"{folder}\n".encode())
    return folder


if _beside:
    tempfile.mkdtemp = mkdtemp  # `TemporaryDirectory` makes its folder with it too


@atexit.register
def _over():
    """The first one registered, so the last to run."""
    if not _beside or os.getpid() != ME:  # not locked, or a copy of the test's own
        return
    os.close(_pipe)
    end = time.monotonic() + 20
    with contextlib.suppress(ChildProcessError):
        while time.monotonic() < end and os.waitpid(_beside, os.WNOHANG) == (0, 0):
            time.sleep(0.01)
