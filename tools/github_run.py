"""The whole run of a commit on GitHub's Macs, for `global-inbox test --tell`: the commit goes up as a branch `check/…`,
.github/workflows/check.yml runs its five parts there, `gh` says how they ended, and the branch is deleted again. Anything but
a clean pass of all five means: run it here. On in a clone that pushes to the public repo; off: git config globalinbox.githubchecks false"""
import contextlib
import fcntl
import json
import os
import re
import shutil
import subprocess
import time

PARTS = 5  # as the matrix in check.yml
WORKFLOW = ".github/workflows/check.yml"
# a pass counts only while these are as on `main`: a branch that changed one could write its own pass. The last five are what
# `global-inbox` loads before it runs a test
AS_ON_MAIN = (".github", "tools/test_seconds.json", "tools/github_run.py", "bin/global-inbox", "tools/one_run.py", "tools/practice_lock.py",
              "tools/at_home.py", "tools/practice_hermes.py", "tools/rehearse.py", "tools/shapes.py", "core/settings.py")
LIMIT = 20 * 60  # seconds from the push to the last part's result
EVERY = 30  # seconds between two looks
QUEUED = 6 * 60  # a part that still has no machine by then ends the try
LEFT = []  # check branches that couldn't be deleted


class Here(Exception):
    """Why the run goes on here."""


def git(root, *args, timeout=60):
    env = {"GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=20", **os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, env=env, timeout=timeout)


def config(root, name):
    return git(root, "config", "--get", name).stdout.strip()


def on(root):
    return config(root, "globalinbox.public") == "true" and git(root, "config", "--type=bool", "--get", "globalinbox.githubchecks").stdout.strip() != "false"


def as_on_main(root, head):
    r = git(root, "diff", "--name-only", "refs/heads/main", head, "--", *AS_ON_MAIN)
    if r.returncode:
        raise Here("it can't be held against main")
    if r.stdout.strip():
        raise Here(f"not as on main, so only a run here counts: {', '.join(r.stdout.split())}")


def api(path, *more):
    """What GitHub says, or None: not reached, or no sense in it."""
    try:
        r = subprocess.run(["gh", "api", path, *more], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        return None if r.returncode else json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def run(root, head):
    """-> (seconds, "") if all five parts passed there for exactly this commit, else (None, why it has to run here)."""
    began = time.monotonic()
    try:
        as_on_main(root, head)
        with turn():
            passed_there(root, head)
        as_on_main(root, head)  # main may have moved meanwhile
    except Here as e:
        return None, str(e)
    except Exception as e:  # whatever goes wrong here, the run here is still owed
        return None, f"the try on GitHub broke ({type(e).__name__})"
    return time.monotonic() - began, ""


@contextlib.contextmanager
def turn():
    """Five free Macs are one whole run at a time: a second one doesn't wait for them, it runs here."""
    folder = f"{os.path.expanduser('~')}/.local/state/global-inbox"
    os.makedirs(folder, exist_ok=True)
    with open(f"{folder}/github-turn", "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Here("another run has GitHub's Macs") from None
        yield


def passed_there(root, head):
    """Push, wait, delete. Returns only for a pass."""
    repo = re.match(r"(?:git@|ssh://git@|https://)github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", config(root, "remote.origin.url"))
    if not repo:
        raise Here("`origin` isn't a repo on GitHub")
    repo = repo[1]
    hooks = config(root, "core.hookspath")
    if not hooks or not os.access(os.path.join(root, hooks, "pre-push"), os.X_OK):
        raise Here("the private check at push is off, so nothing goes up")
    if not shutil.which("gh") or api(f"repos/{repo}") is None:
        raise Here("GitHub wasn't reached (`gh`)")
    branch = f"check/{head[:12]}-{int(time.time())}"  # a name of its own each time, and no word of the owner's in it
    began = time.monotonic()
    try:
        r = git(root, "push", "--no-follow-tags", "origin", f"{head}:refs/heads/{branch}", timeout=180)
        if r.returncode:
            print(r.stderr.strip(), flush=True)
            raise Here("the push of the check branch was refused or didn't arrive")
        print(f"on GitHub's Macs as {branch}; up to {LIMIT // 60} minutes.", flush=True)
        wait(repo, head, branch, began + LIMIT)
    finally:
        try:
            gone = not git(root, "push", "origin", f":refs/heads/{branch}", timeout=180).returncode
            gone = gone or git(root, "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}").returncode == 2
        except subprocess.TimeoutExpired:
            gone = False
        if not gone:
            LEFT.append(branch)  # said with the result: a passed run's own output goes


def wait(repo, head, branch, end):
    """Until the run of this very push has ended well. Only a run that a push of this repo's own branch started counts."""
    jobs, going, heard = [], None, False
    while time.monotonic() < end:
        found = api(f"repos/{repo}/actions/workflows/{os.path.basename(WORKFLOW)}/runs?head_sha={head}&branch={branch}&event=push")
        runs = [r for r in (found or {}).get("workflow_runs", [])
                if r.get("head_sha") == head and r.get("head_branch") == branch and r.get("event") == "push" and r.get("path") == WORKFLOW
                and r.get("run_attempt") == 1  # started again by hand, it says nothing about the first try
                and (r.get("head_repository") or {}).get("full_name", "").lower() == repo.lower()]
        heard = heard or found is not None
        if runs:
            going = runs[0]
            jobs = (api(f"repos/{repo}/actions/runs/{going['id']}/jobs?filter=latest&per_page=30") or {}).get("jobs", [])
            done = going.get("status") == "completed"
            bad = sorted(f"{j['name']}: {j['conclusion']}" for j in jobs if j.get("status") == "completed" and j.get("conclusion") != "success")
            if bad or (done and going.get("conclusion") != "success"):
                if not done:
                    cancel(repo, going)
                raise Here(f"it didn't pass on GitHub ({', '.join(bad) or going.get('conclusion')})")
            if done and jobs:
                passed = {j["name"] for j in jobs if j.get("conclusion") == "success" and j.get("head_sha") == head}
                if passed != {f"tests ({n})" for n in range(1, PARTS + 1)} or len(jobs) != PARTS:
                    raise Here(f"GitHub's run didn't have the {PARTS} parts, each passed")
                return
        if time.monotonic() >= end - LIMIT + QUEUED and any(j.get("status") == "queued" for j in jobs):
            break
        time.sleep(EVERY)
    if going and going.get("status") != "completed":
        cancel(repo, going)  # or it would hold the Macs for the next one
    if any(j.get("status") == "queued" for j in jobs):
        raise Here(f"a part got no machine in {min(QUEUED, LIMIT) // 60} minutes")
    raise Here(f"no answer in {LIMIT // 60} minutes" if heard else "GitHub didn't answer")


def cancel(repo, run):
    for _ in range(3):  # one call that doesn't arrive would leave it there, with the Macs
        if api(f"repos/{repo}/actions/runs/{run['id']}/cancel", "-X", "POST") is not None:
            return
        time.sleep(EVERY / 10)


def count(head, passed, why, seconds):
    """A line for each run that was to go there, for counting how often it had to run here. Nothing decides by it."""
    path = f"{os.path.expanduser('~')}/.local/state/global-inbox/github-runs.jsonl"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps({"at": round(time.time()), "head": head, "where": "here" if why else "github", "why": why,
                            "passed": passed, "seconds": round(seconds)}) + "\n")
