"""Who is typing. A guard against an agent answering in the user's name, not a lock: whoever runs as the same user could get round it."""
import os
import sys


def inside():
    """Is this command being run by a Claude session, not typed by a person?"""
    return "CLAUDECODE" in os.environ


def typed():
    """Surely a person at a keyboard: a terminal, and no Claude session."""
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
