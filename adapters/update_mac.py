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
                          "-c", "maintenance.auto=false", "-c", "merge.autoStash=false", *args],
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


def entry(commit, path):
    """The blob of this path in that commit, or None."""
    got = git("ls-tree", commit, "--", f":(literal){path}")[1].split()
    return got[2] if got else None


def on_disk(path):
    at = os.path.join(news_mac.ROOT, path)
    if os.path.islink(at):
        return git("hash-object", "--stdin", data=os.readlink(at))[1]
    if not os.path.lexists(at):
        return None
    return git("hash-object", f"--path={path}", "--", at)[1] if os.path.isfile(at) else "a folder"


def between(a, b):
    return names("diff", "--name-only", "--no-renames", "-z", a, b)


def half(a, b):
    """Of a move from `a` to `b` that was cut off while the files were written: those already as in `b`. None where the folder holds anything else,
    or is as it was. A file that is gone holds nothing of theirs: git takes the old one away before it writes the new."""
    if head() != a or not on_main():
        return None
    paths, moved, begun = between(a, b), [], False
    if set(changed()) - set(paths):
        return None
    for path in paths:
        here, old, new = on_disk(path), entry(a, path), entry(b, path)
        if here == new:
            moved.append(path)
        elif here not in (old, None):
            return None
        begun = begun or here != old
    return moved if begun else None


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


def finish_half(a, b, moved, held):
    """The rest of a move that was cut off. What is already written is the new version's own, so it is only noted; git writes the others."""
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
            path = json.load(f).get("path")
    except (OSError, ValueError, AttributeError):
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

def settled(kept):
    """The record of the last update. One that was cut off after `install.sh` had done all that counts is done."""
    u = kept.get("update") or {}
    if u.get("step") and "to" in u and head() == u["to"] and kept.get("installed") == u["to"]:
        return {**u, "out": "back" if u.get("back") else "done"}
    return u

def put_to_use(u, held):
    """`install.sh` at `u.to`; where it fails, back to `u.from` and its installer. `u.from` is None where there is nothing to go back to."""
    u = {k: v for k, v in u.items() if k in ("from", "to", "back", "undo")}  # a run that is taken up again starts clean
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
        undo = {"from": b, "to": a, "undo": True}
        keep({**undo, "step": "switch"})
        ok, why = move(b, a, held)
        if ok:
            keep({**undo, "step": "install"}, installed=b)  # the old one is not in use again until its install.sh says so
            ok, why = install(held)
        keep({"from": a, "to": b, "back": u.get("back"), "out": "failed" if ok else "broken", "said": words if ok else words + why})


def done(u):
    """A move that is installed. The version gone back from counts as put away; a failed update that was put back says so."""
    if u.get("undo"):
        keep({"from": u["to"], "to": u["from"], "out": "failed", "said": []})
    elif u.get("back"):
        keep({**u, "out": "back"}, put_away=u["from"])
    else:
        keep({**u, "out": "done"})


def switch(u, held):
    """From `u.from` to `u.to`, then put to use."""
    keep({**u, "step": "switch"})
    ok, why = move(u["from"], u["to"], held)
    if ok:
        put_to_use(u, held)
    else:
        keep({**u, "out": "failed", "said": why})


def finish(kept, held):
    u = kept.get("update") or {}
    now = head()
    if u.get("step") == "switch" and (moved := half(u["from"], u["to"])) is not None:
        ok, why = finish_half(u["from"], u["to"], moved, held)
        if not ok:
            return keep({**u, "said": why})  # still a step, so it can be finished once what git named is gone
        put_to_use(u, held)
    elif u.get("step") and now == u["to"]:
        put_to_use(u, held)
    else:  # pulled by hand: there is no version we know to go back to
        put_to_use({"from": None, "to": now}, held)


def refused(do, about=None):
    """Why this press starts nothing, or None."""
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
    if person.inside():
        return "Only you can start this, on the screen."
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
            u = kept["update"]
            switch({"from": u["to"], "to": u["from"], "back": True}, held)
        else:
            finish(kept, held)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
