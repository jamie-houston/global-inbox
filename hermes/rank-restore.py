#!/usr/bin/env python3
"""Undo the go-live of the new ranking from a snapshot: `rank-restore.py SNAPSHOT.json [--dry-run]`.

For every task still open and in the snapshot: put its priority back, drop `important` if it did
not have it, re-add `pin` if it did. Other label changes made since are left alone, as are tasks
created since. Remove the rank-mirror cron first, or the next night overwrites the priorities.
Run it from the folder holding todoist-ops.py.
"""
import importlib.util
import json
import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("todoist_ops", os.path.join(HERE, "todoist-ops.py"))
ops = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ops)

dry = "--dry-run" in sys.argv
path, = [a for a in sys.argv[1:] if a != "--dry-run"]
with open(path, encoding="utf-8") as f:
    saved = {t["id"]: t for t in json.load(f)["tasks"]}
token = ops.wn.env("TODOIST_API_TOKEN")
changed = failed = 0
for t in ops.wn.open_tasks(token):
    old = saved.get(t["id"])
    if not old:
        continue
    add = ["pin"] if "pin" in old["labels"] and "pin" not in t["labels"] else []
    remove = ["important"] if "important" in t["labels"] and "important" not in old["labels"] else []
    priority = old["priority"] != t["priority"]
    if not (add or remove or priority):
        continue
    changed += 1
    print(f"{t['id']} {t['content']}" + (f" · p{5 - t['priority']} → p{5 - old['priority']}" if priority else "")
          + "".join(f" · +{l}" for l in add) + "".join(f" · -{l}" for l in remove))
    if dry:
        continue
    try:
        if priority:  # the snapshot holds API numbers; op_priority takes the owner's p1-p4
            ops.op_priority(SimpleNamespace(task_id=t["id"], p=5 - old["priority"], via="hermes"), token, False)
        if add or remove:
            ops.op_label(SimpleNamespace(task_id=t["id"], add=add, remove=remove, via="hermes"), token, False)
    except Exception as e:
        print(f"rank-restore: {t['id']} failed ({e})")
        failed = 1
print(f"{changed} task(s) {'would change' if dry else 'restored' if not failed else 'attempted, some failed'}")
sys.exit(failed)
