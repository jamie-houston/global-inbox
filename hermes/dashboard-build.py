# Task dashboard builder — writes the pages in /home/hermes/dashboard/ (index=Home, tasks, projects, alerts, activity, system).
# --no-agent Hermes cron every 10 min; prints nothing (silent delivery).
# Sources: Todoist API, Google Calendar (google-workspace skill), vault project frontmatter,
# Hermes jobs.json, capture-drain log, ha-push log, heartbeat log, latest weekly check-in.
# Never reads private/ (Hermes boundary). Served by dashboard-server.py, tailnet-only (`dashboard_url` in private.json)
import html, json, os, re, subprocess, sys, urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tasklines as tl  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("what_now", os.path.join(os.path.dirname(os.path.abspath(__file__)), "what-now.py"))
wn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wn)

HOME = Path("/home/hermes")
VAULT = HOME / "vault"
NOTE_LINK = f"obsidian://open?vault={wn.private_settings.need('vault_name')}&file="
OUT = HOME / "dashboard" / "index.html"
NOW = datetime.now().astimezone()
TODAY = NOW.date()
TOKEN = wn.key()
errors = []
e = html.escape


def todoist(path, **q):
    return wn.pages(path, TOKEN, **q)


def safe(label, fn, default):
    try:
        return fn()
    except Exception as ex:
        errors.append(f"{label}: {ex}")
        return default


projects = safe("todoist projects", lambda: {p["id"]: p["name"] for p in todoist("projects")}, {})
tasks = safe("todoist tasks", lambda: todoist("tasks"), [])
# A `backlog` task is not a working task — kept out of every Home list, used only as a project's backlog.
backlog_tasks = [t for t in tasks if "backlog" in t.get("labels", [])]
tasks = [t for t in tasks if "backlog" not in t.get("labels", [])]
since = (NOW - timedelta(days=7)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
until = NOW.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
completed = safe("todoist completed", lambda: todoist("tasks/completed/by_completion_date", since=since, until=until), [])


def due_date(t):
    d = (t.get("due") or {}).get("date")
    return datetime.fromisoformat(d[:10]).date() if d else None


def prio(t):  # API 4 = p1
    return 5 - t["priority"]


TIME_LABELS = {"m.10": "10 min", "m.30": "30 min", "m.60": "1 hr", "m.240": "½ day"}
CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>'


def task_li(t, show_project=True, due_badge=True, tick=True):
    # One row: tick (closes it in Todoist after a 4 s undo window) · title · area · @context · time · badges.
    labels = t.get("labels", [])
    dd = due_date(t)
    meta = [projects.get(t["project_id"], "?")] if show_project else []
    meta += ["@" + l for l in labels if l in ("phone", "errands", "computer", "home", "online", "driving", "waiting")][:1]
    meta += [TIME_LABELS[l] for l in labels if l in TIME_LABELS][:1]
    badges = []
    if dd and due_badge:
        cls = "over" if dd < TODAY else ("today" if dd == TODAY else "")
        word = "Overdue" if dd < TODAY else ("Today" if dd == TODAY else dd.strftime("%a %b %-d"))
        badges.append(f'<span class="badge {cls}">{word}</span>')
    if prio(t) <= 2:
        badges.append(f'<span class="badge p{prio(t)}">P{prio(t)}</span>')
    via = next((l[4:] for l in labels if l.startswith("via-")), None)
    by = next((l[6:] for l in labels if l.startswith("filed-")), None)
    src = f' title="created via {e(via)}{f" → {e(by)}" if by else ""}"' if via else ""
    btn = (f'<button class="tick" data-tid="t{t["id"]}" aria-label="Mark done: {e(t["content"])}"><span>{CHECK}</span></button>'
           if tick else "")
    return (f'<li class="task{" over" if dd and dd < TODAY else ""}{"" if tick else " notick"}">{btn}<div class="body">'
            f'<a href="{wn.LINK}{t["id"]}"{src}>{e(t["content"])}</a>'
            f'<div class="meta">{e(" · ".join(meta))}</div></div><div class="badges">{"".join(badges)}</div></li>')


def grouped(ts, limit=None):
    # Overdue / Today / Soon headings; `limit` caps the rows shown across all three (Home).
    groups = [("Overdue", "over", [t for t in ts if due_date(t) and due_date(t) < TODAY]),
              ("Today", "", [t for t in ts if due_date(t) == TODAY]),
              ("Soon", "", [t for t in ts if not due_date(t) or due_date(t) > TODAY])]
    out, n = [], 0
    for name, cls, g in groups:
        shown = g if limit is None else g[:max(0, limit - n)]
        if not shown:
            continue
        n += len(shown)
        count = f" · {len(g)}" if cls else ""
        out.append(f'<h3 class="grp {cls}">{name}{count}</h3><ul>{"".join(task_li(t, due_badge=name == "Soon") for t in shown)}</ul>')
    return "".join(out), n


def ul(items, empty):
    return f'<ul>{"".join(items)}</ul>' if items else f'<p class="empty">{empty}</p>'


# ---- Waiting on you / being sorted ----
inbox_id = next((k for k, v in projects.items() if v == "Inbox"), None)
sorting = [t for t in tasks if "capture" in t.get("labels", []) and "needs-triage" not in t.get("labels", [])]
family = [t for t in tasks if {"via-family", "needs-triage"} <= set(t.get("labels", []))]
sorting = [t for t in sorting if t not in family]
triage = [t for t in tasks if t not in sorting and t not in family and ("needs-triage" in t.get("labels", []) or t["project_id"] == inbox_id)]
untimed = [t for t in tasks if t not in family and t["project_id"] != inbox_id and not any(l in TIME_LABELS for l in t.get("labels", []))]

# ---- Today & soon ----
waiting = [t for t in tasks if "waiting" in t.get("labels", [])]
soon = [t for t in tasks if t not in waiting and (
    (due_date(t) and due_date(t) <= TODAY + timedelta(days=7)) or (not due_date(t) and prio(t) <= 2))]
soon.sort(key=lambda t: (due_date(t) or TODAY + timedelta(days=30), -t["priority"]))


def calendar():
    gw = HOME / ".hermes/skills/productivity/google-workspace/scripts"
    r = subprocess.run([str(HOME / ".hermes/hermes-agent/venv/bin/python"), "google_api.py", "calendar", "list", "--max", "30"],
                       cwd=gw, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-200:])
    return json.loads(r.stdout)


def cal_html(evs):
    out, last_day = [], None
    for ev in evs:
        s = ev["start"]
        dt = datetime.fromisoformat(s) if "T" in s else None
        day = (dt.date() if dt else datetime.fromisoformat(s).date())
        if day != last_day:
            label = "Today" if day == TODAY else ("Tomorrow" if day == TODAY + timedelta(days=1) else day.strftime("%a, %b %-d"))
            out.append(("</ul>" if last_day else "") + f'<h3 class="grp">{label}</h3><ul>')
            last_day = day
        when = dt.strftime("%-I:%M %p").lower() if dt else "all day"
        out.append(f'<li class="ev"><span class="when">{when}</span><span>{e(ev["summary"])}</span></li>')
    return "".join(out) + ("</ul>" if out else "")


events = safe("calendar", calendar, [])

# ---- Projects (vault frontmatter; never private/) ----
def frontmatter(p):
    txt = p.read_text(errors="ignore")
    if not txt.startswith("---"):
        return None, txt
    end = txt.find("\n---", 3)
    fm = {}
    for line in txt[3:end].splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.split("#")[0].strip()
    return fm, txt[end + 4:]


# Same items and filter What now? lists with Any time / Anywhere, so "N tasks" and the list cannot disagree.
wn_items = safe("what-now items", lambda: wn.todoist_items(TOKEN), [])
proj_rows = []
for p in sorted((VAULT / "areas").rglob("*.md")):
    try:
        fm, body = frontmatter(p)
    except Exception:
        continue
    if not fm or fm.get("type") != "project" or fm.get("status") not in ("active", "warm"):
        continue
    label = fm.get("todoist-label", "")
    live = [t for t in tasks if label and label in t.get("labels", [])]
    live.sort(key=lambda t: (-t["priority"], due_date(t) or TODAY + timedelta(days=999)))
    if live:
        nxt = f'Next: <a href="{wn.LINK}{live[0]["id"]}">{e(live[0]["content"])}</a>'
        if len(live) > 1:
            nxt += f' <span class="muted">+{len(live) - 1}</span>'
        nxt = f'<div class="next">{nxt}</div>'
    else:
        bl = sorted((t for t in backlog_tasks if label and label in t.get("labels", [])), key=lambda t: -t["priority"])
        first = bl[0]["content"] if bl else \
            next((tl.title_of(rest) for _, rest in tl.open_lines(p.read_text(errors="ignore"))), "")
        nxt = (f'<div class="next">Next: {e(first[:90])} <span class="tag">backlog</span></div>' if first
               else '<div class="next warn">No next action — pick one from its backlog</div>')
    rel = p.relative_to(VAULT).as_posix()
    link = NOTE_LINK + urllib.parse.quote(rel[:-3])
    prio_rank = {"high": 0, "med": 1, "low": 2}.get(fm.get("priority", ""), 3)
    area = e(fm.get("area", "").capitalize())
    head = f'<div class="row"><a href="{link}">{e(p.stem)}</a><span class="area">{area}</span></div>'
    n = len(wn.pick(wn_items, None, None, wn.project_query(label, wn_items))[0]) if label and wn_items else None
    count = ("" if n is None else
             f'<a class="pn" href="tasks.html?project={urllib.parse.quote(label)}">{n} task{"" if n == 1 else "s"}</a>' if n
             else '<span class="pn">0 tasks</span>')
    head_p = f'<div class="row"><a href="{link}">{e(p.stem)}</a><span class="area">{area}</span>{count}</div>'
    # Sort: due bucket (overdue/today, then within 7 days) by earliest due, then last activity, then priority.
    items = wn.pick(wn_items, None, None, wn.project_query(label or p.stem, wn_items))[0] if wn_items else []
    dues = sorted({i["due"] for i in items if i["due"]} | {due_date(t).isoformat() for t in live if due_date(t)})
    first_due = datetime.fromisoformat(dues[0]).date() if dues else None
    bucket = 0 if first_due and first_due <= TODAY else 1 if first_due and first_due <= TODAY + timedelta(days=7) else 2
    log_dates = re.findall(r"^- (\d{4}-\d{2}-\d{2})", body.split("## Activity log", 1)[1], re.M) if "## Activity log" in body else []
    last = max([datetime.fromtimestamp(p.stat().st_mtime).date()] + [datetime.fromisoformat(d).date() for d in log_dates])
    days = (TODAY - last).days
    why = (f'<span class="chip over">{sum(d <= TODAY.isoformat() for d in dues)} due</span>' if bucket == 0 else
           f'<span class="chip today">due {first_due.strftime("%a")}</span>' if bucket == 1 else
           f'<span class="chip">active {"today" if days <= 0 else f"{days}d ago"}</span>')
    chips = (f'<div class="chips">{why}<span class="chip">{e(fm.get("status"))}</span>'
             + (f'<span class="chip">{e(fm.get("priority"))} priority</span>' if fm.get("priority") else "")
             + (f'<span class="chip">target {e(fm["target"])}</span>' if fm.get("target") else "")
             + f'<button class="btn ghost" data-archive="{e(rel)}">Archive</button></div>')
    proj_rows.append((bucket, first_due.isoformat() if bucket < 2 else "", -last.toordinal(), prio_rank,
                      f'<li class="proj">{head_p}{nxt}{chips}</li>', f'<li class="proj">{head}{nxt}</li>'))
proj_rows.sort(key=lambda r: r[:4])

# ---- System status ----
jobs = safe("jobs.json", lambda: json.loads((HOME / ".hermes/cron/jobs.json").read_text())["jobs"], [])
job_items, bad_jobs = [], 0
for j in sorted(jobs, key=lambda j: j["name"].lower()):
    if not j.get("enabled", True):
        continue
    ok = j.get("last_status") in ("ok", None) and not j.get("last_delivery_error")
    nra = j.get("next_run_at")
    stuck = nra and datetime.fromisoformat(nra) < NOW - timedelta(minutes=15)
    if not ok or stuck:
        bad_jobs += 1
    lr = j.get("last_run_at")
    when = datetime.fromisoformat(lr).strftime("%a %-I:%M %p").lower() if lr else "never"
    why = e((j.get("last_error") or j.get("last_delivery_error") or ("scheduler behind" if stuck else ""))[:120])
    job_items.append(f'<li class="{"bad" if (not ok or stuck) else ""}">{"✅" if ok and not stuck else "❌"} {e(j["name"])}'
                     f' <span class="muted">· {when}</span>{f"<div class=muted>{why}</div>" if why else ""}</li>')

hb_log = HOME / ".hermes/logs/heartbeat.log"
last_hb = safe("heartbeat log", lambda: hb_log.read_text().splitlines()[-1].strip(), "")
mem = safe("meminfo", lambda: {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}, {})
mem_avail = f'{mem.get("MemAvailable", 0) / 1048576:.1f} GB free' if mem else "?"
conflicts = safe("conflicts", lambda: sum(1 for d in ("areas", "resources", "_hermes", "notes")
                                         for _ in (VAULT / d).rglob("*sync-conflict*")), 0)

# ---- Activity (7 days) ----
acts = []
cutoff = TODAY - timedelta(days=7)
drain = VAULT / "_hermes/logs/capture-drain.md"
for line in safe("drain log", lambda: drain.read_text().splitlines(), []):
    m = re.match(r"- (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) — (.*)", line)
    if m and datetime.fromisoformat(m[1]).date() >= cutoff:
        kind = "triage" if "needs-triage" in m[3] else "filed"
        acts.append((f"{m[1]} {m[2]}", kind, m[3]))
for t in completed:
    ts = datetime.fromisoformat(t["completed_at"].replace("Z", "+00:00")).astimezone()
    acts.append((ts.strftime("%Y-%m-%d %H:%M"), "done", t["content"]))
push_log = HOME / ".hermes/logs/ha-push.log"
for line in safe("push log", lambda: push_log.read_text().splitlines() if push_log.exists() else [], []):
    parts = line.split("\t")
    if len(parts) >= 3 and datetime.fromisoformat(parts[0][:10]).date() >= cutoff:
        acts.append((parts[0][:16].replace("T", " "), "push", f"{parts[1]} — {parts[2][:120]}"))
acts.sort(reverse=True)

# ---- Latest weekly check-in ----
wk_dir = VAULT / "_hermes/logs/weekly-checkin"
wk = sorted(wk_dir.glob("*.md")) if wk_dir.exists() else []

# ---- Alert history → activity feed ----
alert_hist = HOME / ".hermes/alerts/history.log"
for line in safe("alert history", lambda: alert_hist.read_text().splitlines() if alert_hist.exists() else [], []):
    parts = line.split("\t")
    if len(parts) >= 4 and datetime.fromisoformat(parts[0][:10]).date() >= cutoff:
        acts.append((parts[0][:16].replace("T", " "), "alert", f"[{parts[1]} → {parts[2]}] {parts[3][:140]}"))
acts.sort(reverse=True)


def friendly(ts):  # "YYYY-MM-DD 14:01" → "Today 2:01 pm" / "Fri 7:25 pm" / "<Mon D>, 4:15 pm"
    dt = datetime.fromisoformat(ts)
    t = dt.strftime("%-I:%M %p").lower()
    if dt.date() == TODAY:
        return f"Today {t}"
    return f'{dt.strftime("%a") if dt.date() > TODAY - timedelta(days=6) else dt.strftime("%b %-d,")} {t}'


def act_li(ts, k, txt):
    return (f'<li class="act"><span class="kind {k}">{k}</span><div class="body"><div>{e(txt)}</div>'
            f'<div class="when">{friendly(ts)}</div></div></li>')


def alert_li(ts, txt):
    m = re.match(r"\[(.+?) → (.+?)\] (.*)", txt)
    src, route, msg = m.groups() if m else ("", "", txt)
    return (f'<li class="al"><div class="top"><span class="when">{friendly(ts)}</span>'
            + (f'<span class="src">{e(src)} → {e(route)}</span>' if src else "") + f'</div><div>{e(msg)}</div></li>')


act_items = [act_li(*a) for a in acts[:150]]
did_items = [act_li(*a) for a in acts if a[1] != "alert"]
alert_items = [alert_li(ts, txt) for ts, k, txt in acts if k == "alert"]

# ---- Answers to captured questions (answer-question.py) ----
# "Done" (POST /api/answers/done) moves an answer into the collapsed Done list; answers-done.json holds the timestamps.
ans_file = HOME / ".hermes/answers.jsonl"
answers = [json.loads(l) for l in safe("answers", lambda: ans_file.read_text().splitlines() if ans_file.exists() else [], []) if l.strip()][-20:][::-1]
done_file = HOME / ".hermes/answers-done.json"
done_ts = set(safe("answers done", lambda: json.loads(done_file.read_text()) if done_file.exists() else [], []))


def ans_new_html(a):  # long answers clamp to 4 lines until "Read full answer"
    return (f'<article class="ans"><div class="when">{friendly(a["ts"][:16].replace("T", " "))}</div><div class="q">{e(a["question"])}</div>'
            f'<div class="a">{e(a["answer"])}</div><div class="row"><button class="btn" data-expand>Read full answer</button>'
            f'<button class="btn ghost" data-done="{e(a["ts"])}">Mark read</button></div></article>')


def ans_done_li(a):
    return (f'<li><details><summary><span class="when">{friendly(a["ts"][:16].replace("T", " "))}</span> {e(a["question"])}</summary>'
            f'<div class="muted" style="white-space:pre-wrap;margin-top:6px">{e(a["answer"])}</div></details></li>')


ans_new = [ans_new_html(a) for a in answers if a["ts"] not in done_ts]
ans_done = [ans_done_li(a) for a in answers if a["ts"] in done_ts][:10]
ans_html = ("".join(ans_new) or '<p class="empty">No new answers.</p>') + (
    f'<details class="fold"><summary>{len(ans_done)} earlier answer{"s" if len(ans_done) != 1 else ""}</summary><ul>{"".join(ans_done)}</ul></details>'
    if ans_done else "")

# ---- Task audit: Todoist activity log (added / completed / changed / removed) + what the daily sweep did ----
AUDIT_DAYS = 14


def activities():
    out, cursor = [], None
    cut = (NOW - timedelta(days=AUDIT_DAYS)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    for _ in range(8):
        q = {"object_type": "item", "limit": 100, **({"cursor": cursor} if cursor else {})}
        r = wn.http(f"{wn.TODOIST}/activities?{urllib.parse.urlencode(q)}", TOKEN, timeout=20)
        for ev in r["results"]:
            if ev["event_date"] < cut:
                return out
            out.append(ev)
        cursor = r.get("next_cursor")
        if not cursor:
            break
    return out


def who(client):
    c = client or ""
    if c.startswith("Todoist"):
        return "you · Todoist app"
    if c.startswith("Tasker"):
        return "phone capture"
    if c.startswith(("node", "axios")):
        return "Hermes agent"
    if c.startswith("python"):
        return "Hermes script"
    return (c.split("/")[0][:24] or "unknown")


sweep_audit = {}
for line in safe("sweep audit", lambda: (VAULT / "_hermes/logs/task-sweep-audit.md").read_text().splitlines(), []):
    m = re.match(r'- \S+ \S+ — "(.+)" \(completed (\d{4}-\d{2}-\d{2})\) → (.*)$', line)
    if m:
        sweep_audit[(m[1].lower(), m[2])] = m[3]
AUDIT_KIND = {"added": ("added", "➕", "Added"), "completed": ("done", "✅", "Completed"), "uncompleted": ("changed", "↩️", "Reopened"),
              "updated": ("changed", "✏️", "Changed"), "moved": ("changed", "📦", "Moved"), "deleted": ("removed", "🗑️", "Removed")}
audit_rows, audit_seen, audit_counts = [], set(), {"added": 0, "done": 0, "changed": 0, "removed": 0}
open_change = {}  # object_id -> its latest "changed" row, so a burst of edits to one task is one row (×N)
for ev in safe("todoist activity", activities, []):
    kind = AUDIT_KIND.get(ev["event_type"])
    ex = ev.get("extra_data") or {}
    title = html.unescape(ex.get("content") or "")
    key = (ev["event_date"][:16], ev["event_type"], ev["object_id"])
    if not kind or not title or key in audit_seen:
        continue
    audit_seen.add(key)
    k, icon, verb = kind
    when = datetime.fromisoformat(ev["event_date"].replace("Z", "+00:00")).astimezone()
    if k == "changed":
        row = open_change.get(ev["object_id"])
        if row and row["when"] - when < timedelta(minutes=30):  # events arrive newest first
            row["n"] += 1
            row["who"].add(who(ex.get("client")))
            if ev["event_type"] == "moved":
                row["moved"] = projects.get(ex.get("destination_project_id"), "?")
            continue
    audit_counts[k] += 1
    row = {"k": k, "icon": icon, "verb": verb, "when": when, "title": title, "n": 1, "who": {who(ex.get("client"))},
           "raw": ex.get("client", ""), "proj": projects.get(ev.get("parent_project_id"), ""),
           "moved": projects.get(ex.get("destination_project_id"), "?") if ev["event_type"] == "moved" else ""}
    if k == "done":
        dec = sweep_audit.get((title.lower(), when.strftime("%Y-%m-%d")))
        row["dec"] = dec
        row["fresh"] = NOW - when < timedelta(hours=27)
    audit_rows.append(row)
    if k == "changed":
        open_change[ev["object_id"]] = row


def audit_li(r):
    chips = [f'<span class="chip" title="{e(r["raw"])}">{e(", ".join(sorted(r["who"])))}</span>']
    if r["proj"]:
        chips.append(f'<span class="chip proj">{e(r["proj"])}</span>')
    if r["moved"]:
        chips.append(f'<span class="chip">→ {e(r["moved"])}</span>')
    if r["k"] == "done":
        dec = r.get("dec")
        chips.append(f'<span class="chip {"warn" if dec and dec.startswith("NOT") else "time"}">log: {e(dec)}</span>' if dec
                     else '<span class="chip">log: not swept yet</span>' if r["fresh"]
                     else '<span class="chip">log: not recorded (before the audit log)</span>')
    times = f' <span class="muted">×{r["n"]}</span>' if r["n"] > 1 else ""
    return (f'<li data-k="{r["k"]}"><span class="when">{e(r["when"].strftime("%m-%d %H:%M"))}</span> {r["icon"]} <b>{r["verb"]}</b>{times} {e(r["title"])}'
            f'<div class="chips">{"".join(chips)}</div></li>')


audit_li_html = [audit_li(r) for r in audit_rows]
audit_html = (f'<div class="filters"><button class="on" data-a="all">All {len(audit_rows)}</button>'
              + "".join(f'<button data-a="{k}">{lbl} {audit_counts[k]}</button>' for k, lbl in
                        (("added", "Added"), ("done", "Completed"), ("changed", "Changed"), ("removed", "Removed")))
              + f'</div><ul id="auditlist">{"".join(audit_li_html[:400]) or "<li class=empty>No task activity.</li>"}</ul>'
              + '<p class="muted" style="font-size:13px;margin-top:8px">Source: Todoist activity log. “log:” = what the 6am sweep did with a completed task; '
                'its record is <code>_hermes/logs/task-sweep-audit.md</code> in the vault, so an agent can audit it too.</p>')
AUDIT_JS = ("document.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-a]').forEach(x=>x.classList.toggle('on',x===b));"
            "document.querySelectorAll('#auditlist li[data-k]').forEach(li=>li.style.display=(b.dataset.a==='all'||li.dataset.k===b.dataset.a)?'':'none')});")

# ---- Alert reviews (Activity page): the owner's dismiss / snooze / notes, from alerts/reviews.log; follow-up state from reviews.json ----
def _alert_reviews():
    sys.path.insert(0, str(HOME / ".hermes/alerts"))
    import alertlib
    names = {m["id"]: m["name"] for m in alertlib.modules()}
    pending = {k: v for k, v in alertlib.load_json(alertlib.REVIEWS, {}).items()}
    rows = []
    for l in reversed(alertlib.REVIEW_LOG.read_text().splitlines()[-300:] if alertlib.REVIEW_LOG.exists() else []):
        r = json.loads(l)
        ev = r["event"]
        label = {"dismiss": "Dismissed", "snooze": "😴 Snoozed", "undo": "Undone", "followed-up": "🔧 Followed up"}.get(ev, ev)
        extra = f' until {e(r["until"][5:10])}' if r.get("until") else ""
        note = f'<div class="muted" style="font-size:13px">{"Claude: " + e(r["fixed"]) if r.get("fixed") else "Note: “" + e(r["note"]) + "”" if r.get("note") else ""}</div>'
        cur = pending.get(f'{r["id"]}|{r["key"]}')
        state = ""
        if ev in ("dismiss", "snooze") and r.get("note") and cur and cur["ts"] == r["ts"]:
            state = '<span class="chip">' + (f'fixed' if cur["resolved"] else "waiting for Claude") + "</span>"
        rows.append(f'<li><span class="when">{e(r["ts"][5:16].replace("T", " "))}</span> <b>{e(names.get(r["id"], r["id"]))}</b> '
                    f'<span class="chip">{label}{extra}</span> {state}<div class="muted" style="font-size:13px">{e(r["msg"])}</div>{note}</li>')
    return rows


alert_review_rows = safe("alert reviews", _alert_reviews, [])

# ---- Render: one page per need, shared header (the redesign: Plex type, line icons, tabs on top on every screen) ----
status_ok = bad_jobs == 0 and not errors and conflicts == 0
problems = (f"{bad_jobs} job problem{'s' if bad_jobs != 1 else ''}" if bad_jobs else "") or (
    f"{len(errors)} source error{'s' if len(errors) != 1 else ''}" if errors else "") or (f"{conflicts} sync conflict{'s' if conflicts != 1 else ''}" if conflicts else "")
built = NOW.strftime('%-I:%M %p').lower()
built_long = NOW.strftime('%a %b %-d, %-I:%M %p').replace('AM', 'am').replace('PM', 'pm')
_I = '<svg viewBox="0 0 24 24" aria-hidden="true">{}</svg>'
def _email_open():
    import reviewlib
    return len(reviewlib.open_items(reviewlib.load(), "email"))


email_open = safe("email review", _email_open, 0)
NAV = [("index", "Home", _I.format('<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/>')),
       ("tasks", "Tasks", _I.format('<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>')),
       ("board", "Board", _I.format('<rect x="3" y="4" width="5" height="16" rx="1"/><rect x="10" y="4" width="5" height="10" rx="1"/><rect x="17" y="4" width="4" height="13" rx="1"/>')),
       ("review", "Email", _I.format('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>')),
       ("projects", "Projects", _I.format('<path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>')),
       ("alerts", "Alerts", _I.format('<path d="M6 16V11a6 6 0 0112 0v5l2 2H4z"/><path d="M10 21h4"/>')),
       ("activity", "Activity", _I.format('<path d="M3 12h4l3-8 4 16 3-8h4"/>')),
       ("system", "System", _I.format('<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>'))]

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">')

CSS = """
:root{--bg:#f4f3ef;--card:#fff;--ink:#1b1c1a;--muted:#5f625c;--line:#e3e1da;--line2:#eeece6;--accent:#2f6f5e;--accent-ink:#1f5446;--accent-soft:#e4efea;
--btn:#2f6f5e;--red:#b42318;--red-ink:#8e1c13;--red-soft:#fbeae8;--amber:#8a5a00;--amber-ink:#5c3d00;--amber-soft:#fbf3e2;--amber-line:#ebd6a8;
--chip:#efede7;--field:#fbfaf7;--fieldline:#d6d3ca;--ring:#8e918a}
@media (prefers-color-scheme:dark){:root{--bg:#141514;--card:#1d1f1d;--ink:#ececE8;--muted:#a3a69f;--line:#2e302d;--line2:#272926;--accent:#6fc2a8;--accent-ink:#8fd6bf;
--accent-soft:#1e3530;--red:#ff7b72;--red-ink:#ffa198;--red-soft:#3a1f1d;--amber:#e3b341;--amber-ink:#e8c37a;--amber-soft:#2e2615;--amber-line:#4a3b1c;
--chip:#2a2c29;--field:#181a18;--fieldline:#3a3d39;--ring:#7c8079}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 'IBM Plex Sans',system-ui,-apple-system,'Segoe UI',sans-serif}
button,input,select{font:inherit;color:inherit}
a{color:var(--accent-ink);text-decoration:none}a:hover{text-decoration:underline}
svg{fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.wrap{max-width:1200px;margin:0 auto;padding-inline:24px}
.top{position:sticky;top:0;z-index:5;background:var(--card);border-bottom:1px solid var(--line);padding-top:env(safe-area-inset-top)}
.top .wrap{display:flex;align-items:center;gap:8px 20px;min-height:60px}
.brand{display:flex;align-items:center;gap:10px;font-weight:600;font-size:16px;color:var(--ink);height:44px}.brand:hover{text-decoration:none}
.brand i{width:28px;height:28px;border-radius:8px;background:var(--btn);color:#fff;display:grid;place-items:center;font-style:normal;font-size:14px}
.tabs{display:flex;gap:2px;flex:1;overflow-x:auto;scrollbar-width:none}.tabs::-webkit-scrollbar{display:none}
.tabs a{display:flex;align-items:center;gap:8px;height:40px;padding:0 12px;border-radius:8px;color:var(--muted);font-weight:500;white-space:nowrap}
.tabs a:hover{text-decoration:none;color:var(--ink)}.tabs a.on{background:var(--accent-soft);color:var(--accent-ink)}
.tabs svg{width:18px;height:18px;flex:none}
.tabs a{position:relative}.tabs .n{font-size:11px;font-weight:600;padding:0 5px;border-radius:99px;background:var(--chip)}.tabs .n:empty{display:none}
.rbar{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:12px}
.card{max-width:680px}.card h2{margin:8px 0 2px;font-size:18px;overflow-wrap:anywhere}.card h2 a{color:var(--ink)}.card p{margin:10px 0 0;overflow-wrap:anywhere}
.card ul{margin-top:8px;max-height:220px;overflow-y:auto;overflow-wrap:anywhere}
.card .do{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}.card .do .btn{height:48px}.card .do .primary{flex:1 0 100%}
.card input{width:100%;height:48px;margin-top:12px;padding:0 14px;border:1px solid var(--fieldline);border-radius:10px;background:var(--field);color:var(--ink);font-size:16px}
kbd{font:11px 'IBM Plex Mono',ui-monospace,monospace;opacity:.7;margin-left:6px}@media (max-width:700px){kbd{display:none}}
.pill{display:flex;align-items:center;gap:8px;height:36px;padding:0 12px;border-radius:99px;background:var(--accent-soft);color:var(--accent-ink);font-size:13px;font-weight:500;white-space:nowrap}
.pill:before{content:"";width:8px;height:8px;border-radius:50%;background:var(--accent)}.pill:hover{text-decoration:none}
.pill.bad{background:var(--red-soft);color:var(--red-ink);font-weight:600}.pill.bad:before{background:var(--red)}
.head{padding-top:28px}.head h1{margin:0;font-size:28px;line-height:1.2;font-weight:600;letter-spacing:-.01em}.head p{margin:6px 0 0;color:var(--muted)}
main{padding-block:20px 32px;display:flex;flex-direction:column;gap:20px}
.cols{display:flex;flex-wrap:wrap;gap:20px;align-items:flex-start}
.col-main{flex:999 1 560px;min-width:0;display:flex;flex-direction:column;gap:20px}
.col-side{flex:1 1 340px;min-width:0;display:flex;flex-direction:column;gap:20px}
.grid2{display:grid;gap:20px;grid-template-columns:repeat(auto-fill,minmax(min(400px,100%),1fr));align-items:start}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;min-width:0}
section.warnbox{background:var(--amber-soft);border-color:var(--amber-line)}section.warnbox h2,section.warnbox .meta,section.warnbox a.more{color:var(--amber-ink)}
.sh{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin-bottom:4px}
h2{font-size:16px;font-weight:600;margin:0}h2 small{color:var(--muted);font-weight:400;font-size:15px;margin-left:4px}
a.more{font-size:14px;font-weight:500;white-space:nowrap}
a.showmore{display:flex;align-items:center;justify-content:center;height:44px;border-top:1px solid var(--line2);font-size:14px;font-weight:500}
p.note{margin:8px 0 0;font-size:13px;color:var(--muted)}
ul{list-style:none;margin:0;padding:0}li{padding:10px 0;border-top:1px solid var(--line2)}ul>li:first-child{border-top:0}
h3.grp{margin:14px 0 0;padding-bottom:4px;font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
h3.grp.over{color:var(--red)}h3.grp:first-of-type{margin-top:8px}
.muted,.empty{color:var(--muted)}.empty{margin:8px 0}.warn{color:var(--amber)}
.when{font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:13px;color:var(--muted);font-variant-numeric:tabular-nums}
li.task{display:flex;align-items:center;gap:4px;padding:0}li.task.notick{padding-left:4px}
.tick{width:44px;height:48px;flex:none;display:grid;place-items:center;background:none;border:0;padding:0;margin-left:-10px;cursor:pointer}
.tick span{width:20px;height:20px;border-radius:50%;border:1.5px solid var(--ring);display:grid;place-items:center}
.tick svg{width:13px;height:13px;stroke:#fff;stroke-width:3;opacity:0}.tick:hover span{border-color:var(--accent)}
li.over .tick span{border-color:var(--red)}
li.task.done .tick span{background:var(--btn);border-color:var(--btn)}li.task.done .tick svg{opacity:1}
li.task.done .body>a{text-decoration:line-through;color:var(--muted)}li.task.done .badges{display:none}
.task .body{flex:1;min-width:0;padding:8px 0}.task .body>a{color:var(--ink);font-weight:500}
.meta{font-size:13px;color:var(--muted)}
.badges{display:flex;gap:6px;flex:none;align-items:center}
.badge{font-size:12px;font-weight:600;padding:2px 8px;border-radius:6px;background:var(--chip);color:var(--muted);white-space:nowrap}
.badge.over,.badge.p1{background:var(--red-soft);color:var(--red-ink)}.badge.today{background:var(--accent-soft);color:var(--accent-ink)}
.badge.p2{background:var(--amber-soft);color:var(--amber-ink)}
.btn{height:40px;padding:0 14px;border-radius:8px;border:1px solid var(--fieldline);background:var(--card);color:var(--ink);font-size:14px;font-weight:500;cursor:pointer}
.btn.primary{background:var(--btn);border-color:var(--btn);color:#fff;font-weight:600}.btn.ghost{border-color:transparent;background:none;color:var(--muted)}
.btn.sm{height:32px;padding:0 10px;font-size:13px;flex:none}.btn:disabled{opacity:.6}
.chips{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px;align-items:center}
.chip{font-size:12px;padding:1px 8px;border-radius:99px;background:var(--chip);color:var(--muted)}
.chips .btn{height:28px;padding:0 10px;font-size:12px;border-radius:99px}
.chip.over{color:#fff;background:var(--red)}.chip.today{color:var(--accent-ink);background:var(--accent-soft)}.chip.p1{color:var(--red-ink)}.chip.p2{color:var(--amber-ink)}
.chip.time{color:var(--accent-ink)}.chip.warn{color:var(--amber-ink);background:var(--amber-soft)}
.lbl{display:block;font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin:0 0 8px}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px}
.filters button{height:44px;padding:0 16px;border-radius:99px;border:1px solid var(--fieldline);background:var(--card);color:var(--ink);font-size:14px;font-weight:500;cursor:pointer;white-space:nowrap}
.filters button.on{background:var(--btn);border-color:var(--btn);color:#fff}
select{height:40px;padding:0 10px;border-radius:8px;border:1px solid var(--fieldline);background:var(--card);color:var(--ink)}
.nfil{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:8px}.nfil select{width:100%;min-width:0}.nfil .ph{display:none}
form.add{display:flex;gap:8px;margin:0}
form.add input{flex:1 1 240px;min-width:0;height:48px;padding:0 14px;border:1px solid var(--fieldline);border-radius:10px;background:var(--field);font-size:16px}
form.add .btn{height:48px;padding:0 22px;border-radius:10px}
#addmsg{font-size:13px;margin-top:8px;min-height:1em;color:var(--muted)}
li.ev{display:flex;gap:12px;padding:7px 0}li.ev .when{flex:none;width:72px;padding-top:1px}
details.fold{margin-top:4px}details.fold>summary{display:flex;align-items:center;justify-content:space-between;height:44px;border-top:1px solid var(--line2);
color:var(--accent-ink);font-size:14px;font-weight:500;cursor:pointer;list-style:none}details.fold>summary::-webkit-details-marker{display:none}
details.fold>summary:after{content:"";width:8px;height:8px;border-right:2px solid currentColor;border-bottom:2px solid currentColor;transform:rotate(45deg);margin:-4px 6px 0 0}
details.fold[open]>summary:after{transform:rotate(-135deg);margin-top:4px}
li.proj .row{display:flex;align-items:baseline;justify-content:space-between;gap:8px}li.proj .row a{color:var(--ink);font-weight:500}
li.proj .area,li.proj .pn{flex:none;font-size:12px;color:var(--muted)}li.proj .row a.pn{color:var(--muted);font-weight:400;text-decoration:underline}.next{font-size:13px;color:var(--muted);margin-top:2px}.next a{color:inherit;text-decoration:underline}
.next.warn{color:var(--amber);font-weight:500}.tag{font-size:11px;padding:0 6px;border-radius:99px;background:var(--chip)}
li.act{display:flex;gap:10px}.kind{flex:none;min-width:48px;text-align:center;font-size:11px;font-weight:600;padding:2px 6px;border-radius:6px;background:var(--chip);color:var(--muted);align-self:flex-start;margin-top:1px}
.kind.done{background:var(--accent-soft);color:var(--accent-ink)}.kind.alert{background:var(--red-soft);color:var(--red-ink)}.kind.triage{background:var(--amber-soft);color:var(--amber-ink)}
li.act .body{min-width:0}li.act .when,li.al .when{font-size:12px}
li.al .top{display:flex;align-items:center;gap:8px;flex-wrap:wrap}li.al .src{font-size:12px;padding:1px 8px;border-radius:99px;background:var(--chip);color:var(--muted)}
li.al>div:last-child{margin-top:3px;font-size:14px}
.col-side li.al>div:last-child,.col-side li.act .body>div:first-child{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.ans{margin-top:12px;padding:14px;border-radius:10px;background:var(--bg)}.ans .q{font-weight:600;margin-top:4px}
.ans .a{margin-top:6px;white-space:pre-wrap;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}.ans.open .a{display:block}
.ans .row{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
li.bad{color:var(--red)}
pre{white-space:pre-wrap;font:13px/1.5 'IBM Plex Mono',ui-monospace,monospace;margin:8px 0 0}summary{cursor:pointer;font-weight:500}
.alert{padding:12px 0;border-top:1px solid var(--line2)}.alert:first-child{border-top:0}
.alert .top{display:flex;align-items:center;gap:10px;justify-content:space-between}.alert .ctl{display:flex;gap:8px;align-items:center;flex-shrink:0}
.sw{position:relative;width:44px;height:26px;flex-shrink:0}.sw input{opacity:0;width:0;height:0}
.sw span{position:absolute;inset:0;background:var(--fieldline);border-radius:99px;transition:.15s;cursor:pointer}
.sw span:before{content:"";position:absolute;width:20px;height:20px;left:3px;top:3px;background:#fff;border-radius:50%;transition:.15s}
.sw input:checked+span{background:var(--btn)}.sw input:checked+span:before{transform:translateX(18px)}
.subtabs{max-width:1200px;margin:0 auto;padding:16px 24px 0;display:flex;gap:8px;flex-wrap:wrap}
.subtabs button{height:40px;border:1px solid var(--fieldline);background:var(--card);color:var(--ink);border-radius:99px;padding:0 16px;font-size:14px;font-weight:500;cursor:pointer}
.subtabs button.on{background:var(--btn);color:#fff;border-color:var(--btn)}
.st-ok{color:var(--accent-ink)}.st-fired{color:var(--amber-ink)}.st-error{color:var(--red)}
.board{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;align-items:start}
.board section{padding:12px}.board section.drop{border-color:var(--accent);background:var(--accent-soft)}
.board li{overflow-wrap:anywhere}.board li[draggable=true]{cursor:grab}.board li a{color:var(--ink);font-weight:500}
.board li select{height:28px;font-size:12px;margin-top:4px}.board li.pending{opacity:.5}
@media (max-width:900px){.board{grid-template-columns:minmax(0,1fr)}}
.foot{padding-bottom:32px;text-align:center;font-size:13px;color:var(--muted)}
@media (max-width:700px){
 .wrap{padding-inline:16px}.top .wrap{flex-wrap:wrap;gap:0 12px;min-height:0;padding-top:6px}.brand{margin-right:auto}.pill{height:32px}
 .tabs{order:3;flex:1 0 100%;display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:0;margin:2px -16px 0}
 .tabs a{flex-direction:column;justify-content:center;gap:2px;height:52px;padding:0;border-radius:0;font-size:11px;border-bottom:2px solid transparent}
 .tabs .n{position:absolute;top:2px;left:calc(50% + 4px);font-size:10px}
 .tabs a.on{background:none;border-bottom-color:var(--accent);font-weight:600}.tabs svg{width:20px;height:20px}
 .head{padding-top:18px}.head h1{font-size:22px}main{padding-block:14px 24px;gap:12px}.cols,.col-main,.col-side,.grid2{gap:12px}
 section{padding:12px 14px}.filters.scroll{flex-wrap:nowrap;overflow-x:auto;margin:0 -14px 8px;padding:0 14px 2px;scrollbar-width:none}
 .nowpills{display:none}.nfil{grid-template-columns:repeat(2,minmax(0,1fr));margin-top:0}.nfil .ph{display:block}
 .filters.scroll::-webkit-scrollbar{display:none}.filters.seg{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.filters.seg button{border-radius:10px}
 .subtabs{padding:12px 16px 0;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}.subtabs button{flex-shrink:0}
 .alert .top{flex-wrap:wrap}}
"""

POST_JS = "const post=(p,b)=>fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-Dash':'1'},body:JSON.stringify(b||{})});"
# The status pill turns red when the page is >30 min old (Hermes is down). Links that leave the dashboard open in a new tab.
# Tick: a row shows as done with Undo for 4 s, then POST /api/tasks/done; a 'taskdone' event lets a page refill its list.
COMMON_JS = POST_JS + f"""const built={int(NOW.timestamp())};if(Date.now()/1000-built>1800){{const p=document.getElementById('status');p.className='pill bad';p.textContent='Stale — Hermes may be down · built {built}';}}
document.addEventListener('click',ev=>{{const a=ev.target.closest('a');if(a&&a.origin!==location.origin){{a.target='_blank';a.rel='noopener';}}}},true);
document.addEventListener('click',ev=>{{const b=ev.target.closest('.tick');if(!b)return;ev.preventDefault();const li=b.closest('li');if(li.classList.contains('done'))return;
li.classList.add('done');const u=document.createElement('button');u.className='btn sm';u.textContent='Undo';li.append(u);
const t=setTimeout(async()=>{{u.disabled=true;try{{const r=await post('/api/tasks/done',{{id:b.dataset.tid}}),j=await r.json();if(!r.ok)throw new Error(j.error);
u.remove();li.style.transition='opacity .3s';li.style.opacity='0';setTimeout(()=>{{li.remove();document.dispatchEvent(new Event('taskdone'))}},300)}}
catch(err){{u.remove();li.classList.remove('done');const m=li.querySelector('.meta');if(m)m.textContent='Could not close: '+err.message}}}},4000);
u.onclick=()=>{{clearTimeout(t);u.remove();li.classList.remove('done')}}}});"""


# Sub-tabs: on pages that opt in (page(..., tabs=True)) show one section at a time. The choice lives in the URL hash
# (so links like activity.html#audit work and the 5-minute refresh keeps your place) and in localStorage per page.
TABS_JS = """(()=>{const secs=[...document.querySelectorAll('main > section')];if(secs.length<2)return;
const bar=document.createElement('div');bar.className='subtabs';
secs.forEach((s,i)=>{s.id=s.id||'t'+i;const b=document.createElement('button');b.textContent=s.querySelector('h2').firstChild.textContent.trim();b.dataset.t=s.id;bar.append(b)});
document.querySelector('main').before(bar);
const show=id=>{if(!secs.some(s=>s.id===id))id=secs[0].id;secs.forEach(s=>s.style.display=s.id===id?'':'none');
bar.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.t===id));
try{localStorage.setItem('tab:'+location.pathname,id)}catch(e){}history.replaceState(null,'','#'+id)};
bar.onclick=ev=>{const b=ev.target.closest('button');if(b)show(b.dataset.t)};
let start=location.hash.slice(1);if(!start){try{start=localStorage.getItem('tab:'+location.pathname)||''}catch(e){}}
show(start);window.addEventListener('hashchange',()=>show(location.hash.slice(1)));})();"""


REQUEST_BTNS = (("do-it", "Do it"), ("not-now", "Not now"), ("done", "Done"), ("cant", "Can’t"))
# A family request's four buttons → POST /api/request.
REQUEST_JS = """document.querySelectorAll('[data-req]').forEach(b=>b.onclick=async()=>{const li=b.closest('li'),all=li.querySelectorAll('button');
all.forEach(x=>x.disabled=true);try{const r=await post('/api/request',{id:li.dataset.id,action:b.dataset.req});if(!r.ok)throw new Error((await r.json()).error);li.remove();}
catch(err){all.forEach(x=>x.disabled=false);b.textContent='Failed — retry';}});"""


def family_html():
    """"From the family": at the top of Home and Tasks until the owner presses a button."""
    if not family:
        return ""
    rows = []
    for t in family:
        sender = next((l[6:] for l in (t.get("description") or "").splitlines() if l.startswith("From: ")), "family")
        btns = "".join(f'<button class="btn{" primary" if a == "do-it" else ""}" data-req="{a}">{label}</button> ' for a, label in REQUEST_BTNS)
        rows.append(f'<li data-id="{e(t["id"])}" style="display:block"><div style="overflow-wrap:anywhere">{e(t["content"])}</div>'
                    f'<div class="meta">From {e(sender)}</div><div style="margin-top:6px">{btns}</div></li>')
    return f'<section class="warnbox">{sh("From the family", len(family))}<ul>{"".join(rows)}</ul></section>'


def page(slug, title, body, js="", tabs=False, h1=None, sub=""):
    badge = f'<b class="n">{email_open or ""}</b>'
    nav = "".join(f'<a href="{s}.html"{" class=on aria-current=page" if s == slug else ""}>{icon}{n}{badge if s == "review" else ""}</a>' for s, n, icon in NAV)
    status = (f'<a class="pill" id="status" href="system.html">All systems OK · {built}</a>' if status_ok
              else f'<a class="pill bad" id="status" href="system.html">{e(problems)} · {built}</a>')
    html_ = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">{'' if slug in ('alerts', 'review') else '<meta http-equiv="refresh" content="300">'}
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#1d1f1d" media="(prefers-color-scheme: dark)">
<title>{title} · Hermes</title>{FONTS}<style>{CSS}</style></head><body>
<header class="top"><div class="wrap"><a class="brand" href="index.html"><i>H</i>Hermes</a>
<nav class="tabs" aria-label="Dashboard sections">{nav}</nav>{status}</div></header>
<div class="wrap head"><h1>{h1 or title}</h1>{f'<p>{sub}</p>' if sub else ''}</div>
<main class="wrap">{body}</main><footer class="wrap foot">Built {built_long} · refreshes every 5 minutes</footer>
<script>{COMMON_JS}{js}{TABS_JS if tabs else ""}</script></body></html>"""
    tmp = OUT.parent / f"{slug}.tmp"
    tmp.write_text(html_)
    tmp.replace(OUT.parent / f"{slug}.html")


def sh(title, count="", link=""):  # section header: title, muted count, optional link on the right
    return f'<div class="sh"><h2>{title}{f" <small>{count}</small>" if count != "" else ""}</h2>{link}</div>'


def more(href, label="See all"):
    return f'<a class="more" href="{href}">{label}</a>'


OUT.parent.mkdir(exist_ok=True)

# Home — a glance. Main column: add, what needs you, today & soon, answers. Side: calendar, projects, alerts, what Hermes did.
HOME_TASKS, CAL_FEW = 8, 6
n_over = sum(1 for t in soon if due_date(t) and due_date(t) < TODAY)
n_today = sum(1 for t in soon if due_date(t) == TODAY)
next_ev = next((ev for ev in events if "T" in ev["start"] and datetime.fromisoformat(ev["start"]) > NOW
                and datetime.fromisoformat(ev["start"]).date() == TODAY), None)
home_sub = " · ".join(x for x in (
    f"{n_over} overdue" if n_over else "", f"{n_today} due today" if n_today else "",
    f'next up: {e(next_ev["summary"])} at {datetime.fromisoformat(next_ev["start"]).strftime("%-I:%M %p").lower()}' if next_ev else "") if x) or "Nothing due today"
soon_html, soon_shown = grouped(soon, HOME_TASKS)
cal_rest = len(events) - CAL_FEW
page("index", "Home", f"""<div class="cols"><div class="col-main">
<section aria-label="Add a task"><form class="add" id="add"><label class="sr" for="addtext">Add a task</label>
<input id="addtext" placeholder="Add a task or ask a question" autocomplete="off" maxlength="500"><button class="btn primary">Add</button></form>
<div id="addmsg">Start with “question” to ask Hermes. Goes through the same pipeline as a phone capture.</div></section>
{family_html()}
{f'''<section class="warnbox">{sh("Hermes is waiting on you", len(triage), more("tasks.html#triage", "Open in Tasks"))}
<ul>{"".join(task_li(t, tick=False) for t in triage[:3])}</ul></section>''' if triage else ''}
<section>{sh("Today &amp; soon", len(soon), more("tasks.html", "All tasks"))}{soon_html or '<p class="empty">Nothing pressing.</p>'}
{f'<a class="showmore" href="tasks.html">Show {len(soon) - soon_shown} more</a>' if len(soon) > soon_shown else ''}</section>
<section id="answers">{sh("Answers from Hermes", len(ans_new) or "", '<span class="meta">Start a capture with “question” to ask</span>')}{ans_html}</section>
</div><div class="col-side">
<section>{sh("Calendar")}{cal_html(events[:CAL_FEW]) or '<p class="empty">No events in the next 7 days.</p>'}
{f'<details class="fold"><summary>Rest of the week · {cal_rest} event{"s" if cal_rest != 1 else ""}</summary>{cal_html(events[CAL_FEW:])}</details>' if cal_rest > 0 else ''}</section>
<section>{sh("Projects", f"{len(proj_rows)} active", more("projects.html"))}{ul([r[5] for r in proj_rows[:5]], "No active projects.")}</section>
<section>{sh("Alerts", f"{len(alert_items)} this week", more("alerts.html#history"))}{ul(alert_items[:3], "No alerts this week.")}</section>
<section>{sh("What Hermes did", "", more("activity.html#did"))}{ul(did_items[:3], "Nothing logged this week.")}</section>
</div></div>""", REQUEST_JS + """
document.getElementById('add').onsubmit=async ev=>{ev.preventDefault();const i=document.getElementById('addtext'),o=document.getElementById('addmsg');
if(!i.value.trim())return;o.textContent='Sending…';
try{const r=await post('/api/capture',{text:i.value}),j=await r.json();if(!r.ok)throw new Error(j.error);
o.textContent=/^[ ]*(question([^a-z]|$)|[?])/i.test(i.value)?'Asked — the answer appears here and on your phone in a few minutes.':'Captured — Hermes files it within a couple of minutes (timed) or the hour.';i.value='';}
catch(err){o.textContent='Could not add: '+err.message;}};
document.querySelectorAll('[data-expand]').forEach(b=>b.onclick=()=>{const a=b.closest('.ans');a.classList.toggle('open');b.textContent=a.classList.contains('open')?'Show less':'Read full answer'});
document.querySelectorAll('[data-done]').forEach(b=>b.onclick=async()=>{b.disabled=true;
try{const r=await post('/api/answers/done',{ts:b.dataset.done});if(!r.ok)throw 0;b.closest('.ans').remove();}catch(err){b.disabled=false;b.textContent='Failed — retry';}});
""", h1=NOW.strftime("%A, %B %-d"), sub=home_sub)

# Tasks — "What now?" asks the server live (GET /api/now → what-now.py --json), so it is the same list /now gives
# for the same filters; the tick → POST /api/tasks/done → what-now.py done. Below it, the full Todoist lists.
TIMES = [("", "Any time"), ("10", "10 min"), ("20", "20 min"), ("30", "30 min"), ("60", "1 hour"), ("120", "2 hours"), ("240", "Afternoon")]
PLACES = [("", "Anywhere"), ("laptop", "At my laptop"), ("phone", "Phone only"), ("out", "Out and about")]
all_html, _ = grouped(soon)
untimed_title = f"{len(untimed)} task{'' if len(untimed) == 1 else 's'} without a time estimate"
page("tasks", "Tasks", f"""<div class="cols"><div class="col-main">
{family_html()}
<section id="now"><h2 class="sr">Filter what now</h2><div class="nowpills">
<div role="group" aria-labelledby="l-m"><span class="lbl" id="l-m">Time I have</span><div class="filters scroll" id="nmin">
{"".join(f'<button type="button" data-v="{v}">{l}</button>' for v, l in TIMES)}</div></div>
<div role="group" aria-labelledby="l-d" style="margin-top:8px"><span class="lbl" id="l-d">Where I am</span><div class="filters seg" id="ndev">
{"".join(f'<button type="button" data-v="{v}">{l}</button>' for v, l in PLACES)}</div></div></div>
<div class="nfil"><select class="ph" id="s-m" aria-label="Time I have">{"".join(f'<option value="{v}">{l}</option>' for v, l in TIMES)}</select>
<select class="ph" id="s-d" aria-label="Where I am">{"".join(f'<option value="{v}">{l}</option>' for v, l in PLACES)}</select>
{"".join(f'<select data-f="{k}" aria-label="{k.title()}"><option value="">Any {k}</option></select>' for k in ("area", "project", "topic", "context"))}</div>
<div class="sh" style="margin-top:16px"><h2 id="nowsum">Loading…</h2><span class="meta" id="nowx"></span></div>
<ul id="nowlist"></ul></section>
<section>{sh("All of today &amp; soon", len(soon))}{all_html or '<p class="empty">Nothing pressing.</p>'}</section>
</div><div class="col-side">
<section class="warnbox" id="triage">{sh("Waiting on you", len(triage))}<p class="note" style="margin:0 0 4px">Captures Hermes couldn’t file on its own.</p>
{ul([task_li(t, tick=False) for t in triage], "Nothing to triage.")}</section>
{f'<section>{sh("Being sorted", len(sorting))}<p class="note" style="margin:0 0 4px">New captures: reminders filed in ~2 min, the rest within the hour.</p>{ul([task_li(t, tick=False) for t in sorting], "")}</section>' if sorting else ''}
<section>{sh("Waiting on others", len(waiting))}{ul([task_li(t) for t in waiting], "Nothing outstanding.")}</section>
{f'<section>{sh(untimed_title)}<p class="note" style="margin:4px 0 0">They only show in What now under “Any time”. Add an m.10 / m.30 / m.60 / m.240 label so they surface when you have a gap.</p></section>' if untimed else ''}
</div></div>""", REQUEST_JS + f"""
const CHECK='{CHECK}';
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
const fm=document.getElementById('nmin'),fd=document.getElementById('ndev'),list=document.getElementById('nowlist'),sum=document.getElementById('nowsum'),x=document.getElementById('nowx');
let m='',d='';try{{m=localStorage.getItem('now:m')||'';d=localStorage.getItem('now:d')||''}}catch(e){{}}
const sm=document.getElementById('s-m'),sd=document.getElementById('s-d'),F=['area','project','topic','context'],sel={{}},f={{}};
F.forEach(k=>{{sel[k]=document.querySelector(`[data-f="${{k}}"]`);try{{f[k]=localStorage.getItem('now:'+k)||''}}catch(e){{f[k]=''}}sel[k].onchange=()=>{{f[k]=sel[k].value;load()}}}});
{{const p=new URLSearchParams(location.search).get('project');if(p){{F.forEach(k=>f[k]=k==='project'?p:'');history.replaceState(null,'',location.pathname)}}}}
const mark=()=>{{[[fm,m],[fd,d]].forEach(([g,v])=>g.querySelectorAll('button').forEach(b=>{{const on=b.dataset.v===v;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on)}}));sm.value=m;sd.value=d}};
// Options come from the response (j.facets, unfiltered); a remembered choice that has since vanished stays selectable.
const nm={{area:v=>v[0].toUpperCase()+v.slice(1),topic:v=>'#'+v,context:v=>'@'+v}};
const fill=fc=>F.forEach(k=>{{const opts=(fc[k+'s']||[]).map(o=>typeof o==='string'?{{value:o,label:nm[k](o)}}:o);
 if(f[k]&&!opts.some(o=>o.value===f[k]))opts.push({{value:f[k],label:k==='project'?f[k]:nm[k](f[k])}});
 sel[k].innerHTML=`<option value="">Any ${{k}}</option>`+opts.map(o=>`<option value="${{esc(o.value)}}">${{esc(o.label)}}</option>`).join('');sel[k].value=f[k]}});
const today=new Date().toLocaleDateString('en-CA');
const mins=n=>n>=240?'½ day':n>=60?n/60+' hr':n+' min';
const li=i=>{{const href=i.id[0]==='t'?'{wn.LINK}'+i.id.slice(1):'{NOTE_LINK}'+encodeURIComponent(i.note);
 const over=i.due&&i.due<today,b=[];
 if(over)b.push('<span class="badge over">Overdue</span>');else if(i.due===today)b.push('<span class="badge today">Today</span>');else if(i.due)b.push(`<span class="badge">${{esc(i.due.slice(5))}}</span>`);
 if(i.priority<=2)b.push(`<span class="badge p${{i.priority}}">P${{i.priority}}</span>`);
 const meta=[i.note?i.note.split('/').pop().replace(/\\.md$/,'')+' backlog':i.area,i.context?'@'+i.context:'',i.minutes?mins(i.minutes):''].filter(Boolean).join(' · ');
 return `<li class="task${{over?' over':''}}"><button class="tick" data-tid="${{esc(i.id)}}" aria-label="Mark done: ${{esc(i.title)}}"><span>${{CHECK}}</span></button>`+
  `<div class="body"><a href="${{href}}">${{esc(i.title)}}</a><div class="meta">${{esc(meta)}}</div></div><div class="badges">${{b.join('')}}</div></li>`}};
async function load(){{try{{localStorage.setItem('now:m',m);localStorage.setItem('now:d',d);F.forEach(k=>localStorage.setItem('now:'+k,f[k]))}}catch(e){{}}
 mark();const q=new URLSearchParams();if(m)q.set('minutes',m);if(d)q.set('device',d);F.forEach(k=>f[k]&&q.set(k,f[k]));
 try{{const r=await fetch('/api/now?'+q),j=await r.json();if(!r.ok)throw new Error(j.error);
  fill(j.facets||{{}});const on=F.filter(k=>f[k]).map(k=>sel[k].selectedOptions[0].text);
  const n=j.items.length;sum.textContent=on.length?[n===1?'1 task':n+' tasks',...on].join(' · '):n===1?'1 task fits':n+' tasks fit';
  x.innerHTML=esc((n?j.items.reduce((a,i)=>a+(i.minutes||0),0)+' min':'')+(j.untagged?` · ${{j.untagged}} untagged not shown`:''))+(on.length?' · <a href="#" id="nowclr">Clear</a>':'');
  list.innerHTML=j.items.map(li).join('')||'<li class="empty">Nothing fits — try more time or “Anywhere”.</li>';}}
 catch(err){{sum.textContent='What now?';x.textContent='';list.innerHTML=`<li class="warn">Could not load: ${{esc(err.message)}}</li>`}}}}
fm.onclick=ev=>{{const b=ev.target.closest('button');if(b){{m=b.dataset.v;load()}}}};fd.onclick=ev=>{{const b=ev.target.closest('button');if(b){{d=b.dataset.v;load()}}}};
sm.onchange=()=>{{m=sm.value;load()}};sd.onchange=()=>{{d=sd.value;load()}};
x.onclick=ev=>{{if(ev.target.id==='nowclr'){{ev.preventDefault();F.forEach(k=>f[k]='');load()}}}};
document.addEventListener('taskdone',load);
load();
""", h1="What now?", sub="Pick how much time you have and where you are. Tick a task to close it.")

# Board — columns come live from GET /api/board (what-now.py board). Drag (laptop) or the Move menu (phone):
# POST /api/tasks/move, or /api/tasks/done for Done (4 s Undo first).
BOARD_COLS = [("backlog", "Backlog"), ("todo", "To do"), ("doing", "Doing"), ("waiting", "Waiting"), ("done", "Done")]
BOARD_JS = """
const COLS=%s,F=['area','project','topic','context'],f={},sel={},all={};let data=null,drag=null,pending=0;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const msg=document.getElementById('bmsg');
const nm={area:v=>v[0].toUpperCase()+v.slice(1),topic:v=>'#'+v,context:v=>'@'+v};
const card=(i,col)=>{const href=i.id[0]==='t'?'%s'+i.id.slice(1):'%s'+encodeURIComponent(i.note);
 const meta=[i.note||i.area,i.context&&col!=='waiting'?'@'+i.context:'',i.minutes?i.minutes+'m':'',i.due?'due '+i.due.slice(5):col==='waiting'?'no follow-up date':'',i.priority<=2?'P'+i.priority:''].filter(Boolean).join(' · ');
 const opts=COLS.filter(c=>c[0]!==col&&c[0]!=='backlog').map(c=>`<option value="${c[0]}">${c[1]}</option>`).join('');
 const move=col!=='done';
 return `<li draggable="${move}" data-id="${esc(i.id)}" data-col="${col}"><a href="${href}">${esc(i.title)}</a><div class="meta">${esc(meta)}</div>${move?`<select aria-label="Move: ${esc(i.title)}"><option value="">Move…</option>${opts}</select>`:''}</li>`};
function render(){COLS.forEach(([k,name])=>{const s=document.getElementById('c-'+k),items=data.columns[k],show=all[k]?items:items.slice(0,10);
 s.innerHTML=`<div class="sh"><h2>${name} <small>${items.length}</small></h2></div>`+(k==='doing'&&items.length>3?'<p class="note warn">More than 3. Finish something first.</p>':'')+
  `<ul>${show.map(i=>card(i,k)).join('')||'<li class="empty">Empty</li>'}</ul>`+(items.length>show.length?`<a class="showmore" href="#" data-more="${k}">Show ${items.length-show.length} more</a>`:'')})}
async function load(){F.forEach(k=>{try{localStorage.setItem('board:'+k,f[k])}catch(e){}});const q=new URLSearchParams();F.forEach(k=>f[k]&&q.set(k,f[k]));
 try{const r=await fetch('/api/board?'+q),j=await r.json();if(!r.ok)throw new Error(j.error);data=j;
  F.forEach(k=>{const opts=(j.facets[k+'s']||[]).map(o=>typeof o==='string'?{value:o,label:nm[k](o)}:o);
   if(f[k]&&!opts.some(o=>o.value===f[k]))opts.push({value:f[k],label:f[k]});
   sel[k].innerHTML=`<option value="">Any ${k}</option>`+opts.map(o=>`<option value="${esc(o.value)}">${esc(o.label)}</option>`).join('');sel[k].value=f[k]});
  render()}catch(err){msg.textContent='Could not load: '+err.message}}
async function send(path,body){msg.textContent='Saving…';
 try{const r=await post(path,body),j=await r.json();if(!r.ok)throw new Error(j.error);msg.textContent=''}catch(err){msg.textContent='Could not move: '+err.message}load()}
function move(li,to){const id=li.dataset.id;if(to===li.dataset.col||to==='backlog'||li.dataset.col==='done')return;
 if(to!=='done'){li.classList.add('pending');return send('/api/tasks/move',{id,to})}
 li.classList.add('pending');li.draggable=false;li.querySelector('select').hidden=true;pending++;
 const u=document.createElement('button');u.className='btn sm';u.textContent='Closing… Undo';li.append(u);
 const t=setTimeout(()=>{pending--;u.remove();send('/api/tasks/done',{id})},4000);u.onclick=()=>{clearTimeout(t);pending--;render()}}
F.forEach(k=>{sel[k]=document.querySelector(`[data-f="${k}"]`);try{f[k]=localStorage.getItem('board:'+k)||''}catch(e){f[k]=''}sel[k].onchange=()=>{f[k]=sel[k].value;load()}});
const b=document.getElementById('board');
b.onchange=ev=>{if(ev.target.value)move(ev.target.closest('li'),ev.target.value)};
b.onclick=ev=>{const m=ev.target.closest('[data-more]');if(m){ev.preventDefault();all[m.dataset.more]=1;render()}};
b.ondragstart=ev=>{drag=ev.target.closest('li[data-id]')};
const clear=()=>b.querySelectorAll('.drop').forEach(s=>s.classList.remove('drop'));
b.ondragover=ev=>{const s=ev.target.closest('section');if(!drag||!s||['c-backlog','c-'+drag.dataset.col].includes(s.id))return;ev.preventDefault();clear();s.classList.add('drop')};
b.ondrop=ev=>{ev.preventDefault();const s=ev.target.closest('section');clear();if(drag&&s)move(drag,s.id.slice(2));drag=null};
b.ondragend=()=>{drag=null;clear()};
load();
""" % (json.dumps(BOARD_COLS), wn.LINK, NOTE_LINK)
page("board", "Board", f"""<div class="nfil" style="display:flex;flex-wrap:wrap;margin:0">
{"".join(f'<select data-f="{k}" aria-label="{k.title()}"><option value="">Any {k}</option></select>' for k in ("area", "project", "topic", "context"))}</div>
<div class="meta" id="bmsg" role="status"></div>
<div class="board" id="board">{"".join(f'<section id="c-{k}"><h2>{n}</h2><p class="empty">Loading…</p></section>' for k, n in BOARD_COLS)}</div>""",
     BOARD_JS, sub="Drag a card, or use Move. Done shows the last 7 days.")

# Projects — Archive asks in-row (no confirm() dialog), then POST /api/projects/archive and drops the row.
ARCHIVE_JS = """document.querySelectorAll('[data-archive]').forEach(b=>b.onclick=async()=>{
if(!b.dataset.sure){b.dataset.sure=1;b.textContent='Archive — sure?';b.className='btn primary';setTimeout(()=>{delete b.dataset.sure;b.textContent='Archive';b.className='btn ghost'},4000);return}
b.disabled=true;const li=b.closest('li');try{const r=await post('/api/projects/archive',{path:b.dataset.archive}),j=await r.json();if(!r.ok)throw new Error(j.error);
li.innerHTML='<div class="muted">'+j.msg.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))+'</div>';setTimeout(()=>li.remove(),4000)}catch(err){b.disabled=false;b.textContent='Failed: '+err.message}});"""
page("projects", "Projects", f'<section>{ul([r[4] for r in proj_rows], "No active projects.")}</section>',
     ARCHIVE_JS, sub=f"{len(proj_rows)} active or warm · due first, then most recent activity · tap a name to open the note in Obsidian")

# Alerts (live from the API)
page("alerts", "Alerts", """
<section id="review"><div class="sh"><h2>Needs review <small id="rcount"></small></h2><span class="meta">last 14 days</span></div>
<p class="note" style="margin:0 0 4px">Dismiss or snooze each one. Add a note if Claude should follow up (e.g. “stop these”, “ignore Example Shop”); without a note it is just silenced.</p><ul id="rlist"></ul>
<details class="fold" id="rdone"><summary id="rdonesum"></summary><ul id="rdonelist"></ul></details></section>
<section>""" + sh("Alert checks", "switch off or change where each one goes") + """<div id="mods">Loading…</div></section>
<section id="history"><div class="sh"><h2>Every alert sent <small id="hcount"></small></h2></div>
<select id="hfilter" aria-label="Filter alerts"><option value="">All alerts</option></select><ul id="hist"></ul></section>
<section><div class="sh"><h2>Other notifications <small>set up elsewhere</small></h2></div><ul id="fixed"></ul></section>
""", """
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ago=s=>{if(!s)return'never';const m=(Date.now()-Date.parse(s))/6e4;return m<60?Math.round(m)+'m ago':m<2880?Math.round(m/60)+'h ago':Math.round(m/1440)+'d ago'};
const DEC={dismiss:'Dismissed',snooze:'😴 Snoozed'};
function renderReview(d){
 const names=Object.fromEntries(d.modules.map(a=>[a.id,a.name])),wrong=d.review.filter(i=>i.review&&i.review.note&&!i.review.resolved),
  todo=d.review.filter(i=>!i.review),done=d.review.filter(i=>i.review&&!wrong.includes(i));
 const row=(i,btns)=>`<li class="rv" data-id="${esc(i.id)}" data-key="${esc(i.key)}" data-msg="${esc(i.msg)}"><div><span class="when">${i.last?esc(i.last.slice(5,16).replace('T',' ')):'now'}</span> <b>${esc(names[i.id]||i.id)}</b>
  ${i.active?'<span class="chip st-fired">firing now</span>':''}${i.count>1?`<span class="chip">sent ${i.count}×</span>`:''}</div><div class="muted" style="font-size:13px">${esc(i.msg)}</div>${btns}</li>`;
 document.getElementById('rcount').textContent=todo.length||'';
 document.getElementById('rlist').innerHTML=todo.map(i=>row(i,`<textarea rows="2" maxlength="500" placeholder="Optional note — if Claude should change something (e.g. stop these, ignore Example Shop)" style="width:100%;margin-top:6px;font:inherit"></textarea>
  <div class="chips"><button class="btn primary" data-d="dismiss">Dismiss</button>
  <select data-snooze aria-label="Snooze"><option value="">😴 Snooze…</option><option value="1">1 day</option><option value="7">7 days</option><option value="30">30 days</option></select></div>`)).join('')||'<li class="empty">Nothing to review.</li>';
 document.getElementById('rdone').style.display=wrong.length||done.length?'':'none';
 document.getElementById('rdonesum').textContent=`${wrong.length} waiting for Claude · ${done.length} reviewed`;
 document.getElementById('rdonelist').innerHTML=wrong.concat(done).map(i=>row(i,`<div class="muted" style="font-size:13px;margin-top:4px"><span class="chip">${DEC[i.review.decision]}${i.review.until?' until '+esc(i.review.until.slice(5,10)):''}</span>
  ${i.review.note?' “'+esc(i.review.note)+'”':''}${i.review.resolved?' · <b>fixed:</b> '+esc(i.review.resolved.slice(26)):i.review.note?' · waiting for Claude':''} <button class="btn ghost" data-d="reopen">Undo</button></div>`)).join('');
 const send=async(li,decision,days)=>{const note=li.querySelector('textarea');
  render(await (await post('/api/alerts/review',{id:li.dataset.id,key:li.dataset.key,msg:li.dataset.msg,decision,days,note:note?note.value:''})).json())};
 document.querySelectorAll('.rv [data-d]').forEach(b=>b.onclick=()=>send(b.closest('li'),b.dataset.d,0));
 document.querySelectorAll('.rv [data-snooze]').forEach(sel=>sel.onchange=()=>sel.value&&send(sel.closest('li'),'snooze',+sel.value));
}
function render(d){
 renderReview(d);
 document.getElementById('mods').innerHTML=d.modules.map(a=>`<div class="alert"><div class="top"><div><b>${esc(a.name)}</b>
 <div class="muted" style="font-size:13px">${esc(a.description)}</div></div>
 <div class="ctl"><select data-id="${a.id}" aria-label="${esc(a.name)} tier">${[['alarm','🔴 Alarm'],['nudge','🟡 Nudge'],['log','⚪ Log']].map(([r,l])=>`<option value="${r}" ${r===a.tier?'selected':''}>${l}</option>`).join('')}</select>
 <label class="sw"><input type="checkbox" data-id="${a.id}" ${a.enabled?'checked':''} aria-label="${esc(a.name)} on"><span></span></label></div></div>
 <div class="chips"><span class="chip">every ${esc(a.every)}</span><span class="chip st-${esc(a.last_status)}">${a.enabled?esc(a.last_status||'not run yet'):'off'}</span>
 <span class="chip">checked ${ago(a.last_run)}</span><span class="chip">last fired ${ago(a.last_fired)}</span>
 <button class="btn" data-test="${a.id}">Send test</button></div>
 ${a.last_error?`<div class="st-error" style="font-size:13px;margin-top:4px">Check failed: ${esc(a.last_error)}</div>`:''}
 ${a.last_message?`<div class="muted" style="font-size:13px;margin-top:4px">Last: ${esc(a.last_message)}</div>`:''}
 ${a.status?`<details style="margin-top:4px;font-size:13px"><summary class="muted">Current known issues</summary><div class="muted">${esc(a.status)}</div></details>`:''}</div>`).join('');
 document.getElementById('fixed').innerHTML=d.fixed.map(f=>`<li><b>${esc(f.name)}</b> <span class="chip">${esc(f.route)}</span><div class="muted" style="font-size:13px">${esc(f.where)} — ${esc(f.detail)}</div></li>`).join('');
 const names=Object.fromEntries(d.modules.map(a=>[a.id,a.name])),hf=document.getElementById('hfilter'),cur=hf.value;
 hf.innerHTML='<option value="">All alerts</option>'+[...new Set(d.history.map(h=>h.id))].map(i=>`<option value="${esc(i)}">${esc(names[i]||i)}</option>`).join('');hf.value=cur;
 const showHist=()=>{const rows=d.history.filter(h=>!hf.value||h.id===hf.value);document.getElementById('hcount').textContent=rows.length;
  document.getElementById('hist').innerHTML=rows.map(h=>`<li><span class="when">${esc(h.ts.slice(5,16).replace('T',' '))}</span> <b>${esc(names[h.id]||h.id)}</b> <span class="chip">${esc(h.sent)}</span><div class="muted" style="font-size:13px">${esc(h.message)}</div></li>`).join('')||'<li class="empty">No alerts yet.</li>'};
 hf.onchange=showHist;showHist();
 document.querySelectorAll('select[data-id]').forEach(s=>s.onchange=async()=>render(await (await post('/api/alerts/'+s.dataset.id,{tier:s.value})).json()));
 document.querySelectorAll('input[data-id]').forEach(c=>c.onchange=async()=>render(await (await post('/api/alerts/'+c.dataset.id,{enabled:c.checked})).json()));
 document.querySelectorAll('[data-test]').forEach(b=>b.onclick=async()=>{b.textContent='Sending…';const j=await (await post('/api/alerts/'+b.dataset.test+'/test')).json();b.textContent=j.sent&&j.sent.length?'Sent → '+j.sent.join(', '):'Failed';});
}
fetch('/api/alerts').then(r=>r.json()).then(render).catch(e=>document.getElementById('mods').textContent='Could not load alerts: '+e);
""", tabs=True)

# Review — email is one card at a time; the list view stays for unsubscribe and behind the List button.
# Live: reads /api/review, so it never goes stale. Decisions post one at a time from a queue while the next card shows.
page("review", "Review", '<div id="rv"><p class="muted">Loading…</p></div><section id="learned" hidden></section>', """
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const kind=new URLSearchParams(location.search).get('kind')||'email',box=document.getElementById('rv');
const LAB={done:'Done',task:'Make a task',skip:'Skip',trash:'Trash',keep:'Keep',ok:'OK',restore:'Put back'};
const GRP={followup:'Follow up',delete:'To delete',archived:'Archived',dated:'Dated (task already made)',sender:'Unsubscribe'};
const REC={archive:'Archive',read:'I’ve read it, archive',trash:'Trash',task:'Make a task',keep:'Keep in inbox',made:'Keep the task'};
const HINT={done:'Already out of your inbox. This only clears the card.',read:'Worth reading first: click the title.',task:'Adds a backlog task. The email stays where it is.',made:'The task is already in Todoist. Drop closes it there as “dropped”, not done, and archives the email.'};
const APPROVE={archive:'archive',read:'archive',trash:'trash',task:'task',keep:'keep',made:'ok'};
const OTHER=[['archive','Archive','e'],['trash','Trash','#'],['task','Make a task','m'],['keep','Keep in inbox','i']];
const RANK={now:0,know:1,routine:2},LVL={now:['Now','over'],know:['Worth knowing','today'],routine:['Routine','']};
let cards=[],past=[],note='',queue=Promise.resolve(),pending=0,list=kind!=='email';
const count=()=>{const n=document.querySelector('.tabs .n');if(n&&kind==='email')n.textContent=cards.reduce((t,c)=>t+c.items.length,0)||''};
// Repeats share a card: one sender with the same subject (numbers and Re:/Fwd: ignored), or one thread. Routine mail
// from one sender with one recommendation shares one too. An email that already has its task is one card with it.
const subj=t=>t.toLowerCase().replace(/^ *((re|fw|fwd) *: *)+/,'').replace(/[^a-z]+/g,' ').trim();
function build(d){const items=d.groups.flatMap(g=>g.items.map(i=>({...i,group:g.group}))),at=i=>Date.parse(i.sent||i.added)||0,by={},dated={};
 items.sort((a,b)=>RANK[a.level]-RANK[b.level]||at(b)-at(a));cards=[];
 for(const i of items)if(i.group==='dated')cards.push(dated[i.id]={items:[i]});
 for(const i of items){if(i.group==='dated')continue;const own=dated['dated:'+i.id];if(own){own.items.push(i);continue}
  const s=subj(i.title),keys=['thread '+i.link];
  if(i.addr&&s)keys.push('subject '+i.addr+' '+s);
  if(i.addr&&i.level==='routine')keys.push('routine '+i.addr+' '+i.rec);
  let c=keys.map(k=>by[k]).find(Boolean);if(c)c.items.push(i);else cards.push(c={items:[i]});
  for(const k of keys)by[k]=by[k]||c}
 const top=c=>c.items[0];cards.sort((a,b)=>RANK[top(a).level]-RANK[top(b).level]||at(top(b))-at(top(a)))}
// Unsubscribe shows what the sender supports. No key: it cannot be undone.
function unsub(c){const has=k=>c.items.find(x=>x.unsub&&x.unsub.kind===k);
 if(c.items.some(x=>x.unsub&&x.unsub.done))return '<span class="chip today">Unsubscribed</span>';
 const one=has('oneclick'),link=has('page')||has('mail');
 if(one)return `<button class="btn" data-unsub="${esc(one.id)}" ${c.unsubbing?'disabled':''}>${c.unsubbing?'Unsubscribing…':'Unsubscribe'}</button>`;
 return link?`<a class="btn" style="display:inline-flex;align-items:center" href="${esc(link.unsub.url)}" target="_blank" rel="noopener noreferrer">${link.unsub.kind==='mail'?'Unsubscribe by email':'Unsubscribe page ↗'}</a>`:''}
function unsubscribe(id){const c=cards[0];if(!c||c.unsubbing)return;c.unsubbing=true;note='';render();pending++;
 queue=queue.then(async()=>{let msg='';try{const r=await post('/api/review',{kind,id,action:'unsub'}),j=await r.json();msg=j.error||(j.errors||[]).join('; ')}catch(e){msg=e.message}
  pending--;c.unsubbing=false;
  if(msg)note=esc(msg);else{const who=c.items.find(x=>x.id===id).addr;for(const o of cards)for(const x of o.items)if(x.id===id||(who&&x.addr===who))x.unsub.done=true}
  render()})}
// An override asks whether it is a standing rule. The decision is already on its way; only the rule waits.
const ALWAYS={archive:n=>'archive '+n,trash:n=>'trash '+n,task:n=>'make a task for '+n,keep:n=>'keep '+n+' in the inbox'};
const BUCKET={archive:'Archive',delete:'Trash',flag:'Make a task',keep:'Keep in inbox'};
let asking=null;
function ask(h,action){const i=h.card.items[0];asking={h,action,i,mode:'',titles:null,
  text:(t=>t.split(/ *[^ ]*[0-9…]/)[0].trim().length>2?t.split(/ *[^ ]*[0-9…]/)[0].trim():t.trim())(i.title.replace(/^ *((re|fw|fwd) *: *)+/i,''))};
 const a=asking;fetch('/api/rules?id='+encodeURIComponent(i.id)).then(r=>r.json()).then(j=>{if(j.error)throw new Error(j.error);a.titles=j.titles})
  .catch(e=>{a.error=e.message}).finally(()=>{if(asking===a)render()})}
function preview(){const a=asking,q=a.text.trim().toLowerCase(),by=a.mode==='subject';
 if(a.error)return `<p class="warn">Could not look up this sender: ${esc(a.error)}</p>`;if(!a.titles)return '<p class="muted">Looking…</p>';
 const hit=by?a.titles.filter(t=>t.toLowerCase().includes(q)):a.titles;
 return `<p>Last 30 days: <b>${hit.length}</b> of ${a.titles.length} reviewed from this sender match.</p><ul>${hit.map(t=>`<li>${esc(t)}</li>`).join('')}</ul>`
  +`<p class="meta">${by?'Mail':'Urgent mail and mail'} with a deadline still comes to you.</p>`}
const askOk=()=>asking.titles&&(asking.mode==='sender'||(asking.text.trim().length>2&&asking.i.title.toLowerCase().includes(asking.text.trim().toLowerCase())));
function askCard(){const a=asking;return `<section class="card"><div class="meta">${esc(a.i.title)}</div><h2>${a.mode?'Always '+ALWAYS[a.action]('these')+'?':'Always '+ALWAYS[a.action]('emails like this')+'?'}</h2>
  <div class="meta">${esc(a.i.addr)}</div>`
 +(a.mode?(a.mode==='subject'?`<p><label for="rsub">When the subject contains</label></p><input id="rsub" maxlength="120" value="${esc(a.text)}">`:'')+`<div id="rprev">${preview()}</div><div class="do">`
   +btn('primary',`data-do="rule" ${askOk()?'':'disabled'}`,'enter','Yes, always','Enter')+btn('ghost','data-do="back"','escape','Back','Esc')
  :'<div class="do">'+btn('primary','data-do="once"','enter','Just this one','Enter')+btn('','data-do="sender"','1','Always for this sender','1')
   +btn('','data-do="subject"','2','Only when the subject contains…','2'))+'</div></section>'}
function answer(rule){const a=asking;asking=null;note='';if(rule)a.h.rule=true;render();pending++;
 queue=queue.then(async()=>{let msg='';if(!a.h.failed||rule)try{
   const r=await (rule?post('/api/rules',{id:a.i.id,action:a.action,subject:a.mode==='subject'?a.text.trim():null}):post('/api/review',{kind,ids:a.h.card.items.map(i=>i.id),action:'correct'})),j=await r.json();
   if(!r.ok)msg=j.error||String(r.status)}catch(e){msg=e.message}
  pending--;if(msg){a.h.rule=false;if(!a.h.undone)note=(rule?'The rule was not saved: ':'The correction was not logged: ')+esc(msg)}if(rule)learned();render()})}
function learned(){if(kind!=='email')return;const el=document.getElementById('learned');
 fetch('/api/rules').then(r=>r.json()).then(d=>{if(d.error)throw new Error(d.error);el.hidden=!d.rules.length;
  el.innerHTML=`<div class="sh"><h2>What I’ve learned <small>${d.rules.length}</small></h2></div><ul>${d.rules.map(x=>`<li><b>${BUCKET[x.bucket]}</b> · ${esc(x.addr)}${x.subject_contains?' · subject contains “'+esc(x.subject_contains)+'”':''}
   <div class="muted" style="font-size:13px">${esc((x.added||'').slice(0,10))} · from “${esc(x.example)}”</div><button class="btn" data-rule="${esc(x.id)}">Remove</button></li>`).join('')}</ul>`})
 .catch(e=>{el.hidden=false;el.innerHTML='<p class="warn">Could not load the learned rules: '+esc(e.message)+'</p>'})}
document.getElementById('learned').addEventListener('click',async ev=>{const b=ev.target.closest('button[data-rule]');if(!b)return;b.disabled=true;
 try{const r=await fetch('/api/rules/'+encodeURIComponent(b.dataset.rule),{method:'DELETE',headers:{'X-Dash':'1'}});if(!r.ok)throw new Error((await r.json()).error);learned()}
 catch(e){b.disabled=false;b.insertAdjacentHTML('afterend',' <span class="warn">'+esc(e.message)+'</span>')}});
const btn=(cls,attr,key,label,cap)=>`<button class="btn ${cls}" ${attr} data-key="${key}">${label}<kbd>${cap}</kbd></button>`;
function render(){if(list)return;count();const c=cards[0],f=document.activeElement&&document.activeElement.id==='rsub'?document.activeElement.selectionStart:-1;
 let h=`<div class="rbar"><b>${cards.length} left</b><span>${past.length?btn('ghost','data-do="undo"','z','Undo','z'):''} <button class="btn" data-do="list">List</button></span></div>`
  +(note?`<p class="warn">${note}</p>`:'');
 if(asking)h+=askCard();else if(!c)h+='<p class="empty">All clear.</p>';else{const i=c.items[0],dated=i.group==='dated',many=c.items.length>1&&!dated;
  const done=i.rec==='archive'&&c.items.every(x=>x.group==='archived'),lv=LVL[i.level]||LVL.know,when=i.sent?new Date(i.sent).toLocaleDateString([],{month:'short',day:'numeric'}):'';
  const link=(x,t)=>`<a href="${esc(x.link)}" target="_blank" rel="noopener" ${x===i?'data-key="o"':''}>${t}</a>`;
  h+=`<section class="card"><div class="chips"><span class="chip ${lv[1]}">${lv[0]}</span><span class="meta">${esc(i.sender||i.addr)}${when?' · '+when:''}</span></div>`
   +(c.error?`<p class="warn">That did not work: ${esc(c.error)}</p>`:'')
   +(many?`<h2>${esc(i.sender||i.addr)} · ${c.items.length}</h2><div class="meta">${esc(i.addr)}</div><ul>${c.items.map(x=>`<li>${link(x,esc(x.title))}</li>`).join('')}</ul>${i.summary?`<p>Latest: ${esc(i.summary)}</p>`:''}`
     :`<h2>${link(i,esc(i.title))}</h2><div class="meta">${esc(i.addr)}</div>${i.summary?`<p>${esc(i.summary)}</p>`:''}${dated?`<p>${esc(i.detail)}</p>`:''}`)
   +(i.why?`<p class="meta">Why: ${esc(i.why)}</p>`:'')+'<div class="do">'
   +btn('primary',`data-a="${APPROVE[i.rec]}"`,['enter',...OTHER.filter(o=>o[0]===APPROVE[i.rec]).map(o=>o[2])].join(' '),done?'Leave archived':REC[i.rec],'Enter')
   +(dated?'<button class="btn" data-a="drop">Drop the task, archive</button>':OTHER.filter(o=>o[0]!==APPROVE[i.rec]).map(o=>btn('',`data-a="${o[0]}"`,o[2],o[1],o[2])).join(''))
   +btn('ghost','data-do="later"','l','Later','l')+unsub(c)+'</div>'+(HINT[done?'done':i.rec]?`<p class="meta">${HINT[done?'done':i.rec]}</p>`:'')+'</section>'}
 box.innerHTML=h;const el=document.getElementById('rsub');if(el&&f>=0){el.focus();el.setSelectionRange(f,f)}}
box.addEventListener('input',e=>{if(e.target.id!=='rsub')return;asking.text=e.target.value;document.getElementById('rprev').innerHTML=preview();
 box.querySelector('[data-do="rule"]').disabled=!askOk()});
function send(items,action,done){pending++;queue=queue.then(async()=>{let failed=items,msg='',tasks=[];
 try{const r=await post('/api/review',{kind,ids:items.map(i=>i.id),action}),j=await r.json();
  if(j.failed){failed=items.filter(i=>j.failed.includes(i.id));msg=j.errors.join('; ');tasks=j.tasks}else msg=j.error||String(r.status)}
 catch(e){msg=e.message}
 pending--;done(failed,msg,tasks);render()})}
function decide(action){const c=cards.shift();if(!c)return;const h={card:c};past.push(h);note='';delete c.error;
 if(c.items[0].addr&&c.items[0].group!=='dated'&&action!==APPROVE[c.items[0].rec])ask(h,action);render();
 send(c.items,action,(failed,msg)=>{if(!failed.length||h.undone)return;h.failed=failed.length===c.items.length;
  if(h.failed&&asking&&asking.h===h)asking=null;
  if(h.failed)past=past.filter(x=>x!==h);else c.items=c.items.filter(i=>!failed.includes(i));
  if(msg.startsWith('no open'))note='Already dealt with elsewhere, so it was dropped.';
  else cards.splice(Math.min(1,cards.length),0,{items:failed,error:msg})})}  // next in line, never under the finger
function undo(){const h=past.pop();if(!h)return;h.undone=true;asking=null;note=h.rule?'The rule stays. Remove it under “What I’ve learned” below.':'';cards.unshift(h.card);render();
 send(h.card.items,'undo',(failed,msg,tasks)=>{if(failed.length&&!h.failed){cards=cards.filter(c=>c!==h.card);note='Undo failed: '+esc(msg)}
  if(tasks.length)note='The task was not deleted: '+tasks.map(t=>`<a href=\"""" + wn.LINK + """${encodeURIComponent(t)}" target="_blank" rel="noopener">open it</a>`).join(', ')})}
function load(){return fetch('/api/review?kind='+encodeURIComponent(kind)).then(r=>r.json()).then(d=>{if(!d.groups)return box.textContent=d.error;
 if(list)draw(d);else{build(d);render()}}).catch(e=>box.textContent='Could not load: '+e)}
const view=v=>{list=v;past=[];asking=null;note='';box.innerHTML='<p class="muted">Loading…</p>';queue=queue.then(load)};
box.addEventListener('click',ev=>{const b=ev.target.closest('button');if(!b||ev.detail>1)return;  // a double-click must not decide the next card
 if(b.dataset.do==='list')view(true);else if(b.dataset.do==='cards')view(false);else if(list)return;
 else if(b.dataset.unsub)unsubscribe(b.dataset.unsub);else if(b.dataset.do==='undo')undo();
 else if(b.dataset.do==='once')answer(false);else if(b.dataset.do==='rule')answer(true);
 else if(['sender','subject','back'].includes(b.dataset.do)){asking.mode=b.dataset.do==='back'?'':b.dataset.do;render();const el=document.getElementById('rsub');if(el)el.focus()}
 else if(b.dataset.do==='later'){note='';cards.push(cards.shift());render()}else if(b.dataset.a)decide(b.dataset.a)});
document.addEventListener('keydown',e=>{const k=e.key.toLowerCase(),t=e.target;
 if(list||e.metaKey||e.ctrlKey||e.altKey||e.repeat||(t.closest('input,select,textarea')&&!(t.id==='rsub'&&/^(enter|escape)$/.test(k)))||(k==='enter'&&t.closest('a,button'))||!/^(enter|escape|[emjkilzo#12])$/.test(k))return;
 if((k==='j'||k==='k')&&!asking){e.preventDefault();if(cards.length){note='';k==='j'?cards.push(cards.shift()):cards.unshift(cards.pop());render()}return}  // vim: next / back, no decision
 const el=box.querySelector(`[data-key~="${k}"]`);if(el){e.preventDefault();el.click()}});
window.addEventListener('beforeunload',e=>{if(pending){e.preventDefault();e.returnValue=''}});
const act=async(id,action,btn)=>{btn.disabled=true;btn.textContent='…';
 try{const r=await post('/api/review',{kind,id,action}),j=await r.json();if(!r.ok&&!j.groups)throw new Error(j.error||r.status);
  draw(j);if(j.errors&&j.errors.length)box.insertAdjacentHTML('afterbegin','<p class="warn">'+esc(j.errors.join('; '))+'</p>')}
 catch(e){btn.disabled=false;btn.textContent=LAB[action];box.insertAdjacentHTML('afterbegin','<p class="warn">'+esc(e.message)+'</p>')}};
function draw(d){document.title=d.title||'Review';
 const gs=d.groups.filter(g=>g.items.length),bar=kind==='email'?'<div class="rbar"><span></span><button class="btn" data-do="cards">Cards</button></div>':'';
 if(!gs.length){box.innerHTML=bar+'<p class="empty">Nothing to review. The Todoist task closes itself.</p>';return}
 box.innerHTML=bar+gs.map(g=>`<section><div class="sh"><h2>${esc(GRP[g.group]||g.label)} <small>${g.items.length}</small></h2>
  ${g.actions.includes('trash')?'<button class="btn" data-all="trash">Trash all</button>':g.actions.includes('ok')&&g.items.length>1?'<button class="btn" data-all="ok">OK all</button>':''}</div>
  <ul>${g.items.map(i=>`<li data-id="${esc(i.id)}"><a href="${esc(i.link)}" target="_blank" rel="noopener"><b>${esc(i.title)}</b></a>
  <div class="muted" style="font-size:13px">${esc(i.detail)}</div><div class="chips">${g.actions.map(a=>`<button class="btn" data-a="${a}">${LAB[a]}</button>`).join('')}</div></li>`).join('')}</ul></section>`).join('');
 box.querySelectorAll('button[data-a]').forEach(b=>b.onclick=()=>act(b.closest('li').dataset.id,b.dataset.a,b));
 box.querySelectorAll('button[data-all]').forEach(b=>b.onclick=()=>act('all',b.dataset.all,b))}
load();learned();
""", h1="Review")

# Activity
def _strip_fm(p):
    return re.sub(r"^---.*?---\n", "", p.read_text(errors="ignore"), flags=re.S)[:5000]


checkins = "".join(f'<details class="fold"><summary>{e(p.stem)}</summary><pre>{e(_strip_fm(p))}</pre></details>' for p in reversed(wk[-12:]))
page("activity", "Activity", f"""
<section id="did">{sh("What Hermes did", "last 7 days")}{ul(act_items, "No activity logged.")}</section>
<section id="audit">{sh("Task audit", f"{len(audit_rows)} events · last {AUDIT_DAYS} days")}{audit_html}</section>
<section id="alertreviews">{sh("Alert reviews", f"{len(alert_review_rows)} logged")}{ul(alert_review_rows, "No alert reviews yet — dismiss or snooze one on the Alerts page.")}</section>
<section id="checkins">{sh("Weekly check-ins")}{checkins or '<p class="empty">None yet — first one Sunday 6pm.</p>'}</section>
""", AUDIT_JS, tabs=True)

# System
page("system", "System", f"""<div class="grid2">
<section>{sh("Scheduled jobs", len(job_items))}{ul(job_items, "No jobs.")}</section>
<section>{sh("Health")}<ul>
<li>Last heartbeat → HA watchdog: {e(last_hb or "none yet")}</li><li>Memory: {mem_avail}</li><li>Sync conflicts: {conflicts}</li>
</ul>{''.join(f'<p class="warn">{e(x)}</p>' for x in errors)}</section></div>
""", sub="All systems OK" if status_ok else e(problems))
