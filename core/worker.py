"""The worker: pick, claim, run, read the ending, route, repeat. One per machine. It chooses by rule and never thinks; the agent does
the task and can only reach the worker through the one file in its run's folder."""
import contextlib
import fcntl
import json
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import time

from core import copies, job, mixes, store, topics
from core.record import clean, clock, spoken
from core.unsaved import cut

TASKS_A_RUN = 3
MINUTES = 20
FIXES = 2  # times a failing test is handed back
LATERS = 3  # the third "later" becomes a can't
CANTS_IN_A_ROW = 2
TEST_MINUTES = 30
ASKS, ASK_MINUTES = 10, 3  # tests an agent may ask for while it works (`job test`), and how long each may take
COPY = ("/bin/cp", "-R")  # how the folder an agent is working in is copied for its tests; `gi fences` tries it
TEST_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")  # a plain file name: no folder, no `..`, nothing read as an option
GRACE = 20  # seconds an agent has to leave after it wrote its ending
POLL = 0.2
LOG, TESTS = 1_000_000, 16_000  # bytes read of the end of what an agent and the tests printed
WORKER = ("worker", "job")


class Refused(Exception):
    pass


class Stopped(Exception):
    pass


class Over(str):
    """What is said of tests that didn't finish in time: not the same as tests that failed."""


def lock(folder, wait=0.5):
    """The one worker's lock, held as long as the returned file is open; None if another has it."""
    f = open(f"{folder}/worker.lock", "a+")
    end = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except BlockingIOError:
            if time.monotonic() > end:
                f.close()
                return None
            time.sleep(0.05)


def kill(pid):
    """The agent and everything it started (it leads its own group)."""
    for sig, wait in ((signal.SIGTERM, 3), (signal.SIGKILL, 1)):
        try:
            os.killpg(pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        end = time.monotonic() + wait
        while time.monotonic() < end:
            try:
                os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                pass
            try:
                os.killpg(pid, 0)
            except (ProcessLookupError, PermissionError):
                return
            time.sleep(0.05)


def tail(path, limit):
    with open(path, "rb") as f:
        f.seek(max(0, f.seek(0, os.SEEK_END) - limit))
        return f.read(limit).decode("utf-8", "replace")


def cost(adapter, folder):
    """What a run cost, from what its agent printed; None if that agent doesn't say or nothing of it can be read."""
    if not hasattr(adapter, "cost"):
        return None
    try:
        return adapter.cost(tail(f"{folder}/log", LOG))
    except OSError:
        return None


def not_for(adapter, name, named, project, repos):
    """Why this agent may not have a task of this project, or None. `named`: a person chose this agent for it."""
    if not adapter:
        return f"there is no agent {name}"
    if not project:  # a task without code
        return None if getattr(adapter, "LOOKS_UP", False) else f"{name} has no web here, so it does no lookups"
    if adapter.OPEN_ONLY and repos.get(project, {}).get("open") is not True:
        return f"{name} only gets projects marked open, and {project} isn't (`open` in the settings)"
    if adapter.OPEN_ONLY and not named:
        return f"{name} only gets a task when you name it: `--agent {name}`"
    return None


class Held(Exception):
    """A session has the task, or it was taken off the queue, so no agent takes it now."""


class Worker:
    waits = True  # for an answer, and for a full plan to reset; False: it takes what is ready and ends

    def takes(self, task):
        return True

    def go_on(self, name):
        """Asked before each task is started; False ends the run."""
        return True

    def __init__(self, record, routes, settings, given, adapters, fence, say, link=None, mix=None, awake=contextlib.nullcontext, by=None):
        """`given`: the agent named for this run, or None. `adapters(name)`: how to start that agent, or None. `fence`: (command, env) that
        run a repo's tests; a fourth argument, if given, has paths to let it read as they are named. `say`: prints a line. `link`: the list tasks also come from (core/store.py), or None.
        `mix`: the saved mix it works, or None for the whole queue. It only narrows: what an agent may not have stays refused.
        `awake()`: held while an agent works on a task, so the machine doesn't sleep. `by`: who started this worker."""
        self.record, self.routes, self.settings, self.given, self.adapters, self.fence, self.say = record, routes, settings, given, adapters, fence, say
        self.link, self.mix, self.awake, self.by, self.me = link, mix, awake, by, (settings["me"], "person")
        self.began, self.child, self.room, self.until = None, None, True, None

    def choose(self, task):
        """Who does it: the agent named for this run, else the task's own, else the one in the settings. (name, why it may not or None)."""
        name = self.given or task["attrs"].get("agent") or self.settings["agent"]
        adapter = self.adapters(name)
        why = not_for(adapter, name, name in (self.given, task["attrs"].get("agent")), task["attrs"]["project"], self.settings["repos"])
        return name, why or self.held(task) or store.why_not(task, adapter.OPEN_ONLY, name)

    def held(self, task):
        """Why it is somebody else's now, or None: a task from a list that a session is on. The record says so, and `held.json` beside it, where
        whatever hands tasks to sessions lists the ones they have."""
        ref = task["attrs"].get("ref")
        if not ref:
            return None
        events = self.record.refresh().events
        on = topics.held([e for e in events if e.get("ev") == "topic"], [e for e in events if e.get("ev") == "session"])
        try:
            with open(f"{self.record.folder}/held.json", encoding="utf-8") as f:
                on |= set(json.load(f))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError):  # nothing is started on a guess
            return "which tasks sessions have can't be read (held.json)"
        return "a session has it" if ref in on else None

    def unread(self, task):
        """It comes from a list that must be read first: just now if it was never started or its words go to the web, once in this `gi run` (or tried) if it was."""
        if not task["seen"] or (task["runs"] and not self.link):
            return False
        return not (self.link and (self.link.fresh() or task["runs"] and not job.lookup(task) and (self.link.at or self.link.failed)))

    # what it writes

    def message(self, kind, sender, to, text, task, **more):
        return self.record.message(kind, sender, to, text, task, routes=self.routes.version, **more)

    def card(self, kind, text, task, **more):
        """A message to the person, and its number in their list. One no route takes becomes an alert: that needs no route."""
        m = self.message(kind, more.pop("sender", self.agent), self.me, text, task, **more)
        if self.routes.place(m) != "questions":
            m["text"] = clean(f"No route takes a {kind} for {self.me[0]}, so it comes as an alert. It said: {m['text']}")
            m["kind"] = "alert"
        self.record.write(m)
        return self.record.state().cards[m["id"]]

    def end(self, run, how, text, *also, **more):
        usd = cost(self.adapters(run["agent"]), run["folder"])
        if usd is not None:  # none is unknown, never 0
            more["cost"] = usd
        self.record.write(*also, dict({"ev": "ended", "task": run["task"], "run": run["run"], "how": how, "text": clean(text)}, **more))

    # the loop

    def go(self):
        first = self.given or self.settings["agent"]
        self.record.write({"ev": "worker", "pid": os.getpid(), "agent": first, "model": getattr(self.adapters(first), "MODEL", None), **({"mix": self.mix["name"]} if self.mix else {}), **({"by": self.by} if self.by else {})})
        self.began = self.record.state().worker["n"]
        self.recover()
        taken, skip, cants, told, full, refused = set(), set(), 0, False, set(), set()
        back, parked, paused = {}, {}, False  # by agent: when its full plan has room again, and the tasks that wait for that
        try:
            while True:
                reading = self.link and self.link.reading()  # asked first: what it adds while we look isn't in this state
                state = self.look()
                for agent in [a for a, at in back.items() if time.time() >= at]:
                    del back[agent]
                    full.discard(agent)
                    skip -= parked.pop(agent, set())
                    paused = False
                    if self.link:  # it may have been days: the list is read again before anything starts
                        self.link.at, self.link.failed = None, False
                    self.say(f"  {agent}'s plan has reset: trying again.")

                def inside(name):
                    return self.takes(state.tasks[name]) and (not self.mix or name in taken or mixes.holds(self.mix, state.tasks[name]))

                def may(name):
                    if not inside(name):
                        return False
                    agent, why = self.choose(state.tasks[name])
                    if why and name not in refused:
                        refused.add(name)
                        self.say(f"  {name} not started: {why}")
                    return not why and agent not in full and (name in taken or len(taken) < TASKS_A_RUN)

                able = [t for t in state.ready() if may(t["id"]) and (t["id"] not in skip or state.unread(t))]
                ready = [t for t in able if not self.unread(t)]
                if ready:
                    told, task = False, ready[0]["id"]
                    if not self.go_on(task):
                        return
                    if self.unread(ready[0]):  # it asked for minutes, and the label may have been taken off since the list was read
                        continue
                    taken.add(task)
                    with self.awake():
                        how = self.do(task)
                    if how == "later":
                        skip.add(task)
                    cants = cants + 1 if how == "cant" else 0
                    if not self.room:
                        full.add(self.name)
                        if self.until and how == "later":
                            back[self.name] = self.until
                            parked.setdefault(self.name, set()).add(task)
                        self.say(f"  {self.name} can't run now. Its tasks stay in the queue, for it; `gi run` tries again.")
                    if cants == CANTS_IN_A_ROW:
                        return self.say("  stopped: two tasks in a row couldn't be done. `gi questions` says why.")
                    continue
                if self.link and not self.link.reading() and able and not self.link.failed:
                    self.link.wanted.set()
                if reading or self.link and self.link.reading():
                    time.sleep(POLL / 4)
                    continue
                if not self.waits:
                    return self.say("  finished.")
                waiting = [c for c in state.open_cards() if c["kind"] == "question" and may(c["task"])]
                if not waiting:
                    due = sorted((at, a) for a, at in back.items() if any(t["id"] in parked[a] for t in state.ready()))
                    if due:
                        if not paused:
                            self.say(f"  waiting for {due[0][1]}'s plan to reset, {clock(due[0][0])}. Ctrl-C or `gi stop` ends the wait; nothing is lost.")
                            paused = True
                        time.sleep(POLL * 15)  # it may be days, and each look works out the whole record
                        continue
                    left = sum(inside(t["id"]) for t in state.ready())
                    if len(state.ready()) > left:
                        self.say(f"  {len(state.ready()) - left} other task(s) in the queue aren't in “{self.mix['name']}”.")
                    if not taken and self.link:
                        for line in self.link.nothing_taken():
                            self.say(line)
                    return self.say(f"  finished. {left} task(s) still in the queue: `gi run` goes on." if left else "  finished: nothing left to do.")
                if not told:
                    self.say(f"  waiting for {len(waiting)} answer(s). Ctrl-C is safe; `gi run` carries on later.")
                    told = True
                time.sleep(POLL)
        except Stopped:
            self.say("  stopped.")

    def look(self):
        state = self.record.state()
        if state.stop:
            raise Stopped()
        return state

    def recover(self):
        """Runs a dead worker left behind: no agent keeps working, no work or question is lost."""
        for t in list(self.record.state().tasks.values()):
            if not t["running"]:
                continue
            run = t["runs"][-1]
            try:
                with open(f"{run['folder']}/pid") as f:  # the agent holds a lock on it while it lives, so its number can't be someone else's
                    try:
                        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        kill(int(f.read()))
            except (OSError, ValueError):
                pass
            stuck = self.put_away(run, t, "unfinished")[1]
            asked = t["card"] and t["card"].get("run") == run["run"]
            self.end(run, "asked" if asked else "later", "" if asked else stuck or "The worker stopped in the middle (a crash, or the computer went off).")
            self.say(f"  {t['id']} was cut off last time; " + ("its question is kept." if asked else "it goes back in the queue."))

    def put_away(self, run, task, note):
        """Commit what is in the copy and take the copy away. (the files changed, what went wrong or None). If git fails, the copy stays where it
        is, and the task's next run begins with trying this again."""
        repo = run["repo"]
        if not repo:  # a lookup: nothing to keep but what it said
            shutil.rmtree(run["work"], ignore_errors=True)
            return [], None
        try:
            if os.path.isdir(run["work"]):
                copies.commit(run["work"], run["gitdir"], f"gi {task['id']}{' (' + note + ')' if note else ''}: {task['title'].splitlines()[0][:60]}\n\nAgent: {run['agent']} {run['model']}")
            files = copies.changed(repo, run["base"], run["branch"])
            copies.remove(repo, run["work"], run["branch"], run["base"])
            return files, None
        except (copies.CopyError, OSError, ValueError) as e:
            where = f"in {run['work']}" if os.path.isdir(run["work"]) else f"on branch {run['branch']}"
            why = f"git couldn't put its working copy away, so its work is kept {where}. {clean(e, 500)}"
            self.say(f"  {task['id']}: {spoken(why, '     ')}")
            return [], why

    def repo(self, task):
        name = task["attrs"]["project"]
        if name not in self.settings["repos"]:
            raise Refused(f"{task['id']} is for {name}, which is no longer in the settings")
        repo = dict(self.settings["repos"][name])
        repo["path"] = os.path.realpath(os.path.expanduser(repo["path"]))
        return repo

    # one task

    def do(self, name):
        """Run it until it ends one way, handing failing tests straight back. Returns how it ended."""
        self.name = self.choose(self.record.state().tasks[name])[0]
        self.adapter, self.agent, self.room, self.until = self.adapters(self.name), (self.name, "agent"), True, None
        deadline, failure, self.fixes = time.monotonic() + MINUTES * 60, None, 0
        while True:
            task = self.record.state().tasks[name]
            try:
                run = self.start(task, failure)
            except Held as e:  # a session took it, or it left the queue, since it was chosen
                self.say(f"  {name} not started: {e}")
                return "later"
            except (copies.CopyError, Refused) as e:
                self.card("cant", f"Couldn't make a working copy: {e}", name, sender=WORKER, choices=["close"])
                self.record.write({"ev": "ended", "task": name, "run": None, "how": "cant", "text": clean(e)})
                self.say(f"  {name} couldn't start: {spoken(e, '     ')}")
                return "cant"
            try:
                how, text, after = self.watch(run, deadline)
                unfinished = "" if how == "done" else "unfinished"
                failure = None
                if how == "done":
                    began = time.monotonic()
                    try:
                        failure, tested = self.test(run, task)
                    except Refused as e:  # no fence for them, so they weren't started
                        how, text = "later", str(e)
                    deadline += time.monotonic() - began  # the tests have a limit of their own, so their time isn't the job's
                    unfinished = "tests didn't finish" if isinstance(failure, Over) else "tests fail" if failure else "" if how == "done" else "unfinished"
            except (Stopped, KeyboardInterrupt):
                if self.child:
                    kill(self.child.pid)
                stuck = self.put_away(run, task, "unfinished")[1]
                if self.record.state().tasks[name]["card"]:
                    self.end(run, "asked", "")
                else:
                    self.end(run, "stopped", stuck or "")
                    self.say(f"  {name} stopped; it's back in the queue")
                raise
            files, stuck = self.put_away(run, task, unfinished)
            if stuck:
                if how != "asked":  # its question stands; the run after the answer tries again
                    how, text, failure = "cant", f"{stuck}\nIt ended as {how}: {text}", None
                self.finish(run, task, how, text, after, None, files, None)
                return "kept"
            if failure and not isinstance(failure, Over) and self.fixes < FIXES and time.monotonic() < deadline:
                self.fixes += 1
                self.end(run, "again", text, self.message("note", WORKER, self.agent, "The tests failed.", name))
                self.say(f"  {name} tests failed; handed back ({self.fixes} of {FIXES})")
                continue
            return self.finish(run, task, how, text, after, failure, files, tested if how == "done" else None)

    def start(self, task, failure):
        name, web = task["id"], job.lookup(task)
        repo = {"path": ""} if web else self.repo(task)
        if task["runs"] and os.path.isdir(task["runs"][-1]["work"]):  # git failed when it was put away
            stuck = self.put_away(task["runs"][-1], task, "unfinished")[1]
            if stuck:
                raise Refused(stuck)
        number = len(task["runs"]) + 1
        while os.path.isdir(f"{self.record.folder}/runs/{name}-{number}/work"):  # kept, from before the record was cleared
            number += 1
        folder = f"{self.record.folder}/runs/{name}-{number}"
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(f"{folder}/job")
        os.mkdir(f"{folder}/told")  # what the worker answers during the run: the agent reads it and can't write it
        if web:
            os.mkdir(f"{folder}/work")
            branch = base = gitdir = ""
        elif task["runs"]:
            branch, base = task["runs"][0]["branch"], task["runs"][0]["base"]
        else:
            branch, base, n = f"gi/{name}", copies.git(repo["path"], "rev-parse", "HEAD"), 1
            while copies.has_branch(repo["path"], branch):  # another task's, from before the record was cleared
                n += 1
                branch = f"gi/{name}-{n}"
        had = not web and copies.has_branch(repo["path"], branch)
        if not web:
            gitdir = copies.make(repo["path"], f"{folder}/work", branch, base)
        state = self.record.state()
        answers = [m["id"] for m in state.unread(task)]
        run = {"ev": "started", "task": name, "run": f"{name}-{number}", "agent": self.name, "model": self.adapter.MODEL, "branch": branch,
               "base": base, "folder": folder, "repo": repo["path"], "work": f"{folder}/work", "gitdir": gitdir, "with": answers, **({"lookup": True} if web else {})}
        with open(f"{folder}/job/task.md", "w", encoding="utf-8") as f:
            f.write(job.brief(task, had, failure, f"{folder}/job/said.jsonl", self.adapter.SHELL))
        with self.record.alone():  # asked and written in one: whoever puts a session on the task writes to the record too
            now = self.record.state().tasks[name]  # the list may have been read, or the task closed, since it was chosen
            why = None if failure else (  # a second try is still the first one's, and no session may take that
                self.held(task) or store.why_not(now, self.adapter.OPEN_ONLY, self.name) or ("it was closed" if now["closed"] else None))
            if not why:
                self.record.add(run)
        if why:
            self.put_away(run, task, "unfinished")
            raise Held(why)
        if not failure:
            self.say(f"  {name} started again with your answer" if answers else f"  {name} started with {self.name}")
        return run

    def watch(self, run, deadline):
        """Start the agent and wait for its ending. (how, text, the task it waits for)."""
        folder, said = run["folder"], f"{run['folder']}/job/said.jsonl"
        self.child, self.found = None, {}
        web, more = run.get("lookup"), {}
        if web:  # the person's own words only: what an earlier run found has addresses that a page may have given it
            t = self.record.state().tasks[run["task"]]
            more["sites"] = job.sites("\n".join([t["title"], t["text"], *(m["text"] for m in t["messages"] if m["kind"] == "answer")]))
        argv, env, words = self.adapter.start({**run, **more})
        with open(f"{folder}/log", "w") as log, open(f"{folder}/words", "w+") as stdin, open(f"{folder}/pid", "w") as pid, open(f"{folder}/pid") as alive:
            stdin.write(words)
            stdin.seek(0)
            fcntl.flock(alive, fcntl.LOCK_EX)
            try:
                self.child = subprocess.Popen(argv, cwd=run["work"], env=dict(env, GI_JOB=f"{folder}/job"), stdin=stdin,
                                              stdout=log, stderr=subprocess.STDOUT, start_new_session=True, pass_fds=(alive.fileno(),))
            except OSError as e:
                self.room = False
                return "later", f"{self.name} couldn't be started: {e}", None
            pid.write(str(self.child.pid))
        asked, late, leave, answered = None, False, None, 0
        try:
            while self.child.poll() is None:
                self.look()
                wanted = []
                ending = cut(job.read(said, wanted)[1])
                if len(wanted) > answered and not ending and not web and getattr(self.adapter, "ASKS_TESTS", False):
                    self.answer_test(run, answered + 1, wanted[answered], deadline)
                    answered += 1
                    continue
                if ending and leave is None:
                    leave = time.monotonic() + GRACE
                    if ending["do"] == "ask":  # shown at once; the agent may take a few seconds to leave
                        asked = self.ask(run, ending)
                if time.monotonic() > min(deadline, leave or deadline):
                    late = not ending
                    break
                time.sleep(POLL)
        except Exception:  # whatever it is, no agent goes on without its worker
            kill(self.child.pid)
            raise
        kill(self.child.pid)
        code = self.child.wait()
        if web and hasattr(self.adapter, "answer"):
            got = self.adapter.answer(tail(f"{folder}/log", LOG))
            if got:
                with open(said, "a", encoding="utf-8") as f:
                    f.write(json.dumps(got) + "\n")
        reports, ending, wrong = cut(job.read(said))
        if reports:
            self.record.write(*(self.message("note", self.agent, self.me, text, run["task"]) for text in reports))
        if asked or (ending and ending["do"] == "ask"):
            if not asked:
                self.ask(run, ending)
            return "asked", "", None
        if ending:
            if web:
                self.found = self.what_it_found(ending)
            return ending["how"], ending["text"], ending.get("after")
        if late:
            return "cant" if web else "later", f"It ran over {MINUTES} minutes.", None
        log = tail(f"{folder}/log", LOG)
        if os.path.getsize(f"{folder}/log") > LOG:  # cut inside a line: the rest of a step passes for the program's own words, and holds what it read
            log = log.partition("\n")[2]
        self.room, why = self.adapter.ended(code, log)
        if not self.room and hasattr(self.adapter, "resets"):
            at = self.adapter.resets(log)
            self.until = math.ceil(at) if at else None
        return "cant" if web and self.room else "later", f"It wrote no ending. {'What it wrote does not read: ' + wrong if wrong else why}", None  # each try of a lookup costs

    @staticmethod
    def what_it_found(ending):
        """`result` and `left` of a lookup, as they are kept."""
        result, left = clean(ending.get("result") or "", job.RESULT + 1), [" ".join(clean(x, job.LEFT_LINE).split()) for x in ending.get("left") or []]
        if len(result) > job.RESULT:
            result = result[:job.RESULT] + f"\n(cut at {job.RESULT} characters)"
        return {k: v for k, v in (("result", result), ("left", [x for x in left if x][:job.LEFT])) if v}

    def ask(self, run, ending):
        c = self.card("question", ending["text"], run["task"], choices=[c for c in (" ".join(clean(x, 100).split()) for x in ending.get("choices") or []) if c], run=run["run"])
        self.say(f"  ? {line(c)}")
        return c

    def test(self, run, task):
        """Run the repo's tests on a copy of what the agent left, behind the fence. (what failed or None, what to say about it)."""
        if job.lookup(task):
            return None, None
        repo = self.repo(task)
        if not repo.get("test"):
            return None, "No tests are set for this project."
        with tempfile.TemporaryDirectory(prefix="gi-") as folder:
            folder = os.path.realpath(folder)
            try:
                copies.own(run["work"])
                shutil.copytree(run["work"], f"{folder}/work", symlinks=True, ignore=lambda d, names: [".git"] if d == run["work"] else [])
            except (copies.CopyError, OSError) as e:
                return f"The tests weren't run: {clean(e, 500)}", ""
            code, said = self.behind(["/bin/sh", "-c", repo["test"]], folder, repo, f"{run['folder']}/tests", TEST_MINUTES * 60)
        if code is None:
            return Over(f"Its tests didn't finish in {TEST_MINUTES} minutes.\n{said}"), ""
        return (said or f"exit code {code}, nothing printed", "") if code else (None, "Tests passed.")

    def behind(self, argv, folder, repo, out, seconds, own=()):
        """Run it in `folder`/work behind the tests' fence, what it prints into `out`. (its exit code, or None if it didn't finish in time; the end of what
        it printed). That is read from the open file, never by its name: `out` may lie where the tests can write, and they could put a link to anything there."""
        command, env = self.fence(argv, folder, repo.get("reads", ()), *([own] if own else []))
        with open(out, "w+b") as f:
            run = subprocess.Popen(command, cwd=f"{folder}/work", env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                end = time.monotonic() + seconds
                while run.poll() is None and time.monotonic() < end:
                    self.look()
                    time.sleep(POLL)
                over = run.poll() is None
            finally:
                kill(run.pid)
            code = run.wait()
            f.seek(max(0, f.seek(0, os.SEEK_END) - TESTS))
            said = clean(cut(f.read(TESTS).decode("utf-8", "replace"))[-4000:])
        return None if over else code, said

    def answer_test(self, run, number, files, deadline):
        """An agent's `job test`, answered in `told/`: "passed", "failed" or "refused" on the first line, and under it what it is told."""
        try:
            how, words = self.some_tests(run, number, files, deadline)
        except (Refused, OSError) as e:  # no fence for them, or no room for the copy
            how, words = "refused", f"Not run: {clean(e, 500)}"
        told = f"{run['folder']}/told/test-{number}"
        with open(f"{told}.part", "w", encoding="utf-8") as f:
            f.write(f"{how}\n{words}\n")
        os.replace(f"{told}.part", told)
        self.say(f"  {run['task']} asked for tests ({number}): {'not run' if how == 'refused' else how}")

    def some_tests(self, run, number, files, deadline):
        """Run the named files of `tests/` on a copy of the folder the agent is still working in."""
        if number > ASKS:
            return "refused", f"Not run: a run may ask for tests at most {ASKS} times."
        repo = self.repo(self.record.state().tasks[run["task"]])
        if not repo.get("test_some"):
            return "refused", "Not run: this project's settings have no command for single tests (`test_some`)."
        names = [f.removeprefix("tests/") for f in files]
        if not all(TEST_NAME.fullmatch(n) for n in names):
            return "refused", "Not run: name a file that lies in tests/ itself, as `tests/NAME`."
        until = min(deadline, time.monotonic() + ASK_MINUTES * 60)
        with tempfile.TemporaryDirectory(prefix="gi-") as folder:
            folder = os.path.realpath(folder)
            os.mkdir(f"{folder}/work")
            # The agent is still working, so the copy is made behind the fence: a file it swaps for a link to something private while the copy is
            # made can't be read. `work` is named as it is, never as where it leads: the agent could have put a link in its place too
            work = f"{os.path.realpath(run['folder'])}/work"
            if self.behind([*COPY, f"{work}/.", f"{folder}/work"], folder, repo, f"{folder}/copied", until - time.monotonic(), own=(work,))[0] != 0:
                return "refused", "Not run: the folder couldn't be copied. A file changed while it was read, or a link leads out of the project."
            git = f"{folder}/work/.git"  # the tests get no git, as at the end
            if os.path.isdir(git) and not os.path.islink(git):
                shutil.rmtree(git)
            elif os.path.lexists(git):
                os.remove(git)
            tests = f"{folder}/work/tests"
            for name in names:
                if os.path.islink(tests) or os.path.islink(f"{tests}/{name}") or not os.path.isfile(f"{tests}/{name}"):
                    return "refused", f"Not run: tests/{name} isn't a file in tests/ (a link doesn't count)."
            code, said = self.behind(["/bin/sh", "-c", repo["test_some"] + ' "$@"', "sh", *(f"tests/{n}" for n in names)], folder, repo,
                                     f"{folder}/said", until - time.monotonic())
        if code is None:
            return "failed", f"The tests didn't finish in time.\n{said}"
        return "failed" if code else "passed", said or f"exit code {code}, nothing printed"

    def finish(self, run, task, how, text, after, failure, files, tested):
        """Write how it ended, and the card if a person must look."""
        name, state = task["id"], self.record.state()
        where = {"repo": run["repo"], "branch": run["branch"] if files else None, "base": run["base"], "files": files}
        if how == "asked":
            self.end(run, "asked", "")
            return how
        if how == "blocked" and not self.can_wait(state, name, after):
            how, text = "cant", f"It says it waits for {clean(after, 40)}, which isn't an open task it can wait for. {text}"
        if how == "later" and self.room and task["laters"] + 1 >= LATERS:
            how, text = "cant", f"Tried {LATERS} times. Last: {text}"
        if how == "done" and failure:
            tries = f" after {self.fixes} tries at fixing them" if self.fixes else ""
            head = f"Its tests didn't finish in {TEST_MINUTES} minutes." if isinstance(failure, Over) else f"The tests {'still ' if tries else ''}fail{tries}."
            how, text = "cant", f"{head} {text}\n{failure[-1500:]}"
        if how in ("done", "cant"):
            proof, found = dict(where, tests=tested if how == "done" else None), {}
            if job.lookup(task):
                sites = self.adapter.opened(tail(f"{run['folder']}/log", LOG))
                proof, found = None, {**self.found, **({"sites": sites} if sites else {})}
            c = self.card("finished" if how == "done" else "cant", text, name, choices=["close"], proof=proof, run=run["run"], **found)
        self.end(run, how, text, after=after if how == "blocked" else None, counts=self.room, **({"until": self.until} if self.until and not self.room else {}))
        words = spoken(clean(text), "     ")
        made = f"`gi show {name}` has what it found." if job.lookup(task) else f"{tested} " + (f"Branch {run['branch']}" if files else "No files changed")
        self.say({"done": f"  {name} done: {words} {made}",
                  "cant": f"  {name} can't: {words}",
                  "blocked": f"  {name} waits for {after}: {words}",
                  "later": f"  {name} will be tried again at the next `gi run`: {words}"}[how])
        if how in ("done", "cant"):
            self.say(f"  ! {c['number']}. " + (f'gi answer {c["number"]} close, or gi answer {c["number"]} "what is wrong"' if how == "done"
                                              else f'gi answer {c["number"]} "what to do about it", or gi answer {c["number"]} close'))
        return how

    def can_wait(self, state, name, after):
        seen = after
        while seen:  # a ring of tasks waiting for each other would wait for ever
            if seen == name or seen not in state.tasks or state.tasks[seen]["closed"]:
                return False
            seen = state.tasks[seen]["after"]
        return bool(after)


def line(card):
    """A card, and under it, on a line of its own, what to type."""
    n, choices, text = card["number"], card.get("choices") or [], spoken(card["text"], "     ")
    if card["kind"] == "question":
        return f"{n}. {text}" + (f"  [{' / '.join(choices)}]\n     gi answer {n} {shlex.quote(choices[0])}" if choices else f'\n     gi answer {n} "your words"')
    return f"{n}. {text}"
