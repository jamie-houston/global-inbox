"""Test files import this first: `ROOT` is the repo (or the copy being tested), and its folders can be imported from."""
import atexit
import contextlib
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
BIN, TOOLS = f"{ROOT}/bin", f"{ROOT}/tools"
sys.path[1:1] = [ROOT, TOOLS]

# the run's compiled Python library (tools/one_run.py) also for the programs a test starts with an environment of its own. Only calls
# written in a test file: what the code under test hands on to a program stays as it wrote it, for the tests that look at that
if COMPILED := os.environ.get("PYTHONPYCACHEPREFIX"):
    _start = subprocess.Popen.__init__

    def _with_compiled(self, *args, env=None, **more):
        caller = sys._getframe(1)
        while caller.f_code.co_filename == subprocess.__file__:  # `run`, `check_output` and their like
            caller = caller.f_back
        if env is not None and os.path.realpath(caller.f_code.co_filename).startswith(f"{ROOT}/tests/"):
            env = {"PYTHONPYCACHEPREFIX": COMPILED, **env}
        _start(self, *args, env=env, **more)
    subprocess.Popen.__init__ = _with_compiled

with contextlib.suppress(ImportError):  # nor is this one
    import clean_up  # noqa: F401 (first: what this run makes goes when it ends)
NOTES, ME, THEIRS, CODE = "mynotes", "jordy", {}, "areas/work/making"  # the notes' folder and the name by the owner's own file, where it is there: the guard and older numbers go by it
PARTS = "\n## Parts\n\n### One\n\nx\n"  # what a plan's note needs, to be filed with `ask --plan`


def with_made_up_values():
    """A clone without the owner's values: run this test file in a copy of the code that has made-up ones beside `at_home.py`, locked
    and in an empty home, as the whole run does. Nothing is written here, where a guard could come to read it. Ends as the file did."""
    import one_run
    import practice_lock
    from one_run import MADE_UP
    with tempfile.TemporaryDirectory() as work:
        home = os.path.realpath(work)  # the lock matches real paths
        copy, stand_ins = f"{home}/code", f"{home}/.local/bin"
        one_run.copy_of(ROOT, copy)
        with open(f"{copy}/tools/at_home.json", "w", encoding="utf-8") as f:
            json.dump(MADE_UP, f)
        os.makedirs(stand_ins)
        os.mkdir(f"{home}/tmp")
        for name in ("hc", "ssh", "claude", "herdr", "herdr-app", MADE_UP["desk"]):
            with open(f"{stand_ins}/{name}", "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\necho 'stand-in: not available in tests' >&2\nexit 1\n")
            os.chmod(f.name, 0o755)
        env = {**os.environ, "HOME": home, "PATH": f"{stand_ins}:{os.environ.get('PATH', '/usr/bin:/bin')}", "PYTHONDONTWRITEBYTECODE": "1",
               "TMPDIR": f"{home}/tmp", practice_lock.MARK: "1"}
        command = [sys.executable, f"{copy}/tests/{os.path.basename(sys.argv[0])}", *sys.argv[1:]]
        if not practice_lock.locked():  # locks don't nest
            command = practice_lock.command(command, [home])
        print("No owner's values on this Mac: the tests run with made-up ones, in a copy.", file=sys.stderr, flush=True)
        sys.exit(subprocess.run(command, cwd=copy, env=env).returncode)


with contextlib.suppress(ImportError):
    try:
        import at_home
    except SystemExit as e:
        if "(FileNotFoundError)" not in str(e):  # a file that is there and wrong stops the tests, as it stops everything
            raise
        with_made_up_values()
    except ImportError:
        if os.path.exists(f"{TOOLS}/at_home.py"):  # the whole repo, on a Mac without an owner; the listed files alone have none
            with_made_up_values()
        raise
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
    with contextlib.suppress(OSError, ValueError), open(os.path.expanduser("~/.config/gi/settings.json"), encoding="utf-8") as f:
        if json.load(f).get("me") != SETTINGS["me"]:  # the practice home, which every run by hand shares, starts with the owner's name
            made_up_settings(os.path.expanduser("~"), over=True)


def owners_settings():
    """The made-up settings with the owner's name and notes' folder, which `own` puts in the words: for this run alone, never in the home others share."""
    if THEIRS and os.path.exists(os.path.expanduser("~/.config/gi/settings.json")):
        folder = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        atexit.register(shutil.rmtree, folder, ignore_errors=True)
        made_up_settings(folder, over=True, **THEIRS)
        os.environ["GI_CONFIG"] = f"{folder}/.config/gi"


@contextlib.contextmanager
def stand_in(ts, family, name, *new, **how):
    """A stand-in for a function that a family in `commands/` and `task-session` both call: on both."""
    with mock.patch.object(ts, name, *new, **how) as it, mock.patch.object(getattr(ts, family), name, it):
        yield it


def task_session():
    """The text of `task-session`: its own file and the families of commands moved out of it (`commands/`)."""
    return "\n".join(open(p, encoding="utf-8").read() for p in [f"{ROOT}/bin/task-session", *sorted(glob.glob(f"{ROOT}/commands/*.py"))])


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
