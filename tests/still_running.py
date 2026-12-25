"""What a test started and left running. `gi add`, `gi run` and others start a `gi sync` or a `gi look` of their own beside them, which may
still be writing into the test's folder while that is removed: "Directory not empty". `ps` is refused inside the practice lock, so every
Python process of a test says it itself: it holds a lock on a file in `folder`, and hands the open file on to whatever it starts, from its
birth on. A lock that can still not be taken means something still runs."""
import fcntl
import os
import signal
import time

SITE = """import fcntl, os, subprocess
_fd = os.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), str(os.getpid())), os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(_fd, fcntl.LOCK_SH)
_init = subprocess.Popen.__init__


def _named(argv):  # the programs and gi's command, never what follows: a test may put a made-up secret there and look for it in every file
    if not isinstance(argv, (list, tuple)):
        return "a shell line"
    most = 3 if "python" in os.path.basename(str(argv[0])) else 1
    return " ".join(os.path.basename(str(a)) for a in argv[:most])


def _with_it(self, *args, **kw):
    kw["pass_fds"] = (*kw.get("pass_fds", ()), _fd)
    _init(self, *args, **kw)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{os.getpid()}.words"), "a") as f:  # to say what it was, if it won't end
        f.write(f"{self.pid} {_named(args[0] if args else kw.get('args'))}; ")


subprocess.Popen.__init__ = _with_it
"""


def watch(folder):
    """Make `folder`; it goes on PYTHONPATH."""
    os.mkdir(folder)
    with open(f"{folder}/sitecustomize.py", "w") as f:
        f.write(SITE)


def running(folder):
    """{pid: what it started} of the files somebody still holds: the process itself, or one that it started."""
    out = {}
    for name in os.listdir(folder):
        if name.isdigit():
            with open(f"{folder}/{name}", "rb") as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    try:
                        with open(f"{folder}/{name}.words", errors="replace") as words:
                            out[int(name)] = words.read()
                    except FileNotFoundError:
                        out[int(name)] = "it started nothing"
    return out


def stop(folder):
    """End what still runs, and what that started. Only for a test that leaves something hanging on purpose, after its last check."""
    for pid, started in running(folder).items():
        for child in [pid, *(int(word.split()[0]) for word in started.split("; ") if word[:1].isdigit())]:
            try:
                os.kill(child, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):  # ended already
                pass


def wait(folder, seconds=30):
    """Until nothing the test started still runs. What won't end is stopped, and the test fails and says what it was."""
    end = time.monotonic() + seconds
    left = running(folder)
    while left:
        if time.monotonic() > end:
            for pid in left:
                try:
                    os.kill(pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
            raise AssertionError(f"still running {seconds}s after the test, and stopped: {left}")
        time.sleep(0.02)
        left = running(folder)
