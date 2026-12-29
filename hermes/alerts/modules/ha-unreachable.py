# alert-name: Home Assistant unreachable
# every: 5m
# tier: alarm
# area: home
# cooldown: 4h
# closes: yes
# description: HA stops answering on two checks in a row (~5-10 min). Phone pushes route through HA, so this arrives via Discord (phone push fails, noted in the message).
import json, os, urllib.request
import sys
from pathlib import Path
sys.path.append("/home/hermes/.hermes/scripts")
import private_settings
HOUSE = private_settings.need("home_assistant_url")  # Home Assistant
env = dict(l.split("=", 1) for l in Path("/home/hermes/.hermes/.env").read_text().splitlines() if "=" in l and not l.startswith("#"))
req = urllib.request.Request(HOUSE + "/api/", headers={"Authorization": "Bearer " + env["HA_TOKEN"].strip('"')})
f = Path(os.environ["ALERT_STATE"]) / "fails"
try:
    urllib.request.urlopen(req, timeout=15)
    f.write_text("0")
    print("#status Home Assistant answering")
except Exception as e:
    n = int(f.read_text() or 0) + 1 if f.exists() else 1
    f.write_text(str(n))
    print(f"#status HA failed {n} check(s) in a row: {e}")
    if n >= 2:
        print(f"down\tHome Assistant isn't answering ({e}). Phone pushes and the heartbeat watchdog depend on it — check the HA host.")
    else:
        print("#unsure")  # failed once: neither down nor answering
