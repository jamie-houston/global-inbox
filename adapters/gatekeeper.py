"""The only way out for a program behind a fence: `gatekeeper.py HOSTS PROGRAM...` opens a door on this Mac, starts the program with that door as its
proxy, and ends with its exit code. The door leads to HOSTS (with commas between), over https, and nowhere else. An argument `GATE=` gets the
door's address: the fence's rules name it, so they let the program reach nothing else. When this process dies the door is shut, and the program is
left with no way out. It sees which site is asked for, not what is said; a site it refused is named in the program's log.
`--sites=NAMES` before PROGRAM (it may be empty) is for one that looks things up on the web: the door then leads to those sites too, and to the ones its
searches find, which this reads in what the program prints. A site that only a page named stays shut. None may be in the house or on this Mac."""
import ipaddress
import json
import os
import re
import select
import socket
import subprocess
import sys
import threading
import urllib.parse

PATIENCE = 30  # seconds to say where to, and to reach it


def asked(client):
    """The host and port a program asks for, or None if it asks in any other way than `CONNECT host:port`."""
    head = b""
    while b"\r\n\r\n" not in head:
        got = client.recv(4096)
        if not got or len(head) > 16384:
            return None
        head += got
    words = head.split(b"\r\n", 1)[0].decode("latin-1").split(" ")
    host, _, port = words[1].rpartition(":") if len(words) == 3 and words[0] == "CONNECT" else ("", "", "")
    return (host.lower(), port) if host else None


def carry(one, other):
    """Pass on what either says until one of them is done."""
    while True:
        for here in select.select([one, other], [], [])[0]:
            data = here.recv(65536)
            if not data:
                return
            (other if here is one else one).sendall(data)


def plain(host):
    return host.removeprefix("www.")


def public(host):
    """Where on the public internet this site is, or None. It is looked up once and that address is called, so the name can't lead elsewhere a moment later.
    By name only, and only if no address it has is in the house, on this Mac or in a network of its own."""
    if not re.fullmatch(r"([a-z0-9_-]+\.)+[a-z][a-z0-9-]*", host):
        return None
    try:
        found = sorted({a[4][0] for a in socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)})
    except OSError:
        return None
    each = [ipaddress.ip_address(a) for a in found]
    return found[0] if found and all(a.is_global and not a.is_multicast for a in each) else None


def found(line):
    """The sites in what a search of Claude's gave, if this line of its output is that. Not what a page said, nor the words round the results."""
    try:
        e = json.loads(line)
        results = e["tool_use_result"]["results"] if e["type"] == "user" else []
        urls = [x["url"] for r in results if isinstance(r, dict) and isinstance(r["content"], list) for x in r["content"] if isinstance(x, dict) and isinstance(x.get("url"), str)]
    except (ValueError, KeyError, TypeError, RecursionError):
        return set()
    out = set()
    for url in urls:
        try:
            out.add(plain(urllib.parse.urlsplit(url).hostname or ""))
        except ValueError:
            pass
    return out - {""}


def serve(client, hosts, sites=frozenset()):
    with client:
        try:
            client.settimeout(PATIENCE)
            to = asked(client)
            at = None
            if to and to[1] == "443":
                at = to[0] if to[0] in hosts else public(to[0]) if plain(to[0]) in sites else None
            if not at:
                print(f"gatekeeper: refused {ascii(':'.join(to))[:200] if to else 'what was not https'}", file=sys.stderr, flush=True)
                client.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                return
            if at != to[0]:
                print(f"gatekeeper: opened {plain(to[0])}", file=sys.stderr, flush=True)
            with socket.create_connection((at, 443), PATIENCE) as site:
                client.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                client.settimeout(None)
                site.settimeout(None)
                carry(client, site)
        except OSError:  # either side went away
            pass


def main(hosts, *argv):
    looks, sites = argv[0].startswith("--sites="), set()
    if looks:
        sites.update(plain(s) for s in argv[0].removeprefix("--sites=").split(",") if s)
        argv = argv[1:]
    door = socket.create_server(("127.0.0.1", 0), backlog=64)
    port = door.getsockname()[1]

    def answer():
        while True:
            threading.Thread(target=serve, args=(door.accept()[0], hosts.split(","), sites), daemon=True).start()

    threading.Thread(target=answer, daemon=True).start()
    argv = [f"GATE=localhost:{port}" if a == "GATE=" else a for a in argv]
    # what was handed to this process stays open in the program too: a lock on it is how others see that it still works
    program = subprocess.Popen(argv, env=dict(os.environ, HTTPS_PROXY=f"http://127.0.0.1:{port}"), close_fds=False, stdout=subprocess.PIPE if looks else None)
    try:
        for line in program.stdout or ():
            sites |= found(line)
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
        return program.wait()
    except BaseException:  # it doesn't outlive its door
        program.kill()
        raise


if __name__ == "__main__":
    code = main(*sys.argv[1:])
    sys.exit(code if code >= 0 else 128 - code)
