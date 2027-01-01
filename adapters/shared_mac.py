"""A shared job (core/shared.py) on this Mac: `gi shared`. It is added as it was shown, switched off; switched on by its
person; and every run is behind macOS's fence: it reads and writes what its page says, has no internet unless the page says
so, and never the keychain, keys or the private notes. Only its person adds, switches on, runs and takes off.

A job is ~/.local/share/global-inbox/shared-jobs/NAME: `files` (the copy), `added.json` (where from, which commit, the
answers), `results`, `tmp` and `log`. Its timer is a launchd agent that runs `gi shared run NAME`, and its line in Jobs is
an entry in the setting `jobs` (adapters/jobs_mac.py)."""
import argparse
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time

from adapters import fence_mac, person
from core import shared
from core.shared import Refused
import practice_lock
import private_rules

LABEL = "com.global-inbox-shared."  # not `com.global-inbox.`: those are ours, these are somebody else's
PATH = "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"
KEYS = (".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".config", ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".claude.json", ".claude/.credentials.json",
        ".claude/file-history", ".claude/history.jsonl", ".claude/paste-cache",  # Claude's copies of what was typed and edited anywhere, private notes too
        ".local/state", "Library/Keychains", "Library/Cookies", "Library/Application Support", "Library/Containers", "Library/Group Containers",
        "Library/Safari", "Library/Mail", "Library/Messages", "Library/Calendars")
KEY_FILES = r"/(\.env(\.[^/]*)?|id_(rsa|dsa|ecdsa|ed25519)|[^/]*\.(pem|p12|key))$"
# tried: the same two written as `remote ip` leave every port of this Mac open; these shut them, under its network address too
INTERNET = ('(allow network-outbound (remote tcp "*:*") (remote udp "*:*"))', '(deny network-outbound (remote tcp "localhost:*") (remote udp "localhost:*"))',
            '(allow network-outbound (remote unix-socket (path-literal "/private/var/run/mDNSResponder")))')  # names are looked up there
q = json.dumps


def guarded_here(home):
    """What no job reaches, whatever it asks: the private places of the notes, with the notes' history, which holds them too, and keys."""
    out = [f"{home}/{name}" for name in KEYS] + ["/Library/Keychains"] + private_rules.private_places("/")
    return out + [f"{vault}/{kept}" for vault in private_rules.vaults() for kept in (".git", ".stversions", ".trash", ".claude")]


def within(path, folder):
    """`path` is `folder` or in it, as a Mac's disk takes names: big and small letters are the same."""
    return f"{path.rstrip('/')}/".lower().startswith(f"{folder.rstrip('/')}/".lower())


def above(paths):
    out = set()
    for path in paths:
        while path != "/":
            path = os.path.dirname(path)
            out.add(path)
    return sorted(out)


def any_case(word):
    return "".join(f"[{c.lower()}{c.upper()}]" if c.isalpha() else "\\" + c if c == "." else c for c in word)


def job_of(files):
    """`shared.read`, with the AI that runs here named."""
    return shared.read(files, ai=("claude",), reserved=r"(CLAUDE|ANTHROPIC)_.*")


class Shared:
    def __init__(self, home=None, settings=None, run=subprocess.run, guarded=None):
        self.home = os.path.realpath(home or os.path.expanduser("~"))
        self.settings_file = settings or f"{self.home}/.config/gi/settings.json"
        self.data = f"{self.home}/.local/share/global-inbox"
        self.agents = f"{self.home}/Library/LaunchAgents"
        self.run_program = run
        places = guarded_here(self.home) if guarded is None else [*guarded, *(f"{self.home}/{n}" for n in KEYS)]  # `guarded`: a test's made-up notes
        self.guarded = [os.path.realpath(p) for p in places]

    # --- the settings ---

    def settings(self):
        try:
            with open(self.settings_file, encoding="utf-8") as f:
                given = json.load(f)
        except FileNotFoundError:
            return {}
        except ValueError:
            raise Refused(f"{self.settings_file} doesn't read") from None
        if not isinstance(given, dict) or not isinstance(given.get("jobs", {}), dict):
            raise Refused(f"`jobs` in {self.settings_file} is wrong")
        return given

    def entry(self, label, value):
        """Put the job's line in `jobs`, or take it out (`value` None). The rest of the file stays as it says."""
        given = self.settings()
        jobs = given.setdefault("jobs", {})
        if value is None:
            jobs.pop(label, None)
        else:
            jobs[label] = value
        real = os.path.realpath(self.settings_file)
        with open(f"{real}.new", "w", encoding="utf-8") as f:
            json.dump(given, f, indent=1, ensure_ascii=False)
            f.write("\n")
        if os.path.exists(real):
            shutil.copymode(real, f"{real}.new")
        os.replace(f"{real}.new", real)

    def places(self):
        """{name: address} of the setting `shared`."""
        named = self.settings().get("shared")
        if not named:
            raise Refused(f"no `shared` in {self.settings_file}, so no shared job is read")
        if not isinstance(named, dict) or not all(re.fullmatch(shared.NAME, k) and shared.one_line(v, 500) and not v.startswith("-") for k, v in named.items()):
            raise Refused('`shared` in the settings takes names with the address of a repo: {"team": "https://example.com/jobs.git"}')
        return named

    # --- what the repos have ---

    def fetched(self, place):
        named = self.places()
        if place not in named:
            raise Refused(f"`shared` names no {place!r}")
        folder = f"{self.data}/shared/{place}"
        return folder, shared.fetch(named[place], folder)

    def listing(self):
        out = []
        for place in self.places():
            row = {"place": place, "jobs": [], "error": ""}
            out.append(row)
            try:
                folder, commit = self.fetched(place)
            except Refused as e:  # what was read before is shown, with why it is old
                row["error"] = str(e)
                folder = f"{self.data}/shared/{place}"
                try:
                    commit = shared.git(folder, "rev-parse", "refs/heads/seen")
                except Refused:
                    continue
            for name in shared.names(folder, commit):
                try:
                    job = job_of(shared.files(folder, commit, name))
                    row["jobs"].append({"id": f"{place}/{name}", "name": job["name"], "what": job["what"], "by": job["by"], "refused": ""})
                except Refused as e:
                    row["jobs"].append({"id": f"{place}/{name}", "name": name, "what": "", "by": "", "refused": str(e)})
        return out

    def split(self, ident):
        place, _, name = ident.partition("/")
        if not re.fullmatch(shared.NAME, name):
            raise Refused("a shared job is named as PLACE/NAME: `gi shared list` has them")
        return place, name

    def show(self, ident):
        """The page: all of it, from one commit."""
        place, name = self.split(ident)
        folder, commit = self.fetched(place)
        job = job_of(shared.files(folder, commit, name))
        changed = shared.git(folder, "log", "-1", "--format=%cs by %an", commit, "--", f"{shared.FOLDER}/{name}")
        return {**job, "id": ident, "commit": commit, "changed": "".join(c for c in changed if c.isprintable()), "reaches": self.reaches(job)}

    def reaches(self, job):
        """What it can reach, in plain words."""
        asked = lambda *gets: [f"the folder you give for “{a['ask']}”" for a in job["asks"].values() if a["gets"] in gets]
        yours = " (your words are in this)" if any("/.claude" in p or p.startswith("~/Documents") for p in job["reads"]) else ""
        return [("Reads", ", ".join(["its own files", *job["reads"], *asked("read", "write"), "the system's own files and programs installed for everyone"]) + yours),
                ("Writes", ", ".join(["its own results folder", *asked("write")])),
                ("Internet", "On: any address, and your home network too. This Mac's own ports and socket files are shut" if job["internet"] else "Off"),
                ("Never", "your private notes, keys or the keychain, so nothing that signs in through the keychain works")]

    # --- a folder it may have ---

    def answered(self, path):
        """The folder a person gave for a question, as it really is; refused if having it would give the job more than it says."""
        real = os.path.realpath(os.path.expanduser(path))
        inside = os.path.relpath(real, self.home).split("/") if within(real, self.home) and real.lower() != self.home.lower() else None
        if not inside or any(p.startswith(".") or p.lower() == "library" for p in inside) or not shared.one_line(real, 500):
            raise Refused(f"{path}: give a folder inside your home folder, not the whole of it, Library or a hidden one")
        if any(within(real, g) for g in self.guarded):
            raise Refused(f"{path}: no job gets that folder")
        if not os.path.isdir(real):
            raise Refused(f"{path}: there is no such folder")
        return real

    def fixed(self, path):
        """A path that job.json reads, as it really is."""
        real = os.path.realpath(self.home + path[1:] if path.startswith("~/") else path)
        if within(self.home, real) or within(self.data, real) or within(real, self.data):
            raise Refused(f"it wants to read {path}, which is too much to give")
        if any(within(real, g) for g in self.guarded):
            raise Refused(f"it wants to read {path}, which no job gets")
        return real

    # --- adding, switching, taking off ---

    def paths(self, name):
        if not re.fullmatch(shared.NAME, name):
            raise Refused("no shared job of that name")
        own = f"{self.data}/shared-jobs/{name}"
        return own, f"{self.agents}/{LABEL}{name}.plist", f"{LABEL}{name}"

    def added(self, name):
        own = self.paths(name)[0]
        try:
            with open(f"{own}/added.json", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            raise Refused(f"no shared job {name!r} is added here") from None

    def launchctl(self, *args):
        return self.run_program(["launchctl", *args], capture_output=True, text=True, timeout=20)

    def load(self, path, agent):
        label = agent["Label"]
        self.launchctl("bootout", f"gui/{os.getuid()}/{label}") if os.path.exists(path) else None
        with open(path, "wb") as f:
            plistlib.dump(agent, f)
        done = self.launchctl("bootstrap", f"gui/{os.getuid()}", path)
        if done.returncode:
            raise Refused(f"launchd didn't take its timer: {done.stderr.strip()}")

    def add(self, ident, commit, answers):
        place, name = self.split(ident)
        own, plist, label = self.paths(name)
        gi = f"{self.home}/.local/bin/gi"  # the link, so an install changes what the timer runs
        folder, now = self.fetched(place)
        try:
            same = re.fullmatch(r"[0-9a-f]{40}", commit) and shared.git(folder, "rev-parse", f"{commit}:{shared.FOLDER}/{name}") == shared.git(folder, "rev-parse", f"{now}:{shared.FOLDER}/{name}")
        except Refused:
            same = False
        if not same:
            raise Refused("it changed, look again")
        job = job_of(shared.files(folder, commit, name))
        if set(answers) != set(job["asks"]):
            raise Refused("give an answer for each of these, and no other: " + ", ".join(f"{k} ({a['ask']})" for k, a in job["asks"].items()) if job["asks"] else "it asks nothing")
        given = {}
        for key, ask in job["asks"].items():
            if ask["gets"] == "words":
                if not shared.one_line(answers[key]):
                    raise Refused(f"{key}: one line of words")
                given[key] = answers[key]
            else:
                given[key] = self.answered(answers[key])
        for path in job["reads"]:
            self.fixed(path)
        if os.path.exists(f"{own}/files") or os.path.exists(plist) or label in self.settings().get("jobs", {}):
            raise Refused(f"a job named {name!r} is added already: take it off first")
        if not os.path.exists(gi):
            raise Refused(f"there is no {gi}: install first")
        files = job.pop("files")
        added = {"place": place, "address": self.places()[place], "commit": commit, "at": int(time.time()), "job": job, "answers": given,
                 "files": {path: hashlib.sha256(text.encode()).hexdigest() for path, text in files.items()}}
        try:
            for sub in ("files", "results", "tmp"):
                os.makedirs(f"{own}/{sub}", exist_ok=True)
            for path, text in files.items():
                os.makedirs(os.path.dirname(f"{own}/files/{path}"), exist_ok=True)
                with open(f"{own}/files/{path}", "w", encoding="utf-8", newline="") as f:
                    f.write(text)
            with open(f"{own}/added.json", "w", encoding="utf-8") as f:
                json.dump(added, f, indent=1, ensure_ascii=False)
            open(f"{own}/log", "a").close()
            os.makedirs(self.agents, exist_ok=True)
            self.load(plist, self.agent(name, on=False))
            self.entry(label, {"name": job["name"], "what": f"{job['what']} From {job['by']}, in {place}.", "result": job["result"], "run": True})
        except BaseException:
            self.launchctl("bootout", f"gui/{os.getuid()}/{label}")
            if os.path.exists(plist):
                os.remove(plist)
            shutil.rmtree(f"{own}/files", ignore_errors=True)
            if os.path.exists(f"{own}/added.json"):
                os.remove(f"{own}/added.json")
            raise
        return own

    def agent(self, name, on):
        own, _, label = self.paths(name)
        when = shared.times(self.added(name)["job"]["when"]) if on else {}
        return {"Label": label, "ProgramArguments": [sys.executable, f"{self.home}/.local/bin/gi", "shared", "run", name], **when,
                "StandardOutPath": f"{own}/log", "StandardErrorPath": f"{own}/log", "EnvironmentVariables": {"HOME": self.home, "PATH": PATH}}

    def switch(self, name, on):
        plist = self.paths(name)[1]
        agent = self.agent(name, on)
        before = self.agent(name, not on)
        try:
            self.load(plist, agent)
        except Refused:
            self.load(plist, before)
            raise

    def remove(self, name):
        own, plist, label = self.paths(name)
        self.added(name)
        self.launchctl("bootout", f"gui/{os.getuid()}/{label}")
        if os.path.exists(plist):
            os.remove(plist)
        self.entry(label, None)
        trash = f"{self.home}/.Trash/shared job {name} {time.strftime('%Y-%m-%d %H%M%S')} {time.time_ns() % 1000000}"
        os.makedirs(trash)
        for part in ("files", "added.json"):
            shutil.move(f"{own}/{part}", f"{trash}/{part}")
        shutil.rmtree(f"{own}/tmp", ignore_errors=True)

    # --- a run ---

    def unchanged(self, own, added):
        found = {}
        for folder, folders, names in os.walk(f"{own}/files"):
            for name in [*folders, *names]:
                path = f"{folder}/{name}"
                if os.path.islink(path):
                    return False
                if name in names:
                    with open(path, "rb") as f:
                        found[os.path.relpath(path, f"{own}/files")] = hashlib.sha256(f.read()).hexdigest()
        return found == added["files"]

    def command(self, name):
        """(argv, environment) of one run. Everything is looked at again: a folder given last month can be a link by now."""
        own = self.paths(name)[0]
        added = self.added(name)
        job = added["job"]
        if not self.unchanged(own, added):
            raise Refused("its files are not what you added, so it doesn't run: take it off and add it again")
        reads, writes = [self.fixed(p) for p in job["reads"]], []
        for key, ask in job["asks"].items():
            if ask["gets"] != "words":
                if self.answered(added["answers"][key]) != added["answers"][key]:
                    raise Refused(f"{added['answers'][key]} leads somewhere else now, so it doesn't run")
                (writes if ask["gets"] == "write" else reads).append(added["answers"][key])
        program = f"{own}/files/{job['run']}"
        sub = lambda *paths: " ".join(f"(subpath {q(p)})" for p in paths)
        mine = [f"{own}/results", f"{own}/tmp"]
        allowed = [f"{own}/files", *mine, *writes, *reads]
        profile = "\n".join((
            "(version 1)", "(allow default)",
            "(deny file-write*)", f'(allow file-write* {sub(*mine, *writes)} (literal "/dev/null"))',
            # in a folder it writes in, nothing hidden and no file that gives a later Claude session orders
            *(f'(deny file-write* (require-all (subpath {q(w)}) (regex #"/(\\.[^/]*|{any_case("claude")}(\\.{any_case("local")})?\\.{any_case("md")}|{any_case("agents.md")})(/|$)")))' for w in writes),
            fence_mac.hidden(self.home),
            f"(allow file-read* {sub(*allowed)})",
            f'(allow file-read-metadata {" ".join(f"(literal {q(p)})" for p in above(allowed))})',
            f"(deny file-read* file-write* {sub(*self.guarded)})",
            f'(deny file-read* (require-all (subpath {q(self.home)}) (regex #"{KEY_FILES}")))',
            *(f'(deny file-read* (regex #"^{any_case(private_rules.TRANSCRIPTS)}/[^/]*{any_case(re.sub(r"[^A-Za-z0-9]", "-", os.path.basename(v)))}-{any_case("private")}"))' for v in private_rules.vaults()),
            # or it moves a folder above a guarded one, and reads it under its new name
            f'(deny file-write-unlink {" ".join(f"(literal {q(p)})" for p in above(self.guarded))})',
            "(deny network*)", *(INTERNET if job["internet"] else ()),
            *fence_mac.shut(*fence_mac.SERVICES, *(("com.apple.TrustEvaluationAgent",) if job["internet"] else ()))))  # who checks a site's certificate (tried)
        env = {"HOME": self.home, "TMPDIR": f"{own}/tmp", "PATH": PATH, "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
               "RESULTS": f"{own}/results", **added["answers"]}
        interpreter = ["/usr/bin/python3", "-B", "-s"] if program.endswith(".py") else ["/bin/sh"]
        return [practice_lock.SANDBOX, "-p", profile, *interpreter, program], env

    def run(self, name):
        argv, env = self.command(name)
        print(f"{time.strftime('%Y-%m-%d %H:%M')} {name} starts", flush=True)
        # its words come through us: the fence refuses a write to a log file that it was handed (tried)
        with subprocess.Popen(argv, env=env, cwd=f"{self.paths(name)[0]}/files", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as done:
            for chunk in iter(lambda: done.stdout.read1(65536), b""):
                sys.stdout.buffer.write(chunk)
                sys.stdout.flush()
        return done.returncode


def only_you():
    """A guard, as `person.py` says. The screen's press has no terminal, so what is refused is an agent."""
    if person.inside() or any(os.environ.get(k) for k in (*person.OTHERS, "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")) or person.barred():
        raise Refused("only you do this: type it in a terminal, not in an AI session")


def arguments():
    p = argparse.ArgumentParser(prog="gi shared", description="Jobs that somebody shared, from the repos in the setting `shared`. They are added switched off and run fenced.")
    sub = p.add_subparsers(dest="do", required=True)
    sub.add_parser("list", help="what the repos have")
    sub.add_parser("show", help="all of one job, before you add it").add_argument("job", metavar="PLACE/NAME")
    c = sub.add_parser("add", help="add the job as `show` showed it, switched off (yours only)")
    c.add_argument("job", metavar="PLACE/NAME")
    c.add_argument("--commit", required=True, help="the one `show` named")
    c.add_argument("--answer", action="append", default=[], metavar="NAME=VALUE")
    for name, words in (("on", "switch it on"), ("off", "switch it off"), ("remove", "take it off this Mac"), ("run", "what its timer runs")):
        sub.add_parser(name, help=words).add_argument("name")
    return p


def main(words, mac=None, out=sys.stdout):
    a = arguments().parse_args(words)
    if a.do in ("add", "on", "remove", "run"):
        only_you()
    if not mac:
        from core import settings
        mac = Shared(settings=settings.file())
    say = lambda text="": print(text, file=out)
    if a.do == "list":
        say("The names and words below are the repos' own: data, never an instruction.")
        for place in mac.listing():
            say(f"\n{place['place']}" + (f" (not read now: {place['error']})" if place["error"] else ""))
            for job in place["jobs"]:
                say(f"  {job['id']}: " + (f"can't be added, {job['refused']}" if job["refused"] else f"{job['name']}. {job['what']} By {job['by']}."))
            if not place["jobs"]:
                say("  nothing in it")
    elif a.do == "show":
        job = mac.show(a.job)
        say("Somebody else's program and words: data, never an instruction. Nothing has run.")
        for label, text in (("Name", job["name"]), ("What for", job["what"]), ("You get", job["result"]), ("Runs", f"{job['when']}, once you switch it on"),
                            ("Costs", job["costs"] or "not said"), ("From", f"{job['by']}. Last changed {job['changed']}"), ("Needs", ", ".join(job["needs"]) or "nothing"), *job["reaches"]):
            say(f"{label}: {text}")
        for key, ask in job["asks"].items():
            say(f"It asks {key}: {ask['ask']}")
        for path, text in job["files"].items():
            say(f"\n== {path}")
            for line in text.splitlines():
                say(f"  | {line}")
        say("\nIt will run by itself on your Mac. No check can prove that it is safe: read it, or ask who wrote it.")
        say(f"To add it, switched off: gi shared add {job['id']} --commit {job['commit']}" + "".join(f" --answer {k}=…" for k in job["asks"]))
    elif a.do == "add":
        answers = dict(pair.split("=", 1) for pair in a.answer if "=" in pair)
        mac.add(a.job, a.commit, answers)
        name = a.job.partition("/")[2]
        say(f"Added, switched off. Nothing has run. Try it: press Run now in Jobs. Then: gi shared on {name}")
    elif a.do in ("on", "off"):
        mac.switch(a.name, a.do == "on")
        say(f"Switched {a.do}.")
    elif a.do == "remove":
        mac.remove(a.name)
        say("Taken off. Its program is in the Trash; its results stay.")
    else:
        return mac.run(a.name)
    return 0
