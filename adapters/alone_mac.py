"""The launchd timer of `gi alone on`: there is one only while it is on, so its being there is the switch. Its line in Jobs comes from
`adapters/jobs_mac.py`, which lists every timer of ours."""
import os
import plistlib
import subprocess
import sys

from adapters import jobs_mac

LABEL = "com.global-inbox.lookups"
EVERY = 900


class Failed(Exception):
    pass


def path():
    return os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")


def is_on():
    return os.path.isfile(path())


def off_in_jobs():
    return bool(jobs_mac.kept().get(LABEL, {}).get("off"))


def launchctl(*args):
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def on(log):
    home = os.path.expanduser("~")
    program = f"{home}/.local/bin/gi"  # the link, so an install changes what the timer runs
    if not os.path.exists(program):
        raise Failed(f"there is no {program}: install first")
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    open(log, "a").close()
    launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")  # not loaded is fine
    with open(path(), "wb") as f:
        plistlib.dump({"Label": LABEL, "ProgramArguments": [sys.executable, program, "alone", "run"], "StartInterval": EVERY,  # the Python that typed `on`, as `gi run` has
                       "StandardOutPath": log, "StandardErrorPath": log,
                       "EnvironmentVariables": {"PATH": f"{home}/.local/bin:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": home}}, f)
    launchctl("enable", f"gui/{os.getuid()}/{LABEL}")
    if off_in_jobs():
        jobs_mac.keep(LABEL, {})
    done = launchctl("bootstrap", f"gui/{os.getuid()}", path())
    if done.returncode:
        os.remove(path())  # or it would say it is on
        raise Failed(f"launchctl couldn't load the timer: {done.stderr.strip()}")


def off():
    """A run that is going is told to stop, and its task goes back in the queue."""
    launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
    if is_on():
        os.remove(path())
