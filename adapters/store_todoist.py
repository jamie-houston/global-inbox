"""For a home with a server whose task list is in Todoist: `install.sh` leaves it out.
The task list in Todoist. Its key stays on Hermes: reads are `what-now.py board`, writes are
`todoist-ops.py`, both over ssh. A task's words are data. What an agent may not have is worked out from where the task came from, by its
labels, its links and its area; when that can't be told, the answer is no."""
import os
import re
import shlex
import sys

from adapters.ssh import Ssh
from core import job, settings
from core.store import NotSent, Unsure

sys.path.insert(1, f"{os.path.dirname(os.path.dirname(os.path.realpath(__file__)))}/tools")
import at_home  # noqa: E402  (this is only on the owner's Mac)
LABEL = "agent"
TOLD = {"via-claude", "via-voice", "via-chat", "via-dashboard", "via-page"}  # the owner's own words, or a session of theirs
AREAS = {"home", "work", "personal"}
STRAY = re.compile(r"@" + LABEL + r"(-[\w-]+)?\b", re.I)


def refused(labels, item):
    """Why no agent may have it, or None."""
    names = [l for l in labels if l.startswith(LABEL + "-")]
    if "needs-triage" in labels:
        return "it still has `needs-triage`: decide on it first"
    if len(names) > 1:
        return f"it names more than one agent: {', '.join(names)}"
    return None


def whose(labels, item):
    """Why its words aren't only the owner's own, or None."""
    text = f"{item['title']}\n{item['description']}"
    if "gmail" in labels or re.search(r"mail\.google\.com|message://", text, re.I):
        return "it came from email"
    if "via-family" in labels or re.search(r"^\s*From:", text, re.I | re.M):
        return "it came from the family, or from someone else"
    if "calendar" in labels or re.search(r"calendar\.google\.com|google\.com/calendar", text, re.I):
        return "it came from the calendar"
    if item["area"] in ("financial", "family"):
        return f"it is in {item['area'].capitalize()}"
    if item["area"] not in AREAS:
        return "it is in no area yet"
    return None


def private(labels, item):
    """Why only an agent trusted with everything may have it, or None."""
    why = whose(labels, item)
    if why:
        return why
    via = {l for l in labels if l.startswith("via-")}
    if len(via) != 1 or not via <= TOLD:
        return f"where it came from can't be told ({', '.join(sorted(via)) or 'no `via-` label'})"
    return None


def no_lookup(labels, item, board):
    """Why nobody looks it up on the web, or None. Its words go to a search engine and to web sites, so what is private or somebody else's stays out for every agent.
    One with no `via-` label was typed by the owner."""
    strangers = sorted(l for l in labels if l.startswith("via-") and l not in TOLD)
    notes, areas = board.get("notes") or {}, board.get("areas") or {}
    if whose(labels, item):
        return whose(labels, item)
    if strangers:
        return f"a job made it, not you ({', '.join(strangers)})"
    if at_home.WORK_LABEL in labels:
        return "it is for the work laptop"
    if job.private_note(f"{item['title']}\n{item['description']}"):
        return "it links to a private note"
    # of a project that isn't active the board gives no folder
    if at_home.CODE_FOLDER in (item.get("folder") or "") or any(not notes[l] and areas.get(l) == "work" for l in labels if l in notes):
        return "`gi` doesn't have this project's code"
    return None


def has(item, column, projects):
    """What it can be filtered by in a saved mix, read as the Overview tab reads it (`boardTasks` in screens/task-list/lib.js)."""
    topics = item["topics"]
    note = item["project"] or next((x for x in topics if x in projects), None)  # its project note's label
    project = item["under"] if "under" in item else note  # an older Hermes has no `under`
    ours = [x for x in topics if Store.ours(x)]
    return {"state": column, "project": project, "agent": ours[0] if ours else None, "topic": [x for x in topics if x != column and x not in ours and not (x == note or x == project and x in projects)],
            **{k: item[k] for k in ("area", "context", "priority", "minutes", "due")}, "deadline": item.get("deadline")}


def scripts():
    found = settings.get("server.scripts")
    if not found:
        raise NotSent(settings.says("server.scripts"))
    return found


class Store:
    name = "Todoist"

    def __init__(self, settings, folder):
        self.ssh = Ssh(settings["hosts"], f"{folder}/store-host")

    def call(self, script, *args):
        return self.ssh.call(shlex.join(["python3", f"{scripts()}/{script}", *args]))

    def read(self):
        """Every open task with an agent label of its own. `labels`: all it has. `busy`: why it can't be started afresh."""
        board = self.call("what-now.py", "board")
        columns, found, self.strays = board["columns"], [], []
        projects = {p["value"] for p in board["facets"]["projects"]}
        self.ticked = {i["id"] for i in columns["done"]} - {i["id"] for name, items in columns.items() if name != "done" for i in items}  # the last 7 days
        for column in ("backlog", "todo", "doing", "waiting"):
            for item in columns[column]:
                if not item["step"] and STRAY.search(item["title"]) and not any(self.ours(l) for l in item["topics"]):
                    self.strays.append(item["title"])  # "@agent" pasted into the title, and no label: never started, never labelled
                if item["step"] or not re.fullmatch(r"t[A-Za-z0-9]+", item["id"]) or not any(self.ours(l) for l in item["topics"]):
                    continue  # a first step shows its parent's labels, which nobody put on it
                if "labels" not in item:  # `topics` hides `via-` and more: what an agent may have can't be told from it
                    raise NotSent("what-now.py on Hermes is older and gives no labels: run `global-inbox install hermes`")
                labels = item["labels"]
                if not any(self.ours(l) for l in labels):
                    continue
                named = [l[len(LABEL) + 1:] for l in labels if l.startswith(LABEL + "-")]
                text = "\n".join(l for l in item["description"].splitlines() if not re.match(r"\s*(Continue:|obsidian://)", l))  # the owner's own links
                found.append({"ref": item["id"], "title": item["title"], "text": text, "labels": labels, "agent": named[0] if named else None,
                              "never": refused(labels, item), "private": private(labels, item), "lookup": no_lookup(labels, item, board), "has": has(item, column, projects),
                              "typed": not any(l.startswith("via-") for l in labels),  # by the owner, by hand
                              "busy": {"doing": "it is already in Doing", "waiting": "it waits for someone"}.get(column)})
        return found

    @staticmethod
    def ours(label):
        return label == LABEL or label.startswith(LABEL + "-")

    def take(self, ref):
        """A backlog task is taken out of the backlog. Nothing else is written: the Doing mark says what the person pressed."""
        try:
            columns = self.call("what-now.py", "board")["columns"]
        except Unsure as e:  # a read changes nothing, so it may be asked again
            raise NotSent(str(e))
        if any(i["id"] == ref and i.get("source") == "backlog" for name, items in columns.items() if name != "done" for i in items):
            try:  # `promote`, not `move`: it touches no mark, also one the person set since the read
                self.call("todoist-ops.py", "promote", ref, "--via", "claude")
            except Unsure as e:
                if "not a backlog task" not in str(e):  # it left the backlog since the read, which is all that was wanted
                    raise

    def tick(self, ref):
        self.ssh.call(shlex.join(["python3", f"{scripts()}/what-now.py", "done", ref]), plain=True)  # as the Done button does

    def note(self, ref, text):
        self.call("todoist-ops.py", "edit", ref, "--append", text, "--via", "claude")
