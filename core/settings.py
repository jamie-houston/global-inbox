"""This machine's settings, ~/.config/gi/settings.json (GI_CONFIG names another folder): where the server, the notes and the code are.
The one reader. No setting has a built-in value: what is missing says its name where it is used.
Except on a machine that has no server (`alone`): nothing about one is asked for there, and a folder it doesn't name is the home folder.
`python3 settings.py NAME` prints one, for a shell script."""
import datetime
import json
import os
import re
import sys

FOLDERS, ADDRESSES = ("vault", "repos_folder"), ("dashboard", "page")
NEEDED = (*FOLDERS, "server.hosts", "server.scripts", *ADDRESSES)
AWAY = ("server", *ADDRESSES, "hub", "store")  # any of these in the file, also one that can't be used, names a server
LOCAL_PORT = 8737  # where the page for this Mac's own browsers is, once `local_page` asks for it; every fence shuts it (adapters/fence_mac.py)


def file():
    return f"{os.path.expanduser(os.environ.get('GI_CONFIG') or '~/.config/gi')}/settings.json"


def get(name):
    """The setting, or None: not there, or nothing that can be used. A folder comes as a full path; `server.hosts` as a list."""
    try:
        with open(file(), encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError):
        return None
    for part in name.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    if name == "server.hosts":
        return value if isinstance(value, list) and value and all(isinstance(v, str) and v for v in value) else None
    if name == "launcher" and value is not None:
        value = str(value)  # no other launcher is taken in its place: who starts it says that this one can't be run
    if not isinstance(value, str) or not value:
        return None
    if name == "unusual_weeks" and value != "none":
        try:
            _, _ = map(datetime.date.fromisoformat, value.split(".."))
        except ValueError:
            return None
    if name in FOLDERS:
        value = os.path.normpath(os.path.expanduser(value))
        return value if os.path.isabs(value) else None  # a relative one would depend on where the command was typed
    return value.rstrip("/") if name in ADDRESSES else value


def alone(without=()):
    """This machine has no server: a file that reads, and names none. No file, or one that doesn't read, is a broken setup and never this.
    `without`: nor may it name these. Overview's `alone` (screens/task-list/lib.js) is the same rule."""
    try:
        with open(file(), encoding="utf-8") as f:
            given = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(given, dict) and not any(name in given for name in (*AWAY, *without))


def tasks():
    """What `tasks` says, whatever it is, or None without it. Who follows it: adapters/own_tasks.py."""
    try:
        with open(file(), encoding="utf-8") as f:
            given = json.load(f)
    except (OSError, ValueError):
        return None
    return given.get("tasks") if isinstance(given, dict) else None


def news():
    """{name: file} of the looks for news that `news` asks for (adapters/news_mac.py), each `{"file": "a file of Overview's repo"}`; None for an entry
    that isn't that. The one kind there is: nothing here is ever run."""
    try:
        with open(file(), encoding="utf-8") as f:
            given = dict(json.load(f).get("news") or {})
    except (OSError, ValueError, TypeError, AttributeError):
        return {}
    out = {}
    for name, entry in given.items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", name) or name == "version":
            continue
        path = entry["file"] if isinstance(entry, dict) and list(entry) == ["file"] else None
        ok = isinstance(path, str) and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", p) and p.lower() != "private" for p in path.split("/"))
        out[name] = path if ok else None
    return out


def local_page():
    """Is there to be a page for the browsers on this Mac (core/local_page.py)? Only with `"local_page": true`, and only on a Mac without a server."""
    if not alone():
        return False
    try:
        with open(file(), encoding="utf-8") as f:
            return json.load(f).get("local_page") is True
    except (OSError, ValueError, AttributeError):
        return False


def at_once(usual):
    """How many sessions Start lets work at once on a Mac without a server: what `at_once` says, a number from 1 to 9, else `usual`."""
    try:
        with open(file(), encoding="utf-8") as f:
            given = json.load(f).get("at_once")
    except (OSError, ValueError, AttributeError):
        return usual
    return given if type(given) is int and 1 <= given <= 9 else usual


def no_private():
    """Does the file read and not ask, with `"private": true`, for the private folder of the notes to be guarded? None if that can't be told. Any
    other value there counts as asking."""
    try:
        with open(file(), encoding="utf-8") as f:
            given = json.load(f)
    except (OSError, ValueError):
        return None
    return not given.get("private") if isinstance(given, dict) else None


def owner(start=False, known=None):
    """What messages call the person whose machine this is: the name in `me` with a capital, or "the user". `start`: as a sentence begins.
    `known`: the name if the settings don't say."""
    name = get("me") or known
    return f"{name[0].upper()}{name[1:]}" if name and name != "me" else "The user" if start else "the user"


def project_folders():
    """The folders of the notes in which projects and plans are looked for, as `project_folders` lists them, or None without that setting. One that
    can't be used ends the command: with the usual folders in its place, projects would be gone and nothing would say why."""
    try:
        with open(file(), encoding="utf-8") as f:
            given = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(given, dict) or "project_folders" not in given:
        return None
    named, out = given["project_folders"], []
    if not isinstance(named, list) or not named:
        raise Missing(f"`project_folders` in {file()} has to be a list of folders in your notes folder, like [\"projects\", \"plans\"]")
    for name in named:
        parts = os.path.normpath(name).split(os.sep) if isinstance(name, str) and name else [""]
        if not parts[0] or parts[0] == "~" or parts[0].lower() == "private" or any(p.startswith(".") for p in parts):  # the notes' top holds private/ too
            raise Missing(f"`project_folders` in {file()} names {name!r}: give folders inside your notes folder, not the whole of it, a hidden one or private/")
        out.append("/".join(parts))
    notes = get("vault")
    if notes and os.access(notes, os.R_OK):  # notes that can't be read now say nothing about the setting
        for name in out:
            path = os.path.join(os.path.realpath(notes), name)
            if os.path.realpath(path) != path:  # it could lead to private/, or out of the notes
                raise Missing(f"`project_folders` in {file()} names {name!r}, which is a link or in one: give the folder itself")
            if not os.path.isdir(path):
                raise Missing(f"`project_folders` in {file()} names {name!r}, which isn't a folder in {notes}: put the right name there, or make it")
    inside = lambda a, b: f"{a}/".lower().startswith(f"{b}/".lower())
    return [a for i, a in enumerate(out) if not any(inside(a, b) and (not inside(b, a) or j < i) for j, b in enumerate(out) if j != i)]  # no note is found twice


def says(name):
    return f"no `{name}` in {file()} (or it doesn't read)"


def missing():
    return [name for name in NEEDED if get(name) is None]


class Missing(SystemExit):
    """Ends the command with the setting's name. No `except Exception` on the way swallows it into a quiet zero."""


class Unset:
    """Stands where a missing setting would: every use of it says the name. So nothing is ever read from a folder called "None"."""

    def __init__(self, name):
        self.name = name

    def _say(self, *_):
        raise Missing(says(self.name))

    __fspath__ = __str__ = __format__ = __add__ = __radd__ = __iter__ = __getitem__ = __len__ = _say

    def __getattr__(self, attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        self._say()


def value(name):
    """The setting, or what says its name when it is used."""
    found = get(name)
    if found is None and name in FOLDERS and alone(without=(name,)):
        return os.path.expanduser("~")
    return Unset(name) if found is None else found


def under(name, rest):
    """A path in a folder setting, or what says the setting's name."""
    found = get(name)
    return Unset(name) if found is None else f"{found}/{rest}"


if __name__ == "__main__":
    found = get(sys.argv[1])
    if found is None:
        sys.exit(says(sys.argv[1]))
    print(found)
