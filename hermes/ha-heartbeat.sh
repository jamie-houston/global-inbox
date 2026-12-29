#!/usr/bin/env bash
# Heartbeat for the Home Assistant automation "Hermes watchdog — heartbeat stopped".
# Runs as a --no-agent Hermes cron every 5 min, so it proves the container AND Hermes's
# scheduler are alive. HA pushes to the owner's phone after 20 min of silence.
# Prints nothing (silent delivery). Added after an out-of-memory freeze of 12 days.
# Gated: the beat is sent ONLY if the alert-runner job last ran OK within 15 min.
# A broken runner (KeyError 'route') kept every alert silent for a week while plain
# beats kept flowing; now it stops the beats, so HA reports "Hermes is down" after 20 min.
if ! python3 - <<'PY'
import json, sys
from datetime import datetime, timedelta
j = next((x for x in json.load(open("/home/hermes/.hermes/cron/jobs.json"))["jobs"] if x["name"] == "alert-runner"), None)
ok = bool(j) and j.get("enabled", True) and j.get("last_status") == "ok" and j.get("last_run_at") and \
     datetime.fromisoformat(j["last_run_at"]) > datetime.now().astimezone() - timedelta(minutes=15)
sys.exit(0 if ok else 1)
PY
then
  echo "$(date -Iseconds) alert-runner unhealthy — heartbeat withheld" >> /home/hermes/.hermes/logs/heartbeat-withheld.log
  exit 0
fi
HA="$(python3 /home/hermes/.hermes/scripts/private_settings.py home_assistant_url)" || exit 1  # says which setting
WH="$(grep -E '^HA_HEARTBEAT_WEBHOOK=' /home/hermes/.hermes/.env | cut -d= -f2-)"
curl -sf --max-time 15 -X POST "$HA/api/webhook/$WH" >/dev/null || true
# Keep a week of beats (2016 at */5) for the weekly check-in's gap detection.
L=/home/hermes/.hermes/logs/heartbeat.log
date -Iseconds >> "$L"; tail -n 2100 "$L" > "$L.tmp" && mv "$L.tmp" "$L"
