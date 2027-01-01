"""Update now, Finish and Go back to the version before. A process of its own, as writing the panel's files reloads the panel that started it.
Only a person's press starts it (`gi` refuses an AI session, and so does this).

The folder is changed by a fast-forward or `git reset --keep`, never over anything of the person's, and then its `install.sh` runs. What is about
to be done is in the state file first, so a run that was cut off is told apart and can be finished."""
import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# all of it loaded before the folder changes under this process
from adapters import news_mac, person  # noqa: E402
from core import computer, settings, share_list  # noqa: E402,F401

INSTALL = 300  # seconds `install.sh` may take
SAID = 8  # lines of what git or the installer said that are kept
HANDED = "OVERVIEW_UPDATE_LOCK"  # the press's lock, handed to the updater, so no moment lies between the two


def busy():
    held = lock()
    if held:
        held.close()
    return not held


def lock(wait=0):
    """The one lock of an update, held by what this starts too; None while another has it."""
    os.makedirs(news_mac.made(), exist_ok=True)
    f = open(f"{news_mac.made()}/update.lock", "a")
    until = time.time() + wait
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            if time.time() >= until:
                f.close()
                return None
            time.sleep(0.05)


def keep(update, **also):
    with news_mac.changing() as looks:
        looks["version"].update(also, update=update)


# --- the folder ---

def git(*args, held=None, data=None):
    """(exit code, what it said, why not). In this process's group, so what ends this ends it."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    got = subprocess.run(["git", "-C", news_mac.ROOT, "-c", "core.quotePath=false", "-c", "core.fileMode=false", "-c", "gc.auto=0",
                          "-c", "maintenance.auto=false", "-c", "merge.autoStash=false",
                          "-c", "branch.main.mergeOptions=", "-c", "core.fsmonitor=false", *args],  # its daemon would stay, and keep the lock
                         input=data or "", capture_output=True, text=True, errors="replace", env=env, pass_fds=(held.fileno(),) if held else ())
    return got.returncode, got.stdout.rstrip("\n"), got.stderr.rstrip("\n")


def head():
    return news_mac.commit("HEAD")


def descends(new, old):
    return git("merge-base", "--is-ancestor", old, new)[0] == 0


def names(*args):
    return [n for n in git(*args)[1].split("\0") if n]


def changed():
    """The tracked files that differ from the commit, and those git was told not to look at: they may."""
    hidden = [x[2:] for x in names("ls-files", "-v", "-z") if x[0].islower()]
    return [x[3:] for x in names("status", "--porcelain", "-z", "--no-renames", "--untracked-files=no")] + hidden


def on_main():
    return git("symbolic-ref", "--quiet", "--short", "HEAD")[1] == "main"


def blobs(commit):
    """{path: its blob} of that commit."""
    return {path: about.split()[2] for about, _, path in (x.partition("\t") for x in names("ls-tree", "-r", "-z", "--full-tree", commit))}


def on_disk(paths):
    """{path: the blob it would be now, or what else is there}; a path where nothing is isn't in it. The files in one call: a line that is drawn asks this."""
    got, files = {}, []
    for path in paths:
        at = os.path.join(news_mac.ROOT, path)
        if os.path.islink(at):
            got[path] = git("hash-object", "--stdin", data=os.readlink(at))[1]
        elif os.path.isfile(at) and "\n" not in path:
            files.append(path)
        elif os.path.lexists(at):
            got[path] = "something else"
    ids = git("hash-object", "--stdin-paths", data="".join(f"{f}\n" for f in files))[1].splitlines() if files else []
    return {**got, **(dict(zip(files, ids)) if len(ids) == len(files) else dict.fromkeys(files, "can't be read"))}


def between(a, b):
    return names("diff", "--name-only", "--no-renames", "-z", a, b)


def cut_short(path, blob):
    """Is this file only the beginning of that blob? Git was killed while it wrote it, and nothing in it is lost with it."""
    at = os.path.join(news_mac.ROOT, path)
    if not blob or os.path.islink(at) or not os.path.isfile(at):
        return False
    whole = subprocess.run(["git", "-C", news_mac.ROOT, "cat-file", "blob", blob], capture_output=True, stdin=subprocess.DEVNULL).stdout
    with open(at, "rb") as f:
        return whole.startswith(f.read())


def half(a, b):
    """Of a move from `a` to `b` that was cut off while the files were written: (those already as in `b`, those cut short). None where the folder
    holds anything else, or is as it was. A file that is gone holds nothing of theirs: git takes the old one away before it writes the new."""
    if head() != a or not on_main():
        return None
    paths, moved, short, begun = between(a, b), [], [], False
    if set(changed()) - set(paths):
        return None
    now, before, after = on_disk(paths), blobs(a), blobs(b)
    for path in paths:
        here, old, new = now.get(path), before.get(path), after.get(path)
        if here == new:
            moved.append(path)
        elif here not in (old, None):
            if not cut_short(path, new):
                return None
            short.append(path)
        begun = begun or here != old
    return (moved, short) if begun else None


def in_the_way(a, b):
    """Why the folder can't go from `a` to `b`, or None. Nothing of theirs may be in it: not in a file it changes, nor where it makes one."""
    if not on_main():
        return "the folder is not on main"
    if head() != a:
        return "the folder changed since"
    differ = changed()
    if differ:
        return f"{len(differ)} file{' differs' if len(differ) == 1 else 's differ'} in {news_mac.typed(news_mac.ROOT)}"
    tracked = set(names("ls-files", "-z"))
    for path in names("diff", "--name-only", "--no-renames", "--diff-filter=A", "-z", a, b):
        parts = path.split("/")
        for n in range(1, len(parts) + 1):  # ignored files too: git would overwrite those without a word
            part = "/".join(parts[:n])
            at = os.path.join(news_mac.ROOT, part)
            if part not in tracked and os.path.lexists(at) and (n == len(parts) or not os.path.isdir(at)):
                return f"{part} is there already, and the new version has a file of that name"
    return None


def move(a, b, held):
    """(did it, why not)"""
    why = in_the_way(a, b)
    if why:
        return False, [f"{why[0].upper()}{why[1:]}."]
    if descends(b, a):
        code, _, err = git("merge", "--quiet", "--ff-only", "--no-overwrite-ignore", b, held=held)
    else:
        code, _, err = git("reset", "--quiet", "--keep", b, held=held)
    return code == 0 and head() == b, said("Git said:", err)


def left_behind():
    """The lock files of a git that was killed, as they can be typed. Never taken away here: another git may be at work."""
    asked = [x for n in ("index", "HEAD", "ORIG_HEAD", "refs/heads/main") for x in ("--git-path", f"{n}.lock")]
    there = [os.path.join(news_mac.ROOT, x) for x in git("rev-parse", *asked)[1].splitlines()]
    return [news_mac.typed(x) for x in there if os.path.lexists(x)]


def finish_half(a, b, written, held):
    """The rest of a move that was cut off. What is already written is the new version's own, so it is only noted; git writes the others."""
    moved, short = written
    for path in short:
        os.remove(os.path.join(news_mac.ROOT, path))
    noted = [("update-index", "--add", "--remove", "--", *moved)] if moved else []
    for args in (*noted, ("read-tree", "-m", "-u", a, b), ("update-ref", "refs/heads/main", b, a)):
        code, _, err = git(*args, held=held)
        if code:
            return False, said("Git said:", err)
    return True, []


def said(first, text):
    lines = [news_mac.outside(x, news_mac.LINE) for x in text.splitlines() if x.strip()]
    return [first, *lines[-SAID:]] if lines else []


def install(held):
    """(did it, what it said). With the PATH of the terminal that installed it last, as a panel's doesn't find Claude."""
    try:
        with open(f"{news_mac.made()}/made.json", "rb") as f:
            path = ":".join(p for p in json.load(f)["path"].split(":") if p.startswith("/"))  # never what "." happens to hold
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        path = None
    env = {**os.environ, "PATH": path or f"{os.environ.get('PATH', '/usr/bin:/bin')}:/opt/homebrew/bin:/usr/local/bin"}
    try:
        got = subprocess.run(["/bin/sh", f"{news_mac.ROOT}/install.sh"], cwd=news_mac.ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace", env=env, timeout=INSTALL, pass_fds=(held.fileno(),))
    except subprocess.TimeoutExpired:
        return False, ["The installer didn't end, so it was stopped."]
    except OSError:
        return False, ["The installer didn't start."]
    return got.returncode == 0, said("The installer said:", got.stdout)


# --- what a press does ---

def put_back(a, b, back, words):
    """The record where `b` was tried and `a` is in use as before. After a way back that failed, the update to `a` still stands, so it can be tried again."""
    return {"from": b, "to": a, "out": "done", "kept": True, "said": words} if back else {"from": a, "to": b, "out": "failed", "said": words}


def outcome(u):
    """The record of a move whose `install.sh` did its work."""
    if u.get("undo"):
        return put_back(u["to"], u["from"], u.get("back"), u.get("why", []))
    return {**u, "out": "back" if u.get("back") else "done"}


def settled(kept):
    """The record of the last update. One that was cut off after `install.sh` had done all that counts is done."""
    u = kept.get("update") or {}
    if u.get("step") == "install" and head() == u["to"] and kept.get("installed") == u["to"]:
        return outcome(u)
    if u.get("step") == "switch" and u.get("back") and not u.get("undo") and head() == u["from"] and half(u["from"], u["to"]) is None:
        return put_back(u["from"], u["to"], True, u.get("said", []))  # cut off before the first file: the way back is still there
    return u


def put_to_use(u, held):
    """`install.sh` at `u.to`; where it fails, back to `u.from` and its installer. `u.from` is None where there is nothing to go back to."""
    u = {k: v for k, v in u.items() if k in ("from", "to", "back", "undo", "why")}  # a run that is taken up again starts clean
    a, b = u.get("from"), u["to"]
    keep({**u, "step": "install"}, **({"installed": a} if a else {}))  # so `installed` says `b` only once install.sh got there
    ok, words = install(held)
    if ok and a:
        done(u)
    elif not a:  # pulled by hand: nothing to show once it is in use, and nothing to go back to
        keep({} if ok else {"to": b, "said": words})
    elif u.get("undo"):
        keep({**u, "out": "broken", "said": words})
    else:
        undo = {"from": b, "to": a, "undo": True, "back": u.get("back"), "why": words}
        keep({**undo, "step": "switch"})
        ok, why = move(b, a, held)
        if ok:
            keep({**undo, "step": "install"}, installed=b)  # the old one is not in use again until its install.sh says so
            ok, why = install(held)
        elif half(b, a) is not None:
            return keep({**undo, "step": "switch", "said": why})
        keep(outcome(undo) if ok else {"from": a, "to": b, "back": u.get("back"), "out": "broken", "said": words + why})


def done(u):
    """A move that is installed. The version gone back from counts as put away."""
    keep(outcome(u), **({"put_away": u["from"]} if u.get("back") and not u.get("undo") else {}))


def switch(u, held):
    """From `u.from` to `u.to`, then put to use."""
    keep({**u, "step": "switch"})
    ok, why = move(u["from"], u["to"], held)
    if ok:
        put_to_use(u, held)
    elif half(u["from"], u["to"]) is not None:  # git stopped halfway, on a full disk for one
        keep({**u, "step": "switch", "said": why})
    else:
        keep(put_back(u["from"], u["to"], u.get("back"), why))


def finish(kept, held):
    u = kept.get("update") or {}
    now = head()
    if u.get("step") == "switch" and (written := half(u["from"], u["to"])) is not None:
        ok, why = finish_half(u["from"], u["to"], written, held)
        if not ok:
            return keep({**u, "said": why})  # still a step, so it can be finished once what git named is gone
        put_to_use(u, held)
    elif u.get("step") and now == u["to"] or u.get("undo") and u.get("step") == "switch" and now == u["from"] and move(now, u["to"], held)[0]:
        put_to_use(u, held)
    else:  # pulled by hand: there is no version we know to go back to
        put_to_use({"from": None, "to": now}, held)


def refused(do, about=None):
    """Why this press starts nothing, or None."""
    if person.inside() or any(os.environ.get(k) for k in ("CLAUDE_CODE_SESSION_ID", *person.OTHERS)):
        return "only you can press this"
    kept = news_mac.state()["version"]
    u = settled(kept)
    if do == "update":
        if not (about and re.fullmatch(r"[0-9a-f]{40,64}", about) and news_mac.commit(about) and descends("refs/remotes/origin/main", about)):
            return "that version isn't there"
        if about == head():
            return "you have that version"
        if head() and not descends(about, "HEAD"):
            return "the folder has commits that the new version lacks" if on_main() else "the folder is not on main"
        return in_the_way(head(), about)
    if do == "go-back":
        if u.get("out") != "done":
            return "there is nothing to go back from"
        return in_the_way(u["to"], u["from"])
    if u.get("step") == "switch" and half(u["from"], u["to"]) is not None:
        return None
    return None if news_mac.stands(kept)[0] == "not installed" or u.get("step") and head() == u["to"] else "there is nothing to finish"


def start(do, about=None):
    """(code, what to say), and the updater started, holding the lock from the start."""
    held = lock(wait=0.2)  # a line that is being drawn has it for a moment
    if not held:
        return 409, "It is updating already. Nothing was done."
    with contextlib.closing(held):
        why = refused(do, about)
        if why:
            return 409, f"Not done: {why}. Nothing is touched."
        subprocess.Popen([sys.executable, "-B", f"{news_mac.ROOT}/adapters/update_mac.py", do, *([about] if about else [])], cwd="/",
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                         pass_fds=(held.fileno(),), env={**os.environ, HANDED: str(held.fileno())})
    return 200, "Updating…"


def main(do, about=None):
    handed = os.environ.pop(HANDED, "")
    held = os.fdopen(int(handed), "a") if handed.isdigit() else lock(wait=2)
    if not held:
        return "It is updating already."
    with contextlib.closing(held):
        why = refused(do, about)
        if why:
            return f"Not done: {why}."
        kept = news_mac.state()["version"]
        if do == "update":
            switch({"from": head(), "to": about}, held)
        elif do == "go-back":
            u = settled(kept)
            switch({"from": u["to"], "to": u["from"], "back": True}, held)
        else:
            finish(kept, held)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
