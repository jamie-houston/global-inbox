"""Tasks that live in a list elsewhere (the store). Its adapter reads and writes there; this decides what joins the queue and sees that each
line written back goes at most once. All of it runs in a thread of its own, so a slow or missing store never holds up a task or an answer."""
import fcntl
import threading
import time

from core import job
from core.record import clean
from core.unsaved import cut

FRESH = 60  # seconds a read counts for before a task is started for the first time: a label taken off must stop it
TURN = 15  # seconds a `gi look` waits for another to finish
LEAVE = 8  # seconds the worker waits, as it ends, for lines still to be written
WAITS = (5, 15, 60, 300)  # seconds before trying again when the store can't be reached


class NotSent(Exception):
    """It surely never ran, so it may be sent again."""


class Unsure(Exception):
    """It may have run, so it is never sent again."""


def why_not(task, open_only, name):
    """Why its place in the store means this agent may not have it, or None."""
    seen = task["seen"]
    if not seen:
        return None
    if not seen["on"]:
        return "its label was taken off, or it is no longer open there"
    if seen["never"]:
        return seen["never"]
    if seen["busy"] and not task["runs"]:
        return seen["busy"]
    if open_only and seen["private"]:
        return f"{name} may not have it: {seen['private']}"
    return None


def words(o):
    """One thing to write there, in words."""
    return {"take": "the move out of the backlog", "tick": "the tick"}.get(o["do"]) or f"the line “{o['text'][:80]}”"


class Link:
    def __init__(self, record, adapter, repos, routes, say):
        """`record`: one of its own, as this runs beside the worker's."""
        self.record, self.adapter, self.repos, self.routes, self.say = record, adapter, repos, routes, say
        self.at, self.failed, self.told, self.strays = None, False, set(), []
        self.wanted, self.quit = threading.Event(), threading.Event()
        self.tries, self.again, self.held = 0, 0, None
        self.wanted.set()

    def start(self):
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()
        return self

    def hold(self):
        """One at a time writes there: a worker, or a `gi look`. True once it is us."""
        if not self.held:
            f = open(f"{self.record.folder}/store.lock", "a+")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                f.close()
                return False
            self.held = f
            for o in self.record_state().out.values():  # one that died while sending: nobody knows if it arrived
                if o["state"] == "sending":
                    self.unsure(o, "it stopped in the middle")
        return True

    def once(self):
        """What `gi look` does, with no worker: send what waits, and see what changed there."""
        end = time.monotonic() + TURN
        while not self.hold():  # another look may be past its last sending
            if time.monotonic() > end:
                return False
            time.sleep(0.2)
        self.send()
        self.look()
        self.send()  # what came while it was reading
        self.held.close()
        return True

    def reading(self):
        return self.wanted.is_set()

    def fresh(self):
        return self.at is not None and time.monotonic() - self.at < FRESH

    def work(self):
        while not self.quit.is_set():
            try:
                if not self.hold():
                    self.quit.wait(0.1)
                    continue
                if self.reading():
                    try:
                        self.look()
                    finally:
                        self.wanted.clear()
                self.send()
            except Exception as e:  # nothing here may stop the worker's own tasks
                self.failed = True
                self.say(f"  {self.adapter.name}: {clean(e, 200)}")
                self.quit.wait(5)
            self.quit.wait(0.1)

    def close(self):
        end = time.monotonic() + LEAVE
        while time.monotonic() < end and self.thread.is_alive():
            left = [o["state"] for o in self.record_state().out.values()]
            if not ("sending" in left or ("waiting" in left and not self.tries)):
                break
            time.sleep(0.1)
        self.quit.set()
        self.thread.join(2)
        if self.held and not self.thread.is_alive():
            self.held.close()
        left = sum(o["state"] in ("waiting", "sending") for o in self.record_state().out.values())
        if left:
            self.say(f"  {left} line(s) not in {self.adapter.name} yet; the next `gi run` sends them.")

    def record_state(self):
        with self.record.alone():
            return self.record.state()

    # reading

    def look(self):
        try:
            found = self.adapter.read()
        except (NotSent, Unsure) as e:
            self.failed = True
            return self.say(f"  {self.adapter.name} can't be read now, so nothing new comes from it: {clean(e, 200)}")
        said = []
        with self.record.alone():
            state = self.record.state()
            mine = {t["attrs"]["ref"]: t for t in state.tasks.values() if "ref" in t["attrs"]}  # the last one of each
            for item in found:
                said.append(self.join(item, mine.get(item["ref"])))
            on = {item["ref"] for item in found}
            for ref, t in mine.items():
                if ref in self.adapter.ticked and not t["closed"] and not t["running"]:
                    self.record.add({"ev": "seen", "task": t["id"], "on": False}, {"ev": "closed", "task": t["id"]})
                    said.append(f"{t['id']}: ticked in {self.adapter.name}, so it's closed here too.")
                elif ref not in on and not t["closed"] and t["seen"] and t["seen"]["on"]:
                    self.record.add({"ev": "seen", "task": t["id"], "on": False}, *([] if t["runs"] else [{"ev": "closed", "task": t["id"]}]))
                    said.append(f"{t['id']}: its label was taken off in {self.adapter.name}, or it is no longer open there. "
                                + ("It isn't started again." if t["runs"] else "It's off the queue."))
        self.at, self.failed, self.strays = time.monotonic(), False, list(getattr(self.adapter, "strays", []))
        for text in said:
            if text and text not in self.told:
                self.told.add(text)
                self.say(f"  {text}")

    def nothing_taken(self):
        """What to say when this run took nothing from the store: what was looked for, and any task with the word in its title but not the label."""
        if self.at is None:
            return []
        name = self.adapter.name
        out = [f"  Looked in {name} for open tasks labelled `agent` with the label of one project ({', '.join(sorted(self.repos)) or 'none set'}), or of none, to look something up; and took none."]
        for title in self.strays:
            out.append(f"  “{clean(title, 80)}” has “@agent” in its title but not the `agent` label: the label is missing in {name}. "
                       "It isn't started and the label isn't added; put the label on it yourself if you want an agent to have it.")
        return out

    def join(self, item, task):
        """Put it in the queue, or note what changed about it. What to say, or None. Only inside `alone()`."""
        title = clean(cut(item["title"]), 500).replace("\n", " ") or "(no title)"
        name = f"{self.adapter.name}, “{title[:60]}”"
        if task and task["closed"] and task["runs"]:
            if task["tick"] and task["tick"]["state"] in ("waiting", "sending"):
                return None
            return f"{name} was {task['id']}, closed here but {'open there again' if task['tick'] else 'still open there'}: tick it, or take its label off."
        projects = [r for r in self.repos if r in item["labels"]]
        there = task if task and not task["closed"] else None
        # what it is stays once it ran, and one with code that lost its label isn't suddenly for the web
        web = job.lookup(there) if there and (there["runs"] or not projects) else not projects
        never = item["never"] or (item["lookup"] if web else None if len(projects) == 1 else "it needs the label of exactly one project in the settings (" + ", ".join(sorted(self.repos)) + ")")
        private = item["private"]
        if web:  # `private` also says what the phone gets. A lookup's words go to the web already, so the missing `via-` label of one typed by hand hides nothing
            private = private or item["lookup"] if item["lookup"] else None if item.get("typed") else private
        seen = {"on": True, "title": title, "text": clean(cut(item["text"])), "agent": item["agent"], "never": never, "private": private, "busy": item["busy"], "has": item["has"]}
        if task and not task["closed"]:
            seen = dict(seen, project="" if web else projects[0] if len(projects) == 1 else task["attrs"]["project"])
            if task["runs"]:  # what it says now includes the worker's own lines
                seen = dict(seen, title=task["title"], text=task["text"], project=task["attrs"]["project"], busy=None)
            if seen != task["seen"]:
                self.record.add(dict({"ev": "seen", "task": task["id"]}, **seen))
            return None
        if never or item["busy"]:
            return f"{name} not taken: {never or item['busy']}."
        new, seen = self.record.state().new_name(), dict(seen, project="" if web else projects[0])
        m = self.record.message("task", (self.adapter.name, "job"), ("worker", "job"), title, new,
                                attrs={"project": seen["project"], "ref": item["ref"]}, routes=self.routes.version)
        if self.routes.place(m) != "queue":
            return f"{name} not taken: the routes file sends tasks for the worker somewhere else."
        self.record.add(m, dict({"ev": "seen", "task": new}, **seen))
        return f"{new} added from {self.adapter.name}: {title[:60]}"

    # writing

    def send(self):
        if time.monotonic() < self.again:
            return
        for o in list(self.record_state().out.values()):
            if o["state"] != "waiting":
                continue
            self.mark(o, "sending")
            try:
                self.adapter.note(o["ref"], o["text"]) if o["do"] == "note" else getattr(self.adapter, o["do"])(o["ref"])
            except NotSent as e:
                self.mark(o, "waiting")
                if not self.tries:
                    self.say(f"  {self.adapter.name} can't be reached to write to; it tries again: {clean(e, 200)}")
                self.again = time.monotonic() + WAITS[min(self.tries, len(WAITS) - 1)]
                self.tries += 1
                return  # in order: a later line never goes before this one
            except Exception as e:
                self.unsure(o, e)
            else:
                self.mark(o, "sent")
            self.tries = 0

    def mark(self, o, state):
        self.record.write({"ev": "tick" if o["do"] == "tick" else "told", "task": o["task"], "out": o["id"], "state": state})

    def unsure(self, o, why):
        self.mark(o, "unsure")
        self.say(f"  {o['task']}: can't tell if {words(o)} reached {self.adapter.name}; not sent again. {clean(why, 200)}")
