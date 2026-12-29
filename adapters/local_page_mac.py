"""How the page for this Mac's own browsers (core/local_page.py) is there: launchd holds its port, on both of the addresses `localhost` has, and starts
the page when somebody asks for it. So no other program can be there first, and nothing runs while nobody looks. The agent is written when the page
is first opened from Overview, and takes itself away once the settings don't ask for it any more: launchd starts it for that when their file changes."""
import contextlib
import ctypes
import os
import plistlib
import socket
import subprocess
import sys
import time

LABEL = "com.overview.local-page"
SOCKETS = {"v4": ("127.0.0.1", "IPv4", socket.AF_INET), "v6": ("::1", "IPv6", socket.AF_INET6)}


class Cant(Exception):
    """Why the page can't be opened."""


def path():
    return f"{os.path.realpath(os.path.expanduser('~/Library/LaunchAgents'))}/{LABEL}.plist"  # as launchd says it back


def agent(command, port, settings):
    """`command`: what serves the page. `settings`: the file it hangs on."""
    env = {k: os.environ[k] for k in ("HOME", "GI_CONFIG", "GI_STATE", "TASK_SESSION_STATE") if k in os.environ}
    return {"Label": LABEL, "ProgramArguments": [os.path.realpath(sys.executable), *command], "EnvironmentVariables": {**env, "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"},
            "Sockets": {name: {"SockNodeName": at, "SockServiceName": str(port), "SockFamily": kind, "SockType": "stream"} for name, (at, kind, _) in SOCKETS.items()},
            "WatchPaths": [settings], "ProcessType": "Interactive", "Umask": 0o077, "StandardOutPath": os.devnull, "StandardErrorPath": os.devnull}


def launchctl(*args):
    return subprocess.run(["/bin/launchctl", *args], capture_output=True, text=True, timeout=20)


def loaded():
    """Does launchd have ours? One from another home (a test's, a try-out's) isn't ours to take away."""
    return f"\tpath = {path()}\n" in launchctl("print", f"gui/{os.getuid()}/{LABEL}").stdout


def taken(port):
    """Is somebody else on that port of this Mac?"""
    for at, _, kind in SOCKETS.values():
        with socket.socket(kind) as s:
            s.settimeout(1)
            if s.connect_ex((at, port)) == 0:
                return True
    return False


def there(command, port, settings):
    """See to it that launchd holds the port for this very command."""
    want = plistlib.dumps(agent(command, port, settings))
    with contextlib.suppress(OSError), open(path(), "rb") as f:
        if f.read() == want and loaded():
            return
    away()
    if taken(port):
        raise Cant(f"another program on this Mac has port {port}, so the page can't be there. Nothing was opened")
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    with open(path(), "wb") as f:
        f.write(want)
    for _ in range(10):  # the one before may still be on its way out
        done = launchctl("bootstrap", f"gui/{os.getuid()}", path())
        if done.returncode == 0:
            return
        time.sleep(0.3)
    away()
    raise Cant(f"macOS doesn't let the page run: {(done.stderr or done.stdout).strip()[:200]}")


def away():
    """Take the agent away, and the port with it. The page itself may be who asks: then it ends here."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path())
    if loaded():
        launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")


def handed():
    """The sockets launchd holds for us, which only the program it started gets."""
    lib, out = ctypes.CDLL(None), []
    for name in SOCKETS:
        fds, n = ctypes.POINTER(ctypes.c_int)(), ctypes.c_size_t()
        wrong = lib.launch_activate_socket(name.encode(), ctypes.byref(fds), ctypes.byref(n))
        if wrong:
            raise Cant(f"only launchd starts this ({os.strerror(wrong)})")
        out += [socket.socket(fileno=fds[i]) for i in range(n.value)]
    return out


def show(address):
    """In the browser the person uses."""
    if subprocess.run(["/usr/bin/open", address], capture_output=True, timeout=20).returncode:
        raise Cant("macOS couldn't open the browser")
