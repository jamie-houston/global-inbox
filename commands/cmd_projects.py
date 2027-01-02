"""The project list: which session belongs to which project, and what the Overview tab draws of both. Moved out of bin/task-session as it was:
what stays there is reached through `ts.`, looked up at each use."""
import collections
import datetime
import fcntl
import json
import os
import re
import subprocess
import time

from adapters import own_tasks, person as typist
from core import buttons, cards as record_cards, guest, one_view, settings

ts = None  # set by task-session as it starts

CACHE_VERSION = 3


def project_notes():
    """Every `type: project` note: name, folder under the vault, label, status, area."""
    out = []
    for path in ts.in_tops(ts.project_tops(), "*.md"):
        text = ts.read(path)
        front = re.match(r"---\n(.*?)\n---", text, re.S)
        if not front or not re.search(r"(?m)^type:[ \t]*project[ \t]*$", front[1]):
            continue
        meta = {k: v.strip().strip("\"'") for k, v in re.findall(r"(?m)^([\w-]+):[ \t]*(.*)$", front[1])}
        folder = os.path.relpath(os.path.dirname(path), ts.VAULT)
        name = os.path.basename(path).removesuffix(".md")
        out.append({"name": name, "folder": folder, "label": meta.get("todoist-label") or None, "after_build": meta.get("after-build", ""), "repo": meta.get("repo", ""),
                    "status": meta.get("status", ""), "area": meta.get("area", ""), "path": path})
    alone = collections.Counter(p["folder"] for p in out)
    for p in out:
        # a folder stands for a project only if exactly one note lives in it
        p["only"] = alone[p["folder"]] == 1
        # and what is under it only if the folder is that project's own
        p["own"] = p["only"] and (os.path.basename(p["folder"]).lower() == p["name"].lower()
                                  or os.path.isdir(os.path.join(ts.VAULT, p["folder"], "stories")))
    return out


def by_folder(cwd, projects):
    """The project this folder is of: the one whose `repo:` names it or the nearest folder above it, else the one whose own it is."""
    named = [(p, *ts.named_code(p)) for p in projects if p["repo"] not in ("", "none")]
    named = [(len(path), p) for p, path, wrong in named if cwd and not wrong and inside(cwd, path)]
    if named:
        nearest = [p for n, p in named if n == max(named, key=lambda x: x[0])[0]]
        return nearest[0] if len(nearest) == 1 else None
    under = os.path.relpath(cwd, ts.VAULT) if cwd else ".."
    code = os.path.relpath(cwd, os.path.dirname(ts.REPOS)).split(os.sep) if cwd else []
    hits = []
    for p in projects:
        if not p["only"]:
            continue
        if under == p["folder"] or p["own"] and under.startswith(p["folder"] + os.sep):
            hits.append(p)
        # REPOS' parent/<group>/<folder name>, the project's code repo
        elif p["own"] and not p["repo"] and len(code) >= 2 and code[0] != ".." and code[1] == os.path.basename(p["folder"]):
            hits.append(p)
    return hits[0] if len(hits) == 1 else None


def in_project_by(t):
    """The labels that can put a task in a project: the one Hermes says it is under. An older Hermes says none: then its
    `project` field and the labels among its topics, as the board's --project filter joins them."""
    return (t["under"],) if "under" in t else (t.get("project"), *t.get("topics", []))


def task_project(t, projects):
    labels = in_project_by(t)
    return next((p for p in projects if p["label"] and p["label"] in labels), None)


def inside(path, folder):
    return path == folder or path.startswith(folder + os.sep)


REASONS = {"launch": "labelled at start", "folder": "from its folder", "put-in": "you put it there",
           "backfill": "labelled from the old rules"}


def labelled():
    """{session id: {project, role, started, from}}: who each session is, written once."""
    try:
        with open(os.path.join(ts.STATE, "sessions.json")) as f:
            saved = json.load(f)
        return saved if isinstance(saved, dict) and all(isinstance(r, dict) for r in saved.values()) else {}
    except (OSError, ValueError):
        return {}


def own_id():
    """The session this runs in. None inside Codex: a Claude session that started it passes its own id on. Devin gives its commands no id, so
    its own is found by the process above this one; a Claude session that started it passes its own on too, which isn't Devin's."""
    if os.environ.get("CODEX_THREAD_ID"):
        return None
    if typist.devin_marks():
        found = ts.app.mine()
        if found or typist.devin():
            return found
    return os.environ.get("CLAUDE_CODE_SESSION_ID")


def why_private(sid, at):
    """Why this session counts as private at that time, or None: `private_rules` says it, by the sessions written down here."""
    return ts.private_rules.why_private(sid, at, ts.STATE)


def put_record(sid, project="none", how="put-in"):
    """Put in…: the one writer of a session's project besides the SessionStart hook, same file and lock."""
    os.makedirs(ts.STATE, exist_ok=True)
    path = os.path.join(ts.STATE, "sessions.json")
    with open(os.path.join(ts.STATE, "sessions.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        saved = ts.private_rules.sessions_to_write(path)
        saved[sid] = {"role": "hand", "started": "", **saved.get(sid, {}), "project": project, "from": how}
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(saved, f, indent=1, sort_keys=True)
        os.replace(tmp, path)


def match(s, projects, tasks, linked, saved):
    """(kind, what it matched, why). Kinds: project, task, front desk, none, or a reason to leave it out.
    A session's project is its record and nothing else; no record, or `none`, is Not filed."""
    if s["private"] or inside(s["cwd"], os.path.join(ts.VAULT, "private")):
        return "private", None, ""
    if s["scheduled"]:
        return "scheduled", None, "scheduled run"
    if s["empty"]:
        return "empty", None, "nothing was said in it"
    if s["cwd"].startswith(("/private/tmp", "/private/var", "/tmp")) and not (
            inside(s["cwd"], ts.VAULT) or inside(s["cwd"], os.path.dirname(ts.REPOS))):
        return "temp", None, "test run in a temporary folder"
    rec = saved.get(s["sid"]) or {}
    why = REASONS.get(rec.get("from"), "labelled")
    if rec.get("role") in ("desk", "boss", "main"):
        return "front desk", None, why
    found = next((p for p in projects if p["label"] and p["label"] == rec.get("project")), None)
    if found:
        return "project", found, why
    tid = linked.get(s["sid"]) or s["task"]
    if tid:  # no project: a one-off task's own session, or one whose task is done
        t = tasks.get(tid)
        if t and t["open"]:
            return "task", t, "its own task, which has no project"
        return "finished", None, f"its one-off task “{t['title'][:60]}” is done" if t else "its task is closed and had no project"
    return "none", None, ""


def edited_projects(s, projects):
    """Projects whose files it edited: the project's note, or anything in a folder that is the project's own."""
    return [p for p in projects if any(
        e == os.path.relpath(p["path"], ts.VAULT) or p["own"] and inside(e, p["folder"]) for e in s["edited"])]


def load_cache():
    try:
        with open(os.path.join(ts.STATE, "projects-cache.json")) as f:
            cache = json.load(f)
        if cache.get("version") == CACHE_VERSION and cache.get("tops", ["areas"]) == ts.project_tops():  # what a session edited is kept by these
            if cache.get("tasks") and not own_tasks.may_keep(cache["tasks"]):
                cache["tasks"] = None
            return cache
    except (OSError, ValueError):
        pass
    return {"version": CACHE_VERSION, "sessions": {}, "tasks": None, **({"tops": ts.project_tops()} if settings.project_folders() else {})}


def save_cache(cache):
    os.makedirs(ts.STATE, exist_ok=True)
    path = os.path.join(ts.STATE, "projects-cache.json")
    tmp = f"{path}.{os.getpid()}.tmp"  # no lock is held: two runs at once must not share it
    with open(tmp, "w", opener=(lambda p, flags: os.open(p, flags, 0o600)) if ts.OWN else None) as f:
        json.dump(cache, f)
    os.replace(tmp, path)


def all_sessions(cache):
    """Facts for every saved transcript; only new or changed ones are read."""
    out, kept = [], {}
    for path in ts.app.histories():
        old = cache["sessions"].get(path)
        try:
            stamp = ts.app.stamp(path)
            facts = old if old and old["stamp"] == stamp else {**ts.app.read_session(path, ts.VAULT, ts.OWNER, old, ts.project_tops()), "stamp": stamp}
        except OSError:  # deleted while we were looking
            continue
        kept[path] = facts
        out.append(facts)
    cache["sessions"] = kept
    return out


def all_tasks(cache, old_ok=False, fresh=False):
    """(every task on the board by id, when it was read if Hermes could not be reached now). `old_ok`: never read at all is fine too.
    `fresh`: the last one read won't do."""
    try:
        data = ts.read_board()
        columns = data["columns"]
        cache["tasks"] = {"at": datetime.datetime.now().isoformat()[:16], "columns": columns, "asks": data.get("asks"), **({"own": True} if ts.OWN else {})}
        stale = None
    except (ts.Stop, subprocess.TimeoutExpired):
        if not cache["tasks"] and old_ok:
            return {}, "never"
        if fresh or not cache["tasks"]:
            raise
        columns, stale = ts.woken_here(cache["tasks"]["columns"]), cache["tasks"]["at"]
    return {t["id"]: {**t, "open": name != "done"} for name, items in columns.items() for t in items}, stale


def plain(line):
    """A vault line without its markdown."""
    line = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", line)
    return re.sub(r"[*`]", "", line).strip(" >-")


def project_history(p):
    """(dates it was worked on, the index's Next, the newest Activity log line)."""
    dates, nxt, logged = [], "", ""
    index = os.path.join(ts.VAULT, p["folder"], "stories", "README.md")
    if p["own"] and os.path.isfile(index):
        text = ts.read(index)
        touched = re.search(r"\*\*Last touched:\*\*\s*(\d{4}-\d{2}-\d{2})", text)
        dates += [touched[1]] if touched else []
        # it may wrap: up to a blank line or the next **field**
        found = re.search(r"(?ms)^>?[ \t]*\*\*Next:\*\*(.+?)(?=^>?[ \t]*$|^>?[ \t]*\*\*|\Z)", text)
        nxt = plain(" ".join(re.sub(r"(?m)^>", "", found[1]).split())) if found else ""
    section = re.search(r"(?ms)^## Activity log[ \t]*\n(.*?)(?=^## |\Z)", ts.read(p["path"]))
    entries = re.findall(r"(?m)^- (\d{4}-\d{2}-\d{2})(.*)$", section[1]) if section else []
    if entries:
        day, words = max(entries, key=lambda e: e[0])  # the first of the newest day
        dates.append(day)
        logged = plain(f"{day}{words}")
    return dates, nxt, logged


def hushed_sessions():
    """A test of a session id: may its title not be printed now? It may not if this run is by a session and the other one is private: turned,
    or written so in the record. Its own it may read, and one from before the record's lines as `hidden` says."""
    if not ts.HIDE:
        return lambda sid: False
    saved, written, mine = labelled(), ts.session_lines(), own_id()
    return lambda sid: sid != mine and bool((saved.get(sid) or {}).get("private") or sid in written and ts.hidden(written[sid]))


def project_list(old_ok=False, fresh=False):
    """Everything `projects` knows, the left-out sessions included, and the board's columns it was worked out from."""
    cache = load_cache()
    sessions = all_sessions(cache)
    ts.send_asks()  # before the board is read: what Hermes says of an answer is in the list that follows
    tasks, stale = all_tasks(cache, old_ok, fresh)
    save_cache(cache)
    if not stale:
        ts.take_lines(cache["tasks"]["columns"], cache["tasks"].get("asks"))
    projects, s, saved = project_notes(), ts.state(), labelled()
    linked = {m[1]: tid for tid, t in tasks.items()
              for value in ts.lines(t, "Continue") for m in [re.match(r"mac (\S+) ", value)] if m}
    opened = ts.app.open_now()

    def row(kind, name, area):
        return {"kind": kind, "name": name, "area": area, "last": "", "left_off": "", "tasks": 0, "questions": 0,
                "sessions": [], "helpers": 0}

    rows = {p["path"]: {**row("project", p["name"], p["area"]), "label": p["label"], "folder": p["folder"]}
            for p in projects if p["status"] not in ("done", "someday")}
    loners = {tid: [] for tid, t in tasks.items()  # worked on, and with no project note: its task id and its sessions
              if t["open"] and not task_project(t, projects) and (ts.mac_session(t) or tid in s["in_main"])}

    unmatched, left_out, hush = [], collections.defaultdict(list), hushed_sessions()
    for f in sorted(sessions, key=lambda f: f["last"], reverse=True):
        kind, what, why = match(f, projects, tasks, linked, saved)
        entry = {"id": f["sid"], "title": "a private session" if hush(f["sid"]) else f["title"], "cwd": f["cwd"], "last": f["last"], "why": why,
                 **opened.get(f["sid"], {"open": False, "elsewhere": None})}
        own = tasks.get(linked.get(f["sid"]))  # a task's own session: `continue` opens it, answers and all
        if own and own["open"] and (ts.mac_session(own) or [None])[0] == f["sid"]:
            entry["task"] = own["id"]
        if kind == "task":
            loners.setdefault(what["id"], [])
            if not f["helper"]:
                loners[what["id"]].append(entry)
        elif kind == "project":
            if what["path"] not in rows:
                left_out["hidden project"].append(entry)
                continue
            r = rows[what["path"]]
            r["last"] = max(r["last"], f["last"])  # helper runs count
            if f["helper"]:
                r["helpers"] += 1
                if entry["open"] or entry["elsewhere"]:  # a dispatched lane that is running is still a worker (the card panel shows it)
                    r.setdefault("live_helpers", []).append(entry)
            else:
                r["sessions"].append(entry)
        elif kind == "none" and not f["helper"]:
            unmatched.append({**entry, "edited": [p["name"] for p in edited_projects(f, projects)]})
        elif kind != "private":  # nothing about a private/ session leaves this function
            left_out["helper" if kind == "none" else kind].append(entry)

    found = [q for q in ts.open_questions() if ts.due(q)]
    for p in projects:
        r = rows.get(p["path"])
        if not r:
            continue
        mine = [t for t in tasks.values() if t["open"] and task_project(t, [p])]
        ids = {t["id"] for t in mine}
        r["tasks"] = len(mine)
        r["task_list"] = [{k: t.get(k) for k in ("id", "title", "minutes", "context")}
                          for t in sorted(mine, key=lambda t: t.get("n", 0))]
        asked = [q for q in found if q["task"] in ids or q["project"] == os.path.basename(p["folder"]) and p["own"]]
        r["questions"], r["question_list"] = len(asked), [{"task": q["task"], "text": q["text"]} for q in asked]
        dates, nxt, logged = project_history(p)
        r["last"] = max([r["last"], *dates])
        r["left_off"] = left_off(mine, r) or nxt or logged
    ts.LONERS.clear()
    ts.LONERS.update(loners)
    idle = collections.Counter(t.get("area") or "Inbox" for tid, t in tasks.items()
                               if t["open"] and tid not in loners and not task_project(t, projects))
    return {"rows": sorted(rows.values(), key=lambda r: r["last"], reverse=True), "idle_one_offs": dict(idle),
            "unmatched": unmatched, "tasks_as_of": stale, "left_out": dict(left_out),
            "columns": (cache["tasks"] or {}).get("columns") or {}}


def left_off(tasks, row):
    """The newest `Left off:` line: from the task of the row's latest session that has one."""
    order = [e["id"] for e in row["sessions"]]
    having = sorted((t for t in tasks if ts.lines(t, "Left off")),
                    key=lambda t: order.index(ts.mac_session(t)[0]) if ts.mac_session(t) and ts.mac_session(t)[0] in order
                    else len(order))
    return ts.lines(having[0], "Left off")[-1] if having else ""


def projects_json():
    data = project_list()
    del data["left_out"], data["columns"]
    for r in data["rows"]:
        r.pop("live_helpers", None)  # `cards` shows these; the Projects tab folds helpers
    return json.dumps(data)


ALL_DONE = "All its topics are done, and it is still open."


def tasks_all_done(projects, gis, tasks):
    """{task id} with a topic for it, every one of them done, and `gi` not on it. Not one of the open `tasks` that recurs: Done leaves it
    open for its next date, and a second press would close that one too."""
    states = {}
    for t in (t for p in projects for t in p["topics"]):
        if t["for"]:
            states.setdefault(t["for"], []).append(t["state"] == "done")
    return {tid for tid, done in states.items() if all(done)} - gis - {t["id"] for t in tasks if t.get("recurring")}


def cards(old_ok=False):
    """The card panel's one answer. Every group, count and allowed action is worked out here, never in the panel.
    `old_ok` (`topics`): with Hermes away, the last task list read will do; the number on Needs you never comes from one."""
    data = project_list(old_ok, fresh=not old_ok)  # one read of the board for both
    projects, gis = ts.glance()["projects"], ts.gi_has()
    cols = ts.in_progress(data["columns"], ("todo",), projects, gis)  # only from To do: that changes where a card stands, not whether it needs the user
    held = gis | ts.sessions_have()
    named = ts.topic_links()
    today = datetime.date.today().isoformat()
    open_ts = [t for name, items in cols.items() if name != "done" for t in items]
    over = tasks_all_done(projects, gis, open_ts)
    found = ts.open_questions()
    threads, in_main, up = ts.told_threads(), ts.state()["in_main"], ts.app.running_ids()
    silent, dropped = ts.lost(ts.messages()["messages"])  # its session ended without a word: the card needs the user again
    now_ms = time.time() * 1000  # a snoozed task doesn't need the user until its snooze ends (the Tasks panel sends them: `snoozes`)
    asleep = {k: until for k, until in ts.state().get("snoozed", {}).items() if until > now_ms}  # task ids, and a:<message>
    for t in open_ts:  # a task sleeps if this Mac or Hermes says so
        if (t.get("asleep") or 0) > now_ms:
            asleep[t["id"]] = max(t["asleep"], asleep.get(t["id"], 0))
    hidden = []  # snoozed items: not listed, not in needs, but counted
    by_id = {t["id"]: t for t in open_ts}
    def dot(e, asked):
        """One stoplight per session. Yellow is idle: live, not working, not stopped on the user."""
        if not (e["open"] or e.get("elsewhere")):
            return "grey"
        if e.get("status") in ("blocked", "error") or any(q["task"] and q["task"] == e.get("task") and ts.due(q) for q in asked):
            return "red"
        return "green" if e.get("status") == "working" else "yellow"

    def live_first(sessions):
        """The panel shows only the first few: blocked, working, idle, then ended; newest first within each."""
        sessions = sorted(sessions, key=lambda e: e["last"] or "", reverse=True)
        return sorted(sessions, key=lambda e: ("red", "green", "yellow", "grey").index(e["dot"]))

    out = []
    for r in data["rows"]:
        pid = r.get("id") or "project:" + (r.get("label") or r["name"])
        out.append({"id": pid, "kind": r["kind"], "name": r["name"], "area": r["area"], "last": r["last"],
                    "left_off": r["left_off"], "label": r.get("label"), "folder": r.get("folder"),
                    "sessions": live_first([{k: e.get(k) for k in ("id", "title", "last", "open", "elsewhere", "task")}
                                            | {"dot": dot(e, found)} for e in r["sessions"] + r.get("live_helpers", [])]),
                    "items": []})
    mine = {}  # task id / label / folder name -> card
    for c, r in zip(out, data["rows"]):
        for t in r.get("task_list", []):
            mine[t["id"]] = c
        if c["label"]:
            mine.setdefault("label:" + c["label"], c)
        if c["folder"]:
            mine.setdefault("folder:" + os.path.basename(c["folder"]), c)
    for c in out:  # a card on a project that shares its folder has the label there (`card_place`)
        mine.setdefault("folder:" + (c["label"] or ""), c)
    items = []

    def under(t, c):
        """For a line with no project's row: the label its task is under, so that it isn't "No project"."""
        return {"under": t["under"]} if not c and t and t.get("under") else {}

    def topic(tid, q=None):
        name = (q or {}).get("topic") or named.get(tid)
        return {"topic": name} if name else {}

    def add(kind, ident, project, group, title, actions, text=None, **more):
        key = ident.removeprefix("q:")
        waits = group == "needs" and key not in silent and ts.waits_for_reply(threads.get(key))  # a session has it now: under Running, not counted
        group = "running" if waits else group
        items.append({"id": ident, "kind": kind, "project": project["id"] if project else None, "group": group,
                      "needs": group == "needs", "waits_for_reply": waits, "replied": bool(threads.get(key)) and threads[key][-1]["who"] != ts.ME, "title": title, "text": text, "actions": actions, **more})
        if project:
            project["items"].append(ident)

    for q in found:
        t = by_id.get(q["task"])
        c = mine.get(q["task"]) or mine.get("folder:" + (q["project"] or ""))
        plan, theirs = q["kind"] == "plan", q["kind"] in guest.KINDS
        if not ts.due(q):
            hidden.append({"id": "q:" + q["key"], "kind": "plan" if plan else "question", "project": c["id"] if c else None,
                           "title": (t or {}).get("title") or q.get("title") or q["project"] or "Question",
                           "until": int(q["until"] * 1000), "at": datetime.datetime.fromtimestamp(q["card"]["at"]).astimezone().isoformat(timespec="seconds"), "text": q["text"], **({"summary": q["summary"], "record": q["card"]["id"]} if plan else {}),
                           **under(t, c), **topic(q["task"], q)})
            continue  # Approve = answer "Approved"; Send feedback = talk
        add("plan" if plan else "question", "q:" + q["key"], c, "needs",
            (t or {}).get("title") or q.get("title") or q["project"] or "Question",
            ["approve", "change", "discuss", "snooze"] if plan
            else ["answer", *(["change"] if theirs else []), "talk", "snooze"] + (["pics"] if any(a["pics"] for a in q["card"].get("answers") or []) else []) + (["go"] if t and "go" in ts.session_actions(t, in_main) else []) + (["see"] if q["card"].get("change") else []), q["text"], key=q["key"],
            ask=q["kind"], at=datetime.datetime.fromtimestamp(q["card"]["at"]).astimezone().isoformat(timespec="seconds"), choices=q["choices"], recommended=q["recommended"], version=q["card"]["id"], thread=threads.get(q["key"], []), **topic(q["task"], q),
            **({"summary": ts.heard_rows(q["card"]) if ts.any_session() else q["card"]["summary"], "theirs": ts.HEARD} if q["kind"] == "heard" and q["text"] != ts.HIDDEN else {}),
            **({"typed": True} if ts.typed_to_hermes(q["card"]) else {}), **({"news": True} if q["card"].get("news") else {}),
            **({"looked": q["card"]["looked"]} if q["card"].get("looked") and q["text"] != ts.HIDDEN else {}), **({"task": t["id"]} if t and not plan else {}), **({"summary": q["summary"], "file": q["file"], "record": q["card"]["id"]} if plan else {}),
            **({"asked_by": q["card"]["by"]} if q["card"].get("by") and ts.app.transcript(q["card"]["by"]) else {}), **under(t, c))
    for tid, ms in dropped.items():
        ident, t = "a:" + ms[0]["id"], by_id.get(tid)
        if not t:
            continue  # closed since
        c = mine.get(tid)
        if ident in asleep:
            hidden.append({"id": ident, "kind": "unanswered", "project": c["id"] if c else None, "title": t["title"], "until": asleep[ident], **under(t, c), **topic(tid)})
            continue
        add("unanswered", ident, c, "needs", t["title"], ["again", "enough", "snooze", "go"],
            "\n".join(f"{m['about']}\nYou answered: {m['text']}" for m in reversed(ms)), summary=[ms[0]["says"]], task=tid, message=ms[0]["id"], **under(t, c), **topic(tid))
    for t in cols.get("done", []):  # closed today (the board's done column holds the last few days, in UTC)
        if ts.local_time(t["done"])[:10] == today:
            c = mine.get(t["id"]) or next((mine.get("label:" + x) for x in in_project_by(t)
                                           if x and "label:" + x in mine), None)
            add("closed", "d:" + t["id"], c, "done_today", t["title"], [], task=t["id"], done=ts.local_time(t["done"]))
    for name in ("todo", "doing"):
        for t in cols.get(name, []):
            c = mine.get(t["id"]) or next((mine.get("label:" + x) for x in in_project_by(t)
                                           if x and "label:" + x in mine), None)
            if t["id"] in asleep:
                hidden.append({"id": "t:" + t["id"], "kind": "task", "project": c["id"] if c else None, "title": t["title"],
                               "until": asleep[t["id"]], **under(t, c)})
                continue
            needs = one_view.for_you(t, today)  # the phone's number goes by the same rule
            # "Move to backlog" clears the date, so it is offered only where it works (not_now refuses a dated or doing task)
            add("step" if t.get("step") else "task", "t:" + t["id"], c,
                "needs" if needs else "running" if name == "doing" else "other", t["title"],
                ["done", "discuss", "snooze", *ts.session_actions(t, in_main)] + ([] if t.get("due") or name == "doing" or t["id"] in held else ["backlog"]), task=t["id"], due=t.get("due"), deadline=t.get("deadline"),
                buttons=ts.task_buttons(t, name, gis, held, in_main, up), **({"request": t["request"]} if t.get("request") else {}), text=ALL_DONE if t["id"] in over else None, **under(t, c),
                thread=threads.get("t:" + t["id"], []), **topic(t["id"]))
    plans = {"q:" + q["key"]: q["card"].get("plan") for q in found}
    counts = lambda xs: sum(1 for i in xs if i["needs"])
    for c in out:
        mine_items = [i for i in items if i["project"] == c["id"]]
        c["needs"] = counts(mine_items)
        c["snoozed"] = sum(1 for h in hidden if h["project"] == c["id"])
        c["chips"] = dict(collections.Counter(i["kind"] for i in mine_items if i["needs"]))
        live = any(e["open"] or e["elsewhere"] for e in c["sessions"])  # a task in the doing column with no live session is not running
        closed = [i for i in mine_items if i["group"] == "done_today"]
        c["last_line"] = (f"Done: {max(closed, key=lambda i: i['done'])['title']}" if closed else c["left_off"])
        c["group"] = ("blocked" if c["needs"] else "running" if live
                      else "touched" if closed or c["last"][:10] == today else "history")
        del c["items"]
    front = {"id": "front-desk", "kind": "front-desk", "name": "Front desk",
             "needs": counts(items), "unfiled": counts([i for i in items if not i["project"]]), "snoozed": len(hidden), "chips": dict(collections.Counter(i["kind"] for i in items if i["needs"]))}
    order = {"needs": 0, "running": 1, "done_today": 2, "other": 3}
    items.sort(key=lambda i: order[i["group"]])
    for i in items:
        if i["kind"] in ("question", "plan", "unanswered"):
            i["buttons"] = buttons.of("card", {**i, **{k: k in i["actions"] for k in ("see", "pics")}}, ts.ALONE)
            i["short"] = record_cards.gist(i["text"])
            if i["kind"] != "unanswered" and i["text"] != ts.HIDDEN:
                i["size"] = record_cards.size(i, plans.get(i["id"]))
    for h in hidden:
        h["buttons"] = buttons.of("card", {**h, "off": True}, ts.ALONE)
        if h["kind"] in ("question", "plan"):
            h["short"] = record_cards.gist(h["text"])
    kept, secret = ts.topics_kept()[0], {"q:" + q["key"] for q in found if q["card"].get("private") or q["card"].get("mac")}
    for i in items + hidden:  # its name in a message is a link only when this says False
        if i["kind"] in ("question", "plan"):
            i["private"] = i["id"] in secret or bool((kept.get(i.get("topic")) or {}).get("private"))
    return {"front_desk": front, "projects": out, "items": items,
            "groups": {g: [c["id"] for c in out if c["group"] == g] for g in ("blocked", "running", "touched", "history")},
            "snoozed": hidden, "unsent": ts.unsent(), "tasks_as_of": data["tasks_as_of"]}
