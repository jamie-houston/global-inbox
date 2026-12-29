"""This machine's settings, ~/.config/gi/settings.json (GI_CONFIG names another folder): where the server, the notes and the code are.
The one reader. No setting has a built-in value: what is missing says its name where it is used.
Except on a machine that has no server (`alone`): nothing about one is asked for there, and a folder it doesn't name is the home folder.
`python3 settings.py NAME` prints one, for a shell script."""
import datetime
import json
import os
import sys

FOLDERS, ADDRESSES = ("vault", "repos_folder"), ("dashboard", "page")
NEEDED = (*FOLDERS, "server.hosts", "server.scripts", *ADDRESSES)
AWAY = ("server", *ADDRESSES, "hub", "store")  # any of these in the file, also one that can't be used, names a server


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
