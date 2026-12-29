# alert-name: OpenRouter spend
# every: 1h
# tier: nudge
# cooldown: 12h
# description: AI spend today is >3x normal (or >$0.50; Sundays get a $1 allowance for the gmail-audit), balance under $5, or the key's spending limit is >80% used.
import json, os, statistics, urllib.request
from datetime import datetime, timezone
from pathlib import Path
env = dict(l.split("=", 1) for l in Path("/home/hermes/.hermes/.env").read_text().splitlines() if "=" in l and not l.startswith("#"))
H = {"Authorization": "Bearer " + env["OPENROUTER_API_KEY"].strip('"')}
get = lambda p: json.load(urllib.request.urlopen(urllib.request.Request("https://openrouter.ai/api/v1/" + p, headers=H), timeout=30))["data"]
cr, key = get("credits"), get("key")
remaining = cr["total_credits"] - cr["total_usage"]
today_usd = key.get("usage_daily") or 0.0
day = datetime.now(timezone.utc).date().isoformat()          # usage_daily is a UTC day
hist_f = Path(os.environ["ALERT_STATE"]) / "daily.json"
hist = json.loads(hist_f.read_text()) if hist_f.exists() else {}
hist[day] = max(hist.get(day, 0), today_usd)
hist = dict(sorted(hist.items())[-60:]); hist_f.write_text(json.dumps(hist))
prior = [v for d, v in hist.items() if d != day][-14:]
normal = statistics.median(prior) if len(prior) >= 3 else None
# Sundays carry the weekly gmail-audit (Opus, ~$0.93 as measured); allow for it so the alert only fires on real excess.
AUDIT_ALLOWANCE = 1.00 if datetime.now(timezone.utc).weekday() == 6 else 0.0
extra = today_usd - AUDIT_ALLOWANCE
if extra > 0.50 or (normal and extra > 3 * normal and extra > 0.15):
    usual = f"usual ~${normal:.2f}/day" if normal else "no baseline yet"
    print(f"spike-{day}\tAI spend today is ${today_usd:.2f} ({usual}). Something may be looping — check the System page.\tlog")
if remaining < 5:
    print(f"balance\tOpenRouter balance is ${remaining:.2f}. Top up: https://openrouter.ai/settings/credits")
if key.get("limit") and key.get("limit_remaining") is not None and key["limit_remaining"] < 0.2 * key["limit"]:
    print(f"limit\tOpenRouter key has ${key['limit_remaining']:.2f} of its ${key['limit']:.0f} limit left — Hermes stops when it hits zero.")
