# alert-name: Hermes resources
# every: 15m
# tier: nudge
# cooldown: 6h
# closes: yes
# description: Hermes container low on memory (<400 MB) or disk (>90%), or vault sync conflicts appear.
import hashlib, shutil
from pathlib import Path
mem = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
if mem["MemAvailable"] < 400 * 1024:
    print(f"mem\tHermes has only {mem['MemAvailable'] // 1024} MB memory free (of {mem['MemTotal'] // 1024}). It once froze from this.")
du = shutil.disk_usage("/")
if du.used / du.total > 0.90:
    print(f"disk\tHermes disk is {du.used / du.total:.0%} full ({du.free // 2**30} GB left).")
vault = Path("/home/hermes/vault")
conf = sorted(str(p.relative_to(vault)) for d in ("areas", "resources", "_hermes", "notes") for p in (vault / d).rglob("*sync-conflict*"))
if conf:
    k = hashlib.sha1("|".join(conf).encode()).hexdigest()[:10]
    print(f"conf-{k}\t{len(conf)} Syncthing conflict file(s): {', '.join(conf[:3])}\tlog")
