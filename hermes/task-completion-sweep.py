#!/usr/bin/env python3
"""Daily task-completion sweep, without an LLM.

Replaces the agent's `task-completion-sweep` cron prompt. For every Todoist task
completed in the last ~26 hours it adds a dated line to the `## Activity log` of
the right vault note:

  - the task carries a label that matches a project note's `todoist-label:`
    frontmatter  -> that project note
  - otherwise    -> the area hub (areas/<area>/<Area>.md)

The area comes from the task's Todoist project. Tasks still in the Inbox project
(voice and dashboard captures that were never moved) have no area, so: an area
label on the task (home/work/personal/family/financial) wins, else Jev
(typesafe/jev-1.13, the same cheap decisions model capture-fast uses) picks one
from the title. Jev's answer is used only at confidence >= 0.7; otherwise the
task is reported, not guessed. Tasks labelled `question` are answered questions,
not work, and are skipped. So are captures that `capture-drain` closed without
making a live task (filed to a backlog, a reference note, an inbox, or called a
duplicate): completing the capture is bookkeeping, not work done. The drain log
(`_hermes/logs/capture-drain.md`) is how they are recognised.

It also logs vault tasks ticked in Obsidian (global-inbox): any tagged
`- [x] … ✅ YYYY-MM-DD` line dated in the last 2 days gets the same line in its
own note's Activity log. One closed via `what-now.py done` is already logged, and
the title+date check below stops a second line.

Line format: "- YYYY-MM-DD — <title> (done)", inserted at the top of the log
(newest first, like the existing notes). Skips a title+date already in a log
line (a line starting "- 20"; the ticked task line itself doesn't count). Creates `## Activity log` when missing. Never deletes anything and
never touches Todoist (read-only).

Every decision is appended to `_hermes/logs/task-sweep-audit.md` (one line per
completed task: logged where, or why it was skipped) so it can be reviewed on the
dashboard (Activity -> Task audit) or by an agent.

Silent on success. Prints one line only for something the owner should know about
(a completed task whose area or note could not be found, or an API failure).

    task-completion-sweep.py            normal run
    task-completion-sweep.py --dry-run  print what would be logged, change nothing
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tasklines as tl  # noqa: E402
import private_settings  # noqa: E402
import taskstore  # noqa: E402

TZ = ZoneInfo(private_settings.need("timezone"))
VAULT = "/home/hermes/vault"
WINDOW = timedelta(hours=26)
TICK_DAYS = 2  # vault ticks: how far back a ✅ date is still logged

AREAS = {pid: (a, a.capitalize()) for pid, a in taskstore.areas().items()}  # Todoist project id -> (area folder, hub note)
LOG_HEADING = "## Activity log"
DRAIN_LOG = f"{VAULT}/_hermes/logs/capture-drain.md"
AUDIT_LOG = f"{VAULT}/_hermes/logs/task-sweep-audit.md"
DRAIN_LINE = re.compile(r'^- \S+ \S+ — "(.+?)" → (.*)$')
DECISIONS = "https://openrouter.ai/api/alpha/decisions"
JEV = "typesafe/jev-1.13"
JEV_MIN_CONFIDENCE = 0.7
AREA_QUESTION = {"area": {
    "type": "choice",
    "instructions": "Which life area does this completed task belong to?",
    "criteria": {
        "work": "Job, coding, side projects, AI tools, team tools",
        "home": "The house: chores, laundry, repairs, yard, appliances, contractors",
        "personal": "Own health, doctor, hobbies, writing, self-improvement",
        "family": "Spouse, kids, pets, family events and errands for them",
        "financial": "Money: bills, budget, credit cards, banking, taxes, insurance",
    },
}}
AREA_FOLDERS = {folder: hub for folder, hub in AREAS.values()}


def env(name):
    for line in open("/home/hermes/.hermes/.env"):
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"')
    raise KeyError(name)


def todoist_get(token, path, params):
    return taskstore.http(f"{taskstore.TODOIST}{path}?{urllib.parse.urlencode(params)}", token)


def completed_tasks(token, since, until):
    items, cursor = [], None
    while True:
        params = {"since": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "until": until.strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 200}
        if cursor:
            params["cursor"] = cursor
        page = todoist_get(token, "/tasks/completed/by_completion_date", params)
        items += page.get("items", [])
        cursor = page.get("next_cursor")
        if not cursor:
            return items


def closed_captures():
    """Lower-cased capture texts the drain closed without a live Todoist task."""
    closed = set()
    try:
        for line in open(DRAIN_LOG, encoding="utf-8"):
            m = DRAIN_LINE.match(line.strip())
            if m and not m[2].startswith(("Todoist", "needs-triage")):
                closed.add(m[1].strip().lower())
    except OSError:
        pass
    return closed


def jev_area(key, title):
    """Return the area folder Jev picks for `title`, or None when not confident."""
    req = urllib.request.Request(DECISIONS, data=json.dumps(
        {"model": JEV, "state": title, "questions": AREA_QUESTION}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        a = json.load(r)["answers"]["area"]
    return a["choice"] if a.get("confidence", 0) >= JEV_MIN_CONFIDENCE else None


def task_area(t, title, jev_key):
    if t.get("project_id") in AREAS:
        return AREAS[t["project_id"]][0]
    for label in t.get("labels", []):
        if label in AREA_FOLDERS:
            return label
    try:
        return jev_area(jev_key(), title)
    except Exception:
        return None


def project_notes(area):
    """{todoist-label: path} for `type: project` notes under areas/<area>/."""
    found = {}
    for root, _, files in os.walk(f"{VAULT}/areas/{area}"):
        for f in files:
            if not f.endswith(".md"):
                continue
            path = os.path.join(root, f)
            head = open(path, encoding="utf-8").read(2000)
            if not head.startswith("---"):
                continue
            fm = head.split("---", 2)[1] if head.count("---") >= 2 else ""
            label = re.search(r"^todoist-label:\s*(\S+)", fm, re.M)
            if label and re.search(r"^type:\s*project\b", fm, re.M):
                found[label.group(1)] = path
    return found


def add_line(path, line, date, title, dry):
    text = open(path, encoding="utf-8").read()
    if any(date in l and title in l for l in text.splitlines() if l.startswith("- 20")):
        return False
    if LOG_HEADING in text:
        text = text.replace(LOG_HEADING + "\n", LOG_HEADING + "\n" + line + "\n", 1)
    else:
        text = text.rstrip("\n") + f"\n\n{LOG_HEADING}\n{line}\n"
    if not dry:
        open(path, "w", encoding="utf-8").write(text)
    return True


def audit(records, dry):
    """Append `- run time — "title" (completed DATE) → decision`, once per task+date."""
    if not records or dry:
        return
    try:
        old = open(AUDIT_LOG, encoding="utf-8").read()
    except OSError:
        old = "# Task sweep audit\n\nOne line per task Todoist reported completed, and what the daily sweep did with it.\n\n"
    stamp = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    new = [f'- {stamp} — "{t}" (completed {d}) → {x}\n' for t, d, x in records
           if f'"{t}" (completed {d}) → ' not in old]
    if new:
        open(AUDIT_LOG, "w", encoding="utf-8").write(old + "".join(new))


def vault_ticks(dry):
    """Log tasks ticked in the vault. Returns audit records."""
    since = (datetime.now(TZ).date() - timedelta(days=TICK_DAYS)).isoformat()
    records = []
    for path, title, date in tl.done_items(VAULT):
        if date < since:
            continue
        line = f"- {date} — {title} (done)"
        if add_line(path, line, date, title, dry):
            rel = os.path.relpath(path, VAULT)
            records.append((title, date, f"logged in {rel} (ticked in the vault)"))
            if dry:
                print(f"would log in {rel}: {line}")
    return records


def main():
    dry = "--dry-run" in sys.argv
    now = datetime.now(timezone.utc)
    audit(vault_ticks(dry), dry)  # before the Todoist read, so an API failure doesn't skip it
    try:
        tasks = completed_tasks(taskstore.key(), now - WINDOW, now)
    except Exception as e:  # report, don't hide: a silent failure means a day of lost log lines
        print(f"task-completion-sweep: Todoist read failed ({e})")
        return 1
    if dry:
        print(f"{len(tasks)} completed task(s); first item keys: "
              f"{sorted(tasks[0]) if tasks else '-'}")

    notes, problems, logged, closed, records = {}, [], 0, closed_captures(), []
    for t in tasks:
        title = (t.get("content") or "").strip()
        date = datetime.fromisoformat(t["completed_at"].replace("Z", "+00:00")).astimezone(TZ).strftime("%Y-%m-%d")
        if not title or {"via-family", "needs-triage"} <= set(t.get("labels", [])):
            continue  # a family request closed untouched: nothing about it goes to the vault or Jev
        if "question" in t.get("labels", []):
            records.append((title, date, "skipped — question, not work"))
            continue
        if "moved-to-backlog" in t.get("labels", []):
            records.append((title, date, "skipped — moved back to a backlog, not done"))
            continue
        if "dropped" in t.get("labels", []):
            records.append((title, date, "skipped — dropped in a Review, not done"))
            continue
        if title.lower() in closed:
            records.append((title, date, "skipped — capture closed by the drain (filed elsewhere), not work done"))
            continue
        folder = task_area(t, title, lambda: env("OPENROUTER_API_KEY"))
        if not folder:
            problems.append(f"{title} (area unclear)")
            records.append((title, date, "NOT FILED — area unclear"))
            continue
        hub = AREA_FOLDERS[folder]
        notes.setdefault(folder, project_notes(folder))
        target = next((notes[folder][l] for l in t.get("labels", []) if l in notes[folder]), None)
        target = target or f"{VAULT}/areas/{folder}/{hub}.md"
        if not os.path.exists(target):
            problems.append(f"{title} (no note {os.path.basename(target)})")
            records.append((title, date, f"NOT FILED — no note {os.path.basename(target)}"))
            continue
        line = f"- {date} — {title} (done)"
        rel = os.path.relpath(target, VAULT)
        if add_line(target, line, date, title, dry):
            logged += 1
            records.append((title, date, f"logged in {rel}"))
            if dry:
                print(f"would log in {os.path.relpath(target, VAULT)}: {line}")
    audit(records, dry)
    if problems:
        print("task-completion-sweep: could not file: " + "; ".join(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
