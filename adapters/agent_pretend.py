"""A pretend agent for the tests: runs the script named in GI_PRETEND. Listed only when that is set. It is not fenced."""
import os
import sys

MODEL = "script"
OPEN_ONLY = "GI_PRETEND_OPEN_ONLY" in os.environ
WAITS = os.environ.get("GI_PRETEND_WAITS")
SHELL = True
ASKS_TESTS = True
LOOKS_UP = True
CANT_ENFORCE = "everything"
SIGN_INS = tuple(filter(None, [os.environ.get("GI_PRETEND_SIGN_IN")]))


def build():
    return os.environ.get("GI_PRETEND_BUILD", "")


def start(run):
    return [sys.executable, os.environ["GI_PRETEND"]], dict(os.environ), "Run `job task`."


def cost(log):
    from adapters import agent_claude  # a pretend run says its cost as Claude does
    return agent_claude.cost(log)


def opened(log):
    from adapters import agent_claude
    return agent_claude.opened(log)


def resets(log):
    said = log.partition("back at ")[2].split()
    return float(said[0]) if said else None


def ended(code, log):
    if "GI_PRETEND_ENDS_AS_CLAUDE" in os.environ:
        from adapters import agent_claude
        return agent_claude.ended(code, log)
    return "no room" not in log, f"Exit code {code}. Its last words: {log.strip()[-500:] or 'none'}"
