# alert-name: System check (global-inbox)
# every: 1d@09:50
# tier: nudge
# cooldown: 3d
# area: home
# closes: yes
# description: The nightly look at the whole task system. Hermes side: every enabled job's script is there and compiles; the dashboard server started after its last install. Mac side: the Mac's `global-inbox check --report` result, left in ~/.hermes/state/mac-check.json; nothing is said while that check is turned off in Jobs; broken is a nudge, silent for 3 days is only a log line (the laptop may be closed); the status line says so from the first missed night.
import hashlib, json, os, subprocess, sys
from datetime import datetime, timedelta
from pathlib import Path

HOME = Path.home()
SCRIPTS = HOME / ".hermes/scripts"
MAC = HOME / ".hermes/state/mac-check.json"
SILENT = timedelta(days=3)

try:
    jobs = json.loads((HOME / ".hermes/cron/jobs.json").read_text())["jobs"]
except (OSError, ValueError, KeyError) as e:
    jobs = []
    print("#unsure")
    print(f"jobs-unreadable\tcouldn't read the cron job list: {e}\tlog")  # couldn't look, not broken

for j in jobs:
    name = j.get("script")
    if not name:
        continue
    if not j.get("enabled", True):
        print(f"#unsure job-missing-{name}\n#unsure job-compile-{name}")  # switched off isn't fixed
        continue
    path = SCRIPTS / name
    if not path.is_file():
        print(f"job-missing-{name}\tJob {j['name']} runs {name}, which is not in {SCRIPTS}. Fix: global-inbox undo hermes")
        continue
    if name.endswith(".sh"):
        bad = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True).stderr.strip()
    else:
        try:
            compile(path.read_text(), str(path), "exec")
            bad = ""
        except (SyntaxError, ValueError) as e:
            bad = str(e)
    if bad:
        print(f"job-compile-{name}\tJob {j['name']}: {name} doesn't compile ({bad[:150]}). Fix: global-inbox undo hermes")

sys.path.append(str(SCRIPTS))
import private_settings  # a script that needs one of these does nothing without it
private_settings.FILE = str(HOME / ".hermes/state/private.json")
for name in private_settings.missing():
    print(f"setting-{name}\t{private_settings.says(name)}. What needs it does nothing until it is there.")

server = SCRIPTS / "dashboard-server.py"
pids = subprocess.run(["pgrep", "-f", "scripts/dashboard-server.py"], capture_output=True, text=True).stdout.split()
if not pids and server.is_file():
    print("#unsure dashboard-stale")  # not running: nothing to compare
if pids and server.is_file() and os.path.exists(f"/proc/{pids[0]}"):
    if os.stat(f"/proc/{pids[0]}").st_mtime < server.stat().st_mtime:
        print("dashboard-stale\tThe dashboard server started before its last install, so it is still the old code. Fix: systemctl --user restart task-dashboard")

now = datetime.now().astimezone()
night = now.replace(hour=3, minute=0, second=0, microsecond=0)  # the Mac's timer; an hour for the run itself
if now < night + timedelta(hours=1):
    night -= timedelta(days=1)
try:
    mac = json.loads(MAC.read_text())
    ts = datetime.fromisoformat(mac["ts"])
    age = now - ts
except (OSError, ValueError, KeyError, TypeError):
    mac = None
off = bool(mac and mac.get("off"))  # turned off in Jobs on the Mac
if off:
    said = f"off since {ts:%Y-%m-%d}"
elif mac is None:
    said = "never reported"
    print("mac-never\tThe Mac has never reported a check.\tlog")
else:
    broken = mac.get("broken")
    said = "broken" if broken else "ok"
    if mac.get("on_again"):  # turned on, and no run since
        said = "on again, not run yet"
    if ts < night:  # asleep at 03:00 is normal, so no alert for it, but an old "ok" is not an ok
        said = f"NOT RUN since {ts:%Y-%m-%d %H:%M} (that one said {said})"
    if age > SILENT:
        print(f"mac-silent\tThe Mac hasn't reported a check for {age.days} days (laptop closed, or its timer stopped). The last one said {'broken: ' + broken[0] if broken else 'ok'}.\tlog")
    elif broken:
        first = broken[0]
        more = f" (+{len(broken) - 1} more)" if len(broken) > 1 else ""
        fix = "Look at ~/.local/state/global-inbox-check.log on the Mac" if first.startswith("the check itself crashed") else "Fix: global-inbox undo mac"
        print(f"mac-broken-{hashlib.sha1(first.encode()).hexdigest()[:6]}\tThe Mac's check is broken: {first}{more}. {fix}")
# a crashed check's list ends where it crashed: what it no longer got to isn't gone
if mac is None or any(b.startswith("the check itself crashed") for b in mac.get("broken") or []):
    print("#unsure")
for b in (mac or {}).get("broken") or []:  # still broken by its last report, also when another line is first or it is old
    print(f"#unsure mac-broken-{hashlib.sha1(b.encode()).hexdigest()[:6]}")
print(f"#status Mac check {said}, {len([1 for j in jobs if j.get('script')])} job scripts looked at")
