#!/usr/bin/env python3
"""Fill in missing locations on upcoming Google Calendar events.

  calendar-enrich.py [run] [--dry-run]
      Daily cron (gate script for an LLM job). Looks WINDOW_DAYS ahead for timed events with no
      location and sorts them:
        virtual   conference link / meeting-ish title  -> left blank
        home      title matches a home keyword         -> the home address (private.json)        (auto-filled)
        known     same title has a location elsewhere  -> that location       (auto-filled)
        unknown   everything else                      -> handed to the agent, which calls `skip` or `ask`;
                                                          an ask is a card to answer (hermes-asks.py)
      Fills are patched onto the base event of a recurring series. Every run appends to
      _hermes/logs/calendar-enrich.md. Stdout is the agent's input: JSON of the unknown events that have
      no ask yet, or {"wakeAgent": false} when there is none (free run).

  calendar-enrich.py set "<title>" "<address>"   fill every upcoming event with that title and
                                                  remember it (answers a question)
  calendar-enrich.py ask "<ref or title>" [--guess "<address>"]   file a question card about where it is
  calendar-enrich.py skip "<ref or title>"       never ask about that title again (no address needed)
  calendar-enrich.py home "<keyword>"            events whose title contains <keyword> are at home
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import sys
from collections import Counter, defaultdict

GAPI_DIR = "/home/hermes/.hermes/skills/productivity/google-workspace/scripts"
STATE = "/home/hermes/.hermes/state/calendar-enrich.json"
LOG = "/home/hermes/vault/_hermes/logs/calendar-enrich.md"

WINDOW_DAYS = 14
LEARN_DAYS = 90      # look back this far for titles that already carry a location
MAX_NEW_QUESTIONS = 8

VIRTUAL_WORDS = [
    "stand up", "standup", "stand-up", "daily", "sync", "1on1", "1:1", "retro", "sprint",
    "demo", "release", "council", "grooming", "refinement", "catch up", "catch-up", "tech talk",
    "enablement", "check in", "check-in", "triage", "champions", "weekly", "team meeting",
    "builders", "monitoring", "office hours", "all hands", "all-hands", "planning",
]
MEETING_URL = re.compile(r"teams\.microsoft\.com|zoom\.us|meet\.google\.com|webex\.com", re.I)


def private(key):
    """Personal values live in one file on this machine, never in git."""
    try:
        with open("/home/hermes/.hermes/state/private.json") as f:
            return json.load(f)[key]
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"private setting {key!r} missing from ~/.hermes/state/private.json ({e.__class__.__name__})")


def norm(title: str) -> str:
    return re.sub(r"\s+", " ", title.strip().lower())


def load_state() -> dict:
    try:
        with open(STATE) as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    s.setdefault("known", {})      # normalized title -> address (learned from answers)
    s.setdefault("skip", [])       # normalized titles that need no address
    s.setdefault("home", [])       # extra home keywords
    s.setdefault("refs", {})       # the job's name for an event -> its title, of the last run
    return s


def save_state(s: dict) -> None:
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    new = f"{STATE}.{os.getpid()}"  # whole or not at all: an answer may be read in at the same moment
    with open(new, "w") as f:
        json.dump(s, f, indent=1, sort_keys=True)
    os.replace(new, STATE)


def service():
    sys.path.insert(0, GAPI_DIR)
    import google_api  # noqa: E402  (the google-workspace skill's helper; reuses its token)
    return google_api.build_service("calendar", "v3")


def fetch(svc, start: dt.datetime, end: dt.datetime) -> list[dict]:
    out, token = [], None
    while True:
        r = svc.events().list(
            calendarId="primary", timeMin=start.isoformat(), timeMax=end.isoformat(),
            singleEvents=True, orderBy="startTime", maxResults=250, pageToken=token,
        ).execute()
        out += r.get("items", [])
        token = r.get("nextPageToken")
        if not token:
            return out


def declined(e: dict) -> bool:
    return any(a.get("self") and a.get("responseStatus") == "declined" for a in e.get("attendees", []))


def is_virtual(e: dict) -> bool:
    if e.get("hangoutLink") or e.get("conferenceData"):
        return True
    if MEETING_URL.search((e.get("description") or "") + " " + (e.get("location") or "")):
        return True
    t = norm(e.get("summary", ""))
    return any(w in t for w in VIRTUAL_WORDS)


def key(e: dict) -> str:
    return e.get("recurringEventId") or e["id"]


def patch(svc, e: dict, location: str) -> None:
    svc.events().patch(calendarId="primary", eventId=key(e), body={"location": location}).execute()


def ref(e: dict) -> str:
    """A name for an event that the agent can type on a command line: nothing a stranger wrote."""
    return "ev-" + hashlib.sha1(key(e).encode()).hexdigest()[:8]


def needs_place(e: dict) -> bool:
    """Timed, coming, and with no location. All-day ones are stays, reminders, birthdays."""
    return not (e.get("location") or e.get("status") == "cancelled" or declined(e)) and "dateTime" in e.get("start", {})


def without_place(svc, title: str, days: int) -> list[dict]:
    """The upcoming events of this title with no location, one per series."""
    now = dt.datetime.now(dt.timezone.utc)
    found = {}
    for e in fetch(svc, now, now + dt.timedelta(days=days)):
        if norm(e.get("summary", "")) == norm(title) and not e.get("location"):
            found.setdefault(key(e), e)
    return list(found.values())


def asks():
    """hermes-asks.py, beside this file."""
    spec = importlib.util.spec_from_file_location("hermes_asks", os.path.join(os.path.dirname(os.path.realpath(__file__)), "hermes-asks.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def log(lines: list[str]) -> None:
    if not lines:
        return
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    new = not os.path.exists(LOG)
    with open(LOG, "a") as f:
        if new:
            f.write("# calendar-enrich log\n\nWritten by `calendar-enrich.py`; one line per fill/question.\n\n")
        for ln in lines:
            f.write(f"- {stamp} — {ln}\n")


def cmd_run(args) -> int:
    st = load_state()
    svc = service()
    now = dt.datetime.now(dt.timezone.utc)
    upcoming = fetch(svc, now, now + dt.timedelta(days=WINDOW_DAYS))
    past = fetch(svc, now - dt.timedelta(days=LEARN_DAYS), now)

    # Learn: the most common location already used for each title.
    seen: dict[str, Counter] = defaultdict(Counter)
    for e in past + upcoming:
        if e.get("location"):
            seen[norm(e.get("summary", ""))][e["location"]] += 1
    learned = {t: c.most_common(1)[0][0] for t, c in seen.items()}
    learned.update(st["known"])

    home = private("home_address")
    import private_settings  # beside this script
    home_words = [norm(w) for w in private_settings.get("calendar_home_words") or []] + st["home"]
    filled, unknown, done_keys = [], [], set()
    for e in upcoming:
        if not needs_place(e):
            continue
        title = norm(e.get("summary", ""))
        k = key(e)
        if k in done_keys or title in st["skip"] or is_virtual(e):
            continue
        done_keys.add(k)
        where = None
        if any(w in title for w in home_words):
            where, why = home, "home"
        elif title in learned:
            where, why = learned[title], "known"
        if where:
            if not args.dry_run:
                patch(svc, e, where)
            filled.append(f"{e.get('summary')} → {where} ({why})")
            continue
        unknown.append(e)

    lines = [f"filled: {f}" for f in filled]
    book = asks()
    if not args.dry_run:
        left = [e for e in upcoming if needs_place(e) and not is_virtual(e) and norm(e.get("summary", "")) not in st["skip"]
                and norm(e.get("summary", "")) not in learned and not any(w in norm(e.get("summary", "")) for w in home_words)]
        book.refresh(left)
    have = book.open_titles()
    ask = {}  # one of each title: the answer goes on all of them
    for e in unknown:
        if norm(e.get("summary", "")) not in have:
            ask.setdefault(norm(e.get("summary", "")), e)
    ask = list(ask.values())[:MAX_NEW_QUESTIONS]
    if not args.dry_run:
        st = load_state()  # again: an answer may have come in since
        st["refs"] = {ref(e): e.get("summary", "") for e in ask}
        st.pop("asked", None)
        save_state(st)
        log(lines)

    if not ask:
        print(json.dumps({"wakeAgent": False}))
        if args.dry_run:
            print("\n".join(lines) or "nothing to do", file=sys.stderr)
        return 0

    print(json.dumps({
        "filled_automatically": filled,
        "need_an_address": [
            {"ref": ref(e), "title": e.get("summary"), "start": e["start"]["dateTime"],
             "description": (e.get("description") or "")[:300],
             "attendees": [a.get("email") for a in e.get("attendees", []) if not a.get("self")][:4]}
            for e in ask],
    }, indent=1, ensure_ascii=False))
    return 0


def cmd_set(args) -> int:
    st = load_state()
    svc = service()
    title = norm(args.title)
    st["known"][title] = args.address
    events = without_place(svc, title, 60)
    for e in events:
        patch(svc, e, args.address)
    n = len(events)
    save_state(st)
    log([f"set: {args.title} → {args.address} ({n} event{'s' if n != 1 else ''} updated)"])
    print(f"{args.title!r} → {args.address}: {n} upcoming event(s) updated; remembered for next time")
    return 0


def cmd_ask(args) -> int:
    print(asks().add(args.title, args.guess))
    return 0


def cmd_skip(args) -> int:
    st = load_state()
    args.title = st["refs"].get(args.title, args.title)
    t = norm(args.title)
    if t not in st["skip"]:
        st["skip"].append(t)
    save_state(st)
    log([f"skip: {args.title} (no address needed)"])
    print(f"{args.title!r} will not be asked about again")
    return 0


def cmd_home(args) -> int:
    st = load_state()
    w = norm(args.keyword)
    if w not in st["home"]:
        st["home"].append(w)
    save_state(st)
    log([f"home keyword: {args.keyword}"])
    print(f"events with {args.keyword!r} in the title will get the home address")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run")
    r.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("set"); s.add_argument("title"); s.add_argument("address")
    a = sub.add_parser("ask"); a.add_argument("title"); a.add_argument("--guess")
    k = sub.add_parser("skip"); k.add_argument("title")
    h = sub.add_parser("home"); h.add_argument("keyword")
    args = ap.parse_args()
    if args.cmd in (None, "run"):
        if args.cmd is None:
            args.dry_run = False
        return cmd_run(args)
    return {"set": cmd_set, "ask": cmd_ask, "skip": cmd_skip, "home": cmd_home}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
