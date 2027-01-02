"""Presses from the phone's page: what was pressed on a topic's page, in a project's box, on a talk or on a result is done with the same command as
the Mac's button. Taking the presses in stays in bin/task-session; these were moved out of it as they were, and what stays there is reached through
`ts.`, looked up at each use."""
import datetime
import json
import re
import time

from core import buttons, feed as record_feed, hub, reviews, road, snapshots as record_snapshots, talks as record_talks
from core.record import clean
from sessions import Stop

ts = None  # set by task-session as it starts


def save_task_talk(t, text, mid):
    """The same from the phone: saved first and told after (`tell`), so with nobody in reach it waits, as what is said there on a card."""
    _, sid, term, more = ts.on_task(t, text)
    private = bool(ts.why_private(ts.hears_words(sid, term), time.time()))
    ts.book().add(ts.said_line("discuss", text, mid=mid, private=private, **more), ts.passed_line(mid, "held"))


def mac_job_press(press):
    """On, off or how often for a job of this Mac's own, with what its screen does (`adapters/jobs_mac.py`). -> why not, or None."""
    from adapters import jobs_mac
    do, choice, was = road.ON_MAC[press["do"]], None, None
    if do == "often":
        given = json.loads(press["text"])
        choice, was = given["often"], given["was"]
    return jobs_mac.from_phone(press["card"].rpartition(":")[2], do, choice, was)


def page_press(press, broke, later):
    """Do it, with the same command as the Mac's button. -> why not, in one word, or None."""
    do, words, switch, mid = press["do"], " ".join(clean(press["text"]).split()), road.on(ts.book().record.events), ts.made_up("press", press["id"])
    if do in road.ON_MAC:
        return mac_job_press(press)
    if do in road.ON_JOB:
        if ts.ALONE:
            return "failed"  # no front desk starts a review
        ts.review_run(press["card"], reviews.WHEN[do], mid, press["at"], later)
        return None
    sent = record_snapshots.newest(ts.book().record)
    of = switch and next((i for i in sent if road.changed(switch["secret"], i) == press["card"]), None)
    what = sent.get(of) or {}
    if do in road.ON_BOX:  # a question in the box on top of Messages: it does nothing but ask
        if what.get("kind") != "box":
            return "old"
        if not words:
            return "empty"
        if ts.private_rules.names_private(words):
            return "private"  # said on the phone, where the question would otherwise just vanish: a private one's words don't come back there
        if any(m["id"] == mid for m in ts.book().log()):
            return None  # cut off after its words were saved
        if do == "box-on":  # "area home | words"; a result has a line of its own and is asked on there
            on, _, asked = words.partition(" | ")
            kind, _, ident = on.partition(" ")
            if kind == "mail" and ident and asked.strip():  # Send feedback on the phone: the ids came, `discuss` reads the mail itself
                if ts.ALONE:
                    return "failed"
                if broke:
                    return "broke"  # cut off halfway: the words may have gone, and twice is worse
                try:
                    ts.discuss(ident.split(), asked)
                except Stop:
                    return "failed"  # the email left the Review, or no front desk could be had
                return None
            if kind == "task" and ident and asked.strip():  # as Ask on the Mac's task: its session gets the words, else the front desk
                if ts.ALONE:
                    return "failed"  # no front desk to read it
                try:
                    t = ts.task(ident)
                except ts.Gone:
                    return "moved"
                except Stop:
                    return "failed"  # the list can't be read now: nothing changed
                if ts.task_private(t):
                    return "private"
                save_task_talk(t, asked, mid)
                later["typed"].append(lambda: ts.tell([mid]))
                return None
            if kind not in ("area", "job") or not ident or not asked.strip() or kind == "area" and ident not in {p.get("area") for p in ts.project_notes()}:
                return "old"
            ts.ask_thing(kind, ident, asked, None, mid, later)
            return None
        ts.topic_ask(None, words, mid, later)
        return None
    if do in road.ON_TALK:
        return press_on_talk(press["card"], do, words, switch, mid, later)
    if do in road.ON_RESULT and not what:
        return press_on_result(press["card"], do, words, switch, mid, later)
    if not what or what["kind"] not in ("topic", "project"):
        return "old"  # nothing the page had, or it had it before the phone was last switched on
    if do in road.ON_ORDER:
        found = record_feed.order_words(words)
        ids = {road.changed(switch["secret"], t["id"]): t["id"] for t in ts.topics_kept()[0].values()}
        if not found or not all(i in ids for i in found[1]):
            return "moved"
        with ts.locked("topics.lock"):
            try:
                ts.queue_save(*([ids[i] for i in some] for some in found), page=True)
            except Stop:
                return "moved"
        return None
    if ts.private_rules.names_private(words):
        return "private"
    if any(m["id"] == mid for m in ts.book().log()):
        return None  # cut off after its words were saved
    if broke and do in ts.STARTS:
        return "broke"
    if what["kind"] == "project":
        label = what["project"]
        if do == "ok":
            until, *there = words.split() or [""]  # the page's own ids
            ts.topic_ok_all(label, until, [i for i in sent if road.changed(switch["secret"], i) in there])
            return None
        if not what.get("box") or do not in road.ON_PROJECT or not words:
            return "moved"
        if do == "ask":
            ts.topic_ask(label, words, mid, later)
            return None
        line = words if ":" in words else f"{words}: {words}"
        with ts.locked("topics.lock"):
            ts.topic_new(line, label) if do == "new" else ts.topic_room(line, project=label)
        return None
    name = next((n for n, t in ts.topics_kept()[0].items() if t["id"] == of), None)
    row = name and next({**t, "project": p["project"]} for p in ts.glance(lambda e, text: text, paged=True)["projects"] for t in p["topics"] if t["id"] == of)
    if not row or row["private"] or what.get("private"):
        return "private" if row else "old"
    if do not in buttons.pressable(row):
        return "moved"  # it stands elsewhere since the page was drawn
    if do == "say":
        if not words or ts.private_words(name, words):
            return "private" if words else "empty"
        ts.topic_say(name, words, mid, later)
        return None
    if do == "not-right":
        if not words:
            return "empty"
        ts.topic_not_right(name, words, mid, later)
        return None
    if do == "ok" and row["ended"] > press["at"]:
        return "moved"  # reopened and finished once more since: that one nobody has looked at
    if do == "hand-off":
        ts.topic_hand_off(name, later=later)
        return None
    if do == "start":
        done = {e["press"] for e in ts.book().record.events if e.get("ev") == "taken" and (e.get("how") == "taken" or e.get("why") == "broke") and e["at"] > time.time() - road.CLAIM}
        if any(p.get("ev") == "press" and p.get("do") == "start" and p.get("card") == press["card"] and p.get("id") in done
               for copy in hub.copies(ts.book().record) for p in copy.events):
            return "moved"  # one was started a moment ago, and its session may not be in the record yet
        ts.topic_start(name, later=later)
        return None
    if do == "show-plan":  # as the Mac's button does it: `planCard` in Overview's lib.js
        with ts.locked():
            ts.ask_plan(row["project"], f"Plan for: {re.sub(r'[][]', '', row['title'])}", ["Read it, then say yes or what to change"], row["wait"]["note"], topic=name)
        return None
    with ts.locked("topics.lock"):
        if do == "off":
            if words not in road.PUT_OFF:
                return "empty"
            day = datetime.date.fromtimestamp(press["at"]) + datetime.timedelta(days=int(words))  # from when it was pressed, as a snooze
            if day <= datetime.date.fromtimestamp(time.time()):
                return "late"
            ts.topic_blocked(name, "Put off", until=day.isoformat())
        else:
            {"room": lambda: ts.topic_room(name), "room-now": lambda: ts.topic_room(name, now=True), "room-off": lambda: ts.topic_room(name, off=True), "done": lambda: ts.topic_done(name),
             "reopen": lambda: ts.topic_reopen(name), "first": lambda: ts.topic_order([name]), "ok": lambda: ts.topic_ok(name), "ok-off": lambda: ts.topic_ok(name, off=True), "unblock": lambda: ts.topic_unblock(name)}[do]()
    return None


def press_on_talk(card, do, words, switch, mid, later):
    """Go on with a talk from the phone, or make a topic of it. The page has a private one without its words, and no button there."""
    log = [m for m in ts.book().log() if m["kind"] == "say"]
    m = switch and next((m for m in log if road.changed(switch["secret"], record_talks.first(m)) == card), None)
    if not m:
        return "old"
    if ts.private_rules.names_private(words) or (do == "make" and m.get("private")):
        return "private"
    start = record_talks.first(m)
    if do == "unfile":
        head = next((x for x in log if x["id"] == start), m)
        if not head.get("box") or not head.get("project") or ts.topic_of_say(head):
            return "moved"
        with ts.as_owner():
            ts.topic_unfile(start)
    elif do == "desk":
        if m.get("private"):
            return "private"
        with ts.as_owner():
            ts.talk_to_desk(start)
    elif do == "make":
        if ts.topic_of_say(next((x for x in log if x["id"] == start), m)):
            return "moved"
        with ts.locked("topics.lock"):
            ts.topic_make(start)
    elif not words:
        return "empty"
    elif not any(x["id"] == mid for x in log):  # else it was cut off after they were saved
        ts.topic_more(start, words, mid, later)
    return None


def press_on_result(card, do, words, switch, mid, later):
    """Not right or Ask, on something that came out. The page has a private one without its words, and no button there."""
    m = switch and next((m for m in ts.said_log() if m["kind"] == "report" and road.changed(switch["secret"], m["id"]) == card), None)
    if not m or ts.ALONE:  # by itself there is no front desk to read it
        return "old"
    if m.get("private") or ts.private_rules.names_private(words):
        return "private"
    if not words:
        return "empty"
    if not any(x["id"] == mid for x in ts.book().log()):  # else it was cut off after they were saved, and the desk finds them under `reports`
        ts.ask_thing("result", m["id"], words, None, mid, later) if do == "ask" else ts.not_right(m["id"], words, mid, later)
    return None
