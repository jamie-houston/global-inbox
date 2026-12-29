# alert-name: Vault sync stalled
# every: 15m
# tier: nudge
# cooldown: 24h
# closes: yes
# description: A device (Mac, phone) is connected to Hermes's Syncthing but has stayed behind on the vault for 2+ hours. Added after the Mac's folder sat in error unnoticed for two days.
import json, os, re, urllib.request
from datetime import datetime, timedelta
from pathlib import Path
import sys

sys.path.append("/home/hermes/.hermes/scripts")
import private_settings

FOLDER = private_settings.need("vault_name")
BEHIND_FOR = timedelta(hours=2)
cfg = Path("/home/hermes/.config/syncthing/config.xml").read_text()
key = re.search(r"<apikey>(.*?)</apikey>", cfg).group(1)
addr = re.search(r"<gui[^>]*>.*?<address>(.*?)</address>", cfg, re.S).group(1)
names = dict(re.findall(r'<device id="([A-Z0-9-]+)" name="([^"]*)"', cfg))


def api(path):
    req = urllib.request.Request(f"http://{addr}/rest/{path}", headers={"X-API-Key": key})
    return json.load(urllib.request.urlopen(req, timeout=20))


me = api("system/status")["myID"]
conns = api("system/connections")["connections"]
state_file = Path(os.environ["ALERT_STATE"]) / "behind-since.json"
behind = json.loads(state_file.read_text()) if state_file.exists() else {}
now = datetime.now().astimezone()

owed_file = state_file.with_name("owed.json")  # reported behind and not seen in step since
owed = set(json.loads(owed_file.read_text())) if owed_file.exists() else set()
still, said = {}, set()
for dev, c in conns.items():
    if dev == me or not c.get("connected"):
        continue  # an offline device can't be behind on purpose; the phone sleeps
    comp = api(f"db/completion?folder={FOLDER}&device={dev}")
    if comp.get("needItems", 0) == 0 and comp.get("needDeletes", 0) == 0:
        owed.discard(dev)
        continue
    since = datetime.fromisoformat(behind.get(dev, now.isoformat()))
    still[dev] = since.isoformat()
    if now - since >= BEHIND_FOR:
        said.add(dev)
        name = names.get(dev, dev[:7])
        hours = int((now - since).total_seconds() // 3600)
        print(f"behind-{dev[:7]}\t{name} has been {comp['needItems']} file(s) behind on the vault for {hours}h while connected. "
              f"Its sync is stuck; on a Mac, see runbook row 24 (brew services restart syncthing).")
state_file.write_text(json.dumps(still))
owed = (owed | said) & set(conns)
owed_file.write_text(json.dumps(sorted(owed)))
if owed - said:  # it went offline, or came back and is still behind: not shown to have caught up
    print("#unsure")
print(f"#status {len(still)} device(s) behind")
