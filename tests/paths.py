"""Test files import this first: `ROOT` is the repo (or the copy being tested), and its folders can be imported from."""
import contextlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
BIN, TOOLS = f"{ROOT}/bin", f"{ROOT}/tools"
sys.path[1:1] = [ROOT, TOOLS]

with contextlib.suppress(ImportError):  # nor is this one
    import clean_up  # noqa: F401 (first: what this run makes goes when it ends)
NOTES, ME, THEIRS, CODE = "mynotes", "jordy", {}, "areas/work/making"  # the notes' folder and the name by the owner's own file, where it is there: the guard and older numbers go by it
with contextlib.suppress(ImportError):
    import at_home
    NOTES, ME, CODE = os.path.basename(at_home.VAULT), at_home.ME, at_home.CODE_FOLDER
    THEIRS = {"me": ME, "vault": os.path.join("~", at_home.VAULT)}


def own(text):
    """`text` with the owner's own name and notes' folder for the made-up ones: what a test of an older number needs."""
    for made, real in (("jordy", ME), ("Jordy", ME.capitalize()), ("JORDY", ME.upper()), ("mynotes", NOTES), ("areas/work/making", CODE)):
        text = text.replace(made, real)
    return text
with contextlib.suppress(ImportError):  # `made_up.py` isn't in the copy others get (share/list.txt)
    from made_up import SETTINGS, made_up_settings  # noqa: F401
    made_up_settings(os.path.expanduser("~"))


def part(ts, name):
    """Where `task-session` has this name: in the part that knows Herdr and Claude (`tools/sessions.py`), or in itself."""
    return ts.app if hasattr(ts.app, name) else ts


def summary(done):
    """For a file that runs its tests in processes of their own (`done`, their results): print the count unittest would end with.
    `tools/one_run.py` goes by it: how many ran, how many were skipped."""
    said = "".join(r.stderr for r in done)
    print(f"Ran {sum(map(int, re.findall(r'^Ran ([0-9]+) tests? in ', said, re.M)))} tests in processes of their own")
    skipped = sum(map(int, re.findall(r"^(?:OK|FAILED) \(.*?\bskipped=([0-9]+)", said, re.M)))
    if skipped:
        print(f"OK (skipped={skipped})")
