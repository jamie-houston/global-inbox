#!/usr/bin/env python3
"""The move to the public repo, rehearsed: every step under Release, on made-up GitHub repos (bare folders), in a home of its own.

  python3 tools/locked.py python3 tools/move_rehearsal.py FOLDER-OF-THE-PUBLIC-REPO [--tests]

FOLDER is a clone of the public repo as it is today; it is only read. The old repo is the code beside this file as one commit. It runs only
locked, so nothing real is written and nothing leaves this Mac. `--tests` runs the installs' own tests too, which takes many minutes."""
import json
import os
import pwd
import shutil
import subprocess
import sys

import practice_lock

CODE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
HOME = os.path.expanduser("~")
GITHUB = f"{HOME}/github"
PUBLIC, PRIVATE = f"{GITHUB}/global-inbox.git", f"{GITHUB}/global-inbox-home.git"
CODE_AT = f"{HOME}/src/global-inbox"  # where the old repo is today, and the new one after it
ARCHIVE = f"{HOME}/src/global-inbox-archive"
CLONE = f"{HOME}/work/global-inbox"  # somebody's clone from before the move
VAULT = f"{HOME}/notes"
WORDS = ".local/share/global-inbox/private-words.txt"
TESTS = "--tests" in sys.argv

# GitHub's rules, as a hook of the made-up GitHub: no new or removed branch or tag, no push that rewrites
RULES = """#!/bin/sh
while read old new ref; do
  case "$old$new" in *0000000000000000000000000000000000000000*) echo "rules: no new or removed branches or tags ($ref)"; exit 1;; esac
  git merge-base --is-ancestor "$old" "$new" || { echo "rules: no forced push ($ref)"; exit 1; }
done
"""
# `global-inbox` with the install's own tests left out: the review runs them, and here they are not what is tried
NO_TESTS = """import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("tool", sys.argv[1])
tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("tool", loader))
loader.exec_module(tool)
tool.tests_of_an_install = lambda tried, head: print("(the install's tests are left out here)")
sys.exit(tool.main(sys.argv[2:]))
"""


def run(*args, cwd=None, code=0, data=None):
    """-> what it said. A wrong exit code ends the rehearsal; `code=None`: any."""
    r = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, input=data)
    if code is not None and (r.returncode != 0) != bool(code):
        sys.exit(f"STOPPED: {' '.join(args)} (in {cwd}) ended {r.returncode}\n{r.stdout[-3000:]}{r.stderr[-3000:]}")
    return r.stdout + r.stderr


def git(folder, *args, **more):
    return run("git", "-C", folder, *args, **more)


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def read(path):
    with open(path) as f:
        return f.read()


def step(words):
    print(f"\n== {words}", flush=True)


def ok(cond, words):
    if not cond:
        sys.exit(f"STOPPED, not so: {words}")
    print(f"ok: {words}", flush=True)


def tool(*args, repo=CODE_AT, **more):
    """`global-inbox` from that repo."""
    file = f"{repo}/bin/global-inbox"
    return run(sys.executable, file, *args, **more) if TESTS else run(sys.executable, "-c", NO_TESTS, file, *args, **more)


def live():
    return int(os.readlink(f"{HOME}/.local/bin/task-session").split("/versions/")[1].split("/")[0])


def files(repo, ref="HEAD"):
    return {line.split("\t")[1]: line.split()[0] + line.split()[2] for line in git(repo, "ls-tree", "-r", ref).splitlines()}


def commit_all(repo, message):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)


def settings(repo):
    write(f"{HOME}/.config/gi/settings.json", json.dumps({
        "me": "robin", "vault": VAULT, "repos_folder": f"{HOME}/src", "repo": repo, "unusual_weeks": "none",
        "server": {"hosts": ["practice@hermes.example"], "scripts": ".hermes/scripts"},
        "dashboard": "http://127.0.0.1:1", "page": "https://practice.invalid:8444"}))


def set_up(public_from):
    """The home: stand-ins, the word list, the made-up GitHub, the old repo and a clone of the public one."""
    real = f"{pwd.getpwuid(os.getuid()).pw_dir}/{WORDS}"
    write(f"{HOME}/{WORDS}", read(real) if os.path.exists(real) else "zzmadeupword\n")
    for name, code in (("ssh", 1), ("claude", 0), ("launchctl", 0)):
        write(f"{HOME}/.local/bin/{name}", f"#!/bin/sh\nexit {code}\n", 0o755)
    node = shutil.which("node", path=f"{pwd.getpwuid(os.getuid()).pw_dir}/.local/bin:/opt/homebrew/bin:/usr/local/bin")
    if TESTS and node:  # the lock's PATH hides it, and the installs' tests need it
        os.symlink(os.path.realpath(node), f"{HOME}/.local/bin/node")
    os.environ["PATH"] = f"{HOME}/.local/bin:{os.environ['PATH']}"
    os.makedirs(VAULT)
    os.makedirs(f"{HOME}/.config/herdr-app/mods")  # Herdr's own folder, there once Herdr ran
    author, mail = git(public_from, "log", "-1", "--format=%an%n%ae").splitlines()[:2]
    for key, value in (("user.name", author), ("user.email", mail), ("init.defaultBranch", "main")):
        run("git", "config", "--global", key, value)
    run("git", "clone", "-q", "--bare", "--no-local", public_from, PUBLIC)
    run("git", "init", "-q", "--bare", PRIVATE)
    shutil.copytree(CODE, CODE_AT, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", ".git", "at_home.json"))
    git(CODE_AT, "init", "-q")
    commit_all(CODE_AT, "The whole code as one commit")
    git(CODE_AT, "remote", "add", "origin", PRIVATE)
    git(CODE_AT, "push", "-q", "origin", "main")
    git(CODE_AT, "config", "core.hooksPath", f"{CODE_AT}/.githooks")
    run("git", "clone", "-q", PUBLIC, CLONE)
    settings(CODE_AT)
    return author, mail


def patches(author):
    """Made before the move, against the public repo of today, as the work computer does: with a work address, which holds the person's name."""
    address = f"{author.split()[0].lower()}@work.example"
    work = f"{HOME}/patch-maker"
    run("git", "clone", "-q", PUBLIC, work)
    public, new = files(work), files(CODE_AT)
    differ = sorted(f for f in public if f in new and public[f] != new[f] and public[f].startswith("100") and new[f].startswith("100") and not f.endswith(".png"))
    same = next(f for f in sorted(public) if f.endswith(".py") and public[f] == new.get(f))
    made = {}
    for n, path in enumerate([same, *differ]):
        git(work, "checkout", "-q", "-B", f"p{n}", "origin/main")
        with open(f"{work}/{path}", "a") as f:
            f.write("\n# from the work computer\n" if not path.endswith(".js") else "\n// from the work computer\n")
        git(work, "-c", f"user.email={address}", "commit", "-qam", "A change from the work computer")
        made[path] = git(work, "format-patch", "-1", "--stdout")
    # one that changes a line the full code has changed too
    path = "README.md"
    old, now = read(f"{work}/{path}").splitlines(), read(f"{CODE_AT}/{path}").splitlines()
    line = next(i for i, (a, b) in enumerate(zip(old, now)) if a != b)
    git(work, "checkout", "-q", "-B", "clash", "origin/main")
    write(f"{work}/{path}", "\n".join(old[:line] + [old[line] + " (seen at work)"] + old[line + 1:]) + "\n")
    git(work, "commit", "-qam", "A change on a line the full code changed")
    return same, made, git(work, "format-patch", "-1", "--stdout")


def main(public_from):
    author, mail = set_up(public_from)
    today = git(PUBLIC, "rev-parse", "main").strip()

    step("before: two numbers are installed from the old repo, the first as from before numbers kept a record")
    tool("install", "mac")
    write(f"{CODE_AT}/docs/start.md", read(f"{CODE_AT}/docs/start.md") + "\nA second number.\n")
    commit_all(CODE_AT, "a second commit")
    tool("install", "mac")
    records = [f"{HOME}/.local/share/global-inbox/versions/{n}/.saved/commit.json" for n in (1, 2)]
    for record in records:
        os.remove(record)
    git(CODE_AT, "worktree", "add", "-q", "-b", "unfinished", f"{CODE_AT}-unfinished")
    write(f"{CODE_AT}-unfinished/docs/unfinished.md", "Half done.\n")
    commit_all(f"{CODE_AT}-unfinished", "half done")
    same, made, clash = patches(author)

    step("3. `install mac` once from the old repo: every number gets its record")
    tool("install", "mac")
    ok(all(os.path.exists(r) for r in records) and live() == 2, "both numbers have their record, and 2 is still live")

    step("4. GitHub's rules on the public repo, before anything goes there")
    write(f"{PUBLIC}/hooks/pre-receive", RULES, 0o755)
    for args in (["main:refs/heads/side"], ["--force", "main:main"], ["main:refs/tags/old"]):
        ok("rules:" in git(CODE_AT, "push", "--no-verify", PUBLIC, *args, code=1), f"even with --no-verify, the old repo's {' '.join(args)} is refused")
    git(CODE_AT, "push", "--no-verify", PUBLIC, "main:main", code=1)
    ok(git(PUBLIC, "for-each-ref", "--format=%(refname) %(objectname)").split() == ["refs/heads/main", today], "the public repo is as it was")

    step("5. the lock on the old repo")
    run(sys.executable, f"{CODE_AT}/tools/lock-pushes.py", "on", CODE_AT)
    for folder in (CODE_AT, f"{CODE_AT}-unfinished"):
        ok("push lock" in git(folder, "push", PUBLIC, "HEAD:main", code=1), f"a push from {os.path.basename(folder)} is refused")

    step("6. GitHub: the old repo gets the archive's name")
    os.rename(PRIVATE, f"{GITHUB}/global-inbox-archive.git")
    git(CODE_AT, "remote", "set-url", "origin", f"{GITHUB}/global-inbox-archive.git")

    step("7. its folder too")
    os.rename(CODE_AT, ARCHIVE)
    run(sys.executable, f"{ARCHIVE}/tools/lock-pushes.py", "check", ARCHIVE, code=1)
    print("ok: before the repair, `check` says so")
    git(ARCHIVE, "worktree", "repair")
    run(sys.executable, f"{ARCHIVE}/tools/lock-pushes.py", "check", ARCHIVE)

    step("8. the public repo is cloned into the old one's folder")
    run("git", "clone", "-q", PUBLIC, CODE_AT)
    git(CODE_AT, "config", "user.name", author)
    git(CODE_AT, "config", "user.email", mail)
    ok(git(CODE_AT, "rev-parse", "HEAD").strip() == today, "its head is today's public one")
    for folder in (ARCHIVE, f"{CODE_AT}-unfinished"):
        ok("push lock" in git(folder, "push", "--force", PUBLIC, "HEAD:main", code=1), f"{os.path.basename(folder)} is still locked")

    step("9. the full code on top, as one commit that the check reads")
    git(CODE_AT, "rm", "-rqf", ".")
    tar = subprocess.run(["git", "-C", ARCHIVE, "archive", "main"], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", CODE_AT], input=tar, check=True)
    git(CODE_AT, "checkout", "HEAD", "--", "for-work.md")  # the only file the public repo has and the code hasn't
    git(CODE_AT, "add", "-A")
    print(run(sys.executable, "tools/check-private.py", "--on", cwd=CODE_AT).strip())
    git(CODE_AT, "config", "globalinbox.public", "true")
    whole = lambda: run(sys.executable, "tools/check-private.py", ".", "--fine", "share/fine.txt", cwd=CODE_AT, code=None).strip().splitlines()
    finds = whole()[:-1]
    elsewhere = [line for line in finds if not line.startswith("for-work.md:")]
    ok(not elsewhere, f"the check on the whole repo finds nothing in the code{': ' + '; '.join(elsewhere) if elsewhere else ''}")
    if finds:  # the public repo's own notes: reworded in the same commit, by hand on the day
        print(f"for-work.md has {len(finds)} find(s); reworded before the commit")
        lines = read(f"{CODE_AT}/for-work.md").split("\n")
        for row in sorted(finds, key=len, reverse=True):  # a whole address before the name in it
            _, number, _, found = row.split(":", 3)
            lines[int(number) - 1] = lines[int(number) - 1].replace(found.strip(), "(reworded)")
        write(f"{CODE_AT}/for-work.md", "\n".join(lines))
        git(CODE_AT, "add", "for-work.md")
    ok(whole()[-1].endswith(" 0 found"), f"the whole repo: {whole()[-1]}")
    git(CODE_AT, "commit", "-qm", "The rest of the code: the whole of Global Inbox")
    new, old = files(CODE_AT), files(ARCHIVE, "main")
    ok({f: v for f, v in new.items() if f != "for-work.md"} == old, f"the {len(old)} files are the old repo's, and for-work.md stays")

    step("10. install from the new repo, before anything is public: install, check, undo to an older number, install again")
    print(tool("install", "mac").strip().splitlines()[-1])
    ok(live() == 3, "3 is live")
    tool("check")
    tool("undo", "mac")
    ok(live() == 2, "undo went back to 2, a number from before the move")
    print("\n".join(line for line in tool("check").splitlines() if line.startswith("check:")))
    tool("install", "mac")
    ok(live() == 3, "3 is live again")

    step("11. the push")
    git(CODE_AT, "push", "-q", "origin", "main")
    ok(git(PUBLIC, "rev-parse", "main") == git(CODE_AT, "rev-parse", "HEAD"), "the public repo has the full code, on top of its commits")

    step("12. a clone from before the move, and patches made against the public repo of before")
    git(CLONE, "pull", "-q", "--ff-only")
    ok(files(CLONE) == files(CODE_AT), "a plain `git pull` brings the clone up to date")
    clean, stopped = [], []
    for path, patch in made.items():
        git(CODE_AT, "checkout", "-q", "-B", "from-work", "main")
        said = git(CODE_AT, "am", "-3", "-q", data=patch, code=None)
        if os.path.isdir(f"{CODE_AT}/.git/rebase-apply"):
            stopped.append(path)
            git(CODE_AT, "am", "--abort")
        else:
            clean.append(path)
    ok(same in clean, f"a patch on a file that didn't change goes on ({same})")
    print(f"ok: of {len(made)} patches, {len(clean)} go on with `git am -3` and {len(stopped)} stop: {', '.join(stopped) or 'none'}")
    git(CODE_AT, "checkout", "-q", "-B", "from-work", "main")
    git(CODE_AT, "am", "-3", "-q", data=made[same])
    said = git(CODE_AT, "push", "--dry-run", "origin", "from-work:main", code=1)
    ok("address" in said, "a patch keeps its author's address, and the push stops on a work address with the owner's name")
    git(CODE_AT, "commit", "--amend", "-q", "--no-edit", "--reset-author")
    git(CODE_AT, "push", "--dry-run", "origin", "from-work:main")
    ok(True, "after `git commit --amend --reset-author` it would go out")
    git(CODE_AT, "checkout", "-q", "-B", "from-work", "main")
    git(CODE_AT, "am", "-3", "-q", data=clash, code=1)
    ok("<<<<<<<" in read(f"{CODE_AT}/README.md"), "a patch on a changed line stops with both texts marked in the file")
    git(CODE_AT, "am", "--abort")

    step("13. a branch that wasn't finished")
    diff = git(ARCHIVE, "diff", "--binary", "main...unfinished")
    git(CODE_AT, "checkout", "-q", "-B", "unfinished", "main")
    git(CODE_AT, "apply", "--3way", "--index", data=diff)
    git(CODE_AT, "commit", "-qm", "half done")
    ok(os.path.exists(f"{CODE_AT}/docs/unfinished.md"), "its difference is on a new branch, past the check")
    ok("only main" in git(CODE_AT, "push", "origin", "unfinished", code=1), "and only main can be pushed")
    git(CODE_AT, "checkout", "-q", "main")

    step("besides: a repo that holds the whole code as one commit and nothing else")
    one = f"{HOME}/src/one-commit"
    shutil.copytree(CODE_AT, one, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    git(HOME, "init", "-q", one)
    commit_all(one, "Everything, at once")
    settings(one)
    tool("install", "mac", repo=one)
    ok(live() == 4, "install")
    tool("check", repo=one)
    tool("undo", "mac", repo=one)
    ok(live() == 3, "check, and undo to an older number")
    tool("check", repo=one)
    tool("install", "mac", repo=one)
    ok(live() == 4, "install again")
    print("\nThe whole move went through.")


if __name__ == "__main__":
    if not practice_lock.locked():
        sys.exit(__doc__)
    args = [a for a in sys.argv[1:] if a != "--tests"]
    if len(args) != 1:
        sys.exit(__doc__)
    main(os.path.realpath(args[0]))
