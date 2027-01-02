"""The one person outside who may be asked: `task-session ask-person` and `person`, the page with their answers, and what `cards` shows of it
(`core/guest.py`). Moved here from bin/task-session as it was.

`ts.` is what stays in `task-session`, looked up at each use (`Lent` there)."""
import hashlib
import itertools
import json
import os
import secrets
import subprocess
import time
import uuid

from core import cards as record_cards, guest, hub, settings, unsaved

ts = None  # set by task-session as it starts

def guest_page():
    """{name, from, note, page} of the settings, or None: then nobody can be asked. Without a hub neither, as the page is there."""
    found = {k: settings.get(f"ask.{k}") for k in ("name", "from", "note", "page")}
    return found if found["name"] and found["from"] and found["page"] and settings.get("hub.name") else None


def ask_person(where, text, name, choices=(), why=None, links=(), title=None, group=None, slug=None, topic=None, looked=None):
    who = guest_page()
    if not who:
        raise ts.Stop(f"nobody outside can be asked: `ask` ({'name, from, page'}) or `hub` is missing in {settings.file()}")
    if name.lower() != who["name"].lower():
        raise ts.Stop(f"only {who['name']} can be asked")
    sid = ts.own_id()
    if not sid or ts.why_private(sid, time.time()):
        raise ts.Stop("only an ordinary session can ask: nothing of a private one goes out")
    project = ts.asking_project(where)
    path = ts.inbox_of(project["folder"]) if project else None
    if not path:
        raise ts.Stop(f"no active project {where!r} with an inbox")
    topic = ts.known_topic(topic) if topic else ts.own_topic()
    if (ts.topics_kept()[0].get(topic) or {}).get("private"):
        raise ts.Stop("that topic is private, so nothing of it goes out")
    try:
        if text.lstrip().startswith("["):
            if choices or why or links or title or group:
                raise ValueError("with a list on stdin each question has its own title, choices and so on")
            asked = json.loads(text)
        else:
            asked = [{"group": group, "title": title, "text": text, "choices": list(choices), "why": why, "links": [list(l.strip().rpartition(" ")[::2]) for l in links]}]
        if not 1 <= len(asked) <= 40:
            raise ValueError("1 to 40 questions on a card")
        asked = [guest.tidy(q) for q in asked]
    except (ValueError, RecursionError) as e:
        raise ts.Stop(f"not asked: {e}")
    ts.refuse(unsaved.told("\n".join(map(guest.shown, asked))), "ask", "\n".join(map(guest.shown, asked)))
    if ts.private_rules.names_private(asked):
        raise ts.Stop("not asked: its words name a private note")
    words = guest.asks(asked, who["name"], project["label"] or project["name"])
    # each question's id is made here, at random: it says nothing of the card, and a Send that was cut off and tried again gives the same ones
    q = {**ts.shape(words, None, []), "kind": "send", "choices": [guest.SEND, guest.DONT], "topic": topic, "looked": looked, "send": [{"id": uuid.uuid4().hex[:16], **one} for one in asked]}
    # after feedback the new one takes the old card's place, as a plan's does: two would leave the old words to be sent
    # only from the session that filed it or was handed the feedback: another one's card is about something else
    handed_to = {(m["key"], (m["sent"] or {}).get("sid")) for m in ts.book().log() if m["kind"] == "discuss" and m.get("key")}
    old = ts.talked_over("send", ts.inbox_name(path), lambda c: c.get("topic") == topic and (c.get("by") == sid or (c["key"], sid) in handed_to)) or {}
    key = ts.new_question(q, ts.inbox_name(path), None, ts.numbered(ts.asked_slug(slug)) if slug else (f"send-{uuid.uuid4().hex[:6]}" for _ in itertools.count()), stands=old.get("key"))
    return f"filed as {key}. Nothing goes to {who['name']} before {ts.OWNER} presses Send, and the answers come back to this project{ts.asked_as(key)}{'' if topic else ts.no_topic()}"


def sent_out(card):
    """The lines that put these questions on the page: only from the user's own Send."""
    who = guest_page()
    if not who or not card.get("send"):
        raise ts.Stop("not saved: the settings don't say any more who may be asked")
    if card.get("private") or (ts.topics_kept()[0].get(card.get("topic")) or {}).get("private") or ts.private_rules.names_private(card["send"]) or unsaved.cut(card["send"]) != card["send"]:
        raise ts.Unused("private", "there is something private in it or on its topic, so it isn't sent. The card stays open")
    at = time.time()
    return [*page_line(who), *({"ev": "guest", "do": "send", "at": at, "card": card["id"], "project": card.get("project"), **q} for q in card["send"])]


def page_line(who):
    """For whom and from whom the page is, if that isn't what was said last."""
    now = {"for": who["name"], "from": who["from"], "note": who["note"] or ""}
    return [] if guest.fold(ts.book().lines("guest"))["page"] == now else [{"ev": "guest", "do": "page", "at": time.time(), **now}]


def take_heard():
    """Make a card of each visit that came from Hermes, once. What it says is looked at again here: only questions that were sent, and their own choices."""
    record = ts.book().record
    came = [e for copy in hub.copies(record) if any(e.get("ev") == "heard" for e in copy.events) for e in feed_lines(copy) if e["ev"] == "heard" and e["for"] == record.machine]
    if not came or ts.answers_away() or ts.cards_away() or not {e["id"] for e in came} - guest.fold(ts.book().lines("guest"))["got"]:
        return
    with ts.locked():
        now, cards = guest.fold(ts.book().lines("guest")), ts.all_cards()
        for h in came:
            if h["id"] in now["got"]:
                continue
            found = []
            for a in h["answers"]:
                q = now["asked"].get(a["q"])
                says = q and guest.answer(a, q)
                if says:
                    found.append({"q": a["q"], "title": q["title"], **says, **({"was": was} if a.get("was") and (was := guest.answer(a["was"], q)) else {})})
            lines, asked = [], found and now["asked"][found[0]["q"]]
            if found:
                by, topic = cards.get(asked.get("card")) or {}, ts.topics_kept()[0]
                lines = [{"ev": "card", "id": ts.made_up("heard", h["id"]), "at": h["at"], "key": f"{asked.get('project')}:answers-{h['id'][:6]}", "heard": h["id"], "answers": found,
                          **guest.card({**h, "project": asked.get("project"), "answers": found}, (now["page"] or {}).get("for") or "They"), **({"by": by["by"]} if by.get("by") else {}),
                          **({"topic": by["topic"]} if by.get("topic") in topic and not topic[by["topic"]]["private"] else {})}]
            ts.book().add(*lines, {"ev": "guest", "do": "got", "at": time.time(), "heard": h["id"]}, known=True)


def feed_lines(copy):
    skipped = {i for i, _ in copy.state().skipped}
    return [e for i, e in enumerate(copy.events) if i not in skipped]


def heard_rows(card):
    """The answers on a card, for a session or a terminal."""
    return [row for a in card.get("answers") or [] for row in (f"{a['title']}:", *guest.quoted(a, f"{ts.book().record.folder}/guest"))]


def person(what=None, name=None):
    who = guest_page()
    if not who:
        raise ts.Stop(f"nobody outside can be asked: there is no `ask` in {settings.file()}")
    now, mine = guest.fold(ts.book().lines("guest")), not any(os.environ.get(k) for k in ts.SESSION_ENV)
    late = "" if what in (None, "pictures") else "\nHermes couldn't be reached: until it is, the page stays as it was. It is tried again each minute."
    if what == "pictures":
        card = record_cards.find(ts.all_cards(), name or "")
        files = [f"{ts.book().record.folder}/guest/{p}.jpg" for a in (card or {}).get("answers") or [] for p in a["pics"]]
        there = [f for f in files if os.path.isfile(f) and os.path.getsize(f)]
        if not files:
            raise ts.Stop("no pictures came with that one")
        if mine and there:
            subprocess.run(["open", *there], check=False)
        return "\n".join(there) + ("" if len(there) == len(files) else f"\n{len(files) - len(there)} not here: on its way from Hermes, or taken back")
    if what and not mine:
        raise ts.Stop(f"only {ts.OWNER} does this, in a terminal of their own")
    path = f"{ts.book().record.folder}/guest.key"
    if what == "close":
        if name not in guest.still(now):
            raise ts.Stop(f"no question {name!r} is on the page")
        ts.book().add({"ev": "guest", "do": "close", "at": time.time(), "id": name})
        return f"“{now['asked'][name]['title']}” is off the page. Pictures that came with it leave Hermes in 30 days.{'' if ts.sync_now() else late}"
    if what not in (None, "new-link"):
        raise ts.Stop("new-link, close ID or pictures KEY")
    if what == "new-link":
        key = secrets.token_urlsafe(24)
        with open(os.open(f"{path}.new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(key)
        os.replace(f"{path}.new", path)  # before its line: a link the page takes is never one nobody has
        ts.book().add(*page_line(who), {"ev": "guest", "do": "link", "at": time.time(), "hash": hashlib.sha256(key.encode()).hexdigest()})
        return f"{who['page']}#{key}\nThe old link stops, and {who['name']} needs this one.{'' if ts.sync_now() else late}"
    key = ts.read(path) if os.path.isfile(path) else None
    good = key and hashlib.sha256(key.encode()).hexdigest() == now["hash"]
    link = f"{who['page']}#{key}" if good else f"no link yet: task-session {who['name'].lower()} new-link"
    out = [f"{who['name']}'s link: {link if mine else f'{ts.Owner} sees it in a terminal of their own'}"]
    log, newest = {m["id"]: m["text"] for m in ts.said_log()}, {}
    for c in ts.all_cards().values():
        for a in c.get("answers") or [] if not (ts.HIDE and ts.shut(c)) else []:
            newest[a["q"]] = (c, a)
    asked = guest.still(now)
    waits = [f"- {i} {q['title']} ({q.get('project')}, asked {guest.day(q['at'])})" for i, q in asked.items() if i not in newest]
    out += [f"\nOPEN ({len(waits)})", *waits]
    if newest:
        out.append(f"\nANSWERED: {ts.HEARD}")
    for i, (c, a) in newest.items():
        says = f"{ts.Owner}: {log.get(c['said'], '?')}" if c["said"] else "closed" if c["end"] else f"waits for {ts.OWNER}'s go"
        out += [f"- {i} {a['title']} ({c.get('project')}{'' if i in asked else ', off the page'}) · {says}", *guest.quoted(a, f"{ts.book().record.folder}/guest")]
    return "\n".join(out)
