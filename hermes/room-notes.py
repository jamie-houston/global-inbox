#!/usr/bin/env python3
"""The project notes for the room on the NUC (global-inbox): sends the projects folder of the vault there, one way. A Hermes job runs it every
five minutes; as long as no room is set up it does nothing, and it says something only when it goes wrong.

    room-notes.py                 send, if anything changed
    room-notes.py key             make the key for it, once, and print the public half (for tools/room)
    room-notes.py on ADDRESS      the room is there; its own ssh key comes on stdin
    room-notes.py off             stop sending; the key goes too
    room-notes.py list            what would go, and what is held back and why; sends nothing

What goes: plain text files, never through a link, nothing hidden, nothing called private, and no file with something in it that looks like a key. The
room's end (room/notes_in.py) looks at the names and links once more. A picture isn't text, so it stays here."""
import fcntl
import hashlib
import io
import json
import os
import re
import resource
import stat
import subprocess
import sys
import tarfile
import tempfile
from datetime import date
from pathlib import Path

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import private_settings  # noqa: E402

HOME = Path.home()
VAULT, FOLDER = HOME / "vault", private_settings.need("projects_folder")
STATE = HOME / ".hermes/state/room.json"  # address, have (what the room has), signed_in (the day, for the alert room-sign-in)
KEY, KNOWN = HOME / ".ssh/room_notes", HOME / ".ssh/room_known_hosts"
MOST = 90_000_000  # bytes; the room takes 100
SECRET = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-(?:ant|or|proj)-[A-Za-z0-9_-]{20}|AIza[A-Za-z0-9_-]{35}|gh[pousr]_[A-Za-z0-9]{30}|github_pat_[A-Za-z0-9_]{30}"
                    rb"|xox[abpr]-[A-Za-z0-9-]{20}|AKIA[A-Z0-9]{16}|eyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.|tskey-[A-Za-z0-9-]{20}")  # the same as in room/check.py
REASONS = ("No route to host", "Connection refused", "Connection timed out", "Host key verification failed", "Permission denied", "nothing was taken in", "only hands in notes")


def private(name):
    return name.lower().split(".")[0] == "private"


def gather():
    """-> [(name, bytes)], [(name, why it stays)]. Every folder is opened without following a link, from the vault down."""
    notes, held = [], []

    def walk(folder, at):
        for entry in sorted(os.listdir(folder)):
            name = f"{at}/{entry}"
            if entry.startswith("."):
                continue
            if private(entry):
                held.append((name, "private"))
                continue
            try:
                one(folder, entry, name)
            except OSError as e:  # Syncthing took it away or put another in its place meanwhile; the next run has it
                held.append((name, f"couldn't be read: {e.strerror}"))

    def one(folder, entry, name):
        kind = os.stat(entry, dir_fd=folder, follow_symlinks=False)
        if stat.S_ISDIR(kind.st_mode):
            inner = os.open(entry, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=folder)
            try:
                return walk(inner, name)
            finally:
                os.close(inner)
        if not stat.S_ISREG(kind.st_mode) or kind.st_nlink > 1:  # a second name for a file may be the name of one outside
            return held.append((name, "a link, or no file"))
        with os.fdopen(os.open(entry, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder), "rb") as f:
            text = f.read()
        try:
            text.decode()
        except UnicodeDecodeError:
            return held.append((name, "not text"))
        if b"\0" in text:
            held.append((name, "not text"))
        elif SECRET.search(text):
            held.append((name, "something in it looks like a key"))
        else:
            notes.append((name, text))

    folder = os.open(VAULT, os.O_RDONLY | os.O_DIRECTORY)
    for part in FOLDER.split("/"):
        inner = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=folder)
        os.close(folder)
        folder = inner
    try:
        walk(folder, FOLDER.rsplit("/", 1)[1])
    finally:
        os.close(folder)
    if not notes:  # an empty vault is one that isn't there; the room keeps what it has
        sys.exit("room-notes: found no notes to send")
    return notes, held


def packed(notes):
    """The same notes give the same bytes: no times and no owner in it."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, text in notes:
            info = tarfile.TarInfo(name)
            info.size = len(text)
            tar.addfile(info, io.BytesIO(text))
    return out.getvalue()


def room(state, words, data=b""):
    argv = ["ssh", "-F", "none", "-i", str(KEY), "-o", "IdentitiesOnly=yes", "-o", f"UserKnownHostsFile={KNOWN}", "-o", "GlobalKnownHostsFile=none", "-o", "HostKeyAlias=room",
            "-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=10", f"notes@{state['address']}", words]
    # Nothing the room says goes on in its own words, nor more than 64 KB of it: a Hermes job's error ends in a log that an agent with keys may read.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            code = subprocess.run(argv, input=data, stdout=out, stderr=err, timeout=120, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))).returncode
        except subprocess.TimeoutExpired:
            sys.exit("room-notes: the room didn't answer within two minutes")
        out.seek(0)
        err.seek(0)
        said, why = out.read(), err.read().decode(errors="replace")
    if code:
        sys.exit(f"room-notes: the room didn't take the notes: {next((w for w in REASONS if w in why), f'exit {code}')}")
    try:
        got = json.loads(said)
        have, signed = got["have"], got["signed_in"]
        if not re.fullmatch(r"([0-9a-f]{64})?", have) or signed and not (re.fullmatch(r"20\d\d-\d\d-\d\d", signed) and date.fromisoformat(signed)):
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError):
        sys.exit("room-notes: the room answered something it never should")
    return {"have": have, "signed_in": signed}


def save(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(STATE)


def send():
    if not STATE.exists():
        return None
    state = json.loads(STATE.read_text())
    notes, _ = gather()
    data = packed(notes)
    if len(data) > MOST:
        sys.exit(f"room-notes: the notes are too large to send ({len(data) // 1_000_000} MB)")
    digest = hashlib.sha256(data).hexdigest()
    got = room(state, "have")
    if got["have"] != digest:
        got = room(state, f"send {digest}", data)
        if got["have"] != digest:
            sys.exit("room-notes: the room has other notes than were sent")
    save({**state, **got})
    return len(notes)


def main():
    what, *rest = sys.argv[1:] or [""]
    if what == "list":
        notes, held = gather()
        for name, why in held:
            print(f"stays: {name} ({why})")
        return print(f"{len(notes)} notes would go, {sum(len(t) for _, t in notes) // 1000} KB; {len(held)} stay.")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE.with_suffix(".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if what else fcntl.LOCK_NB))
        except BlockingIOError:
            return  # the last one is still at it
        if what == "":
            send()
        elif what == "key":
            if not KEY.exists():
                subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "room-notes", "-f", str(KEY)], check=True, stdin=subprocess.DEVNULL)
            print(KEY.with_suffix(".pub").read_text().strip())
        elif what == "on" and len(rest) == 1 and re.fullmatch(r"\d+(\.\d+){3}", rest[0]):
            host = sys.stdin.read().split()
            if len(host) < 2 or host[0] != "ssh-ed25519" or not re.fullmatch(r"[A-Za-z0-9+/=]{60,}", host[1]):
                sys.exit("room-notes: that isn't the room's key. Nothing was changed.")
            if not KEY.exists():
                sys.exit("room-notes: there is no key yet; first: room-notes.py key. Nothing was changed.")
            KNOWN.write_text(f"room {host[0]} {host[1]}\n")
            save({"address": rest[0]})
            print(f"DONE. {send()} notes are in the room. From now on they go there by themselves.")
        elif what == "off":
            for path in (STATE, KNOWN, KEY, KEY.with_suffix(".pub")):
                path.unlink(missing_ok=True)
            print("DONE. Nothing is sent to the room any more, and the key for it is gone.")
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
