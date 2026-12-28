"""The Mac's own jobs, for the list of jobs: the launchd agents `global-inbox timer on` writes, with when they run and how
they ended. Their words are here and not beside that command, so that a copy without it can show its own too. Where there are no such agents
there is nothing to say."""
import glob
import os
import plistlib
import re
import subprocess

LABEL = "com.global-inbox."
ABOUT = {"com.global-inbox.check": ("Nightly check", "Is everything installed right, and do Mac, Hermes and phone agree?", "An alert if not"),
         "com.global-inbox.cost-facts": ("What Claude cost", "A week of Claude sessions, priced.", "The weekly check-in"),
         "com.global-inbox.sync": ("To Hermes and back", "Carries your cards, answers and topics.", ""),
         "com.global-inbox.look": ("Which sessions work", "Keeps the state of sessions right with Overview closed.", "")}


def when(agent):
    """As a cron line, which the screens put in words."""
    if "StartInterval" in agent:
        return f"*/{max(agent['StartInterval'] // 60, 1)} * * * *"
    at = agent.get("StartCalendarInterval") or {}
    return f"{at.get('Minute', 0)} {at.get('Hour', '*')} * * {at.get('Weekday', '*')}"


def listing(folder=None, run=subprocess.run):
    """The same fields as Hermes's jobs have (`hermes/jobslist.py`). `last`: when its log was last written, where it has one."""
    out = []
    for path in sorted(glob.glob(f"{folder or os.path.expanduser('~/Library/LaunchAgents')}/{LABEL}*.plist")):
        try:
            with open(path, "rb") as f:
                agent = plistlib.load(f)
            name = agent["Label"].removeprefix(LABEL)
            got = run(["launchctl", "print", f"gui/{os.getuid()}/{agent['Label']}"], capture_output=True, text=True, timeout=5)
        except (OSError, ValueError, KeyError, plistlib.InvalidFileException, subprocess.TimeoutExpired):
            continue
        code = re.search(r"last exit code = (-?\d+)", got.stdout)
        log = agent.get("StandardOutPath", os.devnull)
        last = int(os.path.getmtime(log)) if log != os.devnull and os.path.isfile(log) and code else None
        error = ("launchd doesn't run it" if got.returncode else f"exit code {code[1]}" if code and code[1] != "0" else
                 "stopped before it was done" if not code and "(never exited)" not in got.stdout else "")  # killed: launchd names no exit code
        status = "failed" if error else "ok" if code else "new"
        said, what, result = ABOUT.get(agent["Label"], (name, "no description yet", ""))
        out.append({"id": f"mac-{name}", "name": said, "group": "mac", "what": what, "result": result, "link": "", "when": when(agent), "last": last,
                    "status": status, "error": error, "ai": False, "cost": None})
    return out
