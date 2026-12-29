#!/usr/bin/env python3
"""Fast path for voice captures: file timed reminders without an LLM.

Runs every 2 minutes as the pre-run script of the `capture-fast` cron. For each
Todoist task labelled `capture`, Jev (a decisions model on OpenRouter, ~$0.00002
a call) classifies it. A new timed reminder whose time this script can read is
filed directly: title cleaned, moved to its area, context label, p3, due time,
absolute reminder, drain-log line, label cleared. After filing anything, the
dashboard is rebuilt (detached) so it doesn't lag up to 10 minutes.

Anything else is left alone:
  - carries a time but can't be filed here → printed, which wakes the agent now
  - no time (ideas, tasks, changes)          → printed too, so the agent drains it now
                                               (this job is pinned to Haiku 5.5, like capture-drain)
  - @health                                  → the hourly job
  - starts with "question" or "?"            → answer-question.py, detached (not filed as a task)
  - from the phone's page (`via-page`) and asks something, no time in it → the same, with or without the word
  - starts with the employer's name or "work" → filed straight to Todoist Work, labelled with that name, no LLM
    (from the page, "question" and "work" without a colon are ordinary words: Jev is asked first whether it is a question)

Last stdout line is {"wakeAgent": false} unless something needs the agent now.
Any failure on a capture counts as "needs the agent now" — never drop a reminder.
Each capture wakes the agent at most once (DEFERRED remembers it); if that run
fails, the hourly job retries, so a broken capture can't cost an LLM run every 2 min.

    capture-fast.py            normal run
    capture-fast.py --dry-run  classify and print, change nothing
    capture-fast.py --answer <task_id>   for the drain: have a `via-page` message answered
"""
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import private_settings  # noqa: E402
import taskstore  # noqa: E402
from taskstore import TODOIST, http  # noqa: E402

TZ = ZoneInfo(private_settings.need("timezone"))
EMPLOYER = private_settings.need("employer").lower()  # its captures go to Work under this label
DECISIONS = "https://openrouter.ai/api/alpha/decisions"
JEV = "typesafe/jev-1.13"
LOG = "/home/hermes/vault/_hermes/logs/capture-drain.md"
DEFERRED = "/home/hermes/.hermes/cron/capture-fast-deferred.json"
CAPTURE_DUE = "/home/hermes/.hermes/bin/capture-due"
ANSWER = "/home/hermes/.hermes/scripts/answer-question.py"
DASHBOARD = "/home/hermes/.hermes/scripts/dashboard-build.py"
QUESTION = re.compile(r"^\s*(question\b|\?)", re.I)
OFFICE = re.compile(rf"^\s*(?:{re.escape(EMPLOYER)}|work)\b[\s:,.-]*", re.I)
MARKED = re.compile(rf"^\s*(\?|{re.escape(EMPLOYER)}\b|(question|work)\s*:)", re.I)  # on the phone's page "question" or "work" without the colon is just a word

AREAS = {area: (area.capitalize(), pid) for pid, area in taskstore.areas().items()}  # area -> (its name, Todoist project id)

QUESTIONS = {
    "kind": {
        "type": "choice",
        "instructions": "What is this spoken capture asking for?",
        "criteria": {
            "reminder": "A new thing to do, with a time to be reminded",
            "change": "Change, move or cancel an existing task or reminder",
            "other": "An idea, note, question, test message or anything else",
        },
    },
    "area": {
        "type": "choice",
        "instructions": "Which life area does this spoken capture belong to?",
        "criteria": {
            "work": "Job, coding, side projects, AI tools, team tools",
            "home": "The house: chores, laundry, repairs, yard, appliances, contractors",
            "personal": "Own health, doctor, hobbies, writing, self-improvement",
            "family": "Spouse, kids, pets, family events and errands for them",
            "financial": "Money: bills, budget, credit cards, banking, taxes, insurance",
        },
    },
    "context": {
        "type": "choice",
        "instructions": "Where or how will this be done?",
        "criteria": {
            "home": "Physically at the house",
            "errands": "Out and about, at a store or office",
            "phone": "A phone call",
            "computer": "At a computer: email, coding, forms, research",
            "driving": "In the car",
            "online": "Online, from any device",
        },
    },
    "timed": {
        "type": "noul",
        "instructions": "Does the capture ask for a reminder at a specific time or after a specific delay?",
        "criteria": {
            "true": "Names a clock time, a day, or a delay like 'in 1 hour'",
            "false": "No time is given",
        },
    },
}

# two more, asked only of a message from the phone's page: there a question needs no word in front
ASKS = {
    "asks": {
        "type": "noul",
        "instructions": "Does this message ask to be told something, rather than for something to be done or remembered?",
        "criteria": {
            "true": "A question that wants an answer back",
            "false": "A thing to do, buy, fix or remember, or a request to be reminded, even if worded as a question",
        },
    },
    # an answered message is closed, so one that also holds a task must not be taken: the drain asks about it
    "todo": {
        "type": "noul",
        "instructions": "Does this message say that something is needed, or has to be done, bought, fixed or remembered?",
        "criteria": {
            "true": "It names a need, a problem or a thing to do, with or without a question beside it",
            "false": "It only asks for information",
        },
    },
}

NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
           "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20,
           "thirty": 30, "forty-five": 45, "forty five": 45}
NUM = r"(\d+|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + r")"
OFFSET = re.compile(rf"\bin {NUM} (minutes?|mins?|hours?|hrs?)\b(?! and)", re.I)
CLOCK = re.compile(r"\b(?:(today|tonight|tomorrow) )?at (\d{1,2})(?::(\d{2}))? ?([ap])\.?m\.?"
                   r"(?: (today|tonight|tomorrow))?", re.I)
PREFIX = re.compile(r"^(?:please |hey )?(?:remind me|add a reminder|set a reminder)(?: to)?\s+", re.I)


def parse_time(text, now):
    """Return (kind, value, phrase): ("offset", minutes, phrase) or
    ("clock", "today at 17:00", phrase); None when unreadable or ambiguous."""
    offs, clocks = list(OFFSET.finditer(text)), list(CLOCK.finditer(text))
    if len(offs) + len(clocks) != 1:
        return None
    if offs:
        m = offs[0]
        n = int(m[1]) if m[1].isdigit() else NUMBERS[m[1].lower()]
        return "offset", n * (60 if m[2].lower().startswith("h") else 1), m[0]
    m = clocks[0]
    hour, minute = int(m[2]) % 12 + (12 if m[4].lower() == "p" else 0), int(m[3] or 0)
    if hour > 23 or minute > 59:
        return None
    day = (m[1] or m[5] or "").lower()
    if day == "tomorrow":
        return "clock", f"tomorrow at {hour:02d}:{minute:02d}", m[0]
    if now.replace(hour=hour, minute=minute) <= now:
        return None  # already passed today: today or tomorrow? let the agent decide
    return "clock", f"today at {hour:02d}:{minute:02d}", m[0]


def clean_title(text, phrase):
    t = re.sub(r"\s+", " ", text.replace(phrase, " ")).strip(" ,.")
    t = PREFIX.sub("", t).strip(" ,.")
    return t[:1].upper() + t[1:]


def env(name):
    for line in open("/home/hermes/.hermes/.env"):
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"')
    raise KeyError(name)


def jev(key, text, page=False):
    questions = {**QUESTIONS, **ASKS} if page else QUESTIONS
    req = urllib.request.Request(DECISIONS, data=json.dumps({"model": JEV, "state": text, "questions": questions}).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        a = json.load(r)["answers"]
    return {
        "kind": (a["kind"]["choice"], a["kind"].get("confidence", 0)),
        "area": (a["area"]["choice"], a["area"].get("confidence", 0)),
        "context": (a["context"]["choice"], a["context"].get("confidence", 0)),
        "timed": a["timed"]["noul"],
        "asks": a["asks"]["noul"] if page else 0,
        "todo": a["todo"]["noul"] if page else 0,
    }


def decide(j, parsed):
    """'file' when the fast path can own it; 'agent' when it has a time the
    agent must handle now; 'later' for the hourly job."""
    if parsed and j["kind"][0] == "reminder" and j["kind"][1] >= 0.8 \
            and j["timed"] >= 0.8 and j["area"][1] >= 0.7:
        return "file"
    if parsed or j["timed"] >= 0.5 or j["kind"][0] == "change":
        return "agent"
    return "later"


def file_reminder(token, task, j, parsed, now):
    kind, value, phrase = parsed
    title = clean_title(task["content"], phrase)
    if len(title) < 3:
        raise ValueError(f"title came out empty: {title!r}")
    due_string = value
    if kind == "offset":
        r = subprocess.run([CAPTURE_DUE, task["id"], str(value)], capture_output=True, text=True)
        due_string = r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else f"in {value} minutes"
    area_name, project_id = AREAS[j["area"][0]]
    labels = [l for l in task["labels"] if l != "capture"]
    ctx = j["context"][0] if j["context"][1] >= 0.5 else None
    if ctx and ctx not in labels:
        labels.append(ctx)
    # Provenance (rulebook → "Provenance labels"): keep the source, default voice; mark who filed it.
    if not any(l.startswith("via-") for l in labels):
        labels.append("via-voice")
    labels.append("filed-jev")

    # Everything but the label first, so a failure leaves `capture` on for a retry.
    tid = task["id"]
    if task["project_id"] != project_id:
        http(f"{TODOIST}/tasks/{tid}/move", token, {"project_id": project_id})
    updated = http(f"{TODOIST}/tasks/{tid}", token, {
        "content": title, "priority": 2, "due_string": due_string, "labels": labels + ["capture"]})
    due = updated.get("due") or {}
    if "T" not in (due.get("date") or ""):
        raise ValueError(f"Todoist returned no due time for {due_string!r}: {due}")
    cmd = str(uuid.uuid4())
    res = http(f"{TODOIST}/sync", token, form=urllib.parse.urlencode({"commands": json.dumps([{
        "type": "reminder_add", "uuid": cmd, "temp_id": str(uuid.uuid4()),
        "args": {"item_id": tid, "type": "absolute",
                 "due": {"date": due["date"], "timezone": TZ.key}}}])}).encode())
    if res["sync_status"].get(cmd) != "ok":
        raise ValueError(f"reminder_add failed: {res['sync_status'].get(cmd)}")

    at = due["date"][11:16]
    when = "today" if due["date"][:10] == now.strftime("%Y-%m-%d") else due["date"][:10]
    ctx_txt = f" @{ctx}" if ctx else ""
    with open(LOG, "a") as f:
        f.write(f'- {now:%Y-%m-%d %H:%M} — "{task["content"]}" → Todoist {area_name}{ctx_txt} p3 '
                f'(due {when} {at}, reminder set) [fast]\n')
    http(f"{TODOIST}/tasks/{tid}", token, {"labels": labels})
    return f"filed: {title} → {area_name}{ctx_txt}, due {when} {at}"


def start_question(token, task):
    """Hand a question to answer-question.py. Swapping `capture` for `question` keeps the drain off it."""
    labels = [l for l in task.get("labels", []) if l != "capture"]
    if not any(l.startswith("via-") for l in labels):
        labels.append("via-voice")
    http(f"{TODOIST}/tasks/{task['id']}", token, {"labels": labels + ["question", "filed-hermes"]})
    subprocess.Popen(["/home/hermes/.hermes/hermes-agent/venv/bin/python", ANSWER, task["id"]],
                     stdout=subprocess.DEVNULL, stderr=open("/home/hermes/.hermes/logs/answer-question.log", "a"),
                     start_new_session=True)


def is_question(j, parsed):
    """A message from the phone's page that wants an answer. With a time in it, it is left to be a reminder."""
    return j["asks"] >= 0.8 and j["todo"] < 0.5 and not parsed and j["timed"] < 0.5


def answer(tid):
    """What the drain calls for a question it came by. Only for the phone's page: from anywhere else the word decides.
    Only one still waiting: another run may have filed it since the drain read its list, and answering closes it."""
    token = taskstore.key()
    task = http(f"{TODOIST}/tasks/{tid}", token)
    labels = task.get("labels", [])
    if "via-page" not in labels or "capture" not in labels or "question" in labels or task.get("checked"):
        sys.exit("not answered: that isn't a message from the phone's page that waits for an answer")
    start_question(token, task)
    print("being answered")


def file_office(token, task, now):
    """"EMPLOYER …" is a work-laptop task: always Todoist (bypasses backlog-first), Work project, the employer's label."""
    title = OFFICE.sub("", task["content"]).strip()
    if len(title) < 3:
        raise ValueError(f"nothing after the {EMPLOYER.upper()} prefix: {task['content']!r}")
    title = title[:1].upper() + title[1:]
    labels = [l for l in task["labels"] if l != "capture"]
    if not any(l.startswith("via-") for l in labels):
        labels.append("via-voice")
    labels += [l for l in (EMPLOYER, "computer", "m.30", "filed-hermes") if l not in labels]
    tid = task["id"]
    if task["project_id"] != AREAS["work"][1]:
        http(f"{TODOIST}/tasks/{tid}/move", token, {"project_id": AREAS["work"][1]})
    http(f"{TODOIST}/tasks/{tid}", token, {"content": title, "priority": 2, "labels": labels})
    with open(LOG, "a") as f:
        f.write(f'- {now:%Y-%m-%d %H:%M} — "{task["content"]}" → Todoist Work @{EMPLOYER} p3 [fast]\n')
    return f"filed: {title} → Work @{EMPLOYER}"


def main():
    if "--answer" in sys.argv:
        return answer(sys.argv[sys.argv.index("--answer") + 1])
    dry = "--dry-run" in sys.argv
    private_settings.require("dashboard_url", "home_assistant_url")  # for what it starts: an answer, the dashboard, a push
    now = datetime.now(TZ)
    token, key = taskstore.key(), env("OPENROUTER_API_KEY")
    try:
        tasks = http(f"{TODOIST}/tasks/filter?query=%40capture", token)["results"]
    except Exception as e:
        # Stay silent: the hourly capture-drain gate wakes the agent on the same
        # failure, so waking here would only repeat it every 2 minutes.
        print(f"capture-fast could not query Todoist: {e}", file=sys.stderr)
        print('{"wakeAgent": false}')
        return
    try:
        deferred = set(json.load(open(DEFERRED)))
    except (OSError, ValueError):
        deferred = set()

    urgent, leftover, done, still_deferred = [], [], [], set()
    for task in tasks:
        tid, text = task["id"], task["content"]
        if tid in deferred:
            still_deferred.add(tid)
            continue
        ordinary = "via-page" in task["labels"] and not MARKED.match(text)  # its first word decides nothing until Jev has looked
        if QUESTION.match(text) and not ordinary and not dry:
            try:
                start_question(token, task)
            except Exception as e:
                print(f"capture-fast could not start a question: {e}", file=sys.stderr)
            continue
        if OFFICE.match(text) and not ordinary and not dry:
            try:
                done.append(file_office(token, task, now))
            except Exception as e:
                urgent.append(f'"{text}" (fast path failed: {e})')
                still_deferred.add(tid)
            continue
        try:
            parsed = parse_time(text, now)
            j = jev(key, text, "via-page" in task["labels"])
            verdict = "ask" if is_question(j, parsed) else "office" if ordinary and OFFICE.match(text) else decide(j, parsed)
            if dry:
                print(f"{verdict:<5} {j['kind'][0]}({j['kind'][1]:.2f}) {j['area'][0]}({j['area'][1]:.2f}) "
                      f"@{j['context'][0]} timed={j['timed']:.2f} asks={j['asks']:.2f} todo={j['todo']:.2f} parsed={parsed and parsed[1]!r}  {text}")
                continue
            if verdict == "ask":
                start_question(token, task)
            elif verdict == "office":
                done.append(file_office(token, task, now))
            elif verdict == "file":
                done.append(file_reminder(token, task, j, parsed, now))
            elif verdict == "agent":
                urgent.append(f'"{text}"')
                still_deferred.add(tid)  # wake once; if the agent fails, the hourly job retries
            else:
                leftover.append(f'"{text}"')
                still_deferred.add(tid)
        except Exception as e:
            urgent.append(f'"{text}" (fast path failed: {e})')
            still_deferred.add(tid)

    if dry:
        return
    with open(DEFERRED, "w") as f:
        json.dump(sorted(still_deferred), f)
    for line in done:
        print(line)
    if done:
        subprocess.Popen(["/home/hermes/.hermes/hermes-agent/venv/bin/python", DASHBOARD],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    if urgent:
        print("These timed captures need you now; the fast path could not file them:")
        for line in urgent:
            print(f"- {line}")
    if leftover:
        print("New captures for the drain (no time to file here):")
        for line in leftover:
            print(f"- {line}")
    if not urgent and not leftover:
        print('{"wakeAgent": false}')


if __name__ == "__main__":
    main()
