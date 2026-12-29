#!/usr/bin/env bash
# Wake gate for the capture-drain cron. Runs before the agent every 15 minutes.
#
# Nothing labelled @capture or @health in Todoist → print {"wakeAgent": false} and
# Hermes skips the LLM entirely (free run). Anything waiting, or Todoist unreachable,
# → print a plain line, which wakes the agent to drain or to report the failure.
#
# Added because the ungated job ran a full agent 96×/day and cost ~$1/day.
set -uo pipefail

count="$(python3 /home/hermes/.hermes/scripts/taskstore.py get 'tasks/filter?query=%40capture%20%7C%20%40health' 20 \
  | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["results"]))')"

if [[ -z $count ]]; then
  echo "capture-check could not query Todoist; drain manually and report the failure."
elif [[ $count == 0 ]]; then
  echo '{"wakeAgent": false}'
else
  echo "$count task(s) waiting under @capture | @health."
fi
