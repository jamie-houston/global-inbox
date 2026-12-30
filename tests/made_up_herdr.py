#!/usr/bin/env python3
"""Stands in for `hc` and `herdr-app` in a made-up home (tests/test_sessions_alone.mjs): a tab is a program started here, with a pipe as its
keyboard. Linked under both names. What it keeps is in ~/herdr: tN.json for each terminal, and tN.in, its keyboard."""
import json
import os
import signal
import subprocess
import sys
import time

HERE = os.path.expanduser("~/herdr")


def alive(t):
    try:
        with open(f"{HERE}/{t['address']}.over"):
            return False
    except OSError:
        pass
    try:
        os.kill(t["pid"], 0)
        return True
    except OSError:
        return False


def terminals():
    out = []
    for name in sorted(os.listdir(HERE)):
        if name.endswith(".json"):
            with open(f"{HERE}/{name}") as f:
                out.append(json.load(f))
    return [t for t in out if alive(t)]


def save(t):
    with open(f"{HERE}/{t['address']}.tmp", "w") as f:
        json.dump(t, f)
    os.replace(f"{HERE}/{t['address']}.tmp", f"{HERE}/{t['address']}.json")


def shown(t):
    return {"address": t["address"], "state": "live", "argv": t["argv"], "created_ms": t["created_ms"], "labels": t["labels"], "name": t["name"],
            "foreground": {"pid": t["pid"], "argv": [t.get("program", "claude")]}, "status": {"state": "idle"}}


def begin(argv, folder, name, labels, tab):
    address = f"t{sum(n.endswith('.in') for n in os.listdir(HERE)) + 1}"
    open(f"{HERE}/{address}.in", "w").close()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GI_", "CLAUDE"))}
    with open(f"{HERE}/{address}.out", "w") as out:
        run = subprocess.Popen(argv, cwd=folder, env={**env, "HC_TERMINAL_ID": address}, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
    ai = "devin" if "session_agent" in open(os.path.expanduser("~/.config/gi/settings.json")).read() else "claude"
    save({"address": address, "program": ai, "pid": run.pid, "argv": argv, "created_ms": time.time() * 1000, "labels": labels, "name": name, "tab": tab})
    return address


def hc(args):
    if args[0] == "run":  # hc run --bg --no-parent --json --name N --cwd F --label K=V PROGRAM …: a terminal without a tab
        given = dict(zip(args[4:10:2], args[5:10:2]))
        return {"address": begin(args[10:], given["--cwd"], given["--name"], dict([given["--label"].split("=", 1)]), False)}
    if args[0] == "ls":
        return {"terminals": [{"address": t["address"], "state": "live"} for t in terminals()]}
    t = next(t for t in terminals() if t["address"] == args[1])
    if args[0] == "get":
        return shown(t)
    if args[0] == "label":
        t["labels"].update(w.split("=", 1) for w in args[2:])
        save(t)
    if args[0] == "kill":
        os.kill(t["pid"], signal.SIGTERM)
        open(f"{HERE}/{t['address']}.over", "w").close()
    if args[0] == "send":
        with open(f"{HERE}/{t['address']}.in", "a") as f:
            f.write(json.dumps(args[2]) + "\n")
    return {}


def app(args):
    if args[0] == "ls":
        return {"spaces": [{"tabs": [{"id": f"tab-{t['address']}", "terminals": [{"terminal": t["address"], "pane": "p"}], "active": False} for t in terminals() if t["tab"]], "active": True}]}
    given = dict(zip((a.removeprefix("--") for a in args[2::2]), args[3::2]))
    if args[1] == "terminal.keep":
        save({**next(t for t in terminals() if t["address"] == given["terminal"]), "tab": True})
    if args[1] != "tab.new":
        return {}
    address = begin(json.loads(given["argv"]), given["folder"], given["name"], {}, True)
    return {"tab": f"tab-{address}", "terminal": address}


os.makedirs(HERE, exist_ok=True)
print(json.dumps((hc if os.path.basename(sys.argv[0]) == "hc" else app)(sys.argv[1:])))
