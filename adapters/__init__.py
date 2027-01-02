"""One file per outside thing. `agent(name)` gives `agent_NAME.py`, which has:
  MODEL, CANT_ENFORCE              which model, and what its own settings can't stop
  OPEN_ONLY                        True: it only gets tasks of projects marked open, and only when a person names it
  WAITS                            only if it has one: why it gets no real task until its name is in the settings' `cleared`
  SHELL                            True: it runs the `job` command; False: it writes job's file with its file tool
  ASKS_TESTS                       only if it has it: `job test` has tests run for it during a run. Its fence must let it read `told/` and not write it
  LOOKS_UP                         only if it has the web: it may do a task without code. `run` then has `lookup` and `sites`, the ones a person named
  answer(log)                      only if it can write no file then: what it ended with, a dict as in job's file, or None
  opened(log)                      with LOOKS_UP: the sites it opened
  SIGN_INS                         only if its fence lets it read its sign-in from a file, or keeps only its tools from it: those files. Never committed
  start(run) -> (argv, env, words for stdin)
  signed_out()                     only if the program says it: True if it is signed out, asked before a run that starts by itself
  ended(code, log) -> (is there room, why it stopped) for a run that wrote no ending
  resets(log)                      only if the program says it: when a plan that is out of room has room again, seconds since 1970, or None
  cost(log)                        only if the program says it: what the run cost in dollars at list price, or None
`store(settings, folder)` gives `store_KIND.py`'s Store, the list tasks also come from: name, read(), take(ref), note(ref, text),
tick(ref), and after a read `ticked`: the refs it says were ticked lately and aren't open.
`hub(settings, folder)` gives `hub_KIND.py`'s Hub, the machine that keeps a copy of the record: name, swap(batch) -> its reply, lines(machine) -> what it has
of the record and shows on its page, to compare; view(args) -> what `gi view` said there, for the phone's list; picture(name) -> the bytes of one that came with an answer from outside."""
import glob
import importlib
import os

HERE = os.path.dirname(os.path.realpath(__file__))


def agents():
    found = (os.path.basename(p)[len("agent_"):-3] for p in glob.glob(f"{HERE}/agent_*.py"))
    return sorted(n for n in found if n != "pretend" or "GI_PRETEND" in os.environ)


def agent(name):
    return importlib.import_module(f"adapters.agent_{name}") if name in agents() else None


def sign_ins():
    """(agent, file) for every sign-in file an agent here keeps."""
    return [(name, path) for name in agents() for path in getattr(agent(name), "SIGN_INS", ())]


def store(settings, folder):
    return importlib.import_module(f"adapters.store_{settings['kind']}").Store(settings, folder)


def hub(settings, folder):
    return importlib.import_module(f"adapters.hub_{settings['kind']}").Hub(settings, folder)
