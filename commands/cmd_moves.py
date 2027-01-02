"""The moves into the record, and back: what was said, the held answers, the cards and the topics each used to be in files of their own. Every
command first takes in what is still there, and `back …` writes those files again for an older version. Moved out of bin/task-session as they
were: what stays there is reached through `ts.`, looked up at each use."""
import collections
import contextlib
import datetime
import fcntl
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time

from core import answers as record_answers, cards as record_cards, guest, said as record_said, topics as record_topics, unsaved
from sessions import Stop

ts = None  # set by task-session as it starts

# --- the move into the record, and back -------------------------------
# What was said used to be in said.jsonl, the threads a second time in state.json, and reports no desk took in reports.md. Every command first
# takes in what is still there. Cut off anywhere, the next one starts again, and nothing goes in twice.

OLD_FILES = ("said.jsonl", "reports.md")
BACK = "said.back"  # while this is there, an older version uses those files: they are left alone
REPORT_HEAD = re.compile(r"(?m)^## (\d{4}-\d\d-\d\d \d\d:\d\d) from \S+$")


def old_there():
    return not os.path.exists(f"{ts.STATE}/{BACK}") and (any(os.path.exists(f"{ts.STATE}/{n}") for n in OLD_FILES) or "threads" in ts.state())


def made_up(*what):
    """An id for words that had none: the same each time the move is started."""
    return hashlib.sha256(json.dumps(what).encode()).hexdigest()[:12]


def old_said(data):
    """(the lines of said.jsonl as the record has them, how many were left out as they lack what a line needs). A second `sent` or `came` of one
    message never counted, so it is left out too."""
    out, had, odd = [], set(), 0
    for e in ts.records(data):
        if e.get("ev") == "said":
            line = {**{k: v for k, v in e.items() if k not in ("task", "mark")}, "todo": e.get("task"), "look": e.get("mark"), "private": True, "moved": True}
        elif e.get("ev") in ("held", "sent", "came", "over"):
            line = {"ev": "passed", "said": e.get("id"), "how": e["ev"], "at": e.get("at"), **{k: e[k] for k in ("sid", "start", "text") if k in e},
                    **({"private": True} if e["ev"] == "came" else {}), "moved": True}
        else:
            line = None
        if not line or not record_said.fits(line):
            odd += 1
        elif e["ev"] not in ("sent", "came") or (e["id"], e["ev"]) not in had:
            had.add((e["id"], e["ev"]))
            out.append(line)
    return out, odd


def tell_odd(odd):
    if odd:
        print(f"task-session: {odd} line(s) of said.jsonl lack what a message needs and were left out. The file is in {ts.STATE}/aside", file=sys.stderr)


def old_threads(threads, known):
    """What only the threads have: lines for it. `known`: the messages from elsewhere, oldest first."""
    out = []
    for key, thread in threads.items():
        spoken, twins = [m for m in known if m["kind"] in record_said.TALK and m.get("key") == key], {}
        for i in reversed(range(len(thread))):  # a thread is the end of what was said, so look from there
            kind = "discuss" if thread[i]["who"] == ts.ME else "reply"
            at = next((n for n in reversed(range(len(spoken))) if (spoken[n]["kind"], spoken[n]["text"]) == (kind, thread[i]["text"])), None)
            if at is not None:
                twins[i] = spoken.pop(at)["at"]
        last = 0
        for i, words in enumerate(thread):
            last = twins.get(i) or words.get("at") or last  # one from before there were times: right after the one before it
            if i not in twins:
                out.append({"ev": "said", "id": made_up(key, i, words), "at": last, "kind": "discuss" if words["who"] == ts.ME else "reply", "text": words["text"],
                            "by": None, "key": key, "about": "", "private": True, "moved": True})
    return out


def old_reports(text, known):
    """The reports of reports.md, which no desk took. `known`: the messages from elsewhere, some in the record already."""
    out, there, heads = [], set(), list(REPORT_HEAD.finditer(text))
    for i, head in enumerate(heads):
        words = text[head.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)].strip()
        at = datetime.datetime.strptime(head[1], "%Y-%m-%d %H:%M").timestamp()
        # written once every desk had refused it, up to minutes after it was said, and a private one without its words
        twin = min((m for m in known if m["kind"] == "report" and m["id"] not in there and -900 < m["at"] - at < 60 and
                    (m["text"] == words or words == ts.PRIVATE_REPORT and ts.why_private(m.get("by"), m["at"]))), key=lambda m: abs(m["at"] - at), default=None)
        if not twin:
            twin = {"ev": "said", "id": made_up(i, head[0], words), "at": at, "kind": "report", "text": words, "by": None, "about": "", "private": True, "moved": True}
            out.append(twin)
        there.add(twin["id"])
        out.append({"ev": "passed", "said": twin["id"], "how": "held", "at": max(at, twin["at"]), "moved": True})
    return out


def old_lines(files, s):
    """(everything the old files hold, as lines for the record, how many lines were left out). `files`: {name: its bytes}."""
    late, there = s.get("said_moved"), ts.book().log()  # late: an older version was still running at the move and wrote this after it
    out, odd = old_said(files.get("said.jsonl", b""))
    fresh = [e for e in out if e["ev"] == "said"]
    ids = {m["id"] for m in fresh}
    known = sorted([*fresh, *(m for m in there if m["id"] not in ids)], key=lambda m: m["at"])
    out += old_threads(s.get("threads", {}), known if late else sorted(fresh, key=lambda m: m["at"]))
    out += old_reports(files.get("reports.md", b"").decode(errors="replace"), known)
    out.sort(key=lambda e: e["at"])
    if not late:
        # late words are alone in their thread, but here a thread is whole: what was said before it was closed by an answer
        for key, t in record_said.talk(record_said.fold(out), time.time()).items():
            t = t[-OLD_THREAD:]  # a thread was that long when those files were written
            before = begins([(m["who"], m["text"]) for m in s.get("threads", {}).get(key, [])], [(ts.ME if m["kind"] == "discuss" else "claude", m["text"]) for m in t])
            if before:
                out.append({"ev": "passed", "said": t[before - 1]["id"], "how": "closed", "at": t[before - 1]["at"], "moved": True})
    return out, odd


def begins(old, new):
    """Where in the worked-out thread the old one begins, or None if it isn't in there. The old one may lack messages: an older version that was
    stopped between its two writes had them in said.jsonl only. One of ten may have lost its first ones to those."""
    at = len(new)
    for words in reversed(old):
        found = next((n for n in reversed(range(at)) if new[n] == words), None)
        if found is None:
            return 0 if len(new) == OLD_THREAD else None
        at = found
    return at


def lacking(lines):
    """Is one of these not in the record?"""
    return bool({record_said.name(e) for e in lines} - {record_said.name(e) for e in ts.book().events()})


OLD_THREAD = 10  # messages of a thread that an older version keeps


def compare(lines, threads):
    """Stop unless the record gives back what the old files said. `threads`: the old ones, or None if they aren't whole."""
    def shown(events):
        log = record_said.fold(sorted(map(unsaved.cut, events), key=lambda e: e["at"]))  # as the record keeps them
        fields = ("id", "at", "kind", "text", "by", "key", "todo", "project", "about", "look", "topic", "result", "left", *record_said.FLAGS)
        part = lambda e, *names: e and {k: e.get(k) for k in names}
        return log, {m["id"]: [part(m, *fields), part(m["sent"], "at", "sid", "start"), part(m["came"], "at", "text")] for m in log}

    names = {record_said.name(e) for e in lines}
    (log, got), (_, want) = shown(e for e in ts.book().events() if record_said.name(e) in names), shown(lines)
    messages = sum(got.get(i) != m for i, m in want.items())
    words = lambda t: [(m["who"], unsaved.cut(m["text"])) for m in t]
    quiet = {k for k, t in (threads or {}).items() if t and k.startswith("t:") and t[-1].get("at", 0) <= time.time() - record_said.QUIET}
    new = {k: words(t[-OLD_THREAD:]) for k, t in ts.said_threads(log).items()} if threads is not None else {}
    wrong = sum(begins(words((threads or {}).get(k, [])), new.get(k, [])) != 0 for k in {*(threads or {}), *new} - quiet)
    if messages or wrong or lacking(lines):
        raise Stop(f"{messages} message(s) and {wrong} thread(s) don't come out of the record as they were")


def put_aside(files):
    """Away from where an older version looks, never deleted. What it added after the file was read goes back there, to be taken in too."""
    os.makedirs(f"{ts.STATE}/aside", mode=0o700, exist_ok=True)
    for name, data in files.items():
        to = f"{ts.STATE}/aside/{name}-{time.time_ns()}"
        os.replace(f"{ts.STATE}/{name}", to)
        with open(to, "rb") as f:
            more = f.read()[len(data):]
        if more:
            with open(f"{ts.STATE}/{name}", "ab", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
                f.write(more)


def read_old():
    out = {}
    for name in OLD_FILES:
        with contextlib.suppress(FileNotFoundError), open(f"{ts.STATE}/{name}", "rb") as f:
            out[name] = f.read()
    return out


def take_in():
    with ts.locked():
        while old_there():
            files, s = read_old(), ts.state()
            lines, odd = old_lines(files, s)
            ts.book().add(*lines, known=True)
            compare(lines, None if s.get("said_moved") else s.get("threads", {}))
            if "threads" in s:
                os.makedirs(f"{ts.STATE}/aside", mode=0o700, exist_ok=True)
                with open(f"{ts.STATE}/aside/threads-{time.time_ns()}.json", "w", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
                    json.dump(s.pop("threads"), f)
            ts.save({**s, "said_moved": True})
            put_aside(files)
            tell_odd(odd)


def back_said():
    """Write the old files again from the record, for an older version. It can be done twice."""
    was, files, s = os.path.exists(f"{ts.STATE}/{BACK}"), read_old(), ts.state()
    lines, odd = old_lines(files, s)
    if lacking([e for e in lines if e.get("how") not in record_said.FLAGS]):
        raise Stop("the old files hold words the record doesn't have, so they were left as they are. `global-inbox install mac` takes them in")
    log, rows = ts.said_log(), []
    kinds = {m["id"]: m["kind"] for m in log}
    for e in ts.book().events():
        if e["ev"] == "said":
            rows.append({"ev": "said", "at": e["at"], **{k: e.get(k) for k in ("id", "kind", "text", "by", "key")}, "task": e.get("todo"), "project": e.get("project"),
                         "about": e.get("about") or "", "mark": e.get("look"), **{k: e[k] for k in ("topic", "result", "left") if e.get(k)}})
        elif e["how"] != "closed" and not (kinds.get(e["said"]) == "report" and e["how"] in ("held", "sent")):  # those had no line there
            rows.append({"ev": e["how"], "at": e["at"], "id": e["said"], **{k: e[k] for k in ("sid", "start", "text") if k in e}})
    left = ts.waiting_reports(log)
    try:
        ts.write(f"{ts.STATE}/{BACK}", f"{datetime.datetime.now():%Y-%m-%d %H:%M}\n")
        put_aside(files)
        tell_odd(odd)
        for name, text in (("said.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)),
                           ("reports.md", "".join(f"## {datetime.datetime.fromtimestamp(m['at']):%Y-%m-%d %H:%M} from {m['by'] or 'unknown'}\n{ts.report_words(m)}\n\n" for m in left))):
            if text:
                with open(f"{ts.STATE}/{name}.new", "w", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
                    f.write(text)
                os.replace(f"{ts.STATE}/{name}.new", f"{ts.STATE}/{name}")
        ts.save({**{k: v for k, v in s.items() if k != "said_moved"}, "threads": {k: t[-OLD_THREAD:] for k, t in ts.said_threads(log).items()}})
    except BaseException as e:
        if not was:  # state.json is as it was, so what was written so far is taken in again as if it came late
            with contextlib.suppress(FileNotFoundError):
                os.remove(f"{ts.STATE}/{BACK}")
        if isinstance(e, OSError):
            raise Stop(f"the old files couldn't be written: {e}")
        raise
    return f"{len(log)} message(s), {len(ts.said_threads(log))} thread(s) and {len(left)} report(s) are back in {ts.STATE} for an older version"


# --- held answers: the move into the record, and back ---------------------
# What waited for a task's session used to be in state.json too (`answers`), as it would be typed. What is there is taken in once.

HELD_BACK = "held.back"  # while this is there, an older version hands over what state.json has: it is left alone


def answers_away():
    return os.path.exists(f"{ts.STATE}/{HELD_BACK}")


def no_answers_away():
    if answers_away():  # `back held` puts that there under the lock this holds too
        raise Stop("not saved: an older version has the held answers now, and would never hand this one over. Answer once more in a minute. If it says this again, an undo broke off: `global-inbox install mac` ends it")


def take_held():
    """Each held answer has its message in the record already: that one is used. One without gets one, private, as nobody can tell any more."""
    if answers_away() or "answers" not in ts.state():
        return
    with contextlib.nullcontext() if ts.HELD else ts.locked():
        s = ts.state()
        if answers_away() or "answers" not in s:
            return
        log, lines = ts.said_log(), []
        for tid, rows in s.pop("answers").items():
            there = [m for m in log if m["kind"] == "answer" and m["task"] == tid and not m["sent"] and not m["over"]]
            for row in rows:
                about, _, text = row.removeprefix("Q: ").rpartition("\nA: ")
                m = next((m for m in there if m["text"] == text), None)
                if m:
                    there.remove(m)
                else:
                    m = ts.said_line("answer", text, task=tid, about=about, mark=f"A: {text}", private=True, moved=True)
                    lines.append(m)
                if not m.get("held"):
                    lines.append(ts.passed_line(m["id"], "held"))
        ts.book().add(*lines)  # cut off after this, the next one finds them by their words
        ts.save(s)


def back_held():
    """Write what waits for a task's session into state.json, for an older version. It can be done twice."""
    with contextlib.suppress(FileNotFoundError):
        os.remove(f"{ts.STATE}/{HELD_BACK}")
    take_held()
    s, found = ts.state(), [m for m in ts.said_log() if m["task"] and record_answers.waits(m)]
    s["answers"] = {}
    for m in found:
        s["answers"].setdefault(m["task"], []).append(ts.held_words([m], None).removeprefix(f"{ts.Owner} answered:\n").removesuffix("\nCarry on."))
    try:
        ts.save(s)  # first: without the flag it is only taken in again
        ts.write(f"{ts.STATE}/{HELD_BACK}", f"{datetime.datetime.now():%Y-%m-%d %H:%M}\n")
    except OSError as e:
        raise Stop(f"the held answers couldn't be written into state.json: {e}")
    return f"{len(found)} held answer(s) are back in {ts.STATE}/state.json for an older version"


# --- cards: the move into the record, and back --------------------------
# A card used to be an item under FOR ME in a project's inbox note, or a `Question:` line on a task. Every command that uses cards first takes
# in what is there: the record first, the note second, so cut off anywhere the next one ends it and nothing is there twice or not at all.

CARDS_BACK = "cards.back"  # while this is there, an older version uses the notes: they are left alone
STILL = 60  # seconds a note must have been left alone: somebody may be writing in it
HAND_LOOK = 2 * 86400  # who wrote an item by hand is looked up in transcripts that changed this lately
NO_NOTE = re.compile(r"card-([0-9a-f]{12})")  # the slug `back_cards` gives a card that has no inbox, or whose name is taken: its id


def midnight(day):
    return datetime.datetime.combine(datetime.date.fromisoformat(day), datetime.time()).timestamp()


def card_words(q):
    """What makes a card this card and no other, but for its key. Spaces before a line don't: `item_text` puts one there."""
    return {**{k: q.get(k) or None for k in ("text", "kind", "choices", "summary", "file", "task", "topic")}, "recommended": q.get("recommended"),
            "text": re.sub(r"(?m)^[ \t]+", "", q["text"]).strip()}


def asked_before():
    """{(key, mark of its words): [session, when]}: who asked with `ask` while cards were in the notes."""
    return {(e.get("key"), e.get("words")): [e.get("sid"), e.get("at")] for e in ts.logged("asked.jsonl")}


def cards_away():
    return os.path.exists(f"{ts.STATE}/{CARDS_BACK}")


def left_alone(path):
    return not 0 <= time.time() - os.path.getmtime(path) < STILL


def take_cards(rush=False):
    """Take in what stands in the notes. `rush`: also from a note somebody may be writing in."""
    if cards_away() and not rush:
        return
    paths = [path for path in ts.inbox_notes() if rush or left_alone(path)]
    items = [(path, slug, q) for path in paths for slug, _, q, _ in ts.note_items(ts.read(path))]
    names = {ts.inbox_name(path) for path in paths} - {ts.inbox_name(path) for path, _, _ in items}
    if any(k[2:].partition(":")[0] in names for k in ts.state().get("snoozed", {}) if k.startswith("q:")):
        with ts.locked():  # an older version left these behind for items that are gone: the next one of that name isn't put off
            wake([k[2:] for k in ts.state().get("snoozed", {}) if k.startswith("q:") and k[2:].partition(":")[0] in names])
    if not items:
        return
    known = asked_before()  # who wrote the others is looked up now, while nothing is locked
    writers = ts.written_by([(p, slug, q) for p, slug, q in items if (f"{ts.inbox_name(p)}:{slug}", ts.card_mark(q)) not in known], time.time() - HAND_LOOK)
    with ts.locked():
        if rush or not cards_away():
            for path in dict.fromkeys(p for p, _, _ in items):
                take_note(path, writers, rush)


def take_note(path, writers, rush=False):
    for _ in range(3):
        text = ts.read(path)
        items = list(ts.note_items(text))
        if not items or not (rush or left_alone(path)):
            return
        with ts.book().record.alone():
            lines, keys = moving(path, items, writers, record_cards.all_of(ts.book()))
            ts.book().put(*lines, known=True)
        wake([*keys, *(k[2:] for k in ts.state().get("snoozed", {}) if k.startswith(f"q:{ts.inbox_name(path)}:"))])
        left = text
        for _, start, end in reversed(ts.inbox_items(text)):
            left = left[:start] + left[end:]
        if ts.read(path) == text:  # else somebody wrote in it meanwhile: look again
            return ts.write(path, left)


def wake(keys):
    """Until when these are put off is in the record now."""
    s = ts.state()
    if any(s.get(name, {}).pop(k, None) for name, k in [*(("snoozed", f"q:{k}") for k in keys), *(("later", k) for k in keys)]):
        ts.save(s)


def new_card(q, key, there, project, n, cards, writers, **more):
    """The lines for a card that wasn't in the record: it, and before it the end of an open one with its key. `there`: its key where it stood.
    `writers`: who asked, if known."""
    before = cards.get(made_up("card", key, card_words(q), n - 1)) or {}
    lines = [record_cards.ending(c, "replaced") for c in cards.values() if c["key"] == key and not c["end"]]
    sid, at = writers[0] if writers else (None, before.get("at") or time.time())
    title = q["task"] and (q.get("title") or next((t["title"] for items in ((ts.load_cache()["tasks"] or {}).get("columns") or {}).values() for t in items if t["id"] == q["task"]), None))
    names = ts.names_note(q) or ts.private_rules.names_private([key, title or "", q.get("looked") or "", ts.ANSWER.split(more.get("was") or "")[0]])  # its name and its other lines are kept too
    card = {"ev": "card", "id": made_up("card", key, card_words(q), n), "at": at or time.time(), "key": key, "ask": q["kind"], "text": q["text"], "choices": q["choices"],
            "recommended": q["recommended"], "summary": q.get("summary"), "note": q.get("file"), "project": project, "todo": q["task"], "title": title, "topic": q.get("topic"), "by": sid, "change": q.get("change"), "send": q.get("send"), "news": q.get("news"), "looked": q.get("looked"), **more}
    card = {k: v for k, v in card.items() if v is not None and v != []}
    if not more.get("answered") and q.get("file"):
        card.update(ts.plan_fields(q["file"]))
    card.pop("answered", None)
    hushed = (ts.topics_kept()[0].get(q.get("topic")) or {}).get("private")
    # a plan filed from the user's own screen, or typed by them: no session wrote it, so what it says and names decides, not who wrote it
    own = q["kind"] == "plan" and bool(writers) and not any(who for who, _ in writers) and not ts.in_session() and not os.environ.get("GI_PRIVATE")
    if own:
        card["screen"] = True  # no session waits for what is typed to it
    if q.get("mac") or own and (names or hushed or ts.private_rules.names_private(ts.plan_text(q["file"]) or "")):
        card["private"] = card["screen"] = True
        # `private` keeps it off the phone, also for a version before this one. `mac`: that is all it is for, so sessions may read it
        ordinary = all(not ts.why_private(who, when) if who else not ts.in_session() for who, when in writers)
        if names is False and ordinary and not hushed:
            card["mac"] = True
    elif not own and ts.why_card(writers, names):
        card["private"] = True
        if not writers and not names:
            card["moved"] = True  # nobody knows who wrote it: it isn't sent, but it stood where every session could read it
    s = ts.state()
    until = max(midnight(q["later"]) if q.get("later") else 0, s.get("snoozed", {}).get(f"q:{there}", 0) / 1000)
    if until > time.time():
        card["until"] = until  # in the same line: one cut off halfway leaves no card without it
    return [*lines, card], {"until": 0, **card, "end": None, "said": None}


def the_card(key, q, cards):
    """(the record's card for this question or None, how often it went back to the notes)."""
    words = card_words(q)
    for c in cards.values():  # one `ask` made has an id of its own
        if c["key"] == key and (c["end"] or {}).get("how") != "back" and card_words(ts.as_question(c)) == words:
            return c, 0
    n = 0
    while (cards.get(made_up("card", key, words, n)) or {}).get("end"):
        n += 1
    return None, n


def moving(path, items, writers, cards):
    """(the lines that take these items of one note into the record, their keys)."""
    project, known, lines, seen, new, old = ts.inbox_name(path), asked_before(), [], set(), [], []
    messages, keys = {m["id"]: m for m in ts.book().log()}, []
    for slug, item, q, reply in items:
        line, there = None, f"{project}:{slug}"  # line: the record's, if the card is new; there: its key in the note; its own if `back_cards` had to name it by its id
        away = NO_NOTE.fullmatch(slug)
        away = away and cards.get(away[1])
        key, home = (away["key"], away.get("project")) if away else (there, project)
        words = card_words(q)
        card, n = the_card(key, q, cards)
        if not card and not reply and key in seen:  # two open items of one name
            key = next(k for k in ts.numbered(key) if k not in seen and not any(c["key"] == k and not c["end"] and card_words(ts.as_question(c)) != words for c in cards.values()))
            card, n = the_card(key, q, cards)
        keys += [there, key]
        if not card:
            who = known.get((there, ts.card_mark(q)))
            who = [who] if who else writers.get((path, slug, ts.card_mark(q))) or []
            more, card = new_card(q, key, there, home, n, {} if reply else cards, who, was=item, answered=bool(reply), **({} if (there, ts.card_mark(q)) in known else {"hand": True}))
            for c in cards.values():
                if c["key"] == key and not c["end"] and not reply:
                    c["end"] = {"how": "replaced"}
            cards[card["id"]] = card
            lines += more
            line = more[-1]
            if card.get("hand") and not reply:
                new.append(card)
        same = lambda text: " ".join(text.split()) == " ".join(reply.split())
        if reply and not card["end"]:
            own = lambda c: c["key"] == key and card_words(ts.as_question(c)) == words
            mine, others = ({c["said"] for c in cards.values() if c["said"] and own(c) is yes} for yes in (True, False))  # mine: from before it went back to the notes
            said = next((m for m in reversed(messages.values()) if m["kind"] == "answer" and same(m["text"]) and
                         (m["id"] in mine or m.get("key") in (key, there) and m["id"] not in others)), None)
            if not said:
                said = ts.said_line("answer", reply, mid=made_up("answer", card["id"], reply), key=key, task=q["task"], project=ts.project_of({"project": home}, None), about=q["text"],
                                    mark=f"A: {' '.join(reply.split())}", topic=q.get("topic"), private=bool(card.get("private")), moved=card.get("moved"))
                lines.append(said)
                messages[said["id"]] = {**said, "over": False}
            if line and said.get("private") and not card.get("private"):  # only the answer is: `note_item` puts it in again
                line["was"] = card["was"] = ts.without_answer(item)
            card["end"], card["said"] = record_cards.ending(card, "answered", at=said["at"], said=said["id"]), said["id"]
            lines.append(card["end"])
        elif card["end"] and not (reply and card["said"] in messages and same(messages[card["said"]]["text"])):
            # an old copy of the note came back, or it was asked again word for word
            old.append({**card, "typed": reply, "typed_private": any(m.get("private") and same(m["text"]) for m in messages.values())} if reply else card)
        if not card["end"]:
            seen.add(key)
    return telling(project, new, old) + lines, keys


def telling(project, new, old):
    """The front desk is told, as it is of a report it didn't get. `typed`: an answer that stands in no other place, as its card was closed already."""
    out = []
    name = lambda c: "a private one" if ts.shut(c) else c["key"]
    again = f"in {project}'s inbox again, though closed already: an old copy of the note, or asked again word for word. It was taken out and not shown to {ts.OWNER}"
    for found, words in ((new, f"written by hand in {project}'s inbox. It is a card in the record now, and out of the note. Cards are made with `task-session ask`"),
                         ([c for c in old if not c.get("typed")], again), *(([c], f"{again}. This answer stood there and counts for nothing: {c['typed']}") for c in old if c.get("typed"))):
        if found:
            hush = any(ts.shut(c) or c.get("typed_private") for c in found if c.get("typed"))  # the answer is for the user only
            said = ts.said_line("report", "\n".join(f"{name(c)}{', by session ' + c['by'] if c.get('by') and c in new else ''}: {words}" for c in found),
                                mid=made_up("told", words, [c["id"] for c in found]), private=hush or any(c.get("private") for c in found), moved=not hush and any(c.get("private") for c in found))
            out += [said, {"ev": "passed", "said": said["id"], "how": "held", "at": said["at"]}]
    return out


def take_lines(columns, asks=None):
    """What a fresh board says of cards: a task that closed takes its own along, and `Question:` lines go the way of the notes: the card
    first, then the line comes off its task. With Hermes away that is done later. `asks`: Hermes's own questions, None if it didn't say."""
    ts.let_go(columns)
    take_asks(asks)
    if cards_away() or not any(ts.lines(t, "Question") for name, items in columns.items() if name != "done" for t in items):
        return
    with contextlib.suppress(Stop, subprocess.TimeoutExpired):  # what isn't off its task yet comes off next time
        lines_off()


ASK_GONE = "the event is over or has a place"
DOUBLE_ASK_GONE = "Hermes isn't asking about those two tasks now"  # one done or changed, or an address needed the place
TASK_ASK_GONE = "Hermes isn't asking about that task now"  # done, changed, or an address needed the place
RULE_ASK_GONE = "Hermes isn't asking about that mail now"  # not answered for long, or an address needed the place
DINNERS_GONE = "the next Sunday's dinner card took its place"


def take_asks(asks):
    """Hermes's own questions: a new one becomes a card, on no project, and one Hermes no longer has takes its card along.
    Only a press of the user's answers it (`save_answer`), and no push is sent for it (`quiet`)."""
    if asks is None or cards_away():
        return
    with ts.book().record.alone():
        had = collections.defaultdict(list)
        for c in ts.all_cards().values():
            if c.get("hermes"):
                had[c["hermes"]].append(c)
        lines = []
        for a in asks:
            before = had.pop(a["id"], [])
            if any(not c["end"] or c["end"].get("why") not in (ASK_GONE, DOUBLE_ASK_GONE, TASK_ASK_GONE, RULE_ASK_GONE, DINNERS_GONE) for c in before):  # open, answered or settled by the user: one card an ask
                continue
            card = {"ev": "card", "id": made_up("hermes", a["id"], len(before)), "at": time.time(), "key": f"ask:{a['id']}{f'-{len(before)}' if before else ''}",
                    "ask": "choose", "text": a["text"], "choices": a["choices"], "hermes": a["id"], "quiet": True}
            if a.get("todo"):  # about a task: the card is on it, and closes when it is ticked elsewhere
                card["todo"] = a["todo"]
            if a.get("only_buttons"):  # typed words on it are for the desk
                card["only_buttons"] = True
            if ts.typed_to_hermes(card):
                card["typed"] = True  # for the phone, which isn't told whose card it is
            if a.get("kind") == "double":
                card["double"] = True
            if a.get("kind") == "dinners":
                card["dinners"] = True
            if ts.private_rules.names_private([a["text"], a["choices"]]):
                card["private"] = card["screen"] = True
            lines.append(card)
        gone = (c for found in had.values() for c in found if not c["end"])
        ts.book().put(*lines, *(record_cards.ending(c, "settled", why=DINNERS_GONE if c.get("dinners") else DOUBLE_ASK_GONE if c.get("double") else TASK_ASK_GONE if c.get("todo") else RULE_ASK_GONE if c.get("only_buttons") else ASK_GONE) for c in gone), known=True)


def unsent_asks():
    """The user's answers that Hermes hasn't taken yet."""
    return [m for m in ts.book().log() if m["kind"] == "answer" and m.get("hermes") and not m["over"]]


def send_asks():
    """Give Hermes the answers to its questions. One it can't be given now is tried again at the next look; twice for one ask does it once."""
    if not unsent_asks():
        return
    with ts.lock_file("asks.lock") as turn:  # a file of its own: closing `doing` here would drop the lock of the command around this
        try:
            fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        for m in unsent_asks():  # again: another run may have sent them meanwhile
            try:
                with ts.unlocked():
                    got = json.loads(ts.hermes("hermes-asks.py", "answer", m["hermes"], given=m["text"]))
                words = record_said.unsaved.cut(" ".join(str(got["words"]).split())[:300])
            except (Stop, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as e:
                if "ssh: connect to host" in str(e):  # away: each of the others would wait as long for nothing
                    return
                continue
            private = {"private": True} if m.get("private") else {}
            ts.book().add(ts.passed_line(m["id"], "came", text=words, **private), ts.passed_line(m["id"], "over"))


def lines_off():
    with contextlib.nullcontext() if ts.HELD else ts.locked():
        if cards_away():  # since it was looked at
            return
        for t in ts.open_tasks():  # again: what was read before the lock may be old, and the whole description goes back
            values = ts.lines(t, "Question")
            if not values:
                continue
            with ts.book().record.alone():
                cards, known, out, old = record_cards.all_of(ts.book()), asked_before(), [], []
                for v in dict.fromkeys(values):
                    key, q = ts.question_key(t["id"], v), {**ts.parse_line(unsaved.cut(v)), "task": t["id"]}
                    q["later"] = ts.state().get("later", {}).get(key)
                    card, n = the_card(key, q, cards)
                    if not card:
                        who = known.get((key, ts.card_mark(q)))
                        more, card = new_card(q, key, key, None, n, cards, [who] if who else [], **({} if who else {"hand": True}))
                        cards[card["id"]] = card
                        out += more
                    elif card["end"]:
                        old.append(card)
                ts.book().put(*telling(f"task {t['id']}", [], old), *out, known=True)
            wake([ts.question_key(t["id"], v) for v in values])
            ts.hermes("todoist-ops.py", "edit", t["id"], "--description", re.sub(r"(?m)^Question: .*\n?", "", t["description"]).rstrip("\n"), "--via", "claude")


def note_item(card, slug, reply):
    """(a card of the record as an item of its note, until when it is put off if a day can't say that). One that came from a note is as it was."""
    until = card["until"] if card["until"] > time.time() else 0
    day = datetime.date.fromtimestamp(until).isoformat() if until else None
    whole = day and midnight(day) == until
    item = card.get("was")
    if item:
        item = re.sub(r"\A### \[[^\]\n]+\]", lambda _: f"### [{slug}]", item)
        body, *old = ts.ANSWER.split(item, maxsplit=1)
        had = ts.LATER_LINE.search(body)
        if (had[1] if had and midnight(had[1]) > time.time() else None) != (day if whole else None):
            item = ts.with_later(item, day if whole else None)
        if reply and not (old and old[0].strip()):
            item = ts.with_answer(item, reply)
    else:
        rest = ("".join(f"- {x}\n" for x in card.get("summary") or []) + (f"Plan: [[{card['note']}]]\n" if card.get("note") else "") +
                "".join(f"{i}. {c}{' (recommended)' if i - 1 == card.get('recommended') else ''}\n" for i, c in enumerate(card.get("choices") or [], 1)) +
                (f"Task: {card['todo']}\n" if card.get("todo") else ""))
        item = ts.item_text(slug, card["text"], rest, card.get("ask"), card.get("topic"))
        item = ts.with_later(item, day) if whole else item
        item = ts.with_answer(item, reply) if reply else item
    return item, 0 if whole else until


def back_cards():
    """Put the open cards, and the answered ones nobody took, into the notes again, for an older version. It can be done twice."""
    flag = f"{ts.STATE}/{CARDS_BACK}"
    with contextlib.suppress(FileNotFoundError):
        os.remove(flag)
    for path in ts.inbox_notes():
        take_note(path, {}, rush=True)  # what stands there now, from a try that broke off or by hand, isn't put there a second time
    try:
        ts.write(flag, f"{datetime.datetime.now():%Y-%m-%d %H:%M}\n")
        with ts.book().record.alone():
            messages = {m["id"]: m for m in ts.book().log()}
            taken = lambda c: c["said"] not in messages or messages[c["said"]]["over"]
            going = [c for c in record_cards.all_of(ts.book()).values() if c.get("ask") not in guest.KINDS and not c.get("hermes") and (not c["end"] or c["end"]["how"] == "answered" and not taken(c))]
            paths, known, s = {ts.inbox_name(p): p for p in ts.inbox_notes()}, asked_before(), ts.state()
            own = paths.get(ts.inbox_name(ts.OWN_INBOX), f"{ts.VAULT}/{ts.OWN_INBOX}")
            notes, asleep, used = {}, s.get("snoozed", {}), set()
            for c in sorted(going, key=lambda c: bool(c["end"])):
                project, _, slug = c["key"].partition(":")
                path = paths.get(project)
                if not path or c["key"] in used:  # no inbox, or an open one has that name
                    path, slug = path or own, f"card-{c['id']}"
                used.add(c["key"])
                reply = messages[c["said"]]["text"] if c["end"] else ""
                item, until = note_item(c, slug, reply)
                notes.setdefault(path, []).append(item)
                key, q = f"{ts.inbox_name(path)}:{slug}", ts.parse_item(ts.ANSWER.split(item)[0])
                asleep.pop(f"q:{key}", None)
                if until:
                    asleep[f"q:{key}"] = int(until * 1000)
                if not c.get("hand") and (key, ts.card_mark(q)) not in known:  # so that it is still known who asked
                    ts.log("asked", "asked.jsonl", key=key, sid=c.get("by"), words=ts.card_mark(q), names=ts.names_note(q), at=c["at"])
            for path, items in notes.items():
                text = ts.open_inbox(path, "work") if os.path.isfile(path) is False else ts.read(path)
                if not ts.FOR_OWNER.search(text):
                    text = text.rstrip("\n") + f"\n\n## FOR {ts.ME.upper()}\n"
                for item in items:
                    text = ts.at_the_end(text, item)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                ts.write(path, text)
            if asleep:
                s["snoozed"] = asleep
            ts.save(s)
            if going:
                ts.book().put(*(record_cards.ending(c, "back") for c in going))
    except BaseException as e:
        with contextlib.suppress(FileNotFoundError):  # what is in the notes by now is taken in again
            os.remove(flag)
        if isinstance(e, OSError):
            raise Stop(f"the cards couldn't be written into the notes: {e}")
        raise
    return f"{sum(not c['end'] for c in going)} open card(s) and {sum(bool(c['end']) for c in going)} answered one(s) nobody took are back in {len(notes)} note(s) for an older version"


# --- the topics into the record, and back -------------------------
# They were in topics.jsonl, and a session's topic in sessions.json. As for what was said: what is still there is taken in first,
# cut off anywhere the next one ends it, and nothing goes in twice. The hook and an older `launch` still write a new session's topic there.

def topics_there():
    if os.path.exists(f"{ts.STATE}/{ts.TOPICS_BACK}"):
        return False
    if os.path.exists(f"{ts.STATE}/{ts.TOPICS}"):
        return True
    try:
        with open(os.path.join(ts.STATE, "sessions.json"), "rb") as f:
            return b'"topic"' in f.read()
    except FileNotFoundError:
        return False


def old_topics(data):
    """topics.jsonl as lines for the record. A line that a command of then would not have read is left out. The newest task a topic was
    given is the one it is for, as it was the one that counted then; the others it made. A topic that has one in the record keeps it.

    Private stays private: what hangs on a private topic, a topic that `launch --private` made, and plain words for a report that isn't
    known to be ordinary. None of that is `moved`, which would show it to every session."""
    events = [e for e in ts.records(data) if e.get("name")]
    kept, saved = ts.topics_kept()[0], ts.labelled()
    mine = {name: t["id"] for name, t in kept.items()}
    hush = {name for name, t in kept.items() if t["private"]}
    ordinary = {m["id"] for m in ts.book().lines("said") if not m.get("private")}
    tasks = {e["name"]: e["task"] for e in events if e.get("ev") == "add" and e.get("task")}  # the last one counts
    tasks.update({name: t["for"] for name, t in kept.items() if t["for"]})
    out, made = [], set()
    for e in events:
        name, ev = e["name"], e.get("ev")
        line = e.get("id") or made_up("topic-line", e)  # `back topics` puts the ids there, so none goes in twice
        if ev == "new" and name not in made:
            made.add(name)
            mine.setdefault(name, e.get("topic") or made_up("topic", name))
            if any(r.get("topic") == name and r.get("private") and r.get("private_since") == r.get("started") and -5 <= ts.moment(r.get("started")) - e.get("at", 0) <= 120
                   for r in saved.values()):  # `launch` makes the topic just before its session starts
                hush.add(name)
            out.append(ts.topic_line_of(mine[name], "new", line=line, private=name in hush, name=name, title=e.get("title"), about=e.get("about"),
                                        project=e.get("project"), at=e.get("at", 0), moved=None if name in hush else True))
            continue
        if name not in made:
            continue
        more = ({"do": "note", "note": e["note"]} if ev == "add" and e.get("note") else
                {"do": "for" if e["task"] == tasks[name] else "made", "todo": e["task"]} if ev == "add" and e.get("task") else
                {"do": ev} if ev in ("done", "reopen") else
                {"do": "words", "report": e.get("report"), "result": e.get("result"), "left": e.get("left")} if ev == "words" else None)
        if more:
            private = more["do"] == "note" and name in hush or more["do"] == "words" and (name in hush or e.get("report") not in ordinary)
            out.append(ts.topic_line_of(mine[name], line=line, private=private, at=e.get("at", 0), moved=None if private else True, **more))
    return out


def take_topics():
    with ts.locked("topics.lock"):
        if not topics_there():
            return
        # only that list says which topic `launch --private` made, and `labelled` reads a damaged one as empty
        try:
            with open(os.path.join(ts.STATE, "sessions.json"), "rb") as f:
                got = json.load(f)
            if not isinstance(got, dict) or not all(isinstance(r, dict) for r in got.values()):
                raise ValueError
        except FileNotFoundError:
            pass
        except ValueError:
            raise Stop("sessions.json is damaged, so nothing here can tell which topic is private")
        full = os.path.exists(f"{ts.STATE}/{ts.TOPICS}")  # the whole move; without it only a session that has just started
        data = b""
        if full:
            with open(f"{ts.STATE}/{ts.TOPICS}", "rb") as f:
                data = f.read()
            lines, kept = old_topics(data), ts.topics_kept()[0]
            aside = glob.glob(f"{glob.escape(ts.STATE)}/sessions.json.broken-*")  # a writer put a damaged list there and began a new one
            if aside and any(e["do"] == "new" and e["name"] not in kept for e in lines):
                raise Stop(f"{os.path.basename(aside[0])} is damaged, so nothing here can tell which topic is private. "
                           "Put what it says back into sessions.json and take it away")
            ts.book().add(*lines, known=True)
        with open(os.path.join(ts.STATE, "sessions.lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            saved = ts.labelled()
            on = {sid: r.pop("topic") for sid, r in saved.items() if "topic" in r}
            steps = {sid: saved[sid].pop("step", None) for sid in on}
            if on:
                kept, lines, facts = ts.topics_kept()[0], ts.session_lines(), ts.session_facts()
                new = {name: made_up("topic", name) for name in on.values() if name not in kept}
                hush = {name for sid, name in on.items() if saved[sid].get("private")}
                ts.book().add(*(ts.topic_line_of(ident, "new", line=made_up("topic-line", name), private=name in hush, name=name,
                                                 moved=None if name in hush else True) for name, ident in new.items()), known=True)  # first: the sessions' lines look here
                ids = {**{name: t["id"] for name, t in kept.items()}, **new}
                authors = {m["by"] for m in ts.book().lines("said") if m["kind"] == "report" and m.get("topic")} if full else set()
                rows = []
                for sid in [*on, *sorted(authors - set(on) - {None})]:
                    before = lines.get(sid) or {}
                    topic = ids[on[sid]] if sid in on else None
                    again = steps.get(sid) and before.get("topic") == topic and before.get("step") != steps[sid]  # started once more, for another step
                    if before and not again and (before.get("topic") == topic if full else before.get("topic")):  # one that only reported gets a line too, for its name
                        continue
                    fresh = not full and time.time() - ts.moment((saved.get(sid) or {}).get("started")) < ts.STARTING
                    rows.append(ts.session_row(sid, before, saved.get(sid) or {}, facts.get(sid) or {}, topic=topic or before.get("topic"), **({} if full else {"step": steps.get(sid), "joined": time.time()}),
                                               **({"state": "works", "status": "working", "last": time.time()} if fresh else {}), **({"moved": True} if full else {})))
                ts.book().add(*rows, known=True)
                ts.write(os.path.join(ts.STATE, "sessions.json"), json.dumps(saved, indent=1, sort_keys=True))
        if full:
            put_aside({ts.TOPICS: data})


def back_topics():
    """Write topics.jsonl and the sessions' topics again from the record, for an older version. It can be done twice."""
    with ts.locked("topics.lock"):
        lines = ts.topic_lines()
        with contextlib.suppress(FileNotFoundError), open(f"{ts.STATE}/{ts.TOPICS}", "rb") as f:
            if {e["id"] for e in old_topics(f.read())} - {e["id"] for e in lines}:
                raise Stop("topics.jsonl holds lines the record doesn't have, so it was left as it is. `global-inbox install mac` takes them in")
        kept = record_topics.fold(lines)[0]
        names = {t["id"]: name for name, t in kept.items()}
        rows = []
        for e in lines:
            name, do = names.get(e["topic"]), e["do"]
            row = {"new": lambda: {"ev": "new", "title": e.get("title"), "about": e.get("about"), "project": e.get("project")},
                   "note": lambda: {"ev": "add", "note": e.get("note")}, "for": lambda: {"ev": "add", "task": e.get("todo")},
                   "made": lambda: {"ev": "add", "task": e.get("todo")}, "done": lambda: {"ev": "done"}, "reopen": lambda: {"ev": "reopen"},
                   "words": lambda: {"ev": "words", "report": e.get("report"), "result": e.get("result"), "left": e.get("left")}}.get(do)
            if name and row:
                rows.append({**row(), "name": name, "at": e["at"], "id": e["id"], "topic": e["topic"]})
        on = record_topics.on_topics(ts.session_lines(), kept)
        try:
            ts.write(f"{ts.STATE}/{ts.TOPICS_BACK}", f"{datetime.datetime.now():%Y-%m-%d %H:%M}\n")
            with open(f"{ts.STATE}/{ts.TOPICS}.new", "w", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
                f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            os.replace(f"{ts.STATE}/{ts.TOPICS}.new", f"{ts.STATE}/{ts.TOPICS}")
            with open(os.path.join(ts.STATE, "sessions.lock"), "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                path = os.path.join(ts.STATE, "sessions.json")
                saved = ts.private_rules.sessions_to_write(path)
                for sid, name in on.items():
                    saved[sid] = {"role": "hand", "project": "none", "from": "put-in", "started": "", **(saved.get(sid) or {}), "topic": name}
                ts.write(os.path.join(ts.STATE, "sessions.json"), json.dumps(saved, indent=1, sort_keys=True))
        except OSError as e:
            with contextlib.suppress(FileNotFoundError):
                os.remove(f"{ts.STATE}/{ts.TOPICS_BACK}")
            raise Stop(f"the topics couldn't be written back: {e}")
    return f"{len(kept)} topic(s) and the topic of {len(on)} session(s) are back in {ts.STATE} for an older version"
