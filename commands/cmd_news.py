"""News that a job found, and `task-session news-look`: `adapters/news_mac.py` looks; what is here asks, and starts on a yes. Moved here from bin/task-session as it was.

`ts.` is what stays in `task-session`, looked up at each use (`Lent` there)."""
import subprocess
import time
import uuid

from adapters import news_mac
from core.topics import one_line

ts = None  # set by task-session as it starts

NEWS_BRIEF = "share/news-brief.md"


def news_ask(name, file, old, new, stands=None, again=False):
    """The card: fixed words, the file's name from the settings and two ids. Nothing of what the file says."""
    found = ts.asking_project("global-inbox")
    text = (f"**News for this computer in {file}: read it?** It changed ({old[:7] or 'new'} → {new[:7]}). Yes starts a session that reads the "
            "difference and tells you what is asked of this computer. It changes nothing by itself.")
    if again:
        text += " Your last yes started no session."
    q = {**ts.shape(text, "choose", list(ts.NEWS_CHOICES)), "topic": None, "title": None, "news": {"look": name, "old": old, "new": new}}
    return ts.new_question(q, ts.card_place(found) if found else "overview", None, ts.numbered(f"news-{name}"), stands=stands)


def news_cards(name):
    return sorted((c for c in ts.all_cards().values() if (c.get("news") or {}).get("look") == name and (c["end"] or {}).get("how") != "replaced"),
                  key=lambda c: c["at"])


def news_start(name, file, kept, off):
    """Each yes that nobody took: marked as taken first, then one session. `kept["started"]`: {card: its session, or why there is none}."""
    log = {m["id"]: m for m in ts.said_log()}
    for card in news_cards(name):
        m = log.get(card["said"])
        if not m or m["over"] or m["text"] != ts.NEWS_CHOICES[0] or not m.get("screen"):
            continue
        started, ids = kept.setdefault("started", {}), card["news"]
        twice = ids["new"] in kept.setdefault("read", [])
        if not off and not twice:
            try:
                ts.app.terminals()  # Herdr isn't open: it waits for the next look
            except (ts.Stop, OSError, ValueError, KeyError, subprocess.TimeoutExpired):
                return
        ts.note_passed(m["id"], "over")
        if off or twice:
            started[card["id"]] = "switched off" if off else "a session read this version already"
            continue
        sid = str(uuid.uuid4())
        message = (f"Read {news_mac.ROOT}/{NEWS_BRIEF} and do what it says. File: {file}. Was: {ids['old'] or 'none'}. Now: {ids['new']}.")
        try:
            argv = [ts.launch(), "task", *ts.claude_only(), "--project", "none", "--permission-mode", "default", "--session-id", sid, "--", message]
            ts.app.new_tab(f"News in {file}", news_mac.ROOT, argv, focus=False)
        except (ts.Stop, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
            started[card["id"]] = f"couldn't start: {ts.gist_of(e) if isinstance(e, ts.Stop) else type(e).__name__}"
            newer = next((c for c in news_cards(name) if not c["end"]), None)  # the yes is used up: ask again, in one card with what came since
            news_ask(name, file, ids["old"], newer["news"]["new"] if newer else ids["new"], stands=newer and newer["key"], again=True)
            continue
        kept["read"] = [*kept["read"], ids["new"]][-50:]
        started[card["id"]] = sid


def news_five(name, kept):
    """The last five that set it off, as the job's page says them: what was said and what came of it."""
    log, out = ts.said_log(), []
    said = {m["id"]: m for m in log}
    for card in reversed(news_cards(name)[-5:]):
        how, m, got = (card["end"] or {}).get("how"), said.get(card["said"]), kept.get("started", {}).get(card["id"])
        failed = False
        if not how:
            words = "not answered yet"
        elif how != "answered" or not m:
            words = "put away, not read"
        elif m["text"] != ts.NEWS_CHOICES[0]:
            words = f"you said {ts.NEWS_CHOICES[1]}" if m["text"] == ts.NEWS_CHOICES[1] else "you wrote something else"
        else:
            if got and ts.UUID.fullmatch(got):
                report = next((r for r in reversed(log) if r["kind"] == "report" and r["by"] == got and r.get("result")), None)
                came = f"a session was started: {one_line(report['result'], 150)}" if report and not ts.why_private(got, time.time()) else "a session was started"
            else:
                came = got or ("not started" if ts.stands(m, ())[0] == "dealt" else "starts at the next look")
                failed = came.startswith(("couldn't", "not started"))
            words = f"you said {ts.NEWS_CHOICES[0]} · {came}"
        old, new = card["news"]["old"], card["news"]["new"]
        out.append({"at": card["at"], "line": f"{old[:7] or 'new'} → {new[:7]} · {words}", "note": "", "failed": failed})
    return out


def news_look(name, blob=None, off=False):
    """What the job saw of one look. `blob`: the file's id on the fetched `main`, "" if it isn't there; None: not fetched, so only a yes is started.
    What was seen is written with the card's key, in one write; cut off before it, the card in the record says what was asked already."""
    if ts.any_session():
        raise ts.Stop("that is the news job's own: a session doesn't run it")
    file = news_mac.news().get(name)
    if not file:
        raise ts.Stop(f"no look {name!r} in the setting `news`")
    with news_mac.changing() as looks:  # one at a time
        kept = looks[name]
        off = off or bool(kept.get("paused"))  # switched off while this look was on its way
        cards = news_cards(name)
        open_, last = next((c for c in cards if not c["end"]), None), cards[-1] if cards else None
        seen = kept.get("seen")
        if off:
            if open_:
                ts.close_card(open_, "settled", why="the look for news was switched off")
                kept["seen"] = open_["news"]["old"]  # turned on again, it asks
        elif blob is not None and seen is None and not last:
            kept["seen"] = blob  # the first look only remembers
        elif blob is not None and open_:
            old, new = open_["news"]["old"], open_["news"]["new"]
            if blob in (old, "", *kept.get("read", [])):  # a session read that version: a yes would start none
                ts.close_card(open_, "settled", why="there is nothing new to read any more")
            elif blob != new:
                news_ask(name, file, old, blob, stands=open_["key"])
            kept["seen"] = blob or old
        elif blob:
            how = last and last["end"]["how"]
            asked = last and (how == "answered" and last["news"]["new"] == blob or how == "settled" and last["news"]["old"] == blob) or blob in kept.get("read", [])
            if blob != seen and seen is not None and not asked:
                news_ask(name, file, seen, blob)
            kept["seen"] = blob
        news_start(name, file, kept, off)
        kept["open"] = any(not c["end"] for c in news_cards(name))
        kept["five"] = news_five(name, kept)
    return "looked"
