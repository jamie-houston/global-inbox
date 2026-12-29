#!/usr/bin/env python3
"""Single write path into Todoist for Claude Code sessions and Hermes.

The Todoist token lives only on this container. Anything that wants to create or change a
task calls this script (Claude Code over ssh, Hermes directly), so the labelling rules are
enforced in one place and every write is logged. Reading and `done` stay in what-now.py.

    todoist-ops.py create  --title T --area AREA --context CTX --minutes N --via WHO
                           [--priority 1-4] [--due DATE|STRING | --backlog] [--label L] [--note REL] [--description D]
    todoist-ops.py step    TASK_ID --title T --via WHO   (a sub-task; inherits the parent's labels and dates)
    todoist-ops.py file    TASK_ID --title T --area AREA --context CTX --minutes N --via WHO
                           [--priority 1-4] [--due DATE|STRING] [--reminder] [--label L] [--note REL] [--description D]
    todoist-ops.py reminder TASK_ID --via WHO     (an absolute reminder at the task's due time)
    todoist-ops.py area    TASK_ID AREA --via WHO  (move to that area's project, top level)
    todoist-ops.py promote ID [ID ...] --via WHO [--priority 1-4] [--due DATE|STRING]
    todoist-ops.py due     TASK_ID DATE|STRING|none --via WHO
    todoist-ops.py priority TASK_ID 1-4 --via WHO
    todoist-ops.py edit    TASK_ID [--title T] [--description D] --via WHO
    todoist-ops.py label   TASK_ID [--add L ...] [--remove L ...] --via WHO
    todoist-ops.py move    ID todo|doing|waiting --via WHO   (dashboard Board)
    todoist-ops.py close   TASK_ID [--due-was DATE] --via WHO   (reviewlib: a Review's list emptied; --due-was: the phone's Done on a recurring task)
    todoist-ops.py reopen  TASK_ID --via WHO
    todoist-ops.py demote  TASK_ID [TASK_ID ...] [--plain] --via WHO
    todoist-ops.py wait    TASK_ID DATE --via WHO   (waiting until then)
    todoist-ops.py set     TASK_ID due|context VALUE --via WHO  
    todoist-ops.py deadline TASK_ID DATE|none [--lead DAYS] --via WHO
    todoist-ops.py pin|unpin TASK_ID --via WHO
    todoist-ops.py snooze  TASK_ID UNTIL|none --via WHO   (UNTIL: ms since 1970; Todoist isn't touched)
    todoist-ops.py snoozes JSON --via WHO   (what a Mac kept, tasks and mail; prints the whole list)
    todoist-ops.py request TASK_ID do-it|not-now|done|cant --via WHO   (a family request)
    todoist-ops.py labels                          (read-only: the account's label names; the Mac's `check`)
    (all the others: [--dry-run])

`--via` is claude | hermes | chat | dashboard | voice and becomes the `via-*` label. Priority
is the owner's p1-p4 (p1 = most important); Todoist's API numbers it the other way round.

Backlog lives in Todoist : an undated task in its area's `Backlog` section,
labelled `backlog`. `create --backlog` files one there (and refuses `--due`: dated is never backlog).

`promote t<id>` on a backlog task drops the `backlog` label and moves it out of the Backlog section,
applying --priority / --due. Same task, same id.
`promote b<id>` (a vault backlog line, while there are any) creates the task from the line (area, context,
time, priority, project label and `#topic` labels come from the note and the line — format in
tasklines.py), and only after Todoist has accepted it marks the line
`- [>] <line> → in Todoist YYYY-MM-DD`. A failed create leaves the line open.

`demote` is the reverse: it adds `backlog`, moves the task into its area's Backlog section and clears
its date. The task stays open. (Before, it closed the task with `moved-to-backlog`;
task-completion-sweep.py still skips that label for the old ones.)

`file` is drain-capture's: a capture stays a task. It moves the task to the area, sets the title, labels,
priority and due like `create`, keeps its `via-*` label (adds `via-WHO` if it has none) and adds `filed-hermes`;
`--reminder` adds an absolute reminder at the due time. The `capture` label comes off last, so a failure leaves it
on for the next drain to retry.

`deadline` sets Todoist's deadline (the real one) and the due date, which is the start-by: DATE minus
--lead days (default 7), never before today. `none` clears both; recurring tasks are refused. `pin` adds the `pin` label
for 3 days. Both keep their state in ~/.hermes/state/rank.json. If the due date no longer
matches the start-by Hermes wrote, someone moved it: without --lead it stays, and the move is added
to lead-edits.jsonl. `create` / `promote` at p1 or p2 with no due date also add `important`.

Output is one JSON object per op on stdout; exit code 1 if any op failed. Each successful
write appends a line to _hermes/logs/todoist-ops.md. Never reads private/.
"""
import argparse
import fcntl
import importlib.util
import json
import os
import re
import sys
import urllib.parse
import uuid
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("what_now", os.path.join(HERE, "what-now.py"))
wn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wn)

TZ = wn.TZ
VIA = ("claude", "hermes", "chat", "dashboard", "voice")
AREA_IDS = {area: pid for pid, area in wn.AREAS.items()}
LOG = f"{wn.VAULT}/_hermes/logs/todoist-ops.md"
RANK_STATE = os.environ.get("RANK_STATE", "/home/hermes/.hermes/state/rank.json")
LEAD_EDITS = os.path.join(os.path.dirname(RANK_STATE), "lead-edits.jsonl")
LEAD_DAYS = 7
PIN_DAYS = 3
PLACES = ("home", "errands", "phone", "computer", "driving", "online")  # core/one_view.py has the same, and a test compares them


def today():
    return datetime.now(TZ).date().isoformat()


def log(via, text):
    new = not os.path.exists(LOG)
    with open(LOG, "a", encoding="utf-8") as f:
        if new:
            f.write("# Todoist ops log\n\nWritten by `todoist-ops.py` — the single write path into Todoist.\n\n")
        f.write(f"- {datetime.now(TZ).strftime('%Y-%m-%d %H:%M')} · {via} · {text}\n")


def load_rank():
    if not os.path.exists(RANK_STATE):
        return {}
    with open(RANK_STATE, encoding="utf-8") as f:
        return json.load(f)


def save_rank(state):
    os.makedirs(os.path.dirname(RANK_STATE), exist_ok=True)
    with open(RANK_STATE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    os.replace(RANK_STATE + ".tmp", RANK_STATE)


def api_priority(p):
    if p not in (1, 2, 3, 4):
        raise ValueError("priority must be 1-4 (p1 = most important)")
    return 5 - p


def set_due(body, due):
    """A YYYY-MM-DD becomes due_date; anything else is Todoist natural language."""
    if len(due) == 10 and due[4] == "-" and due[7] == "-":
        body["due_date"] = due
    else:
        body["due_string"] = due


def build_body(via, title, area, context, minutes, priority, due=None, extra=(), note=None, description=""):
    if area not in AREA_IDS:
        raise ValueError(f"area must be one of {', '.join(AREA_IDS)}")
    if context not in wn.CONTEXTS:
        raise ValueError(f"context must be one of {', '.join(wn.CONTEXTS)}")
    if f"m.{minutes}" not in wn.MINUTES:
        raise ValueError(f"minutes must be one of {', '.join(str(v) for v in wn.MINUTES.values())}")
    labels = [context, f"m.{minutes}", f"via-{via}"]
    labels += [l for l in dict.fromkeys(extra) if l not in labels]  # project label + #topics, deduped
    if note:
        link = f"obsidian://open?vault={wn.private_settings.need('vault_name')}&file=" + urllib.parse.quote(note, safe="")
        description = f"{description}\n{link}".strip()
    body = {"content": title, "project_id": AREA_IDS[area], "labels": labels,
            "priority": api_priority(priority), "description": description}
    if due:
        set_due(body, due)
    return body


def op_create(a, token, dry):
    if a.backlog and a.due:
        raise ValueError("a dated item is never backlog: drop --backlog or --due")
    extra = ([a.label] if a.label else []) + (["backlog"] if a.backlog else [])
    body = build_body(a.via, a.title, a.area, a.context, a.minutes, a.priority,
                       a.due, extra, a.note, a.description or "")
    if a.priority in (1, 2) and not a.due:
        body["labels"].append("important")
    if a.backlog:
        body["section_id"] = wn.BACKLOG_SECTIONS[a.area]
    if dry:
        return {"op": "create", "dry_run": True, "body": body}
    t = wn.http(f"{wn.TODOIST}/tasks", token, body)
    log(a.via, f"create `{t['id']}` {a.title} ({a.area}{', backlog' if a.backlog else ''})")
    return {"op": "create", "task_id": t["id"], "title": a.title, "labels": body["labels"]}


def add_reminder(tid, task, token):
    """An absolute reminder at the task's due time; same sync command as capture-fast.py."""
    due = (task.get("due") or {}).get("date") or ""
    if "T" not in due:
        raise ValueError(f"task {tid} has no due time ({due or 'no date'}); a reminder needs one")
    cmd = str(uuid.uuid4())
    form = urllib.parse.urlencode({"commands": json.dumps([{
        "type": "reminder_add", "uuid": cmd, "temp_id": str(uuid.uuid4()),
        "args": {"item_id": tid, "type": "absolute", "due": {"date": due, "timezone": TZ.key}}}])}).encode()
    status = wn.http(f"{wn.TODOIST}/sync", token, form=form)["sync_status"].get(cmd)
    if status != "ok":
        raise ValueError(f"reminder_add failed: {status}")
    return due


def op_file(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    if a.reminder and not a.due:
        raise ValueError("--reminder needs --due")
    body = build_body(a.via, a.title, a.area, a.context, a.minutes, a.priority, a.due,
                      [a.label] if a.label else [], a.note, a.description or t.get("description") or "")
    keep = [l for l in t["labels"] if l != "capture"]
    new = [l for l in body["labels"] if not (l.startswith("via-") and any(k.startswith("via-") for k in keep))]
    labels = keep + [l for l in new + ["filed-hermes"] if l not in keep]
    if a.priority in (1, 2) and not a.due and "important" not in labels:
        labels.append("important")
    project = body.pop("project_id")
    body["labels"] = labels + ["capture"]  # off last
    if dry:
        return {"op": "file", "dry_run": True, "task_id": tid, "project_id": project, "body": {**body, "labels": labels},
                "reminder": a.reminder}
    if t["project_id"] != project or t.get("section_id"):
        wn.http(f"{wn.TODOIST}/tasks/{tid}/move", token, {"project_id": project})
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token, body)
    at = add_reminder(tid, t, token) if a.reminder else None
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token, {"labels": labels})
    due = (t.get("due") or {}).get("date")
    log(a.via, f"file `{tid}` {a.title} ({a.area}{', due ' + due if due else ''}{', reminder' if at else ''})")
    return {"op": "file", "task_id": tid, "title": a.title, "labels": t["labels"], "due": due, "reminder": at}


def op_reminder(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    if dry:
        return {"op": "reminder", "dry_run": True, "task_id": tid, "due": (t.get("due") or {}).get("date")}
    at = add_reminder(tid, t, token)
    log(a.via, f"reminder `{tid}` {t['content']} at {at}")
    return {"op": "reminder", "task_id": tid, "title": t["content"], "at": at}


def op_area(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    if a.area not in AREA_IDS:
        raise ValueError(f"area must be one of {', '.join(AREA_IDS)}")
    if dry:
        return {"op": "area", "dry_run": True, "task_id": tid, "project_id": AREA_IDS[a.area]}
    wn.http(f"{wn.TODOIST}/tasks/{tid}/move", token, {"project_id": AREA_IDS[a.area]})
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    log(a.via, f"area `{tid}` {t['content']} → {a.area}")
    return {"op": "area", "task_id": tid, "title": t["content"], "area": a.area}


def op_step(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    body = {"content": a.title, "parent_id": tid, "labels": [f"via-{a.via}"]}
    if dry:
        return {"op": "step", "dry_run": True, "body": body}
    t = wn.http(f"{wn.TODOIST}/tasks", token, body)
    log(a.via, f"step `{t['id']}` {a.title} (under `{tid}`)")
    return {"op": "step", "task_id": t["id"], "parent_id": tid, "title": a.title}


def op_promote_task(iid, a, token, dry):
    """A Todoist backlog task becomes a working task: label off, out of the Backlog section."""
    tid = iid[1:]
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    if "backlog" not in t["labels"]:
        raise ValueError(f"{iid}: not a backlog task (no `backlog` label)")
    labels = [l for l in t["labels"] if l != "backlog"]
    labels += [l for l in getattr(a, "add_labels", []) if l not in labels]
    if a.priority in (1, 2) and not (a.due or t.get("due")) and "important" not in labels:
        labels.append("important")
    body = {"labels": labels}
    if a.priority:
        body["priority"] = api_priority(a.priority)
    if a.due:
        set_due(body, a.due)
    if dry:
        return {"op": "promote", "dry_run": True, "task_id": tid, "body": body}
    if t.get("section_id"):  # back to the project's top level
        wn.http(f"{wn.TODOIST}/tasks/{tid}/move", token, {"project_id": t["project_id"]})
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token, body)
    log(a.via, f"promote `{tid}` {t['content']} (backlog → working)")
    return {"op": "promote", "task_id": tid, "title": t["content"], "labels": t["labels"]}


def op_promote(iid, a, token, dry):
    if not iid.startswith("t"):
        raise LookupError(f"{iid}: not a Todoist id (vault backlog lines moved to Todoist)")
    return op_promote_task(iid, a, token, dry)


def op_due(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id  # /now ids are "t" + Todoist id
    body = {"due_string": "no date"} if a.due.lower() in ("none", "no date") else {}
    if not body:
        set_due(body, a.due)
    if dry:
        return {"op": "due", "dry_run": True, "task_id": tid, "body": body}
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token, body)
    now = (t.get("due") or {}).get("date")
    log(a.via, f"due `{tid}` {t['content']} → {now or 'no date'}")
    return {"op": "due", "task_id": tid, "title": t["content"], "due": now}


def op_priority(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    body = {"priority": 5 - a.p}  # The owner's p1 = Todoist API 4
    if dry:
        return {"op": "priority", "dry_run": True, "task_id": tid, "body": body}
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token, body)
    log(a.via, f"priority `{tid}` {t['content']} → p{5 - t['priority']}")
    return {"op": "priority", "task_id": tid, "title": t["content"], "priority": f"p{5 - t['priority']}"}


def op_edit(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    body = {k: v for k, v in (("content", a.title), ("description", a.description)) if v is not None}
    line = getattr(a, "append", None)
    if line:
        old = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)["description"]
        body["description"] = "\n\n".join(p for p in (old, line) if p)
    if not body:
        raise ValueError("edit needs --title, --description or --append")
    if dry:
        return {"op": "edit", "dry_run": True, "task_id": tid, "body": body}
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token, body)
    log(a.via, f"edit `{tid}` {t['content']} ({', '.join(body)})")
    return {"op": "edit", "task_id": tid, "title": t["content"], "changed": list(body)}


def op_label(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    if not (a.add or a.remove):
        raise ValueError("label needs --add and/or --remove")
    old = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)["labels"]
    labels = [l for l in old if l not in a.remove]
    labels += [l for l in dict.fromkeys(a.add) if l not in labels]
    if dry:
        return {"op": "label", "dry_run": True, "task_id": tid, "labels": labels}
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token, {"labels": labels})
    log(a.via, f"label `{tid}` {t['content']} → {', '.join(t['labels'])}")
    return {"op": "label", "task_id": tid, "title": t["content"], "labels": t["labels"]}


def op_labels(a, token, dry):
    """Read only: every label name the account has. Nothing is written or logged."""
    names, cursor = [], None
    while True:
        q = {"limit": 200, **({"cursor": cursor} if cursor else {})}
        r = wn.http(f"{wn.TODOIST}/labels?{urllib.parse.urlencode(q)}", token)
        names += [l["name"] for l in r["results"]]
        cursor = r.get("next_cursor")
        if not cursor:
            return {"op": "labels", "labels": sorted(names)}


def op_close(a, token, dry, verb="close"):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    was = getattr(a, "due_was", None)
    if was:  # a recurring task: closed only for the date that was seen, so a press sent twice can't close two
        t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
        if t.get("checked"):
            return {"op": verb, "task_id": tid, "already": True}
        due = t.get("due") or {}
        if due.get("is_recurring") and (due.get("date") or "")[:10] != was:  # a sub-task repeats with its parent, and can't be closed twice
            raise ValueError("its date has changed, so nothing was closed")
    if dry:
        return {"op": verb, "dry_run": True, "task_id": tid}
    wn.http(f"{wn.TODOIST}/tasks/{tid}/{verb}", token, {})
    log(a.via, f"{verb} `{tid}`")
    return {"op": verb, "task_id": tid}


def op_reopen(a, token, dry):
    return op_close(a, token, dry, "reopen")


def op_demote(task_id, a, token, dry):
    tid = task_id[1:] if task_id.startswith("t") else task_id
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    if getattr(a, "plain", False) and (t.get("due") or "doing" in t["labels"] or t.get("parent_id")):
        raise ValueError("it has a date, is in progress or is a step of another task, so it is left as it is")
    area = wn.AREAS.get(t["project_id"])
    if not area:
        raise ValueError(f"{tid}: not in an area project, so it has no Backlog section — move it first")
    if (t.get("due") or {}).get("is_recurring"):
        raise ValueError(f"{tid}: recurring — demoting would drop the recurrence")
    labels = [l for l in dict.fromkeys(t["labels"] + ["backlog"]) if l != "doing"]
    body = {"labels": labels, **({"due_string": "no date"} if t.get("due") else {})}
    if dry:
        return {"op": "demote", "dry_run": True, "task_id": tid, "title": t["content"], "body": body}
    wn.http(f"{wn.TODOIST}/tasks/{tid}", token, body)
    wn.http(f"{wn.TODOIST}/tasks/{tid}/move", token, {"section_id": wn.BACKLOG_SECTIONS[area]})
    log(a.via, f"demote `{tid}` {t['content']} (→ {area} Backlog)")
    return {"op": "demote", "task_id": tid, "title": t["content"]}


def op_deadline(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    clear = a.date.lower() == "none"
    end = None if clear else date.fromisoformat(a.date)
    if a.lead is not None and a.lead < 0:
        raise ValueError("--lead cannot be negative")
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    due = t.get("due") or {}
    if due.get("is_recurring"):
        raise ValueError(f"{tid}: recurring — a plain due date would drop the recurrence")
    state = load_rank()
    entry = state.get(tid, {})
    old = entry.get("wrote_due")
    now = due["date"][:10] if due.get("date") else None
    moved = bool(old) and now != old
    # wrote_due present but null: the date was moved by hand earlier and is no longer ours.
    keep = not clear and a.lead is None and (moved or ("wrote_due" in entry and old is None))
    if clear:
        body = {"deadline_date": None, "due_string": "no date"}
        start = None
        entry.pop("wrote_due", None)
    elif keep:
        body = {"deadline_date": end.isoformat()}
        start = now
        entry["wrote_due"] = None
    else:
        start = max((end - timedelta(days=LEAD_DAYS if a.lead is None else a.lead)).isoformat(), today())
        body = {"deadline_date": end.isoformat(), "due_date": start}
        entry["wrote_due"] = start
    if dry:
        return {"op": "deadline", "dry_run": True, "task_id": tid, "title": t["content"], "body": body}
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token, body)
    if keep and moved:
        os.makedirs(os.path.dirname(LEAD_EDITS), exist_ok=True)
        with open(LEAD_EDITS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"task_id": tid, "deadline": end.isoformat(), "old": old, "new": now,
                                "date": today()}) + "\n")
    state[tid] = entry
    save_rank(state)
    deadline = None if clear else end.isoformat()
    log(a.via, f"deadline `{tid}` {t['content']} → {deadline or 'none'} (start-by {start or 'none'}"
               f"{', moved by hand, kept' if keep else ''})")
    return {"op": "deadline", "task_id": tid, "title": t["content"], "deadline": deadline, "due": start}


def put_off(changes):
    """The one list of what is put off: {task id, or e:<mail id>: (until, ms, or None to wake; when it was pressed, or None)}.
    Of two presses the later counts, so beside the list stands when each was last said. One without a time is from before that was kept,
    and only ever makes a put-off longer. -> the list as it is now."""
    said_path = os.path.join(os.path.dirname(wn.SNOOZE_STATE), "snooze-said.json")
    os.makedirs(os.path.dirname(wn.SNOOZE_STATE), exist_ok=True)
    with open(os.path.join(os.path.dirname(wn.SNOOZE_STATE), "snooze.lock"), "a") as turn:  # the phone's page and a Mac may write at once
        fcntl.flock(turn, fcntl.LOCK_EX)
        now_ms = int(datetime.now(TZ).timestamp() * 1000)
        asleep = {k: v for k, v in wn.snoozes().items() if v > now_ms}
        try:
            with open(said_path, encoding="utf-8") as f:
                said = {k: v for k, v in json.load(f).items() if v > now_ms - 40 * 86400000}  # longer than the longest put-off
        except (FileNotFoundError, ValueError, AttributeError, TypeError):
            said = {}
        for key, (until, at) in changes.items():
            if at is None:
                if until and until > max(now_ms, asleep.get(key, 0)):
                    asleep[key] = until
            elif min(at, now_ms) >= said.get(key, 0):
                said[key] = min(at, now_ms)  # a clock that runs ahead must not beat every later press
                if until and until > now_ms:
                    asleep[key] = until
                else:
                    asleep.pop(key, None)
        for path, data in ((said_path, said), (wn.SNOOZE_STATE, asleep)):
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
            os.replace(path + ".tmp", path)
    return asleep


def put_off_log(via, key, until):
    log(via, f"snooze `{key}` → {datetime.fromtimestamp(until / 1000, TZ):%Y-%m-%d %H:%M}" if until else f"snooze `{key}` → none")


def op_snooze(a, token, dry):
    """Put a task off until a time, or wake it. Only Hermes's own file: the task, the ranking and `/now` don't change."""
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    until = None if a.until == "none" else int(a.until)
    if dry:
        return {"op": "snooze", "dry_run": True, "task_id": tid, "until": until}
    put_off({tid: (until, int(datetime.now(TZ).timestamp() * 1000))})
    put_off_log(a.via, tid, until)
    return {"op": "snooze", "task_id": tid, "until": until}


def op_snoozes(a, token, dry):
    """What a Mac has that this list may not, and the whole list back: [[t<task id> or e:<mail id>, until or null, when pressed or null], …]."""
    changes = {}
    for key, until, at in json.loads(a.said):
        if not re.fullmatch(r"t[A-Za-z0-9]+|e:[^\s]+", key) or not all(v is None or type(v) is int and 0 < v < 10 ** 14 for v in (until, at)):
            raise ValueError(f"not a put-off: {key!r}")
        changes[key if key.startswith("e:") else key[1:]] = (until, at)
    asleep = wn.snoozes() if dry else put_off(changes)
    for key, (until, at) in changes.items():
        if not dry:
            put_off_log(a.via, key, asleep.get(key))
    return {"op": "snoozes", "list": wn.as_keys(asleep)}


def op_back(a, token, dry):
    """"Bring it back": a task that waits or is in the backlog goes to the list, with its date; one that is put off isn't any more. A mark that the user is on it stays.
    A step shows what the task it is a step of has (`next_steps` in what-now.py), so there it is that one that comes back."""
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    marks, has, up = [], set(), tid
    while up:
        t = wn.http(f"{wn.TODOIST}/tasks/{up}", token)
        if t.get("checked"):
            raise ValueError("it is done already")
        marks += [up for l in ("backlog", "waiting") if l in t["labels"] and (l == "backlog" or not has & (set(wn.CONTEXTS) - {l}))]
        has |= set(t["labels"])
        up = t.get("parent_id")
    asleep = wn.snoozes().get(tid, 0) > datetime.now(TZ).timestamp() * 1000
    if not marks and not asleep:
        raise ValueError("it is on the list already")
    if dry:
        return {"op": "back", "dry_run": True, "task_id": tid}
    for i in marks:  # one that has both: out of the backlog first, then no longer waiting
        op_move(argparse.Namespace(id=f"t{i}", to="todo", via=a.via), token, False)
    if asleep:
        op_snooze(argparse.Namespace(task_id=tid, until="none", via=a.via), token, False)
    return {"op": "back", "task_id": tid}


def op_pin(a, token, dry):
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    pinning = a.cmd == "pin"
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    labels = [l for l in t["labels"] if l != "pin"] + (["pin"] if pinning else [])
    until = (date.fromisoformat(today()) + timedelta(days=PIN_DAYS)).isoformat() if pinning else None
    if dry:
        return {"op": a.cmd, "dry_run": True, "task_id": tid, "labels": labels, "pin_until": until}
    wn.http(f"{wn.TODOIST}/tasks/{tid}", token, {"labels": labels})
    state = load_rank()
    state.setdefault(tid, {})["pin_until"] = until
    save_rank(state)
    log(a.via, f"{a.cmd} `{tid}` {t['content']}" + (f" until {until}" if until else ""))
    return {"op": a.cmd, "task_id": tid, "title": t["content"], "pin_until": until}


def request_create(token, sender, title, project=None):
    """A family request (family-requests.py is the only caller). `title` is the sender's words; the
    description is ours. Inbox unless `project` = {"label", "area"}. The log gets no words."""
    body = {"content": title, "labels": ["needs-triage", "via-family"],
            "description": f"From: {sender}\nSent: {datetime.now(TZ).strftime('%Y-%m-%d %H:%M')}"}
    if project:
        body["project_id"] = AREA_IDS[project["area"]]
        body["labels"].append(project["label"])
    t = wn.http(f"{wn.TODOIST}/tasks", token, body)
    log("hermes", f"request `{t['id']}` from {sender}{' (project ' + project['label'] + ')' if project else ''}")
    return t["id"]


def op_request(a, token, dry):
    """The four buttons on a family request. Only `do-it` puts its words in the log (it is the owner's task then)."""
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    if not wn.is_request(t) or t.get("checked"):  # nor one answered already: another screen may still show it
        raise ValueError(f"{tid}: not an open family request")
    labels = [l for l in t["labels"] if l != "needs-triage"]
    area = wn.AREAS.get(t["project_id"])
    out = {"op": "request", "action": a.action, "task_id": tid}
    if dry:
        return {**out, "dry_run": True}
    if a.action == "cant":
        wn.http(f"{wn.TODOIST}/tasks/{tid}", token, {"labels": t["labels"] + ["dropped"]})
    if a.action in ("done", "cant"):  # needs-triage stays on, so the sweep never logs it
        wn.http(f"{wn.TODOIST}/tasks/{tid}/close", token, {})
    else:
        if a.action == "not-now":
            labels += ["backlog"] if "backlog" not in labels else []
        wn.http(f"{wn.TODOIST}/tasks/{tid}", token, {"labels": labels})
        if a.action == "not-now":
            wn.http(f"{wn.TODOIST}/tasks/{tid}/move", token,
                    {"section_id": wn.BACKLOG_SECTIONS[area or "family"]})
        else:
            if not area:
                wn.http(f"{wn.TODOIST}/tasks/{tid}/move", token, {"project_id": AREA_IDS["family"]})
            op_pin(argparse.Namespace(task_id=tid, cmd="pin", via=a.via), token, False)
    log(a.via, f"request `{tid}` {a.action}")
    return out


def op_move(a, token, dry):
    """Board column change. A `backlog` task is promoted first;
    a working task only swaps `doing` / `waiting`."""
    marks = {"todo": [], "doing": ["doing"], "waiting": ["waiting"]}[a.to]
    if a.id.startswith("t") and "backlog" in wn.http(f"{wn.TODOIST}/tasks/{a.id[1:]}", token)["labels"]:
        a.priority, a.due, a.add_labels = None, None, marks
        return op_promote(a.id, a, token, dry)
    a.task_id, a.add, a.remove = a.id, marks, [l for l in ("doing", "waiting") if l not in marks]
    return op_label(a, token, dry)


def op_wait(a, token, dry):
    """Waiting until a date: the `waiting` label and that date, as the Mac's "Wait until" does it."""
    day = date.fromisoformat(a.date).isoformat()
    if day < today():
        raise ValueError(f"{day} is in the past")
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    if (t.get("due") or {}).get("is_recurring"):
        raise ValueError("it recurs; a follow-up date would drop the recurrence")
    if dry:
        return {"op": "wait", "dry_run": True, "task_id": tid, "until": day}
    op_move(argparse.Namespace(id=f"t{tid}", to="waiting", via=a.via), token, False)
    op_due(argparse.Namespace(task_id=tid, due=day, via=a.via), token, False)
    return {"op": "wait", "task_id": tid, "until": day}


def op_set(a, token, dry):
    """The date or the place of a task, as the Mac's card changes them: known values only."""
    tid = a.task_id[1:] if a.task_id.startswith("t") else a.task_id
    if a.what == "context":
        if a.value not in PLACES:
            raise ValueError(f"the place is one of {', '.join(PLACES)}")
        return op_label(argparse.Namespace(task_id=tid, add=[a.value], remove=[p for p in PLACES if p != a.value], via=a.via), token, dry)
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    if (t.get("due") or {}).get("is_recurring"):
        raise ValueError("it recurs; another date would drop the recurrence")
    if "backlog" in t["labels"]:
        raise ValueError("it is in the backlog, where nothing has a date")
    if a.value != "none":
        if date.fromisoformat(a.value).isoformat() < today():
            raise ValueError(f"{a.value} is in the past")
    return op_due(argparse.Namespace(task_id=tid, due=a.value, via=a.via), token, dry)


def parse(argv):
    p = argparse.ArgumentParser(prog="todoist-ops.py")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(s):
        s.add_argument("--via", required=True, choices=VIA)
        s.add_argument("--dry-run", action="store_true")

    c = sub.add_parser("create")
    c.add_argument("--title", required=True)
    c.add_argument("--area", required=True)
    c.add_argument("--context", required=True)
    c.add_argument("--minutes", required=True, type=int)
    c.add_argument("--priority", type=int, default=3)
    c.add_argument("--due")
    c.add_argument("--backlog", action="store_true", help="file in the area's Backlog section, label `backlog`")
    c.add_argument("--label")
    c.add_argument("--note", help="vault path of the project note, for the task's Obsidian link")
    c.add_argument("--description")
    common(c)
    st = sub.add_parser("step")
    st.add_argument("task_id")
    st.add_argument("--title", required=True)
    common(st)
    fi = sub.add_parser("file")
    fi.add_argument("task_id")
    fi.add_argument("--title", required=True)
    fi.add_argument("--area", required=True)
    fi.add_argument("--context", required=True)
    fi.add_argument("--minutes", required=True, type=int)
    fi.add_argument("--priority", type=int, default=3)
    fi.add_argument("--due")
    fi.add_argument("--reminder", action="store_true", help="absolute reminder at the due time")
    fi.add_argument("--label")
    fi.add_argument("--note", help="vault path of the project note, for the task's Obsidian link")
    fi.add_argument("--description")
    common(fi)
    rm = sub.add_parser("reminder")
    rm.add_argument("task_id")
    common(rm)
    ar = sub.add_parser("area")
    ar.add_argument("task_id")
    ar.add_argument("area")
    common(ar)
    pr = sub.add_parser("promote")
    pr.add_argument("ids", nargs="+")
    pr.add_argument("--priority", type=int)
    pr.add_argument("--due")
    common(pr)
    d = sub.add_parser("due")
    d.add_argument("task_id")
    d.add_argument("due", help="YYYY-MM-DD, a Todoist date string, or 'none' to clear")
    common(d)
    pp = sub.add_parser("priority")
    pp.add_argument("task_id")
    pp.add_argument("p", type=int, choices=(1, 2, 3, 4), help="the owner's p1-p4")
    common(pp)
    e = sub.add_parser("edit")
    e.add_argument("task_id")
    e.add_argument("--title")
    g = e.add_mutually_exclusive_group()
    g.add_argument("--description", help="replaces the whole description")
    g.add_argument("--append", help="add a paragraph, keeping the description")
    common(e)
    la = sub.add_parser("label")
    la.add_argument("task_id")
    la.add_argument("--add", action="append", default=[])
    la.add_argument("--remove", action="append", default=[])
    common(la)
    dm = sub.add_parser("demote")
    dm.add_argument("task_ids", nargs="+")
    dm.add_argument("--plain", action="store_true", help="refuse a task with a date, in progress or under another (the phone's button)")
    common(dm)
    dl = sub.add_parser("deadline")
    dl.add_argument("task_id")
    dl.add_argument("date", help="YYYY-MM-DD, or 'none' to clear deadline and due")
    dl.add_argument("--lead", type=int, help=f"days between start-by and deadline (default {LEAD_DAYS})")
    common(dl)
    bk = sub.add_parser("back")
    bk.add_argument("task_id")
    common(bk)
    sn = sub.add_parser("snooze")
    sn.add_argument("task_id")
    sn.add_argument("until", help="ms since 1970, or 'none' to wake it")
    common(sn)
    sm = sub.add_parser("snoozes")
    sm.add_argument("said", help="JSON, see op_snoozes")
    common(sm)
    for name in ("pin", "unpin"):
        pn = sub.add_parser(name)
        pn.add_argument("task_id")
        common(pn)
    for name in ("close", "reopen"):
        cl = sub.add_parser(name)
        cl.add_argument("task_id")
        if name == "close":
            cl.add_argument("--due-was", help="close only if it is still due on this date (YYYY-MM-DD)")
        common(cl)
    wa = sub.add_parser("wait")
    wa.add_argument("task_id")
    wa.add_argument("date", help="YYYY-MM-DD, today or later")
    common(wa)
    se = sub.add_parser("set")
    se.add_argument("task_id")
    se.add_argument("what", choices=("due", "context"))
    se.add_argument("value", help="due: YYYY-MM-DD or none; context: a place")
    common(se)
    rq = sub.add_parser("request")
    rq.add_argument("task_id")
    rq.add_argument("action", choices=("do-it", "not-now", "done", "cant"))
    common(rq)
    sub.add_parser("labels")
    mv = sub.add_parser("move")
    mv.add_argument("id")
    mv.add_argument("to", choices=("todo", "doing", "waiting"))
    common(mv)
    return p.parse_args(argv)


def main(argv):
    a = parse(argv)
    a.dry_run = getattr(a, "dry_run", False)
    token = wn.key()
    ops = [lambda i=i: op_promote(i, a, token, a.dry_run) for i in a.ids] if a.cmd == "promote" else \
          [lambda i=i: op_demote(i, a, token, a.dry_run) for i in a.task_ids] if a.cmd == "demote" else \
          [lambda: {"create": op_create, "step": op_step, "file": op_file, "reminder": op_reminder, "area": op_area, "due": op_due, "priority": op_priority, "edit": op_edit, "label": op_label, "move": op_move, "close": op_close, "reopen": op_reopen, "deadline": op_deadline, "pin": op_pin, "unpin": op_pin, "request": op_request, "snooze": op_snooze, "snoozes": op_snoozes, "back": op_back, "wait": op_wait, "set": op_set, "labels": op_labels}[a.cmd](a, token, a.dry_run)]
    failed = 0
    for op in ops:
        try:
            print(json.dumps(op(), ensure_ascii=False))
        except Exception as e:
            print(json.dumps({"op": a.cmd, "error": str(e)}, ensure_ascii=False))
            failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
