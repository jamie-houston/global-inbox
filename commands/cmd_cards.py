"""Questions and cards: `task-session ask`, `answer`, `settle`, `later`, `answers`, `took` and `questions`, a plan's card and its note, and the
words a card had as an item in an inbox note. Moved here from bin/task-session as it was.

`ts.` is what stays in `task-session`, looked up at each use (`Lent` there)."""
import collections
import contextlib
import datetime
import glob
import hashlib
import itertools
import json
import os
import re
import subprocess
import sys
import time
import urllib
import uuid

from adapters import news_mac, person as typist
from core import cards as record_cards, decided as record_decided, guest, room as record_room, said as record_said, settings, topics as record_topics, unsaved

ts = None  # set by task-session as it starts

ITEM = re.compile(r"(?ms)^### \[([^\]\n]+)\].*?(?=^### |\Z)")
ANSWER = re.compile(r"(?m)^\*\*Answer:\*\*")


def card_place(p):
    """What a card on this project has as its project: its folder's name, or its label where the folder holds other projects too."""
    return os.path.basename(p["folder"]) if p["only"] else p["label"] or p["name"]


def inbox_of(folder):
    """The project's inbox path if the task's folder is a project with one (or with stories), else None."""
    if not folder:
        return None
    path = os.path.join(ts.VAULT, folder, f"{os.path.basename(folder)} inbox.md")
    if os.path.isfile(path) or os.path.isfile(os.path.join(ts.VAULT, folder, "stories", "README.md")):
        return path
    return None


def inbox_items(text):
    """(slug, start, end) of each item under FOR ME."""
    section = ts.FOR_OWNER.search(text)
    if not section:
        return []
    return [(m[1], section.start(1) + m.start(), section.start(1) + m.end()) for m in ITEM.finditer(section[1])]


KINDS = ("choose", "yesno", "write", "todo", "plan")
KIND_LINE = re.compile(r"(?m)^Kind:[ \t]*(\w+)[ \t]*$")
LATER_LINE = re.compile(r"(?m)^Later:[ \t]*(\d{4}-\d{2}-\d{2})[ \t]*\n?")
CHOICE = re.compile(r"(?m)^\d+\.[ \t]+(.+?)[ \t]*$\n?")
RECOMMENDED = re.compile(r"(?i)\s*\(recommended\)")
# the same kinds on a `Question:` line, which is one line: [yes/no], [todo], [choose: A | B (recommended)]
MARKER = re.compile(r"\s*\[(yes/no|todo|choose:[^\]]*)\]\s*$")


def shape(text, kind, choices):
    """What a card draws. A `choose` with fewer than two choices is a plain written answer."""
    if kind not in KINDS or (kind == "choose" and len(choices) < 2):
        kind = None
    recommended = None
    if kind == "choose":
        recommended = next((i for i, c in enumerate(choices) if RECOMMENDED.search(c)), None)
        choices = [RECOMMENDED.sub("", c).strip() for c in choices]
    return {"text": text, "kind": kind, "choices": choices if kind == "choose" else [], "recommended": recommended}


def parse_item(body):
    """An inbox item's words above `**Answer:**`."""
    named = KIND_LINE.search(body)
    kind = named[1] if named else None
    words = re.sub(r"(?m)^(### \[.*|Task: .*|Topic: .*|Kind: .*|Later: .*)\n?", "", body)
    if kind == "plan":  # a plan to approve: its `- ` summary lines and the file link
        link = re.search(r"(?m)^Plan: \[\[(.+?)\]\][ \t]*\n?", words)
        summary = re.findall(r"(?m)^- (.+?)[ \t]*$", words)
        words = re.sub(r"(?m)^(- .*|Plan: .*)\n?", "", words)
        return {**shape(words.strip(), kind, []), "summary": summary, "file": link[1] if link else None}
    choices = []
    if kind == "choose":
        choices = CHOICE.findall(words)
        if len(choices) >= 2:
            words = CHOICE.sub("", words)
    return shape(words.strip(), kind, choices)


def parse_line(value):
    """The value of a `Question:` line."""
    m = MARKER.search(value)
    if not m:
        return shape(value, None, [])
    text, mark = value[:m.start()], m[1]
    if mark.startswith("choose:"):
        return shape(text, "choose", [c.strip() for c in mark[7:].split("|") if c.strip()])
    return shape(text, "yesno" if mark == "yes/no" else "todo", [])


def due(q):
    return q["until"] <= time.time()


def inbox_notes():
    return ts.in_tops(ts.project_tops(), "* inbox.md")


def inbox_name(path):
    return os.path.basename(path).removesuffix(" inbox.md")


def note_items(text):
    """(slug, the item as it stands, what it asks, the answer in it) of each item under FOR ME."""
    for slug, start, end in inbox_items(text):
        item = unsaved.cut(text[start:end])  # it can't be refused here: the rest of the question would be lost
        body, *answer = ANSWER.split(item, maxsplit=1)
        named = re.search(r"(?m)^Task: (t[A-Za-z0-9]+)\s*$", body)
        later, topic = LATER_LINE.search(body), ts.TOPIC_LINE.search(body)
        yield slug, item, {"task": named[1] if named else None, **parse_item(body), "later": later[1] if later else None,
                                      **({"topic": topic[1]} if topic else {})}, answer[0].strip() if answer else ""


def as_question(card):
    """A card of the record in the words the rest of this file uses."""
    return {"key": card["key"], "task": card.get("todo"), "project": card.get("project"), "text": card["text"], "kind": card.get("ask"),
            "choices": card.get("choices") or [], "recommended": card.get("recommended"), **({"summary": card.get("summary") or [], "file": card.get("note")} if card.get("ask") == "plan" else {}),
            **({"topic": card["topic"]} if card.get("topic") else {})}


def shut(card):
    """Is this a card a session may not read? One that stood in a note, and nobody knows whose it is, still may be."""
    return bool(card.get("private") and not card.get("moved") and not card.get("mac"))


def all_cards():
    return record_cards.all_of(ts.book())


def shown_card(card):
    """What may be printed of it now, with its `card`, the record's line. Of a private one a session gets its id, which works as a key, and no word."""
    if ts.HIDE and shut(card):
        return {**as_question({"key": card["id"], "project": card.get("project"), "text": ts.HIDDEN}), "until": card["until"], "card": card}
    return {**as_question(card), "until": card["until"], "card": card}


def open_questions():
    """Every card that waits for the user, put off or not."""
    return [shown_card(c) for c in all_cards().values() if not c["end"]]


def answered_questions():
    """The answered ones that no session has: neither handed to one nor said to be dealt with. Each with its `answer`."""
    log, live = {m["id"]: m for m in ts.said_log()}, ts.app.running_ids()
    return [{**shown_card(c), "answer": log[c["said"]]["text"], "answered": log[c["said"]]["at"]} for c in all_cards().values()
            if c["end"] and c["end"]["how"] == "answered" and c["said"] in log and not log[c["said"]]["over"] and not log[c["said"]].get("hermes")
            and not (c.get("news") and log[c["said"]]["text"] in ts.NEWS_CHOICES)  # the news job's own
            and untaken(log[c["said"]], live)]


def untaken(m, live):
    """Has nobody this answer, or did the session that asked end on it without a word? Then the project's next one has to see it. A task's own comes back as a card (`lost`)."""
    if not m["sent"]:
        return ts.stands(m, live)[0] in ("saved", "held")
    if m["task"] or ts.stands(m, live)[0] != "ended":
        return False
    found = ts.app.history(m["sent"].get("sid"))
    return not (found and ts.app.heard(found, m["sent"]["start"], m["mark"])[1])


def for_the_desk():
    """The answers that wait for the front desk: all that nobody has, but for those a task's own session gets with `continue`."""
    tasks = {t["id"]: t for items in ((ts.load_cache()["tasks"] or {}).get("columns") or {}).values() for t in items}
    own = lambda q: ts.mac_session(tasks.get(q["card"].get("todo")) or {"description": ""})
    return [q for q in answered_questions() if not own(q) or ts.is_desk(own(q)[0])]


def answered_on(tid):
    """[(the question, the user's words)] of what was answered on a task. Who hears it isn't known here, so of a private one only that there is one."""
    cards = [c for c in all_cards().values() if c.get("todo") == tid and c["end"] and c["end"]["how"] == "answered"]
    log = {m["id"]: m for m in ts.book().log()} if cards else {}
    return [(c["text"], log[c["said"]]["text"]) if not shut(c) and (not log[c["said"]].get("private") or log[c["said"]].get("moved") or log[c["said"]].get("mac")) else (ts.HIDDEN, ts.HIDDEN)
            for c in cards if c["said"] in log]


def find_card(key):
    """The open card of this key or id."""
    card = record_cards.find(all_cards(), key)
    if card and not card["end"]:
        return card
    if card and card["end"]["how"] == "replaced":  # it was named by its id: by its key it would be the new one
        raise ts.Gone(f"the {'plan' if card.get('ask') == 'plan' else 'card'} changed since it was shown, so nothing is saved. Look again: its card has the new one")
    raise ts.Gone(f"already {card['end']['how']}: {key}" if card else f"no unanswered question {key!r}; see: task-session questions")


def close_card(card, how, *said, **more):
    """The first one counts: told so if it closed since it was looked at."""
    try:
        record_cards.close(ts.book(), card["id"], how, *said, **more)
    except record_cards.Closed as e:
        raise ts.Gone(f"already {e}: {card['id'] if shut(card) and ts.in_session() else card['key']}")


def put_off(key, until):
    card = find_card(key)
    try:
        record_cards.snooze(ts.book(), card["id"], until)
    except record_cards.Closed as e:
        raise ts.Gone(f"already {e}: {key}")


def let_go(columns):
    """A task that is closed takes its open cards along: only if it is among the closed ones and not among the open. A list that lacks it says nothing."""
    ids = lambda done: {t["id"] for name, items in columns.items() if (name == "done") is done for t in items}
    closed = ids(True) - ids(False)
    for c in [c for c in all_cards().values() if not c["end"] and c.get("todo") in closed]:
        with contextlib.suppress(ts.Gone):
            close_card(c, "settled", why="its task is closed")


def question_key(tid, value):
    return f"{tid}:{hashlib.sha1(value.encode()).hexdigest()[:6]}"


def questions():
    tasks = ts.open_tasks(every=True)
    by_id = {t["id"]: t for t in tasks}
    threads, in_main = ts.told_threads(), ts.state()["in_main"]
    found = [q for q in open_questions() if due(q)]
    for q in found:
        t = by_id.get(q["task"])
        if t:
            q["title"] = t["title"]
        q["session"] = bool(t and (ts.mac_session(t) or t["id"] in in_main))
        q["thread"] = threads.get(q["key"], [])
        if q["text"] != ts.HIDDEN:  # of a private one, not even since when
            q["at"] = datetime.datetime.fromtimestamp(q["card"]["at"]).astimezone().isoformat(timespec="seconds")
        del q["until"], q["card"]
    return json.dumps(found, indent=1)


WALL = 240  # characters of one paragraph on a card before `ask` says so


def asked_words(text):
    """The words as typed, their lines kept; `-`: the lines of stdin."""
    if text != "-":
        return "\n".join(" ".join(line.split()) for line in text.splitlines()).strip()
    text = "\n".join(sys.stdin.read().splitlines()).strip("\n")
    ts.refuse(unsaved.told(text), "ask", text)
    return text


def open_inbox(path, area):
    """The inbox's text; that of an empty one if there is no file yet."""
    name = os.path.basename(path).removesuffix(" inbox.md")
    body = ts.read(path) if os.path.isfile(path) else (
        f"---\ntype: inbox\nproject: {name}\narea: {area}\ntodoist-label: \n---\n\n"
        f"## FOR {ts.ME.upper()}\n\n## FROM {ts.ME.upper()}\n")
    if not ts.FOR_OWNER.search(body):
        raise ts.Stop(f"{path} has no `## FOR {ts.ME.upper()}` heading; not saved")
    return body


def asked_slug(words):
    slug = re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")
    if not slug:
        raise ts.Stop(f"not a slug: {words!r}")
    return slug


def numbered(slug):
    """slug, slug-2, slug-3 …: the first that is free is taken."""
    return itertools.chain([slug], (f"{slug}-{n}" for n in itertools.count(2)))


def item_text(slug, text, rest, kind, topic):
    """An item as it stands in an inbox. `rest`: the lines between the words and `Topic:`. A line of the words that would read as a part of the
    item gets a space before it."""
    parts = r"#{2,3} |(?:Task|Topic|Kind|Later):|\*\*Answer:\*\*" + {"choose": r"|\d+\.[ \t]", "plan": "|- |Plan: "}.get(kind, "")
    text = re.sub(rf"(?m)^(?={parts})", " ", text)
    return f"### [{slug}]\n{text}\n{rest}{ts.topic_line(topic)}" + (f"Kind: {kind}\n" if kind else "") + "\n**Answer:**\n\n"


def with_answer(item, text):
    mark = ANSWER.search(item)
    return f"{item[:mark.end()]} {text}{item[mark.end():]}" if mark else f"{item.rstrip()}\n\n**Answer:** {text}\n\n"


def without_answer(item):
    mark = ANSWER.search(item)
    return f"{item[:mark.end()]}\n\n" if mark else item


def with_later(item, day):
    """The item put off until this day, or with None not any more."""
    body, *rest = re.split(r"(?m)^(?=\*\*Answer:\*\*)", item, maxsplit=1)
    body = LATER_LINE.sub("", body)
    return "".join([f"{body.rstrip()}\nLater: {day}\n\n" if day else body, *rest])


def at_the_end(body, item):
    """The note with this item as the last one under FOR ME."""
    end = ts.FOR_OWNER.search(body).end(1)
    return body[:end].rstrip("\n") + "\n\n" + item.rstrip("\n") + "\n\n" + body[end:]


def talked_over(ask, where, fits):
    """The open card of this kind at `where` that `fits` and had feedback since it was filed: one filed again takes its place. Or None."""
    talked = record_said.talk(ts.book().log(), time.time())
    return next((c for c in all_cards().values() if not c["end"] and c.get("ask") == ask and c["key"].startswith(f"{where}:")
                 and c["key"] in talked and talked[c["key"]][-1]["at"] >= c["at"] and fits(c)), None)


def new_question(q, project, tid, slugs, also=lambda card: (), by=None, stands=None):
    """Put a card in the record and note who asked: its key. `slugs`: names for it, the first that no card ever had is taken.
    `also(card)`: lines that go in with it.
    `stands`: the key of an open card that this one takes the place of."""
    home = f"{project or tid}:"
    path = next((p for p in inbox_notes() if inbox_name(p) == project), None)
    waiting = {f"{home}{slug}" for slug, *_ in note_items(ts.read(path))} if path else set()  # written by hand just now, not taken in yet
    with ts.book().record.alone():
        if ts.cards_away():  # `back cards` puts that there before it takes this lock
            raise ts.Stop("not asked: the cards are in the inbox notes for an older version now, which would never show this one. Ask again in a minute. If it says this again, an undo broke off: `global-inbox install mac` ends it")
        cards = all_cards()
        used = {c["key"] for c in cards.values()} | waiting
        key = stands or next(k for k in (home + s for s in slugs) if k not in used)
        lines, _ = ts.new_card({**q, "task": tid, "later": None}, key, key, project, sum(c["key"] == key for c in cards.values()), cards if stands else {}, [[by or ts.own_id() or os.environ.get("CODEX_THREAD_ID"), time.time()]])
        ts.book().put(*lines, *also(lines[-1]))
    return key


def card_link(name):
    if not ts.PAGE:  # the card is filed and answered without its link
        return f"(no link: {settings.says('page')})"
    return f"{ts.PAGE}/#{urllib.parse.quote(name, safe=':')}"


def asked_as(key):
    return f"\nName it in chat with its link: {card_link(key)}{still_open(key)}" if not ts.ALONE else still_open(key)


def ask(where, text, kind=None, choices=(), slug=None, topic=None, looked=None):
    """A question for the user on a project (its label, note name or folder) or on a task."""
    if not text.strip():
        raise ts.Stop("the question is empty")
    choices = [" ".join(c.split()) for c in choices]
    if choices:
        if len(choices) < 2 or not all(choices) or any(c in x for x in choices for c in "|[]"):
            raise ts.Stop("give --choice at least twice, without | [ ] in them")
        kind = "choose"
    topic = ts.known_topic(topic) if topic else ts.own_topic()
    slug = asked_slug(slug) if slug else None
    project, tid, t = ts.asking_project(where), None, {}
    if project:
        path = inbox_of(project["folder"])  # it may have none: the card is in the record
    else:
        try:
            tid = ts.task_id(where)
            t = ts.task(tid)
            path = inbox_of(t.get("folder"))
        except ts.Gone as e:
            raise ts.Gone(f"no active project {where!r}, and {e}")
        except ts.Stop as e:
            raise e if tid else ts.Stop(f"no active project {where!r}, and it is no task id")
    slugs = numbered(slug) if slug else (f"q-{tid[-6:]}-{n}" for n in itertools.count(1)) if tid and path else iter(lambda: f"{'' if tid else 'q-'}{uuid.uuid4().hex[:6]}", None)
    key = new_question({**shape(text, kind, choices), "topic": topic, "title": t.get("title"), "looked": looked}, inbox_name(path) if path else project and card_place(project), tid, slugs)
    return f"asked as {key}; stop here until {ts.OWNER} answers{asked_as(key)}{'' if topic else ts.no_topic()}{cut_line(text)}"


def cut_line(text):
    """Said to who files a card whose line in the lists is cut off."""
    line = record_cards.gist(text)
    return f"\nIn the lists it is cut off: “{line}” Start the next one with one short question in **bold**." if line.endswith("…") and not text.strip().endswith("…") else ""


def still_open(key):
    """This session's other open cards on the same task or project, named when it asks again: an answer given in its chat
    leaves the card open unless the session saves it. It closes none."""
    cards = all_cards()
    new, me = record_cards.find(cards, key), ts.own_id() or os.environ.get("CODEX_THREAD_ID")
    on = "todo" if new.get("todo") else "project"
    rows = []
    for c in cards.values():
        if me and not c["end"] and c.get("by") == me and c["id"] != new["id"] and c.get(on) == new[on]:
            hide = shut(c) and ts.in_session()
            words = " ".join(c["text"].split())
            rows.append(f"\n- {c['id'] if hide else c['key']}: {ts.HIDDEN if hide else words if len(words) <= 60 else words[:60] + '…'}")
    if not rows:
        return ""
    return (f"\nYour other cards still open here. For each one {ts.OWNER} has already answered: `task-session answer KEY \"<{ts.OWNER}'s words>\"`; "
            "for one that no longer matters: `task-session settle KEY \"<why>\"`." + "".join(rows))


def ask_plan(project, text, summary, file, slug=None, topic=None, mac_only=False):
    """A plan waiting for the user's review: Approve / Send feedback / Put off."""
    summary = [" ".join(x.split()) for x in summary if x.strip()]
    file = (file or "").strip().removeprefix("[[").removesuffix("]]")
    if not text.strip() or not file or not 1 <= len(summary) <= 3:
        raise ts.Stop("a plan needs a line of text, one to three --summary lines and a --file")
    if not re.fullmatch(r"[\w .-]+", file) or any(c in x for x in (text, *summary) for c in "[]"):
        raise ts.Stop("the file is a note name (letters, digits, space . -), and no [ ] in the words")
    topic = ts.known_topic(topic) if topic else ts.own_topic()
    found = ts.asking_project(project)
    if not found:
        raise ts.Stop(f"no active project {project!r}")
    path = inbox_of(found["folder"])
    words = plan_text(file)
    if words is None:  # a yes needs the note, so this card could never get one
        raise ts.Stop(f"not filed: there is no note {file!r} under {ts.tops_said()}, so {ts.OWNER} could never approve it")
    above = ts.read(plan_path(file)).partition(words)[0].count("\n") if words else 0  # the lines before the part the card keeps
    ts.refuse(unsaved.told("\n" * above + words, f" of the note [[{file}]]"), "ask", words)
    said = "it is on no topic, so its steps aren't kept: --topic NAME puts it on one"
    if topic and not record_topics.headings(words):
        said = "no steps found in it: head its parts `## Chunk N: words`, and `## Release` if something goes live only after them"
    with ts.locked("topics.lock") if topic else contextlib.nullcontext():
        where = inbox_name(path) if path else card_place(found)
        # filed again after feedback on it: the same plan, so it takes that card's place
        old = talked_over("plan", where, lambda c: c.get("note") == file) or {}
        key = new_question({**shape(text, "plan", []), "summary": summary, "file": file, "topic": topic, "mac": mac_only or bool(old.get("mac"))}, where, None, numbered(asked_slug(slug or f"plan-{file}")),
                           lambda card: ts.step_lines(topic, file, words, bool(card.get("private")), mac=bool(card.get("mac"))) if topic else (), stands=old.get("key"))
        if topic:
            ts.on_plan(topic)
            said = ts.steps_found(topic, file) if record_topics.headings(words) else said
    return f"filed as {key}; {ts.OWNER} approves, changes or discusses it from the card; {said}{asked_as(key)}{cut_line(text)}{ts.near_choices(found, words)}"


def plan_path(file):
    """The note of this name under `note_tops`, or None. A name has no folders in it, and what a link leads to counts as where it is:
    never anything private, or outside those folders."""
    return next(iter(plan_paths(file)), None)


def plan_paths(file):
    """Every note of this name, as `plan_path` takes them: one file once, however it was reached. One in an `archive` folder only if no other has the name."""
    if "/" in file:
        return []
    tops = [f"{os.path.realpath(ts.VAULT)}/{top}/" for top in ts.note_tops()]
    found = {os.path.realpath(p): p for p in ts.in_tops(ts.note_tops(), f"{glob.escape(file)}.md")}
    notes = [p for real, p in found.items() if any(real.startswith(t) for t in tops) and not ts.private_rules.is_private(real)]
    return [p for p in notes if "archive" not in os.path.relpath(p, ts.VAULT).split("/")] or notes


def check_plan_note(file):
    """Stop if two notes have this name: the card would be made from whichever comes first. Or if the note would show whole, without buttons for its parts and choices (`inParts` in core/plan.js).
    A note that has had a card may be shown again as it is (the Mac's "Show the plan" comes this way). Without a note `ask_plan` says so."""
    name = file.strip().removeprefix("[[").removesuffix("]]")
    paths = plan_paths(name)
    if len(paths) > 1:
        where = " and ".join(os.path.relpath(p, ts.VAULT) for p in paths)
        raise ts.Stop(f"not filed: {len(paths)} notes have this name, {where}: give the new plan's note a name of its own")
    path = next(iter(paths), None)
    if not path or any(c.get("note") == name for c in all_cards().values()):
        return
    text = re.sub(r"(?ms)^\s*```.*?(^\s*```|\Z)", "", note_body(path))
    parts = re.search(r"(?mis)^##[ \t]+parts[ \t]*$(.*?)(?=^##[ \t]|\Z)", text)
    missing = "a heading `## Parts`" if not parts else None if re.search(r"(?m)^###[ \t]", parts[1]) else "a `###` line under `## Parts`"
    if missing:
        raise ts.Stop(f"not filed: the note lacks {missing}, so it would show whole, with no buttons. Write under `## Parts` a `### one plain line` "
                      "and its text for each part and, if there is something to pick, `## Choices` with a `### question?` and two or more `-` answers, the recommended one first")


def plan_text(file):
    """What a plan's note says now, without its frontmatter and its session log: writing that changes no plan. None if there is no such note."""
    path = plan_path(file)
    return note_body(path) if path else None


def note_body(path):
    return re.split(r"(?m)^## Session log[ \t]*$", re.sub(r"\A---\n.*?\n---[ \t]*\n", "", ts.read(path), flags=re.S))[0].strip()


def plan_fields(file):
    """What a card keeps of its plan: the text, unless that names a private note, and what it is known by."""
    text = plan_text(file) if file else None
    if text is None:
        return {}
    return {"plan_is": hashlib.sha256(text.encode()).hexdigest(), **({} if ts.private_rules.names_private(text) else {"plan": text})}


def still_that_plan(card):
    """Stop if the note says something else than when the user was asked: a yes to the old words isn't one to these. The card is made again with the new ones."""
    now = plan_fields(card.get("note"))
    if card.get("note") and not now:
        raise ts.Unused("note", "the plan's note can't be found, so your answer isn't saved. The card stays open")
    if now.get("plan_is") == card.get("plan_is"):
        return
    made_again(card, now)
    raise ts.Unused("changed", "the plan changed after this card was made, so your answer isn't saved. The card is there again: look at the plan once more")


def says_yes(text):
    """Is this answer to a plan a yes to its very words? One that asks for a change, or says no, counts whatever the note says by now."""
    return not re.match(r"(?i)(change|no)\b", text)


def made_into(card):
    """The open card that a plan's card was made into when its note changed, or the card itself."""
    first = card.get("first") or card["id"]
    return next((c for c in all_cards().values() if not c["end"] and c.get("first") == first), card) if card["end"] and card["end"]["how"] == "replaced" else card


def made_again(card, now, until=0):
    """The card of a plan whose note changed, once more with what the note says `now`; the old one ends. `until`: it stays put off until then."""
    new = {k: v for k, v in card.items() if k in ("ev", "key", "ask", "text", "summary", "note", "project", "todo", "title", "topic", "by", "hand", "was", "private", "moved", "mac", "screen", "looked")}
    new.update(now, id=ts.made_up("plan", card["id"], now.get("plan_is")), at=time.time(), first=card.get("first") or card["id"], **({"until": until} if until else {}))
    with ts.book().record.alone():
        try:
            steps = ts.step_lines(new["topic"], new["note"], plan_text(new["note"]), bool(new.get("private")), mac=bool(new.get("mac"))) if new.get("topic") in ts.topics_kept()[0] else ()
            ts.book().put(new, record_cards.ending(record_cards.open_one(ts.book(), card["id"]), "replaced"), *steps, known=True)  # in this order, and the same id each time: cut off in between, the plan is still there, once
        except record_cards.Closed as e:
            raise ts.Gone(f"already {e}: {card['id'] if shut(card) and ts.in_session() else card['key']}")


PLAN_STILL = 2 * 60  # seconds a plan's note is left alone before its card follows it, or each save would make one


def plans_again():
    """The open card of a plan whose note says something else by now is made again, so that it shows what a yes would be to. One whose note isn't
    there stays as it is: a sync may be moving it. So does one with two notes of its name, as nothing says which is meant. A yes to the old words is refused before that too (`still_that_plan`)."""
    for card in [c for c in all_cards().values() if not c["end"] and c.get("ask") == "plan" and c.get("note")]:
        paths = plan_paths(card["note"])
        try:
            if len(paths) != 1 or time.time() - os.path.getmtime(paths[0]) < PLAN_STILL:
                continue
            now = plan_fields(card["note"])
        except OSError:  # it went this very moment
            continue
        if now and now["plan_is"] != card.get("plan_is"):
            with contextlib.suppress(ts.Gone):
                made_again(card, now, card["until"] if card["until"] > time.time() else 0)


def plan_of(key, as_json=False):
    """An open plan's text, for the Overview tab; with `as_json` also the text of the last ended card of the same note, so the
    tab can say which parts are as before. A card that names a private note keeps no text: then the note is read, never for a session.
    One that was answered is read by its id, as a later card may have its key."""
    card = all_cards().get(key)
    card = card if card and card["end"] and card["end"]["how"] == "answered" else find_card(key)
    if card.get("ask") != "plan":
        raise ts.Stop("that card is no plan")
    text = card.get("plan")
    if ts.in_session() and (shut(card) or text is None):
        raise ts.Stop("that plan is private: read it on the Mac")
    if text is None:
        text = plan_text(card["note"]) if card.get("note") else None
    if text is None:
        raise ts.Stop(f"there is no note {card.get('note')!r}")
    if not as_json:
        return text
    older = [c for c in all_cards().values() if c["end"] and c.get("note") == card.get("note") and c.get("plan") and not (ts.in_session() and shut(c))]
    before = max(older, key=lambda c: (c["end"]["at"], c["at"]))["plan"] if older else None
    return json.dumps({"plan": text, "before": before}, ensure_ascii=False)


def on_card(card, private=False):
    """Whether what is said on this card is private, for `said_line`. `private`: it is for another reason, whatever the card."""
    return {"private": private or bool(card.get("private")), "moved": bool(card.get("moved")) and not private, "mac": bool(card.get("mac")) and not private}


def asked_for(card, sid):
    """The question's words for the session that gets the answer or the talk: a private one's only if it asked."""
    return ts.HIDDEN if shut(card) and sid != card.get("by") else card["text"]


def task_of(card):
    """The open task a card is about, or None."""
    return next((t for t in ts.open_tasks() if t["id"] == card["todo"]), None) if card.get("todo") else None


def typed_to_hermes(card):
    """Do words typed on this card go to Hermes, as an answer? On a task's card or a mail rule's they don't: somebody has to read those."""
    return bool(card.get("hermes")) and not (card.get("todo") or card.get("only_buttons"))


def for_hermes(card, text):
    """Does this answer go to Hermes? Typed words on a task's card or a mail rule's don't: somebody has to read those, so they go as on any card."""
    return bool(card.get("hermes")) and (typed_to_hermes(card) or text.lower() in {c.lower() for c in card["choices"]})


def save_answer(card, text, mid=None, after=(), pressed=False):
    """The answer, its card's end and that it is held, in one write; `after`: lines that go with them. `mid`: the message's id, if it has one already.
    -> (that id, the session that gets it or None, the card's task, why nobody can be told or None, does this very session have it)"""
    why = record_cards.unfit(card, text)
    if why:
        raise ts.Unused("empty", why)
    if card.get("ask") == "plan" and says_yes(text):
        still_that_plan(card)
    if record_room.asks(card):
        ts.still_that_change(card, text)
    theirs = card.get("ask") in guest.KINDS or card.get("hermes") and not pressed  # `pressed`: on the phone, whatever run takes it in
    if theirs and any(os.environ.get(k) for k in ts.SESSION_ENV):
        raise ts.Stop(f"not saved: only {ts.OWNER} presses this one, in Overview or on the phone")
    sent = ts.sent_out(card) if card.get("ask") == "send" and text == guest.SEND else None
    key, tid = card["key"], card.get("todo")
    ts.no_answers_away()
    t, gets, away, private = None, None, None, False
    if for_hermes(card, text):  # it goes to Hermes (`send_asks`), to no session and not to the desk
        said = ts.said_line("answer", text, key=key, about=card["text"].replace("**", ""), mark=f"A: {text}", screen=True, hermes=card["hermes"], **on_card(card))
        close_card(card, "answered", said, said=said["id"], after=after)
        drop_extras(key)
        return said["id"], None, None, None, False
    try:
        t = task_of(card)
        gets = None if card.get("news") and text in ts.NEWS_CHOICES else ts.hears(card, t)  # a yes is the news job's, and starts its own
        private = gets is not None and bool(ts.why_private(gets, time.time()))
    except (ts.Stop, subprocess.TimeoutExpired) as e:  # who gets it can't be told
        away, private = e, True
    # Saved by the session that would hear it, as the user said it in its chat: nothing to tell or keep for it. A plan's still goes to the desk.
    mine = not away and (card.get("ask") != "plan" or ts.ALONE) and bool(ts.own_id()) and ts.own_id() == (card.get("by") if gets is None else gets)
    if mine:
        gets = None
    said = ts.said_line("answer", text, key=key, task=tid, project=ts.project_of(as_question(card), t), about=card["text"], mark=f"A: {text}", topic=ts.topic_of(card, tid), mid=mid,
                        screen=not ts.own_id(), **on_card(card, private))  # `screen`: pressed in Overview or on the phone, by no session
    held = [ts.passed_line(said["id"], "held")] if gets is not None or away else []  # in the same write: cut off after it, somebody still hears it
    if card.get("choices") == ts.ROOM_CHOICES and text == ts.ROOM_CHOICES[1]:
        held = [ts.passed_line(said["id"], "over")]  # what a look proposed is left: nobody has anything to do with that
    if card.get("news") and text == ts.NEWS_CHOICES[1]:
        held = [ts.passed_line(said["id"], "over")]  # quiet: nobody has anything to do with that
    if record_room.asks(card):
        does, over = ts.change_answered(card, text, bool(said.get("private")))
        held = [*does, *([ts.passed_line(said["id"], "over")] if over else held)]
    if sent:
        held = [*sent, ts.passed_line(said["id"], "over")]  # it is on its way: no session has anything to do with that
    close_card(card, "answered", said, *held, said=said["id"], after=after)
    drop_extras(key)
    return said["id"], gets, t, away, mine


def answer(key, text):
    card = find_card(key)
    text = " ".join(text.split())
    if card.get("news") and typist.agent():  # a yes starts a session, so it is the person's own press
        raise ts.Stop(f"only {ts.OWNER} answers this one, in Overview")
    if card.get("news") and text not in ts.NEWS_CHOICES:  # no session would get any other words
        raise ts.Stop(f"not saved: this card takes {ts.NEWS_CHOICES[0]} or {ts.NEWS_CHOICES[1]} only")
    if card.get("news") and text == ts.NEWS_CHOICES[0] and not (news_mac.there() and card["news"]["look"] in news_mac.on()):
        raise ts.Stop("this look for news isn't in the settings any more, so a yes would start nothing. Not now puts the card away")
    if ts.ALONE and ts.any_session() and ts.is_desk(ts.own_id()) and not (text and re.search(rf"(?<!\w){re.escape(text)}(?!\w)", ts.app.last_typed(ts.own_id()), re.I)):
        raise ts.Stop(f"not saved: that isn't in what {ts.OWNER} typed to you last. Ask them, and save their answer as they typed it")
    mid, gets, t, away, mine = save_answer(card, text)
    if card.get("news") and text in ts.NEWS_CHOICES:  # the job reads it: no session is told
        if text != ts.NEWS_CHOICES[0]:
            return "saved."
        return "saved. " + ("It starts now." if news_mac.kickstart() else "The job starts it at its next look.")
    if for_hermes(card, text):
        ts.send_asks()
        return "saved. Hermes gets it; what it did stands under your answer in Messages."
    try:
        if away:
            raise away
        told = (f"It isn't typed to you. Once it is written where it belongs: task-session took {card['id'] if shut(card) and ts.in_session() else card['key']}"
                if mine else ts.deliver(card, gets, mid, t))
    except (ts.Stop, subprocess.TimeoutExpired) as e:  # it is saved: a retry would find no open question
        told = f"Its session was not told: {ts.gist_of(e)}"
    return f"saved. {told}"


def drop_extras(key):
    """A closed question's thread."""
    spoken = record_said.talk(ts.book().log(), time.time()).get(key)
    if spoken:
        ts.note_passed(max(spoken, key=lambda m: m.get("asked", m["at"]))["id"], "closed")


def settle(key, why):
    """Close a question nobody needs to answer. Unlike `answer` it does not speak as the user."""
    why = " ".join(why.split())
    if not why:
        raise ts.Stop("say why it is settled")
    card = find_card(key)
    if (card.get("ask") == "heard" or card.get("hermes")) and any(os.environ.get(k) for k in ts.SESSION_ENV):
        raise ts.Stop(f"only {ts.OWNER} closes this one: it holds answers they haven't looked at")
    close_card(card, "settled", why=why, private=bool(ts.private_rules.names_private(why) or ts.why_private(ts.own_id(), time.time())))
    drop_extras(card["key"])
    return f"settled: {ts.HIDDEN if shut(card) and ts.in_session() else ' '.join(card['text'].split())} → {why}"


def later(key, when):
    day = (datetime.date.today() + datetime.timedelta(days={"tomorrow": 1, "week": 7}[when])).isoformat()
    put_off(key, ts.midnight(day))
    return f"hidden until {day}"


def answers(where=None, ids=False):
    """What `route` prints of a project: its open cards, and the user's answers that nobody took. Without one: the answers that wait for the front desk."""
    if not where:
        found = for_the_desk()
        if ids:  # for the desk's hook: not what was typed to it already
            told = ts.desk_told()
            return "\n".join(q["card"]["id"] for q in found if f"answer:{q['card']['id']}" not in told)
        return TAKE + "\n".join(answer_rows(found)) if found else "No answer is waiting."
    found = ts.asking_project(where) or next((p for p in ts.project_notes() if where in (p["label"], p["name"], os.path.basename(p["folder"]))), None)
    if not found:
        raise ts.Stop(f"no project {where!r}")
    mine = lambda qs: [q for q in qs if q["project"] in (os.path.basename(found["folder"]), card_place(found))]

    asked, answered = mine(open_questions()), mine(answered_questions())
    out = ["\n".join(map(card_rows, asked)) or "No open card."]
    if answered:
        out.append(TAKE + "\n".join(answer_rows(answered)))
    return "\n\n".join(out)


TAKE = "Answered, and nobody took it yet. Once it is dealt with: task-session took KEY\n"


def day_said(at):
    """month, day and time, of a moment in seconds or as ISO words; "" without one."""
    if not at:
        return ""
    d = datetime.datetime.fromtimestamp(at) if isinstance(at, (int, float)) else datetime.datetime.fromisoformat(at).astimezone()
    return f"{d:%b} {d.day}, {d.hour}:{d:%M}"


def card_rows(q, name=None):
    kind = {"todo": " (to try or do)", "yesno": " (yes or no)", "plan": f" (a plan: [[{q.get('file')}]])", "send": f" ({ts.OWNER}'s Send: a session can't answer it)", "heard": f" ({ts.HEARD})"}.get(q["kind"], "")
    off = "" if due(q) else f", put off until {datetime.datetime.fromtimestamp(q['until']):%Y-%m-%d %H:%M}"
    when = "" if q["text"] == ts.HIDDEN else f", asked {day_said(q['card']['at'])}" + (f", answered {day_said(q['answered'])}" if q.get("answer", ts.HIDDEN) != ts.HIDDEN else "")
    rows = [f"- {name or q['key']}{kind}{off}{when}", *q["text"].split("\n"), *(f"· {x}" for x in q.get("summary") or []),
            *(ts.heard_rows(q["card"]) if q["kind"] == "heard" and q["text"] != ts.HIDDEN else ()),
            *(f"{i}. {c}{' (recommended)' if i - 1 == q['recommended'] else ''}" for i, c in enumerate(q["choices"], 1)),
            *([] if ts.ALONE else [card_link(name or q["key"])])]
    return "\n  ".join(rows)


def answer_rows(found):
    names = collections.Counter(q["key"] for q in found)
    return [f"{card_rows(q, q['card']['id'] if names[q['key']] > 1 else None)}\n  → {ts.READ_AT if q['answer'] == ts.HIDDEN else q['answer']}" for q in found]  # its id works as a key, and is its own


def passed_on():
    """Answers of the last day, pressed in Overview or on the phone, that another session has or gets: one line each, after the message's id.
    The front desk may have asked the same in its chat, which would still look open."""
    waiting, main = {q["card"]["said"] for q in for_the_desk()}, ts.state()["main"]
    one = lambda words: " ".join(str(words).split())[:160]
    return "\n".join(f'{m["id"]}\t"{one(m["about"])}" → {one(m["text"])}' for m in ts.said_log()
                     if m["kind"] == "answer" and m.get("screen") and m["at"] > time.time() - 86400
                     and ((m["sent"] or {}).get("sid") != main if m["sent"] else not m["over"] and m["id"] not in waiting))


def took(keys, nothing=False):
    """These answers are dealt with, and what came of each is kept: the line in the project's `decisions.md` that names its card, or that `nothing` was decided.
    A session is refused one that has neither. The user's own press isn't: `decided --missing` goes on naming it."""
    cards, ids, waiting = all_cards(), [], {q["card"]["id"] for q in answered_questions()}
    for key in dict.fromkeys(keys):
        ended = {k: c for k, c in cards.items() if c["end"] and c["end"]["how"] == "answered"}
        card = record_cards.find({k: c for k, c in ended.items() if k in waiting}, key) or record_cards.find(ended, key)  # of two with one name, one that is still there
        if not card:
            raise ts.Stop(f"no answered card {key!r}. Nothing changed")
        ids.append(card["said"])
    log = {m["id"]: m for m in ts.book().log()}
    for key, mid in zip(keys, ids):
        if log.get(mid, {}).get("hermes"):
            raise ts.Stop(f"{key} goes to Hermes by itself. Nothing changed")
    # who has the words: the session they were typed to, and the one that asked, which hears them (never of a plan)
    mine = {c["said"] for c in cards.values() if ts.own_id() and (c.get("by") == ts.own_id() and c.get("ask") != "plan"
                                                              or (log.get(c.get("said"), {}).get("sent") or {}).get("sid") == ts.own_id())}
    if ts.in_session() and any(ts.unreadable(log[mid]) for mid in ids if mid in log and mid not in mine):
        raise ts.Stop(f"Nothing changed: you can't read an answer of these, so it isn't dealt with. {ts.READ_AT}")
    lines, missing = [], []
    for key, mid in dict(zip(dict.fromkeys(keys), ids)).items():
        m, card = log.get(mid) or {}, next(c for c in cards.values() if c["said"] == mid)
        path = m and ts.decisions_of(card, m)
        if path and ts.owes(card, m):
            line = record_decided.line_with(record_decided.content(path) or "", ts.card_name(card, cards))
            if line or nothing:
                new = {"text": line} if line and not ts.private_rules.names_private(line) else {}
                if (m["dealt"] or {}).get("how") != ("written" if line else "nothing") or (m["dealt"] or {}).get("text") != new.get("text"):
                    lines.append(ts.passed_line(mid, "written" if line else "nothing", **new))
            elif ts.any_session() and not m["dealt"]:  # dealt with already: it isn't asked for again
                missing.append(key)
        if not m.get("over"):
            lines.append(ts.passed_line(mid, "over"))
    if missing:
        raise ts.Stop("Nothing changed: what came of " + ("this answer" if len(missing) == 1 else "these answers") + " isn't written down: " + ", ".join(missing) + '. For each: `task-session decide PROJECT "WHAT COUNTS NOW" '
                      '--under HEADING --from KEY`, then `took` again. Where nothing was decided: `task-session took KEY --nothing-decided`')
    ts.book().add(*lines)
    return f"{len(ids)} dealt with"
