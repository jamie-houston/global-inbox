#!/usr/bin/env python3
"""Nightly priority mirror. Cron, no LLM.

    rank-mirror.py [--dry-run]              the nightly run
    rank-mirror.py old [--dry-run]          only the Sunday pick of old tasks (also part of Sunday's run)
    rank-mirror.py doubles [--dry-run]      only the pick of double tasks (also part of the nightly run)
    rank-mirror.py important [--dry-run]    one-time, before the first run: every open undated p1/p2
                                            task (backlog included) gets `important`

The nightly run, in order:
  1. removes `pin` from tasks whose 3 days are over (a `pin` added by hand has no end and stays)
  2. records a start-by moved by hand in lead-edits.jsonl; that date is no longer Hermes's
  3. rot: a deadline before today rolls forward if the task's description has a line
     `cadence: weekly|monthly|quarterly|yearly`; otherwise one question card per deadline
     (hermes-asks.py). Recurring tasks are left alone.
  4. writes Todoist priority from rank: top 5 p1, next 10 p2, rest p3, backlog p4; changes only
  5. lets go of questions about tasks that are done or changed, and asks about two open tasks with the same
     name; on Sundays asks about old ones

capture / question / review / ask tasks are never touched. Nothing is deleted or closed.
Writes go through todoist-ops.py. Silent unless something failed (or --dry-run).
"""
import calendar
import importlib.util
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("todoist_ops", os.path.join(HERE, "todoist-ops.py"))
ops = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ops)
wn = ops.wn

SKIP = {"capture", "question", "review", "ask"}
TOP, NEXT = 5, 10
CADENCE = re.compile(r"^cadence:\s*(weekly|monthly|quarterly|yearly)\b", re.I | re.M)
MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}
RANK_LOG = f"{wn.VAULT}/_hermes/logs/rank.md"


def asks():
    """hermes-asks.py, beside this file."""
    spec = importlib.util.spec_from_file_location("hermes_asks", os.path.join(HERE, "hermes-asks.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.todoist, mod.dt_now = lambda: ops, ops.datetime  # the run's own reader and clock
    return mod


def sunday():
    return date.fromisoformat(ops.today()).weekday() == 6


def pick_old(token, dry, say):
    """Ask about the tasks that are old; hermes-asks.py says which those are and shows five cards at once."""
    hermes = asks()
    for t in hermes.old_ones(wn.open_tasks(token)):
        say(f"old {t['id']} {t['content']} (added {t['added_at'][:10]})")
        if not dry:
            hermes.add_task("old", t)
    return 0


def pick_doubles(token, dry, say):
    """Ask about two open tasks with the same name; hermes-asks.py says which those are."""
    hermes = asks()
    for a, b in hermes.doubles(wn.open_tasks(token)):
        say(f"double {a['id']} {b['id']} {a['content']} | {b['content']}")
        if not dry:
            hermes.add_double(a, b)
    return 0


def note(text):
    new = not os.path.exists(RANK_LOG)
    with open(RANK_LOG, "a", encoding="utf-8") as f:
        if new:
            f.write("# Rank log\n\nWritten by `rank-mirror.py`: rolled and asked deadlines.\n\n")
        f.write(f"- {datetime.now(ops.TZ).strftime('%Y-%m-%d %H:%M')} · {text}\n")


def open_tasks(token):
    return [t for t in wn.open_tasks(token)
            if not SKIP & set(t.get("labels", [])) and not wn.is_request(t)]


def next_deadline(end, cadence, today):
    """The first date in the series on or after today. Month ends clamp (the 31st → the last day of a shorter month)."""
    n, new = 0, end
    while new < today:
        n += 1
        if cadence == "weekly":
            new = end + timedelta(weeks=n)
        else:
            y, m = divmod(end.month - 1 + n * MONTHS[cadence], 12)
            y, m = end.year + y, m + 1
            new = date(y, m, min(end.day, calendar.monthrange(y, m)[1]))
    return new


def lapse_pin(t, token, dry, say):
    until = ops.load_rank().get(t["id"], {}).get("pin_until")
    if "pin" in t["labels"] and until and until < ops.today():
        say(f"unpin {t['id']} {t['content']} (ended {until})")
        if not dry:
            ops.op_pin(SimpleNamespace(cmd="unpin", task_id=t["id"], via="hermes"), token, False)


def record_drag(t, dry, say):
    state = ops.load_rank()
    old = state.get(t["id"], {}).get("wrote_due")
    due = t.get("due") or {}
    now = due["date"][:10] if due.get("date") else None
    if not old or now == old or due.get("is_recurring"):
        return
    say(f"moved by hand {t['id']} {t['content']}: {old} → {now or 'no date'}")
    if dry:
        return
    os.makedirs(os.path.dirname(ops.LEAD_EDITS), exist_ok=True)
    with open(ops.LEAD_EDITS, "a", encoding="utf-8") as f:
        f.write(json.dumps({"task_id": t["id"], "deadline": (t.get("deadline") or {}).get("date"),
                            "old": old, "new": now, "date": ops.today()}) + "\n")
    state[t["id"]]["wrote_due"] = None
    ops.save_rank(state)


def rot(t, token, dry, say):
    deadline = (t.get("deadline") or {}).get("date")
    due = t.get("due") or {}
    if not deadline or deadline >= ops.today() or due.get("is_recurring"):
        return
    end = date.fromisoformat(deadline)
    cadence = CADENCE.search(t.get("description") or "")
    if cadence:
        new = next_deadline(end, cadence[1].lower(), date.fromisoformat(ops.today()))
        lead = (end - date.fromisoformat(due["date"][:10])).days if due.get("date") else -1
        say(f"roll {t['id']} {t['content']}: {deadline} → {new}")
        if not dry:
            ops.op_deadline(SimpleNamespace(task_id=t["id"], date=new.isoformat(), via="hermes",
                                            lead=max(lead, ops.LEAD_DAYS)), token, False)
            note(f"rolled `{t['id']}` {t['content']}: {deadline} → {new} ({cadence[1].lower()})")
        return
    state = ops.load_rank()
    if state.get(t["id"], {}).get("asked") == deadline:
        return
    say(f"ask {t['id']} {t['content']}: deadline {deadline} passed")
    if dry:
        return
    asks().add_task("deadline", t)
    state = ops.load_rank()
    state.setdefault(t["id"], {})["asked"] = deadline
    ops.save_rank(state)
    note(f"asked about `{t['id']}` {t['content']}: deadline {deadline} passed")


def priorities(token):
    """{task id: the owner's p1-p4} for every task the mirror owns, with the tasks themselves."""
    today = ops.today()
    tasks = open_tasks(token)
    by_id = {t["id"]: t for t in tasks}

    def backlog(t):  # a step of a backlog task is backlog too
        while t:
            if "backlog" in t["labels"]:
                return True
            t = by_id.get(t.get("parent_id"))
        return False

    def waiting_on_someone(i):  # a follow-up that is not due yet cannot be picked
        return (i["context"] == "waiting" and not i["pinned"]
                and not any(d and d <= today for d in (i["due"], i["deadline"])))

    ranked = sorted((i for i in wn.todoist_items(token)
                     if i["id"][1:] in by_id and not backlog(by_id[i["id"][1:]]) and not waiting_on_someone(i)),
                    key=lambda i: (wn.rank(i, today), i["id"]))
    want = {t["id"]: 4 if backlog(t) else 3 for t in tasks}
    for n, i in enumerate(ranked[:TOP + NEXT]):
        want[i["id"][1:]] = 1 if n < TOP else 2
    return want, by_id


def run(token, dry, say):
    failed = 0

    def attempt(what, fn):
        nonlocal failed
        try:
            fn()
        except Exception as e:
            print(f"rank-mirror: {what} failed ({e})")
            failed = 1

    for t in open_tasks(token):
        for step in (lapse_pin, record_drag):
            attempt(f"{step.__name__} {t['id']}",
                    lambda: step(t, token, dry, say) if step is lapse_pin else step(t, dry, say))
    for t in open_tasks(token):  # re-read: unpinning changed labels
        attempt(f"rot {t['id']}", lambda: rot(t, token, dry, say))

    want, by_id = priorities(token)
    for tid, p in want.items():
        t = by_id[tid]
        if t["priority"] == 5 - p:  # the API numbers them backwards
            continue
        say(f"p{5 - t['priority']} → p{p} {tid} {t['content']}")
        if not dry:
            attempt(f"priority {tid}", lambda: ops.op_priority(
                SimpleNamespace(task_id=tid, p=p, via="hermes"), token, False))
    if not dry:
        attempt("asks", lambda: asks().refresh_tasks(wn.open_tasks(token)))
    attempt("double tasks", lambda: pick_doubles(token, dry, say))
    if sunday():
        attempt("old tasks", lambda: pick_old(token, dry, say))
    return failed


def mark_important(token, dry, say):
    failed = 0
    for t in open_tasks(token):
        if t["priority"] < 3 or t.get("due") or t.get("deadline") or "important" in t["labels"]:
            continue
        backlog = " (backlog)" if "backlog" in t["labels"] else ""
        say(f"p{5 - t['priority']} {t['id']} {t['content']}{backlog}")
        if not dry:
            try:
                ops.op_label(SimpleNamespace(task_id=t["id"], add=["important"], remove=[], via="hermes"),
                             token, False)
            except Exception as e:
                print(f"rank-mirror: important {t['id']} failed ({e})")
                failed = 1
    return failed


def main(argv):
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    if argv not in ([], ["important"], ["old"], ["doubles"]):
        print("usage: rank-mirror.py [important|old|doubles] [--dry-run]")
        return 2
    say = print if dry else lambda line: None
    token = wn.key()
    return {(): run, ("important",): mark_important, ("old",): pick_old, ("doubles",): pick_doubles}[tuple(argv)](token, dry, say)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
