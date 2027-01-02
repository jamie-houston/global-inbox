"""The pictures for screens: what a look gives the phone's page, this Mac's own page and the Overview tab of each topic and project, and
what it takes to work that out. Moved out of bin/task-session as it was: what stays there is reached through `ts.`, looked up at
each use."""
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import time
import urllib

from core import buttons, cards as record_cards, hub, local_page as local, on_topics, road, settings, snapshots as record_snapshots, talks as record_talks, topics as record_topics, unsaved
from core.record import clean

ts = None  # set by task-session as it starts

def phone_views():
    """`write_views`; if that fails, the front desk hears it once a day. The minute's timer throws its output away, and the page goes on
    showing the old picture as if it were new."""
    try:
        write_views()
    except Exception as e:  # its words may be private: only what kind of error
        mid = ts.made_up("views failed", type(e).__name__, datetime.date.today().isoformat())
        if mid not in {m["id"] for m in ts.book().log()}:
            said = ts.said_line("report", f"The phone's Projects aren't being written, so it shows an old picture ({type(e).__name__}). "
                                "`task-session look` in a terminal does it again.", mid=mid, private=False)
            ts.book().add(said, ts.passed_line(mid, "held"))


def shown_there(told, knows):
    """What a page away from Overview may show of each topic, project and note. It is what `glance` says, with everything private covered, whoever runs
    this: a private topic's or session's name, words and reasons never get into these. `told`: what is covered already; `knows`: the road the other side
    knows. -> ({what it is of: what shows}, the topics in it, all that is covered now, whether the notes could be read)"""
    saved = ts.labelled()

    labels, boxes, seen_vault = phone_projects()
    since_then = told | turned_since(saved, seen_vault, told)  # for good: a look that can't read the notes doesn't bring the words back

    def cover(e, text):
        """Its session, of a line, a message or what came back, may have turned since it was written; so may what it was said on."""
        turned = (saved.get(e["sid"] if e.get("ev") == "session" else e.get("by") or e.get("sid")) or {}).get("private")
        return ts.HIDDEN if e.get("private") or turned or e.get("id") in since_then or e.get("id") in steps else text

    steps = steps_of(since_then)
    seen = ts.glance(cover, paged=True, labels=labels)
    facts = ts.session_facts()
    for p in seen["projects"]:  # the phone counts down by itself, with the Mac asleep: it needs only when the cache ends
        for e in [*p["sessions"], *(e for t in p["topics"] for e in t["sessions"])]:
            end = cache_ends(e["id"], facts) if e["state"] in ("idle", "waits") else None
            if end:
                e["cache"] = end
    now = record_topics.views(seen, boxes, road.unknown(knows), ask=knows >= 8)
    for what in now.values():
        for d in what.get("decided", ()):
            d["url"] = f"{ts.DASHBOARD.rstrip('/')}/{d['file']}" if ts.DASHBOARD and d["there"] else ""
        for i in what.get("items", ()):
            i["url"] = on_topics.address(i["ref"]) or ""
    idents = [t["id"] for p in seen["projects"] for t in p["topics"] if not t["private"]]
    now.update(note_views(idents) if seen_vault else {})
    return unsaved.cut(now), idents, since_then, seen_vault  # as the record keeps it, or a line with a cut value is written at every look


def write_views():
    """While the phone is on, keep what its page gets of each topic and project (`core/snapshots.py`; in the record for a hub that is an older
    number)."""
    if os.path.exists(f"{ts.STATE}/{ts.TOPICS_BACK}") or not road.on(ts.book().record.events):
        return
    there = hub.copies(ts.book().record)
    knows = max((c.heard.get("road", 0) for c in there), default=0)  # a hub that is older gets no word it doesn't know
    now, idents, since_then, seen_vault = shown_there(road.covered(ts.book().record.events), knows)
    with ts.book().record.alone():
        old_hub = any(c.heard.get("pictures") is False for c in there)  # it reads them from the record's lines
        was = None if old_hub else record_snapshots.kept(ts.book().record)
        entries = record_snapshots.recorded(ts.book().record.events) if was is None else was
        have = {of: e["what"] for of, e in entries.items()}
        if not seen_vault:  # the notes of a topic that may still go stay as they were last read
            hung = {f"note:{t['id']}:{note}" for t in ts.topics_kept()[0].values() if t["id"] in idents and not t["private"] for note in t["notes"]}
            now.update({of: what for of, what in have.items() if what and of in hung})
        if old_hub:
            record_snapshots.forget(ts.book().record)
            new, moved = [{"ev": "view", "of": of, "at": time.time(), **({"what": what} if what else {})}
                          for of, what in [*now.items(), *((of, None) for of in have if of not in now)] if have.get(of) != what], False
        else:
            pictures = {of: entries[of] if have.get(of) == what else {"of": of, "at": time.time(), "what": what} for of, what in now.items() if what}
            new, moved = [], pictures != was
            if there and all(isinstance(c.heard.get("pictures"), str) for c in there):  # it said it knows the file
                empty = record_snapshots.emptied(ts.book().record.events)
                if empty:
                    ts.book().record.add(*empty)
                    moved = True
            if moved:
                record_snapshots.write(ts.book().record, pictures)
        # the picture has these covered; of the cards and messages themselves, which went when they were ordinary, the page hears it by this line, once
        told = road.covered(ts.book().record.events)  # another look may have written them meanwhile
        new += [{"ev": "cover", "of": ident, "at": time.time()} for ident in sorted(since_then - told)]
        if new:
            ts.book().record.add(*new)
        if new or moved:
            ts.book().wrote()
    write_stands(since_then)


def local_press(keys, given):
    """What was pressed on a card on this Mac's own page, saved as `task-session answer` or `snooze` would, as the person's own. `given`: {id: the card as
    the page has it, words, do: answer or snooze, press: the page's name for this press}. Refused unless the page would show that button now."""
    given = {k: str(given[k]) for k in ("id", "words", "do", "press")}
    words = " ".join(clean(given["words"]).split())
    ts.refuse(unsaved.told(words), "local-page", words)
    mark = hashlib.sha256(json.dumps([given["id"], given["do"], words]).encode()).hexdigest()
    with keys.pressing() as saved:
        if given["press"] in saved:
            if saved[given["press"]][1] != mark:
                raise ts.Stop("that was pressed already, with something else. Look again")
            return "Saved."
        ts.local_page("read")  # a look of its own: what turned private since the page was drawn counts
        secret = keys.secret()
        views_file = f"{os.path.dirname(settings.file())}/views.json"
        row = next((c for c in local.shows(local.Mirror(ts.book().record, keys.folder, secret), views_file)["cards"] if c["id"] == given["id"]), None)
        with ts.locked():
            card = next((c for c in ts.all_cards().values() if road.changed(secret, c["id"]) == given["id"]), None)
            if card and card["end"]:
                if card["end"]["how"] == "replaced":
                    raise ts.Stop("the card changed since it was shown, so nothing is saved. Look again")
                raise ts.Stop("it was already answered, or nobody needs an answer any more")
            if not card or not row:
                raise ts.Stop("that card isn't there any more")
            if row["private"]:
                raise ts.Stop("it is a private card, so nothing is saved. Answer it in Overview")
            buttons = row.get("buttons", {}).get("show", ())
            if given["do"] == "snooze" and words in record_cards.SNOOZE and any(b.get("id") == "off" for b in buttons):
                ts.put_off(card["id"], record_cards.snooze_end(words))
            elif given["do"] == "answer" and any("box" in b for b in buttons) and not card.get("hermes"):  # one left from a server: that one is Overview's
                if card.get("ask") == "plan":
                    if not card.get("plan") and not re.match(r"(?i)(change|no)\b", words):
                        raise ts.Stop("read this one in Overview")
                    ts.still_that_plan(card)  # also before a "Change": it is about the plan that was shown
                mid, gets, *_ = ts.save_answer(card, words)
                if gets is not None:
                    ts.tell_beside([mid])  # typing it can take minutes, and the page waits
            else:
                raise ts.Stop("that can't be answered here. Answer it in Overview")
        saved[given["press"]] = [time.time(), mark]
    return "Saved."


def write_stands(covered):
    """What Messages says of each answer of the last week, for the phone's page: a copy, written where it changed. The page can't see this machine's sessions, so it works nothing out."""
    live, facts, new = ts.app.running_ids(), {f["sid"]: f for f in ts.load_cache()["sessions"].values()}, []
    paths = {ts.app.session_of(p): p for p in ts.app.histories()}
    for m in ts.said_log():
        if m["kind"] != "answer" or m.get("private") or m["id"] in covered or m["at"] < time.time() - road.WEEK:
            continue
        seen = not m["over"] and ts.came_back(m, paths, facts)
        word, says = ts.stands(m, live, seen)
        says = unsaved.cut(says)  # as the record keeps it
        if ((m["stands"] or {}).get("is"), (m["stands"] or {}).get("text")) != (word, says):
            new.append(ts.passed_line(m["id"], "stands", **{"is": word, "text": says}))
    if new:
        ts.book().add(*new)


def turned_since(saved, seen_vault, told=frozenset()):
    """The ids of the cards and messages that were ordinary when they were written and would be private now: their session turned private, or their topic
    is private, or it is a plan whose note names a private one now, or is in none of `note_tops` any more, so that nobody can tell where it went; and
    what was said on one of those, on a task that is private now or on an email, or written on a page and told to such a session.
    `saved`: the sessions' records. `seen_vault`: can the notes be read now? `told`: those that are covered already."""
    turned = {sid for sid, r in saved.items() if r.get("private")}
    kept = ts.topics_work()
    shut_, link = {name for name, t in kept.items() if t["private"]}, record_topics.for_task(kept.values())
    on_shut = lambda e: (e.get("topic") or link.get(e.get("todo"))) in shut_
    on_mail = lambda m: m["kind"] == "discuss" and not m.get("on_report") and (m.get("look") or "").startswith("Message id: ")  # from before every one of those was private
    cards_ = [c for c in ts.all_cards().values() if not c.get("private")]
    out = {c["id"] for c in cards_ if c.get("by") in turned or on_shut(c)}
    if seen_vault:
        texts = {note: ts.plan_text(note) for note in {c.get("note") for c in cards_ if c.get("plan") and c["id"] not in out | told} if note}
        if None in texts.values():  # a sync or a git command may be putting it back this moment, and it is covered for good
            time.sleep(2)
            texts.update({note: ts.plan_text(note) for note, text in texts.items() if text is None})
        notes = {note for note, text in texts.items() if text is None or ts.private_rules.names_private(text)}
        out |= {c["id"] for c in cards_ if c.get("note") in notes}
    answers_, by_key = {c["said"] for c in ts.all_cards().values() if c["id"] in out and c.get("said")}, {}
    for c in ts.all_cards().values():
        by_key.setdefault(c["key"], []).append(c)
    # a later card may have the same key: it was said on the newest there was by then
    on_card_ = lambda m: next((c["id"] for c in reversed(by_key.get(m.get("key"), ())) if c["at"] <= m["at"]), None)
    begun = {}  # {a talk's first line: the result it was asked on}
    tasks_ = {t["id"] for items in ((ts.load_cache()["tasks"] or {}).get("columns") or {}).values() for t in items if ts.private_rules.names_private(f"{t['title']}\n{t.get('description') or ''}")}
    for m in ts.book().log():  # oldest first, so what a Not right or a question is about was looked at before it
        if m["kind"] == "say" and m.get("on"):
            begun[m["id"]] = m["on"]["id"]
        if not m.get("private") and (m.get("by") in turned or on_shut(m) or on_mail(m) or m.get("todo") in tasks_ or link.get(m.get("todo")) in shut_ or m["id"] in answers_ or on_card_(m) in out or m.get("on_report") in out or begun.get(record_talks.first(m)) in out
                                     or m["kind"] == "say" and any((m[k] or {}).get("sid") in turned for k in ("sent", "came"))):  # a report is its writer's, and an answer its card's, whoever it was typed to
            out.add(m["id"])
    return out


def steps_of(covered):
    """The ids of the steps that came out of a plan whose card is covered: their names are its headings. The newest card of a note says it, as the steps are filed with each."""
    newest = {(c.get("topic"), c.get("note")): c["id"] for c in ts.all_cards().values() if c.get("ask") == "plan"}
    return {s["id"] for name, t in ts.topics_kept()[0].items() for note, found in t["plans"].items() if newest.get((name, note)) in covered for s in found}


PHONE_PROJECTS = "phone-projects.json"


def phone_projects():
    """({a project's folder: its label}, the projects something may be written on from the phone, was the vault read now). macOS keeps the minute's
    timer out of the vault, and to it there simply are no notes: then it is what the last one to read them found, so no line changes by who looks."""
    notes, path = ts.project_notes(), f"{ts.STATE}/{PHONE_PROJECTS}"
    if not notes:
        try:
            got = json.loads(ts.read(path))
            return got["labels"], got["boxes"], False
        except (OSError, ValueError, KeyError, TypeError):
            return {}, [], False
    got = {"labels": {os.path.basename(p["folder"]): p["label"] or p["name"] for p in notes if p["only"]},
           "boxes": sorted({p["label"] for p in notes if p["label"] and p["status"] in ("active", "warm")})}
    with contextlib.suppress(OSError):
        if not os.path.exists(path) or ts.read(path) != json.dumps(got):
            ts.write(path, json.dumps(got))
    return got["labels"], got["boxes"], True


def note_views(idents):
    """{what it is of: a note of one of these topics, as the phone's page reads it}. Only a note the Mac's page opens too (`plan_path`: never
    one under private/), and of one that names a private note its name and no words."""
    out = {}
    for t in ts.topics_kept()[0].values():
        for note in t["notes"] if t["id"] in idents and not t["private"] else []:
            path = ts.plan_path(note)
            if not path:
                continue
            text = re.sub(r"\A---\n.*?\n---[ \t]*\n", "", ts.read(path), flags=re.S).strip()
            if ts.private_rules.names_private(text):
                text = ts.HIDDEN
            elif len(unsaved.cut(text)) > ts.PHONE_NOTE_MOST:  # cut first: a value cut in half here would not be known for one
                text = unsaved.cut(text)[:ts.PHONE_NOTE_MOST] + "\n\nThe rest is on the Mac."
            out[f"note:{t['id']}:{note}"] = {"kind": "note", "topic": t["id"], "name": note, "text": text}
    return out


INBOX_STATE = os.path.expanduser("~/.local/state/global-inbox")  # `global-inbox`'s own: its runs and whose turn it is (tools/one_run.py)


def tests_took():
    """[(here?, seconds)] of each whole run of the tests that passed, oldest first: here (`keep_seconds` in tools/one_run.py) or on GitHub's Macs
    (`count` in tools/github_run.py, which also has those that ran here after all)."""
    found = []
    for name in ("whole-runs.jsonl", "github-runs.jsonl"):
        with contextlib.suppress(OSError), open(os.path.join(INBOX_STATE, name)) as f:
            for line in f:
                with contextlib.suppress(ValueError, KeyError, TypeError):
                    run, here = json.loads(line), name == "whole-runs.jsonl"
                    if here or run["where"] == "github" and run["passed"]:
                        found.append((run["at"], here, float(run["seconds"])))
    return [(here, seconds) for _, here, seconds in sorted(found)]


def whose_turn():
    """(the words of whoever runs all tests or installs on this Mac now, since when), or ("", None): `queue` in tools/one_run.py."""
    with contextlib.suppress(OSError), open(os.path.join(INBOX_STATE, "test-turn")) as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return f.read().strip().rpartition(", process ")[0], int(os.fstat(f.fileno()).st_mtime)
    return "", None


def going_now():
    """The test runs and the branches going live of `global-inbox`, from the notes those hold while they run (`WAITS` there). A note whose lock
    is free is a run that died, and doesn't count. `kind`: "tests"; "queued", a run that waits for its turn on this Mac; "live"; or "waits", to go live.
    One typed by hand has no note, only the turn."""
    folder, out = os.path.join(ts.STATE, ts.TEST_WAITS), []
    turn, since = whose_turn()
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not name.endswith(".json"):
            continue
        with contextlib.suppress(OSError, ValueError), open(os.path.join(folder, name)) as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)  # shared: two readings at once are no run
                continue
            except BlockingIOError:
                pass
            note = json.load(f)
            kind = "live" if name.startswith("going-") else "waits" if note.get("live") else "tests"
            here, began = bool(note.get("run")), None
            if here:  # not on GitHub's Macs: it began when it got its turn
                mine = turn == f"the tests of {note.get('root')}"
                kind, began, turn = kind if mine else "queued", since if mine else None, "" if mine else turn
            elif kind == "live" and turn.startswith("`install"):
                began, turn = since, ""
            elif kind == "tests" and (at := re.match(r"(\d{8}-\d{6})-", name)):
                began = int(time.mktime(time.strptime(at[1], "%Y%m%d-%H%M%S")))
            out.append({"kind": kind, "sid": note.get("sid"), "since": began, "here": here})
    if turn and (turn.startswith("the tests of") or not any(r["kind"] == "live" for r in out)):
        out.append({"kind": "tests" if turn.startswith("the tests of") else "live", "sid": None, "since": since, "here": True})
    return out


def small_wishes(notes):
    """The small wishes that are built together: of each project's `stories/README.md`, the part "Batch", each one's number and bold title.
    One with a private word in it is left out. `notes`: `project_notes()`."""
    out = []
    for p in notes:
        if not p["only"]:
            continue
        with contextlib.suppress(OSError, UnicodeDecodeError):
            text = ts.read(os.path.join(ts.VAULT, p["folder"], "stories", "README.md"))
            part = re.search(r"^### Batch[ \t]*\n(.*?)(?=^#{1,3} |\Z)", text, re.M | re.S)
            for n, title in re.findall(r"^(\d+)\. \*\*(.+?)\*\*", part[1] if part else "", re.M):
                if not ts.private_rules.names_private(title):
                    out.append({"project": p["label"] or p["name"], "n": int(n), "title": title.rstrip(".")})
    return out


def doors(up=None, facts=None):
    """How each session can be gone to from this Mac, as a function of its id: a button with what it runs, or words in its place. A running one
    gets "Go to session" if Herdr shows it, one that is over "Reopen session" while its transcript and its folder are there. Nothing is opened here."""
    up, facts = ts.app.open_now() if up is None else up, ts.session_facts() if facts is None else facts
    board = (ts.load_cache()["tasks"] or {}).get("columns") or {}
    own = {s[0]: t["id"] for name, items in board.items() if name != "done" for t in items for s in [ts.mac_session(t)] if s}  # a task's own session: `continue` hands its answers over too

    def door(sid):
        if sid in up:
            if not up[sid]["open"]:
                return {"note": "open in the Claude app" if up[sid]["elsewhere"] == "app" else "open outside Herdr"}
            return {"button": buttons.WORDS["go"], "args": ["continue", own[sid]] if sid in own else ["resume", sid]}
        if sid not in facts:
            return {"note": "no longer saved"}
        if not os.path.isdir(facts[sid]["cwd"]):
            return {"note": "its folder is gone"}
        return {"button": buttons.WORDS["reopen-session"], "args": ["resume", sid]}
    return door


def cache_ends(sid, facts):
    """When this session's cache ends, or None. Facts kept by an older copy don't have it until the transcript changes."""
    kept = facts.get(sid) or {}
    return kept["cache"] if "cache" in kept else ts.app.cache_end(sid)


def timed(e, up, facts):
    """What `glance`'s entry of an open session has besides: what Herdr says it does now (the record can be two minutes behind), and of one that
    waits, when its cache ends."""
    here = up.get(e["id"])
    if not here:
        return {}
    live = {"working": "works", "idle": "idle", "done": "idle", "blocked": "waits"}.get(here["status"])
    end = cache_ends(e["id"], facts) if (live or e["state"]) in ("idle", "waits") else None
    return {**({"live": live} if live else {}), **({"cache": end} if end else {})}


def overview():
    """What Overview's Projects draws: `glance`, and of each topic what `topics` has under it, and of each session
    how it can be gone to. The screen works nothing out. `cards` is `task-session cards`' answer, read here once for both: what needs the
    person never comes from an old list, so with Hermes away it is null and `cards_error` says so. Null too for a session that may not read
    private words: the cards name tasks of private topics, which this list leaves out."""
    read = ts.cards(old_ok=True)
    old = ts.topics(read)  # it looks at the sessions first
    up, facts = ts.app.open_now(), ts.session_facts()
    seen, door = ts.glance(paged=True, running=set() if ts.HIDE else set(up)), doors(up, facts)
    # every running one, with its windows where Herdr shows it; a helper nobody can open isn't one. Only for the owner's own screen: an agent gets none
    seen["running"] = [{**e, "at": up[e["id"]].get("at") or [], **door(e["id"]), **timed(e, up, facts)} for e in seen["running"] if up[e["id"]]["open"] or not e.get("helper")]
    under = {t["name"]: t for t in old["topics"]}
    keys = {c["id"]: "q:" + ts.shown_card(c)["key"] for c in ts.all_cards().values()}  # as `cards` names them
    every = {t["id"]: t for name, items in ((ts.load_cache()["tasks"] or {}).get("columns") or {}).items() if name != "done" for t in items}
    titles = {tid: t["title"] for tid, t in every.items()}
    over = ts.tasks_all_done(seen["projects"], ts.gi_has(), every.values())
    for p in seen["projects"]:
        p["cards"] = [{**c, "id": keys[c["id"]]} for c in p["cards"]]
        p["sessions"] = [{**e, **door(e["id"]), **timed(e, up, facts)} for e in p["sessions"]]
        for t in p["topics"]:
            u = under.get(t["name"]) or {}
            if t["title"] == "A private topic":  # covered for who reads this: nothing under it either, and no task's title
                u, t["made"] = {}, []
                t.pop("page"), t.pop("wait", None)
                t["decided"] = []
            for d in t["decided"]:
                here = d["file"] and os.path.exists(f"{ts.KEPT}/{d['file']}")
                d["url"] = f"file://{urllib.parse.quote(ts.KEPT)}/{d['file']}" if here else f"{ts.DASHBOARD.rstrip('/')}/{d['file']}" if ts.DASHBOARD and d["there"] else ""
            t.update(cards=u.get("cards", []), came=u.get("came", []), said=u.get("said", []), notes=u.get("notes", []), left=u.get("left", []),
                     sessions=[{**e, **door(e["id"]), **timed(e, up, facts)} for e in t["sessions"]], tasks=[titles[i] for i in t["made"] if i in titles])
            if t["state"] == "done" and t["for"] in over and t["for"] in titles and t["title"] != "A private topic":
                t["close"] = {"words": f"Its task is still open: {titles[t['for']]}", "button": "Done", "args": ["done", t["for"]]}
            t["buttons"] = buttons.of("topic", {**t, "project": p["project"]}, ts.ALONE)
    ts.add_waits(seen["projects"], read)
    lines = ts.left_side(seen["projects"], every, read)  # before `add_loners`: those rows count as tasks already
    for line in lines:
        if line["project"]:
            line["buttons"] = buttons.of("project", {**line, "own": ts.OWN}, ts.ALONE)
    ts.add_loners(seen["projects"], every, door)
    notes = {p["label"] or p["name"]: p for p in ts.project_notes()}
    for line in lines:
        if line["project"] in notes and ts.has_decisions(notes[line["project"]]):
            line["decisions"] = True
    away = ts.CARDS_AWAY if read["tasks_as_of"] else None
    return {**seen, "lines": lines, "stands": record_topics.STANDS, "loose": old["loose"], "tasks_as_of": old["tasks_as_of"],
            "cards": None if away or ts.HIDE else read, "cards_error": away, **ts.said_anywhere(seen["projects"])}
