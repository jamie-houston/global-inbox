"""The working copy a run gets, on a branch of its own. The worker does the git part and names the git folder itself, with hooks off:
nothing an agent leaves in the copy decides what git does. Nothing here merges or pushes."""
import os
import shutil
import subprocess


class CopyError(Exception):
    pass


def git(repo, *args, env=None, ok=False):
    r = subprocess.run(["git", "-C", repo, "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args],
                       capture_output=True, text=True, env=dict(os.environ, **(env or {})))
    if r.returncode and not ok:
        raise CopyError(f"git {args[0]} in {repo}: {r.stderr.strip()}")
    return r.stdout.strip()


def has_branch(repo, name):
    return bool(git(repo, "rev-parse", "--verify", "-q", f"refs/heads/{name}", ok=True))


def make(repo, work, branch, base):
    """A copy at `work` on `branch`, made from `base` if it isn't there yet. Returns its git folder."""
    git(repo, "worktree", "prune")
    git(repo, "worktree", "add", "-q", *([work, branch] if has_branch(repo, branch) else ["-b", branch, work, base]))
    return git(work, "rev-parse", "--absolute-git-dir")


def commit(work, gitdir, message):
    """Not if there is a repo in the copy that the run made: git asks such a one how it stands, and then runs what its settings say."""
    if any(name.casefold() == ".git" and at != work for at, folders, files in os.walk(work) for name in folders + files):
        raise CopyError("the run made a git repo of its own in the copy, and git would run what that says")
    env = {"GIT_DIR": gitdir, "GIT_WORK_TREE": work}
    git(work, "add", "-A", env=env)
    if git(work, "status", "--porcelain", env=env):
        git(work, "commit", "-q", "--no-verify", "-m", message, env=env)


def changed(repo, base, branch):
    return git(repo, "diff", "--name-only", f"{base}...{branch}").splitlines() if has_branch(repo, branch) else []


def remove(repo, work, branch, base):
    """Take the copy away; the branch stays, unless nothing was ever put on it."""
    git(repo, "worktree", "remove", "--force", work, ok=True)
    shutil.rmtree(work, ignore_errors=True)
    git(repo, "worktree", "prune")
    if has_branch(repo, branch) and git(repo, "rev-parse", branch) == git(repo, "rev-parse", base):
        git(repo, "branch", "-q", "-D", branch)
