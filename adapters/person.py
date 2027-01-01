"""Who is typing. A guard against an agent answering in the user's name, not a lock: whoever runs as the same user could get round it."""
import ctypes
import os
import sys

OTHERS = ("CODEX_THREAD_ID", "CURSOR_AGENT", "ANTIGRAVITY_CONVERSATION_ID", "GI_JOB")  # what other agents set for the commands they run, and a run of `gi`
HERDR = "/Herdr.app/Contents/MacOS/Herdr"  # it runs the panels; the terminals, and so all agents, are under `herdr-core`, a program of its own


DEVIN = ("CHISEL_SESSION_DB", "DEVIN_TRACEPARENT", "DEVIN_PROJECT_DIR")  # what Devin sets for its commands and hooks, beside AI_AGENT


def devin_marks():
    """Is a Devin session somewhere above this command?"""
    return os.environ.get("AI_AGENT", "").startswith("devin") or any(k in os.environ for k in DEVIN)


def devin():
    """Is it a Devin session's own command? Devin keeps an `AI_AGENT` and Claude's marks that it was started with, so those speak first."""
    named = os.environ.get("AI_AGENT", "")
    return named.startswith("devin") or "CLAUDECODE" not in os.environ and devin_marks()


def inside():
    """Is this command being run by a Claude or Devin session, not typed by a person?"""
    return "CLAUDECODE" in os.environ or devin_marks()


def agent():
    """Is any agent's session behind this command? For a press only the person may make, from a screen or a terminal."""
    return inside() or any(os.environ.get(k) for k in ("CLAUDE_CODE_SESSION_ID", *OTHERS))


def typed():
    """Surely a person at a keyboard: a terminal, and no Claude or Devin session."""
    return sys.stdin.isatty() and not inside()


def alone():
    """`typed`, and no session of any agent that marks its own: for what only the person may do."""
    return typed() and not any(os.environ.get(k) for k in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"))


def barred(proc="/proc"):
    """Is it run by Hermes Agent, or by one of its jobs? Those have no part in `gi` yet."""
    pid = os.getppid()
    while pid > 1:
        try:
            with open(f"{proc}/{pid}/cmdline", "rb") as f:
                if b"/.hermes/" in f.read():
                    return True
            with open(f"{proc}/{pid}/stat") as f:
                pid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return False
    return False


def panel():
    """Did a panel of Herdr's own window start this command? Then its output is drawn there."""
    if sys.platform != "darwin":
        return False
    path = ctypes.create_string_buffer(4096)
    try:
        n = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidpath(os.getppid(), path, len(path))
    except (OSError, AttributeError):
        return False
    return n > 0 and os.fsdecode(path.value).endswith(HERDR)


def place():
    """The way out this command's words take (`PLACES` in core/items.py). Who can't be told apart counts as another agent, but for one with a whole terminal of its own
    that names itself nowhere."""
    if any(os.environ.get(k) for k in OTHERS) or barred():
        return "agent"
    if inside() or os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "session"
    return "screen" if typed() and sys.stdout.isatty() or panel() else "agent"
