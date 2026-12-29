# Facts for the Sunday weekly-checkin cron (stdout is injected into the agent's prompt).
# Deterministic: the script measures, the agent only judges and writes.
import hashlib, json, re, sys, urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import private_settings  # noqa: E402
import taskstore  # noqa: E402

HOME = Path("/home/hermes")
VAULT = HOME / "vault"
NOW = datetime.now().astimezone()
START = NOW - timedelta(days=7)
TOKEN = taskstore.key()
TIME_LABELS = {"m.10", "m.30", "m.60", "m.240"}
out = []
p = out.append


def todoist(path, **q):
    return taskstore.pages(path, TOKEN, **q)


p(f"# Weekly system facts — {START:%a %b %-d} → {NOW:%a %b %-d %Y}\n")

# 1. Scheduled jobs
p("## Scheduled jobs")
jobs = json.loads((HOME / ".hermes/cron/jobs.json").read_text())["jobs"]
for j in sorted(jobs, key=lambda j: j["name"].lower()):
    if not j.get("enabled", True):
        continue
    runs = fails = 0
    d = HOME / ".hermes/cron/output" / j["id"]
    for f in (d.glob("*.md") if d.exists() else []):
        try:
            ts = datetime.strptime(f.stem, "%Y-%m-%d_%H-%M-%S").astimezone()
        except ValueError:
            continue
        if ts >= START:
            runs += 1
            # Only the model's reply: the header above "## Response" is boilerplate that always says "failed".
            body = f.read_text(errors="ignore").split("\n## Response", 1)[-1][:5000]
            if re.search(r"Traceback|\bERROR\b|\[CRON_FAILURE\]|failed", body):
                fails += 1
    nra = j.get("next_run_at")
    stuck = bool(nra and datetime.fromisoformat(nra) < NOW - timedelta(minutes=15))
    if not j.get("last_run_at") and not stuck:
        p(f"- {j['name']} ({j['schedule_display']}): NEW — created {(j.get('created_at') or '?')[:16]}, first run {(nra or '?')[:16]}; not a failure")
        continue
    p(f"- {j['name']} ({j['schedule_display']}): last={j.get('last_status')} at {(j.get('last_run_at') or 'never')[:16]}; "
      f"runs kept this week={runs} (retention 50), runs mentioning errors={fails}"
      + (f"; LAST ERROR: {j['last_error'][:200]}" if j.get("last_error") else "")
      + (f"; DELIVERY ERROR: {j['last_delivery_error'][:200]}" if j.get("last_delivery_error") else "")
      + ("; SCHEDULER BEHIND (next_run_at in the past)" if stuck else ""))

# 2. Heartbeat gaps (container + scheduler liveness)
p("\n## Heartbeat (every 5 min → HA watchdog)")
hb = HOME / ".hermes/logs/heartbeat.log"
beats = [datetime.fromisoformat(l.strip()) for l in (hb.read_text().splitlines() if hb.exists() else []) if l.strip()]
beats = [b for b in beats if b >= START]
if not beats:
    p("- NO heartbeats logged this week.")
else:
    p(f"- {len(beats)} beats; log covers from {beats[0]:%a %-I:%M %p} (expected ~{int((NOW - max(beats[0], START)).total_seconds() // 300)})")
    gaps = [(a, b) for a, b in zip(beats, beats[1:]) if (b - a) > timedelta(minutes=15)]
    if (NOW - beats[-1]) > timedelta(minutes=15):
        gaps.append((beats[-1], NOW))
    p("- gaps >15 min: " + ("; ".join(f"{a:%a %-I:%M %p} → {b:%a %-I:%M %p} ({(b - a).total_seconds() / 3600:.1f}h)" for a, b in gaps) or "none"))

# 3. Capture pipeline
p("\n## Capture drain (phone → Todoist)")
lines = []
for l in (VAULT / "_hermes/logs/capture-drain.md").read_text().splitlines():
    m = re.match(r"- (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) — (.*)", l)
    if m and datetime.fromisoformat(m[1]).astimezone() >= START:
        lines.append(m[2])
p(f"- {len(lines)} captures routed; needs-triage={sum('needs-triage' in l for l in lines)}; "
  f"fast-path={sum('[fast]' in l for l in lines)}; duplicates={sum('duplicate' in l for l in lines)}")
for l in [l for l in lines if "needs-triage" in l][:10]:
    p(f"  - triage: {l[:160]}")

# 4. Todoist health
p("\n## Todoist")
projects = {x["id"]: x["name"] for x in todoist("projects")}
tasks = todoist("tasks")
# Family requests the owner hasn't acted on are counted, never quoted: this text reaches a vault log.
requests = [t for t in tasks if {"via-family", "needs-triage"} <= set(t.get("labels", []))]
tasks = [t for t in tasks if t not in requests]
backlog = [t for t in tasks if "backlog" in t.get("labels", [])]
tasks = [t for t in tasks if t not in backlog]  # backlog lives in Todoist now; it isn't the working list
today = NOW.date()
inbox = [t for t in tasks if projects.get(t["project_id"]) == "Inbox"]
over = [t for t in tasks if t.get("due") and datetime.fromisoformat(t["due"]["date"][:10]).date() < today]
untimed = [t for t in tasks if projects.get(t["project_id"]) != "Inbox" and not TIME_LABELS & set(t.get("labels", []))]
nonrec = [t for t in tasks if not (t.get("due") or {}).get("is_recurring")]
done = todoist("tasks/completed/by_completion_date",
               since=START.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               until=NOW.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
p(f"- open={len(tasks)} working, not counting {len(backlog)} backlog (non-recurring={len(nonrec)}; rulebook wants Todoist small, ~20 max); completed this week={len(done)}")
p(f"- Inbox={len(inbox)}" + "".join(f"\n  - inbox: {t['content'][:90]} (added {t.get('added_at', '')[:10]})" for t in inbox))
p(f"- overdue={len(over)}" + "".join(
    f"\n  - overdue {(today - datetime.fromisoformat(t['due']['date'][:10]).date()).days}d: {t['content'][:90]} [{projects.get(t['project_id'])}]"
    for t in sorted(over, key=lambda t: t['due']['date'])))
p(f"- family requests not acted on={len(requests)}")
p(f"- missing a time label (m.10/m.30/m.60/m.240)={len(untimed)}" + "".join(f"\n  - {t['content'][:90]}" for t in untimed[:8]))
p(f"- @waiting with no follow-up date={sum(1 for t in tasks if 'waiting' in t.get('labels', []) and not t.get('due'))}")

# 5. Alerts sent, sync, resources, dashboard
p("\n## Alerts, sync, resources")
pl = HOME / ".hermes/logs/ha-push.log"
pushes = [l.split("\t") for l in (pl.read_text().splitlines() if pl.exists() else [])]
pushes = [x for x in pushes if len(x) >= 2 and datetime.fromisoformat(x[0]) >= START]
p(f"- phone pushes sent={len(pushes)}: " + ", ".join(sorted({x[1] for x in pushes})))
conf = [str(f.relative_to(VAULT)) for d in ("areas", "resources", "_hermes", "notes") for f in (VAULT / d).rglob("*sync-conflict*")]
p(f"- Syncthing conflict files={len(conf)}" + "".join(f"\n  - {c}" for c in conf[:5]))
mem = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
p(f"- container memory available={mem['MemAvailable'] / 1048576:.1f} GB of {mem['MemTotal'] / 1048576:.1f}; load={open('/proc/loadavg').read().split()[:3]}")
dash = HOME / "dashboard/index.html"
if dash.exists():
    age = (NOW - datetime.fromtimestamp(dash.stat().st_mtime).astimezone()).total_seconds() / 60
    p(f"- dashboard last built {age:.0f} min ago")

# 6. Last week's adjustments, to judge follow-through
wk = sorted((VAULT / "_hermes/logs/weekly-checkin").glob("*.md")) if (VAULT / "_hermes/logs/weekly-checkin").exists() else []
if wk:
    m = re.search(r"## 🔧 Adjustments.*?(?=^## |\Z)", wk[-1].read_text(), re.S | re.M)
    p(f"\n## Last check-in's adjustments ({wk[-1].stem})\n" + (m.group(0).strip() if m else "(none recorded)"))
else:
    p("\n## Last check-in's adjustments\n(first check-in — none)")

# 7. Docs drift — specs in resources/task-system/ must match what is actually running
p("\n## Docs drift (resources/task-system/)")
SPECS = VAULT / "resources/task-system"
drift = []
jobs_spec = (SPECS / "05-scheduled-jobs.md").read_text()
drift += [f"cron job '{j['name']}' is not in 05-scheduled-jobs.md" for j in jobs
          if j.get("enabled", True) and j["name"] not in jobs_spec]
words_file = HOME / ".hermes/scripts/jobs.about.json"  # what the list of jobs says of each
if words_file.is_file():
    words = json.loads(words_file.read_text())
    drift += [f"cron job '{j['name']}' has no words in jobs.about.json" for j in jobs if j.get("enabled", True) and j["name"] not in words]
alert_spec = (SPECS / "03-alerting.md").read_text()
drift += [f"alert module '{f.stem}' is not in 03-alerting.md" for f in sorted((HOME / ".hermes/alerts/modules").glob("*.py"))
          if f.stem not in alert_spec]
RELEASES = HOME / ".hermes/releases"
if (RELEASES / "current").is_file():
    n = (RELEASES / "current").read_text().strip()
    rows = (l.split(" ", 2) for l in (RELEASES / n / "manifest").read_text().splitlines() if l and not l.startswith("#"))
    installed = {HOME / path: digest for digest, _, path in rows}
    for f in (HOME / ".hermes/alerts/modules").glob("*.py"):
        installed.setdefault(f, "")  # a module no install put there
    for live, digest in sorted(installed.items()):
        if not live.exists():
            drift.append(f"{live} is in install {n} but gone from Hermes")
        elif hashlib.sha256(live.read_bytes()).hexdigest() != digest:
            drift.append(f"{live} differs from install {n} (edited on Hermes, or copied there outside the install)")
else:
    drift.append("no numbered install is recorded on Hermes, so edited files can't be seen")
p("\n".join(f"- {d}" for d in drift) or "- none")

# 8. Alert-review notes nobody has acted on (the owner's notes on the Alerts page wait for a Claude Code session)
p("\n## Alert-review notes waiting for Claude")
rv = json.loads((HOME / ".hermes/alerts/reviews.json").read_text()) if (HOME / ".hermes/alerts/reviews.json").exists() else {}
wait = sorted((v for v in rv.values() if v.get("note") and not v.get("resolved")), key=lambda v: v["ts"])
p("\n".join(f"- {v['ts'][:10]} ({(NOW - datetime.fromisoformat(v['ts'])).days}d) {v['id']}: {v['msg'][:80]} — “{v['note'][:120]}”" for v in wait)
  + (f"\n(Hermes can't change alert modules: ask {private_settings.owner()} to run a Claude Code session — 'work the alert notes'.)" if wait else "") or "- none")

# 9. Claude cost: `cost-facts` runs on the Mac and Syncthing brings its trend here. The lines always go to the log;
# they reach the check-in (and so the owner's phone) only once they have said yes: the file _hermes/cost-in-checkin exists.
import costsection  # noqa: E402
COST = VAULT / "_hermes/logs/cost"
cost_lines = costsection.section(costsection.rows(COST / "trend.jsonl"), NOW.date().isoformat())
if cost_lines:
    COST.mkdir(parents=True, exist_ok=True)
    (COST / "checkin-section.md").write_text("\n".join(cost_lines) + "\n")
    if (VAULT / "_hermes/cost-in-checkin").exists():
        p("\n" + "\n".join(cost_lines))

print("\n".join(out))
