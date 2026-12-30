#!/usr/bin/env python3
""""What now?" — a task list for the time and device the owner has.

One list from two sources:
  - vault task lines in any note outside private/ — the line format and which notes
    count live in tasklines.py (global-inbox)
  - live Todoist tasks (all open ones; dated beyond the next 14 days rank last). One labelled
    `backlog` (in its area's Backlog section) is listed as a backlog item, id t<id>.

An item needs a context tag and a time tag to be suggested: inline on a vault
line (`— @computer · m.30 ·`), labels on a Todoist task (`computer`, `m.30`).
Untagged items are counted, not guessed — except pinned ones, those whose deadline
is tomorrow or earlier and those whose due date is today or past, which always appear (and, with no time
label, use no time budget). Captures and questions never appear; @waiting only
once its follow-up date is today or past.

Due = start-by; `deadline` is Todoist's deadline field. Rank: pinned →
deadline today or past → deadline tomorrow, start-by come or not → due today or past →
@waiting follow-up due → no deadline and due
within 2 days (appointments, recurring) → the rest by deadline → undated
`important` → other undated (a later date with no deadline counts as undated). Ties: deadline, then backlog last.
Priority ranks nothing: it will mirror this order. With --minutes the list is filled greedily in rank
order without exceeding it.

Steps: a task with open sub-tasks is not listed; its first open sub-task is, as
"… (step N of M · parent)", inheriting whatever of context, time, labels, due,
deadline and pin it lacks.

A query (--topic, --project, --area, --context, --due-by) narrows to matching items and, unless
--minutes or --device is also given, lists every one of them — @waiting and untagged
included — instead of filling a time budget. Topic = a vault #tag or a Todoist label;
project = a note name or its todoist-label (Todoist tasks match by that label).
--context is a filter (only @C items), not a device. --json adds `facets`: the areas,
projects, topics and contexts among open items passing every *other* filter.

    what-now.py [--minutes N] [--device laptop|phone|out] [--topic T] [--project P]
                [--area A] [--context C] [--due-by YYYY-MM-DD] [--json]
    what-now.py done ID [ID ...] [--dry-run]
    what-now.py --looked [...]   also records that the owner has looked at the queue (no Digest tomorrow);
                                 the Tasks panel's buttons and `/now` send it
    what-now.py board [--area A] [--project P] [--topic T] [--context C]

`board`: JSON for the dashboard Board page: backlog / todo / doing (`doing` label) /
waiting / done (last 7 days), with `today` and `notes` ({label: is its note active or warm}). Open items carry `description`, `fields` (its `Name: value`
lines), `folder` (the project note's vault folder) and `recurring`, for `task-session`;
`n` is the rank order across columns.
A step has `above`, the ids of the tasks it is a step of, and `above_private`: does one of them name a private note?
`under` is the project the task is in (a label or null), `asleep` until when it is snoozed (ms, or null). Moves between columns are `todoist-ops.py move`.

`done`: a Todoist id (t…) closes the task — the 06:00 task-completion-sweep
logs it, so nothing is logged here. A vault id (b…) ticks the line
(`- [x] <line> ✅ YYYY-MM-DD`) and adds `- YYYY-MM-DD — <item> (done)` to
the note's `## Activity log`, in one surgical write. Vault ids are a hash of
note path + item title, so edits elsewhere in the note (or adding tags) keep
them stable. Never reads private/.
"""
import importlib.util
import json
import os
import re
import sys
import urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tasklines as tl  # noqa: E402
import private_settings  # noqa: E402
import taskstore  # noqa: E402
from taskstore import LINK, TODOIST, env, http, key, pages  # noqa: E402,F401  (borrowers use them as wn.…)

PRIVATE = re.compile(r"(?i)\bprivate(?:/|%2f)")  # a private note, named or linked
TZ = ZoneInfo(private_settings.need("timezone"))
AREAS, BACKLOG_SECTIONS = taskstore.areas(), taskstore.backlog_sections()
EMPLOYER = private_settings.need("employer").lower()
LAST = private_settings.need("last_labels")  # labels that name a project only when no other does
VAULT = os.environ.get("WHAT_NOW_VAULT", "/home/hermes/vault")  # override only to test on a copy
CONTEXTS, MINUTES = tl.CONTEXTS, tl.MINUTES
DEVICES = {"laptop": {"computer", "online"}, "phone": {"phone", "online"}, "out": {"errands", "phone"}}
LOG_HEADING = "## Activity log"
SOON_DAYS = 2  # a dated task with no deadline this close ranks ahead of deadlines still to come
LOOKED = os.environ.get("LOOKED_FILE", "/home/hermes/.hermes/state/orchestrator-looked")
RANK_STATE = os.environ.get("RANK_STATE", "/home/hermes/.hermes/state/rank.json")  # written by todoist-ops.py
HIDDEN_LABELS = {"pin", "important"}  # rank flags, not topics
SNOOZE_STATE = os.path.join(os.path.dirname(RANK_STATE), "snooze.json")  # {task id: until, ms}, written by todoist-ops.py
# Labels that say where a task came from or what state it is in: never the project it is under (NOT_TOPIC in task-session, and three more).
NOT_UNDER = re.compile(r"(agent|via|filed)(-.*)?|gmail|calendar|capture|question|health|needs-triage|backlog|moved-to-backlog|dropped|doing|waiting|pin|important|review|ask|" + re.escape(EMPLOYER), re.I)
STEPS_HINT = 5  # more sub-tasks than this and it is probably a project


def is_request(t):
    """A family request the owner hasn't acted on. Its words stay out of the vault and no session runs it."""
    return {"via-family", "needs-triage"} <= set(t.get("labels", []))


def open_tasks(token):
    out, cursor = [], None
    while True:
        q = {"limit": 200, **({"cursor": cursor} if cursor else {})}
        r = http(f"{TODOIST}/tasks?{urllib.parse.urlencode(q)}", token)
        out += r["results"]
        cursor = r.get("next_cursor")
        if not cursor:
            return out


def pins():
    """{task id: pin_until} from the rank state; no file means nothing has been pinned by the op."""
    try:
        with open(RANK_STATE, encoding="utf-8") as f:
            return {tid: e.get("pin_until") for tid, e in json.load(f).items()}
    except FileNotFoundError:
        return {}


def snoozes():
    """{task id: until, ms} of the tasks put off. A file that doesn't read counts as empty, a time that is none as not there: the board
    must not stop on it, and the next snooze writes the file anew."""
    try:
        with open(SNOOZE_STATE, encoding="utf-8") as f:
            saved = json.load(f)
    except (FileNotFoundError, ValueError):
        return {}
    if not isinstance(saved, dict):
        return {}
    return {k: v for k, v in saved.items() if type(v) in (int, float) and 0 < v < 1e14}  # no NaN, no Infinity, no year 5000


def as_keys(asleep):
    """The list of what is put off as a Mac names things: t<task id>, or e:<mail id> as it stands."""
    now_ms = datetime.now(TZ).timestamp() * 1000
    return {k if ":" in k else "t" + k: v for k, v in asleep.items() if v > now_ms}


def under(labels, notes):
    """Which project a task is in, said here once: a label, or None. A project note's label wins, an active or warm one's first
    (`notes`: {label: is it}); else the first other label by name that says what it is about, the `last_labels` ones last."""
    own = sorted((l for l in labels if l in notes), key=lambda l: (not notes[l], l.lower()))
    other = [l for l in labels if l not in CONTEXTS and l not in MINUTES and not NOT_UNDER.fullmatch(l)]
    return own[0] if own else min(other, key=lambda l: (l in LAST, l.lower()), default=None)


def completed_steps(parent, token):
    """How many of a task's sub-tasks are ticked. The API looks back 3 months at most."""
    now = datetime.now(ZoneInfo("UTC"))
    q = {"since": (now - timedelta(days=89)).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "until": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "parent_id": parent, "limit": 200}
    return len(http(f"{TODOIST}/tasks/completed/by_completion_date?{urllib.parse.urlencode(q)}", token)["items"])


def next_steps(tasks, token, pinned):
    """Swap every task that has open sub-tasks for its first open one (Todoist order, to any depth).
    The step keeps its own context, time, due and deadline and inherits the ones it lacks."""
    ids = {t["id"] for t in tasks}
    children = {}
    for t in tasks:
        if t.get("parent_id") in ids:
            children.setdefault(t["parent_id"], []).append(t)
    out = []
    for t in tasks:
        if t.get("parent_id") in ids:
            continue
        while t["id"] in children:
            subs = sorted(children[t["id"]], key=lambda c: c["child_order"])
            done = completed_steps(t["id"], token)
            step, total = subs[0], done + len(subs)
            labels, own = t.get("labels", []), step.get("labels", [])
            contexts = set(CONTEXTS) | {"waiting"}
            extra = [l for l in labels if l not in own
                     and not (l in contexts and contexts & set(own))
                     and not (l in MINUTES and set(MINUTES) & set(own))]
            where = f"step {done + 1} of {total} · {t['content']}"
            hint = " → Project?" if total > STEPS_HINT else ""
            step = {**step, "labels": own + extra, "due": step.get("due") or t.get("due"),
                    "deadline": step.get("deadline") or t.get("deadline"),
                    "content": f"{step['content']} ({where}){hint}", "is_step": True, "above": [*t.get("above", []), t]}
            if t["id"] in pinned:
                pinned.add(step["id"])
            t = step
        out.append(t)
    return out


def field_lines(description):
    """{lower-cased name: value} of the `Name: value` lines in a task description; the last one wins."""
    return {name.lower(): value for name, value in
            re.findall(r"(?m)^([A-Z][A-Za-z ]{0,30}): (.+?)\s*$", description)}


def todoist_items(token, detail=False):
    """A `backlog`-labelled task reads like a vault backlog line: source "backlog", and its
    project note found by the note's todoist-label among the task's labels."""
    items, projects, folders, notes = [], None, None, None
    asleep, now_ms = snoozes() if detail else {}, datetime.now(TZ).timestamp() * 1000
    today = datetime.now(TZ).date().isoformat()
    until = pins()
    tasks = [t for t in open_tasks(token) if not {"capture", "question"} & set(t.get("labels", []))]
    # a `pin` label added by hand has no pin_until and stays until removed
    pinned = {t["id"] for t in tasks if "pin" in t.get("labels", []) and (until.get(t["id"]) or today) >= today}
    for t in next_steps(tasks, token, pinned):
        labels = t.get("labels", [])
        ctx = "waiting" if "waiting" in labels else next((l for l in labels if l in CONTEXTS), None)
        mins = next((MINUTES[l] for l in labels if l in MINUTES), None)
        due = t.get("due") or {}
        item = {
            "id": "t" + t["id"], "source": "todoist", "title": t["content"],
            "context": ctx, "minutes": mins, "priority": 5 - t["priority"],
            "due": (due.get("date") or "")[:10] or None, "target": None,
            "deadline": (t.get("deadline") or {}).get("date"),
            "pinned": t["id"] in pinned, "important": "important" in labels, "step": bool(t.get("is_step")),
            "status": "active", "area": AREAS.get(t.get("project_id"), "inbox"), "note": None,
            "project": None, "topics": [l for l in labels if l not in CONTEXTS and l not in MINUTES
                                        and l not in HIDDEN_LABELS and not l.startswith("via-")],
        }
        if is_request(t):
            item["request"] = field_lines(t.get("description") or "").get("from") or "family"
        if detail:  # the board only: description, its lines, the project note's folder
            folders = project_folders() if folders is None else folders
            description = t.get("description") or ""
            item.update(description=description, fields=field_lines(description), labels=labels,  # as Todoist has them
                        recurring=bool(due.get("is_recurring")),
                        folder=next((folders[l] for l in labels if l in folders), None))
            notes = note_labels() if notes is None else notes
            until_ms = asleep.get(t["id"], 0)
            item.update(under=under(labels, notes), asleep=until_ms if until_ms > now_ms else None)
            above = t.get("above", [])
            if above:
                item.update(above=["t" + a["id"] for a in above],
                            above_private=any(PRIVATE.search(f"{a['content']}\n{a.get('description') or ''}") for a in above))
        if "backlog" in labels:
            projects = project_notes() if projects is None else projects
            label = next((l for l in labels if l in projects), None)
            if detail and item["recurring"]:
                item["repeats_on"] = item["due"]  # not shown, as no backlog task has a date; Done still closes it for this one only
            item.update(source="backlog", due=None, note=projects.get(label), project=label,
                        topics=[l for l in item["topics"] if l != label and l != "backlog"])
        items.append(item)
    return items


def day_after(today):
    return (datetime.fromisoformat(today) + timedelta(days=1)).date().isoformat()


def rank(it, today):
    """Sort key, as decided for the ranking."""
    due, deadline = it["due"], it.get("deadline")
    soon = (datetime.fromisoformat(today) + timedelta(days=SOON_DAYS)).date().isoformat()
    if it.get("pinned"):
        slot = 1
    elif deadline and deadline <= day_after(today):
        slot = 2  # sorted by deadline, so today's and missed ones come before tomorrow's
    elif due and due <= today:
        slot = 4 if it["context"] == "waiting" else 3  # 4 = a follow-up that is due
    elif due and due <= soon and not deadline:
        slot = 5
    elif deadline:
        slot = 6
    else:  # undated, or dated later with no deadline: that date is no deadline, so it orders nothing
        slot, due = 7 if it.get("important") else 8, None
    return (slot, deadline or due or "9999", it["source"] == "backlog")


def matches(it, q):
    """Does an item pass every query filter given? `q["labels"]` is --project's Todoist labels."""
    if q.get("topic") and q["topic"].lower() not in (t.lower() for t in it["topics"]):
        return False
    if q.get("area") and it["area"] != q["area"]:
        return False
    if q.get("context") and it["context"] != q["context"]:
        return False
    if q.get("due_by") and not (it["due"] and it["due"] <= q["due_by"]):
        return False
    if q.get("project"):
        if it["source"] == "todoist":
            return bool(q["labels"] & set(it["topics"]))
        return q["project"] in ((it["note"] or "").lower(), (it["project"] or "").lower())
    return True


def facets(items, projects, q=None):
    """Dropdown options for the dashboard. Each kind's options come from the items passing every
    *other* filter in `q`, so a pick narrows the other dropdowns but not its own.
    `projects` = {todoist-label or note name: note name} for active/warm project notes."""
    q = q or {}

    def sub(*drop):
        return [i for i in items if matches(i, {k: v for k, v in q.items() if k not in drop})]

    labels = {i["project"] for i in items if i["project"]} | set(projects)  # over all: never leaks into Topic
    topics = {t for i in sub("topic") for t in i["topics"]  # letter-first only: the server drops anything else
              if t[:1].isascii() and t[:1].isalpha() and not t.startswith(("via-", "filed-"))
              and t not in ("needs-triage", "doing") and t not in labels}
    p_items = sub("project", "labels")
    used = {v for v, name in projects.items()
            if any(i["note"] == name or v in i["topics"] for i in p_items)}
    a_items, c_items = sub("area"), sub("context")
    return {
        "areas": [a for a in tl.AREA_NAMES if any(i["area"] == a for i in a_items)],
        "projects": sorted(({"value": v, "label": projects[v]} for v in used), key=lambda p: p["label"].lower()),
        "topics": sorted({t.lower(): t for t in topics}.values(), key=str.lower),
        "contexts": [c for c in CONTEXTS if c != "waiting" and any(i["context"] == c for i in c_items)],
    }


def project_query(label, items):
    """The `q` for --project <label>: Todoist tasks join a project by its note's todoist-label."""
    label = label.lower()
    return {"project": label, "labels": {label} | {i["project"] for i in items if i["project"]
                                                   and label in (i["note"].lower(), i["project"].lower())}}


def live_projects():
    """(todoist-label or note name, note path in the vault) of each active or warm project."""
    return [(fm.get("todoist-label") or os.path.basename(rel)[:-3], rel)
            for _, rel, fm, _ in tl.notes(VAULT)
            if fm.get("type") == "project" and fm.get("status") in ("active", "warm")]


def note_labels(areas=None):
    """{label: is its note active or warm} of every project note, and into `areas` {label: its area}. Read here: `tl.notes` leaves out those with no list, done or someday."""
    out = {}
    for root, dirs, files in os.walk(VAULT):
        dirs[:] = [d for d in dirs if d not in tl.SKIP_DIRS and not d.startswith(".")]
        for name in files:
            if not name.endswith(".md"):
                continue
            with open(os.path.join(root, name), encoding="utf-8") as f:
                fm = tl.frontmatter(f.read())
            if fm.get("type") == "project":
                label = fm.get("todoist-label") or name[:-3]
                out[label] = out.get(label, False) or fm.get("status") in ("active", "warm")
                if areas is not None and fm.get("area"):
                    areas[label] = str(fm["area"])
    return out


def project_notes():
    return {label: os.path.basename(rel)[:-3] for label, rel in live_projects()}


def project_folders():
    return {label: os.path.dirname(rel) for label, rel in live_projects()}


def pick(items, minutes, device, q=None):
    today = datetime.now(TZ).date().isoformat()
    if q:
        items = [i for i in items if matches(i, q)]
        if not (minutes or device):  # a query lists everything that matches
            return sorted(items, key=lambda i: rank(i, today)), 0
    # Pinned and due items (deadline tomorrow or earlier, start-by today or past) show even without a context or time label.
    def due_now(i):
        deadline = i.get("deadline")
        due = bool((i["due"] and i["due"] <= today) or (deadline and deadline <= day_after(today)))
        if i["context"] == "waiting":  # only its follow-up date lets it through
            return bool(i["due"] and i["due"] <= today)
        return bool(due or i.get("pinned"))
    def listed(i):
        return due_now(i) or bool(i["context"] != "waiting" and i["context"] and i["minutes"])
    ok = [i for i in items if listed(i)
          and (not device or i["context"] in (None, "waiting") or i["context"] in DEVICES[device])]
    untagged = len([i for i in items if not (i["context"] and i["minutes"]) and not due_now(i)])
    ok.sort(key=lambda i: rank(i, today))
    if minutes:
        chosen, left = [], minutes
        for i in ok:
            if not i["minutes"]:  # untimed but due: always listed, consumes no time
                chosen.append(i)
            elif i["minutes"] <= left:
                chosen.append(i)
                left -= i["minutes"]
        ok = chosen
    return ok, untagged


DONE_DAYS = 7


def done_recently(token):
    """Board's Done column: Todoist completions + ticked vault lines from the last 7 days."""
    now = datetime.now(TZ)
    since = now - timedelta(days=DONE_DAYS)
    q = {"since": since.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "until": now.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 200}
    out, cursor = [], None
    while True:
        r = http(f"{TODOIST}/tasks/completed/by_completion_date?" +
                 urllib.parse.urlencode({**q, **({"cursor": cursor} if cursor else {})}), token)
        for t in r["items"]:
            labels = t.get("labels", [])
            if {"capture", "question", "moved-to-backlog"} & set(labels):
                continue
            out.append({"id": "t" + t["id"], "source": "todoist", "title": t["content"],
                        "context": next((l for l in labels if l in CONTEXTS), None), "minutes": None,
                        "priority": 5 - t["priority"], "due": None, "note": None, "project": None,
                        "area": AREAS.get(t.get("project_id"), "inbox"), "topics": labels,
                        "done": t["completed_at"]})
        cursor = r.get("next_cursor")
        if not cursor:
            break
    for path, title, day in tl.done_items(VAULT):
        if day >= since.date().isoformat():
            rel = os.path.relpath(path, VAULT)
            out.append({"id": "", "source": "backlog", "title": title, "context": None, "minutes": None,
                        "priority": 4, "due": None, "note": os.path.basename(rel)[:-3], "project": None,
                        "area": tl.area_of(rel, {}), "topics": [], "done": day})
    return out


def column(it):
    if it["source"] == "todoist" and "doing" in it["topics"]:
        return "doing"
    if it["context"] == "waiting":
        return "waiting"
    return "todo" if it["source"] == "todoist" else "backlog"


def open_columns(items, q):
    today = datetime.now(TZ).date().isoformat()
    cols = {c: [] for c in ("backlog", "todo", "doing", "waiting")}
    for n, it in enumerate(sorted((i for i in items if matches(i, q)), key=lambda i: rank(i, today))):
        cols[column(it)].append({**it, "n": n})  # n: rank order across columns, for the Herdr panel
    return cols


def board(items, token, q):
    cols = open_columns(items, q)
    cols["done"] = sorted((i for i in done_recently(token) if matches(i, q)), key=lambda i: i["done"], reverse=True)
    return cols


def show(items, untagged, minutes, device):
    total = sum(i["minutes"] or 0 for i in items)
    head = " · ".join(filter(None, [f"{minutes}m" if minutes else None, device]))
    print(f"{head + ' — ' if head else ''}{len(items)} item(s), {total} min"
          + (f"  ({untagged} untagged not considered)" if untagged else ""))
    for n, i in enumerate(items, 1):
        where = i["note"] or f"Todoist/{i['area']}"
        due = (f" · due {i['due']}" if i["due"] else "") + (f" · deadline {i['deadline']}" if i.get("deadline") else "")
        due += " · pinned" if i.get("pinned") else ""
        title = i["title"] if len(i["title"]) <= 90 or i.get("step") else i["title"][:87] + "…"
        print(f"{n:2}. [p{i['priority']} · {i['minutes'] or '?'}m · @{i['context'] or '?'}{due}] {title} — {where}  ({i['id']})")


def arg(argv, name):
    return argv[argv.index(name) + 1] if name in argv else None


def mark_looked():
    try:
        os.makedirs(os.path.dirname(LOOKED), exist_ok=True)
        with open(LOOKED, "w") as f:
            f.write(datetime.now(TZ).isoformat(timespec="seconds") + "\n")
    except OSError as e:  # never lose the list over this
        print(f"what-now: could not record the look ({e})", file=sys.stderr)


def load_beside(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(os.path.dirname(os.path.realpath(__file__)), f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    if "--looked" in argv:
        mark_looked()
        argv = [a for a in argv if a != "--looked"]
        if not argv:
            return 0
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    if argv[:1] == ["done"]:
        failed = 0
        for iid in argv[1:]:
            try:
                if not iid.startswith("t"):
                    print(f"what-now: {iid} is not a Todoist id (vault backlog lines moved to Todoist)")
                    failed = 1
                elif dry:
                    print(f"would close Todoist task {iid[1:]}")
                else:
                    http(f"{TODOIST}/tasks/{iid[1:]}/close", key(), {})
                    print(f"done: Todoist task {iid[1:]} closed")
            except Exception as e:
                print(f"what-now: {iid} failed ({e})")
                failed = 1
        return failed

    minutes = int(arg(argv, "--minutes")) if "--minutes" in argv else None
    device = arg(argv, "--device")
    if device and device not in DEVICES:
        print(f"what-now: --device must be one of {', '.join(DEVICES)}")
        return 2
    q = {k: arg(argv, f"--{k.replace('_', '-')}") for k in ("topic", "project", "area", "context", "due_by")}
    q = {k: v.lower() if k == "project" else v for k, v in q.items() if v}
    items = []
    if argv[:1] == ["board"]:  # JSON only; fails loudly: a board missing Todoist would look complete
        token = key()
        items += todoist_items(token, detail=True)
        if q.get("project"):
            q = {**q, **project_query(q["project"], items)}
        areas = {}
        out = {"columns": board(items, token, q), "facets": facets(items, project_notes(), q),
               "today": datetime.now(TZ).date().isoformat(), "notes": note_labels(areas), "areas": areas}  # for the phone's page
        out["put_off"] = as_keys(snoozes())  # tasks and mail, the one list of what is put off
        try:  # Hermes's questions, which the Mac makes cards of. Without the field nothing is said of them: an empty list closes their cards
            out["asks"] = load_beside("hermes-asks").open_list()
        except Exception as e:  # never lose the board over this
            print(f"what-now: the asks couldn't be read ({type(e).__name__})", file=sys.stderr)
        if q and "--all" in argv:  # the unfiltered open tasks as well, from the same reading (the Mac counts questions on them)
            out["all"] = open_columns(items, {})
        print(json.dumps(out))
        return 0
    if q.get("project"):
        q = {**q, **project_query(q["project"], items)}
    try:
        items += todoist_items(key())
    except Exception as e:  # say so: a list silently missing Todoist would look complete
        print(f"what-now: Todoist read failed ({e}); backlog only", file=sys.stderr)
    chosen, untagged = pick(items, minutes, device, q)
    if "--json" in argv:
        query = {k: (sorted(v) if isinstance(v, set) else v) for k, v in q.items()}
        print(json.dumps({"minutes": minutes, "device": device, "query": query, "untagged": untagged,
                          "facets": facets(items, project_notes(), q),
                          "items": [dict(i, n=n) for n, i in enumerate(chosen, 1)]}, indent=1))
    else:
        show(chosen, untagged, minutes, device)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
