"""Lookups that start by themselves: the limits, and what is tried before the day's first run. Only the timer's
`gi alone run` comes here. What counts the runs is the record: a run is the timer's if the worker line before it says so."""
import json
import os
import subprocess
import sys
import time

RUNS_A_DAY = 5
CANTS_IN_A_ROW = 2
TRIED = 600  # seconds `gi fences` or `gi try` may take
WORKER = ("worker", "job")
STOPPED = "Lookups by themselves stopped for today"
FENCES = "The check of the fences failed, so no lookup starts by itself today. Type `gi fences` to see why."
SIGNED_OUT = "{agent} is signed out, so no lookup starts by itself today. Sign it in again, then `gi alone on` for lookups to go on today."
TRY = "{agent} changed and didn't pass `gi try`, so no lookup starts by itself today. Type `gi try {agent}` to see why."
CANTS = f"{CANTS_IN_A_ROW} lookups in a row couldn't be done, so no more start by themselves today. Their cards say why."


def today():
    return time.strftime("%Y-%m-%d")


def read(folder):
    """`since`: the record's last line when it was turned on. `stopped`, `fenced`: the day. `build`: the agent's program that passed."""
    try:
        with open(f"{folder}/alone.json", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write(folder, data):
    with open(f"{folder}/alone.json.new", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(f"{folder}/alone.json.new", f"{folder}/alone.json")


def runs(events):
    """Today's runs that the timer started: (how many, how each ended as [(line number, how)])."""
    by, mine, ends, day = None, set(), [], today()
    for e in events:
        if e["ev"] == "worker":
            by = e.get("by")
        elif e["ev"] == "started" and by == "timer" and e["ts"][:10] == day:
            mine.add(e["run"])
        elif e["ev"] == "ended" and e.get("run") in mine:
            ends.append((e["n"], e["how"]))
    return len(mine), ends


def two_cants(record):
    since = read(record.folder).get("since", 0)
    last = [how for n, how in runs(record.refresh().events)[1] if n > since][-CANTS_IN_A_ROW:]
    return last == ["cant"] * CANTS_IN_A_ROW


def stop(record, routes, me, why):
    """No more today, and a card that says why. It is on a task of its own that no agent ever gets, so closing it ticks nothing."""
    with record.alone():
        state = record.state()
        if not any(c["text"] == why for c in state.open_cards()):
            name = state.new_name()
            record.add(record.message("task", WORKER, WORKER, STOPPED, name, attrs={"project": "", "notice": True}, routes=routes.version),
                       record.message("alert", WORKER, (me, "person"), why, name, choices=["close"], routes=routes.version))
    write(record.folder, {**read(record.folder), "stopped": today()})  # after the card: cut off between the two, the next turn says it again, and no day is lost in silence


def over(record, why):
    """It isn't so any more: its card goes by itself."""
    with record.alone():
        state = record.state()
        for c in state.open_cards():
            if c["kind"] == "alert" and c["text"] == why:
                record.add(*record.closing(state.tasks[c["task"]], False))


def ask(program, *args):
    """A `gi` command of its own: (exit code, what it printed)."""
    try:
        r = subprocess.run([sys.executable, program, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TRIED)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    print(r.stdout + r.stderr, end="", flush=True)
    return r.returncode, r.stdout + r.stderr


def check(folder, program, agent, build, signed_out):
    """Before every run: is the agent signed in. Before the day's first: the fences, and `gi try` if the agent's program changed. None: go on. "": not now. Else why not today."""
    if signed_out():  # such a run ends as "no room": it would go again at every turn, and no card would say why
        return SIGNED_OUT.format(agent=agent)
    data = read(folder)
    new = data.get("build", "") != build
    if data.get("fenced") == today() and not new:
        return None
    if ask(program, "fences")[0]:
        return FENCES
    if new:
        code, said = ask(program, "try", agent)
        if "can't run now" in said:  # no room, or no network: this says nothing about it
            return ""
        if code:
            return TRY.format(agent=agent)
    write(folder, {**data, "fenced": today(), "build": build})
    return None
