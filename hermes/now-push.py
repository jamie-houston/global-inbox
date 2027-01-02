#!/home/hermes/.hermes/hermes-agent/venv/bin/python
# The 08:00 push: start-by Tasks, the morning's queued nudges, and a Digest if the owner hasn't looked
# at the queue since the last check. All in one push; with a Digest it uses no nudge slot.
# --no-agent Hermes cron, 08:00. Prints nothing (silent delivery). The Digest came later.
import importlib.util, os, sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, "/home/hermes/.hermes/alerts")
import alertlib  # noqa: E402

LOOKED = Path("/home/hermes/.hermes/state/orchestrator-looked")  # written by orchestrator-looked


def what_now():
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("what_now", os.path.join(here, "what-now.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def looked_since(since):
    """Has the owner looked (Orchestrator message, Tasks panel button, /now) since `since`?"""
    try:
        return bool(since) and datetime.fromisoformat(LOOKED.read_text().strip()) >= datetime.fromisoformat(since)
    except (OSError, ValueError):
        return False


def starts_today(tasks, today):
    """Open, non-recurring tasks with a real deadline whose start-by (the due date) or deadline is today."""
    out = []
    for t in tasks:
        due, deadline = t.get("due") or {}, (t.get("deadline") or {}).get("date")
        if deadline and not due.get("is_recurring") and today in ((due.get("date") or "")[:10], deadline):
            out.append(f"• {t['content']} (deadline {'today' if deadline == today else deadline[5:]})")
    return out


def digest(wn, token, tasks, today):
    """"8 due · Email: 3 follow-ups · Top: Water the plants"."""
    items = wn.todoist_items(token)
    due = sum(1 for i in items if i["source"] == "todoist" and i["context"] != "waiting"
              and any(d and d <= today for d in (i["due"], i["deadline"])))
    reviews = [t["content"] for t in tasks if t["content"].startswith(("Email:", "Alerts:"))]
    top = wn.pick([i for i in items if i["source"] == "todoist"], None, None)[0]
    return " · ".join([f"{due} due", *reviews] + ([f"Top: {top[0]['title'][:60]}"] if top else []))


def main():
    today = datetime.now().date().isoformat()
    with alertlib.nudge_state() as s:
        queued, held, last = list(s["morning"]), list(s["held"]), s.get("digest_at")
    want = not looked_since(last)
    morning = [f"• {i['title']}: {i['msg']}" for i in queued]
    starts, summary = [], ""
    try:
        wn = what_now()  # in here, so a broken task store is said on the phone
        token = wn.key()
        tasks = wn.open_tasks(token)
        starts = starts_today(tasks, today)
        if want:
            summary = digest(wn, token, tasks, today)
    except (Exception, alertlib.private_settings.Missing) as e:  # a missing setting is a SystemExit, which said nothing
        sent = alertlib.nudge(f"digest-failed|{today}", "⚠️ Morning check failed",
                              "\n".join([f"Couldn't read Todoist: {e}", *morning]), morning=True)
        if sent == "phone":
            done(queued, [], None)
        return 0 if sent else 1
    parts = (["Starts or due today:", *starts] if starts else []) + morning
    if want:
        parts += [summary] + ([f"Held back ({len(held)}):"] + [f"• {h['title']}: {h['msg'][:100]}" for h in held[:5]] if held else [])
    if parts:
        title = ("☀️ Morning" if want else f"⏰ {len(starts)} start today" if starts
                 else queued[0]["title"] if len(queued) == 1 else f"🟡 {len(queued)} nudges")
        sent = alertlib.nudge(f"morning|{today}", title, "\n".join(parts), morning=True, free=want)
        if sent != "phone":  # everything stays queued for the next run
            return 0 if sent else 1  # a push that failed is reported by hermes-jobs; "dup" and "held" were refused
    # held lines were in this Digest, or the owner has looked and their tasks are in the queue
    done(queued, held, datetime.now().astimezone().isoformat(timespec="seconds"))
    return 0


def done(queued, held, checked):
    with alertlib.nudge_state() as s:
        s["morning"] = [i for i in s["morning"] if i not in queued]
        s["held"] = [i for i in s["held"] if i not in held]
        if checked:
            s["digest_at"] = checked


if __name__ == "__main__":
    sys.exit(main())
