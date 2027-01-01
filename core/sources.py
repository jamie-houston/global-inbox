"""Sources: programs that say what is in a list of yours somewhere else, such as pull requests. They are named in settings.json and nothing looks for one:
  "sources": {"NAME": {"run": "sources/github", "level": "personal", "every": 5, "keep": true, "env": ["SOME_KEY"], "sessions": ["add", "done"]}}
`run`: without `~` or `/` in front it is in this repo. `level`: who may read it (core/items.py), private without one. `every`: minutes between readings.
`keep`: a personal one may have a copy in a file; an open one always has, a private one never. `env`: variables it gets besides HOME, PATH, LANG and SOURCE,
its own name here. The name is the front of every id, so it stays as it is once used.
`read_only`: nothing is changed there, whatever the program could do.
`sessions`: what a session may change there when its user asked for it: `add`, `done` or both. Nothing without it, never anything else, and only tasks: no issue.

The calls, each a start of the program that prints JSON:
  about          {"kinds": […], "can": {…}, "every": minutes, "level": a stricter one, "needs": [programs it runs]}: the last three only if it wants them
  list           {"complete": true, "items": […]}: all that is in the list now, as shapes/items.json has them. `complete` false: there is more, or part didn't come
  read REF…      a list with one item for each, in that order, also when it is done, or `gone`: no longer there, or not visible to you. Only here with `text`
  ref-of URL     the id for this address, or null
  finished SINCE a list with the items that were finished after this moment. Only if `about` says "finished": true, for a source that keeps them
  change REF WHAT  only if `can` in `about` has WHAT. On stdin {"value": …, "version": the item's as it was seen or null, "press": an id: the same one twice is done once}.
                 It prints {"outcome": "done", "not possible" or "changed meanwhile", "why": …, "item": as it is now, "undo": {"what", "value", "version"}}, the last three if there are any.
                 REF is NAME:new for `add` and NAME:all for `restore`
It ends with 0 done, 2 no such call, 3 not reachable, 4 not signed in, 5 what it keeps doesn't read, anything else broken. With 2 to 5 nothing was changed. What it writes to stderr is shown to nobody but its user, by `items try`."""
import contextlib
import fcntl
import json
import os
import re
import secrets
import shutil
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
USUAL = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin")  # looked in after PATH: a panel has a shorter PATH than a terminal
HUNG = 30 * 86400  # seconds that an item on a topic stays in its copy without being asked for
ENDS = {3: "not reachable", 4: "not signed in", 5: "what it keeps doesn't read; `items try` at a terminal says more"}
OUTCOMES = ("done", "not possible", "changed meanwhile", "surely not sent", "unsure")  # of a change; the last two are ours to say
SESSIONS = ("add", "done")  # all that a session can be allowed
SERVER = "here"  # the `hub` setting of the machine that is the hub


class Failed(Exception):
    """Why a source gave nothing, in our words and none of its own. `sent`: may it have done what was asked all the same?"""

    def __init__(self, why, sent=True):
        super().__init__(why)
        self.sent = sent


class Source:
    def __init__(self, name, given):
        self.name, self.level = name, items.strictest(given.get("level"))
        run = os.path.expanduser(given["run"])
        self.run = run if os.path.isabs(run) else os.path.normpath(f"{ROOT}/{run}")
        self.every, self.keep, self.env = given.get("every"), given.get("keep") is True, given.get("env") or []
        self.sessions = given.get("sessions") or []
        self.read_only = given.get("read_only") is True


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
    if given.get("read_only") not in (None, True, False):
        return "`read_only` is true or false"
    if not isinstance(given.get("env") or [], list) or not all(isinstance(v, str) for v in given.get("env") or []):
        return "`env` isn't a list of names"
    if not isinstance(given.get("sessions") or [], list) or not all(v in SESSIONS for v in given.get("sessions") or []):
        return f"`sessions` is a list, and can only have {' and '.join(f'`{v}`' for v in SESSIONS)} in it"
    return None


def configured():
    """([Source], [what is set up wrong]). Without `sources` in the settings: nothing."""
    try:
        with open(settings.file(), encoding="utf-8") as f:
            given = json.load(f)
    except OSError:
        return [], []
    except ValueError:
        return [], ["the settings can't be read: they aren't JSON"]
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


def paths():
    return ":".join([*filter(None, os.environ.get("PATH", "").split(":")), *map(os.path.expanduser, USUAL)])


def ask(source, call, *args, aloud=False, given=None):
    """What the program says to this call, read as JSON, or Failed. `aloud`: its stderr goes to ours. `given`: what it gets on stdin, as JSON."""
    why = refused(source.run)
    if why:
        raise Failed(why, sent=False)
    env = {**{k: os.environ[k] for k in ("HOME", "LANG", *source.env) if k in os.environ}, "PATH": paths()}
    try:
        p = subprocess.Popen([source.run, call, *args], stdin=subprocess.DEVNULL if given is None else subprocess.PIPE, stdout=subprocess.PIPE, stderr=None if aloud else subprocess.DEVNULL, cwd="/",
                             env={**env, "SOURCE": source.name}, start_new_session=True)
    except (OSError, ValueError):
        raise Failed("its program can't be run", sent=False) from None
    said = []

    def listen():
        with contextlib.suppress(OSError, ValueError):
            said.append(p.stdout.read(MOST + 1))

    def tell():
        with contextlib.suppress(OSError, ValueError):
            with p.stdin:
                p.stdin.write(json.dumps(given).encode())

    ear = threading.Thread(target=listen, daemon=True)
    ear.start()
    if given is not None:
        threading.Thread(target=tell, daemon=True).start()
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
        raise Failed(ENDS.get(code, f"broken: `{call}` ended with {code}"), sent=code not in (2, *ENDS))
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
    needs = got.get("needs") or []
    if not isinstance(needs, list) or not all(isinstance(n, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}", n) for n in needs):
        raise Failed("broken: `needs` in what `about` gave isn't a list of programs")
    for n in needs:
        if not shutil.which(n, path=paths()):
            raise Failed(f"the program `{n}` wasn't found. Install it, or if you have it, put a link to it in ~/.local/bin")
    return {**got, **({"can": {}} if source.read_only else {}), "level": items.strictest(source.level, *([got["level"]] if got.get("level") is not None else []))}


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


def finished(source, level, since, **k):
    """The items that were finished after this moment (`2030-01-01T00:00:00Z`), of a source that keeps them."""
    return taken(ask(source, "finished", since, **k), source, level, "finished")


def ref_of(source, url):
    """The id of what is at this address, or None if it is none of this source's."""
    ref = ask(source, "ref-of", url)
    if ref is not None and not (items.ref(ref) and ref.startswith(f"{source.name}:")):
        raise Failed("broken: what `ref-of` gave is no id of its own")
    return ref


def change(source, says, ref, what, value=None, version=None, press=None, **k):
    """(one of OUTCOMES, why or None, the item after it or None, the change that undoes it or None). Who may do this is asked before. `says`: from `about`.
    `version`: as whoever wants it saw the item, else it is done whatever the item is by now. `press`: the same one twice is done once."""
    if what not in says["can"]:
        return "not possible", f"{source.name} can't do that", None, None
    try:
        got = ask(source, "change", ref, what, given={"value": value, "version": version, "press": press or secrets.token_hex(8)}, **k)
        if not isinstance(got, dict) or got.get("outcome") not in OUTCOMES[:3] or not isinstance(got.get("why") or "", str):
            raise Failed("broken: what `change` gave isn't as the contract has it")
        item = taken([got["item"]], source, says["level"], "change")[0] if got.get("item") else None
        undo = got.get("undo") or None
        if undo and not (isinstance(undo, dict) and isinstance(undo.get("what"), str) and undo["what"] in says["can"]):
            raise Failed("broken: `undo` in what `change` gave is no change of its own")
    except Failed as e:
        return "unsure" if e.sent else "surely not sent", str(e), None, None
    return got["outcome"], items.tidy(got.get("why") or "") or None, item, undo


def after(source, ref, forgotten=False):
    """Our own copies after a change: read again at once, or gone, as one that is forgotten may stay nowhere."""
    if forgotten:
        drop(source)
        return drop(source, f"{source.name}.topics")
    if copy_of(source):
        reading(source, fresh=True)
    if ref in hung_copy(source)[2]:
        hung(source, [ref], fresh=True)
    return None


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


def drop(source, name=None):
    with contextlib.suppress(FileNotFoundError):
        os.remove(f"{folder()}/{name or source.name}.json")


@contextlib.contextmanager
def writing(source):
    """One that writes at a time. Gives whether its settings are still what they were when it was asked: it may be private now."""
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    os.chmod(folder(), 0o700)
    lock = os.open(folder(), os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield vars(source) in [vars(s) for s in configured()[0]]
    finally:
        os.close(lock)


def save(r):
    """Its copy, whole or not at all, without the items that may not be in one. A source that may have none loses what it had."""
    source = r.source
    if r.level == "private" or r.level == "personal" and not source.keep:
        return drop(source)
    kept, left = ([(i.out("copy", keep=source.keep), at) for i, at in some] for some in (r.seen, r.gone))
    with writing(source) as same:
        if not same:
            return drop(source)
        there = copy_of(source)
        if not there or not r.at < there.at <= time.time():  # another reading began later and was done sooner: that one stays
            put(source, {"run": source.run, "level": r.level, "at": r.at, "every": r.every, "complete": r.complete, "left_out": sum(i is None for i, _ in kept),
                         "items": [{"at": at, "item": i} for i, at in kept if i], "left": [{"at": at, "item": i} for i, at in left if i]})


def put(source, what, name=None):
    new = f"{folder()}/{name or source.name}.{secrets.token_hex(4)}.new"
    try:
        with open(new, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
            json.dump(what, f)
        os.replace(new, f"{folder()}/{name or source.name}.json")
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.remove(new)


def reading(source, now=None, fresh=False):
    """The list of this source: from its copy if that is younger than `every`, else asked anew. What can't be had now is shown as it was, with its age.
    `fresh`: it is asked anew whatever its age."""
    now = now or time.time()
    old = copy_of(source)
    if not old:
        drop(source)
    elif not fresh and 0 <= now - old.at < 60 * next(e for e in (source.every, old.every, EVERY) if e is not None):
        return old
    level = source.level
    with contextlib.suppress(OSError):
        hung_save(source, level, None, {})  # made stricter in the settings, so its other copy is too
    try:
        says = about(source)
        level = says["level"]
        with contextlib.suppress(OSError):
            hung_save(source, level, None, {})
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


# --- items that hang on a topic: each is asked for by its id, as most are in no list of yours, or not any more ---

def hung_copy(source):
    """(level, how often it likes to be asked, {the id asked for: (item, when)}) from their file. An item that may be in no copy now counts for all, as in `copy_of`."""
    try:
        with open(f"{folder()}/{source.name}.topics.json", encoding="utf-8") as f:  # no source can have a dot in its name
            kept = json.load(f)
        level, every = items.strictest(kept["level"], source.level), kept["every"] if type(kept["every"]) in (int, float) else None
        found = {e["ref"]: (items.take(e["item"], source.name, level), float(e["at"])) for e in kept["items"]}
        if kept["run"] == source.run and all(i.out("copy", keep=source.keep) for i, _ in found.values()):
            return level, every, found
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, items.NotAnItem):
        pass
    return source.level, None, {}


def hung(source, refs, now=None, fresh=False):
    """(level, why there is nothing newer or None, {ref: (item, when the source last said so)}) of these ids. From the copy what is younger than `every`; the rest is
    asked anew, and if that fails it is as it was. One that nothing is known of is left out. A repo that was renamed gives the item with its new id, under the old one."""
    now = now or time.time()  # `fresh`: all of it is asked anew
    level, likes, old = hung_copy(source)
    young = 60 * next(e for e in (source.every, likes, EVERY) if e is not None)
    due = [r for r in dict.fromkeys(refs) if fresh or r not in old or not 0 <= now - old[r][1] < young]
    problem, new = None, {}
    if due:
        try:
            says = about(source)
            level, likes = says["level"], says.get("every")
            learned(source, level)
            for i, _ in old.values():
                i.level = items.strictest(i.level, level)
            new = {r: (i, now) for r, i in zip(due, read(source, level, due, text=False))}
        except Failed as e:
            problem = str(e)
        try:
            hung_save(source, level, likes, new)
        except OSError:
            problem = problem or "its copy couldn't be written"
    found = {**old, **new}
    return level, problem, {r: found[r] for r in refs if r in found}


def learned(source, level):
    """How strict the source is by now counts for both its copies at once, whichever of them was being read."""
    with contextlib.suppress(OSError):
        hung_save(source, level, None, {})
        old = copy_of(source)
        if old and items.strictest(old.level, level) != old.level:
            old.stricter(level)
            save(old)
        elif not old:
            drop(source)


def hung_save(source, level, every, new):
    """Put what was just read beside what others read meanwhile, the newest of each. With nothing new: only see to it that the file is as strict as `level` and holds nothing too old."""
    name = f"{source.name}.topics"
    if level == "private" or level == "personal" and not source.keep:
        return drop(source, name)
    if not new and not os.path.exists(f"{folder()}/{name}.json"):
        return None
    with writing(source) as same:
        if not same:
            return drop(source, name)
        was, liked, found = hung_copy(source)
        if not new and items.strictest(was, level) == was and all(time.time() - at < HUNG for _, at in found.values()):
            return None
        every = every if new else liked
        for i, _ in found.values():
            i.level = items.strictest(i.level, level)
        there = {r: v for r, v in found.items() if 0 <= time.time() - v[1] < HUNG}  # by the clock now: another reading may have begun after this one
        there.update({r: v for r, v in new.items() if r not in there or there[r][1] <= v[1]})
        kept = [(r, i.out("copy", keep=source.keep), at) for r, (i, at) in there.items()]
        put(source, {"run": source.run, "level": level, "every": every, "items": [{"ref": r, "at": at, "item": i} for r, i, at in kept if i]}, name)
    return None
