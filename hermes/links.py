#!/home/hermes/.hermes/hermes-agent/venv/bin/python
"""links — find broken links between tasks, review cards, emails and projects.

    links.py [--json]            run on Hermes; prints the finds as a note (or JSON)
    links.py --closed ID…        run on Hermes; which of these tasks are closed or gone, as JSON (the nightly comparison)
    links.py --sessions < JSON   run on the Mac; takes `links.py --json` from Hermes on stdin, adds the `Continue:` check

It only reads: Todoist, reviews.json, Gmail (does a message still exist), the vault's project notes and inboxes.
Never reads private/. A find is {kind, ref, title, detail}; `title` is a task title or an email subject, nothing else
from a message. The nightly comparison runs `--json` and judges the finds; when a source can't be read the answer is
{"why": ...} and no finds.

Finds (kind): card-task-closed, dated-card-no-task, task-email-gone, task-project-gone, question-task-closed, session-gone.
"""
import glob, importlib.util, json, os, re, sys, urllib.error
from contextlib import contextmanager
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(os.path.join(HERE, "what-now.py")):  # run from a spare copy before it is installed
    HERE = "/home/hermes/.hermes/scripts"
sys.path.append(HERE)
import source_gmail as gmail  # noqa: E402

STATE = os.environ.get("REVIEWLIB_STATE", "/home/hermes/.hermes/state/reviews.json")
VAULT = os.environ.get("WHAT_NOW_VAULT", "/home/hermes/vault")
TASK_LINE = re.compile(r"(?m)^Task: t([A-Za-z0-9]+)\s*$")
ANSWER = re.compile(r"(?m)^\*\*Answer:\*\*")


def load_wn():
    spec = importlib.util.spec_from_file_location("what_now", os.path.join(HERE, "what-now.py"))
    wn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wn)
    return wn


def find(kind, ref, title, detail):
    return {"kind": kind, "ref": ref, "title": title, "detail": detail}


class Blind(Exception):
    """A source couldn't be read, so nothing is said about any link."""


@contextmanager
def reading(what):
    try:
        yield
    except Exception as e:
        raise Blind(f"{what} can't be read ({type(e).__name__})") from e


def projects():
    """{todoist-label: status} from the project notes under areas/. private/ is outside areas/. Done only if every note of the label is."""
    out = {}
    for path in glob.glob(f"{VAULT}/areas/**/*.md", recursive=True):
        with open(path, encoding="utf-8", errors="replace") as f:
            head = f.read(1500)
        if re.search(r"(?m)^type: project\s*$", head):
            label = re.search(r"(?m)^todoist-label: *(\S+)", head)
            status = re.search(r"(?m)^status: *(\S+)", head)
            if label and out.get(label[1], "done") == "done":
                out[label[1]] = status[1] if status else "active"
    return out


def open_questions():
    """[(project, slug, task id)] for unanswered project-inbox items that name a task."""
    out = []
    for path in sorted(glob.glob(f"{VAULT}/areas/**/* inbox.md", recursive=True)):
        text = open(path, encoding="utf-8", errors="replace").read()
        parts = re.split(r"(?m)^### \[([^\]]+)\]\s*$", text)
        for slug, body in zip(parts[1::2], parts[2::2]):
            body = body.split("\n## ")[0]
            task = TASK_LINE.search(body)
            answer = ANSWER.split(body, maxsplit=1)
            if task and not (len(answer) > 1 and answer[1].strip()):
                out.append((os.path.basename(path).removesuffix(" inbox.md"), slug, task[1]))
    return out


def is_open(wn, token, tid):
    """Ask Todoist for the task by its id: a list may leave one out. Raises if it couldn't look."""
    try:
        t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return False
    if not t:
        raise ValueError("an empty answer")  # not the same as closed: a card may be closed on the strength of this
    return not (t.get("checked") or t.get("is_completed") or t.get("is_deleted"))


def closed(ids):
    wn = load_wn()
    token = wn.key()
    return [tid for tid in ids if not is_open(wn, token, tid)]


def gather():
    with reading("Todoist"):
        wn = load_wn()
        token = wn.key()
        tasks = {t["id"]: t for t in wn.open_tasks(token)}
    with reading("the review cards"):
        reviews = json.load(open(STATE))
    state = {"tasks_open": len(tasks), "cards": 0, "emails": 0, "questions": 0, "projects": 0, "continues": 0}
    finds, closed_cache = [], {}

    def task_open(tid):
        if tid in tasks:
            return True
        if tid not in closed_cache:
            with reading("Todoist"):
                closed_cache[tid] = is_open(wn, token, tid)
        return closed_cache[tid]

    # cards that name a task, and are still open
    linked_threads = {}
    for t in tasks.values():
        for plain, legacy in gmail.LINK_RE.findall(t.get("description") or ""):  # `thread-f:<decimal>` is the same id in hex
            linked_threads.setdefault(plain or format(int(legacy), "x"), t["id"])
    for item in reviews.get("cleanup", {}).get("items", []):
        if item["status"] == "open" and re.fullmatch(r"[A-Za-z0-9]{16}", item["id"]) and item["link"].startswith(wn.LINK):
            state["cards"] += 1
            if not task_open(item["id"]):
                finds.append(find("card-task-closed", f"cleanup:{item['id']}", item["title"], "the cleanup card's task is closed or gone"))
    for item in reviews.get("email", {}).get("items", []):
        if item["status"] != "open":
            continue
        state["cards"] += 1
        meta = item.get("meta") or {}
        tid = meta.get("made_task")  # not `task`: a card still open with one is one the owner undid
        if tid:
            if item["group"] != "delete" and not meta.get("undone") and not task_open(tid):
                finds.append(find("card-task-closed", f"email:{item['id']}", item["title"], "the email card's task is closed or gone"))
        elif item["group"] == "dated":
            thread = re.search(r"/([0-9a-f]{12,})$", item.get("link") or "")
            if not (thread and thread[1] in linked_threads):
                finds.append(find("dated-card-no-task", f"email:{item['id']}", item["title"], "a dated card with no task made from it"))

    # tasks whose email is gone
    with reading("Gmail"):
        svc = gmail.service()
    for mid, tid in sorted(linked_threads.items()):
        state["emails"] += 1
        with reading("Gmail"):
            gone = gmail.gone(svc, mid)
        if gone:
            finds.append(find("task-email-gone", f"t{tid}", tasks[tid]["content"], f"the email it links ({mid}) no longer exists"))

    # tasks whose project is done. A label of no project is fine (the owner decided it)
    if not os.path.isdir(f"{VAULT}/areas"):
        raise Blind("the vault can't be read")
    with reading("the vault"):
        known = projects()
    state["projects"] = len(known)
    for tid, t in sorted(tasks.items()):
        for label in t.get("labels", []):
            if known.get(label) == "done":
                finds.append(find("task-project-gone", f"t{tid}", t["content"], f"label `{label}` is a project marked done"))

    # a question whose task is closed
    with reading("the vault"):
        questions = open_questions()
    for project, slug, tid in questions:
        state["questions"] += 1
        if not task_open(tid):
            finds.append(find("question-task-closed", f"{project}:{slug}", slug, "the question's `Task:` is closed or gone"))

    # Continue: lines, for the Mac to judge
    continues = []
    for tid, t in sorted(tasks.items()):
        for value in re.findall(r"(?m)^Continue: mac ([0-9a-f-]{36}) (.+?)\s*$", t.get("description") or ""):
            continues.append({"task": f"t{tid}", "title": t["content"], "session": value[0], "folder": value[1]})
    state["continues"] = len(continues)
    return {"ran": datetime.now().isoformat(timespec="seconds"), "counts": state, "finds": finds, "continues": continues}


def mac_sessions(data):
    """Add a find for each `Continue:` whose session no longer exists on this Mac."""
    have = {os.path.basename(p).removesuffix(".jsonl") for p in glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl"))}
    for c in data["continues"]:
        if c["session"] not in have:
            data["finds"].append(find("session-gone", c["task"], c["title"], f"`Continue:` names session {c['session']}, which is not on this Mac"))
    return data


TITLES = {"card-task-closed": "A card whose task is closed or gone", "dated-card-no-task": "A dated card with no task",
          "task-email-gone": "A task whose email is gone", "task-project-gone": "A task whose project is done",
          "question-task-closed": "A question whose task is closed", "session-gone": "A `Continue:` line whose session is gone"}


def note(data):
    c = data["counts"]
    out = [f"# Stock-take {data['ran'][:10]}", "",
           f"Looked at {c['tasks_open']} open tasks, {c['cards']} open cards, {c['emails']} linked emails, {c['questions']} open questions, "
           f"{c['projects']} project notes, {c['continues']} `Continue:` lines. Finds: {len(data['finds'])}. Email subjects and task titles only.", ""]
    for kind, title in TITLES.items():
        rows = [f for f in data["finds"] if f["kind"] == kind]
        out += [f"## {title} ({len(rows)})", ""]
        out += [f"- {f['ref']} — {f['title']} — {f['detail']}" for f in rows] or ["- none"]
        out.append("")
    return "\n".join(out)


def main(argv):
    if argv[:1] == ["--closed"]:
        print(json.dumps({"closed": closed(argv[1:])}))
        return 0
    if "--sessions" in argv:
        data = mac_sessions(json.load(sys.stdin))
        print(note(data) if "--json" not in argv else json.dumps(data, indent=1))
        return 0
    try:
        data = gather()
    except Blind as e:
        if "--json" not in argv:
            raise
        print(json.dumps({"why": str(e)}))
        return 0
    print(json.dumps(data, indent=1) if "--json" in argv else note(data))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
