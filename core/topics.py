"""Topics and the sessions on them, from two kinds of line in the record:

`topic`    what is said of one topic, by its random id `topic`. `do`: new (its name, title, about, project), describe (`text`: what it is,
           two to four sentences; the newest counts), rename (a new `title`; the name stays), note, for (the task it is for),
           made (a task it made for the person), item (something of a source, such as a pull request, by its id `ref` and nothing else; `is` off: not any more), done, reopen, words (plain words for a report made without them), steps (those of one `note`,
           each with an id of its own; without a note it is Plan), step (a correction: this one `is` done or open), blocked (why, `on` which topic,
           `until` when; with none of them it no longer is; `is` over: an end it reached by itself, which holds), order (a number, the lowest first),
           queue (of no topic: this `project`'s queue is its topics' order from now on, not its index), unqueue (its index counts again),
           seen (the user looked at its page: what came before that is no longer new), put (a message said on no topic, named by `report`,
           is shown on this topic's page; it changes nothing of where the topic stands), room (handed over for when there is room: `core/room.py`),
           start (Start was pressed where there is no front desk: it waits for its turn, began, failed or was taken back: `core/starts.py`),
           ok (the user signed it off as it is finished now; `is` off: they took that back), result (`text`: what came out, in one sentence, and
           `see`: how to see it; the front desk's, once it is live), picture (the mock-up as it was at the user's yes: `file`, a copy that never changes,
           `words`, and `there` if the server has it too; of the plan's `card` and its `page`, or of neither if it was kept by hand; `why` instead of a
           `file`: it couldn't be kept, and isn't tried again). A `reopen` with a `report` is the user's Not right: that message has the words.
`session`  how one session stood when somebody looked, written on a change only. The newest line says it all, its topic's id included,
           and the step it is on and since when (`joined`).

A private one's words (a topic's name, title, about and note names, a private item's id, a session's name) are in `private.jsonl`, not in the record.
Whose turn it is, what is left and what came out are kept nowhere: `listed` works them out each time, and `glance` which steps are done and
where each topic stands. Nothing here reads anything: the lines and whatever else is needed are handed in."""
import datetime
import re

from core import answers, buttons, pace, room, said, starts
from core.cards import gist
from core.talks import READ, brief_old, first, iso, marked, reads, talked  # noqa: F401

TAKES = 10 * 60  # seconds the front desk may need to take an answer: until then All projects doesn't list its topic as stopped
IDLE = 30 * 60  # seconds a session may sit with nothing asked before its topic counts as stopped
KEPT = 7 * 86400  # a result nobody touches for this long is done
ALIVE = ("works", "waits", "idle")  # a session's states that have a process; the others are ended and paused
# a list's groups, the most pressing first, by the key a row has as `list`: the words of `GROUPS`. ("stopped" is the key saved views have for what is
# with the desk.) "idea" is only a line's words
STANDS = {"needs": "Needs you", "stopped": "With the desk", "works": "Working now", "planned": "Planned", "blocked": "Waiting", "idea": "No plan yet",
          "done": "Done"}
LISTED = {"you": "needs", "desk": "stopped", "runs": "works", "planned": "planned", "waits": "blocked", "done": "done"}  # `group` of a row -> its `list`
OPEN = ("needs", "stopped", "works")  # what a page shows open; of every other state one line with its number, until it is pressed
BUILDERS = ("impl", "task", "unattended", "hand", "deploy", "publish")  # whose "nothing is left" finishes a topic: who builds it or puts it live
LOOKERS = ("review", "docs")  # beginning on a topic, they open nothing that was finished
LATELY = 7 * 86400  # a session on no topic stays in its project's list this long after it ended
ANSWER_WAIT, NEEDS = said.ANSWER_WAIT, said.NEEDS
TOLD_LAST = 6  # the things last said in a topic that the answering run is told


def title_of(name):
    return name.replace("-", " ").capitalize()


def fold(lines):
    """({name: what the record says of the topic}, {report id: its plain words}). `lines`: the `topic` lines with their words, in order."""
    by_id, words = {}, {}
    for e in lines:
        ident, do, at = e["topic"], e["do"], e["at"]
        if do == "new":
            name = e.get("name")
            if name and ident not in by_id:
                by_id[ident] = {"id": ident, "name": name, "title": e.get("title") or title_of(name), "about": e.get("about") or "",
                                "description": "", "project": e.get("project"), "tasks": [], "for": None, "notes": [], "done": 0, "at": at, "moved": False,
                                "made": at, "reopened": 0, "put_off": 0, "let_go": 0, "plans": {}, "filed": 0, "fixes": {}, "blocked": None, "order": None, "room": None, "start": None,
                                "ok": 0, "result": None, "wrong": None, "pictures": {}, "items": [], "hand_offs": {},
                                "private": bool(e.get("private")), "by": e.get("by"), "from_before": bool(e.get("moved")), "hand": bool(e.get("hand"))}
            continue
        if do == "words":
            words[e.get("report")] = {k: e.get(k) for k in ("result", "left", "private", "moved")}
        t = by_id.get(ident)
        if not t:
            continue
        if do == "rename" and e.get("title"):
            t["title"] = e["title"]
        if do == "describe":
            t["description"] = e.get("text") or ""
            t["described"] = e.get("by")
            t["hush"] = bool(e.get("private")) and not e.get("moved")  # by a private session, on a topic that may be ordinary
        if do == "note" and e.get("note") and e["note"] not in t["notes"]:
            t["notes"].append(e["note"])
        if do == "item" and e.get("ref"):
            there = next((i for i in t["items"] if i["ref"] == e["ref"]), None)
            if e.get("is") == "off":
                t["items"] = [i for i in t["items"] if i is not there]
            elif there:
                there["private"] = there["private"] or bool(e.get("private"))
            else:
                t["items"].append({"ref": e["ref"], "private": bool(e.get("private")), "by": e.get("by")})
        if do in ("for", "made") and e.get("todo"):
            if e["todo"] not in t["tasks"]:
                t["tasks"].append(e["todo"])
            if do == "for":
                t["for"] = e["todo"]
        if do in ("done", "reopen"):
            t["done"], t["at"], t["moved"] = at if do == "done" else 0, at, True  # hanging something on it is no news
            t["reopened"] = at if do == "reopen" else t["reopened"]
            t["wrong"] = e.get("report") if do == "reopen" else None
            t["start"] = None
        if do == "ok":
            t["ok"] = 0 if e.get("is") == "off" else at
        if do == "result":
            t["result"] = e
        if do == "picture":
            t["pictures"][(e["card"], e.get("page")) if e.get("card") else e.get("file")] = e
        if do == "steps":
            t["plans"][e.get("note")] = [{**s, "private": bool(e.get("private")), "moved": bool(e.get("moved")), "mac": bool(e.get("mac"))} for s in e.get("steps") or []]
            t["filed"] = at
        if do == "step":
            t["fixes"][e.get("step")] = at, e.get("is") == "done"
        if do == "blocked" and e.get("is") == "over":
            t["blocked"], t["let_go"] = t["blocked"] and {**t["blocked"], "over": True}, at
        elif do == "blocked":
            t["blocked"] = e if any(e.get(k) for k in ("why", "on", "until", "you")) else None
            t["put_off"] = at if t["blocked"] else t["put_off"]  # stays when it is brought back
            t["let_go"] = t["let_go"] if t["blocked"] else at
            if t["blocked"] and not e.get("on") and t["start"] and t["start"].get("is") != "begun":  # put off since: the press doesn't count any more
                t["start"] = None
        if do == "order":
            t["order"] = e.get("order")
        if do == "hand-off" and e.get("is") == "held":  # `on`: the session's id
            t["hand_offs"].get(e.get("on"), {})["why_not"] = e
        elif do == "hand-off":
            t["hand_offs"][e.get("on")] = {"at": at}
        if do == "room":
            t["room"] = None if e.get("is") == "off" else e
        if do == "start":
            t["start"] = None if e.get("is") == "off" else e
    return {t["name"]: t for t in by_id.values()}, words


def sessions(lines):
    """{session id: its newest line}."""
    return {e["sid"]: e for e in lines}


def turned(lines):
    """{session id: since when it is in the state it is in}: its line is written again for a new title too."""
    out, was = {}, {}
    for e in lines:
        if was.get(e["sid"]) != e["state"]:
            out[e["sid"]], was[e["sid"]] = e["at"], e["state"]
    return out


def state_since(e, turned_at):
    """Since when a session works, or since when an idle one last spoke; {} of one at a question or gone."""
    at = turned_at if e["state"] == "works" else (e.get("last") or turned_at) if e["state"] == "idle" else None
    return {"since": at} if at else {}


def gone(lines):
    """({session id: when it ended, each time}, {session id: (when it was last ended or paused before it came back, which of the two)}). An end that the same process
    came back from was none: a look that didn't see it."""
    ended, back, last = {}, {}, {}
    for e in lines:
        sid, was = e["sid"], last.get(e["sid"])
        if e["state"] == "ended" and not (was and was["state"] == "ended"):
            ended.setdefault(sid, []).append(e["at"])
        elif was and was["state"] not in ALIVE and e["state"] in ALIVE and not was.get("moved"):  # the move wrote every session as ended
            if was["state"] == "ended" and e.get("pid") and e["pid"] == was.get("pid"):
                ended[sid].pop()
            else:
                back[sid] = was["at"], was["state"]
        last[sid] = e
    return ended, back


def held(topic_lines, session_lines, running=()):
    """{task id} of the tasks a session is on: on a topic for the task, and not known to be over or with its process there now (`running`: session
    ids). No agent may take such a task, and it isn't moved to the backlog. From the lines as the record has them, private or not."""
    todo = {e["topic"]: e.get("todo") for e in topic_lines if e["do"] == "for"}
    return {todo[e["topic"]] for sid, e in sessions(session_lines).items()
            if todo.get(e.get("topic")) and not e.get("helper") and (e["state"] in ALIVE or sid in running)}


def on_topics(snapshots, kept):
    """{session id: the name of its topic}."""
    names = {t["id"]: name for name, t in kept.items()}
    return {sid: names[e["topic"]] for sid, e in snapshots.items() if e.get("topic") in names}


def off_topic(snapshots, kept, now):
    """{project label, or None: the sessions on no topic}, those alive and those ended lately, newest first. A helper nobody can open isn't one."""
    topic, out = on_topics(snapshots, kept), {}
    for sid, e in sorted(snapshots.items(), key=lambda x: x[1].get("started") or 0, reverse=True):
        if sid not in topic and not e.get("helper") and (e["state"] in ALIVE or now - e.get("last", 0) < LATELY):
            out.setdefault(e.get("project"), []).append(e)
    return out


def since(e):
    """From when a session is on its topic and step."""
    return e.get("joined") or e.get("started") or 0


def whose(snapshots, kept):
    """What tells the topic of a message. A session put on another topic takes along what it said, but not when it went on to another one itself."""
    topic = on_topics(snapshots, kept)

    def named(m):
        mine = topic.get(m.get("by"))
        return mine if mine and (m["at"] >= since(snapshots[m["by"]]) or not m.get("topic")) else m.get("topic")
    return named


def how_long(seconds):
    n, unit = next((int(seconds // size), unit) for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute"), (0.001, "")) if seconds >= size or not unit)
    return f"{n} {unit}{'' if n == 1 else 's'}" if unit else "a moment"


def one_line(text, most=300):
    """Mail text, safe to type into a terminal and unable to close its own tag. A topic's lines are cut the same way."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069]", " ", str(text or ""))
    return " ".join(text.replace("<", "‹").replace(">", "›").split())[:most]


def entry(sid, e, reported, now):
    """One session as the list needs it, from its newest line. One at work has no last words yet: it is as new as now."""
    started = e.get("started") or 0
    return {"id": sid, "name": e.get("name") or e.get("role") or "session", "project": e.get("project"), "started": started,
            "last": now if e["state"] == "works" else max(started, e.get("last") or 0), "open": e["state"] in ALIVE,
            "status": e.get("status"), "reported": reported}


def listed(now, kept, words, snapshots, items, snoozed, asked, spoken, answered, todos, links, hidden):
    """Every topic and what is under it, newest first. Where one stands is `stands`, not this. `items`, `snoozed`: the cards'. `asked`: {card id: its text}.
    `spoken`: every message. `answered`: the answered questions. `todos`: {task id: an open task}. `hidden(e)`: are a message's words kept
    from who reads this."""
    topic, named = on_topics(snapshots, kept), whose(snapshots, kept)
    iso = lambda at: datetime.datetime.fromtimestamp(at).astimezone().isoformat(timespec="seconds")
    found = {}

    def at(name):
        """The topic's own dict; a name something carries is a topic even if no line ever made it."""
        if name not in found:
            t = kept.get(name) or {"title": title_of(name), "about": "", "project": None, "tasks": [], "notes": [], "done": 0, "at": 0, "moved": False}
            found[name] = {**t, "name": name, "sessions": [], "cards": [], "came": [], "said": []}
        return found[name]

    for name in kept:
        at(name)
    reported = {m["by"] for m in spoken if m["kind"] == "report"}
    for sid, e in snapshots.items():
        if sid in topic and not e.get("helper"):
            at(topic[sid])["sessions"].append(entry(sid, e, sid in reported, now))
    for i in items:
        if i.get("topic") and i["kind"] != "closed" and (i["needs"] or i["waits_for_reply"]):
            at(i["topic"])["cards"].append({"id": i["id"], "kind": i["kind"], "text": i["text"] if i["kind"] in ("question", "plan") else i["title"],
                                            "needs": i["needs"], "waits_for_reply": i["waits_for_reply"], **({"at": i["at"]} if i.get("at") else {})})
    for i in snoozed:  # put off: open, but not the person's turn now
        name = i.get("topic") or links.get(i.get("task"))
        if name and not i["id"].startswith("t:"):
            at(name)["cards"].append({"id": i["id"], "kind": "question", "text": asked.get(i["id"], i["title"]), "needs": False, "waits_for_reply": False, "until": i.get("until"), **({"at": i["at"]} if i.get("at") else {})})
    for m in reversed(spoken):  # newest first
        if m["kind"] == "report" and named(m):
            plain = words.get(m["id"]) or m  # the plain words say the same as the report, but may be private where it isn't
            plain = m if hidden(m) or hidden(plain) else plain
            by = (snapshots.get(m["by"]) or {}).get("name") or ""
            at(named(m))["came"].append({"text": plain.get("result") or one_line(m["text"].strip().split("\n")[0]), "left": plain.get("left"), "at": m["at"], "by": by})
        elif m["kind"] == "answer" and m.get("topic"):
            there = any(q["card"]["said"] == m["id"] for q in answered)
            open_still = m["task"] in todos and (m["key"] or "").startswith(m["task"] + ":") and not m["sent"] and not m["over"]
            at(m["topic"])["said"].append({"text": m["text"], "about": m["about"], "at": m["at"], "key": m["key"],
                                           "waits": there or open_still})

    out = []
    for t in found.values():
        t["sessions"].sort(key=lambda e: e["started"])
        t["cards"].sort(key=lambda c: c["kind"] in ("task", "step"))  # what was asked of the person first
        news = max([0, *(e["last"] for e in t["sessions"]), *(m["at"] for m in t["came"] + t["said"])])
        t["at"] = news if news and not t["moved"] else max(news, t["at"])  # when it was made counts only until something happens
        taken = max([0, *(m["at"] for m in t["came"]), *(e["started"] for e in t["sessions"])])  # a later report, or a later session, took it
        for a in t["said"]:
            a["waits"] = a["waits"] and (a["at"] >= taken or not a["at"] and not t["came"])
        worded = next((m for m in t["came"] if m["left"]), None)
        shown = {c["id"] for c in t["cards"]}
        left = ([worded["left"]] if worded and worded is t["came"][0] else []) + [
            todos[i]["title"] for i in t["tasks"] if i in todos and "t:" + i not in shown]
        project = t["project"] or next((e["project"] for e in reversed(t["sessions"]) if e["project"] not in (None, "none")), None)
        out.append({"name": t["name"], "title": t["title"], "about": t["about"], "project": project,
                    "at": iso(t["at"]) if t["at"] else None, "cards": t["cards"], "left": left, "notes": t["notes"], "tasks": t["tasks"],
                    "sessions": [{"id": e["id"], "name": e["name"], "open": e["open"], "status": e["status"]} for e in reversed(t["sessions"])],
                    "came": [{"text": m["text"], "at": iso(m["at"]), "by": m["by"]} for m in t["came"][:5]],
                    "said": [{"text": m["text"], "about": m["about"], "at": iso(m["at"]) if m["at"] else None, "waits": m["waits"]} for m in t["said"][:5]]})
    out.sort(key=lambda t: t["at"] or "", reverse=True)
    return out


# --- steps, and where a topic stands ---------------------
# All of it from the record alone, so that every screen says the same, the phone's too.

CLOSING = ("review", "release", "check")  # the steps behind the chunks, in this order; such a step carries its word as a key
HEADING = re.compile(r"(?mi)^## (?:chunk (\d+)[ \t]*[:.–—-][ \t]*(\S.*?)|(review|release|check)[ \t]*(?::.*)?)[ \t#]*$")
NOTHING = re.compile(r"(?i)\W*(?:nothing|none)(?: is)?(?: left)?\W*")
STUCK, MISSING = re.compile(r"(?i)\W*(?:stuck|blocked (?:on|by))\b"), re.compile(r"(?i)\W*(?:stuck|blocked|missing|needs?|waiting|waits)\b")
YES = re.compile(r"(?i)\s*(?:(?:approved?|yes|ok|okay)(?:,? (?:approved?|go ahead|please|thanks|thank you))*[\s.!]*)")
CHANGE = re.compile(r"(?i)\s*(?:change|no|not|don['’]?t|stop|wait|drop)\b")  # how an answer to a plan begins that isn't a yes
ASKED = re.compile(r"(?s)\. (?:Changes: part \d+, change|Questions: part \d+, ask): .*\Z")  # what an approval adds for what was typed on a plan (core/plan.js)
UNSAID = "It has reported, but no session that builds said that nothing is left"
LOOKED_AT = "It was looked at, and nothing is left to do"


def closing_of(s):
    """Which of the closing steps it is, or None: Plan or a chunk."""
    return next((k for k in CLOSING if s.get(k)), None)


def step_key(s):
    """The word or number a step is called by in a command."""
    return closing_of(s) or str(s["n"] or "plan")


def step_said(s):
    """A step as a wait names it: "step 2", or "review"."""
    key = step_key(s)
    return f"step {key}" if key.isdigit() else key


def closed(steps, names=()):
    """The chunks, then the closing steps: those among them and those `names` adds."""
    return [s for s in steps if not closing_of(s)] + [{"words": k.capitalize(), k: True} for k in CLOSING if k in names or any(s.get(k) for s in steps)]


def headings(text):
    """The steps a plan's note names: `## Chunk N: words`, then Review, Release and Check, those it heads."""
    found = [(m[1], m[2], m[3]) for m in HEADING.finditer(re.sub(r"(?ms)^(```|~~~).*?^\1", "", text or ""))]
    return closed([{"n": int(n), "words": one_line(words, 120)} for n, words, _ in found if n], {word.lower() for *_, word in found if word})


def numbered(plans):
    """The steps of all its plans in order, Plan first as number 0. A chunk keeps the number of its heading, unless it isn't higher than the one before."""
    out, last = [dict(s, n=0) for s in plans.get(None, [])[:1]], 0
    for note, steps in plans.items():
        for s in steps if note is not None else []:
            last = s["n"] if s.get("n", 0) > last else last + 1
            out.append(dict(s, n=last))
    return out


def step_name(s, cover=lambda e, text: text, numbers=False):
    """A screen shows the step's words and the count of steps; a command has its number too, as a session says it."""
    if not s["n"] or closing_of(s):
        return (closing_of(s) or "plan").capitalize()
    return f"Step {s['n']}: {cover(s, s['words'])}" if numbers else cover(s, s["words"])


def is_yes(text, plan=None):
    """Is this answer to a plan a clear yes: only that, or with what the Approve button adds for the plan's `## Choices` (`Approved. Which? Red`)?
    Anything else leaves Plan open and is a question for the front desk: a wrong yes would tick it.
    Changes and questions that went with an Approve button don't take the yes back."""
    text = ASKED.sub("", text or "")
    chosen = ""
    for block in re.split(r"(?m)^### ", "".join(re.findall(r"(?msi)^## Choices[ \t]*$(.*?)(?=^## |\Z)", plan or "")))[1:]:
        question, _, under = block.partition("\n")
        options = [re.sub(r"(?i)\s*\(recommended\)", "", o) for o in re.findall(r"(?m)^[-*][ \t]+(.+?)[ \t]*$", under)]
        chosen += rf"\. {re.escape(question.strip())} (?:{'|'.join(map(re.escape, options))})"
    return bool(YES.fullmatch(text) or chosen and re.fullmatch("approved" + chosen, text, re.I))


def is_stuck(text, result, left):
    """Does this report say that its step isn't done: that it is stuck, or that something is missing?"""
    return bool(STUCK.match(text or "") or STUCK.match(result or "") or MISSING.match(left or ""))


OPTIONAL = re.compile(r"(?i)\W*(only )?(optional(ly)?|nice to have)\b")  # a report's "left" that begins so asks for nothing
DONE_ASKED = "This looks done. Close it?"


def leaves(m):
    """Does this report say that something is left? One without `left` says nothing about it."""
    return bool(m.get("unfinished") or m["left"] and not NOTHING.fullmatch(m["left"]))


def at_it(e):
    """Is this session there, and not only reopened to look?"""
    return e["state"] in ALIVE and not e["reopened"]


def ticked(s, t, on, begun, reports, ended, plan):
    """When a step was done, or None. The newest word on it counts: a report of the session that carried it, once that has ended and no other is
    on the step; a session that begins on it, also one that went on to another since; a correction. Plan is done by a yes to the last plan filed,
    never by a report, and opened by its last session only while that is there or if it ended without a report.
    A report that leaves something opens Review and Check, and Review is done only by one that says nothing is left.
    `on`: the sessions on the topic; `begun`: when each began on this step; `reports`: those on this step.
    `plan`: (when that plan was filed, when it got its yes or None), or None."""
    here = [e for e in on if e.get("step") == s["id"]]
    said_of = [(at, False) for at in begun] if s["n"] else [(since(e), False) for e in here[-1:] if at_it(e) or not e["reported"]]
    for m in reports:
        if m.get("unfinished") or (s.get("review") or s.get("check")) and leaves(m):
            said_of.append((m["at"], False))
        elif s["n"] and (m["left"] or not s.get("review")) and any(at >= m["at"] for at in ended.get(m["by"], [])) and not any(at_it(e) and e["sid"] != m["by"] for e in here):
            said_of.append((m["at"], True))
    if not s["n"] and plan:
        said_of += [(plan[0], False)] + ([(plan[1], True)] if plan[1] else [])
    said_of += [t["fixes"][s["id"]]] if s["id"] in t["fixes"] else []
    at, done = max(said_of, key=lambda x: x[0], default=(0, False))  # of two at one time the first: nothing is ticked by a tie
    return at if done else None


def beside(on, m):
    """The building sessions whose work this report can't speak for: still there without a report, or gone after it without one."""
    return [e for e in on if e["sid"] != m["by"] and e.get("role") in BUILDERS and not e["reported"] and (at_it(e) or e["state"] not in ALIVE and e["at"] > m["at"])]


def finished(t, on):
    """When it was finished, or None: every step done, or with no steps a building session's report that leaves nothing, or closed by hand; with
    nothing newer. Opened again after its last step, such a report ends it too. A review that leaves something opens it."""
    newest, begun = t["counts"][-1] if t["counts"] else None, max((since(e) for e in on if e.get("role") not in LOOKERS), default=0)
    more, steps = newest and leaves(newest), t["steps"]
    if t["done"] and max(begun, t["filed"]) <= t["done"] and not (more and newest["at"] > t["done"]) and not (
            t["blocked"] and t["blocked"]["at"] > t["done"]) and not any(at > t["done"] and not done for at, done in t["fixes"].values()):
        return t["done"]
    said = newest["at"] if newest and newest["left"] and not more and begun <= newest["at"] and not beside(on, newest) else None
    if not steps:
        at = said
    elif any(s["n"] for s in steps) and all(s["done"] for s in steps):
        at = max(s["done"] for s in steps)
        at = said if at <= t["reopened"] else None if more and newest["role"] == "review" and newest["at"] > at else at
    else:
        at = None
    return at if at and at > t["reopened"] else None


def for_task(topics):
    """{task id: the name of its topic}, for what comes from the task alone. A task is asked for the topics that are for it, else for those that made
    it. With several the one that is open; with two open none, as it can't be told."""
    out, found = {}, {}
    for kind in ("for", "made"):
        mine = {}
        for t in topics:
            for tid in ([t["for"]] if t["for"] else []) if kind == "for" else [x for x in t["tasks"] if x != t["for"]]:
                mine.setdefault(tid, []).append(t)
        for tid, ts in mine.items():
            found.setdefault(tid, ts)
    for tid, ts in found.items():
        up = ts if len(ts) == 1 else [t for t in ts if not t["finished"]]
        if len(up) == 1:
            out[tid] = up[0]["name"]
    return out


def links(topic_lines, session_lines, card_lines, log):
    return for_task(work(topic_lines, session_lines, card_lines, log).values())


def work(topic_lines, session_lines, card_lines, log):
    """{name: topic} with its steps done or not, its sessions, its reports and when it was finished: what needs no clock and no open card."""
    kept, words = fold(topic_lines)
    snapshots, (ended, back), in_state = sessions(session_lines), gone(session_lines), turned(session_lines)
    topic, named, spoken = on_topics(snapshots, kept), whose(snapshots, kept), {m["id"]: m for m in log}
    on, reports, plans, on_step, began, begun, told, asked, replied = {}, {}, {}, {}, {}, {}, {}, {}, {}
    helps = lambda sid: (snapshots.get(sid) or {}).get("helper")
    notes = {m.get("by"): m for m in log if m["kind"] == "report" and m.get("handoff")}  # the newest of each session
    for sid, name in topic.items():
        if not helps(sid):
            on.setdefault(name, []).append(snapshots[sid])
    for e in session_lines:  # all of them: a session may have gone on to another step or topic since
        if not helps(e["sid"]):
            begun[e.get("topic")] = max(begun.get(e.get("topic"), 0), since(e))
            if e.get("step"):
                began.setdefault(e["step"], {})[e["sid"]] = since(e)
    for m in log:
        if m["kind"] == "report" and not helps(m.get("by")):
            plain = words.get(m["id"]) or {}
            m = {**m, "result": plain.get("result") or m.get("result"), "left": plain.get("left") or m.get("left"), "private": m.get("private") or plain.get("private"), "role": (snapshots.get(m.get("by")) or {}).get("role")}
            reports.setdefault(named(m), []).append(m)
            on_step.setdefault(m.get("step"), []).append(m)  # a step's id says whose it is: its session may be on another topic by now
        if m["kind"] == "report":
            told.setdefault(m.get("by"), []).append(m["at"])
    for c in card_lines.values():
        asked[c.get("by")] = max(asked.get(c.get("by"), 0), c["at"])
        came_to_nothing = c["end"] and c["end"]["how"] != "answered"
        if c.get("ask") == "plan" and c.get("topic") and not came_to_nothing and c["at"] >= plans.get(c["topic"], (0,))[0]:
            answer = spoken.get(c["said"]) if c["end"] else None
            plans[c["topic"]] = c["at"], answer["at"] if answer and is_yes(answer["text"], c.get("plan")) else None
        if c.get("ask") == "plan" and c["end"] and c["end"]["how"] == "answered" and c["said"] in spoken:
            replied.setdefault(c.get("topic"), []).append((c, spoken[c["said"]]))
    for name, t in kept.items():
        mine = []
        for e in sorted(on.get(name, []), key=since):
            said_since = [at for at in told.get(e["sid"], []) if at >= since(e)]
            left, was = back.get(e["sid"], (0, None))
            mine.append({**e, "reported": bool(said_since), "was": was, "in_state": in_state[e["sid"]],
                         # reopened, and nothing asked, reported or joined since: it changes nothing
                         "reopened": bool(left) and e["state"] in ALIVE and max([since(e), *said_since, asked.get(e["sid"], 0)]) <= left})
        t["steps"] = [dict(s, done=ticked(s, t, mine, began.get(s["id"], {}).values(), on_step.get(s["id"], []), ended, plans.get(name))) for s in numbered(t["plans"])]
        t["reports"] = sorted(reports.get(name, []), key=lambda m: m["at"])
        t["counts"] = [m for m in t["reports"] if m["role"] in BUILDERS or leaves(m)]  # those that can finish it or leave something
        t["yes"], t["begun"] = (plans.get(name) or (0, None))[1], begun.get(t["id"], 0)
        t["planned_at"] = (plans.get(name) or (0, None))[0]
        done = {s["id"] for s in t["steps"] if s["done"]}
        t["sessions"] = [{**e, "settled": e.get("step") in done, **hand_off_of(t, e, notes)} for e in mine]
        t["finished"] = finished(t, mine)
        t["came_out"] = came_out(t, mine)
        t["note"] = note_waiting(t, snapshots, on_step)
        t["agreed"] = agreed_to(t, replied.get(name, []))
    return kept


def hand_off_of(t, e, notes):
    """{"hand": what has come of the Hand off pressed for this open session}, or nothing: `at` the press, `note` the id of its note and `noted` when it came, `why_not` the line that says why not."""
    press = t["hand_offs"].get(e["sid"])
    if not press or e["state"] not in ALIVE:
        return {}
    note = notes.get(e["sid"])
    return {"hand": {**press, **({"note": note["id"], "noted": note["at"]} if note and note["at"] >= press["at"] else {})}}


def hand_stands(e, now):
    """Of a session with a Hand off: "noted", "held", "none" (it went idle and said nothing) or "waits"; None without one."""
    h = e.get("hand")
    if not h:
        return None
    if h.get("note") or h.get("why_not"):
        return "held" if h.get("why_not") else "noted"  # both: it went on after its note
    return "none" if e["state"] == "idle" and now - max(h["at"], e.get("last") or 0) > HAND_QUIET else "waits"


def note_waiting(t, snapshots, on_step):
    """The note of a hand-off on this topic that waits for Go on, or None: until a session has begun from it, or a later report on its step counts."""
    note = next((m for m in reversed(t["reports"]) if m.get("handoff")), None)
    if not note or note["at"] <= max(t["reopened"], t["done"]):
        return None
    if any(e.get("note") == note["id"] and (e["state"] in ALIVE or e.get("pid")) for e in snapshots.values()):  # one that never ran leaves it waiting
        return None
    step = next((s for s in t["steps"] if s["id"] == note.get("step")), None)
    later = on_step.get(note["step"], []) if note.get("step") else t["reports"]
    return None if step and step["done"] or any(m["at"] > note["at"] and (m["role"] in BUILDERS or leaves(m)) for m in later) else note


def agreed_to(t, replied):
    """[(card, answer)]: of each of its plans' notes the card the user last said yes to, in the order of the answers. `replied`: every answered one.
    A yes in other words ("yes, but with their own lines") counts once Plan was ticked, or the topic finished, after it; one that asks for a change only if Plan was ticked and no plan filed since."""
    ticked_at = next((s["done"] for s in t["steps"] if not s["n"]), None)
    newest, out = max((c["at"] for c, _ in replied), default=0), {}
    for c, a in sorted(replied, key=lambda x: x[1]["at"]):
        asks_more = CHANGE.match(a["text"])
        if is_yes(a["text"], c.get("plan")) or ticked_at and a["at"] <= ticked_at and (c["at"] == newest or not asks_more) or t["finished"] and a["at"] <= t["finished"] and not asks_more:
            out.pop(c.get("note") or c["id"], None)
            out[c.get("note") or c["id"]] = c, a
    return list(out.values())


def decided(t, cover):
    """What the user decided on: each plan they said yes to and its pictures, then those kept by hand. A plan's `id` is its card's; `kept`: is its
    text, or the picture, there as it was? `there`: has the server that picture too?"""
    hidden = lambda e: bool(e.get("private") or t["private"] or cover(e, "x") != "x")  # covered too: its session turned private since
    row = lambda kind, ident, e, text, at, kept, **more: {"kind": kind, "id": ident, "text": cover(e, one_line(text)), "said": "", "at": iso(at), "kept": bool(kept), "file": "", "there": False,
                                                          "why": "", "private": hidden(e), **more}
    def picture(e, at):
        shown = cover(e, "x") == "x"
        return row("picture", e["id"], e, e.get("words") or "", at, e.get("file"), file=(e.get("file") or "") if shown else "", there=bool(e.get("there")), why=e.get("why") or "")
    out = []
    for c, a in t["agreed"]:
        out.append(row("plan", c["id"], c, gist(c["text"]), a["at"], c.get("plan"), said=cover({**a, "private": a.get("private") or c.get("private")}, one_line(a["text"], 2000))))
        out += [picture({**e, "private": e.get("private") or hidden(c)}, a["at"]) for e in t["pictures"].values() if e.get("card") == c["id"]]
    return out + [picture(e, e["at"]) for e in t["pictures"].values() if not e.get("card")]


def came_out(t, on):
    """What the front desk said came out of it, or None: a sentence from before it was built once more says nothing of what it is now."""
    said_of, again = t["result"], max([0, *(since(e) for e in on if e.get("role") in BUILDERS)])
    return said_of if t["finished"] and said_of and said_of["at"] > t["reopened"] and not (again > said_of["at"] and t["finished"] > said_of["at"]) else None


def all_ok(topics, until, ids):
    """Of the done and unsigned ones of a project, (those that "OK to all" signs, those it leaves). `topics`: as `glance` gives them; `ids`: those on the
    screen, as one can turn up later with an earlier end: it is done once its session is closed, since its report. `until`: the end or the sentence of the
    newest of them. One that finished or got its sentence after that has changed since, and one with no sentence, or a private one, is looked at by
    itself. The screens count by the same rule (`allOk` in core/view.js)."""
    open_still = [t for t in topics if t["state"] == "done" and not t["signed"]]
    signs = [t for t in open_still if t["id"] in ids and t["came_out"] and not t["private"] and max(t["ended"], t["came_out"]["at"]) <= until]
    return signs, [t for t in open_still if t not in signs]


def handed_waits(t, m):
    """A Start the front desk was handed (the message `m`) that nothing has taken: not dealt with, and since then no session began on
    the topic, nor was it finished or put off."""
    return not m["over"] and max(t["begun"], t["finished"] or 0, t["reopened"], t["put_off"]) <= m["at"]


TURN = ("you", "desk", "runs", "waits", "done")  # who has to act
DESK_DAY = 86400  # with the front desk this long, it is the user's turn: the desk may be shut or have missed it
DESKS = ("desk", "boss", "main")  # the roles of a front desk's session
HAND_QUIET = 3 * 60  # seconds a session may be idle after a Hand off, with no note, before the page says that none came
GROUPS = {"you": "Needs you", "desk": "With the desk", "runs": "Working now", "planned": "Planned", "waits": "Waiting", "done": "Done"}  # a list's headings, in order
ROOM_LOOKS, OWED = "It is being looked at, as there was room", "With its session: a reply to you is owed"  # In progress with no session of its own at work


def handing_said(e, now, cover, card):
    """What a topic's page says of a Hand off where its button was."""
    stood = hand_stands(e, now)
    if stood == "held":
        line = e["hand"]["why_not"]
        return f"Not handed off: {one_line(cover(line, line.get('why') or ''))}"
    if stood == "none":
        return "No note came. It is still open."
    return "Note saved. It closes once its card is answered." if stood == "noted" and card else "Handing off…"


def stands(t, now, today_met, desk=True, desk_up=True):
    """(where it stands, the line that says why, what words the line is made of or None, whose turn it is (`TURN`), the one next thing or None where
    the line says it, since when, the session the front desk should look at or None). `t`: from `work`, with its open `cards`. `desk`: is there a front
    desk at all? `desk_up`: is it open? What the front desk has to do is the user's turn where it can't or didn't: there is none, the topic is private,
    or it has been a day. The wall clock counts, so time the computer was shut counts too."""
    state, why, line, turn, act, since_, sid = _stands(t, now, today_met)
    since_ = since_ or t["at"] or t.get("made")
    if turn == "desk":
        if not desk:
            turn, act = "you", "press Go on" if any(e["state"] in ALIVE for e in t["sessions"]) else "reopen its session" if t["sessions"] else "press Go on"
        elif t["private"]:
            turn = "you"  # the front desk is told nothing of a private topic
        elif since_ and now - max(since_, t["let_go"]) >= DESK_DAY:  # after a wait its day starts anew
            turn, act = "you", f"open the front desk: for a day it was to {act}"
        elif not desk_up:
            act = f"{act}, when the front desk opens"
    return state, why, line, turn, act, since_, sid if turn == "desk" else None


def _stands(t, now, today_met):
    """`stands` before the desk's part is looked at. Every return has all seven; `today_met(wait)`: has what that wait names happened (`met`)?
    One that is asked something, or being worked on, isn't Done whatever its steps say."""
    asks = [c for c in t["cards"] if c["needs"]]
    live = [e for e in t["sessions"] if e["state"] in ALIVE]
    active = [e for e in live if not e["reopened"]]
    stuck = next((e for e in live if e["state"] == "waits"), None)
    step = lambda e: next((s for s in t["steps"] if s["id"] == e.get("step")), None)
    works = max((e for e in active if e["state"] == "works"), key=lambda e: (bool(step(e)), since(e)), default=None)  # the last to begin, one on a step first
    handed = t.get("handed")
    if t["finished"] and not (handed or asks or stuck or t.get("change") or works or any(since(e) > t["finished"] for e in active)):
        last = (t["counts"] or t["reports"] or [None])[-1]
        return "done", (last["result"] or gist(last["text"])) if last else "", last, "done", None, t["finished"], None
    if asks:
        plan = asks[0].get("ask") == "plan"
        return ("needs", "Plan waits for your yes" if plan else gist(asks[0]["text"]), None if plan else asks[0],
                "you", "say yes to the plan, or what to change" if plan else "answer it", asks[0].get("at"), None)
    if stuck:
        return "needs", "Its session is stopped at a question in its own window", None, "you", "answer it in its session's window", stuck["in_state"], None
    if t.get("change"):  # before In progress: a session on the topic hasn't got the words by being there
        unread = "Your change to the plan isn't read yet"
        if t["change"]["shut"]:
            return "needs", unread, None, "you", "pass on your change to the plan: no session may read it", t["change"]["at"], None
        return "needs", unread, None, "desk", "read your change to the plan", t["change"]["at"], None
    if works:
        return "works", step(works), None, "runs", None if step(works) else "its session works on it", works["in_state"], None
    if starts.opening(t, now):
        return "works", "Its session is being started", None, "runs", None, t["start"]["at"], None
    if t["start"] and t["start"].get("is") == "failed" and t["begun"] <= t["start"]["at"]:
        return "needs", f"It didn't begin: {t['start'].get('why') or 'no reason was given'}", t["start"], "you", "start it again", t["start"]["at"], None
    if starts.waits(t):
        return "planned", t.get("turn") or "within a minute", None, "waits", None, t["start"]["at"], None
    if t.get("note") and not live and not waits_for_you(t, now, today_met):
        return "stopped", "Handed off: it waits for Go on", None, "you", "press Go on", t["note"]["at"], None
    if handed:
        return ("planned", "Handed over: the front desk gets it when it opens" if answers.stands(handed, (), now)[0] == "saved" else "Handed over to the front desk", None,
                "desk", "start it", handed["at"], None)
    r = t["room"] if t["room"] and (t["room"]["is"] == "runs" and not t["room"].get("dead") or t["begun"] <= t["room"]["at"]) else None  # a session that begins on it takes it over
    if r and r["is"] == "runs" and not r.get("dead"):
        return "works", ROOM_LOOKS, None, "runs", None, r["at"], None
    if t.get("wrong_words") and t["begun"] <= t["reopened"] and not (t["blocked"] and t["blocked"]["at"] > t["reopened"]) and not (r and r["at"] > t["reopened"]):
        return "planned", f"Not right: {t['wrong_words']['look']}", t["wrong_words"], "desk", "mend what isn't right", t["reopened"], None  # until a session begins on it, or it is put off or handed over
    if waits_for_you(t, now, today_met):
        until = put_off_until(t, now)
        if until:
            return "blocked", {"why": "Put off", "until": until, "card_off": True}, None, "waits", None, t["blocked"]["at"], None
        return ("needs", "Plan waits for your yes" if t["blocked"].get("note") else "It waits for you", None,
                "you", "say yes to its plan, or what to change" if t["blocked"].get("note") else None, t["blocked"]["at"], None)
    if any(c["owed"] for c in t["cards"]):
        return "works", OWED, None, "waits", None, max((c.get("at") or 0 for c in t["cards"] if c["owed"]), default=0), None
    waiting = [e for e in active if not e["settled"]]
    b = t["blocked"]
    held_ = b and b.get("you") is None and holds(t, now, today_met)
    checked = next((e for e in waiting if e["reported"]), None)
    if checked:
        last = {m["by"]: m for m in t["reports"]}  # a chunk is ticked only once its session is closed, so one that reported it whole counts here
        said = {e.get("step") for e in waiting if e["reported"] and not last.get(e["sid"], {}).get("unfinished")}
        at = (last.get(checked["sid"]) or {}).get("at") or checked["in_state"]
        if held_ and (b["at"] >= at or now - at >= DESK_DAY):  # its session is kept on purpose: the desk said so after the report, or has had its day to check it
            return "blocked", b, None, "waits", None, b["at"], None
        chunks = [s["done"] or s["id"] in said for s in t["steps"] if s["n"] and not closing_of(s)]
        built = chunks and all(chunks) and not any(s.get("release") and s["done"] for s in t["steps"])
        return ("works", "Built, waits for the install" if built else "Its session has reported and is being checked", None,
                "desk", "install it" if built else "check what its session built", at, None)
    spoke = lambda e: max(e.get("last") or 0, since(e))
    if any(now - spoke(e) < IDLE for e in waiting):
        return "works", step(waiting[-1]) or "Its session is idle", None, "waits", "its session to go on", max(map(spoke, waiting)), None
    if held_:
        return "blocked", b, None, "waits", None, b["at"], None  # before Stopped: said after its last session began, it explains why nobody is on it
    if r and r["is"] == "waits":
        days = max(0, int((now - r["at"]) // 86400))  # by the day: the phone gets this line at every change
        return "planned", " · ".join(["Starts by itself when there is room", f"waits {days} day{'' if days == 1 else 's'}" if days else "handed over today",
                                      *(["not before you have read the last two reports"] if r.get("unread") else [])]), None, "waits", None, r["at"], None
    if r and (r["is"] == "runs" or r["how"] != "done"):
        return "stopped", "The look ended without a report" if r["is"] == "runs" else r["why"], r, "desk", "see why the look ended", r["at"], None
    if waiting and not any(c["until"] > now for c in t["cards"]):
        quiet = max(waiting, key=spoke)
        return ("stopped", f"Its session has sat idle for {how_long(now - spoke(quiet))}, with nothing asked", {"since": spoke(quiet)},
                "desk", "see why its session sits idle", spoke(quiet), quiet["sid"])
    left = (t["counts"] or t["reports"] or [None])[-1]
    last = ((not t["steps"] and left and beside(t["sessions"], left)) or t["sessions"] or [None])[-1]
    paused = bool(last) and "paused" in (last["state"], last["reopened"] and last["was"])
    ended = last and not (last["reported"] or last["settled"] or paused or since(last) < t["reopened"]
                          or last.get("role") == "plan" and (t["yes"] or 0) > since(last))
    off = [c["until"] for c in t["cards"] if c["until"] > now]
    if off and (waiting or ended or t["untaken"]):  # its card is put off: nothing is to be done about it until then, by anybody
        return "blocked", {"why": "Put off", "until": min(off), "card_off": True}, None, "waits", None, max(c["at"] for c in t["cards"]), None
    if ended:
        return "stopped", "Its session ended without a report", None, "desk", "see why its session ended without a report", last["in_state"], last["sid"]
    if t["untaken"]:
        mine = t.get("untaken_private")  # a private one stays the user's
        return ("stopped", "You answered, and no session has taken it", None,
                "you" if mine else "desk", "bring your answer to a session" if mine else "read your answer", t["untaken"], None)
    ahead = next((s for s in t["steps"] if not s["done"]), None)
    if not ahead and left and left.get("result") and OPTIONAL.match(left.get("left") or "") and not paused and left["at"] >= t["reopened"]:
        return "needs", DONE_ASKED, None, "you", "close it, or say what is still to do", left["at"], None
    if ahead and (any(s["n"] for s in t["steps"]) or paused):
        return "planned", ahead, None, "waits", None, max((s["done"] or 0 for s in t["steps"]), default=0) or t["made"], None
    if left and not leaves(left):
        left = {**left, "left": None if t["steps"] else LOOKED_AT if left.get("room") else UNSAID}
    waits = t["order"] is not None  # put in the order: it keeps its place there, with no plan yet
    planned = paused or not ahead and (t["steps"] or left)
    return ("planned" if planned or waits else "idea", (left or {}).get("left") or ("" if planned or not waits else STANDS["idea"]), left if left and left["left"] not in (UNSAID, LOOKED_AT) else None,
            "waits", None if (left or {}).get("left") else "nothing yet: no next step is written down", (left or {}).get("at") or t["made"], None)


# whose turn an open session is, by why it is still there (`kept_for`); "desk" is the user's where no front desk can do it
KEPT_TURN = {"It asked something and waits for the answer": "you", "Waits at a question in its own window": "you", "At work": "runs", "Reopened to look": "waits",
             "Reported with something left": "desk", "Finished, kept until it is live": "waits", "Finished, the desk closes it": "desk", "Finished, close it when you like": "done",
             "Kept while the topic waits": "waits", "No reason found": "waits", "Ended its turn without a report": "desk", "Idle, no report yet": "waits", "Yours, on no topic": "waits"}


def why_kept(t, e, now, desk=True):
    """What a page says of an open session: {kept, turn, said}. `said`: the id of its last report."""
    why = kept_for(t, e, now, desk)
    turn = KEPT_TURN[why]
    said_ = next((m["id"] for m in reversed(t["reports"]) if m["by"] == e["sid"]), None)
    return {"kept": why, "turn": "you" if turn == "desk" and (not desk or t["private"]) else turn, **({"said": said_} if said_ else {})}


def kept_for(t, e, now, desk=True):
    """Why an open session on a topic is still there, from what the record has. `t`: from `work`, with its open cards."""
    if any(c.get("by") == e["sid"] for c in t["cards"]):
        return "It asked something and waits for the answer"
    if e["state"] == "waits":
        return "Waits at a question in its own window"
    if e["state"] == "works":
        return "At work"
    if e["reopened"]:
        return "Reopened to look"
    said_ = next((m for m in reversed(t["reports"]) if m["by"] == e["sid"]), None)
    if said_:
        if leaves(said_):
            return "Reported with something left"
        return "Finished, kept until it is live" if any(not s["done"] for s in t["steps"]) and not t["finished"] else "Finished, the desk closes it" if desk else "Finished, close it when you like"
    if holds(t, now, lambda wait: False):
        return "Kept while the topic waits"
    if e["settled"]:
        return "No reason found"
    return "Ended its turn without a report" if now - max(e.get("last") or 0, since(e)) >= IDLE else "Idle, no report yet"


def group(row):
    """Which of `GROUPS` a topic's row is listed under: what waits on nothing but its turn to be built is Planned, not Waiting."""
    return "planned" if row["turn"] == "waits" and row["state"] in ("planned", "idea") else row["turn"]


def met(wait, steps, done):
    """Has what this wait names happened? `steps` and `done`: of the topic waited for. A step a new plan dropped leaves the whole topic."""
    return done or any(s["id"] == wait.get("step") and s["done"] for s in steps)


unfinished = lambda m: bool(m.get("unfinished"))


def built_and_reviewed(t):
    """Is every chunk built and the review after it done, by its tick or by the newest report of who did it? A review that leaves something isn't done."""
    newest = {m["by"]: m for m in sorted(t["reports"], key=lambda m: m["at"])}
    whole = {e["sid"]: newest[e["sid"]]["at"] for e in t["sessions"] if e["sid"] in newest and not (leaves if e.get("role") == "review" else unfinished)(newest[e["sid"]])}
    built_at = max((whole[e["sid"]] for e in t["sessions"] if e["sid"] in whole and e.get("role") != "review" and e.get("step")), default=0)
    reviewed_by = {e["sid"]: e.get("step") for e in t["sessions"] if e.get("role") == "review" and whole.get(e["sid"], -1) >= built_at}
    said_ = {e.get("step") for e in t["sessions"] if e["sid"] in whole}
    done = lambda s: s["done"] or s["id"] in said_
    chunks = [s for s in t["steps"] if s["n"] and not closing_of(s)]
    reviews = [s for s in t["steps"] if closing_of(s) == "review"]
    reviewed = all(s["done"] or s["id"] in reviewed_by.values() for s in reviews) if reviews else bool(reviewed_by)
    return bool(chunks) and all(map(done, chunks)) and reviewed


def build_reported(t):
    """Is the first open step a chunk whose builder's newest report says it is whole? Then its review is next."""
    step = next((s for s in t["steps"] if not s["done"]), None)
    newest = {m["by"]: m for m in sorted(t["reports"], key=lambda m: m["at"])}
    return bool(step and step["n"] and not closing_of(step)) and any(
        e.get("step") == step["id"] and pace.ROLES.get(e.get("role")) == "build" and e["sid"] in newest and not unfinished(newest[e["sid"]]) for e in t["sessions"])


def holds(t, now, today_met):
    """Is it still blocked: nothing has ended that, and no session began on it since?"""
    b = t["blocked"]
    return bool(b and not b.get("over") and t["begun"] <= b["at"] and not (b.get("on") and today_met(b)) and not (b.get("until") and now >= b["until"]))


def waits_for_you(t, now, today_met=lambda wait: False):
    """Is it blocked because the user is waited for (`blocked --needs-me`), with no card yet that asks? A plan card filed since asks in its place;
    one that came to nothing doesn't count, so then the wait is back."""
    b = t["blocked"]
    return bool(b and b.get("you") is not None and holds(t, now, today_met) and t["planned_at"] <= b["at"])


def put_off_until(t, now):
    """When the card that was waited for is back, if a card put off since that wait began is all that asked: then the topic doesn't need the
    user before. A wait with a plan to say yes to is its own question."""
    b = t["blocked"]
    later = [c["until"] for c in t["cards"] if c["until"] > now and max(c["at"], c.get("snoozed", 0)) >= b["at"]]
    return None if b.get("note") or not later else min(later)


# --- a topic's page ---------------------------------------------------
def looked(lines):
    """({topic id, or "?" and a project: when the user last looked at it}, when they first looked at any, or None): before that nothing is new."""
    seen = sorted((e for e in lines if e["do"] == "seen"), key=lambda e: e["at"])  # a line's time is that of what was shown, not of writing
    return {e["topic"]: e["at"] for e in seen}, next((e["at"] for e in seen if not e["topic"].startswith(("?", READ))), None)


def puts(lines):
    """{message id: the id of the topic it was put in}, the newest word counting."""
    return {e["report"]: e["topic"] for e in lines if e["do"] == "put"}


def spoken(found, cover=lambda e, text: text):
    """A thread of `said.talk` for a screen: who said what, and with the last words of the user's why no reply will come (`none`), if that is so."""
    return [{"you": m["kind"] == "discuss", "text": cover(m, m["text"]), "at": iso(m["at"]), **({"none": cover(m, m["none"])} if "none" in m else {}), **({"slow": True} if m.get("slow") else {})} for m in found]


def hearers(t, asking, now):
    """Which sessions could get what the user writes in this topic, the best first: one that works on it, then one that asked something there,
    then one that sat idle for less than IDLE with its step not done. None of them: a run of its own answers. Never one that is stopped at a
    dialog, a helper nobody can open, or the front desk. `t`: from `work`. `asking`: the sessions whose card on it is open."""
    live = [e for e in t["sessions"] if e["state"] in ("works", "idle") and not e.get("helper") and e.get("role") != "desk"]
    recent = lambda e: not e["settled"] and not e["reopened"] and now - max(e.get("last") or 0, since(e)) < IDLE
    groups = ([e for e in live if e["state"] == "works" and not e["reopened"]], [e for e in live if e["sid"] in asking], [e for e in live if recent(e)])
    return list(dict.fromkeys(e["sid"] for g in groups for e in sorted(g, key=since, reverse=True)))


def brief(row, stands, notes, repo=None, owner="The user", items=()):
    """The facts of a topic as the answering run is told them, a few hundred words. `row`: the topic from `glance` with its page, everything
    that the run may not read covered already. `notes`: the paths of its notes. `repo`: the project's code, if it has some.
    `owner`: what whoever wrote there is called. `items`: the lines of `core/on_topics.py` for a session."""
    p = row["page"]
    out = [f"Topic: {row['title']}", f"What it is: {row.get('description') or row['about'] or 'not said'}",
           f"Where it stands: {stands}. {row['line']}".strip(), f"Next: {p['next']}"]
    out += [f"Waits for: {p['waits']}"] if p["waits"] else []
    out += ["Steps:", *(f"  [{'x' if s['done'] else ' '}] {s['name']}" for s in row["steps"])] if row["steps"] else []
    out += ["Notes about it, which you may read:", *(f"  {n}" for n in notes)] if notes else []
    out += [f"Its code: {repo}"] if repo else []
    out += ["Issues and pull requests on it:", *(f"  {x}" for x in items)] if items else []
    said = [(a["at"], f"{owner} answered \"{one_line(a['about'])}\": {one_line(a['text'])}") for a in p["answers"]]
    said += [(x["at"], f"{ {'report': 'A session reported', 'step': 'Step done', 'you': f'{owner} wrote', 'reply': 'Reply'}[x['kind']]}: {one_line(x['text'])}"
                       + (f" (left: {one_line(x['left'])})" if x["left"] else "")) for x in p["came"]]
    for x in p["talk"]:
        said.append((x["at"], f"{owner} wrote: {one_line(x['text'])}"))
        said += [(x["reply_at"], f"Reply: {one_line(x['reply'])}")] if x["reply"] else []
    last = [words for _, words in sorted(said, key=lambda s: s[0] or "")[-TOLD_LAST:]]
    out += ["Last said there, oldest first:", *(f"  - {x}" for x in last)] if last else []
    return "\n".join(out)


def page(t, state, line, said_here, seen, cover, now, dead=lambda pid: False, gone=lambda sid: False, topics=None):
    """What a topic's page shows besides its steps, worked out once for every screen. `t`: from `work`, with its open `cards`. `state`,
    `line`: where it stands, the line covered already. `said_here`: {"answers", "came", "talk": the messages of this topic, oldest first}.
    `seen`: when the user last looked at it, else when they first looked at any, or None. `next` is the first open step's words, else what
    the last report left, else "No plan yet". `read`: the time of this reading, which a look covers; `asked`: when its open cards were made."""
    ahead = next((s for s in t["steps"] if not s["done"]), None)
    last = (t["counts"] or t["reports"] or [None])[-1]
    left = last and last.get("left")
    if left and (NOTHING.fullmatch(left) or left == UNSAID):
        left = None
    asks = [c for c in t["cards"] if c["needs"]]
    yours = state == "needs" and not asks and not t.get("change") and waits_for_you(t, now)
    if state == "blocked":
        b = t["blocked"] or {}  # none: only its card is put off. With `you` only if its card was put off: what the wait is for may be more than that card
        waits = line + (f" · you: {one_line(cover(b, b['why']))}" if b.get("you") is not None and b.get("why") else "")
    elif asks:
        waits = "your yes to the plan" if asks[0].get("ask") == "plan" else "your answer"
    elif t.get("change"):
        waits = "somebody to read your change"
    elif yours:
        why = t["blocked"].get("why")
        waits = ("your yes to its plan" if t["blocked"].get("note") else "you") + (f": {one_line(cover(t['blocked'], why))}" if why else "")
    else:
        waits = ""
    words = lambda m, text: cover(m, text) if text else ""
    answers = [{"id": m["id"], "about": words(m, m.get("about")), "text": words(m, m["text"]), "at": iso(m["at"])} for m in said_here["answers"]]
    came = [{"id": m["id"], "kind": "report", "text": words(m, m.get("result") or m["text"].strip().split("\n")[0]), "left": words(m, m.get("left")),
             "at": iso(m["at"]), **({"put": True} if m.get("put") else {}), **({"thread": spoken(m["thread"], lambda e, text: cover(m, cover(e, text)))} if m.get("thread") else {})} for m in said_here["came"]]
    came += [{"id": s["id"], "kind": "step", "text": step_name(s, cover), "left": "", "at": iso(s["done"])} for s in t["steps"] if s["done"] and s["n"]]
    came += [{"id": m["id"], "kind": "you" if m["kind"] == "discuss" else "reply", "text": words(m, m["look"] if m.get("on_topic") else m["text"]), "left": "", "at": iso(m["at"])}
             for m in said_here["talk"]]
    told = [x for m in said_here["talk"] if m.get("on_topic") for x in said.turns(m, now) if x["kind"] == "reply"]  # to Not right on the topic
    came += [{"id": f"{x['id']}-came", "kind": "reply", "text": words(x, x["text"]), "left": "", "at": iso(x["at"])} for x in told]
    came.sort(key=lambda x: x["at"] or "")
    talk = talked(said_here["say"], cover, now, dead, gone, topics)
    if state == "needs":  # something on this very page waits for them
        talk = [{k: v for k, v in x.items() if k != "nothing"} for x in talk]
    new = []
    if seen is not None:  # what the user wrote themselves in a card's thread is no news to them
        at = [*(m["at"] for m in said_here["answers"]), *(m["at"] for m in said_here["came"]),
              *(m["at"] for m in said_here["talk"] if m["kind"] == "reply"), *(s["done"] for s in t["steps"] if s["done"] and s["n"]),
              *(c["at"] for c in t["cards"])]
        at += [m["came"]["at"] for m in said_here["say"] if m["came"]] + [x["at"] for x in [*told, *(x for m in said_here["came"] for x in m.get("thread") or ())] if x["kind"] == "reply"]
        at += [t["blocked"]["at"]] if yours else []
        new = [x for x in at if x > seen]
    return {"next": cover(ahead, ahead["words"]) if ahead and ahead["n"] and not closing_of(ahead) else step_name(ahead) if ahead else
            one_line(words(last, left)) if left else "No plan yet",
            "waits": waits, "answers": answers, "came": came, "talk": talk, "since": iso(seen), "new": len(new), "new_at": iso(max(new, default=None)),
            "read": now, "asked": [iso(c["at"]) for c in t["cards"]]}


def queues(topic_lines):
    """The labels whose queue is their topics' order now: put there by `queue`, taken back by `unqueue`."""
    out = set()
    for e in topic_lines:
        if e["do"] in ("queue", "unqueue"):
            (out.add if e["do"] == "queue" else out.discard)(e.get("project"))
    return out


def glance(now, topic_lines, session_lines, card_lines, log, labels=None, cover=lambda e, text: text, paged=False, numbers=False,
           dead=lambda pid: False, running=None, desk=True, tests=0, runs=(), wishes=(), checks=(), turns=None):
    """Each project with its topics and where each one stands, the most pressing first. `card_lines`: the cards (`core/cards.py`), `log`: the messages
    (`core/said.py`), both whole: what shows is worked out from the real words, and `cover(line, text)` says what may be printed of them.
    `labels`: {the name a card has for its project: the project's label}. `paged`: each topic with its `page`. `numbers`: steps as a command
    says them. `dead(pid)`: is the answering run of that process gone? `running`: {session id} of those running now: `open` has each of them,
    on a topic or not, for the Mac's list of all live sessions. `desk`: has this computer a front desk at all? `turns(topics, met, called)`: `starts.turns`
    with what this computer knows, where a Start waits for its turn."""
    topics = work(topic_lines, session_lines, card_lines, log)
    link, by_id = for_task(topics.values()), {t["id"]: t for t in topics.values()}
    if not turns:  # a Start from before this computer had a server: nothing here would ever begin it
        for t in topics.values():
            t["start"] = None
    threads = said.talk([m for m in log if not answers.untold(m)], now)
    loose, texts = {}, {m["id"]: m["text"] for m in log}
    for m in log:
        t = m.get("handed") and by_id.get(m["handed"])
        if t and handed_waits(t, m):
            t["handed"] = m
    agreed = {c["said"] for c in card_lines.values() if c.get("ask") == "plan" and is_yes(texts.get(c["said"]), c.get("plan"))
              and not ASKED.search(texts.get(c["said"]) or "") or room.asks(c) and is_yes(texts.get(c["said"]))}  # a yes makes it Planned: nobody has to take it, unless it asked something
    # The same for an "Approved" from before its card was in the record: nothing says which card it answered, but Plan has been ticked since.
    planned = {name: s["done"] for name, t in topics.items() for s in t["steps"] if not s["n"] and s["done"]}
    approval = lambda m: m["text"].lower().startswith("approved") and is_yes(m["text"]) and not ASKED.search(m["text"]) and m["at"] <= planned.get(m["topic"], 0)
    answered, kept_back = {}, set()  # `kept_back`: whose newest one is private, so no session or front desk may read it
    for m in log:
        if m["kind"] == "answer" and m.get("topic") and not m["sent"] and not m["over"] and m["id"] not in agreed and not approval(m):
            if m["at"] >= answered.get(m["topic"], 0):
                answered[m["topic"]] = m["at"]
                (kept_back.add if m.get("private") and not m.get("moved") and not m.get("mac") else kept_back.discard)(m["topic"])
    for t in topics.values():
        t["cards"] = []
    for c in card_lines.values():
        if c["end"]:
            continue
        owed = said.owed(threads.get(c["key"]), now, c["at"])
        card = {**c, "owed": owed, "needs": c["until"] <= now and not owed}
        name = c.get("topic") or link.get(c.get("todo"))
        if name in topics:
            topics[name]["cards"].append(card)
        else:
            loose.setdefault((labels or {}).get(c.get("project"), c.get("project")), []).append(card)
    # What the user typed to a plan, where nothing shows that somebody has it: the card was filed from the screen, so no session waits for it,
    # or no session may read the words. It is Needs you until it is typed to one or said to be dealt with (`took`).
    said_by_id = {m["id"]: m for m in log}
    for c in card_lines.values():
        t = topics.get(c.get("topic"))
        m = said_by_id.get(c.get("said")) if t and c.get("ask") == "plan" and c["end"] and c["end"]["how"] == "answered" else None
        shut = m and bool(m.get("private") and not m.get("moved") and not m.get("mac"))
        if m and not m["sent"] and not m["over"] and m["id"] not in agreed and m["at"] > (t["yes"] or 0) and (c.get("screen") or shut):
            t["change"] = {"card": c["id"], "at": m["at"], "shut": shut}
    for t in topics.values():
        begun = max([0, *map(since, t["sessions"]), *(m["at"] for m in t["reports"])])  # a later session, or a report, took it
        t["untaken"] = answered.get(t["name"], 0) if answered.get(t["name"], 0) > begun else 0
        t["wrong_words"] = said_by_id.get(t["wrong"])
        t["untaken_private"] = t["name"] in kept_back

    if any(t["room"] for t in topics.values()):
        read = {t["id"]: max([looked(topic_lines)[0].get(t["id"], 0), *(m["at"] for m in log if m["kind"] == "answer" and m.get("topic") == name)]) for name, t in topics.items()}
        stays = room.unread(now, topic_lines, read)
        for t in topics.values():
            t["room"] = t["room"] and {**t["room"], "unread": stays, "dead": t["room"]["is"] == "runs" and not room.going(now, t["room"], dead)}

    def done(ident):
        t = by_id.get(ident)
        return bool(t) and stands(t, now, lambda wait: False)[0] == "done"

    def today_met(wait):
        other = by_id.get(wait["on"])
        return bool(other) and met(wait, other["steps"], done(wait["on"]))

    if paged:
        for t in topics.values():
            t["stood"] = stands(t, now, today_met)[0]
        here = said_on(topics, session_lines, topic_lines, log, threads)
        seen_at, first_look = looked(topic_lines)
        read_talks = reads(topic_lines)
        ended = {sid for sid, e in sessions(session_lines).items() if e["state"] not in ALIVE}
        over = lambda sid: sid in ended

    desk_up = any(e.get("role") in DESKS and e["state"] in ALIVE for e in sessions(session_lines).values())
    out = {}
    project = lambda label: out.setdefault(label, {"project": label, "queue": label in queued, "topics": [], "cards": [], "sessions": []})
    queued = queues(topic_lines)
    open_cards = {c.get("by") for c in card_lines.values() if not c["end"]}
    walked, unsaid = [], set()  # what core/pace.py goes through, private topics too: they take their time; and those a private session works on
    seen = lambda t, text, instead: text if cover({"private": t["private"], "moved": t["from_before"], "by": t.get("said_by")}, text) == text else instead  # `said_by`: whose words these are
    called = lambda e: "a private session" if cover(e, "x") != "x" else e.get("name") or e.get("role") or "session"
    for ident, why in (turns(topics.values(), today_met, lambda t: seen(t, t["title"], "a private topic")) if turns else {}).items():
        by_id[ident]["turn"] = why
    for t in topics.values():
        state, why, line, turn, act, began_, quiet_sid = stands(t, now, today_met, desk, desk_up)
        card_off = state == "blocked" and why.get("card_off")
        idle_ = state == "stopped" and isinstance(why, dict) and "since" in why  # how long it sits idle is on its line
        if state == "blocked":
            other = by_id.get(why.get("on"))
            step = next((s for s in other["steps"] if s["id"] == why.get("step")), None) if other else None
            after = lambda: seen(other, other["title"], "a private topic") + (f", {step_said(step)}" if step else "")
            waiting = {"why": one_line(cover(why, why["why"])) if why.get("why") else "", "on": after() if other else None,
                       "until": f"{datetime.datetime.fromtimestamp(why['until']):%Y-%m-%d}" if why.get("until") else None}
            why = " · ".join(filter(None, [why.get("why") and cover(why, why["why"]), other and f"waits for {after()}",
                                           why.get("until") and f"until {datetime.datetime.fromtimestamp(why['until']):%Y-%m-%d}"]))
        elif isinstance(why, dict):
            why = step_name(why, cover, numbers)
        elif why and line:
            why = cover(line, why)
        label = t["project"] or next((e["project"] for e in reversed(t["sessions"]) if e.get("project")), None)
        on = next((s["id"] for s in t["steps"] if not s["done"]), None)
        by_sid = {e["sid"]: e for e in t["sessions"]}
        working = sorted((e for e in t["sessions"] if e["state"] == "works" and not e["reopened"]), key=lambda e: (e.get("step") == on, since(e)), reverse=True)
        hushed_work = bool(working) and cover(working[0], "x") != "x"
        shut = lambda x: cover(x, "x") != "x"
        alone = began_ and not idle_ and (any(shut(e) and began_ in (e["in_state"], e.get("last"), since(e)) for e in t["sessions"]) or any(shut(m) and began_ == m.get("at") for m in (*t["cards"], *t["reports"], *filter(None, [t["blocked"]]))))
        quiet = state == "works" and not working and why not in (ROOM_LOOKS, OWED)  # open, and nothing runs
        taking = state == "stopped" and not t["private"] and now - t["untaken"] < TAKES  # the front desk takes no private answer
        b_ = t["blocked"]
        built = built_and_reviewed(t)
        # waits for another topic and then only the desk has something to do: it stands in the desk's list, "after" that one
        behind = by_id.get(b_["on"]) if b_ and b_.get("on") and b_.get("you") is None and state != "done" and (t.get("handed") or built) and holds(t, now, today_met) else None
        walked.append({"id": t["id"], "project": label, "built": built and state != "done", "reported": build_reported(t), "state": state, "place": t["order"] if t["order"] is not None else t["made"],
                       "steps": [{"kind": closing_of(s) or ("build" if s["n"] else "plan"), "done": bool(s["done"])} for s in t["steps"]],
                       "live": [(e.get("role"), since(e)) for e in working]})
        if working and cover(working[0], "x") != "x":
            unsaid.add(t["id"])
        project(label)["topics"].append({
            "id": t["id"], "name": seen(t, t["name"], f"private-{t['id'][:6]}"), "title": seen(t, t["title"], "A private topic"), "about": seen({**t, "said_by": t["by"]}, t["about"], ""),
            "description": seen({**t, "private": t["private"] or t.get("hush"), "said_by": t.get("described")}, t["description"], ""),
            "state": state, "list": "stopped" if behind and state == "blocked" and not t["private"] else LISTED[group({"turn": turn, "state": state})], **({"after": seen(behind, behind["title"], "a private topic")} if behind else {}), **({"quiet": True} if quiet else {}), **({"taking": True} if taking else {}), "line": one_line(why), "since": None if turn == "runs" and hushed_work else began_, **({"since_shut": True} if alone else {}),  # a private thing's moment: the Mac's alone
            "turn": turn, "act": act or one_line(why), **({"tell": quiet_sid} if quiet_sid else {}), "private": bool(t["private"]), "for": t["for"], "made": [x for x in t["tasks"] if x != t["for"]],
            "steps": [{"id": s["id"], "n": s["n"], "name": step_name(s, cover, numbers), "done": bool(s["done"])} for s in t["steps"]],
            "place": (t["order"] if t["order"] is not None else t["made"]),
            "cards": [{"id": c["id"], "private": bool(c.get("private") or cover(c, "x") != "x"), **({"waits_for_reply": True} if c.get("owed") else {})} for c in t["cards"]],
            "sessions": [{"id": e["sid"], "name": seen(t, called(e), "a private session"), "role": e.get("role"), "state": e["state"],
                          "step": next((s["n"] for s in t["steps"] if s["id"] == e.get("step")), None),
                          **({"shut": True} if e["state"] in ALIVE and cover(e, "x") != "x" else {}), **({"card": True} if e["sid"] in open_cards else {}),
                          **({"handing": hand_stands(e, now)} if e.get("hand") else {}),
                          **(why_kept(t, e, now, desk) if e["state"] in ALIVE else {}), **state_since(e, e["in_state"])} for e in reversed(t["sessions"])]})
        if t.get("note"):
            project(label)["topics"][-1]["note"] = True
        if state == "planned" and starts.waits(t):
            project(label)["topics"][-1]["begins"] = t["start"]["at"]  # when it was pressed: their order
        if state == "needs" and line and line is t["start"]:
            project(label)["topics"][-1]["failed"] = True
        handing = next((e for e in t["sessions"] if e.get("hand")), None)
        if handing:
            project(label)["topics"][-1]["handing"] = handing_said(handing, now, cover, handing["sid"] in open_cards)
        shown = [{k: v for k, v in i.items() if v and k != "by"} for i in t["items"] if cover({"private": t["private"] or i["private"], "by": i["by"]}, "x") == "x"]
        if shown:  # their ids: whoever draws them asks for the rest on the person's own machine
            project(label)["topics"][-1]["items"] = shown
        if state == "done":
            out_of = t["came_out"]
            words = cover(out_of, out_of.get("text") or "") if out_of else ""
            project(label)["topics"][-1].update(ended=t["finished"], signed=t["ok"] if t["ok"] >= t["finished"] else 0, came_out=out_of and {
                "text": words, "see": out_of.get("see") or "" if words == out_of.get("text") else "", "at": out_of["at"]})
        if t.get("handed"):
            project(label)["topics"][-1]["handed"] = True  # no second Start
        if state == "blocked":
            project(label)["topics"][-1]["waiting"] = waiting  # what its line says, as facts: a line can't be read back
        if card_off:
            project(label)["topics"][-1]["card_off"] = True  # it is back by bringing the card back, not by ending the wait
        if paged:
            row, b = project(label)["topics"][-1], t["blocked"]
            if t["room"] and state != "done" and t["room"]["is"] in ("waits", "runs") and not t["room"]["dead"] and t["begun"] <= t["room"]["at"]:
                row["room"] = t["room"]["is"]  # which buttons its page has; the phone's page doesn't get it
            asks = next((c for c in t["cards"] if c["needs"]), None)
            if state == "needs" and asks:
                row["asks"] = "plan" if asks.get("ask") == "plan" else "question"  # whose card has the buttons
            if state == "needs" and t.get("change") and not any(c["needs"] for c in t["cards"]):
                row["wait"] = {"at": iso(t["change"]["at"]), "note": "", "took": t["change"]["card"]}
            elif state == "needs" and not any(c["needs"] for c in t["cards"]) and waits_for_you(t, now, today_met):
                row["wait"] = {"at": iso(b["at"]), "note": cover(b, b.get("note") or "") if b.get("note") else ""}
            row["decided"] = decided(t, cover)
            row["page"] = page(t, state, row["line"], here[t["name"]], seen_at.get(t["id"], first_look), cover, now, dead, over, by_id)
            row["page"]["talk"] = marked(row["page"]["talk"], read_talks)
            if t["hand"] and t["id"] not in seen_at and not t["sessions"] and now - t["made"] < LATELY:
                row["page"]["unopened"] = True  # the user made it, in the box of a project, and hasn't been there yet
    times = pace.times(walked, pace.counted(topics.values(), session_lines, log, now, tests), now)
    for row in (row for p in out.values() for row in p["topics"]):
        if mine := times.get(row["id"]):
            for s, much in zip(row["steps"], mine.get("steps") or []):
                if much:
                    s["work"] = much
            row["time"] = {k: v for k, v in mine.items() if k != "steps" and not (k in ("now", "due", "after") and row["id"] in unsaid)}
            if row["id"] in unsaid and "walk" in mine:
                row["time"]["walk"] = None  # its moment would say since when a private session works; so the screen can't know the days of another order
    if paged:  # quick questions: what the user asked on a project's page, on no topic
        put, quick = puts(topic_lines), {}
        for m in log:
            if m["kind"] == "say" and not m.get("topic") and m["id"] not in put and first(m) not in put:
                quick.setdefault(m.get("project"), []).append(m)
        for label, found in quick.items():
            last = seen_at.get(f"?{label}", first_look)
            new = [m["came"]["at"] for m in found if label and m["came"] and last is not None and m["came"]["at"] > last]  # with no project: the number beside Messages
            # a talk from the box on Messages with a private line anywhere in it stays off the phone, its covered words too (`views`)
            secret = {first(m) for m in found if m.get("private") or (m["came"] or {}).get("private") or cover(m, "x") != "x" or m["came"] and cover({**m, **m["came"]}, "x") != "x"}
            rows = [{**x, "secret": True} if x.get("box") and x["talk"] in secret else x for x in marked(talked(found, cover, now, dead, topics=by_id), read_talks)]
            project(label).update(quick=rows, since=iso(last), new=len(new), new_at=iso(max(new, default=None)), read=now)
    for label, found in loose.items():
        project(label)["cards"] = [{"id": c["id"], "text": cover(c, gist(c["text"])), "private": bool(c.get("private") or cover(c, "x") != "x")} for c in found if c["needs"]]
    in_state = turned(session_lines)
    for label, found in off_topic(sessions(session_lines), topics, now).items():
        found = [e for e in found if e.get("role") != "desk"]
        if label in out or any(e["state"] in ALIVE for e in found):
            project(label)["sessions"] = [{"id": e["sid"], "name": called(e), "role": e.get("role"), "state": e["state"], "step": None,
                                          **({"kept": "Yours, on no topic", "turn": KEPT_TURN["Yours, on no topic"]} if e["state"] in ALIVE else {}),
                                          **state_since(e, in_state[e["sid"]])} for e in found]
    also = {} if running is None else {"running": [running_one(e, called, in_state[sid]) for sid, e in sessions(session_lines).items() if sid in running]}
    # test runs and going live, for the line-up: which topics each is for, by the session that started it; no private one is named
    of = lambda sid: [seen(t, t["title"], None) for t in topics.values() if sid and not t["private"] and any(e["sid"] == sid for e in t["sessions"])]
    rows = [{"kind": r["kind"], "for": [x for x in of(r.get("sid")) if x], "since": r.get("since"), "usual": r.get("usual") or (tests if r["kind"] in ("tests", "queued") else pace.INSTALL)} for r in runs]
    return {"projects": arrange(out.values()), "open": list(OPEN), **also, "runs": rows, "wishes": list(wishes), "checks": list(checks)}


def running_one(e, called, turned_at):
    """One running session for the list of them all. `since`: when it last spoke if it is idle, else since when it is as it is."""
    idle = e["state"] == "idle" and e.get("last")
    return {"id": e["sid"], "name": called(e), "role": e.get("role"), "state": e["state"], "project": e["project"] if e.get("project") not in (None, "none") else "",
            "since": e["last"] if idle else turned_at, "private": called(e) == "a private session", **({"helper": True} if e.get("helper") else {})}


def said_on(topics, session_lines, topic_lines, log, threads={}):
    """{topic name: {"answers", "came", "talk", "say"}}: the messages of each topic, oldest first, with those put there. `threads`: what was said of a report goes with it."""
    named, put = whose(sessions(session_lines), topics), puts(topic_lines)
    by_id = {t["id"]: name for name, t in topics.items()}
    words = fold(topic_lines)[1]
    out = {name: {"answers": [], "came": [], "talk": [], "say": []} for name in topics}
    for m in log:
        if m["kind"] == "say":  # one made into a topic since shows there
            name = by_id.get(put.get(m["id"]) or put.get(first(m))) or m.get("topic")
            if name in out:
                out[name]["say"].append(m)
        kind = {"answer": "answers", "report": "came", "discuss": "talk", "reply": "talk"}.get(m["kind"])
        if not kind or answers.untold(m):
            continue
        moved = by_id.get(put.get(m["id"]))
        name = moved or (named(m) if m["kind"] == "report" else m.get("topic"))
        if name in out:
            if kind == "came":
                plain = words.get(m["id"]) or {}
                m = {**m, "result": plain.get("result") or m.get("result"), "left": plain.get("left") or m.get("left"),
                     "private": m.get("private") or plain.get("private"), "thread": threads.get(m["id"])}
            out[name][kind].append({**m, "put": True} if moved else m)
    return out


def arrange(projects):
    """Put each project's topics in order, say how many are done and what is most pressing, and sort the projects by that. Every screen
    gets its order from here, the phone's page too."""
    order = list(STANDS)
    for p in projects:
        p["topics"].sort(key=lambda t: (order.index(t.get("list", t["state"])), t["state"] == "idea", t["place"]))  # no plan yet: after the planned, whose numbers are Move's
        first = p["topics"][0] if p["topics"] else None
        p["done"] = sum(t["state"] == "done" for t in p["topics"])
        p["state"], p["first"] = ("needs", p["cards"][0]["text"]) if p["cards"] else (first.get("list", first["state"]), first["title"]) if first else (None, "")
    rank = lambda p: (p["project"] is None, order.index(p["state"]) if p["state"] else len(order), p["topics"][0]["place"] if p["topics"] and not p["cards"] else 0)
    return sorted((p for p in projects if p["topics"] or p["cards"] or p["sessions"] or p.get("quick")), key=rank)


# --- what the phone gets of it ----------------------------------------
EARLIER = 10  # sessions of a topic that are over, at most this many on the phone
PHONE_LAST = 20  # answers and things that came out: the newest of each, the older ones are read on the Mac. Talks: all go, these many with every word
PRIVATE_SESSION = "a private session"


def views(seen, boxes=(), less=(), ask=False):
    """{what it is of: what the phone's page may have of it}, from a `glance(paged=True)` with everything private covered. Of a private topic
    only that it is there and where it stands: no name, no project, no steps, no sessions, no page. Of a private card nothing here: the page
    has it already. Of a plan that waits without a card only that there is one (`wait`; "took": the change to it waits to be read): its text stays on the Mac.
    `buttons`: what `core/buttons.py` gives it, less what only the Mac can do; `do`: what may be pressed there, which an older page draws by.
    `less`: the words an older hub doesn't know. `boxes`: the projects something may be written on; each has a line, with its quick questions.
    `ask`: the hub has the box on top of Messages (road 8). It has a line of its own, with what was asked there on no project the page has a line for."""
    def session(e):
        out = {"name": e["name"], "state": e["state"], "step": e["step"]}
        return out if e["name"] == PRIVATE_SESSION else {**out, "role": e["role"], **{k: e[k] for k in ("kept", "turn", "since", "cache") if k in e}}

    def paged(p):
        """The topic's page as `page` made it, without `read` (the time of this reading, which would change the line at every look) and without
        the ids of its lines: one made from words could be guessed. `of` says which message a line is, for the way from that one to its topic (`core/road.py` changes it)."""
        out = {k: p[k] for k in ("next", "waits", "since", "new", "new_at", "asked", "unopened") if k in p}
        for k in ("answers", "came"):
            out[k], out[f"older_{k}"] = [{**{f: v for f, v in x.items() if f not in ("id", "talk")}, **({"of": x["id"]} if k == "answers" or x.get("kind") == "report" else {})} for x in p[k][-PHONE_LAST:]], max(0, len(p[k]) - PHONE_LAST)
        out["talk"] = [{**{f: v for f, v in x.items() if f not in ("id", "talk")}, "of": x["talk"]} for x in nameless(brief_old(p["talk"], PHONE_LAST))]
        return out

    briefed = lambda rows: [{**{f: v for f, v in x.items() if f not in ("id", "talk")}, "of": x["talk"]} for x in nameless(brief_old(rows, PHONE_LAST))]
    nameless = lambda rows: [{**x, "did": [{k: v for k, v in d.items() if k != "topic"} for d in x["did"]]} if "did" in x else x for x in rows]
    ids = lambda cards: [c["id"] for c in cards if not c["private"]]
    out, unnamed, asked = {}, [], []
    for p in seen["projects"]:
        told = False
        for t in p["topics"]:
            if t["private"]:
                out[t["id"]] = {"kind": "topic", "private": True, "state": t["state"], **({"list": t["list"]} if "list" in t else {}), "place": t["place"]}
                continue
            told = True
            live = [e for e in t["sessions"] if e["state"] in ALIVE]
            line = re.sub(r" for [^,]+,", ",", t["line"], count=1) if "sat idle for " in t["line"] else t["line"]  # how long it has sat is counted where it is shown, or this changes by the minute
            out[t["id"]] = {"kind": "topic", "project": p["project"], **{k: t[k] for k in ("title", "state", "place")}, "since": None if t.get("since_shut") else t["since"], "line": line,
                            "steps": [{k: s[k] for k in ("n", "name", "done", "work") if k in s} for s in t["steps"]], "cards": ids(t["cards"]),
                            "do": buttons.pressable({**t, "project": p["project"]}, less) if "page" in t else [], "sessions": [session(e) for e in [*live, *[e for e in t["sessions"] if e["state"] not in ALIVE][:EARLIER]]],
                            **{k: t[k] for k in ("about", "description", "made") if t[k]}, **{k: t[k] for k in ("list", "after", "begins", "turn", "act", "ended", "signed", "came_out", "waiting", "time", "quiet", "taking") if k in t},
                            **({"items": [{"ref": i["ref"]} for i in t["items"] if not i.get("private")]} if t.get("items") else {}),
                            "decided": [{k: v for k, v in d.items() if k != "private"} for d in t.get("decided", ()) if not d["private"]],
                            **({"page": paged(t["page"]), "buttons": buttons.for_phone(buttons.of("topic", {**t, "project": p["project"]}), less)} if "page" in t else {}), **({"wait": "took" if t["wait"].get("took") else True} if t.get("wait") else {})}
        named = [session(e) for e in p["sessions"] if e["name"] != PRIVATE_SESSION]
        unnamed += [session(e) for e in p["sessions"] if e["name"] == PRIVATE_SESSION]  # on no topic, so its project would be all it tells
        some = [x for x in p.get("quick") or [] if not x.get("secret")]
        if p["project"] in boxes:
            quick = briefed(some)
        else:
            quick = []
            asked += [{**x, **({"project": p["project"]} if p["project"] else {})} for x in some if x.get("box")]
        if told or ids(p["cards"]) or named or quick:
            out[f"project:{p['project'] or ''}"] = {"kind": "project", "project": p["project"], "queue": p["queue"], "cards": ids(p["cards"]), "sessions": named, "open": list(OPEN),
                                                    **({"quick": quick, **{k: p[k] for k in ("since", "new", "new_at")}} if quick else {})}
    for label in boxes:
        line = out.setdefault(f"project:{label}", {"kind": "project", "project": label, "queue": False, "cards": [], "sessions": [], "open": list(OPEN)})
        line["box"] = True
    if ask:
        out["box"] = {"kind": "box", "project": None, "quick": briefed(sorted(asked, key=lambda x: x["at"]))}
    # the line-up's test runs and how many small wishes there are ride on a project's line: a hub that is older passes both over. The wishes' names stay here
    home = next((w for w in out.values() if w["kind"] == "project"), None)
    if home and seen.get("runs"):
        home["runs"] = seen["runs"]
    if home and seen.get("checks"):  # how many per day; the desk's words stay on the Mac
        home["checks"] = seen["checks"]
    for wish in seen.get("wishes", ()):
        if line := out.get(f"project:{wish['project']}"):
            line["wishes"] = line.get("wishes", 0) + 1
    if unnamed:
        out["project:Private"] = {"kind": "project", "project": "Private", "queue": False, "cards": [], "sessions": unnamed, "open": list(OPEN)}
    return out
