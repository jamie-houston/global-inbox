# Alert runner — runs every due module in ~/.hermes/alerts/modules/, dedupes, routes.
# --no-agent Hermes cron every 5 min; prints nothing (silent).
# Spec: resources/task-system/03-alerting.md
import json, os, subprocess, sys
from datetime import datetime, timedelta

sys.path.insert(0, "/home/hermes/.hermes/alerts")
from alertlib import (REVIEWS, ROOT, SETTINGS_ALERT, STATE, alert_settings, alert_task, close_cleared, deliver, load_json, modules, now, one_line, parse_duration, save_json, silenced, task_ident, TIERS)  # noqa: E402

BACK = timedelta(hours=4)  # how long after its push a problem that went away and came back stays quiet, however long its cooldown

state = load_json(STATE, {})
reviews = load_json(REVIEWS, {})
t = now()


def due(m, st):
    last = st.get("last_run")
    every = m["every"]
    if "@" in every:  # daily at HH:MM
        hh, mm = map(int, every.split("@")[1].split(":"))
        target = t.replace(hour=hh, minute=mm, second=0, microsecond=0)
        return t >= target and (not last or last[:10] < t.date().isoformat())
    if not last:
        return True
    return t - datetime.fromisoformat(last) >= parse_duration(every) - timedelta(minutes=1)


def tell_settings(mods):
    """Never quiet by mistake: settings that can't be used, an entry that makes no alert, or an alert that ran this week and is
    now in neither a file nor the settings, is said once. Once more only after it has been right again."""
    entries, why = alert_settings()
    here = {m["id"] for m in mods}
    week = (t - timedelta(days=7)).isoformat()  # older is a check that was retired long ago
    gone = sorted({mid for mid, st in state.items() if mid not in here and st.get("last_run", "") > week}
                  | {one_line(mid) for mid in entries if mid not in here})
    file = ROOT / "settings-told.json"
    told = load_json(file, {"why": "", "gone": []})
    new = [mid for mid in gone if mid not in told["gone"]]
    if (why and not told["why"]) or new:
        if why:
            msg = f"The alert settings can't be used: private.json {why}." + (f" Not running: {', '.join(gone)}." if gone else "")
        else:
            msg = f"Not running: {', '.join(new)}. " + ("Its entry in the alert settings can't be used." if new[0] in map(one_line, entries)
                                                        else "It ran before, and now has no file and no settings.")
        if not deliver(SETTINGS_ALERT, "Alert settings", "nudge", msg,
                       f"{'broken' if why else new[0]}-{t.date().isoformat()}", first=True):
            return  # neither the phone nor Discord took it: again at the next run
    if told != {"why": why, "gone": gone}:
        save_json(file, {"why": why, "gone": gone})


# st["seen"]: the problems (task names) the check's last run reported or couldn't look at. Only there when that run was
# whole, so a task is closed only when two whole runs in a row don't have its problem.
closing = []
mods = modules()
try:
    tell_settings(mods)
except (Exception, SystemExit) as e:  # saying it must never cost the other alerts their run
    print(f"# telling about the alert settings failed: {e}")
for m in mods:
    st = state.setdefault(m["id"], {})
    if not m["enabled"]:
        st.pop("seen", None)
        continue
    if not due(m, st):
        continue
    sdir = ROOT / "state" / m["id"]
    sdir.mkdir(parents=True, exist_ok=True)
    cmd = ["bash", m["path"]] if m["path"].endswith(".sh") else ["/home/hermes/.hermes/hermes-agent/venv/bin/python", m["path"]]
    env = dict(os.environ, ALERT_STATE=str(sdir), PYTHONPATH=str(ROOT), HOME="/home/hermes")
    if "settings" in m:
        env["ALERT_SETTINGS"] = json.dumps(m["settings"])
    try:
        if m.get("problem"):
            rc, out, err = 1, "", m["problem"]
        else:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=env)
            rc, out, err = r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        rc, out, err = 1, "", "timed out after 180s"
    st["last_run"] = t.isoformat(timespec="seconds")
    if rc != 0:
        msg = (err.strip().splitlines() or ["exit %d" % rc])[-1][:300]
        if st.get("last_status") != "error":  # report the transition once, not every run
            broken = m["broken"] or ("nudge" if m["tier"] == "alarm" else "log")
            deliver(m["id"], m["name"] + " (check broken)", broken, f"The alert check itself failed: {msg}",
                    "broken", area=m["area"], first=True)
        st.update(last_status="error", last_error=msg)
        st.pop("seen", None)
        continue
    st["last_error"] = ""
    sent_keys = st.setdefault("sent", {})
    fired = False
    lines = [l for l in out.splitlines() if l.strip()]
    held = [l[len("#unsure"):].strip() for l in lines if l.startswith("#unsure")]  # "" = the whole run
    lines = [l for l in lines if not l.startswith("#unsure")]
    st["status"] = next((l[8:].strip() for l in lines if l.startswith("#status ")), "")
    st["active"] = {}  # what the check reports right now, sent or not — the dashboard's review list
    for line in [l for l in lines if not l.startswith("#status ")]:
        parts = line.split("\t")
        tier = m["tier"]
        if len(parts) > 2 and parts[-1] in TIERS:  # the line's own class
            cls = parts.pop()
            tier = m["tier"] if m["override"] else cls
        key, msg = parts[0], "\t".join(parts[1:]) if len(parts) > 1 else parts[0]
        extra, cooldown = {}, m["cooldown"]
        if line.startswith("{"):  # a mail alert: see alertlib's header
            try:
                d = json.loads(line)
                key, msg = d["key"], d["msg"]
                extra = {k: d[k] for k in ("title", "url", "detail") if d.get(k)}
                cooldown = d.get("cooldown") or cooldown  # this line's own, over the check's
                if d.get("class") in TIERS:
                    tier = m["tier"] if m["override"] else d["class"]
            except (ValueError, KeyError, TypeError):
                pass  # not one after all: send the line as it is
        st["active"][key] = msg.strip()[:300]
        if silenced(reviews, m["id"], key, msg.strip()[:300]):  # The owner dismissed or snoozed it on the Alerts page
            continue
        prev = sent_keys.get(key)
        closed = st.setdefault("closed", {})  # {key: does it have a task again}: its task closed itself since its last push
        hold = parse_duration(cooldown)
        if key in closed:
            hold = min(hold, BACK)
        if prev and t - datetime.fromisoformat(prev) < hold:
            # the cooldown holds the push, not the task: what is wrong again is on the list again
            if closed.get(key) is False and tier != "log" and alert_task(m["id"], m["name"], tier, msg.strip(), key, m["area"],
                                                     extra.get("title", ""), extra.get("detail", "")):
                closed[key] = True
            continue
        took = deliver(m["id"], m["name"], tier, msg.strip(), key, area=m["area"], first=not prev or closed.get(key) is False, **extra)
        if tier == "alarm" and not took:  # no phone, no reminder, no Discord: again at the next look, not after the cooldown
            continue
        closed.pop(key, None)
        sent_keys[key] = t.isoformat(timespec="seconds")
        st.update(last_fired=sent_keys[key], last_message=msg.strip()[:300])
        fired = True
    # forget dedupe keys older than 30 days
    st["sent"] = {k: v for k, v in sent_keys.items() if t - datetime.fromisoformat(v) < timedelta(days=30)} if sent_keys else {}
    st["last_status"] = "fired" if fired else "ok"
    before = st.pop("seen", None)
    if "" not in held:
        st["seen"] = sorted({task_ident(m["id"], k) for k in [*st["active"], *held]})
        if m["closes"] == "yes" and before is not None:
            closing.append((m, st, {*before, *st["seen"]}))

save_json(STATE, state)

# Only now, with every alert sent and the state saved: a slow or silent Todoist holds nothing up.
for m, st, still in closing:
    try:
        over = close_cleared(m["id"], m["name"], still)
    except Exception as e:
        print(f"# closing cleared tasks failed ({m['id']}): {e}")
        continue
    if over:  # one that comes back needs a task again; when it was sent is kept, for the cooldown
        st["closed"] = {k: st.get("closed", {}).get(k, False) and task_ident(m["id"], k) not in over
                        for k in st["sent"] if k in st.get("closed", {}) or task_ident(m["id"], k) in over}
        save_json(STATE, state)

try:  # keep the "Alerts: N to review" Todoist task in line with the Needs-review list
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import reviewlib
    reviewlib.sync("alerts")
except (Exception, SystemExit) as e:  # a missing setting must not fail the runner
    print(f"# alerts review sync failed: {e}")
