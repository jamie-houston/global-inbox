"""The newest picture of each topic and project, for the phone's page. They are worked out from the
record and the notes, so they are not in the record: one file beside it, `FILE`, holds the newest of each. It may be thrown away: the next
look makes it again. On the hub the same file, in the copy of a machine's record, holds what that machine sent (`core/hub.py`).

A side that is an older number knows only `view` lines in the record, and gets them: a Mac whose hub is older writes them as before, and an
old Mac's lines are read here. A file is stale, and not used, once the record has a `view` line newer than it.

After an undo the record's last `view` lines count again, and they may hold what was taken back or turned private since. So once the hub has
said it knows the file, a look adds one line without words for each (`emptied`): the page is then empty until the next look, never older.

`take_out` removes the old pictures from a record, all but the newest line of each. `put_back` is its
way back. A line's number and mark stay, so the hub sees nothing change."""
import contextlib
import hashlib
import json
import os
import time

from core import road

FILE = "phone-pictures.json"


class No(Exception):
    """Why nothing was taken out."""


def fits(of, e):
    return isinstance(of, str) and isinstance(e, dict) and e.get("of") == of and type(e.get("at")) in (int, float) and isinstance(e.get("what"), dict)


def recorded(events):
    """{what it is of: its line}: the pictures as the record's own lines have them."""
    newest = {e["of"]: e for e in events if e.get("ev") == "view" and isinstance(e.get("of"), str)}
    return {of: {"of": of, "at": e.get("at"), "what": e["what"]} for of, e in newest.items() if isinstance(e.get("what"), dict)}


def emptied(events):
    """The lines that take the words out of the record's last pictures."""
    return [{"ev": "view", "of": of, "at": time.time()} for of in recorded(events)]


def kept(record, stale=False):
    """{what it is of: its line} from the file beside `record`, or None if there is none that counts. `stale`: also one that doesn't."""
    try:
        with open(f"{record.folder}/{FILE}", encoding="utf-8") as f:
            data = json.load(f)
        pictures, n = dict(data["of"]), data["n"]  # `n`: the record's last line when it was written
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not stale and any(e.get("ev") == "view" and e["n"] > n for e in record.events):
        return None  # an older number wrote since
    return {of: e for of, e in pictures.items() if fits(of, e)}


def newest(record):
    """{what it is of: what the phone's page was given of it}."""
    pictures = kept(record)
    return {of: e["what"] for of, e in (recorded(record.events) if pictures is None else pictures).items()}


def write(record, pictures):
    path = f"{record.folder}/{FILE}"
    data = {"n": record.events[-1]["n"] if record.events else 0, "of": pictures}
    with open(f"{path}.new", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(f"{path}.new", path)


def forget(record):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(f"{record.folder}/{FILE}")


def mark(entry):
    return hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()[:16]


def digest(marks):
    """Of a whole set, from the mark of each."""
    return hashlib.sha256(json.dumps(marks, sort_keys=True).encode()).hexdigest()[:16]


# --- the old lines out of the record, and back --------------------------

@contextlib.contextmanager
def nobody_else(record):
    """No worker runs and nobody writes. A worker started from an older number doesn't see that the file was replaced: it would give a number twice."""
    from core.worker import lock  # only here: the hub needs none of it
    held = lock(record.folder)
    if not held:
        raise No("a worker, or a look, is at it now: stop the worker, or try again in a minute")
    with held, record.alone():
        yield


def rewrite(record, change):
    """Every line through `change(line) -> line`, then the file replaced in one step. Only inside `nobody_else()`."""
    with open(record.path, "rb") as f:
        lines = f.read().split(b"\n")
    with open(f"{record.path}.new", "wb") as f:
        f.write(b"\n".join(change(l) for l in lines))
        f.flush()
        os.fsync(f.fileno())
    os.chmod(f"{record.path}.new", os.stat(record.path).st_mode & 0o777)
    os.replace(f"{record.path}.new", record.path)
    record.refresh()


def parsed(line):
    try:
        e = json.loads(line)
    except (ValueError, RecursionError):
        return {}
    return e if isinstance(e, dict) and type(e.get("n")) is int else {}


def take_out(record, older_hub=False):
    """(where the record as it was is kept, how many lines were taken out). The newest `view` line of each thing stays."""
    with nobody_else(record):
        if older_hub:
            raise No("the hub has an older number, which reads the pictures from the record: install there first")
        if kept(record) is None:
            raise No(f"there is no {FILE} that counts: let one look make it first")
        stays = {e["of"]: e["n"] for e in record.events if e.get("ev") == "view" and isinstance(e.get("of"), str)}
        out = {e["n"] for e in record.events if e.get("ev") == "view" and isinstance(e.get("of"), str) and stays[e["of"]] != e["n"]}
        if not out:
            return None, 0
        aside = f"{record.path}.with-pictures-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1_000_000_000}"
        with open(record.path, "rb") as f, open(aside, "xb") as copy:
            os.chmod(aside, 0o600)
            copy.write(f.read())
            copy.flush()
            os.fsync(copy.fileno())
        with open(record.path, "rb") as f, open(aside, "rb") as copy:
            if f.read() != copy.read():
                raise No(f"the copy in {aside} isn't the same as the record")

        def less(line):
            e = parsed(line)
            if e.get("n") not in out or e.get("ev") != "view":
                return line
            return json.dumps({**{k: e[k] for k in ("n", "ts", "machine", "mark") if k in e}, "ev": "moved"}).encode()

        rewrite(record, less)
    return aside, len(out)


def put_back(record, aside):
    """The pictures `take_out` took, from the copy it kept. Lines added since stay. -> how many came back."""
    with open(aside, "rb") as f:
        was = {e["n"]: (e, line) for line in f.read().split(b"\n") for e in [parsed(line)] if e.get("ev") == "view"}
    back = []

    def more(line):
        e = parsed(line)
        old = was.get(e.get("n")) if e.get("ev") == "moved" else None
        if not old or (old[0].get("mark"), old[0].get("ts")) != (e.get("mark"), e.get("ts")):
            return line
        back.append(e["n"])
        return old[1]

    with nobody_else(record):
        rewrite(record, more)
    return len(back)
