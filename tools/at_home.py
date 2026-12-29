"""What only the owner's own Mac has: the values, from a file outside the code. Never on share/list.txt: where this file isn't there, no notes are
guarded unless the settings ask for it (`private_rules.none`), and there is no front desk's program.

The file is `OUTSIDE`. `install mac` copies it beside each numbered copy (`BESIDE`), which is then the one that copy reads, so a change to the
file counts from the next install. Missing, or anything in it wrong, stops whoever asks: the guard never guards less for it.

A clone of this repo on a Mac that never had the values is somebody else's: there the import fails as if this file weren't there. A Mac has had them if
`global-inbox` ever installed on it, or holds its word list: there, missing values still stop. So does a numbered copy, wherever it stands, and a
folder that can't be looked into: nothing found there says nothing."""
import json
import os
import pwd
import re

BESIDE = f"{os.path.dirname(os.path.realpath(__file__))}/at_home.json"
OUTSIDE = os.path.join(pwd.getpwuid(os.getuid()).pw_dir, ".local/share/global-inbox", "at-home.json")  # the account's own home: HOME can't point elsewhere
NAMES = ("me", "desk", "work_label")  # one word each
PATHS = ("vault", "older", "code_folder", "inbox")  # below the home folder or the notes, never the folder itself
KEYS = (*NAMES, *PATHS, "folders")


def name(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z][\w-]*", value) is not None


def path(value):
    return (isinstance(value, str) and re.fullmatch(r"[\w .\-/]+", value) is not None and value == os.path.normpath(value).strip()
            and value != "." and not value.startswith(("/", "..")))


def read(file):
    """The values, or SystemExit with what is wrong: no `except Exception` on the way turns it into a guard that guards less."""
    def stop(why):
        raise SystemExit(f"{file}: {why}. So what is private here can't be told, and nothing goes on.")
    try:
        with open(file, encoding="utf-8") as f:
            given = json.load(f)
    except (OSError, ValueError) as e:
        stop(f"can't be read ({type(e).__name__})")
    if not isinstance(given, dict):
        stop("holds no names and values")
    missing, unknown = [k for k in KEYS if k not in given], sorted(set(given) - set(KEYS))
    if missing or unknown:
        stop("; ".join([f"lacks {', '.join(missing)}"] * bool(missing) + [f"has what nothing reads: {', '.join(unknown)}"] * bool(unknown)))
    folders = given["folders"]
    wrong = ([k for k in NAMES if not name(given[k])] + [k for k in PATHS if not path(given[k])]
             + ([] if isinstance(folders, list) and folders and all(path(v) for v in folders) else ["folders"]))
    if wrong:
        stop(f"no usable value for {', '.join(wrong)}")
    return given


def maybe(path):
    """Is it there, or can't that be told?"""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        pass
    return True


FILE = BESIDE if maybe(BESIDE) else OUTSIDE
_data = os.path.dirname(OUTSIDE)
_signs = (OUTSIDE, f"{_data}/versions", f"{_data}/private-words.txt", os.path.normpath(f"{_data}/../../bin/global-inbox"))  # the last is the command, which `install.sh` doesn't put there
if FILE == OUTSIDE and not re.search(r"/versions/\d+/tools/", BESIDE) and not any(map(maybe, _signs)):
    raise ImportError("this Mac has no owner's values")
_given = read(FILE)
VAULT = _given["vault"]  # the notes, under the home folder: what is private in them is always guarded, whatever the settings say or don't
ME = _given["me"]  # `me` where the settings can't be read: the headings in the notes and the lines in the record have this name
DESK = _given["desk"]  # the program that starts the front desk
INBOX = _given["inbox"]  # where `task-session` puts a card back that has no inbox of its own
FOLDERS = tuple(_given["folders"])  # folders of the notes that the private check stops in what leaves this Mac
OLDER = _given["older"]  # what private/ was called in git's history, so it is guarded too
CODE_FOLDER = _given["code_folder"]  # where the notes of projects with code are: `gi` has that code, or says it doesn't
WORK_LABEL = _given["work_label"]  # the task label for what is the work computer's
