"""Sources: programs that say what is in a list of yours somewhere else, such as pull requests. They are named in settings.json and nothing looks for one:
  "sources": {"NAME": {"run": "sources/github", "level": "personal", "every": 5, "keep": true, "env": ["SOME_KEY"]}}
`run`: without `~` or `/` in front it is in this repo. `level`: who may read it (core/items.py), private without one. `every`: minutes between readings.
`keep`: a personal one may have a copy in a file; an open one always has, a private one never. `env`: variables it gets besides HOME, PATH, LANG and SOURCE,
its own name here. The name is the front of every id, so it stays as it is once used.

The calls, each a start of the program that prints JSON:
  about          {"kinds": […], "can": {…}, "every": minutes, "level": a stricter one}: the last two only if it wants them
  list           {"complete": true, "items": […]}: all that is in the list now, as shapes/items.json has them. `complete` false: there is more, or part didn't come
  read REF…      a list with one item for each, in that order, also when it is done, or `gone`: no longer there, or not visible to you. Only here with `text`
  ref-of URL     the id for this address, or null
It ends with 0 done, 3 not reachable, 4 not signed in, anything else broken. What it writes to stderr is shown to nobody but its user, by `items try`."""
import contextlib
import fcntl
import json
import os
import re
import secrets
import signal
import stat
import subprocess
import sys
import threading
import time

from core import items, settings

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
PATIENCE, MOST = 30, 5_000_000  # seconds and bytes one call may take
EVERY = 5
SHOWN = 24 * 3600  # seconds that one which left the list is still said
AT_ONCE = 50  # items asked for in one `read`
ENDS = {3: "not reachable", 4: "not signed in"}
SERVER = "here"  # the `hub` setting of the machine that is the hub


class Failed(Exception):
    """Why a source gave nothing, in our words and none of its own."""


class Source:
    def __init__(self, name, given):
        self.name, self.level = name, items.strictest(given.get("level"))
        run = os.path.expanduser(given["run"])
        self.run = run if os.path.isabs(run) else os.path.normpath(f"{ROOT}/{run}")
        self.every, self.keep, self.env = given.get("every"), given.get("keep") is True, given.get("env") or []


class Reading:
    """What a source said last. `at`: when, or None if never. `problem`: why there is nothing newer, or what is wrong with it. `items`: what is in the list;
    `left`: what was in it the last day and isn't now, as it stood when that was seen. `left_out`: how many the copy this comes from had to leave out."""

    def __init__(self, source, level=None, at=None, found=(), left=(), complete=True, problem=None, left_out=0):
        self.source, self.level, self.at, self.complete, self.problem, self.left_out = source, level or source.level, at, complete, problem, left_out
        self.seen, self.gone, self.every = list(found), list(left), None  # both (item, when the source last said so); `every` as the source likes it

    items = property(lambda self: [i for i, _ in self.seen])
    left = property(lambda self: [i for i, _ in self.gone])

    def at_of(self, ref):
        return next((at for i, at in self.seen + self.gone if i.ref == ref), None)

    def stricter(self, level):
        """What it says of itself now counts for what it said before."""
        self.level = items.strictest(self.level, level)
        for i in self.items + self.left:
            i.level = items.strictest(i.level, level)


def wrong(name, given):
    """What is wrong with this entry of the settings, or None."""
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
        return "a name has small letters, digits and dashes only"
    if not isinstance(given, dict) or not isinstance(given.get("run"), str) or not given["run"]:
        return "it has no `run`"
    if not given["run"].startswith(("/", "~/")) and not os.path.normpath(f"{ROOT}/{given['run']}").startswith(f"{ROOT}/"):
        return "`run` leads out of this repo; a program elsewhere has its whole path"
    if given.get("every") is not None and not (type(given["every"]) in (int, float) and given["every"] >= 0):
        return "`every` isn't a number of minutes"
    if given.get("keep") not in (None, True, False):
        return "`keep` is true or false"
    if not isinstance(given.get("env") or [], list) or not all(isinstance(v, str) for v in given.get("env") or []):
        return "`env` isn't a list of names"
    return None


def configured():
    """([Source], [what is set up wrong]). Without `sources` in the settings: nothing."""
    try:
        with open(settings.file(), encoding="utf-8") as f:
            given = json.load(f)
    except (OSError, ValueError):
        return [], []
    given = given.get("sources") if isinstance(given, dict) else None
    if given is None:
        return [], []
    if not isinstance(given, dict):
        return [], ["`sources` isn't an object with a name for each"]
    if given and on_server():
        return [], ["this machine is the server, and sources run only on your own"]
    bad = {name: why for name, why in ((n, wrong(n, g)) for n, g in given.items()) if why}
    return [Source(n, g) for n, g in given.items() if n not in bad], [f"source {n}: {why}" for n, why in bad.items()]


def on_server():
    """Is this the server? It runs no source: what they say stays on the user's own machine."""
    return settings.get("hub") == SERVER


def way(path):
    """Every file, folder and link that decides which program this path is."""
    seen, todo, at = [], path.split("/"), "/"
    while todo:
        part = todo.pop(0)
        if part in ("", "."):
            continue
        if part == "..":
            at = os.path.dirname(at)
            continue
        at = os.path.join(at, part)
        seen.append(at)
        if os.path.islink(at):
            if len(seen) > 200:
                raise OSError("links in a circle")
            to = os.readlink(at)
            todo, at = to.split("/") + todo, "/" if to.startswith("/") else os.path.dirname(at)
    return ["/", *seen]


def given_away(paths):
    """Has macOS a list of rights on one of these that lets somebody else change it? Their modes don't show that."""
    if sys.platform != "darwin":
        return False
    r = subprocess.run(["/bin/ls", "-lden", *paths], capture_output=True, text=True, errors="replace")
    return bool(r.returncode or re.search(r"(?m)^ \d+: .* allow .*\b(write|append|add_file|add_subdirectory|delete|delete_child|writesecurity|chown)\b", r.stdout))


def refused(path):
    """Why this program isn't run, or None: whoever can change it, or swap it by a folder above it, would run as the user."""
    try:
        found = [(p, os.lstat(p)) for p in way(path)]
    except OSError:
        return "its program isn't there"
    if any(s.st_uid not in (0, os.getuid()) or s.st_mode & 0o022 and not stat.S_ISLNK(s.st_mode) for _, s in found) or given_away([p for p, _ in found]):
        return "its program wasn't run: others can write to it or to a folder above it (chmod go-w takes that away)"
    return None if stat.S_ISREG(found[-1][1].st_mode) and os.access(path, os.X_OK) else "its program can't be run: it isn't a file with chmod +x"


def ask(source, call, *args, aloud=False):
    """What the program says to this call, read as JSON, or Failed. `aloud`: its stderr goes to ours."""
    why = refused(source.run)
    if why:
        raise Failed(why)
    env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", *source.env) if k in os.environ}
    try:
        p = subprocess.Popen([source.run, call, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=None if aloud else subprocess.DEVNULL, cwd="/",
                             env={**env, "SOURCE": source.name}, start_new_session=True)
    except (OSError, ValueError):
        raise Failed("its program can't be run") from None
    said = []

    def listen():
        with contextlib.suppress(OSError, ValueError):
            said.append(p.stdout.read(MOST + 1))

    ear = threading.Thread(target=listen, daemon=True)
    ear.start()
    ends = time.monotonic() + PATIENCE
    ear.join(PATIENCE)
    try:
        if ear.is_alive():
            raise Failed(f"no answer in {PATIENCE} seconds")
        if said and len(said[0]) > MOST:
            raise Failed("broken: it said too much")
        code = p.wait(max(0.1, ends - time.monotonic()))
    except subprocess.TimeoutExpired:
        raise Failed(f"no answer in {PATIENCE} seconds") from None
    finally:
        with contextlib.suppress(OSError):  # it, and what it started
            os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        if not ear.is_alive():
            p.stdout.close()
    if code:
        raise Failed(ENDS.get(code, f"broken: `{call}` ended with {code}"))
    try:
        return json.loads(said[0])
    except (IndexError, ValueError, RecursionError):
        raise Failed(f"broken: what `{call}` gave isn't JSON") from None


def about(source, **k):
    """What it says of itself, checked, with `level` the stricter of its own and the user's."""
    got = ask(source, "about", **k)
    if not (isinstance(got, dict) and isinstance(got.get("kinds"), list) and set(map(str, got["kinds"])) <= set(items.KINDS) and isinstance(got.get("can"), dict)
            and all(re.fullmatch("[a-z_]{1,20}", k) for k in got["can"]) and (got.get("every") is None or type(got["every"]) in (int, float) and got["every"] >= 0)):
        raise Failed("broken: what `about` gave isn't as the contract has it")
    return {**got, "level": items.strictest(source.level, *([got["level"]] if got.get("level") is not None else []))}


def taken(raw, source, level, call, text=False):
    """The items of what `call` gave, or Failed: one wrong item makes the whole answer wrong, as nobody knows what else is."""
    if not isinstance(raw, list):
        raise Failed(f"broken: `{call}` gave no list of items")
    out = []
    for n, one in enumerate(raw, 1):
        try:
            out.append(items.take(one, source.name, level, text=text))
        except items.NotAnItem as e:
            raise Failed(f"broken: item {n} of `{call}`: {e}") from None
        except RecursionError:
            raise Failed(f"broken: item {n} of `{call}`") from None
    return out


def listed(source, level, **k):
    """(items, is that all of them)"""
    got = ask(source, "list", **k)
    if not isinstance(got, dict) or type(got.get("complete")) is not bool:
        raise Failed("broken: `list` doesn't say whether it is complete")
    found = taken(got.get("items"), source, level, "list")
    if len({i.ref for i in found}) < len(found):
        raise Failed("broken: `list` gave one item twice")
    return found, got["complete"]


def read(source, level, refs, text=True, **k):
    """These items as they stand now, one for each, in that order, with their text if that is wanted. One that got a new id (a repo was renamed) comes with that."""
    out = []
    for at in range(0, len(refs), AT_ONCE):
        some = refs[at:at + AT_ONCE]
        got = taken(ask(source, "read", *some, **k), source, level, "read", text)
        if len(got) != len(some):
            raise Failed("broken: `read` gave another number of items than were asked for")
        out += got
    return out


def folder():
    return os.path.expanduser("~/.cache/gi")


def copy_of(source):
    """The last reading from its file, or None: there is none, it doesn't read, or it is another program's."""
    try:
        with open(f"{folder()}/{source.name}.json", encoding="utf-8") as f:
            kept = json.load(f)
        if kept["run"] != source.run or type(kept["at"]) not in (int, float) or not all(type(e["at"]) in (int, float) for e in kept["items"] + kept["left"]):
            return None
        found, left = ([(items.take(e["item"], source.name, source.level), e["at"]) for e in kept[k]] for k in ("items", "left"))
        if any(i.out("copy", keep=source.keep) is None for i, _ in found + left):  # it was made stricter since
            return None
        r = Reading(source, items.strictest(kept["level"], source.level), kept["at"], found, left, complete=kept["complete"] is True, left_out=int(kept["left_out"]))
        r.every = kept["every"] if type(kept["every"]) in (int, float) else None
        return r
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, items.NotAnItem):
        return None


def drop(source):
    with contextlib.suppress(FileNotFoundError):
        os.remove(f"{folder()}/{source.name}.json")


def save(r):
    """Its copy, whole or not at all, without the items that may not be in one. A source that may have none loses what it had."""
    source = r.source
    if r.level == "private" or r.level == "personal" and not source.keep:
        return drop(source)
    kept, left = ([(i.out("copy", keep=source.keep), at) for i, at in some] for some in (r.seen, r.gone))
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    os.chmod(folder(), 0o700)
    lock = os.open(folder(), os.O_RDONLY)  # one that writes at a time
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if vars(source) not in [vars(s) for s in configured()[0]]:  # its settings changed while it was asked: it may be private now
            return drop(source)
        there = copy_of(source)
        if not there or not r.at < there.at <= time.time():  # another reading began later and was done sooner: that one stays
            put(source, {"run": source.run, "level": r.level, "at": r.at, "every": r.every, "complete": r.complete, "left_out": sum(i is None for i, _ in kept),
                         "items": [{"at": at, "item": i} for i, at in kept if i], "left": [{"at": at, "item": i} for i, at in left if i]})
    finally:
        os.close(lock)


def put(source, what):
    new = f"{folder()}/{source.name}.{secrets.token_hex(4)}.new"
    try:
        with open(new, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
            json.dump(what, f)
        os.replace(new, f"{folder()}/{source.name}.json")
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.remove(new)


def reading(source, now=None):
    """The list of this source: from its copy if that is younger than `every`, else asked anew. What can't be had now is shown as it was, with its age."""
    now = now or time.time()
    old = copy_of(source)
    if not old:
        drop(source)
    elif 0 <= now - old.at < 60 * next(e for e in (source.every, old.every, EVERY) if e is not None):
        return old
    level = source.level
    try:
        says = about(source)
        level = says["level"]
        if old and items.strictest(old.level, level) != old.level:
            old.stricter(level)
            with contextlib.suppress(OSError):
                save(old)
        found, complete = listed(source, level)
    except Failed as e:
        if not old:
            return Reading(source, level, problem=str(e), complete=False)
        old.problem = str(e)
        return old
    r = Reading(source, level, now, [(i, now) for i in found], complete=complete)
    r.every = says.get("every")
    here = {i.ref for i in found}
    missing = [(i, at) for i, at in (old.seen if old else ()) if i.ref not in here]
    if missing:  # done, gone, somebody else's now, or in the part that didn't come. Only the source knows
        try:
            for i in read(source, level, [i.ref for i, _ in missing], text=False):
                if i.ref not in here:  # else it is there under its new id
                    here.add(i.ref)
                    (r.gone if complete or i.state in ("done", "gone") else r.seen).append((i, now))
        except Failed as e:
            r.problem = f"some that didn't come with the list couldn't be read: {e}"
            r.seen += missing
            here |= {i.ref for i, _ in missing}
    r.gone += [(i, at) for i, at in (old.gone if old else ()) if i.ref not in here and 0 <= now - at < SHOWN]
    try:
        save(r)
    except OSError:
        r.problem = r.problem or "its copy couldn't be written"
    return r
