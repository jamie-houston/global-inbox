"""Which buttons a card has, by its kind and its state, for both screens: one table. The screens draw the list they get and
decide nothing, the hub and the Mac refuse a press that isn't in it, and nothing here is told in which view or pane a card is open."""
from core import room, topics

WORDS = {"start": "Start", "room-now": "Start it now", "room-off": "Not any more", "room": "When there is room", "start-off": "Not any more", "first": "First", "off": "Put off", "done": "Done",
         "unblock": "Bring it back", "hand-off": "Hand off", "reopen": "Put it back on the list", "show-plan": "Show me the plan", "took": "I've passed it on", "say": "Ask",
         "go": "Go to session", "reopen-session": "Reopen session",
         "approve": "Approve", "discuss": "Ask", "feedback": "Send feedback", "send": "Send", "see": "See the change", "pics": "Open the pictures",
         "again": "Send again", "enough": "No answer needed", "not-right": "Send feedback", "back": "Bring it back",
         "ok": "OK", "ok-off": "Take the OK back",
         "start-here": "Start it here, in a tab",
         "ask": "Ask", "new": "New topic", "task": "Add as a task",
         "doing": "I'm on it", "snooze": "Put off", "pause": "Pause", "backlog": "Move to backlog", "wait": "Wait until", "due": "Date", "context": "Place",
         "desk": "Hand to the front desk", "unattended": "Run unattended", "store": "Open the task itself",
         "do-it": "Do it", "not-now": "Not now", "cant": "Can't"}
ON_TASK = {"start": "Start a session", "off": "Not on it", "discuss": "Send feedback"}  # the same word says something else on a task. With whom, and where the task is kept, the screens say
MAC = {"go", "reopen-session", "see", "pics", "again", "enough", "pause", "desk", "unattended", "start-here", "start-off"}  # they need a window, a terminal or a session on the Mac
MAC_TASK = {"start", "discuss"}  # on a task these too
HOW_LONG = {"topic": [["Tomorrow", "1"], ["1 week", "7"], ["1 month", "30"]], "card": [["1 hour", "hour"], ["Tomorrow", "day"], ["1 week", "week"], ["1 month", "month"]]}

# (kind, state): in sight | under More. "*": the main one, in blue. "[words]": a box to type in, and the button after it stands beside it.
# "choices": the card's own answers. What a card can't have is left out by `of`.
TABLE = {
    ("topic", "idea"): "*start | start-here room first off done",
    ("topic", "plan"): "|",
    ("topic", "plan, no card"): "*show-plan |",
    ("topic", "question"): "| start start-here",
    ("topic", "window"): "*go |",
    ("topic", "you"): "*unblock |",  # it waits for the user, and nothing says for what
    ("topic", "untold"): "|",  # a change to the plan nobody has read: its own card has the button
    ("topic", "planned"): "*start | start-here room first off done",
    ("topic", "room"): "*room-now room-off | start-here first off done",
    ("topic", "begins"): "go start-off |",  # Start was pressed, and it waits for its turn (core/starts.py)
    ("topic", "failed"): "*start | off done",  # its start didn't work
    ("topic", "works"): "*go hand-off |",
    ("topic", "owed"): "|",  # its session is gone and a question of it waits for a reply to the user: the question's own card has the buttons
    ("topic", "open"): "*go hand-off | off done",
    ("topic", "ended"): "*start | start-here reopen-session room off done",
    ("topic", "blocked"): "*unblock | start start-here done",
    ("topic", "card put off"): "|",  # the card has its way back
    ("topic", "all steps done"): "*done | off",
    ("topic", "done"): "*ok not-right reopen |",  # not signed off yet; `reopen` only where there is no front desk to say Not right to
    ("topic", "signed"): "ok-off |",
    ("card", "plan"): "*approve [A change, a question, anything. Or leave it empty.] feedback off go |",
    ("card", "question"): "choices [Or an answer of your own, or a question back] feedback off go |",
    ("card", "words"): "[Your answer, or a question back] *feedback off go |",
    ("card", "small change"): "choices [Or your own words, or a question] feedback off see |",
    ("card", "typed"): "choices [Or type an answer] send off |",  # who asked hears an answer only: no session is behind it to send feedback to
    ("card", "news"): "choices off |",  # the news job reads the answer, and no session is behind it: no box
    ("card", "try"): "choices [What did you see? Leave it empty if all is well.] feedback off go |",
    ("card", "outside"): "choices [What should be different?] feedback off pics |",  # to and from the person outside (core/guest.py)
    ("card", "queue"): "choices [Or type an answer] send |",  # `gi` can do neither Discuss nor Put off
    ("card", "queue, ended"): "choices [Not right? Say what to do about it] send |",  # what it finished, or where it is stuck
    ("card", "queue, words"): "[Your answer] *send |",
    ("card", "unread"): "*again enough off go |",  # an answer whose session ended without a word
    ("card", "plan, no card"): "*show-plan |",
    ("card", "you"): "*unblock |",
    ("card", "untold"): "*took |",
    ("card", "put off"): "*back |",
    # what a session asks in its own window (core/prompts.py): only this Mac may press there
    ("prompt", "choice"): "choices [Or type an answer] feedback go |",
    ("prompt", "permission"): "choices [No, and say what to do instead] feedback go |",
    ("prompt", "unread"): "go |",
    # what it only wrote in its chat, and a turn that stopped on an error (core/chats.py)
    ("prompt", "chat"): "[Type an answer] *feedback enough go |",
    ("prompt", "error"): "choices [Or say what to do] feedback enough go |",
    ("message", "sent"): "go reopen-session |",
    ("message", "unread"): "*again enough go reopen-session |",
    ("message", "result"): "[What isn't right? Or a question] not-right go reopen-session |",
    ("session", "open"): "go |",
    ("session", "ended"): "reopen-session |",
    ("task", "request"): "*do-it not-now done cant |",
    ("task", "to do"): "*done doing snooze back start | backlog wait due context desk unattended discuss store",  # `back` in place of `snooze` while it is put off
    ("task", "yours"): "*done off snooze back start | wait due context desk discuss store",
    ("task", "session"): "*done snooze back go pause | off wait due context discuss store",  # `off` only if the user marked it too
    ("task", "waiting"): "*done back | wait due context go discuss store",
    ("task", "backlog"): "*back done | context start go discuss store",
    ("project", "any"): "[A question or a new topic] *ask new | task room",
}
NEXT = {("plan", "approve"): "A yes. The build starts. Notes you typed are built in.",  # under a button: what happens next
        ("plan", "feedback"): "Not a yes. Its session changes the plan or answers you, here on this card.",
        **{(state, "feedback"): "Goes to its session. An answer: it goes on and the card closes. A question: the reply comes here." for state in ("question", "words", "small change")},
        ("try", "feedback"): "Not done. Its session mends it or answers you, here.",
        ("outside", "feedback"): "Not a yes. Its session changes it or answers you, here on this card."}
TALK_THERE = "Talk it through in its session"  # what "Go to session" says beside Send feedback
NOT_RIGHT = {"ask": "What isn't right?", "send": "Send to the front desk"}  # what the button asks first, and the one that sends it
SAY = {"plan": "Its buttons are on the plan", "question": "Its buttons are on the question", "owed": "Its buttons are on the question"}


def of(kind, thing, alone=False):
    """{"show": [...], "more": [...], "say": words in place of a button}. Of a button its `id` and `label`; `main`, `mac` (not for the phone), `value` (which
    answer), `args` (the command that goes to that session), `ask` (what it asks first: [words, value] of each). {"box": words}: the box.
    `alone`: is it Overview by itself, with no task list and no worker that starts things?"""
    state, has = STATES[kind](thing, alone)
    show, more = ([b for word in words(half) if has(word.lstrip("*")) for b in made(kind, state, word, thing)] for half in TABLE[kind, state].split("|"))
    if kind == "prompt":
        show = [{**b, "mac": True} if "id" in b else b for b in show]
    return {"show": show, "more": more, "say": SAY.get(state) or thing.get("handing", "") if kind == "topic" else ""}


def words(half):
    """The words of half a row; a box is one."""
    out = []
    for part in half.replace("[", "\n[").replace("]", "]\n").split("\n"):
        out += [part] if part.startswith("[") else part.split()
    return out


def made(kind, state, word, thing):
    ident = word.lstrip("*")
    if word.startswith("["):
        return [{"box": word[1:-1]}]
    if ident == "choices":
        return choices(thing, state)
    out = {"id": ident, "label": WORDS[ident]}
    if word != ident:
        out["main"] = True
    if ident in MAC or kind == "task" and ident in MAC_TASK:
        out["mac"] = True
    if kind == "task":
        out["label"] = ON_TASK.get(ident, out["label"])
    if ident == "snooze" or ident == "off" and kind != "task":
        out["ask"] = HOW_LONG["topic" if kind == "topic" else "card"]
    if kind == "topic":
        if ident == "start":
            step = ahead(thing)
            out["label"] = "Go on" if thing.get("note") else f"Start: {step['name']}" if step and step["n"] else "Make a plan"
        if ident in ("go", "reopen-session"):
            out["args"] = door(thing, ident)["args"]
        if ident == "not-right":
            out["words"] = NOT_RIGHT
    if kind == "card" and (state, ident) in NEXT:
        out["next"] = NEXT[state, ident]
    if kind == "card" and ident == "go" and state in ("plan", "question", "words", "try"):
        out["label"] = TALK_THERE
    return [out]


def choices(c, state):
    """A card's own answers. Blue is the one that is recommended, or what goes on from here."""
    given = {"yesno": [["Yes", "yes"], ["No", "no"]], "todo": [["It works", "it works"]]}.get(c.get("ask")) or [[{"close": "Close it"}.get(v, v) if state == "queue, ended" else v, v] for v in c["choices"]]
    main = 0 if state in ("try", "small change", "outside") else c.get("recommended")
    return [{"id": "answer", "label": label, "value": value, **({"main": True} if n == main else {})} for n, (label, value) in enumerate(given)]


def ahead(t):
    return next((s for s in t["steps"] if not s["done"]), None)


def is_open(t):
    return any(e["state"] in topics.ALIVE for e in t["sessions"])


def door(t, ident):
    """The session of a topic that this button goes to: the one that asks, else the last to begin. None where none can be gone to from here."""
    found = [e for e in t["sessions"] if e.get("args") and (e["state"] in topics.ALIVE) == (ident == "go")]
    return next((e for e in found if e["state"] == "waits"), found[0] if found else None)


def hands_off(t):
    """Is there one session open here that Hand off can be pressed for? `task-session` looks once more, at what it does just now."""
    open_ = [e for e in t["sessions"] if e["state"] in topics.ALIVE]
    one = open_[0] if len(open_) == 1 else None
    return bool(one and not t["private"] and (one.get("live") or one["state"]) == "idle" and one.get("role") not in topics.DESKS
                and not (one.get("shut") or one.get("card")) and one.get("handing") not in ("waits", "noted"))


def topic(t, alone):
    state, step, live = t["state"], ahead(t), is_open(t)
    wait = t.get("wait")
    if t.get("begins") or t.get("failed"):
        state = "begins" if t.get("begins") else "failed"
    elif state == "needs":
        state = t.get("asks") or ("all steps done" if t.get("line") == topics.DONE_ASKED else "untold" if wait and wait.get("took") else "plan, no card" if wait and wait["note"] and t.get("project") else
                                  "window" if any(e["state"] == "waits" for e in t["sessions"]) else "you" if wait else "untold")  # "you" too with a plan and no project: no card can be made of it
    elif state == "works" and not live and any(c.get("waits_for_reply") for c in t["cards"]):
        state = "owed"
    elif state == "done" and t.get("signed"):
        state = "signed"
    elif state == "blocked" and t.get("card_off"):
        state = "card put off"
    elif state in ("planned", "stopped", "idea"):
        state = ("room" if t.get("room") == "waits" else "open" if live else "all steps done" if t["steps"] and not step else "ended" if state == "stopped" else state)
    # what `task-session` would refuse isn't offered
    cards = any(c.get("kind") not in ("task", "step") for c in t["cards"])  # with a card open it isn't done
    planning = not t["steps"] or bool(step) and not step["n"]  # with a question open there may be a plan that waits too, so none is made beside it
    free = not t["private"] and not live and bool(step or not t["steps"]) and not (state == "question" and planning)
    can = {"start": free and not t.get("handed"), "start-here": free and not alone, "done": not cards,
           "room": not (alone or t["private"] or live or t.get("room") or not t.get("project"))}
    can["hand-off"] = hands_off(t)
    can["not-right"], can["reopen"] = not alone, alone  # by itself there is no front desk to read what isn't right
    return state, lambda word: bool(door(t, word)) if word in ("go", "reopen-session") else can.get(word, True)


def card(c, alone):
    """`c`: a card of `task-session cards`, or with `queue` a question of `gi`'s. `off`: it was put off. `typed`: words typed on it are its answer."""
    ask, given = c.get("ask"), c.get("choices")
    if c.get("queue"):
        return ("queue, ended" if c["kind"] != "question" else "queue" if given else "queue, words"), lambda word: True
    if c.get("off"):
        state = "put off"
    elif c["kind"] == "waits":
        state = "untold" if c.get("took") else "plan, no card" if c.get("note") and c.get("under") else "you"
    elif c["kind"] == "unanswered":
        state = "unread"
    elif c["kind"] == "plan":
        state = "plan"
    elif ask in ("send", "heard"):
        state = "outside"
    elif c.get("news"):
        state = "news"
    elif c.get("typed"):
        state = "typed"
    elif given == room.APPROVE:
        state = "small change"
    else:
        state = "try" if ask == "todo" else "question" if given or ask == "yesno" else "words"
    can = {"go": state == "unread" or bool(c.get("asked_by")) or "go" in c.get("actions", ()), "pics": bool(c.get("pics")), "see": bool(c.get("see"))}
    return state, lambda word: can.get(word, True)


def message(m, alone):
    """`m`: of `task-session messages`. `back`: its answer was never read and can go out again. `old`: a result nothing can be said to any more."""
    s = m.get("session")  # with no front desk, feedback on a result needs the session that made it
    state = "result" if m["kind"] == "report" and not m.get("old") and (s or not alone) else "unread" if m.get("back") else "sent"
    return state, lambda word: bool(s) and s["alive"] == (word == "go") if word in ("go", "reopen-session") else True


def prompt(p, alone):
    return p["kind"], lambda word: True


def session(e, alone):
    return "open" if e["state"] in topics.ALIVE else "ended", lambda word: True


def project(p, alone):
    """`own`: there is a task list on this computer itself (adapters/own_tasks.py)."""
    return "any", lambda word: not alone or word == "task" and bool(p.get("own")) or word not in ("task", "room")


def task(t, alone):
    """`t`: an open task as the board has it, with its column as `state`; `asleep`: is it put off; `session`: does one stand on it (true or false). Only the Mac
    knows the rest: `yours` (the user's own mark), `held` (a session or `gi` has it), `gi` (it works on it now), `pause` (there is something to pause)."""
    column, session = t["state"], bool(t.get("session"))
    yours = t.get("yours", column == "doing")
    state = "request" if t.get("request") else column if column in ("waiting", "backlog") else "session" if session else "yours" if yours else "to do"
    repeats, free = bool(t.get("recurring")), not t.get("gi")
    # what the store and `task-session` would refuse isn't offered: another date drops the recurrence, the backlog has no dates, a step stays with its task
    can = {"snooze": not t.get("asleep"), "back": bool(t.get("asleep")) or state in ("waiting", "backlog"), "wait": not repeats,
           "due": not repeats and t.get("source") != "backlog", "backlog": not (repeats or t.get("due") or t.get("step") or t.get("held") or t.get("area") == "inbox"),
           "go": session, "start": free and not session, "desk": free, "unattended": free and "needs-triage" not in (t.get("topics") or ()), "pause": bool(t.get("pause"))}
    if state == "session":
        can["off"] = yours
    if alone:  # the user's own list on this computer: no session is started from it yet, and it has no page of its own to open
        can.update({word: False for word in ("start", "go", "pause", "desk", "unattended", "discuss", "store")}, backlog=not t.get("due"))
    return state, lambda word: can.get(word, True)


STATES = {"topic": topic, "card": card, "message": message, "prompt": prompt, "session": session, "project": project, "task": task}


def for_phone(got, less=()):
    """The same without what only the Mac can do, and without `less`: what a hub that is older than this doesn't know."""
    return {**got, **{half: [b for b in got[half] if not b.get("mac") and b.get("id") not in less] for half in ("show", "more")}}


def pressable(t, less=()):
    """The words of `road.ON_TOPIC` that may be pressed on this topic now: the phone gets them beside its buttons, and an older page draws by them.
    `t`: from `glance(paged=True)`, with its `project`."""
    if t["private"]:
        return []
    got, talk = for_phone(of("topic", t), less), t["page"]["talk"]
    ids = ["say", *(b["id"] for half in ("show", "more") for b in got[half])]
    # under the last reply, where it says that it takes a session
    return [*ids, *(["start"] if "start" not in ids and talk and talk[-1]["needs"] and not is_open(t) and not t.get("handed") else [])]


def of_older(t):
    """The buttons of a topic as a Mac that is older than this table sent it: from its `do`, with today's words."""
    step = ahead(t)
    only_below = t["state"] == "done" or t["state"] == "needs" and not (step and step["n"])  # then Start stands only under a reply that needs work
    do = [w for w in t.get("do") or () if w != "start" or not only_below]
    show, more = ([w for w in half if w in do] for half in (("start", "room-now", "room-off", "unblock", "reopen"), ("room", "first", "off", "done")))
    return {"show": [made("topic", "", w if n or w == "reopen" else f"*{w}", t)[0] for n, w in enumerate(show)], "more": [made("topic", "", w, t)[0] for w in more], "say": ""}
