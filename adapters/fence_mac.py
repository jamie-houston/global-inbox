"""Runs a repo's tests on code an agent wrote. The practice lock (writes only in `folder`, no network
but this Mac, no keychain), and reads of the home and temp folders refused too: what a test prints is handed back to the agent,
so a test must not be able to read the vault or a key. Tests may start servers and call them; a port that something else on this Mac
has when they start is refused (one that opens later isn't)."""
import json
import os
import pwd
import re
import subprocess

import practice_lock


def taken(listing, kind):
    """The ports in use, from what `netstat -an` prints. `kind`: tcp (those that listen) or udp."""
    rows = (line.split() for line in listing.splitlines() if line.startswith(kind) and (kind == "udp" or "LISTEN" in line))
    return sorted({int(m[1]) for m in (re.search(r"\.(\d+)$", r[3]) for r in rows) if m})


def others():
    """Rules that refuse the ports other programs have."""
    out = []
    for kind in ("tcp", "udp"):
        listing = subprocess.run(["/usr/sbin/netstat", "-an", "-p", kind], capture_output=True, text=True, check=True).stdout
        out += [f'(deny network-outbound (remote {kind} "localhost:{port}"))' for port in taken(listing, kind)]
    return out


def command(argv, folder, reads=()):
    """`argv`, fenced to `folder`. `reads`: folders under home it may also read (a node or python that lives there)."""
    if practice_lock.locked():  # a test of `gi` is locked already, and locks don't nest
        return argv
    home = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    inside = lambda paths: " ".join(f"(subpath {json.dumps(os.path.realpath(os.path.expanduser(p)))})" for p in paths)
    above, path = [], os.path.realpath(folder)
    while path != "/":  # git looks at (not into) each folder above its own
        path = os.path.dirname(path)
        above.append(f"(literal {json.dumps(path)})")
    profile = "\n".join((
        practice_lock.profile([folder]),
        *others(),
        f"(deny file-read* {inside([home, '/tmp', '/var/folders', '/Volumes'])})",
        f"(allow file-read* {inside([folder, *reads])})",
        f"(allow file-read-metadata {' '.join(above)})",
        "(deny process-info*)", "(allow process-info* (target same-sandbox))"))
    return [practice_lock.SANDBOX, "-p", profile, *argv]


def env(folder):
    """No keys: only these, with a throwaway home."""
    for name in ("home", "tmp"):
        os.makedirs(f"{folder}/{name}", exist_ok=True)
    return {"HOME": f"{folder}/home", "TMPDIR": f"{folder}/tmp", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin",
            "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
