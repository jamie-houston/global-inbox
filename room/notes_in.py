#!/usr/bin/python3 -I
"""Made by tools/room (global-inbox). What Hermes's key may do in the room, and all it may do: `have` (which notes are here?) and
`send DIGEST` with a tar of them on stdin. The other end is hermes/room-notes.py.

It trusts nothing it gets: only plain files and folders, no link, nothing hidden and nothing called private, however they came to be in the tar. The new
notes take the place of the old in one step; a run that still reads the old ones can finish, as the last ones stay until the next time."""
import fcntl
import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile

HOME = "/srv/notes"
SIGNED = "/etc/room-signed-in"
MOST, FILES = 100_000_000, 20_000  # bytes, files


def fits(name):
    parts = name.split("/")
    return not any(p in ("", ".", "..") or p.startswith(".") or p.lower().split(".")[0] == "private" for p in parts)


def now(home):
    try:
        return os.readlink(f"{home}/now").removeprefix("notes-")
    except OSError:
        return ""


def take(home, digest, stream):
    if len(digest) != 64 or set(digest) - set("0123456789abcdef"):
        raise ValueError("no digest")
    for left in os.listdir(home):  # of one that was cut off
        if left.startswith("part-"):
            shutil.rmtree(f"{home}/{left}", ignore_errors=True)
    part = tempfile.mkdtemp(prefix="part-", dir=home)
    try:
        with tempfile.TemporaryFile(dir=part) as got:
            seen, size = hashlib.sha256(), 0
            while chunk := stream.read(1 << 20):
                size += len(chunk)
                if size > MOST:
                    raise ValueError("too much")
                seen.update(chunk)
                got.write(chunk)
            if seen.hexdigest() != digest:
                raise ValueError("it didn't arrive whole")
            got.seek(0)
            os.mkdir(f"{part}/notes")
            with tarfile.open(fileobj=got, mode="r:") as tar:
                for n, m in enumerate(tar):
                    if n >= FILES or not fits(m.name) or not (m.isreg() or m.isdir()):
                        raise ValueError(f"not a note: {m.name[:200]!r}")
                    path = f"{part}/notes/{m.name}"
                    if m.isdir():
                        os.makedirs(path, exist_ok=True)
                        continue
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "xb") as f:
                        shutil.copyfileobj(tar.extractfile(m), f)
        old, new = now(home), f"notes-{digest}"
        if old != digest:
            shutil.rmtree(f"{home}/{new}", ignore_errors=True)  # the ones before last, come back
            os.rename(f"{part}/notes", f"{home}/{new}")
            os.symlink(new, f"{part}/now")
            os.replace(f"{part}/now", f"{home}/now")
        for left in os.listdir(home):
            if left.startswith("notes-") and left not in (new, f"notes-{old}"):
                shutil.rmtree(f"{home}/{left}")
    finally:
        shutil.rmtree(part, ignore_errors=True)


def main():
    os.umask(0o027)
    asked = os.environ.get("SSH_ORIGINAL_COMMAND", "").split()
    with open(f"{HOME}/.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if len(asked) == 2 and asked[0] == "send":
            take(HOME, asked[1], sys.stdin.buffer)
        elif asked != ["have"]:
            sys.exit("this key only hands in notes")
        try:
            with open(SIGNED) as f:
                signed = f.read().strip()
        except OSError:
            signed = ""
        print(json.dumps({"have": now(HOME), "signed_in": signed}))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, tarfile.TarError, OSError) as e:
        sys.exit(f"nothing was taken in: {e}")
