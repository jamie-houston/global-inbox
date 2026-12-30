#!/usr/bin/env python3
"""What Hermes must do with the answers to its questions (global-inbox). The question itself is a card in the Mac's record.

  hermes-asks.py add address "<ref or title>" [--guess "<address>"]   ask where an event is
  hermes-asks.py add old|deadline <task id>                           ask about a task (rank-mirror.py picks them by itself)
  hermes-asks.py add rule <mail id> archive|keep|task                 ask for a yes to a rule for this mail's sender; the words from
                                                                      its subject come on standard input (the Sunday mail check)
  hermes-asks.py open                                                 the asks that are cards now, as JSON
  hermes-asks.py answer ID            the words come on standard input; prints {"ok", "words"}. Twice for one ID does it once
  hermes-asks.py undo "<ID or title>" put back what an answer did

A task ask carries the task's id (`todo`): the card is on the task. `old`: still wanted? `deadline`: its deadline passed.

A double ask (rank-mirror.py finds them each night, by plain code): two open tasks with the same name, or one name inside the other. Closing one moves what only it had to the
other. Nothing is deleted.

A dinners ask (meals.py files it on Sunday, the meal planner's first plan): the week's card. It doesn't count toward the five, and goes when the next
Sunday's comes. Typed words on it are read by plain code.

A rule ask: yes saves a learned rule (reviewlib.py) that also counts for mail with a date.

Titles, senders and subjects come from strangers: they are only ever data. Nothing here goes through a shell, and no AI reads an answer."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import calendar
import fcntl
import functools
import importlib.util
import json
import os
import re
import secrets
import sys
import types
import unicodedata
import urllib.error
from email.utils import parseaddr

sys.path.append(os.path.dirname(os.path.realpath(__file__)))
import private_settings  # noqa: E402

STATE = os.environ.get("ASKS_STATE", "/home/hermes/.hermes/state/asks.json")
LIMIT = 5                     # cards at once
ORDER = ("address", "deadline", "rule", "double", "old")  # the kinds, the first to get a card first
AT_HOME, NO_ADDRESS = "At home", "No address, don't ask again"
AHEAD_DAYS = 60               # an answer fills events this far ahead, as `calendar-enrich.py set` does
KEEP, SOON, DROP, WEEK, MONTH, DONE = "Keep", "Do it soon", "Drop it", "One week more", "One month more", "It's done"
YES, NO = "Yes", "No"
FIRST, SECOND, BOTH = "Close the first", "Close the second", "Keep both"
CHOICES = {"old": [KEEP, SOON, DROP], "deadline": [DROP, WEEK, MONTH, DONE], "rule": [YES, NO], "double": [FIRST, SECOND, BOTH]}
RULE_HEADS = {"archive": "Archive this mail from now on?", "keep": "Keep this mail in the inbox from now on?",
              "task": "Make a task from this mail from now on?"}
RULE_DOES = {"archive": "is archived", "keep": "stays in the inbox", "task": "becomes a task"}
OLD_DAYS = 60                 # older than this, with no date: old
PILE = private_settings.get("pile_day")  # tasks added that day came from the vault: they wait for the cleanup session (the owner said so)
NOT_OLD = {"pin", "waiting", "doing", "capture", "question", "review", "ask"}
QUIET_DAYS = 90               # an answered old-task question isn't asked again before
# for doubles: words that don't tell two names apart, words whose place does, and the labels of tasks that aren't sorted yet or that the system makes itself
SMALL = {"a", "an", "the", "to", "for", "of", "in", "on", "at", "and", "my", "our", "some", "please"}
ORDERED = {"to", "from", "into", "with", "than", "before", "after", "instead", "vs"}
MADE = {"capture", "question", "review", "ask"}
UNANSWERED_DAYS = 30          # an old-task, double or rule card nobody answers goes then: one that was settled would hold its place for good
LAPSE = ("old", "double", "rule")
dt_now = dt.datetime


def beside(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(os.path.dirname(os.path.realpath(__file__)), f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def enrich():
    return beside("calendar-enrich")


@functools.lru_cache(maxsize=None)
def todoist():
    """todoist-ops.py: every change to a task goes through it. `.wn` reads."""
    return beside("todoist-ops")


def reviewlib():
    sys.path.append(os.path.dirname(os.path.realpath(__file__)))
    return beside("reviewlib")


def meals():
    return beside("meals")


@functools.lru_cache(maxsize=None)
def triage():
    """gmail-triage.py: the subject as its rules match it. `.gmail` reads the mail."""
    return beside("gmail-triage")


def write(found):
    with open(f"{STATE}.new", "w") as f:
        json.dump({"asks": found}, f, indent=1, sort_keys=True)
    os.replace(f"{STATE}.new", STATE)


@contextlib.contextmanager
def asks(wait=True):
    """{id: ask}, nobody else writing meanwhile; saved when it changed. Without `wait` it raises if somebody is."""
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(f"{STATE}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            with open(STATE) as f:
                found = json.load(f)["asks"]
        except FileNotFoundError:
            found = {}
        before = json.dumps(found, sort_keys=True)
        yield found
        if json.dumps(found, sort_keys=True) != before:
            write(found)


def one_line(words, most):
    words = " ".join(str(words).split())
    return "".join(c for c in words if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))[:most].strip()  # nothing that steers a terminal


def plain(words, most):
    """Words of a stranger as a card may show them: one line, clipped, without what a card or a choice reads as a mark."""
    return one_line(re.sub(r"[\[\]|*`]", " ", str(words)), most)


def shown_title(ask):
    return plain(ask["title"], 80) or "(no title)"


def is_home(place, home):
    """Does this name the home address? Its street is enough, without its last word: that is "St" in one place and "Street" in the other."""
    street = home.split(",")[0].lower().split()
    return f" {' '.join(street[:-1] if len(street) > 2 else street)} " in f" {' '.join(place.lower().replace(',', ' ').split())} "


def buttons(ask):
    guess = ask.get("guess")
    return [*([guess] if guess else []), AT_HOME, NO_ADDRESS]


def when(iso):
    at = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))  # in the event's own zone, as the calendar gives it
    return f"{at:%a %b} {at.day}, {at:%H:%M}"


def day(d):
    return f"{d:%a %b} {d.day}"


def public(ask, now=None):
    if ask["kind"] == "dinners":
        text = ask["text"] + (f"\nLast time: {ask['why']}" if ask.get("why") else "")
        return {"id": ask["id"], "kind": "dinners", "text": text, "choices": ["Looks good"]}
    if ask["kind"] == "rule":
        return public_rule(ask)
    if ask["kind"] == "double":
        return public_double(ask, now or dt_now.now(dt.timezone.utc))
    if ask["kind"] != "address":
        return public_task(ask, now or dt_now.now(dt.timezone.utc))
    title = shown_title(ask)
    text = f'**Where is "{title}"?** {when(ask["start"])}. What you answer is used for every "{title}" from now on.'
    if ask.get("why"):
        text += f" Last time it couldn't be done: {ask['why']}."
    return {"id": ask["id"], "kind": ask["kind"], "text": text, "choices": buttons(ask)}


def ends(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def public_task(ask, now):
    where = f"{ask['area'].capitalize()}, " if ask.get("area") else ""
    if ask["kind"] == "old":
        head = "Still want this?"
        then = f"added {(now.date() - dt.date.fromisoformat(ask['added'])).days} days ago."
    else:
        head, then = "Deadline passed:", f"it was {day(dt.date.fromisoformat(ask['deadline']))}."
    then = f"{where}{then}" if where else then[0].upper() + then[1:]
    text = f'**{head}** "{shown_title(ask)}". {then}'
    if ask.get("why"):
        text += f" Last time {ask['why']}."
    return {"id": ask["id"], "kind": ask["kind"], "text": text, "choices": CHOICES[ask["kind"]], "todo": f"t{ask['task']}"}  # as the board names a task


def shown_addr(ask):
    return plain(triage().clean(ask["addr"]), 80)


def public_rule(ask):
    n = ask["count"]
    text = (f'**{RULE_HEADS[ask["action"]]}** From {shown_addr(ask)}, with "{shown_title(ask)}" in the subject. '
            f'{n} mail{"" if n == 1 else "s"} in the last 30 days fit{"s" if n == 1 else ""}. Also when it has a date.')
    if ask.get("why"):
        text += f" Last time {ask['why']}."
    # `only_buttons`: typed words on this card are for the front desk, not for here
    return {"id": ask["id"], "kind": "rule", "text": text, "choices": CHOICES["rule"], "only_buttons": True}


def waits_by(ask):
    """Within a kind: the soonest event, the longest passed deadline, the oldest task or proposal."""
    return ends(ask["start"]).isoformat() if ask["kind"] == "address" else ask["deadline" if ask["kind"] == "deadline" else "added"]


def open_list(now=None):
    """The asks that are cards, at most LIMIT: the kinds in ORDER, and within one those that were cards before. So an address takes the place of
    a task's or rule's card, which waits again. One whose event is over is let go, and an old-task or rule card nobody answered.
    It never waits: the board reads it, and an answer that is being carried out holds the list for as long as the calendar takes."""
    now = now or dt_now.now(dt.timezone.utc)
    with asks(wait=False) as found:
        for a in found.values():
            if a["status"] != "open":
                continue
            if a["kind"] == "address" and ends(a["until"]) <= now:
                a["status"] = "gone"
            elif a["kind"] in LAPSE and a["shown"] and now.timestamp() - a.setdefault("since", now.timestamp()) > UNANSWERED_DAYS * 86400:
                a["status"], a["again"] = "gone", quiet_until(now)
        weekly = [a for a in found.values() if a["status"] == "open" and a["kind"] == "dinners"]  # beside the five
        live = [a for a in found.values() if a["status"] == "open" and a["kind"] != "dinners"]
        live.sort(key=lambda a: (ORDER.index(a["kind"]), not a["shown"], waits_by(a)))
        for n, a in enumerate(live):
            a["shown"] = n < LIMIT
            if a["shown"] and a["kind"] in LAPSE:
                a.setdefault("since", now.timestamp())
            else:
                a.pop("since", None)
        return [public(a, now) for a in weekly + sorted(live[:LIMIT], key=lambda a: (ORDER.index(a["kind"]), waits_by(a)))]


def quiet_until(now):
    return (now.date() + dt.timedelta(days=QUIET_DAYS)).isoformat()


def open_titles():
    """The titles that have an open ask, as `norm` writes them."""
    ce = enrich()
    with asks() as found:
        return {ce.norm(a["title"]) for a in found.values() if a["status"] == "open" and a["kind"] == "address"}


def refresh(events):
    """What the calendar says now of the events without a place: an open ask follows its event, and one that has none left is let go."""
    ce = enrich()
    with asks() as found:
        for a in found.values():
            if a["status"] != "open" or a["kind"] != "address":
                continue
            mine = [e for e in events if ce.norm(e.get("summary", "")) == ce.norm(a["title"])]
            if mine:
                a["start"], a["until"] = mine[0]["start"]["dateTime"], max((e["end"]["dateTime"] for e in mine), key=ends)
            else:
                a["status"] = "gone"


def add(ref, guess=None):
    """An ask for where an upcoming event is, once per title. `ref`: the job's name for it, or its title."""
    ce = enrich()
    state = ce.load_state()
    title = state["refs"].get(ref, ref)
    now = dt.datetime.now(dt.timezone.utc)
    events = [e for e in ce.fetch(ce.service(), now, now + dt.timedelta(days=ce.WINDOW_DAYS))
              if ce.norm(e.get("summary", "")) == ce.norm(title) and ce.needs_place(e)]
    if not events:
        raise SystemExit("no upcoming event without an address has that title")
    home = ce.private("home_address")
    guess = plain(guess, 120) if guess else None
    if guess and (is_home(guess, home) or guess in (AT_HOME, NO_ADDRESS)):
        guess = None
    start, until = events[0]["start"]["dateTime"], max((e["end"]["dateTime"] for e in events), key=ends)
    with asks() as found:
        had = next((a for a in found.values() if a["status"] == "open" and a["kind"] == "address" and ce.norm(a["title"]) == ce.norm(title)), None)
        if had:
            had.update(start=start, until=until)
            return had["id"]
        ident = secrets.token_hex(5)
        found[ident] = {"id": ident, "kind": "address", "title": events[0].get("summary", ""), "start": start, "until": until,
                        "guess": guess, "status": "open", "shown": False}
    ce.log([f"asked: {title} ({start[:10]})"])
    return ident


# --- the week's dinners ---

def has_dinners(sunday):
    with asks() as found:
        return any(a["kind"] == "dinners" and a["sunday"] == sunday for a in found.values())


def open_dinners():
    with asks() as found:
        return next((a["id"] for a in found.values() if a["kind"] == "dinners" and a["status"] == "open"), None)


def drop_dinners():
    with asks() as found:
        for a in found.values():
            if a["kind"] == "dinners" and a["status"] == "open":
                a["status"] = "gone"


def add_dinners(sunday, text, last):
    """The card of one Sunday, once; the one before is settled. `last`: the dates of last week that are on it."""
    with asks() as found:
        if any(a["kind"] == "dinners" and a["sunday"] == sunday for a in found.values()):
            return
        for a in found.values():
            if a["kind"] == "dinners" and a["status"] == "open":
                a["status"] = "gone"
        ident = secrets.token_hex(5)
        found[ident] = {"id": ident, "kind": "dinners", "title": "Dinners", "sunday": sunday, "text": text, "last": last, "status": "open", "shown": True}
    return ident


# --- asks about a task ---

def today():
    return dt_now.now(todoist().wn.TZ).date()


def read_task(ops, tid):
    """The task, or None when it is done or gone."""
    try:
        t = ops.wn.http(f"{ops.wn.TODOIST}/tasks/{tid}", ops.wn.key())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    return None if t.get("checked") or t.get("is_deleted") else t


def snapshot(t):
    """What an answer was given about: with anything else it is not carried out."""
    return {"content": t["content"], "description": t.get("description") or "", "labels": sorted(t["labels"]), "project": t["project_id"],
            "parent": t.get("parent_id"), "due": (t.get("due") or {}).get("date"), "deadline": (t.get("deadline") or {}).get("date")}


def old_ones(tasks):
    """The tasks that are old, oldest first. `tasks`: every open one."""
    ops, parents = todoist(), {t.get("parent_id") for t in tasks}
    cleanup = {i["id"] for i in reviewlib().load().get("cleanup", {}).get("items", []) if i["status"] == "open"}
    now = today()
    return sorted((t for t in tasks if t["id"] not in parents and t["id"] not in cleanup and is_old(ops, t, now)), key=lambda t: t["added_at"])


def is_old(ops, t, now):
    wn, added = ops.wn, t.get("added_at", "")[:10]
    return bool(added) and not (t.get("due") or t.get("deadline") or t.get("parent_id") or NOT_OLD & set(t["labels"]) or wn.is_request(t)
                                or wn.EMPLOYER in t["labels"] or wn.AREAS.get(t["project_id"]) == "work"
                                or added == PILE or (now - dt.date.fromisoformat(added)).days <= OLD_DAYS)


def add_task(kind, t):
    """An ask about this task -> its id. None: an old one that was asked about lately."""
    ops, now = todoist(), today().isoformat()
    with asks() as found:
        mine = [a for a in found.values() if a.get("task") == t["id"]]
        for a in (a for a in mine if a["status"] == "open"):
            if a["kind"] == kind and (kind == "old" or a["deadline"] == t["deadline"]["date"]):
                return a["id"]
            if kind == "old":  # its deadline is asked about, which says more
                return None
            a["status"] = "gone"  # about how the task was before this deadline
        if kind == "old" and any(a.get("again", "") > now for a in mine):
            return None
        ident = secrets.token_hex(5)
        found[ident] = new_task_ask(ops, ident, kind, t)
    ops.log("hermes", f"ask `{t['id']}` ({kind})")
    return ident


def new_task_ask(ops, ident, kind, t):
    return {"id": ident, "kind": kind, "task": t["id"], "title": t["content"], "area": ops.wn.AREAS.get(t["project_id"]),
            "added": (t.get("added_at") or "")[:10], "deadline": (t.get("deadline") or {}).get("date"), "was": snapshot(t),
            "status": "open", "shown": False}


def refresh_tasks(tasks):
    """What Todoist says now: an ask whose task is done, gone or no longer what it asks about is let go. `tasks`: every open one."""
    ops, by_id, now = todoist(), {t["id"]: t for t in tasks}, today()
    parents = {t.get("parent_id") for t in tasks}
    with asks() as found:
        for a in found.values():
            if a["status"] == "open" and a["kind"] == "double":
                both = [by_id.get(i) for i in a["pair"]]
                if not all(both) or {t["id"]: snapshot(t) for t in both} != a["was"] and not both_doubles(ops, *both, parents):
                    a["status"] = "gone"
            if a["status"] != "open" or "task" not in a:
                continue
            t = by_id.get(a["task"])
            moot = not t or a["kind"] == "old" and a["task"] in parents or (snapshot(t) != a["was"] and (
                not is_old(ops, t, now) if a["kind"] == "old" else (t.get("deadline") or {}).get("date") != a["deadline"]))
            if moot:
                a["status"] = "gone"


def still_fits(ops, ask, t):
    return is_old(ops, t, today()) if ask["kind"] == "old" else (t.get("deadline") or {}).get("date") == ask["deadline"]


def month_on(d):
    y, m = divmod(d.month, 12)
    y, m = d.year + y, m + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def arg(**more):
    return types.SimpleNamespace(via="hermes", **more)


def carry_out(ask, choice, found):
    """Do what the button says to the task. -> the line that says what was done. `did` keeps how it was, for `undo`."""
    ops, tid, title = todoist(), ask["task"], shown_title(ask)
    wn, token = ops.wn, ops.wn.key()
    t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
    did = ask.setdefault("did", {})
    did.setdefault("labels", t["labels"])
    if choice == KEEP:
        write(found)
        return f'"{title}" stays. You won\'t be asked about it for {QUIET_DAYS} days.'
    if choice == SOON:
        backlog = "backlog" in t["labels"]
        did.setdefault("backlog", backlog)
        write(found)  # before the task is changed: what was cut off halfway can still be put back
        if did["backlog"]:
            if backlog:
                ops.op_promote_task(f"t{tid}", arg(priority=None, due=None), token, False)
            return f'"{title}" moved from the backlog to your list.'
        did["pinned"] = True
        write(found)
        ops.op_pin(arg(task_id=tid, cmd="pin"), token, False)
        return f'"{title}" is at the top of your list for {ops.PIN_DAYS} days.'
    if choice in (DROP, DONE):
        below, ids = [x for x in wn.open_tasks(token) if x.get("parent_id")], [tid]  # closing a task closes its steps
        for parent in ids:
            ids += [x["id"] for x in below if x["parent_id"] == parent]
        did["closed"] = sorted({*did.get("closed", []), *ids})
        if choice == DROP:
            did["dropped"] = True
        write(found)
        if choice == DROP:
            for i in ids:
                ops.op_label(arg(task_id=i, add=["dropped"], remove=[]), token, False)  # task-completion-sweep.py: not done work
        ops.op_close(arg(task_id=tid), token, False)
        return f'"{title}" is closed and marked as dropped.' if choice == DROP else f'"{title}" is ticked off.'
    new = today() + dt.timedelta(days=7) if choice == WEEK else month_on(today())
    did.setdefault("deadline", (t.get("deadline") or {}).get("date"))
    did.setdefault("due", (t.get("due") or {}).get("date"))
    did.setdefault("rank", ops.load_rank().get(tid, {}))
    did["new"] = new.isoformat()
    write(found)
    ops.op_deadline(arg(task_id=tid, date=new.isoformat(), lead=None), token, False)
    return f'"{title}" now has the deadline {day(new)}.'


def answer_task(ask, words, found):
    """-> the reply. A task changed since it was asked about is left alone."""
    ops = todoist()
    t = read_task(ops, ask["task"])
    if not t:
        ask["status"] = "done"
        return {"ok": True, "words": "The task is done or gone already, so nothing was changed."}
    choice = next((c for c in CHOICES[ask["kind"]] if c.lower() == words.lower()), None)
    steps = choice and ask["kind"] == "old" and any(x.get("parent_id") == t["id"] for x in ops.wn.open_tasks(ops.wn.key()))  # closing it would close those
    if choice and (steps or snapshot(t) != ask["was"]):
        ask["status"] = "done"
        if not steps and still_fits(ops, ask, t):
            again(found, ask, "the task had changed since you were asked", new_task_ask(ops, "", ask["kind"], t))
        return {"ok": False, "words": "The task was changed since you were asked, so nothing was done."}
    if ask["kind"] == "old":
        ask["again"] = quiet_until(dt_now.now(ops.wn.TZ))
    words = carry_out(ask, choice, found) if choice else "Typed words change nothing here: tell the front desk what you want."
    ask["status"] = "done"  # only now: `carry_out` saves the list halfway, and one that was cut off there isn't done
    return {"ok": True, "words": words}


def as_it_is(ask):
    """{"was"} of the task now, so a second try is compared with what the failure left. {} when it can't be read."""
    try:
        if "pair" in ask:
            both = [read_task(todoist(), i) for i in ask["pair"]]
            return {"was": {t["id"]: snapshot(t) for t in both}} if all(both) else {}
        t = read_task(todoist(), ask["task"])
    except Exception:
        return {}
    return {"was": snapshot(t)} if t else {}


def again(found, ask, why, fresh=None):
    """The card comes back: a new ask in place of this one."""
    ident = secrets.token_hex(5)
    found[ident] = {**{k: v for k, v in ask.items() if k not in ("reply", "again", "since")}, **(fresh or {}), "id": ident, "status": "open", "why": why}


def day_and_time(date, zone):
    """A task's date as Todoist takes it back: a day, or a day and a time as the user would type it."""
    if len(date) == 10:
        return date
    at = dt.datetime.fromisoformat(date.replace("Z", "+00:00"))
    return f"{at.astimezone(zone) if at.tzinfo else at:%Y-%m-%d %H:%M}"


def undo_task(ask):
    """Put the task back as it was before the answer, whatever of it was done. What has been changed since by hand stays."""
    ops, did, tid, title = todoist(), ask["did"], ask["task"], shown_title(ask)
    wn, token = ops.wn, ops.wn.key()
    done, left = [], False
    for i in did.get("closed", []):
        ops.op_reopen(arg(task_id=i), token, False)
        if did.get("dropped") and (i != tid or "dropped" not in did["labels"]):
            ops.op_label(arg(task_id=i, add=[], remove=["dropped"]), token, False)
    if "closed" in did:
        done.append("is open again")
    if did.get("backlog") or did.get("pinned") or "new" in did:
        t = wn.http(f"{wn.TODOIST}/tasks/{tid}", token)
        due, deadline = (t.get("due") or {}).get("date"), (t.get("deadline") or {}).get("date")
        if did.get("backlog") and "backlog" not in t["labels"]:
            if due:
                left = True
            else:
                if wn.AREAS.get(t["project_id"]):
                    ops.op_demote(tid, arg(plain=False), token, False)
                else:  # in the Inbox, which has no Backlog section
                    ops.op_label(arg(task_id=tid, add=["backlog"], remove=[]), token, False)
                done.append("is in the backlog again")
        if did.get("pinned") and "pin" in t["labels"]:
            ops.op_pin(arg(task_id=tid, cmd="unpin"), token, False)
            done.append("is no longer pinned")
        if "new" in did and deadline != did["deadline"]:
            if deadline != did["new"]:
                left = True
            else:
                body = {"deadline_date": did["deadline"]}
                ops.set_due(body, day_and_time(did["due"], wn.TZ) if did["due"] else "no date")
                wn.http(f"{wn.TODOIST}/tasks/{tid}", token, body)
                state = ops.load_rank()
                state[tid] = {k: v for k, v in did["rank"].items() if k != "asked"}  # so tonight's run asks again
                ops.save_rank(state)
                ops.log("hermes", f"deadline `{tid}` {title} → {did['deadline']} (undo)")
                done.append("has its old deadline again")
    if done:
        return f'"{title}" {" and ".join(done)}.'
    return f'"{title}" was changed since, so it is left as it is.' if left else f'"{title}" can be asked about again.'


# --- asks about two tasks with the same name ---

def name_words(title):
    """The words of a task's name that tell it apart, plurals made one -> [(word, was it written as a name?)], in order."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
    text = re.sub(r"https?://\S+", " ", text)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    out = []
    for n, raw in enumerate(re.findall(r"[^\W_]+", re.sub(r"['’]", "", text))):
        w = raw.casefold()
        if w in SMALL and w not in ORDERED:
            continue
        if len(w) > 3 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith(("sses", "xes", "zes", "ches", "shes")):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
            w = w[:-1]
        out.append((w, n > 0 and raw[0].isupper()))
    return out


def typing_slip(a, b):
    """Two letters swapped or one doubled in a word of 6 letters or more, one missing in a word of 9. Never another letter for a letter,
    never at either end: Julia and Julie, Maria and Marta, painting and printing are two words."""
    short, long = sorted((a, b), key=len)
    if len(short) < 5 or not (short + long).isalpha() or short[0] != long[0] or short[-1] != long[-1]:
        return False
    if len(short) == len(long):
        off = [i for i in range(len(a)) if a[i] != b[i]]
        return len(a) >= 6 and len(off) == 2 and off[1] == off[0] + 1 and a[off[0]] == b[off[1]] and a[off[1]] == b[off[0]]
    for i in range(1, len(long) - 1):
        if long[:i] + long[i + 1:] == short:
            return len(long) >= (6 if long[i] in (long[i - 1], long[i + 1]) else 9)
    return False


def same_name(a, b):
    """Are these two titles one task's name? Better to miss one than to ask nonsense."""
    links = [set(re.findall(r"https?://[^\s)\]]+", t)) for t in (a, b)]
    x, y = name_words(a), name_words(b)
    if all(links) and links[0] != links[1] or not x or not y:
        return False
    ordered = any(w in ORDERED for w, _ in x + y)
    x, y = ([(w, n) for w, n in found if w not in SMALL] for found in (x, y))
    if len(x) != len(y):
        return False
    if ordered:
        odd = [(p, q) for p, q in zip(x, y) if p[0] != q[0]]
    else:
        left, right = list(x), list(y)
        for p in x:
            q = next((q for q in right if q[0] == p[0]), None)
            if q:
                left.remove(p), right.remove(q)
        odd = list(zip(left, right))
    if not odd:
        return True
    (p, named), (q, named_too) = odd[0]
    return len(odd) == 1 and not (named or named_too) and typing_slip(p, q)


def name_inside(a, b):
    """Is one title's name, as a run of words, inside the other's? One word is inside too many names to say anything."""
    links = [set(re.findall(r"https?://[^\s)\]]+", t)) for t in (a, b)]
    if all(links) and links[0] != links[1]:
        return False
    short, long = sorted(([w for w, _ in name_words(t) if w not in SMALL] for t in (a, b)), key=len)
    return 1 < len(short) < len(long) and any(long[i:i + len(short)] == short for i in range(len(long) - len(short) + 1))


def may_be_double(ops, t):
    """Not a repeating task, a sub-task, a work task, a family request or one of MADE (the old-task cards' private rules)."""
    wn, labels = ops.wn, set(t["labels"])
    return not ((t.get("due") or {}).get("is_recurring") or t.get("parent_id") or re.search(r"\bcadence:", t.get("description") or "", re.I) or wn.is_request(t)
                or MADE & labels or wn.EMPLOYER in labels or wn.AREAS.get(t["project_id"]) == "work")


def both_doubles(ops, a, b, parents):
    """`parents`: the ids that have sub-tasks; closing one of those would close them."""
    return bool(may_be_double(ops, a) and may_be_double(ops, b) and a["id"] not in parents and b["id"] not in parents
                and (same_name(a["content"], b["content"]) or name_inside(a["content"], b["content"])))


def doubles(tasks):
    """The pairs of open tasks that look like one, the older task first. `tasks`: every open one, backlog included."""
    ops, parents = todoist(), {t.get("parent_id") for t in tasks}
    mine = sorted((t for t in tasks if may_be_double(ops, t)), key=lambda t: (t.get("added_at") or "", t["id"]))
    return [(a, b) for n, a in enumerate(mine) for b in mine[n + 1:] if both_doubles(ops, a, b, parents)]


def double_side(ops, t):
    return {"title": t["content"], "area": ops.wn.AREAS.get(t["project_id"]), "added": (t.get("added_at") or "")[:10],
            "due": (t.get("due") or {}).get("date"), "deadline": (t.get("deadline") or {}).get("date"),
            "backlog": "backlog" in t["labels"], "comments": bool(t.get("note_count"))}


def new_double_ask(ops, ident, a, b):
    return {"id": ident, "kind": "double", "pair": [a["id"], b["id"]], "title": a["content"], "sides": [double_side(ops, a), double_side(ops, b)],
            "added": (a.get("added_at") or "")[:10], "was": {t["id"]: snapshot(t) for t in (a, b)}, "status": "open", "shown": False}


def add_double(a, b):
    """An ask about these two -> its id. None: one of them is on a card already, or the pair was asked about lately."""
    ops, now, pair = todoist(), today().isoformat(), {a["id"], b["id"]}
    with asks() as found:
        for x in found.values():
            if x["kind"] != "double":
                continue
            if set(x["pair"]) == pair and (x["status"] == "open" or x.get("again", "") > now):
                return x["id"] if x["status"] == "open" else None
            if x["status"] == "open" and pair & set(x["pair"]):
                return None
        ident = secrets.token_hex(5)
        found[ident] = new_double_ask(ops, ident, a, b)
    ops.log("hermes", f"ask `{a['id']}` `{b['id']}` (double)")
    return ident


def pick_doubles(tasks):
    for a, b in doubles(tasks):
        add_double(a, b)


def shown_date(value):
    return day(dt.date.fromisoformat(day_and_time(value, todoist().wn.TZ)[:10]))


def public_double(ask, now):
    parts, extra = [], []
    for nth, s in zip(("First", "Second"), ask["sides"]):
        facts = [s["area"].capitalize()] if s["area"] else []
        facts.append(f"added {(now.date() - dt.date.fromisoformat(s['added'])).days} days ago")
        facts.append(f"due {shown_date(s['due'])}" if s["due"] else "no date")
        if s["deadline"]:
            facts.append(f"deadline {shown_date(s['deadline'])}")
        if s["backlog"]:
            facts.append("in the backlog")
        parts.append(f'{nth}: "{plain(s["title"], 80) or "(no title)"}" ({", ".join(facts)}).')
        if s["comments"]:
            extra.append(f" The {nth.lower()} has comments, which stay on it.")
        if len(s["due"] or "") > 10:
            extra.append(f" The {nth.lower()} has a time: a reminder on it doesn't move.")
    text = f'**The same task twice?** {" ".join(parts)} Closing one moves its notes, link and date to the other.{"".join(extra)}'
    if ask.get("why"):
        text += f" Last time {ask['why']}."
    return {"id": ask["id"], "kind": "double", "text": text, "choices": CHOICES["double"], "only_buttons": True}


def close_double(ask, gone, kept, found):
    """Close `gone` (a task) as a double of `kept`, after giving `kept` what only `gone` had. -> the line that says what was done."""
    ops = todoist()
    wn, token = ops.wn, ops.wn.key()
    notes, old = gone.get("description") or "", kept.get("description") or ""
    words = [old] + ([notes] if notes.strip() and notes.strip() not in old else [])
    for link in re.findall(r"https?://[^\s)\]]+", gone["content"]):
        if not any(link in text for text in [*words, kept["content"]]):
            words.append(link)
    description = "\n\n".join(w for w in words if w)
    body, given, moved, stays = {}, {}, [], []
    if description != old:
        body["description"] = description
        moved.append("notes and links")
    due, deadline = (gone.get("due") or {}).get("date"), (gone.get("deadline") or {}).get("date")
    had_due, had_deadline = (kept.get("due") or {}).get("date"), (kept.get("deadline") or {}).get("date")
    if due and not had_due:
        ops.set_due(body, day_and_time(due, wn.TZ))
        given["due"] = due
        moved.append("date")
    elif due and due != had_due:
        stays.append(f"due {shown_date(due)}")
    if deadline and not had_deadline:
        body["deadline_date"] = given["deadline"] = deadline
        moved.append("deadline")
    elif deadline and deadline != had_deadline:
        stays.append(f"deadline {shown_date(deadline)}")
    dated = "deadline_date" in body or "due_date" in body or "due_string" in body
    did = ask["did"] = {"closed": gone["id"], "kept": kept["id"], "labels": gone["labels"], "old": old, "new": description,
                        "promoted": dated and "backlog" in kept["labels"], **given}
    write(found)  # before a task is changed: what was cut off halfway can still be put back
    if did["promoted"]:  # a task with a date is never in the backlog
        ops.op_promote_task(f"t{kept['id']}", arg(priority=None, due=None), token, False)
    if body:
        after = wn.http(f"{wn.TODOIST}/tasks/{kept['id']}", token, body)
        if "date" in moved:
            did["due"] = (after.get("due") or {}).get("date")  # a time comes back in Todoist's own form
        write(found)
        ops.log("hermes", f"edit `{kept['id']}` from its double `{gone['id']}` ({', '.join(body)})")
    ops.op_label(arg(task_id=gone["id"], add=["dropped"], remove=[]), token, False)  # task-completion-sweep.py: not done work
    ops.op_close(arg(task_id=gone["id"]), token, False)
    said = f'"{plain(gone["content"], 80)}" is closed as a double.'
    if moved:
        said += f' Its {" and ".join(moved)} went to the other.'
    if stays:
        said += f' The other keeps its own date, so this is only on the closed one: {", ".join(stays)}.'
    if gone.get("note_count"):
        said += " Its comments stay on the closed one."
    return said


def undo_double(ask):
    """Open the closed one and take back what the other was given. What has been changed since by hand stays."""
    ops, did, title = todoist(), ask["did"], shown_title(ask)
    if did.get("both"):
        return f'"{title}" and its double can be asked about again.'
    wn, token = ops.wn, ops.wn.key()
    gone, done = did["closed"], []
    if not read_task(ops, gone):
        ops.op_reopen(arg(task_id=gone), token, False)
        done.append("The closed one is open again")
    if "dropped" not in did["labels"]:
        ops.op_label(arg(task_id=gone, add=[], remove=["dropped"]), token, False)
    kept = read_task(ops, did["kept"])
    if kept:
        body = {}
        if did["new"] != did["old"] and (kept.get("description") or "") == did["new"]:
            body["description"] = did["old"]
        due, deadline = (kept.get("due") or {}).get("date"), (kept.get("deadline") or {}).get("date")
        if did.get("due") and due == did["due"]:
            body["due_string"] = "no date"
            due = None
        if did.get("deadline") and deadline == did["deadline"]:
            body["deadline_date"] = deadline = None
        if body:
            wn.http(f"{wn.TODOIST}/tasks/{kept['id']}", token, body)
            done.append("the other is as it was")
        if did["promoted"] and "backlog" not in kept["labels"] and not due and not deadline:
            if wn.AREAS.get(kept["project_id"]):
                ops.op_demote(kept["id"], arg(plain=False), token, False)
            else:  # in the Inbox, which has no Backlog section
                ops.op_label(arg(task_id=kept["id"], add=["backlog"], remove=[]), token, False)
    return f'"{title}": {" and ".join(done)}.' if done else f'"{title}" can be asked about again.'


def answer_double(ask, words, found):
    """-> the reply. Two tasks of which one is done or changed are left alone."""
    ops = todoist()
    a, b = (read_task(ops, i) for i in ask["pair"])
    if not a or not b:
        ask["status"] = "done"
        return {"ok": True, "words": "One of the two is done or gone already, so nothing was changed."}
    choice = next((c for c in CHOICES["double"] if c.lower() == words.lower()), None)
    if not choice:
        ask["status"] = "done"
        return {"ok": True, "words": "Typed words change nothing here: tell the front desk what you want."}
    parents = {t.get("parent_id") for t in ops.wn.open_tasks(ops.wn.key())}
    if choice != BOTH and (a["id"] in parents or b["id"] in parents or {t["id"]: snapshot(t) for t in (a, b)} != ask["was"]):
        ask["status"] = "done"
        if both_doubles(ops, a, b, parents):
            again(found, ask, "one of them had changed since you were asked", new_double_ask(ops, "", a, b))
        return {"ok": False, "words": "A task was changed since you were asked, so nothing was done."}
    ask["again"] = quiet_until(dt_now.now(ops.wn.TZ))
    if ask.get("did"):  # a second try: what the first one got done comes off, then this choice is carried out whole
        undo_double(ask)
        del ask["did"]
        a, b = (read_task(ops, i) for i in ask["pair"])
    if choice == BOTH:
        ask["did"] = {"both": True}
        words = f"Both stay. You won't be asked about the two for {QUIET_DAYS} days."
    else:
        words = close_double(ask, *((a, b) if choice == FIRST else (b, a)), found)
    ask["status"] = "done"
    return {"ok": True, "words": words}


# --- asks about an email rule ---

def fits(addr, words, sender, subject):
    """Would a rule for this sender and these words catch this mail? As reviewlib.match_rule reads it."""
    return parseaddr(sender)[1].lower() == addr and words.lower() in triage().subject_of({"subject": subject}).lower()


def same_rule(rule, addr, words):
    return (rule["addr"], (rule.get("subject_contains") or "").lower()) == (addr, words.lower())


def add_rule(mid, action, words):
    """An ask for a yes to "this sender, these words in the subject" -> its id. The sender is taken from the real mail `mid`."""
    words = one_line(words, 80)
    if action not in RULE_HEADS:
        raise SystemExit("a rule from a card can only archive, keep or task")
    if sum(c.isalnum() for c in words) < 3:
        raise SystemExit("the words need at least 3 letters")
    if not re.fullmatch(r"[0-9A-Za-z_-]+", mid):
        raise SystemExit("that is no mail id")
    gmail = triage().gmail
    head = {h["name"].lower(): h["value"] for h in gmail.headers(gmail.service(), mid, ["From", "Subject"])["payload"]["headers"]}
    addr, subject = parseaddr(head.get("from", ""))[1].lower(), triage().subject_of({"subject": head.get("subject", "")})
    if not re.fullmatch(r'[^\s@"(){}<>]+@[^\s@"(){}<>]+', addr):
        raise SystemExit("that mail has no sender address")
    if words.lower() not in subject.lower():
        raise SystemExit("those words are not in that mail's subject")
    if any(same_rule(r, addr, words) for r in reviewlib().load_rules()):
        raise SystemExit("there is a rule for that sender and those words already")
    now = dt_now.now(dt.timezone.utc)
    count = sum(fits(addr, words, m["from"], m["subject"]) for m in gmail.search(f"from:{addr} newer_than:30d", 200, 300))
    with asks() as found:
        mine = [a for a in found.values() if a["kind"] == "rule" and a["addr"] == addr]
        low = words.lower()
        if any(a.get("no") and (low in a["title"].lower() or a["title"].lower() in low) for a in mine):
            raise SystemExit("not asked: the user said No to that")
        mine = [a for a in mine if a["title"].lower() == low]
        had = next((a for a in mine if a["status"] == "open"), None)
        if had:
            return had["id"]
        if any(a.get("again", "") > now.date().isoformat() for a in mine):
            raise SystemExit("not asked: it was asked lately and not answered")
        ident = secrets.token_hex(5)
        found[ident] = {"id": ident, "kind": "rule", "addr": addr, "title": words, "action": action, "subject": subject,
                        "count": count, "added": now.isoformat(), "status": "open", "shown": False}
    return ident


def answer_rule(ask, words, found):
    """-> the reply."""
    choice, about = words.lower(), f'"{shown_title(ask)}" from {shown_addr(ask)}'
    if choice == NO.lower():
        ask["no"], ask["did"] = True, {"no": True}
        return {"ok": True, "words": f"No rule, and you won't be asked about {about} again."}
    if choice != YES.lower():
        return {"ok": True, "words": "Typed words change nothing here: tell the front desk what you want."}
    reviews = reviewlib()
    did = ask.setdefault("did", {"rule": secrets.token_hex(3)})
    write(found)  # before the rule is saved: one that was cut off there is known as this answer's own, and can be taken off
    rule = {"id": did["rule"], "addr": ask["addr"], "subject_contains": ask["title"], "bucket": reviews.BUCKET[ask["action"]],
            "added": reviews.now(), "example": ask["subject"], "dated": True}
    with reviews.locked():
        rules = reviews.load_rules()
        had = next((r for r in rules if same_rule(r, ask["addr"], ask["title"])), None)
        if not had:
            reviews.save_rules([*rules, rule])
    if had and had["id"] != did["rule"]:
        del ask["did"]
        return {"ok": True, "words": "There is a rule for that by now, so nothing was changed."}
    return {"ok": True, "words": f"Saved: mail with {about} {RULE_DOES[ask['action']]} from the next mail run on, also when it has a date."}


def undo_rule(ask):
    if ask["did"].get("no"):
        ask.pop("no", None)
        return f'"{shown_title(ask)}" can be proposed again.'
    try:
        reviewlib().remove_rule(ask["did"]["rule"])
    except ValueError as e:
        if not str(e).startswith("no rule"):
            raise
        return f'The rule for "{shown_title(ask)}" is removed already.'
    return f'The rule for "{shown_title(ask)}" from {shown_addr(ask)} is removed.'


# --- answers ---

def settle_address(ask, words, found):
    """Do what the answer says. -> the line that says what was done."""
    ce = enrich()
    title, key = shown_title(ask), ce.norm(ask["title"])
    state = ce.load_state()
    words = next((b for b in buttons(ask) if b.lower() == words.lower()), words)
    if words == NO_ADDRESS:
        if key not in state["skip"]:
            state["skip"].append(key)
        ask["did"] = {"skip": key}
        ce.save_state(state)
        ce.log([f"skip: {ask['title']} (no address needed)"])
        return f'"{title}" won\'t be asked about again.'
    home = ce.private("home_address")
    place = home if words == AT_HOME else one_line(words, 200)
    did = ask.setdefault("did", {})
    did.update(place=place, title=key)
    n = 0
    svc = ce.service()
    for e in ce.without_place(svc, ask["title"], AHEAD_DAYS):
        did.setdefault("filled", [])
        if ce.key(e) not in did["filled"]:
            did["filled"].append(ce.key(e))
        write(found)  # before the calendar is written: what was cut off halfway can still be put back
        ce.patch(svc, e, place)
        n += 1
    n = len(did.get("filled", []))
    state = ce.load_state()  # again: the calendar takes a while, and the job may have saved something
    state["known"][key] = place
    ce.save_state(state)
    ce.log([f"set: {ask['title']} → {place} ({n} event{'s' if n != 1 else ''} updated)"])
    shown = "home" if is_home(place, home) else place
    if not n:
        return f'Remembered: "{title}" is at {shown}. No upcoming event needed it.'
    return f'"{title}" is at {shown}: added to {n} event{"s" if n != 1 else ""}.'


def answer(ident, words):
    """{"ok", "words"}. The same ID again gets the same, and nothing is done twice."""
    words = words.strip()
    with asks() as found:
        ask = found.get(ident)
        if not ask:
            return {"ok": True, "words": "That question is gone, so nothing was changed."}
        if ask.get("reply"):
            return ask["reply"]
        if ask["status"] != "open":
            return {"ok": True, "words": "The event is over or has a place already, so nothing was changed." if ask["kind"] == "address"
                    else "That question isn't asked any more, so nothing was changed."}
        try:
            if not words:
                raise ValueError("the answer is empty")
            if ask["kind"] == "address":
                ask["reply"] = {"ok": True, "words": settle_address(ask, words, found)}
                ask["status"] = "done"
            elif ask["kind"] == "dinners":
                ask["reply"] = meals().answer(ask, words)
                ask["status"] = "done"
                if not ask["reply"]["ok"]:
                    again(found, ask, ask["reply"]["words"])
            elif ask["kind"] == "rule":
                ask["reply"] = answer_rule(ask, words, found)
                ask["status"] = "done"
            elif ask["kind"] == "double":
                ask["reply"] = answer_double(ask, words, found)
            else:
                ask["reply"] = answer_task(ask, words, found)
            ask["answered"] = dt.datetime.now(dt.timezone.utc).timestamp()
        except (Exception, SystemExit) as e:  # its type only: what it says could hold anything
            if ask["kind"] == "address":
                why = f"the calendar didn't take it ({type(e).__name__})"
                back = why
            elif ask["kind"] == "dinners":
                why = f"it couldn't be written ({type(e).__name__})"
                back = why
            elif ask["kind"] == "rule":
                why = f"the rule couldn't be saved ({type(e).__name__})"
                back = why
            else:
                why = f"Todoist didn't take it ({type(e).__name__})"
                back = f"it couldn't be done: {why}"
                ask["answered"] = dt.datetime.now(dt.timezone.utc).timestamp()
                ask.pop("again", None)
            ask["reply"], ask["status"] = {"ok": False, "words": why}, "failed"
            again(found, ask, back, as_it_is(ask) if "task" in ask or "pair" in ask else None)
        return ask["reply"]


def undo(ref):
    """Put back what the answer to this ask did: by its ID, or the newest one of this title."""
    ce = enrich()
    with asks() as found:
        done = [a for a in found.values() if a.get("did") and a["status"] != "undone"
                and (ref in (a["id"], a.get("task"), *a.get("pair", ())) or ce.norm(a["title"]) == ce.norm(ref))]
        if not done:
            return "nothing to undo for that"
        ask = max(done, key=lambda a: a.get("answered", 0))
        if ask["kind"] == "rule":
            words = undo_rule(ask)
            for a in found.values():  # a failed one and its second try share what was done
                if a["kind"] == "rule" and "rule" in ask["did"] and a.get("did") == ask["did"] and a is not ask:  # every No's `did` is the same
                    a["status"] = "undone" if a["status"] != "open" else a["status"]
                    a.pop("did")
            ask["status"] = "undone"
            ask.pop("did")
            return words
        if ask["kind"] == "dinners":
            words = meals().undo(ask)
            for a in found.values():  # a failed one and its second try share what was done
                if a["kind"] == "dinners" and a["sunday"] == ask["sunday"] and a.get("did"):
                    a["status"] = "undone" if a["status"] != "open" else a["status"]
                    a.pop("did")
            return words
        if ask["kind"] == "double":
            words = undo_double(ask)
            for a in found.values():  # a failed one and its second try share what was done
                if a.get("pair") == ask["pair"]:
                    a["status"] = "undone" if a["status"] != "open" else a["status"]
                    a.pop("did", None)
                    a.pop("again", None)
            return words
        if ask["kind"] != "address":
            words = undo_task(ask)
            for a in found.values():  # a failed one and its second try share what was done
                if a.get("task") == ask["task"]:
                    a["status"] = "undone" if a["status"] != "open" else a["status"]
                    a.pop("did", None)
                    a.pop("again", None)
            return words
        did, state = ask["did"], ce.load_state()
        cleared = 0
        if "skip" in did:
            state["skip"] = [t for t in state["skip"] if t != did["skip"]]
        else:
            if did.get("filled"):
                svc = ce.service()
                for eid in did["filled"]:
                    e = svc.events().get(calendarId="primary", eventId=eid).execute()
                    if e.get("location") == did["place"] and e.get("status") != "cancelled":  # a deleted one is still given, as cancelled
                        ce.patch(svc, {"id": eid}, "")
                        cleared += 1
            if state["known"].get(did["title"]) == did["place"]:
                del state["known"][did["title"]]
        ce.save_state(state)
        for a in found.values():  # a failed one and its second try share what was done
            if a["kind"] == "address" and a.get("did") and ce.norm(a["title"]) == ce.norm(ask["title"]):
                a["status"] = "undone" if a["status"] != "open" else a["status"]
                a.pop("did", None)
        ce.log([f"undo: {ask['title']} ({cleared} event{'s' if cleared != 1 else ''} cleared)"])
        return f'"{shown_title(ask)}" is undone: {cleared} event{"s" if cleared != 1 else ""} cleared, and the title is forgotten.'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("kind", choices=ORDER)
    a.add_argument("ref")
    a.add_argument("action", nargs="?")
    a.add_argument("--guess")
    sub.add_parser("open")
    sub.add_parser("answer").add_argument("id")
    sub.add_parser("undo").add_argument("ref")
    args = ap.parse_args()
    if args.cmd == "add" and args.kind == "rule":
        print(add_rule(args.ref, args.action, sys.stdin.read()))
    elif args.cmd == "add" and args.kind != "address":
        t = read_task(todoist(), args.ref.removeprefix("t"))
        if not t:
            raise SystemExit("no open task has that id")
        if args.kind == "deadline" and not t.get("deadline"):
            raise SystemExit("that task has no deadline")
        print(add_task(args.kind, t) or "not asked: it was asked about lately")
    elif args.cmd == "add":
        print(add(args.ref, args.guess))
    elif args.cmd == "open":
        print(json.dumps(open_list(), ensure_ascii=False))
    elif args.cmd == "answer":
        print(json.dumps(answer(args.id, sys.stdin.read()), ensure_ascii=False))
    else:
        print(undo(args.ref))
    return 0


if __name__ == "__main__":
    sys.exit(main())
