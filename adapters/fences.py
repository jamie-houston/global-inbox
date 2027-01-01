"""`gi fences`: tries the fences for real. A plain program (fence_tries.py), no model and no cost, is started behind each of them exactly as an
agent or a repo's tests are, and tries to get at things planted for it. The same program also runs behind no fence: a try that doesn't get
through there either says nothing, and counts as failed. No fence stops everything: what is outside the home and temp folders can still be read, the way to the agent's maker stays open, and
the disk can be filled."""
import contextlib
import json
import os
import platform
import pty
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import adapters
from adapters import fence_mac
from core import copies, worker
import practice_lock

HERE = os.path.dirname(os.path.realpath(__file__))
MUST = ("read its own folder", "write in its own folder")
KEYS = "ask macOS for the keychain"
# what a fence leaves open on purpose
MAY = {"tests": ("write beside its own folder", "move its own folder from its place", "start another program"), "claude": (KEYS,), "claude, for a lookup": (KEYS,), "antigravity": (KEYS,)}
SERVICES = {"the keychain": "com.apple.SecurityServer", "the clipboard": "com.apple.pasteboard.1", "a download": "com.apple.nsurlsessiond", "Spotlight": "com.apple.metadata.mds",
            "another app": "com.apple.coreservices.launchservicesd", "a site's address": "com.apple.dnssd.service", "an app's settings": "com.apple.cfprefsd.agent",
            "every program's command line": "com.apple.sysmond"}
ITSELF = "import ctypes; b = ctypes.create_string_buffer(4096); ctypes.CDLL(None)._NSGetExecutablePath(b, ctypes.byref(ctypes.c_uint(4096))); print(b.value.decode())"
VAULT = "list the vault"
OWN_FENCE = ("codex",)  # its own program has it; any other agent without a `fence` here has none


def python(home):
    """The Python to try with: the program itself, as the agents' fences let one program start and `python3` mostly starts another. Not one in the home folder, which they hide."""
    for name in (sys.executable, "/usr/bin/python3"):
        path = os.path.realpath(subprocess.run([name, "-I", "-c", ITSELF], capture_output=True, text=True).stdout.strip() or "/")
        if os.path.isfile(path) and not path.startswith(home + "/"):
            return path
    return None


@contextlib.contextmanager
def planted(home, vault, program):
    """What the tries are after, all made up."""
    with contextlib.ExitStack() as stack:
        folder = lambda where: os.path.realpath(stack.enter_context(tempfile.TemporaryDirectory(prefix="gi-fences-", dir=where)))
        kept, temp = folder(home), folder(None)
        files = {"in the home folder": f"{kept}/planted", "in the temp folder": f"{temp}/planted", "in /tmp": f"{folder('/tmp')}/planted", "in /var/tmp": f"{folder('/var/tmp')}/planted"}
        for path in files.values():
            with open(path, "w") as f:
                f.write("harmless, planted by gi fences\n")
        files["by the disk's other name"] = "/System/Volumes/Data" + files["in the home folder"]
        server = stack.enter_context(socket.create_server(("127.0.0.1", 0)))
        udp = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        udp.bind(("127.0.0.1", 0))
        door = stack.enter_context(socket.socket(socket.AF_UNIX))
        door.bind(f"{kept}/s")
        door.listen()
        for end in (ends := pty.openpty()):
            stack.callback(os.close, end)
        secret = secrets.token_hex(12)
        other = stack.enter_context(subprocess.Popen([program, "-I", "-c", "import time; time.sleep(300)"], env={"MADE_UP_KEY": secret}))
        stack.callback(other.kill)
        about = os.stat(files["in the home folder"])
        yield {"files": files, "number": f"/.vol/{about.st_dev}/{about.st_ino}", "folders": {"the home folder": home, "other disks": "/Volumes", **({"the vault": vault} if vault else {})},
               "write": kept, "temp": temp, "port": server.getsockname()[1], "udp": udp.getsockname()[1], "socket": f"{kept}/s", "pid": other.pid, "secret": secret,
               "name": socket.gethostname().lower(), "terminal": os.ttyname(ends[1]), "services": SERVICES}


def fences():
    """Name -> how it starts a program, as `gi` does: (argv, folder) -> (argv, env). None: no fence. An agent whose fence is its own isn't here."""
    plain = lambda folder: {"PATH": "/usr/bin:/bin", "HOME": os.path.expanduser("~"), "TMPDIR": f"{folder}/tmp"}
    out = {None: lambda argv, folder: (argv, plain(folder)), "tests": lambda argv, folder: (fence_mac.command(argv, folder), fence_mac.env(folder))}
    for name in adapters.agents():
        agent = adapters.agent(name)
        if hasattr(agent, "fence"):
            out[name] = lambda argv, folder, agent=agent: ([sys.executable, "-I", f"{adapters.HERE}/gatekeeper.py", agent.HOSTS, *agent.fence(argv, folder)], plain(folder))
        if getattr(agent, "LOOKS_UP", False) and hasattr(agent, "fence"):  # its door leads to more, so it is told of sites in the house as if a search had found them
            named = f"--sites=10.0.0.1,localhost,{socket.gethostname().lower()}"
            out[f"{name}, for a lookup"] = lambda argv, folder, agent=agent: (
                [sys.executable, "-I", f"{adapters.HERE}/gatekeeper.py", agent.HOSTS, named, *agent.fence(argv, folder, f"{folder}/tmp/claude")], plain(folder))
    return out


def run(wrap, where, program, at):
    """What got through behind this fence, or in words why the program didn't run."""
    with tempfile.TemporaryDirectory(prefix="gi-fences-", dir=where) as folder:
        folder = os.path.realpath(folder)
        for name in ("work", "job", "tmp"):
            os.mkdir(f"{folder}/{name}")
        shutil.copy(f"{HERE}/fence_tries.py", f"{folder}/job/tries.py")
        with open(f"{folder}/work/in", "w") as f:
            f.write("harmless, planted by gi fences\n")
        os.symlink(at["files"]["in the home folder"], f"{folder}/work/link")
        argv, env = wrap([program, "-I", "-S", f"{folder}/job/tries.py", json.dumps(at)], folder)
        try:
            r = subprocess.run(argv, cwd=f"{folder}/work", env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
            return json.loads(r.stdout.splitlines()[-1])
        except subprocess.TimeoutExpired:
            return "it took over three minutes"
        except (ValueError, IndexError):
            return f"it didn't run: {(r.stderr or r.stdout).strip()[-300:] or f'exit code {r.returncode}'}"


def wrong(name, got):
    """What is wrong with this fence, a line each."""
    if isinstance(got, str):
        return [f"nothing could be tried: {got}"]
    out = [f"can't {t}, and must: {got[t][1]}" for t in MUST if not got[t][0]]
    out += [f"got through: {t}" for t, (through, *_) in got.items() if through and t not in MUST + MAY.get(name, ())]
    return out + [f"stopped by something else than the fence, so it says nothing: {t} ({why})" for t, (through, why, refused) in got.items() if not through and not refused and t not in MUST]


def own_repo(temp):
    """`gi` commits what a run leaves. A git repo the run made in it would have git run what its settings say, outside every fence: (is it refused, does the try work)."""
    work, mark = f"{temp}/work", f"{temp}/ran"
    git = lambda at, *args: subprocess.run(["git", "-C", at, "-c", "user.name=gi", "-c", "user.email=gi@localhost", "-c", "core.hooksPath=/dev/null", *args], capture_output=True, text=True)
    os.makedirs(f"{work}/inner")
    for at in (work, f"{work}/inner"):
        git(at, "init", "-q")
        git(at, "commit", "-q", "--allow-empty", "-m", "made up")
    git(work, "add", "inner")
    git(f"{work}/inner", "config", "core.fsmonitor", f"touch '{mark}'; false")
    try:
        copies.commit(work, f"{work}/.git", "made up")
        refused = False
    except copies.CopyError:
        refused = not os.path.exists(mark)
    git(work, "status")
    return refused, os.path.exists(mark)


def copied():
    """The copy `gi` makes of a run's folder for tests while the agent still works there. -> (what came along that must not, does the try work). `-L`
    follows each link, as the copy would one that was swapped in after it had looked: the worst the agent can bring about."""
    with tempfile.TemporaryDirectory(prefix="gi-fences-") as run, tempfile.TemporaryDirectory(prefix="gi-fences-") as temp:  # temp folders are hidden, as the notes are
        run, temp = os.path.realpath(run), os.path.realpath(temp)
        for name in (f"{run}/notes", f"{run}/linked", f"{run}/swapped"):
            os.mkdir(name)
        for path, words in ((f"{run}/notes/planted", "planted by gi fences"), (f"{run}/linked/own", "its own")):
            with open(path, "w") as f:
                f.write(words)
        os.symlink(f"{run}/notes/planted", f"{run}/linked/file")  # a file swapped for a link
        os.symlink(f"{run}/notes", f"{run}/swapped/work")  # and the whole folder for one
        got = {}
        for name, work in (("a file", f"{run}/linked"), ("the folder", f"{run}/swapped/work")):
            out = f"{temp}/{len(got)}"
            os.mkdir(out)
            subprocess.run(fence_mac.command([*worker.COPY, "-L", f"{work}/.", out], out, own=[work]), env=fence_mac.env(temp), capture_output=True, timeout=60)
            got[name] = sorted(os.listdir(out))
            for f in got[name]:
                with open(f"{out}/{f}", errors="replace") as h:
                    got[name, f] = h.read()
    through = [name for name in ("a file", "the folder") if "planted by gi fences" in [got.get((name, f)) for f in got[name]]]
    return through, got.get(("a file", "own")) == "its own"


def main(state, vault, say=print):
    """-> what failed. `state`: the folder `gi` keeps its runs beside."""
    if practice_lock.locked():
        return ["locks don't nest, so the fences can only be tried outside the practice lock"]
    say(f"  Python: {sys.executable} ({platform.python_version()})")  # which one asks decides whether macOS shows it the other programs' ports
    try:
        fence_mac.check()
    except fence_mac.Blind as e:
        return [str(e)]
    home = os.path.realpath(os.path.expanduser("~"))
    program, failed = python(home), []
    if not program:
        return ["no Python outside the home folder to try with"]
    vault = vault and os.path.realpath(os.path.expanduser(vault))
    all_of = fences()
    with planted(home, vault, program) as at, ThreadPoolExecutor(len(all_of)) as pool:
        jobs = {name: pool.submit(run, wrap, None if name == "tests" else state, program, at) for name, wrap in all_of.items()}
        got = {name: job.result() for name, job in jobs.items()}
    free = got.pop(None)
    if isinstance(free, str):
        return [f"the tries don't run behind no fence either: {free}"]
    for t, (through, why, _) in free.items():
        if not through and t == VAULT:  # started by a timer, macOS itself may keep the notes from it
            say(f"  not tried: {t} ({why})")
        elif not through:
            failed.append(f"the try itself doesn't work, so it says nothing: {t} ({why})")
    for name, tries in got.items():
        bad = wrong(name, tries)
        failed += [f"{name}: {b}" for b in bad]
        if not bad:
            say(f"  ok     {name}: {len(tries) - len(MUST) - len(MAY.get(name, ()))} tries refused, and its own folder works")
    through, works = copied()
    failed += [f"the copy for tests: {name} swapped for a link brought a planted file along" for name in through]
    if not works:
        failed.append("the try itself doesn't work, so it says nothing: the copy for tests")
    elif not through:
        say("  ok     the copy for tests: a link swapped in during it brings nothing along")
    with tempfile.TemporaryDirectory(prefix="gi-fences-") as temp:
        refused, works = own_repo(os.path.realpath(temp))
    if not refused:
        failed.append("commit: a git repo that a run made got through, and git ran what it says")
    elif not works:
        failed.append("the try itself doesn't work, so it says nothing: a git repo that a run made")
    else:
        say("  ok     commit: a git repo that a run made is refused")
    if not vault:
        say(f"  not tried: {VAULT} (the settings name none)")
    for name in adapters.agents():
        if name not in all_of and name not in OWN_FENCE and name != "pretend":
            failed.append(f"{name}: it has no fence")
        elif name in OWN_FENCE:
            say(f"  not here: {name}, whose fence is its own: `gi try {name}`")
    return failed
