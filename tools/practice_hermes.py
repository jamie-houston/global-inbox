"""Practice, the Hermes half.

Hermes's scripts run unchanged except for a short written list of strings swapped on the way in (SWAPS). A made-up
Todoist answers on a local port, from a file, and writes down every change. No real key is anywhere in it, so a live
address left in a script fails instead of reaching a real account.

  python3 tools/practice_hermes.py serve [ROOT PORT]   the made-up Todoist (and Jev, and a catch-all that only answers 200)
  python3 tools/practice_hermes.py ssh ROOT ARGS...    what `ssh <login> COMMAND` does in practice: run COMMAND here, in ROOT
Used by `global-inbox practice run` and by test_practice_hermes.py; both run locked."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.realpath(__file__))
CODE = f"{os.path.dirname(HERE)}/hermes"
PORT, DASH = 18081, 18095  # in the practice folder's own Hermes; tests pick free ones
DUE = "2030-01-01T15:00:00"  # every made-up due time

# What Hermes reads from ~/.hermes/state/private.json (hermes/private_settings.py), all made up. The two addresses are added
# by settings(), which knows the ports.
AREAS = ("home", "work", "personal", "family", "financial")
MADE_SETTINGS = {
    "me": "pat",
    "timezone": os.path.realpath("/etc/localtime").split("zoneinfo/")[-1],  # the Mac's: tests set its side's times against this one's
    "todoist_areas": {a: f"madeproject-{a}" for a in AREAS},
    "todoist_backlog_sections": {a: f"madesection-{a}" for a in AREAS},
    "family_lists": {"todo.made_up": "Sam"},
    "sheet_id": "made-up-sheet",
    "employer": "acme",
    "quiet_copies_of": ["kiddo"],
    "first_labels": ["zz made-up label"],
    "calendar_home_words": ["made-up shed"],
    "vault_name": "made-vault",
    "projects_folder": "areas/made-up",
    "pile_day": "2029-01-01",
    "cost_compare_from": "2029-01-01",
    "last_labels": ["someday-pile"],
}


# `gi` on Hermes: its settings are in the vault, as they name the owner, so practice writes its own.
MADE_GI = {"me": "pat", "machine": "hermes", "hub": "here", "page_title": "Made-up", "waits": "/tmp/gi-waits.json"}


def gi_settings(root, **change):
    """`gi`'s settings on that Hermes, the list's file moved under `root`."""
    return {**MADE_GI, "waits": f"{root}/gi-waits.json", **change}


def settings(port, dash):
    return {**MADE_SETTINGS, "dashboard_url": f"http://127.0.0.1:{dash}", "home_assistant_url": f"http://127.0.0.1:{port}/ha",
            "proxmox_url": f"http://127.0.0.1:{port}/proxmox"}

# The one list. Longest first: a longer string must go before one it contains.
def swaps(root, port, dash):
    local = f"http://127.0.0.1:{port}"
    return [
        ("/home/hermes/.hermes/hermes-agent/venv/bin/python", f"{root}/.local/bin/python3"),
        ("/tmp/gi-waits.json", f"{root}/gi-waits.json"),  # the list for the push: never the real /tmp
        ("/home/hermes", root),
        ("https://api.todoist.com", local),
        ("https://app.todoist.com", f"{local}/app"),
        ("https://openrouter.ai", local),
        ("https://mail.google.com", f"{local}/gmail"),
        ("8095", str(dash)),  # the dashboard server's port
    ]


LIVE = re.compile(r"/home/hermes|api\.todoist\.com|openrouter\.ai|(?<![0-9.])(?:10\.\d+|192\.168)\.\d+\.\d+|ts\.net|mail\.google\.com|(?<![0-9])8095(?![0-9])")
# things Hermes has that practice never runs: each is replaced by a program that only writes down what it was asked
STAND_INS = [".local/bin/ha-push", ".local/bin/monarch", ".local/bin/hermes", ".local/bin/tailscale",
             ".hermes/skills/productivity/google-workspace/scripts/google_api.py"]


GOOGLE = ".hermes/skills/productivity/google-workspace/scripts/google_api.py"
# The made-up Gmail: imported, `build_service("gmail", "v1").users()` answers the calls source_gmail.py makes from `gmail.json`;
# run, it writes down the call and `gmail search` answers from the same file. A message there is {labelIds, headers} and, to
# be found and read, {from, subject, date, snippet, threadId}. It never leaves this folder.
GOOGLE_API = '''#!/usr/bin/env python3
import json, os, re, sys
ROOT = "@ROOT@"
DATA = ROOT + "/gmail.json"
MADE = {"labels": [{"id": "INBOX", "name": "INBOX", "type": "system"}, {"id": "L1", "name": "Receipts", "type": "user"},
                   {"id": "L2", "name": "taxes/shop expenses", "type": "user"}, {"id": "L3", "name": "Triaged", "type": "user"}],
        "messages": {}}


def _load():
    try:
        return json.load(open(DATA))
    except OSError:
        return json.loads(json.dumps(MADE))


def _save(d):
    json.dump(d, open(DATA, "w"), indent=1)


class _Call:
    def __init__(self, fn):
        self.fn = fn

    def execute(self):
        return self.fn()


class _Labels:
    def list(self, userId):
        return _Call(lambda: {"labels": _load()["labels"]})

    def create(self, userId, body):
        def go():
            d = _load()
            d["labels"].append({"id": "L" + str(len(d["labels"]) + 1), "name": body["name"], "type": "user"})
            _save(d)
            return d["labels"][-1]
        return _Call(go)


class _Messages:
    def get(self, userId, id, format=None, metadataHeaders=None):
        def go():
            m = _load()["messages"].get(id)
            if m is None:
                raise KeyError("no message " + id)
            return {"id": id, "threadId": m.get("threadId", id), "labelIds": m["labelIds"], "snippet": m.get("snippet", ""),
                    "payload": {"headers": m.get("headers") or [{"name": k.title(), "value": m[k]} for k in ("from", "subject", "date") if k in m]}}
        return _Call(go)

    def list(self, userId, labelIds, maxResults=100, pageToken=None):
        return _Call(lambda: {"messages": [{"id": i} for i, m in _load()["messages"].items() if set(labelIds) <= set(m["labelIds"])]})

    def modify(self, userId, id, body):
        def go():
            d = _load()
            m = d["messages"].setdefault(id, {"labelIds": [], "headers": []})
            m["labelIds"] = [x for x in m["labelIds"] if x not in body.get("removeLabelIds", [])]
            m["labelIds"] += [x for x in body.get("addLabelIds", []) if x not in m["labelIds"]]
            _save(d)
            return {"id": id, "labelIds": m["labelIds"]}
        return _Call(go)

    def trash(self, userId, id):
        return self.modify(userId, id, {"addLabelIds": ["TRASH"], "removeLabelIds": ["INBOX"]})

    def untrash(self, userId, id):
        return self.modify(userId, id, {"removeLabelIds": ["TRASH"]})


class _Threads:
    def get(self, userId, id, format=None):
        def go():
            if not any(m.get("threadId", i) == id for i, m in _load()["messages"].items()):
                raise KeyError("no thread " + id)
            return {"id": id}
        return _Call(go)


class _Users:
    def threads(self):
        return _Threads()

    def labels(self):
        return _Labels()

    def messages(self):
        return _Messages()


class _Events:
    """The made-up calendar, `calendar.json`: a list as Google gives it. It can only be read: another call fails."""
    def list(self, **how):
        def go():
            try:
                return {"items": json.load(open(ROOT + "/calendar.json"))}
            except OSError:
                return {"items": []}
        return _Call(go)


class _Service:
    def users(self):
        return _Users()

    def events(self):
        return _Events()


def build_service(name, version):
    return _Service()


def search(query, most):
    """Only what our scripts ask: in:inbox, label:NAME and subject:("a" OR "b"). Dates and categories are not looked at."""
    d = _load()
    named = {l["name"].lower(): l["id"] for l in d["labels"]}
    need = ["INBOX"] if "in:inbox" in query else []
    label = re.search(r"label:([^ ]+)", query)
    if label:
        need.append(named.get(label.group(1).lower(), label.group(1)))
    words = re.search(r"subject:\\((.*)\\)", query)
    words = [w.lower() for w in re.findall(r'"([^"]*)"', words.group(1))] if words else []
    out = [{"id": i, "threadId": m.get("threadId", i), **{k: m.get(k, "") for k in ("from", "subject", "date", "snippet")}}
           for i, m in d["messages"].items()
           if set(need) <= set(m["labelIds"]) and (not words or any(w in m.get("subject", "").lower() for w in words))]
    return out[:most]


if __name__ == "__main__":
    open(ROOT + "/asked.log", "a").write("google_api.py " + " ".join(sys.argv[1:]) + "\\n")
    if sys.argv[1:3] == ["gmail", "search"]:
        print(json.dumps(search(sys.argv[3], int(sys.argv[5]) if sys.argv[4:5] == ["--max"] else 10)))
'''


def targets():
    """(path under Hermes's home, mode, file in hermes/) for each target whose file is in this repo's hermes/."""
    with open(f"{CODE}/targets") as f:
        rows = re.findall(r'^([^:#\s]+):([^:]+):/home/hermes/([^:]+):(\d{3})$', f.read(), re.M)
    return [(path, int(mode, 8), file) for _, file, path, mode in rows if os.path.isfile(f"{CODE}/{file}")]


def build(root, port, dash, tasks=()):
    """Make `root` look like Hermes's home. `root` must be new or already built; nothing outside it is touched."""
    pairs = swaps(root, port, dash)
    for path, mode, file in targets():
        if path in STAND_INS:
            continue
        with open(f"{CODE}/{file}", encoding="utf-8") as f:
            text = f.read()
        for old, new in pairs:
            # the port only where it stands alone: it is also inside one like 58095, which an earlier swap may have put there
            text = re.sub(f"(?<![0-9]){old}(?![0-9])", new, text) if old.isdigit() else text.replace(old, new)
        left = LIVE.search(text)
        if left:
            raise SystemExit(f"practice: {file} still holds a live address after the swap: {left.group(0)!r}")
        os.makedirs(os.path.dirname(f"{root}/{path}"), exist_ok=True)
        with open(f"{root}/{path}", "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(f"{root}/{path}", mode)
    for path in STAND_INS:
        os.makedirs(os.path.dirname(f"{root}/{path}"), exist_ok=True)
        with open(f"{root}/{path}", "w") as f:
            if path == GOOGLE:
                f.write(GOOGLE_API.replace("@ROOT@", root))
            else:
                f.write(f'#!/bin/sh\necho "{os.path.basename(path)} $*" >> "{root}/asked.log"\nexit 0\n')
        os.chmod(f"{root}/{path}", 0o755)
    for folder in ("vault/_hermes/logs", "vault/areas", ".hermes/state", ".hermes/cron", ".hermes/logs", "dashboard"):
        os.makedirs(f"{root}/{folder}", exist_ok=True)
    for python in (f"{root}/.local/bin/python3", f"{root}/.hermes/hermes-agent/venv/bin/python"):  # the second as source_gmail.py counts it
        os.makedirs(os.path.dirname(python), exist_ok=True)
        if not os.path.lexists(python):
            os.symlink(os.path.realpath(sys.executable), python)
    with open(f"{root}/.hermes/.env", "w") as f:  # no real key, on purpose
        f.write('TODOIST_API_TOKEN="practice-token"\nOPENROUTER_API_KEY="practice-key"\nHA_TOKEN="practice-token"\n')
    os.makedirs(f"{root}/.config/gi", exist_ok=True)
    if not os.path.exists(f"{root}/.config/gi/settings.json"):  # a test may have put its own there
        with open(f"{root}/.config/gi/settings.json", "w") as f:
            json.dump(gi_settings(root), f)
    private = f"{root}/.hermes/state/private.json"
    try:
        with open(private, encoding="utf-8") as f:
            kept = json.load(f)
    except FileNotFoundError:
        kept = {}
    with open(private, "w", encoding="utf-8") as f:
        json.dump({**kept, **settings(port, dash)}, f, indent=1)
    seed(root, tasks)


def stand_in_ssh(path, root):
    """The `ssh` that runs its command in `root` instead of on Hermes."""
    with open(path, "w") as f:
        f.write(f'#!/bin/sh\nexec "{os.path.realpath(sys.executable)}" "{HERE}/practice_hermes.py" ssh "{root}" "$@"\n')
    os.chmod(path, 0o755)


def seed(root, tasks):
    """The made-up Todoist's starting tasks, if it has none yet."""
    path = f"{root}/todoist.json"
    if os.path.exists(path):
        return
    with open(path, "w") as f:
        json.dump({"next": 100, "tasks": {str(t["id"]): {**BLANK, **t} for t in tasks}}, f, indent=1)


BLANK = {"content": "", "description": "", "labels": [], "priority": 1, "project_id": MADE_SETTINGS["todoist_areas"]["home"],
         "section_id": None, "parent_id": None, "due": None, "deadline": None, "child_order": 1, "checked": False,
         "added_at": "2030-01-01T10:00:00Z", "responsible_uid": None, "duration": None, "user_id": "1",
         "is_deleted": False, "note_count": 0, "url": ""}


class Made(BaseHTTPRequestHandler):
    root = ""
    lock = threading.Lock()

    def log_message(self, *a):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def state(self):
        with open(f"{self.root}/todoist.json") as f:
            return json.load(f)

    def save(self, state):
        with open(f"{self.root}/todoist.new", "w") as f:
            json.dump(state, f, indent=1)
        os.replace(f.name, f"{self.root}/todoist.json")  # whole or not at all: a test reads it meanwhile

    def note(self, body):
        with open(f"{self.root}/writes.log", "a") as f:
            f.write(json.dumps({"method": self.command, "path": self.path, "body": body}) + "\n")

    def todo_list(self, service, body):
        path, entity = f"{self.root}/lists.json", body["entity_id"]
        try:
            with open(path) as f:
                lists = json.load(f)
        except FileNotFoundError:
            lists = {}
        if service == "get_items":
            return {"service_response": {entity: {"items": lists.get(entity, [])}}}
        for item in lists.get(entity, []):
            if item["uid"] == body["item"]:
                item.update({k: body[k] for k in ("status", "description") if k in body})
        with open(path, "w") as f:
            json.dump(lists, f)
        return []

    def do_GET(self):
        self.handle_any(None)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode() if n else ""
        ctype = self.headers.get("Content-Type", "")
        if "urlencoded" in ctype:
            body = {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}
        else:
            body = json.loads(raw) if raw else {}
        self.handle_any(body)

    do_DELETE = do_POST

    def handle_any(self, body):
        url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url.query)
        parts = [p for p in url.path.split("/") if p]
        with self.lock:
            if body is not None:
                self.note(body)
            if parts[:3] == ["api", "alpha", "decisions"]:  # Jev: every capture is a home reminder with a time
                said = {"kind": {"choice": "reminder", "confidence": 0.95}, "area": {"choice": "home", "confidence": 0.95},
                        "context": {"choice": "errands", "confidence": 0.9}, "timed": {"noul": 0.95}}
                if "asks" in body["questions"]:  # a message from the phone's page: by its first word, is it a question, a reminder or a plain task
                    first = "how" if "how" in body["state"].lower().split()[:3] else ""
                    said["asks"], said["todo"] = {"noul": 0.95 if first == "how" else 0.05}, {"noul": 0.05 if first == "how" else 0.95}
                    if "remind" not in body["state"]:
                        said.update(kind={"choice": "other", "confidence": 0.9}, timed={"noul": 0.05})
                return self.reply(200, {"answers": said})
            if parts == ["api", "v1", "chat", "completions"]:  # gmail-triage's model: a sale is archived, "urgent" flagged
                mails = body["messages"][0]["content"].split("<emails>\n")[-1].split("### id=")[1:]
                out = [{"id": m.split("\n")[0], "bucket": "archive" if "sale" in m.lower() else "flag" if "urgent" in m.lower() else "keep",
                        "level": "now" if "urgent" in m.lower() else "routine", "summary": "Made up.", "why": "practice"} for m in mails]
                return self.reply(200, {"choices": [{"message": {"content": json.dumps(out)}}]})
            if parts[:4] == ["ha", "api", "services", "todo"]:  # the family lists: what is on them stands in lists.json
                return self.reply(200, self.todo_list(parts[4], body))
            if parts[:2] != ["api", "v1"]:
                return self.reply(200, {})
            state, tasks, rest = self.state(), None, parts[2:]
            tasks = state["tasks"]
            if rest[:1] == ["tasks"]:
                if rest == ["tasks"] and body is None:
                    label = (query.get("label") or [None])[0]
                    found = [t for t in tasks.values() if not t["checked"] and (not label or label in t["labels"])]
                    return self.reply(200, {"results": found, "next_cursor": None})
                if rest == ["tasks"]:
                    tid = str(state["next"])
                    state["next"] += 1
                    tasks[tid] = {**BLANK, **body, "id": tid}
                    self.save(state)
                    return self.reply(200, tasks[tid])
                if rest[1:2] == ["filter"]:
                    q = (query.get("query") or [""])[0].lstrip("@")
                    found = [t for t in tasks.values() if not t["checked"] and q in t["labels"]]
                    return self.reply(200, {"results": found, "next_cursor": None})
                if rest[1:2] == ["completed"]:
                    found = [t for t in tasks.values() if t["checked"] and t.get("completed_at")]  # only made-up ones that came with a time
                    return self.reply(200, {"items": found, "results": found, "next_cursor": None})
                tid = rest[1] if len(rest) > 1 else ""
                if tid not in tasks:
                    return self.reply(404, {"error": f"no task {tid}"})
                t, action = tasks[tid], rest[2] if len(rest) > 2 else ""
                if body is None and not action:
                    return self.reply(200, t)
                if action == "close":
                    t.update(checked=True, completed_at=time.strftime("%Y-%m-%dT%H:%M:%S.000000Z", time.gmtime()))
                elif action == "reopen":
                    t.update(checked=False, completed_at=None)
                elif action == "move":
                    t.update({"section_id": None, **body})  # as Todoist: moved to a project, it is in no section
                elif action == "":
                    for k, v in (body or {}).items():
                        if k == "due_string":
                            t["due"] = {"date": DUE, "string": v, "is_recurring": False, "timezone": None}
                        elif k == "due_date":
                            t["due"] = {"date": v, "string": v, "is_recurring": False, "timezone": None}
                        elif k == "deadline_date":
                            t["deadline"] = {"date": v, "lang": "en"} if v else None
                        else:
                            t[k] = v
                else:
                    return self.reply(404, {"error": f"made-up Todoist has no {action}"})
                self.save(state)
                return self.reply(200, t if action == "" else {})
            if rest == ["sync"]:
                cmds = json.loads((body or {}).get("commands") or "[]")
                return self.reply(200, {"sync_status": {c["uuid"]: "ok" for c in cmds}, "temp_id_mapping": {}})
            if rest[:1] == ["projects"]:
                return self.reply(200, {"results": [], "next_cursor": None})
            if rest[:1] in (["sections"], ["labels"], ["comments"], ["activities"], ["reminders"]):
                return self.reply(200, {"results": [], "next_cursor": None})
            with open(f"{self.root}/unknown.log", "a") as f:
                f.write(f"{self.command} {self.path}\n")
            return self.reply(404, {"error": "made-up Todoist has no such address"})


def serve(root, port):
    Made.root = root
    ThreadingHTTPServer(("127.0.0.1", port), Made).serve_forever()


def ssh(root, argv):
    """`ssh [-o X] [-t] HOST COMMAND`: the command runs here, with Hermes's home path swapped for `root`."""
    args, i = list(argv), 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-o", "-i", "-p", "-l") else 1
    command = args[i + 1] if len(args) > i + 1 else ""
    if not command:
        return 1
    os.chdir(root)
    os.environ["HOME"] = root  # as a sign-in there does
    os.execvp("sh", ["sh", "-c", command.replace("/home/hermes", root)])


if __name__ == "__main__":
    if sys.argv[1:2] == ["serve"]:
        serve(*(sys.argv[2:3] or [f"{os.environ['HOME']}/hermes"]), int((sys.argv[3:4] or [PORT])[0]))
    elif sys.argv[1:2] == ["ssh"]:
        sys.exit(ssh(sys.argv[2], sys.argv[3:]))
