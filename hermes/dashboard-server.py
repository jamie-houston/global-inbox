# Dashboard server — serves the pages dashboard-build.py writes, plus a tiny JSON API:
#   GET  /api/jobs                   every job and timer: words, when, how the last run went, what its AI costs (jobslist.py)
#   POST /api/jobs                   {"name","do": run|pause|resume}: only what the job's words allow → {"ok","said"} (jobslist.press)
#   GET  /api/alerts                 every alert module + its config and last result + alert history
#   POST /api/alerts/<id>            {"enabled": bool, "tier": "alarm|nudge|log"}
#   POST /api/alerts/<id>/test       send a test through the alert's current class (a test nudge is not counted)
#   POST /api/alerts/review          {"id","key","msg","decision": dismiss|snooze|reopen,"note","days"} → reviews.json
#                                    (the Alerts page's "Needs review"; any review with a note is the queue Claude follows up)
#   GET  /api/review?kind=email|unsub  the open items of a standing Review, by group (reviewlib.payload)
#   POST /api/review                 {"kind","id"|"ids","action"} → reviewlib.act (id "all" = every open item that allows it, e.g.
#                                    trash-all; "ids" = a group card; action "undo" reverses a decision)
#                                    runs the Gmail / Todoist side effect, then syncs the Review's task; failed effects leave the item open
#                                    action "correct" logs an override as a one-off)
#   GET  /api/rules                  the learned email rules; ?id=<item> = recent subjects from that email's sender
#   POST /api/rules                  {"id","action": archive|trash|task|keep,"subject": text|null} → a standing rule for that sender
#   DELETE /api/rules/<id>           forget one rule
#   GET  /api/labels?ids=a,b         the owner's Gmail labels and which are on those Review emails (reviewlib.labels)
#   POST /api/labels                 {"ids","label","on": bool} → add or remove one existing label
#   POST /api/triage-now             runs gmail-triage.sh now (the Email panel's "Check now"); returns when the run ends
#   POST /api/answers/done           {"ts": "<answer timestamp>"} → hides that answer on the Tasks page (answers-done.json), rebuilds
#   GET  /api/capture?id=            what became of a captured line: {"sorted": bool, "text": "..."}
#   POST /api/capture                {"text": "..."} → Todoist Inbox, labels capture + via-dashboard (Tasker contract); "from": "page" → via-page, the phone's page
#   GET  /api/now?minutes=N&device=D what-now.py --json (the Tasks page's "What now?" — same list as /now)
#            &area=&project=&topic=&context=   the filters; a value failing its pattern is dropped, not an error
#   POST /api/tasks/snooze|back|not-now|waiting|close|set   the phone's page's task buttons, each todoist-ops.py's own:
#                                    {"id": "t…"} + "when": hour|day|week|month · "date" · "was" · "what": due|context + "value"
#   POST /api/tasks/done             {"id": "t…|b…"} → what-now.py done <id> (Todoist close, or strike backlog line + log), rebuilds
#   POST /api/projects/archive       {"path": "areas/….md"} → that project note's status: done + a dated Activity-log line, rebuilds
#                                    (its open Todoist tasks are reported, not closed)
# Bound to this machine only; reachable only through `tailscale serve` (tailnet-only). Writes require
# Content-Type: application/json + X-Dash: 1, which a cross-site page can't send without a preflight
# this server refuses. systemd user unit: task-dashboard.
import importlib.util, json, os, re, subprocess, sys, threading, urllib.error, urllib.parse
from datetime import date, datetime, timedelta
from datetime import time as dtime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, "/home/hermes/.hermes/alerts")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alertlib  # noqa: E402
import jobslist  # noqa: E402
import private_settings  # noqa: E402
import reviewlib  # noqa: E402
import taskstore  # noqa: E402

private_settings.require("dashboard_url", "todoist_backlog_sections")  # for what its buttons start
ZONE = ZoneInfo(private_settings.need("timezone"))
EMPLOYER = private_settings.need("employer").lower()
PAGES = Path("/home/hermes/dashboard")
VAULT = Path("/home/hermes/vault")
ANSWERS_DONE = Path("/home/hermes/.hermes/answers-done.json")
ANSWERS = Path("/home/hermes/.hermes/answers.jsonl")
BUILD = "/home/hermes/.hermes/scripts/dashboard-build.py"
WHAT_NOW = "/home/hermes/.hermes/scripts/what-now.py"
TRIAGE = "/home/hermes/.hermes/scripts/gmail-triage.sh"  # the cron wrapper: flock'd, so a run already going makes this one a no-op
NOW_FILTERS = {  # /api/now param -> allowed value (anything else is dropped)
    "area": r"home|work|personal|family|financial",
    "context": r"home|errands|phone|computer|driving|online",
    "project": r"\w[\w .-]{0,79}",  # a todoist-label, or a note name (may hold spaces)
    "topic": r"[A-Za-z][\w/.-]{0,59}",
}

# Notifications that are neither alert modules nor jobs — listed on the Alerts page. The jobs are `GET /api/jobs`.
FIXED = [
    {"name": "Hermes is down (watchdog)", "where": "Home Assistant automation", "route": "alarm",
     "detail": "No heartbeat for 20 min → push, repeats every 6h. Turn off in HA → Automations."},
    {"name": "Timed task reminders", "where": "Todoist app", "route": "phone (Todoist)",
     "detail": "Any task with a due time."},
]


def alerts_payload():
    state = alertlib.load_json(alertlib.STATE, {})
    mods = []
    for m in alertlib.modules():
        st = state.get(m["id"], {})
        mods.append({k: m[k] for k in ("id", "name", "description", "every", "tier", "enabled", "cooldown")} |
                    {k: st.get(k, "") for k in ("last_run", "last_status", "last_error", "last_fired", "last_message", "status")})
    hist = alertlib.history()
    return {"modules": mods, "fixed": FIXED, "history": hist, "review": alertlib.review_items(state, hist)}


def capture(text, via="via-dashboard"):
    return taskstore.http(f"{taskstore.TODOIST}/tasks", taskstore.key(), {"content": text, "labels": ["capture", via]}, timeout=20)["id"]


AREA_IDS = {pid: area.capitalize() for pid, area in taskstore.areas().items()}
DRAIN_LOG = VAULT / "_hermes/logs/capture-drain.md"


def due_words(due, today):
    """A Todoist `due` object as "today", "tomorrow at 17:00" or "Fri <Mon D>"; with no `today`, always the date."""
    at = due["date"]
    if "T" in at:
        when = datetime.fromisoformat(at.replace("Z", "+00:00"))
        when = when.astimezone(ZONE) if when.tzinfo else when
        day, clock = when.date(), f" at {when:%H:%M}"
    else:
        day, clock = date.fromisoformat(at), ""
    words = {0: "today", 1: "tomorrow"}.get((day - today).days if today else None, f"{day:%a %b} {day.day}")
    return words + clock


def project_names():
    """{todoist-label: note name} of the live projects, as what-now.py reads them."""
    spec = importlib.util.spec_from_file_location("whatnow", os.path.join(os.path.dirname(__file__), "what-now.py"))
    what_now = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(what_now)
    return what_now.project_notes()


def logged(task, log):
    """Where the newest drain-log line with this task's words says it went, not one older than the task; else None."""
    added = datetime.fromisoformat(task["added_at"].replace("Z", "+00:00")).astimezone(ZONE)
    for line in reversed(log.splitlines()):
        m = re.match(r'- (\d{4}-\d\d-\d\d \d\d:\d\d) — "(.*?)" → (.+)', line)
        if m and m[2] == task["content"] and m[1] >= f"{added:%Y-%m-%d %H:%M}":
            return m[3]
    return None


def question_of(where):
    """What Hermes asks, from a drain-log line about a `needs-triage` capture: after "asks:", else after "needs-triage"."""
    where = (where or "").removesuffix(" [drain]")
    mark = " — asks: " if " — asks: " in where else "needs-triage"
    return where.partition(mark)[2].strip(" ,:;—-()")


def answer_to(tid):
    """What answer-question.py wrote for this task, or None."""
    try:
        lines = ANSWERS.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return None
    for line in reversed(lines):
        try:
            a = json.loads(line)
        except ValueError:
            continue
        if a.get("task") == tid:
            return a.get("answer")
    return None


def capture_status(task, log, today, projects, answer=None):
    """What became of a line the Tasks pane or the phone's page posted: the Todoist task, else the drain log. `sorted` and
    `text` are what the pane reads; `look`, `asks`, `answer` and `answering` are for the page."""
    labels = task.get("labels", [])
    area = AREA_IDS.get(task.get("project_id"))
    page = "via-page" in labels  # its reply is kept for a week, so it names the day, not "today"
    due = due_words(task["due"], None if page else today) if task.get("due") else None
    closed = lambda how: {"sorted": False, "text": "", "closed": how}  # for the page, which asks again for the log line
    done = lambda text: {"sorted": True, "text": text}
    project = next((f", {projects[l]}" for l in labels if l in projects), "")
    if "question" in labels:
        if task.get("is_deleted") and not answer:
            return closed("Deleted")
        return {**done("A question: the answer goes to your phone and the dashboard"), **({"answer": answer} if answer else {"answering": True})}
    if not (task.get("checked") or task.get("is_deleted")):
        if "capture" in labels or "health" in labels:
            return {"sorted": False, "text": ""}
        if "needs-triage" in labels and not area:  # moved to an area by hand is filed, label or not
            asks = question_of(logged(task, log))  # none yet: the label changes before the line is written
            return {**done("Needs a look: in the Inbox" + (f", due {due}" if due else "")), "look": True, **({"asks": asks} if asks else {})}
        if EMPLOYER in labels:
            return done("On your work-laptop list (Work)")
        if "backlog" in labels:
            return done(f"In the {area} backlog{project}: no date, so it is not on today’s list")
        return done(f"On your list: {area or 'Inbox'}{project}, " + (f"due {due}" if due else "no date"))
    if "needs-triage" in labels:  # asked about, then closed in Todoist: its log line would say it still needs a look
        return done("Done")
    # The drain completes a capture it filed elsewhere (a backlog task, a note); its log line says where.
    where = logged(task, log)
    if where is None or (page and where.endswith("[fast]")):  # that line says where a task still open was put, and "due today"
        return closed("Deleted" if task.get("is_deleted") else "Done")
    filed = re.search(r"backlog", where, re.I) and re.search(r"\b(Home|Work|Personal|Family|Financial)\b", where)
    if filed:
        project = next((f", {name}" for label, name in projects.items()
                        if re.search(rf"(?<![\w-]){re.escape(label)}(?![\w-])", where)), "")
        return done(f"In the {filed[1]} backlog{project}: no date, so it is not on today’s list")
    return done(f"Sorted: {where.removesuffix(' [drain]')[:200]}")


def captured(tid):
    try:
        task = taskstore.http(f"{taskstore.TODOIST}/tasks/{tid}", taskstore.key(), timeout=20)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return {"sorted": False, "text": "", "closed": "Deleted"}
    log = DRAIN_LOG.read_text(encoding="utf-8") if DRAIN_LOG.exists() else ""
    return capture_status(task, log, datetime.now(ZONE).date(), project_names(), answer_to(tid))


def rebuild():  # so every device sees the change
    subprocess.Popen([sys.executable, BUILD], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def mark_answer_done(ts):
    done = json.loads(ANSWERS_DONE.read_text()) if ANSWERS_DONE.exists() else []
    if ts not in done:
        ANSWERS_DONE.write_text(json.dumps((done + [ts])[-200:]))
    rebuild()


def archive_project(rel):
    """Set a project note's frontmatter `status:` to done and log it — only those two lines change (Syncthing).
    Returns (message, error); the path must be a `type: project` note under areas/, never in private/."""
    from datetime import date
    if not re.fullmatch(r"areas/[^\0]{1,300}\.md", rel) or ".." in rel.split("/") or "private" in rel.split("/"):
        return None, "bad path"
    f = VAULT / rel
    if not f.is_file() or not f.resolve().is_relative_to((VAULT / "areas").resolve()):
        return None, "no such note"
    lines = f.read_text(encoding="utf-8").split("\n")
    end = lines.index("---", 1) if lines[0] == "---" and "---" in lines[1:] else 0
    fm = {l.split(":", 1)[0].strip(): l.split(":", 1)[1].split("#")[0].strip() for l in lines[1:end] if ":" in l}
    if fm.get("type") != "project":
        return None, "not a project note"
    st = next((i for i in range(1, end) if lines[i].startswith("status:")), None)
    if st is None:
        return None, "no status line"
    lines[st] = "status: done"
    log = f"- {date.today().isoformat()} — Archived from dashboard: status → done."
    if "## Activity log" in lines:
        lines.insert(lines.index("## Activity log") + 1, log)
    else:
        lines += (["", "## Activity log", log] if lines[-1] else ["## Activity log", log, ""])
    f.write_text("\n".join(lines), encoding="utf-8")
    rebuild()
    msg, label = f"Archived {f.stem}.", fm.get("todoist-label")
    if label:
        try:
            q = urllib.parse.urlencode({"label": label, "limit": 200})
            n = len(taskstore.http(f"{taskstore.TODOIST}/tasks?{q}", taskstore.key(), timeout=20)["results"])
            if n:
                msg += f" {n} open task{'s' if n != 1 else ''} still in Todoist (@{label})."
        except Exception:
            msg += " (couldn't check Todoist for open tasks.)"
    return msg, None


def what_now(*args):
    return subprocess.run([sys.executable, WHAT_NOW, *args], capture_output=True, text=True, timeout=60)


OPS = os.path.join(os.path.dirname(WHAT_NOW), "todoist-ops.py")
SNOOZE = {"hour": 3600, "day": None, "week": 7 * 86400, "month": 30 * 86400}  # seconds, as `task-session` has them


def task_change(path, body):
    """The phone's page's task buttons: todoist-ops.py's arguments for one, or None if what was asked isn't one of them."""
    tid = str(body.get("id") or "")
    if not re.fullmatch(r"t[A-Za-z0-9]{1,40}", tid):
        return None
    day = r"\d{4}-\d{2}-\d{2}"
    if path == "/api/tasks/snooze" and body.get("when") in SNOOZE:
        now = datetime.now(ZONE)
        until = now + timedelta(seconds=SNOOZE[body["when"]]) if body["when"] != "day" else datetime.combine(
            now.date() + timedelta(days=1), dtime(6), ZONE)
        return ["snooze", tid, str(int(until.timestamp() * 1000))]
    if path == "/api/tasks/back":
        return ["back", tid]
    if path == "/api/tasks/not-now":
        return ["demote", tid, "--plain"]
    if path == "/api/tasks/waiting" and re.fullmatch(day, str(body.get("date") or "")):
        return ["wait", tid, body["date"]]
    if path == "/api/tasks/close" and re.fullmatch(day, str(body.get("was") or "")):
        return ["close", tid, "--due-was", body["was"]]
    if path == "/api/tasks/set" and body.get("what") == "context" and re.fullmatch(r"[a-z]{1,20}", str(body.get("value") or "")):
        return ["set", tid, "context", body["value"]]
    if path == "/api/tasks/set" and body.get("what") == "due":
        value, today = str(body.get("value") or ""), datetime.now(ZONE).date()
        days = {"today": 0, "tomorrow": 1, "week": 7}
        value = (today + timedelta(days=days[value])).isoformat() if value in days else value
        if value == "none" or re.fullmatch(day, value):
            return ["set", tid, "due", value]
    return None


SETTLE_WAIT = 5  # seconds Email Review waits for the look at closed tasks; the Mac gives up on the list after 20


def settle_review():
    try:
        if reviewlib.settle_closed():
            reviewlib.sync("email")
    except Exception as e:  # the list still opens, with what it had
        print(f"review: closed tasks not checked: {type(e).__name__}", file=sys.stderr)


# A mock-up, and the copy kept of one, is a page some session wrote. It runs as a site of its own, so its scripts can't read this server or press anything on it.
APART = "sandbox allow-scripts allow-forms allow-modals allow-popups"


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json", apart=False):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        if apart:
            self.send_header("Content-Security-Policy", APART)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/alerts":
            return self._send(200, alerts_payload())
        if path == "/api/jobs":
            try:
                return self._send(200, jobslist.read())
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                return self._send(502, {"error": f"the jobs weren't read: {type(e).__name__}"})
        if path == "/api/capture":
            tid = urllib.parse.parse_qs(self.path.partition("?")[2]).get("id", [""])[0]
            if not re.fullmatch(r"[A-Za-z0-9]{1,40}", tid):
                return self._send(400, {"error": "bad id"})
            try:
                return self._send(200, captured(tid))
            except Exception as e:
                return self._send(502, {"error": f"Todoist: {e}"})
        if path == "/api/review":
            kind = urllib.parse.parse_qs(self.path.partition("?")[2]).get("kind", [""])[0]
            if kind not in ("email", "unsub"):
                return self._send(400, {"error": "kind must be email or unsub"})
            if kind == "email":  # a Todoist that hangs is not waited for: the look goes on by itself
                look = threading.Thread(target=settle_review, daemon=True)
                look.start()
                look.join(SETTLE_WAIT)
            return self._send(200, reviewlib.payload(kind)[kind])
        if path == "/api/rules":
            iid = urllib.parse.parse_qs(self.path.partition("?")[2]).get("id", [""])[0]
            try:
                return self._send(200, reviewlib.from_sender(iid) if iid else {"rules": reviewlib.load_rules()})
            except Exception as e:
                return self._send(400, {"error": str(e)})
        if path == "/api/labels":
            ids = urllib.parse.parse_qs(self.path.partition("?")[2]).get("ids", [""])[0].split(",")
            try:
                return self._send(200, reviewlib.labels(ids))
            except Exception as e:
                return self._send(400, {"error": str(e)})
        if path in ("/api/now", "/api/board"):
            q = urllib.parse.parse_qs(self.path.partition("?")[2])
            args = ["--json"] if path == "/api/now" else ["board"]
            if re.fullmatch(r"\d{1,4}", (m := q.get("minutes", [""])[0])):
                args += ["--minutes", m]
            if (d := q.get("device", [""])[0]) in ("laptop", "phone", "out"):
                args += ["--device", d]
            for k, pat in NOW_FILTERS.items():
                if re.fullmatch(pat, v := q.get(k, [""])[0]):
                    args += ["--" + k, v]
            r = what_now(*args)
            if r.returncode:
                return self._send(502, {"error": (r.stdout + r.stderr).strip()[-300:]})
            if path == "/api/now":
                return self._send(200, r.stdout.encode())
            got = json.loads(r.stdout)
            got.pop("put_off", None)  # the Mac's, with mail ids in it; the page has each task's `asleep`
            return self._send(200, got)
        name = "index.html" if path == "/" else path.lstrip("/")
        f = PAGES / name
        if re.fullmatch(r"[a-z0-9-]+\.html", name) and f.exists():
            return self._send(200, f.read_bytes(), "text/html; charset=utf-8", apart=name.startswith(("mockup-", "kept-")))
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.headers.get("X-Dash") != "1" or "application/json" not in self.headers.get("Content-Type", ""):
            return self._send(403, {"error": "forbidden"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        if self.path == "/api/jobs":  # Run now, Pause, Turn on again
            if not isinstance(body, dict):
                return self._send(400, {"error": "bad request"})
            code, said = jobslist.press(body.get("name"), body.get("do"))
            return self._send(code, {"ok": True, "said": said} if code == 200 else {"error": said})
        ids = {m["id"]: m for m in alertlib.modules()}
        if self.path == "/api/alerts/review":
            decision = body.get("decision")
            if body.get("id") not in (*ids, alertlib.SETTINGS_ALERT) or decision not in (*alertlib.DECISIONS, "reopen"):
                return self._send(400, {"error": "bad id or decision"})
            key, note, days = str(body.get("key") or "")[:200], str(body.get("note") or "").strip(), int(body.get("days") or 0)
            if decision == "snooze" and not 1 <= days <= 90:
                return self._send(400, {"error": "days 1-90"})
            alertlib.review(body["id"], key, str(body.get("msg") or ""), decision, note, days)
            rebuild()  # the Activity page lists reviews
            try:
                reviewlib.sync("alerts")  # the "Alerts: N to review" Todoist task follows the page
            except Exception:
                pass
            return self._send(200, alerts_payload())
        m = re.fullmatch(r"/api/alerts/([a-z0-9-]+)(/test)?", self.path)
        if m and m[1] in ids:
            mod = ids[m[1]]
            if m[2]:
                sent = alertlib.deliver(mod["id"], mod["name"], mod["tier"], "Test alert from the dashboard — this is where it will arrive.", test=True)
                return self._send(200, {"sent": sent})
            alertlib.set_config(mod["id"], **{k: body[k] for k in ("enabled", "tier") if k in body})
            return self._send(200, alerts_payload())
        if self.path == "/api/review":
            kind, action, ids = body.get("kind"), str(body.get("action") or ""), body.get("ids")
            iid = ids if isinstance(ids, list) and 0 < len(ids) <= 500 else str(body.get("id") or "")
            if (kind not in ("email", "unsub") or not re.fullmatch(r"[a-z]{2,10}", action)
                    or not all(isinstance(i, str) and re.fullmatch(r"[\w.@:-]{1,120}", i) for i in ([iid] if isinstance(iid, str) else iid))):
                return self._send(400, {"error": "bad kind, id or action"})
            try:
                res = reviewlib.act(kind, iid, action)
            except Exception as e:
                return self._send(400, {"error": str(e)})
            return self._send(200 if not res["errors"] else 502, {**res, **reviewlib.payload(kind)[kind]})
        if self.path == "/api/rules":
            iid, action, subject = body.get("id"), body.get("action"), body.get("subject")
            if not isinstance(iid, str) or not isinstance(action, str) or not (subject is None or isinstance(subject, str) and len(subject) <= 120):
                return self._send(400, {"error": "bad id, action or subject"})
            try:
                return self._send(200, {"rule": reviewlib.add_rule(iid, action, subject)})
            except Exception as e:
                return self._send(400, {"error": str(e)})
        if self.path == "/api/labels":
            ids, label, on = body.get("ids"), body.get("label"), body.get("on")
            if not (isinstance(ids, list) and 0 < len(ids) <= 500 and all(isinstance(i, str) for i in ids)
                    and isinstance(label, str) and 0 < len(label) <= 225 and isinstance(on, bool)):
                return self._send(400, {"error": "bad ids, label or on"})
            try:
                return self._send(200, reviewlib.labels(ids, label, on))
            except Exception as e:
                return self._send(400, {"error": str(e)})
        if self.path == "/api/triage-now":  # the Email panel's "Check now": the same run the cron makes
            try:
                r = subprocess.run(["bash", TRIAGE], capture_output=True, text=True, timeout=170)
            except subprocess.TimeoutExpired:
                return self._send(504, {"error": "gmail-triage took over 170 s; it may still be running"})
            if r.returncode:
                return self._send(502, {"error": (r.stdout + r.stderr).strip()[-300:] or f"exit {r.returncode}"})
            return self._send(200, {"ok": True})
        if self.path == "/api/answers/done":
            ts = body.get("ts") or ""
            if not re.fullmatch(r"[0-9T:.+\-Z]{10,40}", ts):
                return self._send(400, {"error": "bad ts"})
            mark_answer_done(ts)
            return self._send(200, {"ok": True})
        if self.path == "/api/tasks/done":
            iid = body.get("id") or ""
            if not re.fullmatch(r"[tb][A-Za-z0-9]{1,40}", iid):
                return self._send(400, {"error": "bad id"})
            r = what_now("done", iid)
            if r.returncode:
                return self._send(502, {"error": (r.stdout + r.stderr).strip()[-300:]})
            rebuild()
            return self._send(200, {"ok": True, "msg": r.stdout.strip()})
        if self.path in ("/api/tasks/snooze", "/api/tasks/back", "/api/tasks/not-now", "/api/tasks/waiting", "/api/tasks/close", "/api/tasks/set"):
            args = task_change(self.path, body)
            if not args:
                return self._send(400, {"error": "bad request"})
            r = subprocess.run([sys.executable, OPS, *args, "--via", "dashboard"], capture_output=True, text=True, timeout=60)
            if r.returncode:
                return self._send(502, {"error": (r.stdout + r.stderr).strip()[-300:]})
            rebuild()
            return self._send(200, {"ok": True})
        if self.path == "/api/request":  # a family request's four buttons
            tid, action = str(body.get("id", "")), body.get("action")
            if not re.fullmatch(r"[A-Za-z0-9]+", tid) or action not in ("do-it", "not-now", "done", "cant"):
                return self._send(400, {"error": "bad request"})
            r = subprocess.run([sys.executable, os.path.join(os.path.dirname(WHAT_NOW), "todoist-ops.py"),
                                "request", tid, action, "--via", "dashboard"],
                               capture_output=True, text=True, timeout=60)
            if r.returncode:
                return self._send(500, {"error": (r.stdout or r.stderr).strip()[:300]})
            rebuild()
            return self._send(200, {"ok": True})
        if self.path == "/api/tasks/move":
            iid, to = str(body.get("id") or ""), body.get("to")
            if not re.fullmatch(r"[tb][A-Za-z0-9]{1,40}", iid) or to not in ("todo", "doing", "waiting"):
                return self._send(400, {"error": "bad id or column"})
            r = subprocess.run([sys.executable, os.path.join(os.path.dirname(WHAT_NOW), "todoist-ops.py"),
                                "move", iid, to, "--via", "dashboard"], capture_output=True, text=True, timeout=60)
            if r.returncode:
                return self._send(502, {"error": (r.stdout + r.stderr).strip()[-300:]})
            rebuild()
            return self._send(200, {"ok": True})
        if self.path == "/api/projects/archive":
            msg, err = archive_project(str(body.get("path") or ""))
            if err:
                return self._send(400, {"error": err})
            return self._send(200, {"ok": True, "msg": msg})
        if self.path == "/api/capture":
            text = (body.get("text") or "").strip()
            if not text or len(text) > 500:
                return self._send(400, {"error": "text required (max 500 chars)"})
            try:
                return self._send(200, {"id": capture(text, "via-page" if body.get("from") == "page" else "via-dashboard")})
            except Exception as e:
                return self._send(502, {"error": f"Todoist: {e}"})
        self._send(404, {"error": "not found"})

    def do_DELETE(self):
        m = re.fullmatch(r"/api/rules/([0-9a-f]{6})", self.path)
        if self.headers.get("X-Dash") != "1" or not m:
            return self._send(403 if m else 404, {"error": "forbidden" if m else "not found"})
        try:
            reviewlib.remove_rule(m[1])
        except Exception as e:
            return self._send(400, {"error": str(e)})
        self._send(200, {"ok": True})

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("127.0.0.1", 8095), H).serve_forever()
