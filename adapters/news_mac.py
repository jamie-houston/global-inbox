"""Is there a new Overview, or other news? One launchd timer, `com.global-inbox.news`, starts this file on a Mac without a server. It fetches `main`
once and then asks each look that is on: `version`, and one for each file that the setting `news` names, which runs every ten minutes. What such a
look saw goes to `task-session news-look`, which asks on a card and starts a session on a yes. A look changes no file in the folder and installs nothing; a person's press does, by
`adapters/update_mac.py`. `install.sh` adds and removes the timer,
the job's buttons and the line on Overview come from here, and what was seen is in one state file beside `made.json`.

A look is paused and timed by itself; the timer runs as often as the most frequent look that is on, and with none on there is no timer.
What the repo says is text from outside: cut in length, control characters dropped, no link opened."""
import contextlib
import datetime
import fcntl
import json
import os
import plistlib
import shlex
import signal
import subprocess
import sys
import time
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if ROOT not in sys.path:  # launchd starts this file by itself
    sys.path.insert(0, ROOT)

from core import computer, share_list  # noqa: E402

LABEL = "com.global-inbox.news"
ONE = "mac-news-"  # before a look's name: its row in Jobs
ID = ONE + "version"
TEN = "ten"  # how often the timer runs with a look for news on
EVERY = {"hour": 3600, "day": 86400, "week": 7 * 86400}  # the most frequent first
AT = {"hour": {"Minute": 0}, "day": {"Hour": 9, "Minute": 0}, "week": {"Weekday": 1, "Hour": 9, "Minute": 0}}
CRON = {"hour": "0 * * * *", "day": "0 9 * * *", "week": "0 9 * * 1"}
PUT_OFF = {"off-hour": 3600, "off-day": 86400, "off-next": None}  # None: until there is something newer
SILENT = 7 * 86400  # not reached for this long: the job says it failed. Once a week: after two misses
AGAIN = (60, 300)  # seconds until the timer tries again what it couldn't reach: a Mac that just woke has no network yet
FETCH, UNSURE = 30, 5  # seconds git and launchctl may take
NOTES, TITLE, LINES, LINE = 10, 120, 6, 300  # how much of the release notes is shown


def made():
    return os.path.expanduser("~/.local/share/overview")


def state_file():
    return f"{made()}/news.json"


def plist_file():
    return os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")


def ours():
    """Did `install.sh` give this Mac the timer?"""
    try:
        with open(f"{made()}/made.json", "rb") as f:
            return bool(json.load(f).get("timer"))
    except (OSError, ValueError, AttributeError):
        return False


def there():
    """Is there a job and a line here: never on a Mac with a server."""
    if not ours():
        return False
    from core import settings  # not on Hermes, which loads this file for `gi jobs`
    return settings.alone()


def news():
    """{name: file in the repo, or None where its entry is wrong}: the looks the setting `news` names."""
    try:
        from core import settings  # not on Hermes
    except ImportError:
        return {}
    return settings.news()


def state():
    """{look: what is kept of it}, also of one that the settings don't name just now: a slip in that file forgets no Off."""
    names = ("version", *(name for name, file in news().items() if file))
    try:
        with open(state_file(), "rb") as f:
            looks = json.load(f)["looks"]
        return {name: dict(looks.get(name) or {}) for name in (*names, *(n for n in looks if n not in names))}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {name: {} for name in names}


@contextlib.contextmanager
def changing():
    """The state, to change: one at a time, and written whole or not at all."""
    os.makedirs(made(), exist_ok=True)
    with open(f"{made()}/news.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        looks = state()
        yield looks
        new = f"{state_file()}.new"
        with open(new, "w", encoding="utf-8") as f:
            json.dump({"looks": looks}, f, indent=2)
        os.replace(new, state_file())


def every(kept):
    return kept.get("every") if kept.get("every") in EVERY else "hour"


# --- git ---

def git(*args, folder=None, timeout=UNSURE * 4, env=None):
    """(exit code, what it said). Never asks anything, and what outlives its time is ended with what it started."""
    quiet = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS": "", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C", **(env or {})}
    try:
        p = subprocess.Popen(["git", "-C", folder or ROOT, "-c", "core.quotePath=false", *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, env=quiet, start_new_session=True)
    except OSError:
        return 127, ""
    try:
        out = p.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return 124, ""
    return p.returncode, out.decode("utf-8", "replace").rstrip("\n")


def clone(folder):
    """Is this folder a git clone with an `origin`?"""
    code, top = git("rev-parse", "--show-toplevel", folder=folder)
    return code == 0 and os.path.realpath(top) == os.path.realpath(folder) and git("remote", "get-url", "origin", folder=folder)[0] == 0


def commit(name):
    code, out = git("rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
    return out if code == 0 else None


def fetch():
    """`origin/main`, fresh; None where it couldn't be reached."""
    ssh = git("config", "--get", "core.sshCommand")[1] or "ssh"
    code, _ = git("-c", "gc.auto=0", "-c", "maintenance.auto=false", "-c", "credential.interactive=false", "fetch", "--quiet", "--no-tags",
                  "--no-recurse-submodules", "origin", "+refs/heads/main:refs/remotes/origin/main", timeout=FETCH,
                  env={"GIT_SSH_COMMAND": f"{ssh} -o BatchMode=yes -o ConnectTimeout=15"})
    return commit("refs/remotes/origin/main") if code == 0 else None


def brings(old, new):
    """Has `new` anything for this Mac that `old` lacks: a change to a file that `share/list.txt` names?"""
    code, changed = git("diff", "--name-only", "--no-renames", f"{old}...{new}")
    changed = changed.splitlines() if code == 0 else []
    if not changed:
        return False
    for at in (old, new):  # a file that came to the list, or left it
        code, text = git("show", f"{at}:share/list.txt")
        if code:
            return True
        if share_list.pick(changed, text)[0]:
            return True
    return False


def outside(text, most):
    return "".join(c for c in text if not unicodedata.category(c).startswith("C"))[:most]


def notes(have, new):
    """The release notes at `new` whose title those at `have` lack."""
    def at(name):
        code, text = git("show", f"{name}:docs/whats-new.md")
        return computer.parse(text) if code == 0 else []

    old = {n["title"] for n in at(have)}
    return [{"title": outside(n["title"], TITLE), "lines": [outside(x, LINE) for x in n["lines"][:LINES]]}
            for n in at(new) if n["title"] not in old][:NOTES]


# --- the look ---

def look(now=None, asked=False):
    """Fetch, and write down what was seen: what is newer is told at once. `asked`: Run now, which also brings back what was put off."""
    now = int(now or time.time())
    new = fetch()
    with changing() as looks:
        v = looks["version"]
        v["looked"] = now
        v.setdefault("since", now)
        if new:
            v["reached"] = v["last"] = now
            v["seen"] = new
            told = v.get("told") or {}
            # only what has something in it moves the line on, so a change to a test doesn't end "until the next update"
            fresh = not commit(told.get("commit")) or (told["commit"] != new and brings(told["commit"], new))
            if fresh and brings("HEAD", new):
                v["told"] = {"commit": new}
        if asked:
            v.pop("put_away", None)
            v.pop("until", None)
    return new is not None


def stands(kept):
    """(how the folder stands now, the commit the line is about, what else is said). Read from the folder each time, so it is right after a pull.
    One of: "" nothing new, "new" can update, "changed", "ahead", "elsewhere" (not on main), "not installed"."""
    head, told = commit("HEAD"), commit((kept.get("told") or {}).get("commit"))
    if not head:
        return "", None, None
    if told and brings(head, told):
        branch = git("symbolic-ref", "--quiet", "--short", "HEAD")[1]
        if branch != "main":
            return "elsewhere", told, outside(branch, TITLE)
        changed = git("-c", "core.fileMode=false", "status", "--porcelain", "--untracked-files=no")[1].splitlines()
        if changed:
            return "changed", told, len(changed)
        if git("rev-list", "--count", f"{told}..{head}")[1] != "0":
            return "ahead", told, None
        return "new", told, None
    installed = commit(kept.get("installed"))
    if installed and installed != head and brings(installed, head):
        return "not installed", head, None
    return "", None, None


def many(items):
    return "small repairs" if not items else f"{len(items)} thing{'' if len(items) == 1 else 's'} new"


def typed(path):
    """A folder as it can be pasted into a terminal."""
    home = os.path.expanduser("~")
    short = "~" + path[len(home):] if path.startswith(home + "/") else path
    return short if shlex.quote(short[1:] or "/") == (short[1:] or "/") else shlex.quote(path)


def told(state, head, said, notes=(), commands=(), act=None, off=False, more=(), copy=False):
    """The line, as the screen draws it. `act`: the buttons that change the folder, as [[what to press, words]]. `off`: it has Put off. `copy`: the commands
    have a button beside those."""
    return {"id": ID, "state": state, "head": head, "said": said, "notes": list(notes), "commands": list(commands), "off": off,
            **({} if act is None else {"act": act}), **({"more": list(more)} if more else {}), **({"copy": True} if copy else {})}


def freed(said, press):
    """What the line needs where a git that was killed left its lock: the command that takes it away and what to do, in place of git's words."""
    from adapters import update_mac
    locks = update_mac.left_behind()
    if not locks:  # taken away since: git's words about it no longer hold
        return {"more": () if said[:1] == ["Git said:"] and ".lock'" in " ".join(said) else said}
    return {"copy": True, "commands": [f"rm {' '.join(locks)}"], "more": [
        *(() if said[:1] == ["Git said:"] else said), "Something was cut off and left the folder locked, so it can't go on yet.",
        "1. Close what else may be using git in this folder, such as a code editor.",
        "2. Press Copy the command, paste it into Terminal and press Return.", f"3. Press {press}."]}


def line(now=None):
    """The line on Overview, or None."""
    if not there():
        return None
    kept = state()["version"]
    from adapters import update_mac  # not on Hermes, which loads this file for `gi jobs`
    if update_mac.busy():
        return told("busy", "Updating…", "Overview draws itself again in a moment. Open sessions go on.", act=[])
    u, now_at, at = update_mac.settled(kept), commit("HEAD"), typed(ROOT)
    commands = [f"git -C {at} pull --ff-only origin main", f"sh {at}/install.sh"]
    finish = [["finish", "Finish"]]
    if u.get("step") and not u.get("out"):
        if now_at == u["to"]:
            back = u.get("back") or u.get("undo")
            return told("not installed", f"{'Gone back' if back else 'Updated'}, but not installed", "It was cut off halfway.", act=finish,
                        more=u.get("said", ()))
        elif now_at == u["from"] and update_mac.half(u["from"], u["to"]) is not None:
            return told("halfway", "The update was cut off halfway", "Some files are the new ones, some not yet.", act=finish, **freed(u.get("said", []), "Finish"))
    how, about, more = stands(kept)
    out = u.get("out")
    if out == "broken" and now_at in (u.get("from"), u["to"]):
        return told("broken", "It didn't work, and putting it back failed too", "Paste these two commands into Terminal.",
                    commands=commands, act=[["ok", "OK"]], more=u["said"], copy=True)
    if out == "done" and now_at == u["to"] and not u.get("ok") and how in ("", "not installed"):
        way = not update_mac.in_the_way(u["to"], u["from"])
        if u.get("kept"):
            return told("failed", "Not gone back. You have the version you had", "The version before is not in use.",
                        act=[*([["go-back", "Try again"]] if way else []), ["ok", "OK"]], **freed(u["said"], "Try again"))
        got = notes(u["from"], u["to"])
        back = [["go-back", "Go back to the version before"]] if way else []
        return told("done", f"Updated: {many(got)}", got[0]["title"] if got else "Small repairs.", got, act=[["ok", "OK"], *back])
    if kept.get("paused") or not how or about == kept.get("put_away") or (now or time.time()) < kept.get("until", 0):
        return None
    got = notes(kept["installed"] if how == "not installed" else "HEAD", about)
    first = f"{got[0]['title']}{f', and {len(got) - 1} more' if len(got) > 1 else ''}" if got else "Small repairs."
    blocked = {"changed": ("changes of your own", f"{more} file{' differs' if more == 1 else 's differ'} in {at}. Nothing is touched. "
                                                  "Put them on a branch or undo them, then press Run now."),
               "ahead": ("commits of its own", f"{at} has commits that the new version lacks. Nothing is touched."),
               "elsewhere": ("another branch checked out", f"{at} is on {more or 'no branch'}, not on main. Nothing is touched.")}
    if how in blocked:
        head, words = blocked[how]
        return told(how, f"A new version is there, but this folder has {head}", words, got, off=True)
    if how == "not installed":
        return told(how, "Updated, but not installed", first, got, commands[1:], act=finish, off=True, more=u.get("said", ()) if u.get("to") == about else ())
    press = [[f"update-{about}", "Update now"]]
    if out == "failed" and about == u["to"] and now_at == u["from"]:
        return told("failed", "Not updated. You have the version you had", first, got, act=[[press[0][0], "Try again"]], off=True,
                    **freed(u["said"], "Try again"))
    return told("new", f"A new version of Overview: {many(got)}", first, got, commands, act=press, off=True)


# --- a look for news: a file of the repo ---

def blob(file):
    """The id of this file on the fetched `main`; "" if it isn't there, None if git couldn't say."""
    code, out = git("ls-tree", "refs/remotes/origin/main", "--", file)
    words = out.split()
    return None if code else words[2] if len(words) > 2 and words[1] == "blob" else ""


def desk(name, *options):
    """`task-session news-look`: the card, the answer and the session are its work. True: it did it."""
    try:
        with open(f"{made()}/made.json", "rb") as f:
            noted = json.load(f).get("path")  # of the terminal that installed it: launchd's own lacks `hc` and the person's python
    except (OSError, ValueError, AttributeError):
        noted = None
    env = {**os.environ, "PATH": f"{noted}:{os.environ.get('PATH', os.defpath)}"} if noted else None
    try:
        return subprocess.run([f"{ROOT}/bin/task-session", "news-look", name, *options], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=120).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def watch(names, now, reached):
    """These looks, after the one fetch. Not reached: nothing counts as seen."""
    ok = True
    for name in names:
        with changing() as looks:
            kept = looks[name]
            kept["looked"] = now
            kept.setdefault("since", now)
            if reached:
                kept["reached"] = now
        if reached:
            file = news().get(name)
            now_at = blob(file) if file else None
            ok = now_at is not None and desk(name, f"--blob={now_at}") and ok
    return ok


def on():
    """The looks for news that are on."""
    kept = state()
    return [name for name, file in news().items() if file and not kept[name].get("paused")]


def look_row(name, file, now):
    head = {"id": f"{ONE}{name}", "name": f"News in {file or name}", "group": "mac", "link": "", "ai": False, "cost": None, "next": None,
            "what": "Looks every ten minutes whether the file changed in the public repo, and asks you. It starts a session only on your yes. Looking is free."}
    if not file:
        return {**head, "what": "", "result": "", "when": "", "last": None, "status": "failed", "error": "its entry in the settings is wrong",
                "before": [], "press": []}
    kept = state()[name]
    paused, reached, looked = bool(kept.get("paused")), kept.get("reached"), kept.get("looked")
    lost = looked and reached != looked
    silent = lost and now - (reached or kept.get("since", now)) >= SILENT
    five = kept.get("five") or []
    result = "" if not looked else "Waits for your answer" if kept.get("open") else "Your yes started no session" if five and five[0]["failed"] else "Nothing new"
    if lost:
        result = f"Not reached since {time.strftime('%b %-d %-H:%M', time.localtime(reached or kept.get('since', now)))}"
    return {**head, "result": result, "when": "*/10 * * * *", "last": looked,
            "status": "off" if paused else "failed" if silent else "ok" if looked else "new",
            "error": "not reached for a week" if silent and not paused else "", "before": five, "press": ["ask"] if paused else ["run", "off"]}


def press_look(name, do, run, now):
    if name not in news() or not news()[name] or do not in ("run", "off", "ask"):
        return 409, "Not done: there is no such button here."
    if do == "run":
        if state()[name].get("paused"):
            return 409, "Not done: it is off."
        new = fetch()
        done = watch([name], int(now or time.time()), new is not None)
        if new is None:
            return 502, "Looked, and couldn't reach it. Are you online?"
        if not done:
            return 502, "Looked, but what it saw couldn't be kept."
        return 200, "Looked: there is a card for you." if state()[name].get("open") else "Looked: nothing new."
    with changing() as looks:
        looks[name]["paused"] = do == "off"
    if do == "off" and not desk(name, "--off"):
        return 502, "Off, but its card may still be open: put it away on the card."
    if not arm(run):
        return 502, "Saved, but launchd didn't take the timer. Run install.sh again."
    return 200, "Off: it doesn't look" if do == "off" else "On: it asks you"


def kickstart(run=subprocess.run):
    """Start the timer's program now, where there is one."""
    return os.path.exists(plist_file()) and launchctl(run, "kickstart", f"gui/{os.getuid()}/{LABEL}") == 0


# --- the job ---

def row(now=None):
    """The looks as jobs, with their buttons; [] where there are none."""
    if not there():
        return []
    now = now or time.time()
    others = [look_row(name, file, now) for name, file in news().items()]
    kept = state()["version"]
    how, about, _ = stands(kept)
    each, paused = every(kept), bool(kept.get("paused"))
    reached = kept.get("reached")
    lost = kept.get("looked") and reached != kept["looked"]
    silent = lost and now - (reached or kept.get("since", now)) >= max(SILENT, 2 * EVERY[each])
    result = {"": "Nothing new", "not installed": "Updated, but not installed"}.get(how) or f"A new version is there: {many(notes('HEAD', about))}"
    if lost:
        result = f"Not reached since {time.strftime('%b %-d %-H:%M', time.localtime(reached or kept.get('since', now)))}"
    until = kept.get("until", 0)
    off = "until the next update" if how and about == kept.get("put_away") else f"until {time.strftime('%b %-d %-H:%M', time.localtime(until))}" if how and now < until else ""
    if off:
        result = f"{result} · put off {off}"
    press = ["resume"] if paused else ["run", *(["back"] if off else []), "pause", *(e for e in EVERY if e != each), "often"]
    return [{"id": ID, "name": "Is there a new Overview?", "group": "mac", "what": "Looks for a newer version and tells you. It never installs by itself.",
             "result": result if kept.get("looked") else "", "link": "", "when": CRON[each], "last": kept.get("looked"),
             "status": "off" if paused else "failed" if silent else "ok" if kept.get("looked") else "new",
             "error": "not reached for a week" if silent and not paused else "", "ai": False, "cost": None, "next": None, "before": [], "press": press,
             # each kind is its button's word: the times of the day are `AT`'s, so there are none to pick
             "often": {"kinds": list(EVERY), "mins": [], "now": {"kind": each}, "usual": {"kind": next(iter(EVERY))}, "usual_line": CRON[next(iter(EVERY))], "word": True}}, *others]


def press(do, run=subprocess.run, now=None, ident=ID):
    """A button, on a job or the line: (code, what to say). Who may press is seen to by `gi`."""
    if ident != ID:
        return press_look(ident.removeprefix(ONE), do, run, now) if there() else (409, "Not done: there is no such button here.")
    update = do.startswith("update-")
    if not there() or not (update or do in ("run", "pause", "resume", "copy", "back", "finish", "go-back", "ok", *PUT_OFF, *EVERY)):
        return 409, "Not done: there is no such button here."
    if update or do in ("finish", "go-back"):
        from adapters import update_mac
        return update_mac.start("update", do.removeprefix("update-")) if update else update_mac.start(do)
    if do == "copy":
        text = " &&\n".join((line() or {}).get("commands", []))  # so a pull that fails installs nothing
        try:
            got = run(["pbcopy"], input=text, text=True, timeout=UNSURE).returncode if text else 1
        except (OSError, subprocess.TimeoutExpired):
            got = 1
        return (502, "Not copied.") if got else (200, "Copied. Paste into Terminal.")
    if do == "run":
        if not look(asked=True):
            return 502, "Looked, and couldn't reach it. Are you online?"
        how = stands(state()["version"])[0]
        return 200, "Looked: there is a new version." if how not in ("", "not installed") else "Looked: nothing new."
    if do == "ok":
        from adapters import update_mac
    with changing() as looks:
        v = looks["version"]
        if do == "ok":
            if (u := update_mac.settled(v)).get("out"):
                v["update"] = {**u, "ok": True} if u["out"] == "done" else {}
            return 200, "OK"
        if do in PUT_OFF or do == "back":
            v.pop("until", None)
            v.pop("put_away", None)
            if PUT_OFF.get(do):
                v["until"] = int(now or time.time()) + PUT_OFF[do]
            elif do in PUT_OFF and (about := stands(v)[1]):
                v["put_away"] = about
            return 200, "Brought back" if do == "back" else "Put off"
        if do in EVERY:
            v["every"] = do
        else:
            v["paused"] = do == "pause"
    if not arm(run):
        return 502, "Saved, but launchd didn't take the timer. Run install.sh again."
    return 200, "Off" if do == "pause" else "On again" if do == "resume" else f"It looks every {do} now"


# --- the timer ---

def plist(folder, each):
    return plistlib.dumps({"Label": LABEL, "ProgramArguments": ["/usr/bin/python3", "-B", f"{folder}/adapters/news_mac.py"],
                           "StartCalendarInterval": [{"Minute": m} for m in range(0, 60, 10)] if each == TEN else AT[each], "RunAtLoad": True, "ProcessType": "Background",
                           "StandardOutPath": os.devnull, "StandardErrorPath": os.devnull})


def wanted():
    """How often the timer runs: every ten minutes with a look for news on, else as `version` is; None with none on."""
    if on():
        return TEN
    kept = state()["version"]
    return None if kept.get("paused") else every(kept)


def due(each, looked, now):
    """Has a time of `CRON` passed since the last look?"""
    at = datetime.datetime.fromtimestamp(now).replace(minute=0, second=0, microsecond=0)
    if each != "hour":
        at = at.replace(hour=9)
        if each == "week":
            at -= datetime.timedelta(days=at.weekday())
        if at.timestamp() > now:
            at -= datetime.timedelta(days=1 if each == "day" else 7)
    return (looked or 0) < at.timestamp()


def launchctl(run, *args):
    try:
        return run(["launchctl", *args], capture_output=True, text=True, timeout=UNSURE).returncode
    except (OSError, subprocess.TimeoutExpired):
        return 1


def disarm(run=subprocess.run):
    """The timer out of launchd and its file gone, so a new login doesn't bring it back."""
    launchctl(run, "bootout", f"gui/{os.getuid()}/{LABEL}")
    with contextlib.suppress(FileNotFoundError):
        os.remove(plist_file())


def arm(run=subprocess.run, folder=None):
    """The timer as the looks want it. True: launchd has it so."""
    each = wanted()
    if not each:
        disarm(run)
        return True
    path, data = plist_file(), plist(folder or ROOT, each)
    name = f"gui/{os.getuid()}/{LABEL}"
    try:
        with open(path, "rb") as f:
            same = f.read() == data
    except OSError:
        same = False
    if same and launchctl(run, "print", name) == 0:
        return True
    launchctl(run, "bootout", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(f"{path}.new", "wb") as f:
        f.write(data)
    os.replace(f"{path}.new", path)
    for _ in range(5):  # launchd may still be letting the old one go
        if launchctl(run, "bootstrap", f"gui/{os.getuid()}", path) == 0:
            return True
        time.sleep(0.5)
    return False


def installed():
    """`install.sh` has put this commit to use."""
    head = commit("HEAD")
    with changing() as looks:
        looks["version"]["installed"] = head


def main(now=None, wait=time.sleep):
    """What the timer and a yes start: each look that is on and due, after one fetch. `version` waits for its time where the timer runs more often."""
    if not there():  # a server came to this Mac after the timer
        return
    now = int(now or time.time())
    names = on()
    for name in names:
        desk(name)  # a yes that waits starts before anything is fetched
    kept = state()["version"]
    reached = None
    if not kept.get("paused") and (due(every(kept), kept.get("looked"), now) if names else
                                   every(kept) == wanted() or now - kept.get("looked", 0) >= EVERY[every(kept)] * 0.9):
        for seconds in (*AGAIN, None):
            reached = look(now)
            if reached or not seconds:
                break
            wait(seconds)
    if names:
        watch(names, now, fetch() is not None if reached is None else reached)


if __name__ == "__main__":
    main()
