#!/usr/bin/env python3
"""lock-pushes.py on|off|check FOLDER: no push leaves this repo, from any of its working folders, whatever the address.

For the old repo, whose history stays private. `on` puts a `pre-push` hook that always refuses into the repo's own `.git/hooks` and takes
`core.hooksPath` away: that setting is a whole path into a folder the new repo takes over, so hooks found by it would be the new repo's.
`.git/hooks` goes where the folder goes. `check` runs the hook in every working folder and says where it doesn't refuse. `off` puts back what was.

It does not stop what is done on purpose: `git push --no-verify`, `git -c core.hooksPath=...`, `git send-pack`, or a push from a clone of this folder."""
import os
import subprocess
import sys

MARK = "global-inbox: push lock"
HOOK = f"""#!/bin/sh
# Put here by tools/lock-pushes.py. Off: python3 tools/lock-pushes.py off FOLDER
echo "{MARK}. This repo is the old one and its history is private, so nothing is pushed from it." >&2
exit 1
"""
BEFORE = "globalinbox.lock.hookspath"  # what `core.hooksPath` was, for `off`


def git(folder, *args, ok=(0,)):
    r = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True)
    if r.returncode not in ok:
        sys.exit(f"lock-pushes: git {args[0]} failed in {folder}: {r.stderr.strip()}")
    return r.stdout.strip()


def hook_of(folder):
    return os.path.join(git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir"), "hooks", "pre-push")


def ours(path):
    try:
        with open(path) as f:
            return f.read() == HOOK
    except OSError:
        return False


def open_folders(folder):
    """The working folders where a push is not refused, each with why."""
    found = []
    for block in git(folder, "worktree", "list", "--porcelain").split("\n\n"):
        lines = block.splitlines()
        path = lines[0].split(" ", 1)[1]
        if not os.path.isdir(path) or "bare" in lines:
            continue  # nothing can be typed in a folder that isn't there
        r = subprocess.run(["git", "-C", path, "hook", "run", "--ignore-missing", "pre-push"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if r.returncode and MARK in r.stderr:
            continue
        if subprocess.run(["git", "-C", path, "rev-parse", "--git-dir"], capture_output=True).returncode:
            found.append(f"{path}: git can't read it. After a rename: git -C THE-MAIN-FOLDER worktree repair")
        else:
            found.append(f"{path}: its hooks are in {git(path, 'rev-parse', '--git-path', 'hooks')}, not the lock")
    return found


def on(folder):
    hook = hook_of(folder)
    if os.path.lexists(hook) and not ours(hook):
        sys.exit(f"lock-pushes: {hook} is there already and isn't this lock. Look at it first; nothing changed.")
    before = git(folder, "config", "--local", "--get", "core.hooksPath", ok=(0, 1))
    if before:
        git(folder, "config", "--local", BEFORE, before)
    git(folder, "config", "--local", "--unset-all", "core.hooksPath", ok=(0, 5))
    os.makedirs(os.path.dirname(hook), exist_ok=True)
    with open(hook, "w") as f:
        f.write(HOOK)
    os.chmod(hook, 0o755)


def off(folder):
    hook = hook_of(folder)
    if not ours(hook):
        sys.exit("lock-pushes: the lock isn't on; nothing changed.")
    os.remove(hook)
    before = git(folder, "config", "--local", "--get", BEFORE, ok=(0, 1))
    if before:
        git(folder, "config", "--local", "core.hooksPath", before)
        git(folder, "config", "--local", "--unset", BEFORE)
    print("The lock is off." + (f" core.hooksPath is {before} again." if before else ""))


def main(argv):
    if len(argv) != 2 or argv[0] not in ("on", "off", "check"):
        print(__doc__, file=sys.stderr)
        return 2
    what, folder = argv
    if what == "off":
        off(folder)
        return 0
    if what == "on":
        on(folder)
    found = open_folders(folder)
    if found:
        print("\n".join(found), file=sys.stderr)
        print(f"lock-pushes: a push is NOT stopped in {len(found)} working folder(s).", file=sys.stderr)
        return 1
    print("Locked: a push is refused in every working folder.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
