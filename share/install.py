"""What `install.sh` does, once it has looked that all is there. It says what it may touch."""
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE, REMOVE = sys.argv[1], sys.argv[2] == "--remove"
HOME = os.path.expanduser("~")
sys.path.insert(0, HERE)
from adapters import news_mac  # noqa: E402  the job that looks for a newer version
from core import settings_list  # noqa: E402
from core import settings as own_settings  # noqa: E402
MADE = f"{HOME}/.local/share/overview"
RECORD, BEFORE = f"{MADE}/made.json", f"{MADE}/claude-settings.before.json"
WALK = f"{MADE}/walk.json"  # there until the walk-through of a first install ended (screens/task-list/walk.js)
PANEL = f"{HOME}/.config/herdr-app/mods/task-list"
DETAILS = f"{HOME}/.config/herdr-app/mods/view-details"  # the tab where a card opens large
PANELS = {PANEL: "task-list", DETAILS: "view-details"}
HERDRS = ("gpui-kit.d.ts", "herdr.d.ts", "jsconfig.json")  # Herdr writes these into every panel's folder
CLAUDE = f"{HOME}/.claude/settings.json"
SETTINGS = f"{HOME}/.config/gi/settings.json"
NOTES = f"{HOME}/overview-notes"
PAGE = f"{HOME}/Library/LaunchAgents/com.overview.local-page.plist"  # there once the page for this Mac's browsers was opened (adapters/local_page_mac.py)
NEW = ".overview-new"  # what a file is called until all of it is there
COMMANDS = ("task-session", "gi", "job", "items", "session-start-hook", "private-guard")
LINKS = {**{f"{HOME}/.local/bin/{n}": f"{HERE}/bin/{n}" for n in COMMANDS},
         f"{HOME}/.claude/skills/overview": f"{HERE}/share/skills/overview"}
HOOK = '[ -x "$HOME/.local/bin/session-start-hook" ] && "$HOME/.local/bin/session-start-hook" || true'
REPO = "https://github.com/jamie-houston/global-inbox.git"
FIRST = """---
type: project
area: work
status: active
todoist-label: first-project
---
# First project

A made-up project to try Overview with. Change it, or make your own beside it: one folder per project, with a note that begins like this one.
"""


def short(path):
    return path.replace(HOME, "~", 1)


def stop(lines):
    print("Stopped, nothing changed:\n" + "\n".join(f"  - {l}" for l in lines))
    sys.exit(1)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def folder(path):
    """Make this folder. Those that weren't there are written down as ours."""
    if not os.path.isdir(path):
        folder(os.path.dirname(path))
        os.mkdir(path)
        made["folders"].append(path)


def write(path, data):
    """All of it or nothing. Through a link to the file it leads to, with that file's mode."""
    path = os.path.realpath(path)
    folder(os.path.dirname(path))
    new = f"{path}{NEW}"
    with open(new, "wb", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:  # Claude's settings can hold a key
        f.write(data)
    if os.path.exists(path):
        shutil.copymode(path, new)
    elif path != os.path.realpath(BEFORE):
        os.chmod(new, 0o644)
    os.replace(new, path)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def as_json(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def remove_empty(folders):
    for path in folders:
        try:
            os.rmdir(path)
        except OSError:
            pass


def claude_settings():
    """(Claude's settings, why they can't be used)"""
    if not os.path.lexists(CLAUDE):
        return {}, None
    try:
        got = json.loads(read(CLAUDE))
        groups = got.get("hooks", {}).get("SessionStart", [])
        assert isinstance(groups, list) and all(isinstance(g.get("hooks", []), list) for g in groups)
        has_hook(got), as_json(got)  # what is done with them later works too
    except (OSError, ValueError, AttributeError, AssertionError):
        return None, f"{short(CLAUDE)} doesn't read as Claude's settings. Mend it first: `claude doctor` says where"
    return got, None


def settings_wrong():
    """Why Overview's own settings can't be read, or None. Installing over them says nothing and leaves no look for updates."""
    if not os.path.lexists(SETTINGS):
        return None
    try:
        if isinstance(json.loads(read(SETTINGS).decode("utf-8")), dict):  # strict UTF-8, as its reader has it
            return None
        why = "it has no {...} around it"
    except json.JSONDecodeError as e:
        why = f"line {e.lineno}: {e.msg}"
    except (OSError, ValueError):
        why = "it can't be opened as text"
    return f"{short(SETTINGS)} doesn't read ({why}). Mend it, then run this again"


def has_hook(settings):
    return any(h.get("command") == HOOK for g in settings.get("hooks", {}).get("SessionStart", []) for h in g.get("hooks", []))


try:
    made = json.loads(read(RECORD))
except FileNotFoundError:
    made = {"links": {}, "files": {}, "folders": [], "hook": False, "claude_settings": False}
except ValueError:
    stop([f"{short(RECORD)} doesn't read, so it can't be told what is ours"])


def ours(path):
    """Is this link the one we made, or this file as we wrote it?"""
    if path in made["links"]:
        return os.path.islink(path) and os.readlink(path) == made["links"][path]
    return not os.path.islink(path) and os.path.isfile(path) and digest(read(path)) in made["files"].get(path, [])


def through(path):
    """A panel's file, read through its link, as Herdr follows none out of a panel's folder. Never one that isn't in this folder."""
    if not os.path.realpath(path).startswith(os.path.realpath(HERE) + "/"):
        stop([f"{os.path.relpath(path, HERE)} leads out of this folder"])
    return read(path)


def install():
    panel = {f"{at}/{n}": through(f"{HERE}/screens/{name}/{n}") for at, name in PANELS.items() for n in sorted(os.listdir(f"{HERE}/screens/{name}"))
             if n not in HERDRS and not n.startswith(".")}
    settings, wrong = claude_settings()
    wrong = [w for w in (wrong, settings_wrong()) if w]
    if wrong:
        stop(wrong)
    if not has_hook(settings) and not os.access(os.path.realpath(CLAUDE) if os.path.lexists(CLAUDE) else HOME, os.W_OK):
        stop([f"{short(CLAUDE)} can't be written. Something else manages it: see 'If something goes wrong' in README.md"])
    in_the_way = []
    for at in PANELS:
        ran = any(os.path.dirname(p) == at for p in made["files"])
        if os.path.islink(at) or not ran and os.path.isdir(at) and set(os.listdir(at)) - set(HERDRS):
            in_the_way.append(f"{short(at)} is there and isn't ours")
    for path, to in LINKS.items():
        if os.path.lexists(path) and not ours(path) and not (os.path.islink(path) and os.readlink(path) == to):
            in_the_way.append(f"{short(path)} is there and isn't ours")
    for path, data in panel.items():
        if os.path.lexists(path) and not ours(path) and (os.path.islink(path) or not os.path.isfile(path) or read(path) != data):
            in_the_way.append(f"{short(path)} " + ("was changed since we made it" if path in made["files"] else "is there and isn't ours"))
    if not made.get("timer") and os.path.lexists(news_mac.plist_file()) and news_mac.clone(HERE):
        in_the_way.append(f"{short(news_mac.plist_file())} is there and isn't ours")
    if in_the_way:
        stop([*in_the_way, "Move these aside (rename them), then run this again"])

    # written down first, so that a run cut off halfway can be repeated or removed
    gone = [p for p in made["files"] if p not in panel]
    old_links = {p: ours(p) for p in LINKS}
    new = {"links": LINKS, "files": {**made["files"], **{p: [*made["files"].get(p, []), digest(d)] for p, d in panel.items()}},
           "folders": made["folders"], "hook": made["hook"] or not has_hook(settings), "claude_settings": made["claude_settings"] or not os.path.lexists(CLAUDE),
           "timer": made.get("timer", False),
           "path": os.environ.get("OVERVIEW_PATH") or made.get("path")}  # where a press of Update now looks for what install.sh needs
    first = not os.path.lexists(RECORD) and not os.path.lexists(SETTINGS)  # never ran here, and nothing of an older program
    if first:  # before the record, so that a run cut off here is still a first install when it is repeated
        write(WALK, as_json({"page": 0}))  # 0: not opened yet
    write(RECORD, as_json(new))
    for name in COMMANDS + ("shared-desk", "../skills/project/bin/launch"):
        path = f"{HERE}/bin/{name}"
        os.chmod(path, os.stat(path).st_mode | 0o111)  # some ways of copying a folder lose this
    for path, to in LINKS.items():
        folder(os.path.dirname(path))
        if old_links[path] and os.readlink(path) != to:
            os.remove(path)
        if not os.path.lexists(path):
            os.symlink(to, path)
    for path in sorted(panel, key=lambda p: p.endswith(("/main.js", "/mod.json"))):  # last: Herdr loads the panel once these are there
        if not os.path.exists(path) or read(path) != panel[path]:
            write(path, panel[path])
    for path in gone:
        if ours(path):
            os.remove(path)
        new["files"].pop(path)
    if not has_hook(settings):
        if os.path.exists(CLAUDE) and not os.path.exists(BEFORE):
            write(BEFORE, read(CLAUDE))
        settings.setdefault("hooks", {}).setdefault("SessionStart", []).append({"hooks": [{"type": "command", "command": HOOK}]})
        write(CLAUDE, as_json(settings))
    new["files"] = {p: hashes[-1:] for p, hashes in new["files"].items()}
    write(RECORD, as_json(new))

    print(f"Overview is installed from {short(HERE)}. Keep that folder: it runs from there.")
    if not os.path.lexists(SETTINGS):
        on = {"front_desk": "desk"} if os.path.exists(WALK) else {}  # a first install has the front desk on; on starts nothing
        write(SETTINGS, as_json({"vault": short(NOTES), "repos_folder": "~/src", **on}))
        print(f"Made your settings: {short(SETTINGS)}")
        if not os.path.lexists(NOTES):
            write(f"{NOTES}/areas/work/first-project/first-project.md", FIRST.encode())
            print(f"Made a notes folder with a first project: {short(NOTES)}")
    settings_list.fill()  # what a later update brings is told, also if Overview is never opened before it
    updates(new)
    if f"{HOME}/.local/bin" not in os.environ.get("OVERVIEW_PATH", "").split(":"):
        print("Your terminal doesn't look in ~/.local/bin yet. Paste this line, then open a new terminal:\n"
              "  echo 'export PATH=\"$HOME/.local/bin:$PATH\"' >> ~/.zprofile")
    print("A front desk, if you have one, talks Dry unless you picked another. To see all four, or to change it: task-session personality")
    if first:
        print("The front desk is on. It uses your Claude plan only once you open it, with Front desk in Overview. To switch it off: Settings.")
    print("Next: in Herdr press Cmd-Shift-P, type Overview, pick Overview: projects and tasks." + (" It shows you around." if first else ""))


def updates(new):
    """The timer that looks for a newer version: only on a Mac without a server, from a folder that git can fetch into."""
    alone, clone = own_settings.alone(), news_mac.clone(HERE)
    if not (alone and clone):
        if new["timer"]:
            news_mac.disarm()
            new["timer"] = False
            write(RECORD, as_json(new))
        if alone:
            print(f"This folder came without git, so Overview can't look for updates. For those: git clone {REPO} ~/global-inbox, "
                  "then run install.sh there.")
        return
    first, new["timer"] = not new["timer"], True
    write(RECORD, as_json(new))
    folder(os.path.dirname(news_mac.plist_file()))
    write(RECORD, as_json(new))
    news_mac.installed()
    if not news_mac.arm(folder=HERE):
        print("launchd didn't take the timer that looks for updates. Run this again, or pull by hand as before.")
    elif first:
        print("Overview now looks once an hour for a newer version and tells you; it never installs by itself. "
              "To switch that off: Jobs, in Overview, then Is there a new Overview?, then Pause.")


def remove():
    if not os.path.exists(RECORD):
        print("Nothing to remove: Overview isn't installed here.")
        return
    settings, wrong = claude_settings()
    if wrong:
        stop([wrong])
    for path in (*made["files"], CLAUDE, BEFORE, RECORD):  # of a run that was cut off
        if os.path.isfile(os.path.realpath(path) + NEW):
            os.remove(os.path.realpath(path) + NEW)
    if os.path.lexists(PAGE):
        subprocess.run([sys.executable, f"{HERE}/bin/task-session", "local-page", "off"], stdin=subprocess.DEVNULL, capture_output=True)
    if made.get("timer"):
        news_mac.disarm()
        for name in ("news.json", "news.lock", "news.json.new", "update.lock"):
            if os.path.exists(f"{MADE}/{name}"):
                os.remove(f"{MADE}/{name}")
    for name in ("settings-seen.json", "settings-seen.json.new", "settings.lock", "walk.json", "walk.json.new", "walk.json" + NEW):
        if os.path.exists(f"{MADE}/{name}"):
            os.remove(f"{MADE}/{name}")
    left = []
    for path in [*made["links"], *made["files"]]:
        if ours(path):
            os.remove(path)
        elif os.path.lexists(path):
            left.append(path)
    for at in PANELS:
        if os.path.isdir(at) and not set(os.listdir(at)) - set(HERDRS):
            shutil.rmtree(at)
    if made["hook"] and has_hook(settings):
        groups = settings["hooks"]["SessionStart"]
        for g in [g for g in groups if any(h.get("command") == HOOK for h in g.get("hooks", []))]:
            g["hooks"] = [h for h in g["hooks"] if h.get("command") != HOOK]
            if not g["hooks"]:
                groups.remove(g)
        if not settings["hooks"]["SessionStart"]:
            del settings["hooks"]["SessionStart"]
        if not settings["hooks"]:
            del settings["hooks"]
        if settings or not made["claude_settings"]:
            write(CLAUDE, as_json(settings))
        else:
            os.remove(CLAUDE)
    skills = f"{HOME}/.local/share/global-inbox/skills-home/.claude"  # the sessions it started were given their skills through this link
    if os.path.islink(f"{skills}/skills"):
        os.remove(f"{skills}/skills")
        remove_empty([skills, os.path.dirname(skills), f"{HOME}/.local/share/global-inbox"])
    for path in (BEFORE, RECORD):
        if os.path.exists(path):
            os.remove(path)
    remove_empty(reversed(made["folders"]))
    if os.path.lexists(PAGE):
        print(f"The page in your browser couldn't be taken away. In Terminal: launchctl bootout gui/{os.getuid()}/com.overview.local-page; rm {short(PAGE)}")
    for path in left:
        print(f"Left alone, it isn't as we made it: {short(path)}")
    print("Overview is removed. Still there, and yours: ~/.config/gi (settings), ~/.local/state/gi and ~/.local/state/task-session (the record), "
          f"your notes, and this folder, {short(HERE)}.")


remove() if REMOVE else install()
