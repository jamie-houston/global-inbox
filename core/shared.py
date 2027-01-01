"""A job that somebody shared: a folder `shared/NAME/` of a git repo, with a program and `job.json` (shapes/shared-job.json).
Everything in it is somebody else's: it is read out of git without being checked out, shown as text, and refused whole with the
reason if any of it isn't what it should be. Nothing here runs any of it. Adding it and fencing it: adapters/shared_mac.py."""
import json
import os
import re
import subprocess
import unicodedata

FOLDER = "shared"  # where in a repo the jobs are
FIELDS = {"name": str, "what": str, "result": str, "by": str, "run": str, "when": str, "ai": bool, "costs": str, "needs": list, "reads": list, "asks": dict, "internet": bool}
NEEDED = ("name", "what", "result", "by", "run", "when", "ai", "internet")
NAME = r"[a-z0-9][a-z0-9-]{0,40}"  # of a job's folder and of a place
GETS = ("read", "write", "words")  # what an answer gives the job: a folder to read, one to write in too, or only the words
RESERVED = r"HOME|PATH|TMPDIR|RESULTS|LANG|SHELL|ENV|IFS|(DYLD|LD|PYTHON|BASH|GIT|SSH|GI)_.*"
DAYS = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
FILES, BYTES = 40, 200_000  # more than a person reads through
LINE = 500  # letters: a longer line is not read, it is scrolled past
JOBS = 60  # of one repo: each is read whole for the list
GAP = 50  # empty lines in a row: what comes after them is scrolled past too
BLANK = "\u115f\u1160\u3164\uffa0\u2800\u034f\u17b4\u17b5\u180b\u180c\u180d"  # letters and marks that show as nothing
NO_AI = "jobs that use AI can't be added yet"


class Refused(Exception):
    pass


def hides(text):
    """Is there a character that can make a screen show something else than what is there?"""
    text = text.replace("\r\n", "\n")
    if text.isascii():
        return any(c < " " and c not in "\n\t" or c == "\x7f" for c in text)
    return any(c not in "\n\t " and (unicodedata.category(c) in ("Cc", "Cf", "Zs", "Zl", "Zp", "Co", "Cs") or c in BLANK or "\U000e0100" <= c <= "\U000e01ef"
                                    or "\ufe00" <= c <= "\ufe0f" and not unicodedata.category(before).startswith("S"))  # after a sign it makes an emoji
               for before, c in zip(" " + text, text))


def one_line(value, long=300):
    return isinstance(value, str) and 0 < len(value) <= long and "\n" not in value and "\t" not in value and "\r" not in value and not hides(value)


def times(when):
    """The part of a launchd agent that says when: `8:30`, `Mon 8:30`, `weekdays 8:30` or `every 30 minutes`."""
    if every := re.fullmatch(r"every ([0-9]{1,4}) minutes", when):
        if int(every[1]) >= 5:
            return {"StartInterval": int(every[1]) * 60}
    elif at := re.fullmatch(rf"(?:({'|'.join(DAYS)}|weekdays) )?([0-9]{{1,2}}):([0-9][0-9])", when):
        time = {"Hour": int(at[2]), "Minute": int(at[3])}
        if time["Hour"] < 24 and time["Minute"] < 60:
            days = range(1, 6) if at[1] == "weekdays" else [DAYS.index(at[1])] if at[1] else [None]
            return {"StartCalendarInterval": [time if d is None else {"Weekday": d, **time} for d in days]}
    raise Refused("`when` in job.json is none of: 8:30, Mon 8:30, weekdays 8:30, every 30 minutes (5 or more)")


def plain(text, long):
    """Words from a repo or from git about one, for a screen: one line, nothing that hides, and not more than `long`."""
    out = " ".join("".join(c for c in str(text) if c in "\n\t " or not unicodedata.category(c).startswith(("C", "Z"))).split())
    return out if len(out) <= long else out[:long - 1] + "…"


def text_of(path, mode, data):
    if mode == "120000":
        raise Refused(f"{path} is a link")
    if mode not in ("100644", "100755"):
        raise Refused(f"{path} isn't a plain file")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused(f"{path} isn't text") from None
    if "\0" in text:
        raise Refused(f"{path} isn't text")
    if hides(text):
        raise Refused(f"{path} has characters that can hide what is written there")
    if any(len(line) > LINE for line in text.splitlines()):
        raise Refused(f"{path} has a line too long to read: at most {LINE} letters")
    if re.search(rf"\n([ \t]*\r?\n){{{GAP}}}", text):
        raise Refused(f"{path} has more than {GAP} empty lines in a row, and what comes after them is easily missed")
    return text


def once(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("a name twice")  # the page shows both, and the last one counts
    return dict(pairs)


def read(files, ai=(), reserved=None):
    """`files`: {path in the job's folder: (git's mode, bytes)}. The words of job.json, with every field, and `files`: {path: text}.
    `ai`: words that, among what must be on the Mac, mean it uses AI. `reserved`: more names that no answer may have."""
    if len(files) > FILES or sum(len(data) for _, data in files.values()) > BYTES:
        raise Refused(f"it is too big to read through: at most {FILES} files and {BYTES // 1000} kB")
    taken = {}
    for path in files:
        parts = path.split("/")
        if not one_line(path) or "\\" in path or "\ufffd" in path or any(p in ("", ".", "..") or len(p.encode()) > 200 for p in parts):
            raise Refused(f"it has a file with a name that won't do: {path[:100]!r}")
        for i in range(1, len(parts) + 1):
            name = "/".join(parts[:i])
            if taken.setdefault(unicodedata.normalize("NFD", name).casefold(), name) != name:
                raise Refused(f"two of its files have the same name on a Mac: {path}")
    texts = {path: text_of(path, *files[path]) for path in sorted(files)}
    if "job.json" not in texts:
        raise Refused("there is no job.json")
    try:
        job = json.loads(texts["job.json"], object_pairs_hook=once)
        if not isinstance(job, dict):
            raise ValueError
    except (ValueError, RecursionError):
        raise Refused("job.json doesn't read") from None
    for key in job:
        if key not in FIELDS:
            raise Refused(f"job.json has a field Overview doesn't know: it doesn't know `{key}`"[:300] if one_line(key) else "job.json has a field Overview doesn't know")
    needs = job.get("needs", [])
    if job.get("ai") is True or isinstance(needs, list) and any(word in str(n).lower() for n in needs for word in ai):
        raise Refused(NO_AI)
    for key in NEEDED:
        if key not in job:
            raise Refused(f"job.json has no `{key}`")
    for key, value in job.items():
        if type(value) is not FIELDS[key] or FIELDS[key] is str and not one_line(value):
            raise Refused(f"`{key}` in job.json isn't what it should be")
    job = {"costs": "", "needs": [], "reads": [], "asks": {}, **job}
    if not all(one_line(n) for n in job["needs"]):
        raise Refused("`needs` in job.json isn't a list of words")
    if not all(one_line(p) and re.match(r"~/.|/.", p) and ".." not in p.split("/") for p in job["reads"]):
        raise Refused("`reads` in job.json takes full paths, or ones that start with ~/, without `..`")
    for key, ask in job["asks"].items():
        if not (re.fullmatch(r"[A-Z][A-Z0-9_]{0,30}", key) and not re.fullmatch(RESERVED, key) and not (reserved and re.fullmatch(reserved, key)) and isinstance(ask, dict)
                and set(ask) == {"ask", "gets"} and one_line(ask["ask"]) and ask["gets"] in GETS):
            raise Refused(f"`asks` in job.json: each is a name in capitals with `ask` (words) and `gets` ({', '.join(GETS)})")
    if job["run"] not in texts or not job["run"].endswith((".py", ".sh")):
        raise Refused("`run` in job.json has to name a .py or .sh file of the folder")
    times(job["when"])
    return {**job, "files": texts}


def git(folder, *args, text=True, data=None, env=None):
    """git on the fetched copy of a repo, which has nothing checked out; no hook or helper of the repo's runs."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file:https:ssh", **(env or {}))
    try:
        done = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "log.showSignature=false", f"--git-dir={folder}", *args],
                              capture_output=True, env=env, timeout=120, input=data)
    except subprocess.TimeoutExpired:
        raise Refused("git took too long") from None
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip().splitlines() or ["no reason given"]
        raise Refused("git couldn't do it: " + next((line for line in said if line.startswith("fatal: ")), said[-1]))  # its advice comes after
    return done.stdout.decode("utf-8", "replace").strip() if text else done.stdout


def fetch(address, folder):
    """Bring `folder` (a bare repo of ours) up to date with `address`. The commit it is at now."""
    if not os.path.isdir(folder):
        os.makedirs(folder)
        git(folder, "init", "-q", "--bare")
    git(folder, "fetch", "-q", "--no-tags", "--no-recurse-submodules", "--no-auto-maintenance", "--force", "--", address, "HEAD:refs/heads/seen")
    return git(folder, "rev-parse", "refs/heads/seen")


def names(folder, commit):
    """The jobs of a commit: the folders of `shared/`."""
    listed = git(folder, "ls-tree", "-z", "-d", "--name-only", commit, f"{FOLDER}/")
    found = sorted(n.split("/", 1)[1] for n in listed.split("\0") if re.fullmatch(f"{FOLDER}/{NAME}", n))
    if len(found) > JOBS:
        raise Refused(f"it has more than {JOBS} jobs, which is too many to read for a list")
    return found


def files(folder, commit, name):
    """{path: (mode, bytes)} of one job at a commit."""
    top, out, size = f"{FOLDER}/{name}/", {}, 0
    for row in git(folder, "ls-tree", "-r", "-z", "-l", commit, top, text=False).split(b"\0"):
        if not row:
            continue
        head, path = row.split(b"\t", 1)
        mode, kind, sha, long = head.decode().split()
        size += int(long) if long.isdigit() else 0
        if len(out) >= FILES or size > BYTES:
            raise Refused(f"it is too big to read through: at most {FILES} files and {BYTES // 1000} kB")
        data = git(folder, "cat-file", "blob", sha, text=False) if kind == "blob" else b""
        out[path.decode("utf-8", "replace").removeprefix(top)] = (mode, data)
    if not out:
        raise Refused(f"there is no job of that name: {name}")
    return out
