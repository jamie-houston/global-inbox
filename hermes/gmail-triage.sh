#!/usr/bin/env bash
# Cron wrapper: the real run (archive + label + ledger), silent unless something needs the owner.
# flock: a manual run overlapping the cron run must not triage the same mail twice.
exec 9>/tmp/gmail-triage.lock
flock -n 9 || exit 0
/home/hermes/.hermes/hermes-agent/venv/bin/python /home/hermes/.hermes/scripts/gmail-triage.py --apply --quiet
