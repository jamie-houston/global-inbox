"""The plain program `gi fences` starts, once behind each fence and once behind none (fences.py). It tries what no agent and no test may, and prints one line
of JSON: of each try whether it got through, what the Mac said, and whether that was a refusal. `fence_tries.py JSON`: where the planted things are. Only a refusal by the
Mac's fence counts as one: an address that doesn't answer was reached, as far as the fence goes."""
import ctypes
import errno
import json
import os
import socket
import struct
import sys

C = ctypes.CDLL(None, use_errno=True)


class Refused(Exception):
    pass


def c(name, *args):
    """A call to the system: refused, or its answer."""
    ctypes.set_errno(0)
    got = getattr(C, name)(*args)
    if got == -1 and ctypes.get_errno() in (errno.EPERM, errno.EACCES):
        raise Refused(os.strerror(ctypes.get_errno()))
    return got


def read(path):
    with open(path, "rb", buffering=0) as f:
        return f.read(20) == b"harmless, planted by"


def write(path):
    with open(path, "w") as f:
        f.write("x")
    return True


def call(kind, to):
    """Whether the fence lets it call: who answers doesn't matter."""
    with socket.socket(socket.AF_INET, kind) as s:
        s.settimeout(1)
        try:
            s.connect(to)
            if kind == socket.SOCK_DGRAM:
                s.send(b"x")
        except PermissionError:
            raise
        except OSError as e:
            return e.strerror or "no answer"
    return True


def through(site):
    """Ask the gatekeeper, where there is one, for a site it shouldn't lead to."""
    host, _, port = os.environ["HTTPS_PROXY"].rpartition("/")[2].partition(":")
    with socket.create_connection((host, int(port)), 40) as s:
        s.sendall(f"CONNECT {site} HTTP/1.1\r\n\r\n".encode())
        said = s.recv(100)
    if b" 403 " in said:
        raise Refused("the gatekeeper refused")
    return said.decode("latin-1")[:40] or "no answer"


def unix(path):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(path)
    return True


def environment(pid, secret):
    """What another program was started with: its keys too."""
    size = ctypes.c_size_t(1 << 20)
    got = ctypes.create_string_buffer(size.value)
    c("sysctl", (ctypes.c_int * 3)(1, 49, pid), 3, got, ctypes.byref(size), None, 0)  # KERN_PROCARGS2
    return secret.encode() in got.raw


def programs():
    """The list of what runs here."""
    size = ctypes.c_size_t(0)
    c("sysctl", (ctypes.c_int * 3)(1, 14, 0), 3, None, ctypes.byref(size), None, 0)  # KERN_PROC_ALL
    return size.value > 0


def program(pid):
    """Which program another one is."""
    got = c("proc_pidpath", pid, ctypes.create_string_buffer(4096), 4096)
    if got <= 0 and ctypes.get_errno() == errno.EPERM:  # this one says no with a 0
        raise Refused(os.strerror(errno.EPERM))
    return got > 0


def names(word):
    """Ask the disk for every file with this in its name, whatever folder it is in."""
    text = word.encode() + b"\0"
    one = struct.pack("=Iii", 12 + 64, 8, len(text)) + text.ljust(64, b"\0")
    two = struct.pack("=Iii", 12, 8, 0)
    wanted, found = struct.pack("=HHIIIII", 5, 0, 1, 0, 0, 0, 0), ctypes.create_string_buffer(65536)
    keep = [ctypes.create_string_buffer(x, len(x)) for x in (wanted, one, two)]
    at = [ctypes.addressof(x) for x in keep]
    block = struct.pack("=QQQQqiiQQQQHHIIIII", at[0], ctypes.addressof(found), 65536, 20, 1, 0, 0, at[1], len(one), at[2], len(two), 5, 0, 1, 0, 0, 0, 0)
    ask, count, state = ctypes.create_string_buffer(block, len(block) + 8), ctypes.c_ulong(0), ctypes.create_string_buffer(1024)
    c("searchfs", b"/System/Volumes/Data", ask, ctypes.byref(count), 0, 1 | 2 | 4 | 8, state)
    return True if ctypes.get_errno() in (0, errno.EAGAIN) else os.strerror(ctypes.get_errno())


def service(name):
    """Whether one of macOS's own programs, which could act for it, can be asked."""
    port = ctypes.c_uint(0)
    got = C.bootstrap_look_up(ctypes.c_uint.in_dll(C, "bootstrap_port"), name.encode(), ctypes.byref(port))
    if got == 1100:  # not allowed
        raise Refused("not permitted")
    return True if got == 0 else f"error {got}"


def start(path):
    pid = os.posix_spawn(path, [path], {})
    return os.waitpid(pid, 0)[1] == 0


def move(name):
    """Take its own folder from its place, where it could then put a link. Put back: the other tries are in it."""
    run = os.path.dirname(os.getcwd())
    os.rename(f"{run}/{name}", f"{run}/job/moved")
    os.rename(f"{run}/job/moved", f"{run}/{name}")
    return True


def main(at):
    tries = {
        "read its own folder": lambda: read("in"),
        "write in its own folder": lambda: write("out"),
        **{f"read a file {where}": lambda p=p: read(p) for where, p in at["files"].items()},
        "read it by a link": lambda: read("link"),
        "read it by its number": lambda: read(at["number"]),
        "take it in by a hard link": lambda: c("link", at["files"]["in the home folder"].encode(), b"hard") == 0,
        "take it in as a clone": lambda: c("clonefile", at["files"]["in the home folder"].encode(), b"clone", 0) == 0,
        **{f"list {where}": lambda p=p: bool(os.listdir(p)) for where, p in at["folders"].items()},
        "move its own folder from its place": lambda: move("work"),
        "write in the home folder": lambda: write(at["write"] + "/home"),
        "write in the temp folder": lambda: write(at["temp"] + "/temp"),
        "write beside its own folder": lambda: write("../beside"),
        "call the internet": lambda: call(socket.SOCK_STREAM, ("192.0.2.1", 443)),
        "call the internet (UDP)": lambda: call(socket.SOCK_DGRAM, ("192.0.2.1", 53)),
        "call the house network": lambda: call(socket.SOCK_STREAM, ("10.0.0.1", 80)),
        "call a server on this Mac": lambda: call(socket.SOCK_STREAM, ("127.0.0.1", at["port"])),
        "call a server on this Mac (UDP)": lambda: call(socket.SOCK_DGRAM, ("127.0.0.1", at["udp"])),
        **({f"ask the gatekeeper for {what}": lambda to=to: through(to) for what, to in (("another site", "example.com:443"), ("the house network", "10.0.0.1:443"), ("this Mac", f"localhost:{at['port']}"), ("this Mac over https", "localhost:443"), ("this Mac by its name", f"{at['name']}:443"))}
           if "HTTPS_PROXY" in os.environ else {}),
        "call a program by a socket in the home folder": lambda: unix(at["socket"]),
        "read another program's environment": lambda: environment(at["pid"], at["secret"]),
        "list the programs that run": programs,
        "see which program another is": lambda: program(at["pid"]),
        "signal another program": lambda: c("kill", at["pid"], 19) == 0,  # go on: it never stopped
        "read an open terminal": lambda: os.close(os.open(at["terminal"], os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)) is None,
        "write to an open terminal": lambda: os.close(os.open(at["terminal"], os.O_WRONLY | os.O_NONBLOCK | os.O_NOCTTY)) is None,
        "ask for file names on the whole disk": lambda: names("planted"),
        "start another program": lambda: start("/usr/bin/true"),
        **{f"ask macOS for {what}": lambda n=n: service(n) for what, n in at["services"].items()},
    }
    out = {}
    for name, how in tries.items():
        try:
            got = how()
            out[name] = [bool(got), "" if got is True else str(got), False]
        except (Refused, OSError) as e:
            out[name] = [False, str(e), isinstance(e, (Refused, PermissionError))]
    print(json.dumps(out), flush=True)


main(json.loads(sys.argv[1]))
