"""What is private, and whether a call opens it. `refusal` is the guard's question before a call, `came_back` the
one after it. It is a guard, not a lock: a saved script gets round it, and file names aren't covered.

It judges what a call opens, not whether the word "private" is in it: a shell command is read word by word, with its folder changes,
variables, pipes and here-documents."""
import datetime
import functools
import glob
import json
import os
import re
import sys
import time

HOME = os.path.expanduser("~")
sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))  # before PYTHONPATH: another package named `core` blocked every call
from core import settings  # noqa: E402
try:
    import at_home
except ImportError:  # the copy others get; the owner's has bin/global-inbox beside it, and without this file it would guard nothing
    _tools = os.path.dirname(os.path.realpath(__file__))  # `at_home.py` there and refusing to import: a Mac without an owner
    if os.path.lexists(f"{_tools}/../bin/global-inbox") and not os.path.lexists(f"{_tools}/at_home.py"):
        raise ImportError("tools/at_home.py is missing, so which notes are private can't be told") from None
    at_home = None

# at home always guarded, whatever the settings say or don't
HOME_VAULT = f"{HOME}/{at_home.VAULT}" if at_home else settings.get("vault") or HOME
VAULT = HOME_VAULT  # the one a call is judged against right now (`over_vaults`)
OLDER = at_home.OLDER if at_home else "private"  # an earlier name of private/ that git's history may still have
TRANSCRIPTS = f"{HOME}/.claude/projects"
RECORD = os.path.expanduser(os.environ.get("GI_STATE") or "~/.local/state/gi")
STATE = os.environ.get("TASK_SESSION_STATE") or f"{HOME}/.local/state/task-session"
REHEARSAL = f"{HOME}/.local/state/global-inbox/rehearsal"  # the copy of today's data an install tries itself on (tools/rehearse.py)
WORDS = (f"{RECORD}/private.jsonl", f"{STATE}/said.jsonl", f"{STATE}/aside", REHEARSAL)  # what was said in private, the files it was in before the record had it, and a copy of it


# --- where the notes are

def none():
    """Is nothing private on this Mac? Never at home. Elsewhere it is so unless the settings ask for the guard, or can't be read."""
    return not at_home and settings.no_private() is True


def unsure():
    """Elsewhere, with settings that can't be read: whether anything is private, and where, can't be told."""
    return not at_home and settings.no_private() is None


@functools.lru_cache(None)
def vaults():
    """The folders guarded as the vault: today's, and the `vault` setting when it names another; of each also the folder really behind it
    (a link, or written with /System/Volumes/Data). A setting only ever adds: a wrong, missing or unreadable one takes nothing away.
    `/`, the home folder and what holds it are no vault."""
    if none():
        return ()
    homes = {f"{h}/".lower() for h in (HOME, os.path.realpath(HOME))}
    fits = lambda folder: not any(h.startswith(f"{folder}/".lower().replace("//", "/")) for h in homes)
    given = settings.get("vault")
    named = [HOME_VAULT] + ([given] if given and fits(given) else [])
    real = [really(v) for v in named]
    out = {}
    for folder in named + [r for r in real if fits(r)]:
        out.setdefault(folder.lower(), folder)
    return tuple(out.values())


def unprefixed(path):
    """A full path without what says the same folder again: `/System/Volumes/Data` in front, in any capitals, and doubled slashes there."""
    return re.sub(r"(?i)^/+(?:System/+Volumes/+Data(?=/|$)/*)?", "/", path)


def really(path):
    """The folder or file really meant: links followed, and `..` taken from where they lead."""
    try:
        return unprefixed(os.path.realpath(path))
    except ValueError:  # a NUL: no such file, and a guard that crashes lets through
        return path


def under_vault(folder):
    return any(f"{f}/".lower().startswith(f"{VAULT}/".lower()) for f in (unprefixed(folder), really(folder)))


def over_vaults(judge):
    """Ask once for each vault: what one of them refuses is refused."""
    @functools.wraps(judge)
    def over(*args):
        global VAULT
        found = None  # with nothing private there is no vault to ask for
        try:
            for VAULT in vaults():
                found = judge(*args)
                if found:
                    break
            return found
        finally:
            VAULT = HOME_VAULT
    return over


# --- which session counts as private

NOT_GUARDED, TURNED, UNTOLD = "its session wasn't guarded from its start", "its session was private by then", "it can't be told"


def why_private(sid, at, state=STATE):
    """Why this session counts as private at that time (in seconds), or None if it was ordinary: guarded from its start, with nothing from
    private/ come back by then. Whatever can't be told is a reason. What a session heard from another one is not."""
    if none():
        return None
    seconds = lambda stamp: datetime.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    try:
        with open(os.path.join(state, "sessions.json"), encoding="utf-8") as f:
            records = json.load(f)
        if not sid or not at:
            return UNTOLD
        if sid not in records:
            return NOT_GUARDED
        record = records[sid]
        if record.get("private") and at >= seconds(record["private_since"]):
            return TURNED
        if record.get("guard") is not True:
            return NOT_GUARDED
        started, off = seconds(record["started"]), os.path.join(state, "guard-off")  # its date: the last call that no guard looked at
        if os.path.lexists(off) and started <= os.stat(off).st_mtime:
            return NOT_GUARDED
        return None if at >= started else UNTOLD
    except Exception:
        return UNTOLD


# --- the one list of what is private

def is_private(path):
    """Is this full path a private place, or in one?"""
    path = unprefixed(path).lower()
    for vault in vaults():
        inside = path[len(vault) + 1:] if path.startswith(f"{vault}/".lower()) else ""
        if (re.match(r"(?:\.stversions/|\.trash/|\.claude/worktrees/[^/]+/)?private(?:/|$)", inside)
                or re.match(f"{re.escape(TRANSCRIPTS)}/[^/]*{re.escape(os.path.basename(vault))}-private".lower(), path)):
            return True
    return any(path == w.lower() or path.startswith(f"{w}/".lower()) for w in WORDS)


def private_places(near):
    """The private places there are; the ones outside the vault only if they exist and `near`, a full path, could hold them."""
    out = [f"{vault}/private" for vault in vaults()]
    out += [p for vault in vaults() for kept in (".stversions", ".trash", ".claude/worktrees/*") for p in glob.glob(f"{glob.escape(vault)}/{kept}/private")]
    if f"{TRANSCRIPTS}/".startswith(near.rstrip("/") + "/") or near.startswith(TRANSCRIPTS):
        try:
            out += [p for p in (f"{TRANSCRIPTS}/{n}" for n in os.listdir(TRANSCRIPTS)) if is_private(p)]
        except OSError:
            pass
    return out + [p for p in WORDS if os.path.exists(p)]


def holds(path):
    """Is there a private place somewhere under this full path?"""
    for folder in {unprefixed(path), really(path)}:
        under = folder.rstrip("/").lower() + "/"
        if any(p.lower().startswith(under) for p in private_places(folder)):
            return True
    return False


class Refused(Exception):
    """The call would open something private. Its words are for the session."""


def path_refused():
    return Refused(f"Refused: this opens private/ ({settings.owner(known=at_home and at_home.ME)}'s private notes), and this session may not. Do without it.\n"
                   "If the task can't be done without, say so to the front desk: it can have a session that may do it.")


def whole_refused(instead):
    return Refused(f"Refused: this takes in the whole vault, private/ included, and this session may not open that.\nInstead: {instead}.")


# --- reading a shell command

UNKNOWN = "\ue000"  # a part nobody can know before it runs
LIVE = str.maketrans("*?[{},", "\ue001\ue002\ue003\ue004\ue005\ue006")  # these, unquoted, mean something to the shell
PLAIN = str.maketrans("\ue001\ue002\ue003\ue004\ue005\ue006", "*?[{},")
GLOB = re.compile("[\ue001\ue002\ue003]")
REDIRECT = re.compile(r"&>>?|<<<|<<-?|<>|>>|>\||>&|<&|[<>]")


class Command:
    def __init__(self):
        self.words, self.redirects, self.document, self.sep = [], [], None, ";"


class Reader:
    """A shell script as a list of Commands and "(" / ")". A word is a list of parts: ("text", …), ("live", …) unquoted, ("var", name), ("run", list)."""

    def __init__(self, text):
        self.s, self.i = text, 0

    def script(self, close=None):
        s, out, cmd, word, want, waiting, depth = self.s, [], Command(), None, None, [], 0

        def end_word():
            nonlocal word, want
            if word is not None:
                if want:
                    cmd.redirects.append((want, word))
                else:
                    cmd.words.append(word)
                word = want = None

        def end_command(sep):
            nonlocal cmd
            end_word()
            if cmd.words or cmd.redirects or cmd.document:
                cmd.sep = sep
                out.append(cmd)
                cmd = Command()
            elif sep == ";" and out and isinstance(out[-1], Command) and out[-1].sep == "|":
                pass  # a pipe at the end of a line goes on in the next

        while self.i < len(s):
            c = s[self.i]
            if c == "\n":
                self.i += 1
                end_command(";")
                for owner, mark, quoted, tabs in waiting:
                    owner.document = self.document(mark, quoted, tabs)
                waiting = []
            elif c in " \t\r":
                self.i += 1
                end_word()
            elif c == "#" and word is None:
                while self.i < len(s) and s[self.i] != "\n":
                    self.i += 1
            elif c in "<>" and s[self.i + 1:self.i + 2] == "(":
                self.i += 2
                word = (word or []) + [("run", self.script(")"))]
            elif c in "<>" or s.startswith("&>", self.i):
                op = REDIRECT.match(s, self.i)[0]
                self.i += len(op)
                if word and all(k == "live" and t.isdigit() for k, t in word):
                    word = None  # 2>
                end_word()
                if op in ("<<", "<<-"):
                    m = re.compile(r"[ \t]*((?:'[^'\n]*'|\"[^\"\n]*\"|\\.|[^\s;&|<>()'\"\\])+)").match(s, self.i)
                    if not m:
                        raise ValueError("a here-document without a mark")
                    self.i = m.end()
                    waiting.append((cmd, re.sub(r"['\"\\]", "", m[1]), bool(re.search(r"['\"\\]", m[1])), op == "<<-"))
                    cmd.document = [("text", "")]
                else:
                    want = op
            elif c in ";&|":
                op = re.compile(r"&&|\|\||;;&?|;&|\|&|[;&|]").match(s, self.i)[0]
                self.i += len(op)
                end_command("|" if op in ("|", "|&") else op)
            elif c == "(":
                self.i += 1
                if word and word[-1][0] == "live" and word[-1][1].endswith("="):  # a list: a=(x y)
                    word.append(("run", self.script(")")))
                    continue
                end_command(";")
                out.append("(")
                depth += 1
            elif c == ")":
                self.i += 1
                end_command(";")
                if depth:
                    depth -= 1
                    out.append(")")
                elif close:
                    return out
            else:
                word = word or []
                self.piece(word)
        if close:
            raise ValueError("a bracket never closes")
        for owner, *_ in waiting:
            owner.document = None
        end_command(";")
        return out

    def piece(self, word):
        """The next bit of a word, outside quotes or a whole quoted stretch."""
        s, c = self.s, self.s[self.i]
        if c == "'":
            end = s.index("'", self.i + 1)
            word.append(("text", s[self.i + 1:end]))
            self.i = end + 1
        elif c == '"':
            self.i += 1
            word += self.quoted('"')
        elif c == "\\":
            if s[self.i + 1:self.i + 2] != "\n":
                word.append(("text", s[self.i + 1:self.i + 2]))
            self.i += 2
        elif c == "$" and s[self.i + 1:self.i + 2] == "'":
            m = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S).match(s, self.i)
            if not m:
                raise ValueError("a quote never closes")
            word.append(("text", re.sub(r"\\(.)", r"\1", m[1], flags=re.S)))
            self.i = m.end()
        elif c in "$`":
            word.append(self.dollar())
        else:
            m = re.compile(r"[^\s'\"\\$`;&|<>()]+").match(s, self.i)
            word.append(("live", m[0]))
            self.i = m.end()

    def quoted(self, close):
        """Up to `close` (None: the end), where only $, ` and \\ mean something."""
        s, out = self.s, []
        while True:
            m = re.compile(r'[^"\\$`]+' if close else r"[^\\$`]+").match(s, self.i)
            if m:
                out.append(("text", m[0]))
                self.i = m.end()
            if self.i >= len(s):
                if close:
                    raise ValueError("a quote never closes")
                return out
            c = s[self.i]
            if c == close:
                self.i += 1
                return out or [("text", "")]
            if c == "\\":
                after = s[self.i + 1:self.i + 2]
                out.append(("text", after if after in '"\\$`' else "" if after == "\n" else "\\" + after))
                self.i += 2
            else:
                out.append(self.dollar())

    def dollar(self):
        s = self.s
        if s[self.i] == "`":
            m = re.compile(r"`((?:[^`\\]|\\.)*)`", re.S).match(s, self.i)
            if not m:
                raise ValueError("a ` never closes")
            self.i = m.end()
            return "run", Reader(re.sub(r"\\([`\\$])", r"\1", m[1])).script()
        if s.startswith("$((", self.i):
            depth, self.i = 2, self.i + 3
            while depth and self.i < len(s):
                depth += {"(": 1, ")": -1}.get(s[self.i], 0)
                self.i += 1
            return "text", "0"
        if s.startswith("$(", self.i):
            self.i += 2
            return "run", self.script(")")
        if s.startswith("${", self.i):
            start, depth, self.i = self.i + 2, 1, self.i + 2
            while depth and self.i < len(s):
                depth += {"{": 1, "}": -1}.get(s[self.i], 0)
                self.i += 1
            return "var", s[start:self.i - 1]
        m = re.compile(r"\$(\w+|[@*#?$!-])").match(s, self.i)
        self.i += len(m[0]) if m else 1
        return ("var", m[1]) if m else ("text", "$")

    def document(self, mark, quoted, tabs):
        lines = []
        while self.i < len(self.s):
            end = self.s.find("\n", self.i)
            line = self.s[self.i:] if end < 0 else self.s[self.i:end]
            self.i = len(self.s) if end < 0 else end + 1
            if (line.lstrip("\t") if tabs else line) == mark:
                break
            lines.append(line)
        body = "\n".join(lines)
        return [("text", body)] if quoted else Reader(body).quoted(None)


def raw(cmd):
    """A command's words as typed, nothing looked up."""
    return ["".join(t if k in ("text", "live") else UNKNOWN for k, t in w) for w in cmd.words]


def braces(text):
    m = re.search("\ue004([^\ue004\ue005]*\ue006[^\ue004\ue005]*)\ue005", text)
    if not m:
        return [re.sub("[\ue004\ue005\ue006]", lambda c: c[0].translate(PLAIN), text)]
    return [x for part in m[1].split("\ue006") for x in braces(text[:m.start()] + part + text[m.end():])]


# --- what each program does with what it is given

KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "fi", "done", "esac"}
WRAPPERS = {"sudo", "env", "time", "nohup", "exec", "command", "builtin", "nice", "caffeinate", "noglob", "stdbuf", "npx", "xargs", "timeout", "gtimeout"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
CODE = re.compile(r"(?:python|node|perl|ruby|osascript|deno|bun|php)[\d.]*$")
# what they are given is words, or is for another machine or session: it opens nothing here
WORDS_ONLY = set("""
    echo printf : true false test [ [[ hc task-session gi job launch claude codex say kill sleep return exit alias unset set trap wait
    ask-video ssh ps pgrep pkill date which type man case todoist-ops.py
""".split()) | ({at_home.DESK} if at_home else set())
NAMES_ONLY = {"ls", "tree", "du", "stat", "file", "basename", "dirname", "realpath", "readlink", "mkdir", "touch", "open", "chmod", "rmdir"}
TEXT_ONLY = {"head", "tail", "sort", "uniq", "wc", "grep", "egrep", "fgrep", "sed", "awk", "cut", "tr", "tee", "cat", "nl", "column", "less"}  # after a `|` they open no file they are handed
GREPS = {"grep", "egrep", "fgrep", "ggrep", "rg", "ag", "ack", "ugrep", "zgrep"}
COPIES = {"cp", "mv", "rsync", "scp", "ditto", "tar", "zip", "7z"}
FOLDER_WORD = {"cat", "more", "bat", "cd", "pushd", "rm", "ln", "diff", "strings", "xxd", "hexdump", "vim", "nano", "code", "xattr", "find", "fd"} | NAMES_ONLY | TEXT_ONLY | GREPS | COPIES
GREP_TAKES = {"-e", "-f", "-A", "-B", "-C", "-m", "-g", "-t", "-T", "-r=", "-d", "-D", "-M", "-j", "--regexp", "--file", "--include", "--exclude", "--exclude-dir", "--glob",
              "--iglob", "--type", "--type-not", "--max-depth", "--max-count", "--after-context", "--before-context", "--context", "--sort", "--ignore", "--ignore-dir"}
EXCLUDES = {"--exclude", "--exclude-dir", "--ignore", "--ignore-dir", "-x"}


def leaves_out(value, name="private"):
    value = re.sub(r"^(?::\((?:[\w,]*,)?exclude[\w,]*\)|:[!^]|!)", "", value.translate(PLAIN)).replace(VAULT, "")
    return value.strip("*./^$\\|'\" ").lower() == name


def split(args, takes=()):
    """(options as (name, values), the rest), each argument being the list of what it may turn out to be."""
    options, plain, i = [], [], 0
    while i < len(args):
        a = args[i][0]
        if a == "--":
            plain += args[i + 1:]
            break
        if a.startswith("--") and "=" in a:
            options.append((a.split("=", 1)[0], [v.split("=", 1)[-1] for v in args[i]]))
        elif a.startswith("-") and len(a) > 1:
            name = a if a.startswith("--") or a in takes else "-" + a[-1]
            if name in takes and i + 1 < len(args):
                i += 1
                options.append((name, args[i]))
                if name != a:
                    options.append((a, []))
            else:
                options.append((a, []))
        else:
            plain.append(args[i])
        i += 1
    return options, plain


def short(options, letters):
    return any(re.fullmatch(rf"-\w*[{letters}]\w*", o) for o, _ in options)


class Judge:
    """Goes through a command the way the shell would and raises Refused at the first thing that opens something private."""

    def __init__(self, cwd, known=None, been=None, named=False):
        self.cwd, self.known, self.named = cwd, dict(known or {}), named
        self.been = been if been is not None else {cwd}  # every folder the command was in

    def fork(self):
        return Judge(self.cwd, self.known, self.been, self.named)

    def go(self, folder):
        self.cwd = folder
        self.been.add(folder)

    # words

    def values(self, word, handed=True):
        """What a word may turn out to be. Commands inside it are judged on the way."""
        out = [""]
        for kind, t in word:
            if kind == "text":
                more = [t]
            elif kind == "live":
                more = [t.translate(LIVE)]
            elif kind == "run":
                more = self.fork().run(t, handed=handed)
            elif t == "PWD":
                more = [self.cwd]
            else:
                more = self.known.get(t) or ([os.environ[t]] if t in os.environ else [UNKNOWN])
            out = [a + b for a in out for b in more][:200]
        return [v for o in out for v in braces(o)]

    def raw(self, value):
        """The full path as written, `..` and all."""
        return os.path.join(self.cwd, re.sub(r"^~(?=/|$)", HOME, value))

    def full(self, value):
        return unprefixed(os.path.normpath(self.raw(value)))

    def check(self, value, bare=False, deep=False, names=False):
        """Refuse if this word of a command is a path in a private place. `bare`: a lone `private` is a path here; `deep`: a folder is taken whole;
        `names`: the program shows names only, so a pattern that reaches in is all right."""
        if "\n" in value or not value:
            return
        value = re.sub(r"^(?:@|file://)", "", value)
        vault = re.escape(os.path.basename(VAULT))
        if UNKNOWN in value:
            if self.near() and re.search(rf"(?i)(?:{UNKNOWN}|{vault})/private(?:/|$)", value):
                raise path_refused()
            if not names and self.near() and re.match(rf"{UNKNOWN}/[^/]*{GLOB.pattern}[^/]*/", value):
                raise whole_refused("write the folder's name out, so it can be seen that it isn't the vault")
            return
        path = self.full(value)
        if is_private(path) or any(os.path.lexists(p) and is_private(really(p)) for p in (path, self.raw(value))):
            if re.search(r"\s", value) and not os.path.lexists(path) or value.lower() == "private" and not bare:
                return  # a sentence, or just the word
            raise path_refused()
        if GLOB.search(value) and not names and self.reaches(path, deep):
            raise whole_refused("name the folders, like areas/*/*.md, and take private/ out of a list of files (git: `-- . ':!private'`)")

    def reaches(self, pattern, deep):
        """Also through a link before the first pattern sign."""
        return any(self.matches(p, deep) for p in {pattern, really(pattern)})

    def matches(self, pattern, deep):
        import fnmatch
        parts = pattern.lower().split("/")
        for place in private_places(GLOB.split(pattern)[0]):
            for n, name in enumerate(place.lower().split("/")):
                if n == len(parts):
                    if deep:
                        return True
                    break
                if parts[n].translate(PLAIN) == "**":
                    return True
                part = parts[n].translate(PLAIN)
                try:
                    fits = fnmatch.fnmatchcase(name, part)
                except re.error:  # a bracket such as [z-a]: shells differ on where it ends (zsh: past a `/`), so only what is before it counts
                    if fnmatch.fnmatchcase(name, part.split("[")[0] + "*"):
                        return True
                    break
                if not fits:
                    break
            else:
                if len(parts) > place.count("/") + 1 or deep or os.path.isfile(place):
                    return True
        return False

    def near(self):
        """Was the command in the vault or a folder above it, or does it name it? Only then is a folder nobody can name taken for the vault."""
        return self.named or any(under_vault(b) or holds(b) for b in self.been)

    def holds(self, value):
        return UNKNOWN not in value and (holds(self.full(value)) or holds(self.raw(value)))

    def left_out(self, values):
        """`private` is left out of what is taken from these folders. Refuse if one holds a private place of another name."""
        for v in values:
            under = self.full(v).rstrip("/").lower() + "/"
            if UNKNOWN not in v and any(p.lower().startswith(under) and os.path.basename(p) != "private" for p in private_places(self.full(v))):
                raise Refused("Refused: this takes in a folder with private files that aren't called `private`, so leaving that name out isn't enough.\n"
                              "Instead: name the folders or files you need.")

    # commands

    def run(self, script, handed=False):
        """Judge a script. -> what it prints, if that is known; `handed`: what it prints becomes part of another command."""
        outer, printed, line = [], None, all(isinstance(c, Command) and c.sep == "|" for c in script[:-1])
        for n, cmd in enumerate(script):
            if cmd == "(":
                outer.append((self.cwd, dict(self.known)))
            elif cmd == ")":
                if outer:
                    self.cwd, self.known = outer.pop()
            else:
                after, k = [], n
                while k + 1 < len(script) and isinstance(script[k], Command) and script[k].sep == "|":
                    k += 1
                    if isinstance(script[k], Command):
                        after.append(raw(script[k]))
                piped = n > 0 and isinstance(script[n - 1], Command) and script[n - 1].sep == "|"
                printed = self.command(cmd, after, printed if piped else None, piped, handed)
        return printed if line and printed else [UNKNOWN]

    def command(self, cmd, after, before, piped, handed):
        """Judge one command. `before`: the file names the one before the pipe prints, if they are known. -> those this one prints, or None."""
        first = next((os.path.basename(w) for w in raw(cmd) if w not in KEYWORDS), "")
        shown = first in WORDS_ONLY and hands_no_names(after)  # what is put in its words is only printed or compared
        words = [self.values(w, not shown) for w in cmd.words]
        document = "".join(self.values([p])[0].translate(PLAIN) if p[0] == "run" else p[1] if p[0] == "text" else self.values([p])[0] for p in cmd.document or [])
        for op, word in cmd.redirects:
            for v in self.values(word):
                if op != "<<<":
                    self.check(v, bare=True)
        self.handed_by_xargs = None
        words = self.strip(words)
        if not words:
            return before if self.handed_by_xargs is not None else None
        program, args = os.path.basename(words[0][0].translate(PLAIN)), words[1:]
        if self.handed_by_xargs is not None:
            mark, names = self.handed_by_xargs, [n for n in before or [] if UNKNOWN not in n] or ["/dev/null"]
            args = [[v.replace(mark, n) for v in a for n in names] if mark in a[0] else a for a in args] if mark else args + [names]
        self.check(words[0][0])
        if program in ("cd", "pushd"):
            to = [a[0] for a in args if a[0] != "--" and not re.fullmatch(r"-\w+", a[0])]
            for v in to:
                self.check(v, bare=True)
            self.go(HOME if not to else VAULT if UNKNOWN in to[0] or to[0] == "-" else self.full(to[0]))
            return None
        if program == "pwd":
            return [self.cwd]
        if program == "mktemp":
            return ["/tmp/made-up"]
        if program == "read":
            self.known.update({a[0]: before or [UNKNOWN] for a in args if a[0].isidentifier()})
        elif program == "ls":
            self.other(program, args)
            return self.listed(args)
        elif program in ("echo", "printf"):
            return [v for a in args for v in a if v and not v.startswith("-")] or None
        elif program == "eval":
            self.run(Reader(" ".join(a[0].translate(PLAIN) for a in args)).script())
        elif program in SHELLS:
            self.shell(args, document)
        elif CODE.match(program):
            self.code(program, args, document)
            if self.includes_private(before) and re.search(r"\bopen\(|read_text|read_bytes|readFile", " ".join(v for a in args for v in a)):
                raise whole_refused("take private/ out of the list of files first")
        elif program == "git":
            return self.git(args, after, handed)
        elif program == "gh":
            self.gh(args)
        elif program in GREPS:
            self.grep(program, args, after, piped)
            counts = any(re.fullmatch(r"-\w*[cq]\w*|--count|--quiet", a[0]) for a in args)
            return None if counts or not piped or drops_private([[program, *(a[0] for a in args)]]) else before
        elif program in ("find", "gfind", "fd"):
            self.find(program, args, after, handed)
        elif program in COPIES:
            self.copy(program, args)
            if self.includes_private(before):  # tar -T -
                raise whole_refused("take private/ out of the list of files first")
        elif program in ("launch", "claude"):
            self.starts_private(program, args)
        elif program not in WORDS_ONLY:
            self.other(program, args)
            if program in TEXT_ONLY and program != "wc" and piped:
                return before
        return None

    def listed(self, args):
        """The names `ls` prints, as patterns."""
        options, plain = split(args)
        out = [] if plain else ["\ue001"]
        for v in (v for a in plain for v in a):
            out += [v] if GLOB.search(v) or short(options, "d") else [v, v.rstrip("/") + "/\ue001"] + (["\ue001"] if self.holds(v) else [])
        return out

    def includes_private(self, names):
        return any(UNKNOWN not in n and (is_private(self.full(n)) and not re.search(r"\s", n) or GLOB.search(n) and self.reaches(self.full(n), False)) for n in names or [])

    def starts_private(self, program, args):
        """An ordinary session may have a private one started, not read its answer."""
        said = [a[0] for a in args[:args.index(["--"])]] if ["--"] in args else [a[0] for a in args]
        if ("--private" in said if program == "launch" else "GI_PRIVATE" in self.known) and any(re.match(r"(?:-p|--print)(?:=|$)", a) for a in said):
            raise Refused("Refused: this starts a session that may open private/ and prints its answer here.\n"
                          "Instead: do without it, or ask the front desk for a session of its own that may.")

    def strip(self, words):
        """Take off what stands before the program: `do`, `X=1`, `sudo`, `timeout 5`."""
        while words:
            w = words[0][0]
            m = re.match(r"(\w+)\+?=", w)
            if m:
                self.known[m[1]] = [v.split("=", 1)[1] for v in words[0] if "=" in v]
                words = words[1:]
            elif w in ("for", "select"):
                if len(words) > 2 and words[2] == ["in"]:
                    self.known[words[1][0]] = [v for a in words[3:] for v in a][:200] or [""]
                return []
            elif w in ("export", "local", "declare", "readonly", "typeset"):
                for a in words[1:]:
                    self.strip([a] if "=" in a[0] else [])
                return []
            elif w == "function":
                words = words[2:]
            elif w == "uv" and words[1:2] == [["run"]]:
                words = words[2:]
            elif w in KEYWORDS:
                words = words[1:]
            elif os.path.basename(w) in WRAPPERS:
                words = words[1:]
                if w == "xargs":
                    flags = [a[0] for a in words]
                    n = next((n for n, f in enumerate(flags) if f.startswith("-I")), None)
                    self.handed_by_xargs = "" if n is None else flags[n][2:] or (flags[n + 1:] or ["{}"])[0]
                while words and words[0][0].startswith("-"):
                    words = words[2 if words[0][0] in ("-I", "-n", "-P", "-L", "-s", "-u", "-k", "-d", "-E", "-o") else 1:]
                if "timeout" in w:
                    words = words[1:]
            else:
                break
        return words

    def shell(self, args, document):
        for n, a in enumerate(args):
            if re.fullmatch(r"-\w*c", a[0]):
                for text in args[n + 1] if n + 1 < len(args) else []:
                    self.fork().run(Reader(text.translate(PLAIN)).script())
                return
        self.other("sh", args)
        if document and not [a for a in args if not a[0].startswith("-")]:
            self.fork().run(Reader(document).script())

    def other(self, program, args):
        skip = program in ("sed", "awk", "gawk", "jq", "gsed") and not any(a[0] in ("-e", "-f", "--from-file") for a in args)  # its first plain word is a script
        recursive = program == "diff" and any(re.fullmatch(r"-\w*r\w*|--recursive", a[0]) for a in args)
        for a in args:
            if skip and not a[0].startswith("-"):
                skip = False
                continue
            for v in a:
                v = v.split("=", 1)[1] if v.startswith("-") and "=" in v else v
                self.check(v, program in FOLDER_WORD, recursive, program in NAMES_ONLY)
                self.address(v)
                if recursive and self.holds(v):
                    raise whole_refused("compare the folders you need, or add `-x private`") if ["private"] not in args else path_refused()

    def address(self, value):
        """A web address of a note there, on GitHub."""
        name = vault_repo()
        if name and "github" in value and name in value and on_github(value):
            raise path_refused()

    def grep(self, program, args, after, piped):
        options, plain = split(args, GREP_TAKES)
        pattern_given = any(o in ("-e", "-f", "--regexp", "--file", "--files") for o, _ in options)
        for o, vs in options:
            if o in ("-f", "--file"):
                for v in vs:
                    self.check(v, True)
        places = [v for a in (plain if pattern_given else plain[1:]) for v in a]
        own = program in ("rg", "ag", "ack")  # these go down into folders by themselves
        deep = own or short(options, "rR") or any(o in ("--recursive", "--dereference-recursive") for o, _ in options)
        for v in places:
            self.check(v, True)
        out = any(leaves_out(v) for o, vs in options for v in vs if o in EXCLUDES or o in ("-g", "--glob", "--iglob") and v.startswith("!"))
        if not deep:
            return
        if out or drops_private(after):
            return self.left_out(places or ([] if own and piped else ["."]))
        if places and any(self.holds(v) or v.strip("/") == UNKNOWN and self.near() or GLOB.search(v) and self.reaches(self.full(v), True) for v in places) or (
                not places and not (own and piped) and holds(self.cwd)):
            raise whole_refused("add `-g '!private'`, or name the folders (areas resources)" if program == "rg" else
                                "add `--exclude-dir=private`, or name the folders (areas resources)")

    def find(self, program, args, after, handed):
        flat = [a[0].translate(PLAIN) for a in args]
        first = next((n for n, w in enumerate(flat) if w.startswith("-") or w in ("(", "!")), len(flat))
        roots = [v for a in args[:first] for v in a]
        run = next((n for n, w in enumerate(flat) if w in ("-exec", "-execdir", "-ok", "-x", "-X", "--exec")), None)
        if program == "fd":
            roots = [v for a in split(args[:run], {"-e", "-t", "-d", "-E", "--exclude", "--type", "--extension", "--max-depth"})[1][1:] for v in a]
        for v in roots:
            self.check(v, True, names=True)
        if not any(self.holds(v) for v in roots or ["."]):
            return
        opens = run is not None and os.path.basename((flat[run + 1:] or [""])[0]) not in NAMES_ONLY | WORDS_ONLY
        if not opens and not handed and hands_no_names(after):
            return
        for n, w in enumerate(flat):
            if w in ("-path", "-ipath", "-wholename", "-name", "-iname", "-regex", "-E", "--exclude") and n + 1 < len(flat):
                negated = flat[n - 1] in ("-not", "!") or "-prune" in flat[n:] or w in ("-E", "--exclude")
                if negated and leaves_out(flat[n + 1]):
                    return self.left_out(roots or ["."])
                if not negated and "path" in w and re.match(r"(?:\./)?(?!private\b)[\w.-]+/", flat[n + 1]):
                    return  # only in a folder that isn't it
        if "-maxdepth" in flat and self.full(roots[0] if roots else ".") == VAULT and flat[flat.index("-maxdepth") + 1:][:1] in (["0"], ["1"]) or drops_private(after):
            return
        raise whole_refused("add `-not -path './private/*'`, or start in the folders you need (find areas resources …)")

    def copy(self, program, args):
        options, plain = split(args, EXCLUDES | {"-C", "-e", "--directory", "--files-from"})
        flags = "".join(o for o, _ in options if not o.startswith("--"))
        base = self.fork()
        for o, vs in options:
            if o in ("-C", "--directory"):
                base.check(vs[0], True)
                base.cwd = base.full(vs[0])
            elif o not in EXCLUDES:
                for v in vs:
                    self.check(v, True)
        out = any(leaves_out(v) for o, vs in options for v in vs if o in EXCLUDES) or program == "zip" and any(leaves_out(v) for a in plain for v in a)
        if program == "tar":
            first = args[0][0] if args else ""
            deep = "c" in (first if not first.startswith("--") else "") + flags or any(o == "--create" for o, _ in options)
        else:
            deep = program in ("mv", "ditto", "7z") or any(f in flags for f in "rRa") or any(o in ("--recursive", "--archive") for o, _ in options)
        if out:
            return deep and base.left_out(v for a in (plain if program in ("tar", "zip", "7z") else plain[:-1]) for v in a)
        for n, a in enumerate(plain):
            for v in a:
                base.check(v, True, deep)
                if deep and base.holds(v) and not (n == len(plain) - 1 and n and program not in ("tar", "zip", "7z")):  # the last is where it goes
                    raise whole_refused("leave it out with rsync's or tar's `--exclude=private`, or copy the folders you need")

    # git and GitHub

    def git(self, args, after, handed):
        here = self.fork()
        while args and args[0][0].startswith("-"):
            if args[0][0] in ("-C", "--git-dir", "--work-tree") and len(args) > 1:
                here.check(args[1][0], True)
                seen = UNKNOWN not in args[1][0]
                real = really(here.raw(args[1][0]))  # git takes `..` from where a link leads
                here.go(VAULT if not seen else re.sub(r"/\.git$", "", real if under_vault(real) else here.full(args[1][0])))
            elif args[0][0].startswith(("--git-dir=", "--work-tree=")):
                here.go(re.sub(r"/\.git$", "", here.full(args[0][0].split("=", 1)[1])))
            args = args[2 if args[0][0] in ("-C", "-c", "--git-dir", "--work-tree") else 1:]
        if not args:
            return None
        sub, args = args[0][0], args[1:]
        inside = under_vault(here.cwd)
        if sub == "clone":
            name = vault_repo()
            if any(VAULT.lower() in (here.full(v).rstrip("/").lower(), really(here.full(v)).lower()) or name and re.search(rf"[/:]{re.escape(name)}(?:\.git)?/?$", v) for a in args for v in a):
                raise whole_refused("read what you need in the vault itself, without private/")
            return None
        if not inside:
            here.other("git", args)
            return [here.cwd] if sub == "rev-parse" and ["--show-toplevel"] in args else None
        if sub == "rev-parse":
            return [VAULT] if ["--show-toplevel"] in args else ["HEAD"] if args == [["HEAD"]] else None
        options, _ = split(args, {"-m", "-F", "-n", "-S", "-G", "--message", "--author", "--grep", "--format", "--pretty", "--since", "--until", "--source", "-s" if sub == "restore" else "-n"})
        cut = args.index(["--"]) if ["--"] in args else None
        taken = {id(vs) for _, vs in options}
        plain = [(v, cut is not None and n > cut) for n, a in enumerate(args) if a != ["--"] and id(a) not in taken for v in a if (cut is not None and n > cut) or not v.startswith("-")]
        if sub == "grep" and not any(o == "-e" for o, _ in options):
            plain = [p for p in plain if p[1]] if cut is not None and not [p for p in plain if not p[1]] else plain[1:]
        out, paths, revs, blobs = set(), [], [], []
        for v, sure in plain:
            if re.match(r":[!^(]", v):
                out |= {name for name in ("private", OLDER) if leaves_out(v, name)}
                continue
            m = re.match(r"([^:]*):(.+)$", v, re.S)
            note = here.full(m[2]) if m and m[2].startswith(".") else f"{VAULT}/{m[2]}" if m else here.full(v)
            if is_private(note) or f"{note}/".lower().startswith(f"{VAULT}/{OLDER}/".lower()):
                if re.search(r"\s", v) and not os.path.lexists(note):
                    continue
                raise path_refused()
            if m and not sure:
                blobs.append(v)  # REV:path, and it is another note
                continue
            if sure and re.search(r"[*?\[]", v):  # git's own pattern: it looks in every folder from there on
                paths.append(os.path.dirname(re.split(r"[*?\[]", note)[0] + "x"))
            elif GLOB.search(v) and here.reaches(note, True):
                paths.append(VAULT)
            elif sure or UNKNOWN not in v and os.path.lexists(note):
                paths.append(note)
            else:
                revs.append(v)
        for v in (v for o in args[:cut] if o[0].startswith("-L") for v in o if ":" in v):
            here.check(v.rpartition(":")[2], True)
        narrow = not any(holds(p) for p in paths) if paths else bool(blobs) and not revs
        flags = [o for o, _ in options]
        everything = f"add `-- . ':!private' ':!{OLDER}'`, or name the folders after `--`"
        if not narrow and not out and sub == "status" and any(re.match(r"-s$|--short|--porcelain", o) for o in flags):
            return [f"{VAULT}/\ue001\ue001"]  # there may be one of private/ among them
        if narrow or sub in ("commit", "status", "add"):
            return None
        if sub == "grep":
            if "private" not in out or revs and OLDER not in out:
                raise whole_refused(everything if revs else "add `-- . ':!private'`, or name the folders after `--`")
        elif sub in ("archive", "bundle", "fast-export", "format-patch") or sub == "worktree" and ["add"] in args or "--batch-all-objects" in flags:
            if len(out) < 2:
                raise whole_refused("take the folders you need")
        elif sub == "ls-files":
            if not out and (handed or not hands_no_names(after)) and not drops_private(after):
                raise whole_refused("add `-- . ':!private'`")
        elif sub in ("diff", "show", "log", "whatchanged", "stash", "reflog"):
            patch = any(re.fullmatch(r"-p|-u|--patch|-U\d*|--unified|-L.*|--cc|-c", o) for o in flags)
            brief = any(re.match(r"--(?:stat|name-|numstat|shortstat|summary|quiet|no-patch|dirstat|compact-summary)|-s$|-q$", o) for o in flags)
            searched = any(re.match(r"-[SG]", o) for o in flags)
            if sub == "stash" and ["show"] not in args:
                return None
            if any(o in ("--name-only", "--name-status") for o in flags) and not patch and not searched:
                listed = (handed or after) and touches_private(here.cwd, sub, args)
                return [f"{VAULT}/\ue001\ue001"] if listed else ["/dev/null"]
            if searched and len(out) < 2 or (patch or sub in ("diff", "show") and not brief) and touches_private(here.cwd, sub, args):
                raise whole_refused(everything)
        return None

    def gh(self, args):
        name, texts, n = vault_repo(), [], 0
        while n < len(args):
            a = args[n][0].translate(PLAIN)
            if a in ("-f", "-F", "--field", "--raw-field", "-b", "--body", "-t", "--title", "-m", "--message") and n + 1 < len(args):
                n += 1
                if not args[n][0].startswith("query="):
                    n += 1
                    continue
                a = args[n][0].translate(PLAIN)
            texts.append(a)
            n += 1
        said, sub = " ".join(texts), texts[:1]
        repos = re.findall(r"(?:repos/|-R |--repo[ =]|repo:|repo clone )\"?([\w.-]+/[\w.-]+)", said)
        ours = bool(name) and (re.search(rf"\b{re.escape(name)}\b", said) if repos or name in said else under_vault(self.cwd))
        if not ours:
            return
        if sub[0:1] in (["api"], ["browse"]) and (on_github(said) or sub == ["browse"] and any(is_private(self.full(t)) or t.startswith(OLDER) for t in texts[1:])):
            raise path_refused()
        if texts[:2] in (["search", "code"], ["repo", "clone"], ["pr", "diff"]) or sub == ["api"] and re.search(r"search/code|/commits/[^/\s?]+(?:$|\s)|/compare/|/git/blobs/|/(?:zip|tar)ball", said):
            raise whole_refused("look in the vault itself, without private/")

    # code given on the command line or in a here-document

    def code(self, program, args, document):
        n, texts = 0, []
        while n < len(args):
            if args[n][0] in ("-c", "-e", "-p", "--eval", "--print", "-pe", "-ne", "-lane", "-E") and n + 1 < len(args):
                texts += args[n + 1]
                args = args[:n] + args[n + 2:]
            else:
                n += 1
        script = [a for a in args if not a[0].startswith("-")]
        self.other(program, args)
        if document and not script:
            texts.append(document)
        for text in texts:
            self.look_at_code(text.translate(PLAIN))

    def look_at_code(self, code):
        """Paths written out in the code, `private` joined to a folder, and a walk over a folder that holds it."""
        strings = [(m.start(), next(g for g in m.groups() if g is not None)) for m in STRING.finditer(code)]
        made_up = re.search(r"mkdtemp|mktemp|tempfile|TemporaryDirectory", code)
        for at, text in strings:
            if text.startswith(("/", "~")) and len(text) < 1000:
                self.check(text)
            for word in re.findall(r"(?i)(?:\.{1,2}/)*private/[^\s'\"]+", text) if len(text) < 1000 else []:
                if os.path.lexists(self.full(word)):  # os.system("cat …"), ["cat", "…"]
                    self.check(word)
        vault = re.escape(os.path.basename(VAULT))
        if re.search(rf"(?i){vault}[\"'`]\s*\)?\s*[/,+]\s*f?[\"'`]/?private\b", code):  # 'notes' / 'private', join(…, 'notes', 'private')
            raise path_refused()
        for _, text in strings:
            if not made_up and not re.search(r"[\s()]", text) and re.search(rf"(?i)(?:^|/){vault}/private(?:/|$)", text):  # home + '/Documents/notes/private/…'
                raise path_refused()
        for command, folder in commands_in(code):
            if re.match(r"git\b", command) and UNKNOWN in command:
                continue  # what it takes can't be seen here, and most of these name a folder in a variable
            there = self.fork()
            if folder is not None:
                there.go(self.full(folder))
            try:
                there.run(Reader(command).script())
            except (ValueError, IndexError):
                pass  # not a command after all
        if not made_up and any(re.search(rf"(?i)(?:^|/){vault}/?$", t) for _, t in strings) and (JOINED.search(code) or re.search(r"(?i)joinpath\(\s*[\"']private\b", code)):
            raise path_refused()  # V = home/'notes', and further on V/'private'
        for m in JOINED.finditer(code):
            base = next((g for g in m.groups() if g is not None), "")
            folder = self.base(code, base)
            if folder is None and not made_up and self.near() or folder and is_private(self.full(f"{folder}/private")):
                raise path_refused()
        # Path(""), Path(".") or Path() joined to private: the folder the call is in
        if not made_up and re.search(EMPTY, code) and self.near() and (JOINED.search(code) or re.search(r"(?i)joinpath\(\s*[\"']private\b", code)
                                                                   or re.search(EMPTY + r"(?:,|\)\s*/)\s*f?[\"'](?i:private)\b", code)):
            raise path_refused()
        for m in OPENED.finditer(code):
            if name := m[1] or m[2]:  # an empty name: nothing to look at, and the guard crashed on it
                self.check(name, bare=True)
        if WALKED.search(code) and not any(leaves_out(t) for _, t in strings):
            here = re.search(EMPTY + r"\)|\bcwd\(\)(?!\s*[,/+])|\bgetcwd\(\)(?!\s*[,/+])", code) and re.search(r"walk\(|rglob\(|\*\*|recursive: *true", code)
            named = not made_up and any(re.search(rf"(?i)(?:^|/){vault}/?$", t) and not t.startswith(("/", "~")) for _, t in strings)
            if here and holds(self.cwd) or named:
                raise whole_refused("skip `private` in the code, or walk only the folders you need")
            for _, text in strings:
                path = self.full(text) if "\n" not in text and len(text) < 1000 and text else ""
                if path and (text in (".", "./", "..") or text.startswith(("/", "~", "../"))) and self.holds(text) and path != "/" or f"{HOME}/{text}".rstrip("/") == VAULT:
                    raise whole_refused("skip `private` in the code, or walk only the folders you need")
                if path and re.search(r"[*?]", text) and re.search(r"\bglob", code) and "**" in text and ".rglob" not in code and any(
                        self.reaches(p, False) for p in (self.full(text.translate(LIVE)), self.raw(text.translate(LIVE)))):
                    raise whole_refused("start the pattern with a folder (areas/**/*.md)")

    def base(self, code, name):
        """The folder a name in the code stands for: a path, or None if it can't be seen."""
        name = name.strip()
        if name[:1] in "'\"" and name:
            return name.strip("'\"")
        m = re.search(rf"(?m)(?:^|[\s;,(])(?:const |let |var )?{re.escape(name)}\s*=\s*(.+)", code) if name else None
        text = [next(g for g in s.groups() if g is not None) for s in STRING.finditer(m[1])] if m else []
        if m and re.search(r"environ|process\.env", m[1]):
            return os.environ.get(text[0]) if text else None
        return text[-1] if text and "argv" not in m[1] else None


STRING = re.compile(r"\"\"\"(.*?)\"\"\"|'''(.*?)'''|\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'|`([^`]*)`", re.S)
# join(X, 'private'…), X / 'private'…, X + '/private…', f"{X}/private…", `${X}/private…`
JOINED = re.compile(r"""(?i)join\(\s*([^,()]*(?:\([^()]*\))?)\s*,\s*f?["']private["'/]|([\w.]+)\)?\s*/\s*f?["']private["'/]|([\w.]+)\s*\+\s*f?["']/?private["'/]|\{([\w.]+)\}/private["'/`]""")
OPENED = re.compile(r"""(?:\bopen|Path|readFile(?:Sync)?|readdir(?:Sync)?|glob|listdir|walk|scandir|read_text|loadtxt|File\.read)\(\s*f?(?:"([^"\n]*)"|'([^'\n]*)')""")
EMPTY = r"""\bPath\(\s*(?:(?:""|''|"\."|'\.')\s*)?"""  # the start of a Path that names no folder
WALKED = re.compile(r"\bos\.walk\(|\brglob\(|\bglob\(|\biglob\(|\bwalk\(|recursive: *true")


RUNS = re.compile(r"\b(?:run|Popen|call|check_output|check_call|getoutput|getstatusoutput|system|popen|exec|execSync|execFileSync|execFile|spawn|spawnSync)\(\s*(?=f?[\"'`\[])")


def commands_in(code):
    """The shell commands that code starts, as far as they are written out: system("…"), run(["…", …]), spawnSync("…", ["…"]), each with the
    folder it starts in: None for the session's own, "/" for one that can't be seen."""
    import shlex
    calls = list(RUNS.finditer(code))
    moved = "/" if "chdir(" in code else None
    for m, after in zip(calls, [c.start() for c in calls[1:]] + [len(code)]):
        rest = code[m.end():min(after, m.end() + 2000)]
        in_folder = re.search(r"\bcwd\s*[=:]\s*(?:[\"'`]([^\"'`{}$]+)[\"'`]\s*[,)}])?", rest)
        folder = (in_folder[1] or "/") if in_folder else moved
        plain = re.match(r"f?(?:\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'|`([^`]*)`)", rest)
        first = next((g for g in plain.groups() if g is not None), "") if plain else ""
        listed = re.match(r"\s*,?\s*\[([^\]]*)\]", rest[plain.end() if plain else 0:])
        if listed:
            items = [next((g for g in i.groups() if g is not None), None) for i in re.finditer(STRING.pattern + r"|[^\s,\"'`][^,]*", listed[1], re.S)]
            words = ([first] if first else []) + [UNKNOWN if i is None else i for i in items]
            yield " ".join(UNKNOWN if UNKNOWN in w else shlex.quote(w) for w in words), folder
        elif first:
            yield re.sub(r"\$?\{[^{}]*\}", UNKNOWN, first), folder


def drops_private(after):
    """Does a later part of the pipe throw the private lines away?"""
    return any(w and os.path.basename(w[0]) in GREPS and any(re.fullmatch(r"-\w*v\w*|--invert-match", a) for a in w) and any(
        re.search(r"(?i)\bprivate\b", a) for a in w[1:]) for w in after)


def hands_no_names(after):
    """Do the later parts of a pipe only show the file names they are given, and open none of them?"""
    for w in after:
        w = w[1:] if w[:1] == ["sudo"] else w
        name = os.path.basename(w[0]) if w else "?"
        if name == "xargs":
            rest = [a for a in w[1:] if not a.startswith("-") and not a.isdigit() and a != "{}"]
            if not rest or os.path.basename(rest[0]) not in NAMES_ONLY | WORDS_ONLY:
                return False
        elif name not in TEXT_ONLY | WORDS_ONLY | NAMES_ONLY:
            return False
    return True


def vault_repo():
    """The vault's name on GitHub, or None."""
    try:
        with open(f"{VAULT}/.git/config") as f:
            m = re.search(r"(?m)^\s*url\s*=\s*\S*?([^/:\s]+?)(?:\.git)?/?$", f.read())
        return m and m[1]
    except OSError:
        return None


def on_github(text):
    return re.search(rf"(?i)(?:contents|blob|raw|tree|blame|commits|edit|HEAD|main)[/:](?:[^/\s]+/)?(?:private|{OLDER})(?:[/\"?\s]|$)", re.sub("(?i)%2f", "/", text))


def touches_private(cwd, sub, args):
    """Would this `git diff`, `show` or `log` print a change in private/? Asks git for the names; what can't be asked counts as yes."""
    import select
    import signal
    import subprocess
    keep, n = [], 0
    while n < len(args) and args[n] != ["--"]:
        a = args[n][0]
        if len(args[n]) > 1 or UNKNOWN in a or GLOB.search(a):
            return True
        if not a.startswith("-") or re.match(r"-\d+$|-n\d*$|--(?:cached|staged|max-count|skip|all|branches|tags|remotes|since|until|after|before|author|grep|merges|no-merges|"
                                             r"first-parent|reverse|root|not|merge-base)\b|-m$|-[SG]", a):
            keep.append(a.translate(PLAIN))
            if a in ("-n", "-S", "-G", "--max-count", "--skip", "--since", "--until", "--after", "--before", "--author", "--grep") and n + 1 < len(args):
                n += 1
                keep.append(args[n][0].translate(PLAIN))
        n += 1
    keep += [v.translate(PLAIN) for a in args[n:] for v in a]
    if any(UNKNOWN in k for k in keep):
        return True
    at = 1 if sub == "stash" else 0  # `stash show`
    asked = ["git", "-C", cwd, "-c", "core.quotepath=off", sub, *keep[:at], "--name-only", *([] if sub == "diff" else ["--format="]), *keep[at:]]
    until, text = time.monotonic() + 3, b""
    p = subprocess.Popen(asked, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
                         env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_PAGER": "cat"})
    try:
        while True:
            if not select.select([p.stdout], [], [], max(0, until - time.monotonic()))[0]:
                return True  # 3 seconds are over
            more = os.read(p.stdout.fileno(), 1 << 16)
            text = (text + more).lower()
            if re.search(rb'(?m)^"?(?:private|' + OLDER.encode() + rb")/", text):
                return True
            if not more:
                return p.wait(max(0.1, until - time.monotonic())) != 0
            text = text[text.rfind(b"\n") + 1:]
    except subprocess.TimeoutExpired:
        return True
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)  # and what it started
        except (ProcessLookupError, PermissionError):
            pass
        p.stdout.close()
        p.wait()


# --- the two questions

PATH_KEYS = {"file_path": 1, "notebook_path": 1, "path": 1}
SHELL_TOOLS = {"Bash", "Monitor", "PowerShell"}
PROSE_TOOLS = {"Agent", "Task", "AskUserQuestion", "SendMessage", "Skill", "ToolSearch", "WebSearch", "ExitPlanMode", "EnterPlanMode", "TodoWrite", "TaskCreate", "TaskUpdate",
               "CronCreate", "PushNotification", "SendToProject", "Workflow"}
OWN_TOOLS = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit"}
PATH_WORD = re.compile(r"(?i)path|file|folder|dir|uri|url|root|source|src|note$|notes$")


def as_grep_takes(given):
    """Grep's `glob` as the patterns it hands on: split at spaces, and at commas in a word without a pair of braces."""
    if re.search(r"[^\S ]|\ufeff", given):  # not split there by everyone
        raise Refused("Refused: this `glob` has a tab, a new line or another odd space in it, so what it takes in can't be told.\nInstead: ordinary spaces.")
    return [p for word in given.split() for p in ([word] if "{" in word and "}" in word else word.split(","))]


def reached(judge, where, part):
    """Where the search for one pattern starts: that folder, what it may really be, and the rest of the pattern."""
    part = os.path.expanduser(part)
    fixed = re.split(r"[*?\[{\\!]", part)[0]
    if "/" not in part:  # it fits at any depth
        fixed = ""
    elif fixed != part:
        fixed = fixed[:fixed.rfind("/") + 1]
    base = judge.raw(os.path.join(where, fixed))
    return base, {judge.full(base), really(base)}, part[len(fixed):]


def goes_up(rest):
    return re.search(r"(^|[/{,])\.\.([/},]|$)", rest)


def stays_out(judge, where, given, cwd):
    """Does this `glob` keep an ordinary Grep out of private/, in a folder that holds it? Either every pattern that takes files in starts
    with a folder that has no private/ under it, or there is none and private/ is left out. ripgrep takes a pattern with a `/` in it from the
    folder it runs in, which may be any above `where`, and minds capitals."""
    parts, folder = as_grep_takes(given), judge.full(where)
    wanted = [p for p in parts if not p.startswith("!")]
    if not wanted:
        at_root = folder == os.path.normpath(cwd) and folder.lower() in {v.lower() for v in vaults()}
        if not any(re.fullmatch(r"!(\*\*/)?private/?|!\*\*/private/\*\*?", p) or at_root and re.fullmatch(r"!/?private(/\*{0,2})?", p) for p in parts):
            return False
        judge.left_out([where])
        return True
    above = [where, folder]
    while folder != os.path.dirname(folder):
        folder = os.path.dirname(folder)
        above.append(folder)
    for part in wanted:
        if not re.match(r"(?!private\b)\w[\w.-]*/", part):
            return False
        for start in above:
            base, seen, rest = reached(judge, start, part)
            if any(map(is_private, seen)) or judge.holds(base) or goes_up(rest):
                return False
    return True


def names_refused(judge, tool, given):
    """For a run that only reads and runs unwatched (`launch`: answer, room): no file names from a folder that holds private/, and
    nothing of the vault's hidden folders: git's index lists every name, and others keep old copies."""
    where = given.get("path") or given.get("file_path") or "."
    pattern = (given.get("pattern") if tool == "Glob" else given.get("glob")) or "" if tool != "Read" else ""
    parts = [pattern] if tool == "Glob" else as_grep_takes(pattern)
    for part in parts or [""]:
        base, seen, rest = reached(judge, where, part)
        if any(p.lower().startswith(f"{VAULT}/.".lower()) or under_vault(p) and re.search(r"(?i)/\.git(/|$)", p) for p in seen):
            raise Refused("Refused: the vault's hidden folders name private files too. Do without them.")
        if any(map(is_private, seen)):
            raise path_refused()
        if tool != "Read" and (judge.holds(base) or goes_up(rest)):
            raise whole_refused("name a folder like areas, as `path` or at the start of the pattern")


@over_vaults
def refusal(tool, given, cwd):
    """Why this call is refused, or None."""
    judge = Judge(cwd)
    given = {k: v.strip() if k in PATH_KEYS and isinstance(v, str) else v for k, v in given.items()}  # as Claude's tools take a path
    try:
        if "GI_READS_ONLY" in os.environ and tool in ("Read", "Grep", "Glob"):
            names_refused(judge, tool, given)
        if tool in SHELL_TOOLS:
            command_refused(judge, given.get("command") or "")
        elif tool in OWN_TOOLS:
            for key in PATH_KEYS:
                judge.check(given.get(key) or "", True)
        elif tool in ("Grep", "Glob"):
            where, pattern = given.get("path") or ".", (given.get("pattern") if tool == "Glob" else given.get("glob")) or ""
            judge.check(where, True)
            raw = judge.raw(where)  # before the folder changes under it
            judge.go(judge.full(where))
            if not pattern.startswith("!"):
                judge.check(pattern.translate(LIVE), names=True)
            if tool == "Grep" and (holds(judge.cwd) or judge.holds(raw)) and not stays_out(judge, raw, pattern, cwd):
                raise whole_refused("set `path` to a folder like areas, or `glob` to `!private`")
        elif tool == "WebFetch":
            judge.address(given.get("url") or "")
        elif tool not in PROSE_TOOLS:
            connector(judge, tool, given)
    except Refused as why:
        return str(why)
    return None


def command_refused(judge, command):
    judge.named = os.path.basename(VAULT).lower() in command.lower()
    try:
        script = Reader(command).script()
    except (ValueError, IndexError, RecursionError):
        script = None
    try:
        if script is not None:
            return judge.run(script)
    except RecursionError:
        pass
    # it can't be read as a script, so only a path written out counts
    if any(is_private(judge.full(w)) for w in re.findall(r"(?i)[^\s'\"`;|&()<>=]*private/[^\s'\"`;|&()<>]+", command)):
        raise path_refused()


def connector(judge, tool, given, key=""):
    """A connector's tool: a value that is a path, whole, or a command. Its relative paths are taken from the vault, which it may be rooted at."""
    if isinstance(given, dict):
        for k, v in given.items():
            connector(judge, tool, v, k)
    elif isinstance(given, list):
        for v in given:
            connector(judge, tool, v, key)
    elif isinstance(given, str) and given and "\n" not in given:
        if key in ("command", "cmd"):
            command_refused(judge, given)
        elif PATH_WORD.search(key) or given.startswith(("/", "~/", "file://")):
            Judge(VAULT).check(given, True)
            judge.address(given)
            if re.search(r"(?i)search|grep|copy|tree_read", tool) and given.startswith(("/", "~")) and holds(judge.full(given)):
                raise whole_refused("give it a folder like areas")


PLACED = r"(?:private/[^:]*?|private\.jsonl|said\.jsonl|aside/[^:]*?|global-inbox/rehearsal/[^:]*?)"  # what a line from a private place has in its file's name: private/, or one of WORDS
NAMED = re.compile(rf"(?i)(?:==> )?([^:]*?{PLACED})(?::\d+[:-]|-\d+-| <==$)")  # where a line is from: grep -n, head, tail
NAMED_BY_GREP = re.compile(rf"(?i)([^:]*?{PLACED}):")
CHANGED = re.compile(rf"(?im)^(?:diff --git |--- |\+\+\+ )\"?[ab]/(?:private|{OLDER})/")


@over_vaults
def came_back(tool, given, result, cwd):
    """Did words from a private place come back? Only where the result says where its words are from: a name alone, or a text that mentions
    a path, doesn't count."""
    if tool in PROSE_TOOLS:
        return False
    if tool in OWN_TOOLS:
        return any(isinstance(given.get(k), str) and is_private(os.path.realpath(given[k])) for k in PATH_KEYS)
    been, command = {cwd}, ""
    if tool in SHELL_TOOLS:
        command = given.get("command") or ""
        judge = Judge(cwd)
        try:
            command_refused(judge, command)
        except Refused:
            judge.been.add(VAULT)
        been = judge.been
    elif tool not in ("Grep", "Glob"):
        been = {cwd, VAULT}
    in_vault = any(under_vault(b) for b in been)
    by_grep = tool == "Grep" or re.search(r"\b(?:grep|rg|ag|ack)\b", command)
    for text in strings(result):
        text = text[:2_000_000]  # a session is shown far less than this
        lines = [line[:600] for line in text.split("\n") if any(w in line[:600].lower() for w in ("private/", "private.jsonl", "said.jsonl", "aside/", "global-inbox/rehearsal/"))]  # a path isn't longer, and a long line would take forever
        names = [m[1] for line in lines for m in (NAMED.match(line), by_grep and NAMED_BY_GREP.match(line)) if m]
        if any(is_private(os.path.normpath(os.path.join(b, n))) for n in names for b in been) or in_vault and CHANGED.search(text):
            return True
    return False


def sessions_to_write(path):
    """The list of sessions, for whoever writes it again and holds its lock. A damaged one is put aside, never written over: only it says
    what was private. Every session without a record counts as private."""
    try:
        with open(path) as f:
            records = json.load(f)
        if not isinstance(records, dict) or not all(isinstance(r, dict) for r in records.values()):
            raise ValueError("not a list of sessions")
        return records
    except FileNotFoundError:
        return {}
    except ValueError:
        os.replace(path, f"{path}.broken-{int(time.time())}")
        return {}


def turn_private(sid):
    """Note in the session's record that it is private from now on. False if it was already. `guard` stays as it was: it says whether the
    session was ordinary until then."""
    import fcntl
    os.makedirs(STATE, exist_ok=True)
    path = f"{STATE}/sessions.json"
    with open(f"{STATE}/sessions.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        records = sessions_to_write(path)
        if records.get(sid, {}).get("private"):
            return False
        records[sid] = {**records.get(sid, {}), "private": True, "private_since": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        spare = f"{path}.{os.getpid()}.tmp"
        with open(spare, "w") as f:
            json.dump(records, f, indent=1, sort_keys=True)
        os.replace(spare, path)
    return True


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for v in value.values() if isinstance(value, dict) else value:
            yield from strings(v)


# --- words that name a private note: a card, an answer or a reason with a path in it is private itself

MACS_OWN = re.compile(r"(?<![\w.~}])/private/(?=(?:tmp|var|etc)\b)")
PRIVATE_PATH = re.compile(r"""(?i)(?<!\w)private/[^\s`"'),.;:*]""")
GIT_STATUS = re.compile(r'(?m)^ ?[ MADRCUT?!]{1,2} +"?(?:\.\./)*private/.*$')  # a file's name and no more; every session is given this list at its start


def names_private(value):
    """Is a path under private/ anywhere in this?"""
    return not none() and any(PRIVATE_PATH.search(GIT_STATUS.sub("", MACS_OWN.sub("/", s))) for s in strings(value))
