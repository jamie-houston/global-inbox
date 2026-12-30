"""Runs a repo's tests on code an agent wrote. The practice lock (writes only in `folder`, no network
but this Mac, no keychain), and reads of the home and temp folders refused too: what a test prints is handed back to the agent,
so a test must not be able to read the vault or a key. Tests may start servers and call them; a port that something else on this Mac
has when they start is refused (one that opens later isn't). Where the list of them can't be trusted, nothing is started."""
import json
import os
import pwd
import re
import socket
import subprocess
import sys

import practice_lock
from core import settings

SERVICES = ("com.apple.system.opendirectoryd.libinfo", "com.apple.system.notification_center", "com.apple.system.logger", "com.apple.FSEvents")  # who a user is, and what the system's own libraries say


def taken(listing, kind):
    """The ports in use, from what `netstat -an` prints. `kind`: tcp (those that listen) or udp."""
    rows = (line.split() for line in listing.splitlines() if line.startswith(kind) and (kind == "udp" or "LISTEN" in line))
    return sorted({int(m[1]) for m in (re.search(r"\.(\d+)$", r[3]) for r in rows) if m})


class Blind(Exception):
    """The list of the ports other programs have can't be had, so a fence that shuts them can't be made."""

    def __init__(self):
        super().__init__(f"Nothing was started: macOS doesn't show this Python ({sys.executable}) which ports other programs have, so the fence couldn't shut them; "
                         "put /usr/bin before Homebrew in your PATH, so that Apple's /usr/bin/python3 is used, and try again from a terminal.")


def others():
    """Rules that refuse the ports other programs have. macOS shows some Pythons (Homebrew's) none of them, not even their own, and says nothing is wrong: so the
    list counts only if it names a port opened here to try it. That one is refused too: another program can have the same number under this Mac's other kind of address.
    The page on this Mac is always among them, in use or not: what is behind a fence may not be there first, nor ask it for anything."""
    out = [f'(deny network-outbound (remote tcp "localhost:{settings.LOCAL_PORT}"))', f'(deny network-bind (local tcp "localhost:{settings.LOCAL_PORT}"))']
    for kind, sort in (("tcp", socket.SOCK_STREAM), ("udp", socket.SOCK_DGRAM)):
        with socket.socket(socket.AF_INET, sort) as own:
            own.bind(("127.0.0.1", 0))
            if kind == "tcp":
                own.listen()
            try:
                listing = subprocess.run(["/usr/sbin/netstat", "-an", "-p", kind], capture_output=True, text=True, check=True).stdout
            except (OSError, subprocess.CalledProcessError):
                raise Blind from None
            ports, mine = taken(listing, kind), own.getsockname()[1]
        if mine not in ports:
            raise Blind
        out += [f'(deny network-outbound (remote {kind} "localhost:{port}"))' for port in ports]
    return out


def check():
    """Before anything that costs: raises Blind if a fence couldn't be made. In the practice lock none is."""
    if not practice_lock.locked():
        others()


def hidden(home):
    """The rule for what no fence shows: every home folder, the temp folders, other disks, and what is typed in an open terminal."""
    return f"(deny file-read* {' '.join(f'(subpath {json.dumps(os.path.realpath(p))})' for p in (home, '/Users', '/tmp', '/var/tmp', '/var/folders', '/Volumes'))} (regex #\"^/dev/tty\"))"


def stays(folder):
    """The rule that keeps an agent's folders where they are: else it puts a link in place of one, and `gi`, which has no fence, goes where that leads."""
    return f"(deny file-write-unlink {' '.join(f'(literal {json.dumps(p)})' for p in (folder + '/work', folder + '/job', folder + '/tmp'))})"


def shut(*services):
    """The rules every fence has, an agent's and the tests': no names of all files on the disk, nothing of other programs (what they were started with has
    their keys in it), and none of macOS's own programs that would act for it, but `services`."""
    return ("(deny mach-lookup)", f"(allow mach-lookup {' '.join(f'(global-name {json.dumps(s)})' for s in services)})",
            "(deny file-search)", '(deny sysctl-read (sysctl-name-prefix "kern.proc"))', "(deny process-info*)", "(allow process-info* (target same-sandbox))",
            "(deny user-preference-write)", "(deny lsopen)", "(deny appleevent-send)", "(deny job-creation)", "(deny signal)", "(allow signal (target same-sandbox))")


def by_rules(profile, argv, **given):
    """`argv`, started under these rules. `given`: the names in them that are filled in at the start; "" for one the gatekeeper fills."""
    return [practice_lock.SANDBOX, *(x for k, v in given.items() for x in ("-D", f"{k}={v}")), "-p", profile, *argv]


def command(argv, folder, reads=(), own=()):
    """`argv`, fenced to `folder`. `reads`: folders under home it may also read (a node or python that lives there). `own`: folders to read that an
    agent can change while this runs. They are real paths already and aren't resolved again: a link put in their place then opens nothing."""
    if practice_lock.locked():  # a test of `gi` is locked already, and locks don't nest
        return argv
    home = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    inside = lambda paths: " ".join(f"(subpath {json.dumps(os.path.realpath(os.path.expanduser(p)))})" for p in paths)
    above = []
    for path in (os.path.realpath(folder), *own):
        while path != "/":  # git looks at (not into) each folder above its own, and so does what resolves a path
            path = os.path.dirname(path)
            above.append(f"(literal {json.dumps(path)})")
    profile = "\n".join((
        practice_lock.profile([folder]),
        *others(),
        hidden(home), '(deny file-write* (regex #"^/dev/tty"))',
        f"(allow file-read* {' '.join([inside([folder, *reads]), *(f'(subpath {json.dumps(p)})' for p in own)])})",
        f"(allow file-read-metadata {' '.join(above)})",
        # a terminal it opened itself is its own; `/dev/tty` is that one or none, as `gi` starts the tests in a session without one
        '(allow file-read* file-write* file-ioctl (literal "/dev/tty") (require-all (regex #"^/dev/ttys[0-9]+$") (extension "com.apple.sandbox.pty")))',
        *shut(*SERVICES)))
    return [practice_lock.SANDBOX, "-p", profile, *argv]


def env(folder):
    """No keys: only these, with a throwaway home."""
    for name in ("home", "tmp"):
        os.makedirs(f"{folder}/{name}", exist_ok=True)
    return {"HOME": f"{folder}/home", "TMPDIR": f"{folder}/tmp", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin",
            "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
