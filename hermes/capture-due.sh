#!/usr/bin/env bash
# capture-due — turn a spoken time offset into a due string anchored to when
# the owner ACTUALLY SPOKE, not to when the drain happened to run.
#
# The drain is a */15 cron, so up to 15 minutes are already gone by the time it
# reads a capture. "Remind me in 10 minutes" spoken at 12:01 is read at 12:15;
# a naive "in 10 minutes" then fires at 12:25 — 14 minutes late. Todoist stamps
# every task with added_at, and Tasker creates the task the instant the owner
# speaks, so added_at IS the speak time. This subtracts the elapsed drift.
#
# usage:  capture-due <task_id> <offset_minutes>
# prints: a due_string for todoist_task_create — "in 33 minutes", or "now" if
#         the moment has already passed. Exit 1 (and print nothing) on any
#         failure, so the caller falls back to the raw offset rather than
#         filing something wrong.
set -euo pipefail

[ $# -eq 2 ] || { echo "usage: capture-due <task_id> <offset_minutes>" >&2; exit 1; }
task_id=$1
offset=$2

case "$offset" in ''|*[!0-9]*) echo "offset must be whole minutes" >&2; exit 1;; esac

resp=$(python3 /home/hermes/.hermes/scripts/taskstore.py get "tasks/${task_id}" 10) || {
    [ $? = 3 ] || echo "todoist fetch failed" >&2; exit 1; }

TASK_JSON="$resp" OFFSET="$offset" python3 <<'PY'
import json, os, sys
from datetime import datetime, timezone

try:
    added = json.loads(os.environ["TASK_JSON"])["added_at"]
except Exception:
    print("no added_at in response", file=sys.stderr); sys.exit(1)

# added_at is UTC ISO, as YYYY-MM-DDTHH:MM:SS.ffffffZ
t = datetime.fromisoformat(added.replace("Z", "+00:00"))
elapsed = (datetime.now(timezone.utc) - t).total_seconds() / 60.0

if elapsed < -1:                       # clock skew; trust the raw offset
    print("clock skew", file=sys.stderr); sys.exit(1)

remaining = int(round(int(os.environ["OFFSET"]) - max(elapsed, 0)))
print("now" if remaining < 1 else f"in {remaining} minutes")
PY
