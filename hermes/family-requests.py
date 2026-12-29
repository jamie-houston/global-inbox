#!/usr/bin/env python3
"""Requests from the family: a Home Assistant to-do list → Todoist. No model.

Every 2 minutes (--no-agent cron) it reads the list for the owner, makes a task for each new item and marks the item
"Sent to <the owner's name>"; when that task is closed, the item is ticked "Done" or "<name> can't do this one".

The item's name is data: it is cleaned to one line and becomes the task title, nothing else. It never sets a
description, label, date or priority by what it says. Fixed words decide only two things (classify): which
existing project it joins, and whether it pushes. When in doubt it pushes.

The limit is in this file: the lists in LISTS, `todo.get_items` and `todo.update_item`.
State: ~/.hermes/state/family-requests.json (item id → task id). Nothing is written to the vault.
"""
import fcntl
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)
import private_settings  # noqa: E402

HA = f"{private_settings.need('home_assistant_url')}/api/services/todo"
LISTS = private_settings.need("family_lists")  # list → sender. A label, not proof.
PER_HOUR = 10  # new tasks per list; the rest wait on the list
DASHBOARD = f"{private_settings.need('dashboard_url')}/"
STATE = os.environ.get("FAMILY_STATE", "/home/hermes/.hermes/state/family-requests.json")
private_settings.require("me")  # the family reads it, and a mark with another name wouldn't be known again
OWNER = private_settings.owner()
SENT, DONE, CANT = f"Sent to {OWNER}", "Done", f"{OWNER} can't do this one"

# Priority is fixed words, not judgement. LOW is removed first, so "not urgent" isn't "urgent".
LOW = re.compile(r"\b(no rush|no hurry|not urgent|not a rush|whenever|someday|some day|eventually|at some point|"
                 r"when(?:ever)? you (?:get a (?:chance|minute|sec)|have (?:time|a minute)|can))\b", re.I)
URGENT = re.compile(r"\b(urgent|asap|emergency|now|today|tonight|tomorrow|this (?:morning|afternoon|evening)|help|"
                    r"important|deadline|due|overdue|before|by (?:mon|tues|wednes|thurs|fri|satur|sun)day|by \d|"
                    r"sick|hurt|fever|doctor|hospital|leak(?:ing)?|broken|locked out|pick ?up)\b", re.I)


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ops = load("todoist_ops", "todoist-ops.py")
wn = ops.wn


def clean(summary):
    """One line, no control or invisible format characters, at most 200 characters."""
    text = "".join(" " if c.isspace() else c for c in summary
                   if c.isspace() or unicodedata.category(c)[0] != "C")
    text = " ".join(text.split())
    return text if len(text) <= 200 else text[:199] + "…"


def classify(title, projects):
    """(project or None, push?). projects = [(todoist-label, note path)] of live project notes.
    A project matches when the text names it (note name or label), and only if exactly one does."""
    words = lambda s: " ".join(re.findall(r"[a-z0-9]+", s.lower()))
    said = f" {words(title)} "
    hits = [(label, rel) for label, rel in projects
            if any(f" {words(n)} " in said for n in (label, os.path.basename(rel)[:-3]))]
    project = None
    if len(hits) == 1:
        label, rel = hits[0]
        parts = rel.split("/")
        if parts[0] == "areas" and parts[1] in ops.AREA_IDS:
            project = {"label": label, "area": parts[1]}
    rest, low = LOW.subn(" ", title)
    return project, bool(URGENT.search(rest)) or not (low or project)


def ha(service, body, query=""):
    req = urllib.request.Request(f"{HA}/{service}{query}", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {wn.env('HA_TOKEN')}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def get_items(entity):
    out = ha("get_items", {"entity_id": entity, "status": ["needs_action", "completed"]}, "?return_response")
    return out["service_response"][entity]["items"]


def mark(entity, item, note, status):
    """Our line goes first in the item's description; whatever the sender wrote there stays under it."""
    kept = [l for l in (item.get("description") or "").split("\n") if l and l not in (SENT, DONE, CANT)]
    ha("update_item", {"entity_id": entity, "item": item["uid"], "status": status,
                       "description": "\n".join([note, *kept])})


def closed_as(task_id, token):
    """None while the task is open, else the note for the list ("" = gone, leave the item alone)."""
    try:
        t = wn.http(f"{wn.TODOIST}/tasks/{task_id}", token)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ""
        raise
    if t.get("is_deleted"):
        return ""
    if not t.get("checked"):
        return None
    return CANT if "dropped" in t.get("labels", []) else DONE


def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    os.replace(STATE + ".tmp", STATE)


def push(sender, task_id, title):
    """A Nudge: capped at 2 a day with every other one, queued before 08:00, held when over."""
    sys.path.insert(0, "/home/hermes/.hermes/alerts")
    import alertlib
    alertlib.nudge(f"family|{task_id}", f"📬 From {sender}", title, url=DASHBOARD)


def run_list(entity, sender, token, state, now):
    """Returns True if a task was created."""
    entry = state.setdefault(entity, {"items": {}, "created": []})
    known, created = entry["items"], False
    entry["created"] = [t for t in entry["created"] if now - t < 3600]
    projects, broken = None, []
    for item in get_items(entity):
        uid, got = item["uid"], known.get(item["uid"])
        open_item = item.get("status") == "needs_action"
        if got is None:
            title = clean(item.get("summary") or "")
            if not open_item or not title or len(entry["created"]) >= PER_HOUR:
                continue
            projects = wn.live_projects() if projects is None else projects
            project, loud = classify(title, projects)
            tid = ops.request_create(token, sender, title, project)
            got = known[uid] = {"task": tid, "marked": False, "push": loud, "title": title}
            entry["created"].append(now)
            save_state(state)  # id saved before the item is marked: a crash never loses a request
            created = True
        if got.get("closed"):
            continue
        if got.get("push"):  # dropped only once sent, so a failure is retried
            push(sender, got["task"], got["title"])
        got.pop("push", None)
        got.pop("title", None)
        try:
            note = closed_as(got["task"], token)
        except Exception as e:  # one unreadable task mustn't hold up the rest of the list
            broken.append(f"{got['task']}: {e}")
            continue
        if note is None:
            if not got["marked"] and open_item:
                mark(entity, item, SENT, "needs_action")
                got["marked"] = True
        else:
            if note:
                mark(entity, item, note, "completed")
            got["closed"] = True
        save_state(state)
    if broken:
        raise RuntimeError("; ".join(broken))
    return created


def main():
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0  # the last run is still going
        state, token, created, failed = load_state(), wn.key(), False, 0
        for entity, sender in LISTS.items():
            try:
                created |= run_list(entity, sender, token, state, time.time())
            except Exception as e:  # nothing is marked, so the next run tries again
                print(f"family-requests: {entity} failed ({e})")
                failed = 1
        save_state(state)
        if created:  # show it now rather than at the next 10-minute build
            subprocess.run([sys.executable, os.path.join(HERE, "dashboard-build.py")],
                           capture_output=True, timeout=120)
    return failed


if __name__ == "__main__":
    sys.exit(main())
