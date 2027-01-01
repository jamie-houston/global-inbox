#!/usr/bin/env python3
"""check-private.py FOLDER [--fine FILE] [--words FILE]: check a folder that is about to leave this Mac, every file name and
every file, against a list of private words and patterns for addresses, keys, phone numbers, long ids and home paths.
Prints file:line: what, and exits 1 if anything is found (2 if it can't check).
The hooks in `.githooks/` run it on git's own things instead of a folder, where only what is new counts:
--staged (what is about to be committed), --message FILE, --push REMOTE (every commit that goes out, each by itself; git's lines on stdin).
--on switches the hooks on. Off again: git config --unset core.hooksPath
Git config `globalinbox.public true`: only `main` and `check/…` can be pushed, and this Mac's own mail address is a find too, unless it is GitHub's no-reply one.
The words are in no repo: ~/.local/share/global-inbox/private-words.txt, one a line, a leading * matches inside other words too.
--fine: finds that are fine, with all that is in them, `FILE | found text | why` a line.
The owner's first name (also in a name like `waits_for_NAME`), folders, dates, time zones and story numbers are finds like the others."""
import argparse
import collections
import fnmatch
import hashlib
import os
import re
import subprocess
import sys
import time

try:
    import at_home  # the owner's name and folders: only on the owner's Mac, where this file stands beside it
    LOST = False
except ImportError as e:
    at_home, LOST = None, isinstance(e, ModuleNotFoundError)  # the file is gone; any other ImportError is its word that this Mac never had an owner's values
NOTHING = r"(?!)"  # a pattern that matches nowhere
WORDS = "~/.local/share/global-inbox/private-words.txt"
# joined to more letters (a home folder, a handle) it stops; a handle with a surname stops on the surname
NAME = re.compile(rf"(?<![A-Za-z0-9]){at_home.ME}(?![A-Za-z0-9])" if at_home else NOTHING, re.I)
MONEY = r"(?:mortgage|escrow|loan|salary|paycheck|income|balance|retirement|401k|net worth|savings|insurance)s?"
AMOUNT = r"(?:[$€£]\s?\d[\d,]*(?:\.\d+)?|(?<![\w.,])\d[\d,]*\.\d\d(?![\w.]))"
STOPS = {
    "email": r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+",
    "IP address": r"(?<!\d)(?<!\d\.)(?:\d{1,3}\.){3}\d{1,3}(?!\.?\d)",  # also at a sentence's end and in a file name
    "IPv6 address": r"(?i)(?<![\w:])(?=[a-f:]*\d)(?:(?:[0-9a-f]{1,4}:){7}[0-9a-f]{1,4}|(?:[0-9a-f]{1,4}:){1,6}:(?:(?:[0-9a-f]{1,4}:){0,5}[0-9a-f]{1,4})?)(?![\w:])",
    "web address": r"https?://(?!127\.0\.0\.1|localhost\b)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+[^\s\"'`)<>\\]*",
    "server by its short name": r"(?<![\w.+-])[\w.+-]+@(?!localhost\b)[A-Za-z][\w-]+(?![\w.-]*\.)(?![\w-])|https?://(?!127\.0\.0\.1|localhost\b)[A-Za-z][A-Za-z0-9-]*(?![A-Za-z0-9.-])[^\s\"'`)<>\\]*",
    "private network name": r"(?<![\w.-])[\w-]+(?:\.[\w-]+)*\.(?:ts\.net|local|lan)\b(?!\.?\w)",
    "key": r"(?<![A-Za-z0-9_-])(?:sk-|pk_|sk_live_|gh[pousr]_|github_pat_|glpat-|xox[a-z]-|AKIA|AIza)[-_A-Za-z0-9]{12,}|(?<![A-Za-z0-9_-])eyJ[-_A-Za-z0-9]{5,}\.[-_A-Za-z0-9]{5,}\.|BEGIN [A-Z ]*PRIVATE KEY|Bearer [A-Za-z0-9._-]{12,}",
    "phone": r"(?<![A-Za-z0-9.-])(?:\+?1[-. ]?)?(?:\(\d{3}\)[-. ]?|\d{3}[-. ])\d{3}[-. ]\d{4}(?![A-Za-z0-9-])",
    "id with dashes": r"(?i)(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![0-9a-f])",
    "key with / or +": r"(?<![A-Za-z0-9+/])(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])(?=[A-Za-z0-9+/]*\d)(?=[A-Za-z0-9/]*\+|[A-Za-z0-9+]*/)[A-Za-z0-9+/]{32,}={0,2}",
    "password or token": r"""(?i)(?:password|passwd|secret|token|api[_-]?key)["']?\s*[:=]\s*["'][^"'\s{}$<>()]{8,}["']""",
    "amount": rf"(?i)\b{MONEY}\b[^\n]{{0,60}}?{AMOUNT}|{AMOUNT}[^\n]{{0,60}}?\b{MONEY}\b",  # what somebody owes, earns or has
    "street address": r"(?<![\w.-])\d{1,5} (?:[NSEW]\.? )?(?:[A-Z][a-z]+ ){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Court|Ct|Boulevard|Blvd|Way|Circle|Place|Terrace)\b",
    "long id": r"(?<![A-Za-z0-9])(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9]{16,}(?![A-Za-z0-9])|(?<!\d)\d{9,}(?!\d)",
    "home path": r"/Users/[^\s\"'`)]*|/home/(?!(?:hub|hermes)(?![\w-]))[a-z][^\s\"'`)]*|(?<![\w.])/root/[^\s\"'`)]*|(?<!\w)~/(?!\.)(?!Library/)[^\s\"'`)]*",  # the dot folders and Library in a home folder are on every Mac
}
SET_ASIDE = r"(?:[\w-]+\.)*(?:example\.(?:com|org|net)|[\w-]+\.(?:example|invalid|test))"  # names nobody can own
EXAMPLES = re.compile(rf"(?i)(?:noreply@[\w.-]+|(?:[^@]+)@users\.noreply\.github\.com|.+@{SET_ASIDE}|"
                      rf"(?:192\.0\.2|198\.51\.100|203\.0\.113)\.\d+|https?://{SET_ASIDE}(?::\d+)?(?:[^\w.@:/?#-][^@/?#]*)?(?:[/?#].*)?)")  # nothing with an @ before the path: that is somebody else's host
MADE_UP_ID = re.compile(r"(?i)[a-z0-9]{0,4}([a-z0-9])\1{7,}[a-z0-9]{0,2}|([a-z0-9])\2{7}-.+")  # nearly all of it one character, or its first part
MADE_UP_DAYS = ("tests/", "shapes/")  # their days, and the parts of their plans, are made up
WORDS_OF_HOME = {
    "the owner's name": NAME.pattern,
    "the owner's folders": rf"\b(?:{'|'.join(at_home.FOLDERS)})\b" if at_home else NOTHING,
    "dates": r"20(?:25|26|27)[-/]\d\d[-/]\d\d|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.? \d{1,2}\b",
    "time zones": r"(?<=\d\dT)\d\d:\d\d(?::\d\d(?:\.\d+)?)?[+-](?!00:?00)\d\d:?\d\d|\b(?:America|Europe|Asia|Africa|Australia|Pacific|Atlantic)/[A-Z]\w+",  # they say where somebody lives
    "story numbers": r"(?i)(?<![\w-])(?:(?:stor(?:y|ies)|chunks?|global-inbox)[ -]|gi-)\d+[a-z]?\b|(?<=\s)\(\d\d\)",
}

PATTERNS = [re.compile(p) for p in STOPS.values()] + [re.compile(p, re.I) for p in WORDS_OF_HOME.values()]


def cant(why):
    print(f"check-private: {why}", file=sys.stderr)
    sys.exit(2)


if LOST and os.path.lexists(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "bin", "global-inbox")):
    cant("tools/at_home.py is missing, so the owner's name and folders can't be told")


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]


def is_text(data):
    try:
        return "\0" not in data.decode("utf-8")
    except UnicodeDecodeError:
        return False


def beside_the_picture(data):
    """What a PNG holds that isn't the picture: a text, the place it was taken, bytes after its end. "" if nothing; None: this is no PNG."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    at, more = 8, []
    while at < len(data):
        kind = data[at + 4:at + 8]
        if kind not in (b"IHDR", b"PLTE", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"sBIT", b"bKGD", b"pHYs", b"IDAT", b"IEND"):
            more.append(repr(kind)[2:-1])
        at += 12 + int.from_bytes(data[at:at + 4], "big")
        if kind == b"IEND":
            break
    return ", ".join(more + ["bytes after its end"] * (at != len(data)))


def by_itself(word):
    """The pattern for a word that stands alone or is joined to others as in code: openWord, wordList, word2."""
    low, own, capital = (re.escape(w) for w in (word.lower(), word, word[0].upper() + word[1:]))
    return rf"(?i:(?<![A-Za-z0-9]){low}(?![A-Za-z0-9]))|(?<=[a-z0-9]){capital}(?![a-z])|(?<![A-Za-z])(?:{low}|{own}|{capital})(?=[A-Z0-9])"


def stops_of(path, fine_path):
    """(the words as patterns and then the other patterns, the patterns of home, the finds that are fine)."""
    try:
        words = rows(os.path.expanduser(path))
        fine = [[part.strip() for part in row.split("|", 2)] for row in rows(fine_path)] if fine_path else []
    except OSError as e:
        cant(f"can't read {e.filename}, so nothing was checked")
    if not words:
        cant(f"{path} has no words, so nothing was checked")
    if any(len(row) != 3 or not all(row) for row in fine):
        cant(f"each line of {fine_path} is FILE | found text | why")
    stops = [(f"word {w}", re.compile(rf"(?i:{re.escape(w[1:])})" if w[0] == "*" else by_itself(w))) for w in words]
    stops += [(what, re.compile(p)) for what, p in STOPS.items()]
    return stops, [(what, re.compile(p, re.I)) for what, p in WORDS_OF_HOME.items()], fine


def finds(rel, text, stops, fine):
    """(where in the text, what, the found text), for text that is or goes into `rel`."""
    names_at = [m.span() for m in NAME.finditer(text)]
    low = text.lower()
    here = {ok for file, ok, _ in fine if ok in text and fnmatch.fnmatchcase(rel, file)}
    fine_at = [m.span() for p in PATTERNS for m in p.finditer(text) if m.group(0) in here] if here else []
    for what, pattern in stops:
        if what.startswith("word ") and what[5:].lstrip("*").lower() not in low:  # most words are nowhere, and looking is quicker than matching
            continue
        if what == "dates" and rel.startswith(MADE_UP_DAYS):
            continue
        for m in pattern.finditer(text):
            found = m.group(0)
            if what == "story numbers" and rel.startswith(MADE_UP_DAYS) and found.lower().startswith("chunk"):
                continue  # how a made-up plan's part is headed
            if what != "the owner's name" and any(start <= m.start() and m.end() <= end for start, end in names_at):
                continue
            if what in ("email", "IP address", "web address") and EXAMPLES.fullmatch(found) or what in ("long id", "id with dashes") and MADE_UP_ID.fullmatch(found):
                continue
            if any(start <= m.start() and m.end() <= end for start, end in fine_at):  # also a word in an address that is fine
                continue
            listed = rel == "share/fine.txt" and not what.startswith("word ")  # the list names what it lets through
            if any(found == ok and (listed or fnmatch.fnmatchcase(rel, file)) for file, ok, _ in fine):
                continue
            yield m.start(), what, found


def git(*args, binary=False):
    r = subprocess.run(["git", "-c", "core.quotePath=false", *args], capture_output=True)
    if r.returncode:
        cant(f"git {args[0]} failed, so nothing was checked: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def new_in(sha, parents, stops, fine):
    """The finds that this commit brings: more of them than it takes away, and in a merge none that a parent has.
    So a line that is moved, or edited and keeps what it had, is not new."""
    changed = []  # per parent: {path: (mode, blob) there, (mode, blob) here}
    for parent in parents or [None]:
        out = git("diff-tree", "-r", "-z", "--no-renames", "--no-commit-id", *([parent, sha] if parent else ["--root", sha])).split("\0")
        changed.append({path: tuple(zip(meta[1:].split()[:2], meta.split()[2:4])) for meta, path in zip(out[::2], out[1::2])})
    paths = set.intersection(*map(set, changed))
    blob = lambda side: git("cat-file", "blob", side[1], binary=True) if side[0].startswith(("100", "120")) else b""
    more, less, where = collections.Counter(), collections.Counter(), {}
    beside = []

    def look(count, rel, text, at):
        for start, what, found in finds(rel, text, stops, fine):
            count[what, found] += 1
            if count is more:
                where.setdefault((what, found), []).append(at(text.count("\n", 0, start)))

    for path in sorted(paths):
        olds = [blob(c[path][0]) for c in changed]
        data = blob(changed[0][path][1])
        there, here = any(c[path][0][0] != "000000" for c in changed), changed[0][path][1][0] != "000000"
        if here and not there:
            look(more, path, path, lambda n, path=path: f"{path}:name")
        if there and not here:
            look(less, path, path, str)
        if here and not is_text(data) and data not in olds:
            seen = hashlib.sha256(data).hexdigest()[:12]
            if (path, seen) not in [(file, ok) for file, ok, _ in fine]:
                beside.append(f"{path}: a picture to look at: {seen}")
        png = beside_the_picture(data)
        if png:
            if data not in olds:
                beside.append(f"{path}: more than a picture: {png}")
            continue
        lines = lambda d: [] if png is not None or beside_the_picture(d) is not None else d.decode("utf-8", "replace").split("\n")
        new, old = lines(data), collections.Counter()
        for d in olds:
            old |= collections.Counter(lines(d))
        added, left = [], old.copy()
        for number, line in enumerate(new, 1):
            if left[line]:
                left[line] -= 1
            else:
                added.append((number, line))
        look(more, path, "\n".join(line for _, line in added), lambda n, path=path, added=added: f"{path}:{added[n][0]}")
        look(less, path, "\n".join((old - collections.Counter(new)).elements()), str)
    return beside + [f"{at}: {what}: {found[:80]}" for (what, found), n in (more - less).items() for at in where[what, found][-n:]]


def in_message(text, stops, fine):
    stops = [(what, p) for what, p in stops if what != "story numbers"]  # in a message they say nothing to a stranger
    return [f"message:{text.count(chr(10), 0, at) + 1}: {what}: {found[:80]}" for at, what, found in finds("message", text, stops, fine)]


def config(name):
    return subprocess.run(["git", "config", "--get", name], capture_output=True, text=True).stdout.strip()


def pushed(remote, stops, fine):
    """What stops this push: every commit that goes out and was made since the hooks were switched on."""
    public = config("globalinbox.public") == "true"
    since = 0 if public else int(config("globalinbox.since") or 0)
    own = config("user.email")
    if public and not own.endswith("@users.noreply.github.com"):  # that one holds the account's name and is made to be published
        own = ""
    # the account that is pushed to: its no-reply address and name are on its public commits, so they pass as an author, and nowhere else
    account = re.match(r"(?:git@github\.com:|ssh://git@github\.com/|https://github\.com/)([A-Za-z0-9-]+)/", config(f"remote.{remote}.url"))
    account = account and account[1]
    said, commits = [], {}
    for line in sys.stdin.read().splitlines():
        _, local, ref, there = line.split()
        if not local.strip("0"):
            continue  # takes a branch away: nothing goes out
        if public and ref != "refs/heads/main" and not re.fullmatch(r"refs/heads/check/[0-9a-f]{12}-\d+", ref):  # the second: the whole run on GitHub's Macs names it so (tools/github_run.py)
            said.append(f"{ref}: only main and check/… can be pushed")
        not_these = [f"^{there}"] if there.strip("0") else ["--not", f"--remotes={remote}"]
        for row in git("rev-list", "--reverse", "--timestamp", "--parents", local, *not_these).split("\n"):
            if row:
                at, sha, *parents = row.split()
                if int(at) >= since:
                    commits[sha] = parents
    for sha, parents in commits.items():
        author, committer, by, through, message = git("show", "-s", "--format=%ae%x00%ce%x00%an%x00%cn%x00%B", sha).split("\0", 4)
        found = new_in(sha, parents, stops, fine) + in_message(message, stops, fine)
        theirs = account and re.fullmatch(rf"\d+\+{account}@users\.noreply\.github\.com", author)
        for address in sorted(({committer} if theirs else {author, committer}) - {own}):
            found += [f"address {address}: {what}" for _, what, _ in finds("message", address, stops, fine)][:1]
        for name in sorted(({through} if theirs and by == account else {by, through}) - {config("user.name")}):  # the owner's own is in every commit, also once public
            found += [f"name {name}: {what}" for _, what, _ in finds("message", name, stops, fine)][:1]
        said += [f"{sha[:9]} {what}" for what in found]
    return said


def hook(a):
    """--staged, --message or --push, run from a repo's top folder."""
    stops, home, fine = stops_of(a.words, a.fine or ("share/fine.txt" if os.path.exists("share/fine.txt") else None))
    stops = home + stops
    if a.staged:
        parents = [p for p in (subprocess.run(["git", "rev-parse", "-q", "--verify", "HEAD"], capture_output=True, text=True).stdout.strip(),) if p]
        merging = git("rev-parse", "--git-path", "MERGE_HEAD").strip()
        if os.path.exists(merging):
            parents += rows(merging)
        # the commit as it would be, which nothing points to
        sha = git("-c", "user.name=x", "-c", "user.email=x", "commit-tree", git("write-tree").strip(), *[x for p in parents for x in ("-p", p)], "-m", "x").strip()
        said = new_in(sha, parents, stops, fine)
    elif a.message:
        with open(a.message, encoding="utf-8", errors="replace") as f:
            text = f.read().split("# ------------------------ >8")[0]
        said = in_message("\n".join(line for line in text.split("\n") if not line.startswith("#")), stops, fine)
    else:
        said = pushed(a.push, stops, fine)
    if said:
        print("\n".join(said), file=sys.stderr)
        print(f"check-private: {len(said)} found, so nothing was {'pushed' if a.push else 'committed'}. A find that is fine gets a line in share/fine.txt.", file=sys.stderr)
        sys.exit(1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", nargs="?")
    p.add_argument("--fine")
    p.add_argument("--words", default=WORDS)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--message")
    mode.add_argument("--push")
    mode.add_argument("--on", action="store_true")
    a = p.parse_args()
    if a.on:
        hooks = git("worktree", "list", "--porcelain").split("\n")[0].split(" ", 1)[1] + "/.githooks"
        if not os.path.isdir(hooks):
            cant(f"{hooks} isn't there, so nothing was switched on")
        lock = git("rev-parse", "--path-format=absolute", "--git-common-dir").strip() + "/hooks/pre-push"
        if os.path.exists(lock) and "global-inbox: push lock" in open(lock, encoding="utf-8", errors="replace").read():
            cant("this is the old repo and has the push lock, which these hooks would switch off. Nothing was switched on")
        git("config", "globalinbox.since", str(int(time.time())))  # older commits hold what the code held then
        git("config", "core.hooksPath", hooks)  # the whole path: a working folder on a branch without `.githooks` would run none
        print("The check at commit and push is on. Off: git config --unset core.hooksPath")
        return
    if a.staged or a.message or a.push:
        return hook(a)
    if not a.folder:
        p.error("a folder, or one of --staged, --message, --push, --on")
    stops, home, fine = stops_of(a.words, a.fine)
    stops = home + stops
    found, files = 0, 0
    def shut(e):  # os.walk alone would pass over it
        cant(f"can't list {e.filename}, so nothing was checked")

    for folder, dirs, names in os.walk(a.folder, onerror=shut):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        for n in sorted(names + dirs):
            path = os.path.join(folder, n)
            rel = os.path.relpath(path, a.folder)
            lines = [("name", rel)]
            if os.path.islink(path):
                lines.append(("link", os.readlink(path)))
            elif os.path.isfile(path):
                files += 1
                with open(path, "rb") as f:
                    data = f.read()
                if not is_text(data):  # nothing here reads a picture: somebody looks at it, and `--fine` holds the print of what they saw
                    seen = hashlib.sha256(data).hexdigest()[:12]
                    if (rel, seen) not in [(file, ok) for file, ok, _ in fine]:
                        found += 1
                        print(f"{rel}: a picture to look at: {seen}")
                if beside := beside_the_picture(data):  # what looking doesn't show
                    found += 1
                    print(f"{rel}: more than a picture: {beside}")
                elif beside is None:
                    lines += enumerate(data.decode("utf-8", "replace").splitlines(), 1)
            for at, text in lines:
                for _, what, text_found in finds(rel, text, stops, fine):
                    found += 1
                    print(f"{rel}:{at}: {what}: {text_found[:80]}")
    print(f"{files} files read, {found} found")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
