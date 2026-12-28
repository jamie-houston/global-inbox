"""The working copy a run gets, on a branch of its own. The worker does the git part and names the git folder itself, with hooks off:
nothing an agent leaves in the copy decides what git does, and no setting of the owner's starts a program from there. Nothing here merges or pushes."""
import os
import shutil
import subprocess


class CopyError(Exception):
    pass


def git(repo, *args, env=None, ok=False, off=()):
    r = subprocess.run(["git", "-C", repo, "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "commit.gpgsign=false", *off, *args],
                       capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    if r.returncode and not ok:
        raise CopyError(f"git {args[0]} in {repo}: {r.stderr.strip()}")
    return r.stdout.strip()


def quiet(at, env=None):
    """What switches off the filters and hooks the settings name: git starts those in the copy, where `python -m NAME` or `./NAME` finds what a run left. So files stay as
    they are in the repo. Not git-lfs: that is a program of its own, and without it the copy lacks files."""
    names = {key.rpartition(".")[0] for key in git(at, "config", "--name-only", "--get-regexp", r"^(filter|hook)\..+\.", env=env, ok=True).splitlines()}
    off = {"filter": ("clean=", "smudge=", "process=", "required=false"), "hook": ("enabled=false",)}
    return [x for name in sorted(names - {"filter.lfs"}) for end in off[name.partition(".")[0]] for x in ("-c", f"{name}.{end}")]


def has_branch(repo, name):
    return bool(git(repo, "rev-parse", "--verify", "-q", f"refs/heads/{name}", ok=True))


def make(repo, work, branch, base):
    """A copy at `work` on `branch`, made from `base` if it isn't there yet. Returns its git folder."""
    git(repo, "worktree", "prune")
    git(repo, "worktree", "add", "-q", *([work, branch] if has_branch(repo, branch) else ["-b", branch, work, base]), off=quiet(repo))
    return git(work, "rev-parse", "--absolute-git-dir")


def own(work):
    """Raises CopyError unless all of the copy can be seen, and is the copy. A repo in it that the run made: git asks such a one how it stands, and then runs what its settings say."""
    if os.path.islink(work):
        raise CopyError("the run put a link in place of the copy, and what that leads to isn't its work")

    def unseen(e):  # `os.walk` passes over such a folder without a word, and git still finds a repo in one that can be entered
        raise CopyError(f"a folder in the copy can't be listed ({e.filename}), so nobody can tell whether the run made a git repo of its own there; `chmod -R u+rwX` on the copy opens it")

    if any(name.casefold() == ".git" and at != work for at, folders, files in os.walk(work, onerror=unseen) for name in folders + files):
        raise CopyError("the run made a git repo of its own in the copy, and git would run what that says")


def commit(work, gitdir, message):
    own(work)
    env = {"GIT_DIR": gitdir, "GIT_WORK_TREE": work}
    off = quiet(work, env)
    git(work, "add", "-A", env=env, off=off)
    if git(work, "config", "--get-regexp", r"^filter\.lfs\.", env=env, ok=True) and ".lfsconfig" in git(work, "diff", "--cached", "--name-only", env=env).casefold().splitlines():
        raise CopyError("the run changed .lfsconfig, which tells git-lfs what address to call")
    if git(work, "status", "--porcelain", env=env, off=off):
        git(work, "commit", "-q", "--no-verify", "-m", message, env=env, off=off)


def changed(repo, base, branch):
    return git(repo, "diff", "--name-only", f"{base}...{branch}").splitlines() if has_branch(repo, branch) else []


def remove(repo, work, branch, base):
    """Take the copy away; the branch stays, unless nothing was ever put on it."""
    git(repo, "worktree", "remove", "--force", work, ok=True)
    shutil.rmtree(work, ignore_errors=True)
    git(repo, "worktree", "prune")
    if has_branch(repo, branch) and git(repo, "rev-parse", branch) == git(repo, "rev-parse", base):
        git(repo, "branch", "-q", "-D", branch)
