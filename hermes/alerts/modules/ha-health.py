# alert-name: Home Assistant health
# every: 15m
# tier: log
# cooldown: 24h
# description: HA unreachable, or NEW problems: an integration starts failing, a device goes offline 30+ min, a battery drops under 15%. Known problems are listed, not re-sent.
import hashlib, json, os, urllib.request
import sys
from pathlib import Path
sys.path.append("/home/hermes/.hermes/scripts")
import private_settings
HOUSE = private_settings.need("home_assistant_url")  # Home Assistant
env = dict(l.split("=", 1) for l in Path("/home/hermes/.hermes/.env").read_text().splitlines() if "=" in l and not l.startswith("#"))
BASE, H = HOUSE + "/api/", {"Authorization": "Bearer " + env["HA_TOKEN"].strip('"')}
get = lambda p: json.load(urllib.request.urlopen(urllib.request.Request(BASE + p, headers=H), timeout=20))
h = lambda items: hashlib.sha1("|".join(sorted(items)).encode()).hexdigest()[:10]
try:
    get("")
except Exception as e:
    print(f"unreachable\tHome Assistant isn't answering ({e}). Phone alerts route through HA, so this one came via Discord if it reached you.")
    raise SystemExit
bad = {e["entry_id"]: f"{e['title']} ({e['state']})" for e in get("config/config_entries/entry")
       if e.get("state") in ("setup_error", "setup_retry", "failed_unload", "migration_error") and not e.get("disabled_by")}
states = get("states")
phones = [s.removeprefix("mobile_app_") for s in next((d["services"] for d in get("services") if d["domain"] == "notify"), {}) if s.startswith("mobile_app_")]
mine = lambda eid: not any(p in eid for p in phones)
low = {s["entity_id"]: f"{s['attributes'].get('friendly_name', s['entity_id'])} {float(s['state']):.0f}%" for s in states
       if s["attributes"].get("device_class") == "battery" and mine(s["entity_id"])
       and s["state"].replace(".", "", 1).isdigit() and float(s["state"]) < 15}
# Only alert on problems that weren't there last run; known ones go to the dashboard status line.
kf = Path(os.environ["ALERT_STATE"]) / "known.json"
known = json.loads(kf.read_text()) if kf.exists() else None
kf.write_text(json.dumps({"int": list(bad), "bat": list(low)}))
if known is not None:
    new_int = list(dict.fromkeys(bad[k] for k in bad if k not in known["int"]))  # same name twice = one mention
    new_bat = list(dict.fromkeys(low[k] for k in low if k not in known["bat"]))
    if new_int:
        print(f"int-{h(new_int)}\tIntegration(s) started failing: {', '.join(new_int[:6])}")
    if new_bat:
        print(f"bat-{h(new_bat)}\tLow battery: {', '.join(new_bat[:8])}")
print(f"#status {len(bad)} integration(s) failing: {', '.join(sorted(bad.values())[:20]) or 'none'} · "
      f"{len(low)} low batteries: {', '.join(sorted(low.values())[:20]) or 'none'}")
# Offline: entities that became unavailable since the last run and stayed so (≥2 runs ≈ 30 min).
watch = ("light.", "switch.", "lock.", "climate.", "cover.", "fan.", "camera.", "alarm_control_panel.", "media_player.")
unav = {s["entity_id"]: s["attributes"].get("friendly_name", s["entity_id"]) for s in states
        if s["state"] == "unavailable" and s["entity_id"].startswith(watch) and mine(s["entity_id"])}
sf = Path(os.environ["ALERT_STATE"]) / "unavailable.json"
prev = json.loads(sf.read_text()) if sf.exists() else None
sf.write_text(json.dumps({"seen": list(unav), "baseline": prev["baseline"] if prev else list(unav)}))
if prev is not None:
    new = list(dict.fromkeys(unav[e] for e in unav if e in prev["seen"] and e not in prev["baseline"]))
    if new:
        print(f"off-{h(new)}\t{len(new)} device(s) offline 30+ min: {', '.join(new[:8])}")
