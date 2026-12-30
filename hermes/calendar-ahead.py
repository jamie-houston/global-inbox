#!/usr/bin/env python3
"""The owner's main calendar, for a question they ask in Messages: from 14 days back to 60 days ahead, as JSON. It only reads.

What is printed is all that leaves this machine: when, title and place, and whether an invitation is still unanswered. Never a description, a guest or
a link. One marked private, or that names a private note, is only "Busy"; what was declined or cancelled isn't there."""
import datetime as dt
import importlib.util
import json
import os
import re
import sys

PY = "/home/hermes/.hermes/hermes-agent/venv/bin/python"  # Hermes's own: google_api needs it
BACK, AHEAD = 14, 60  # days
LINK = re.compile(r"(?i)\b(?:[a-z][a-z0-9+.-]*://|www\.|(?:[a-z0-9-]+\.)+[a-z]{2,}/)\S+")  # also one without its beginning
PRIVATE = re.compile(r"(?i)\bprivate(?:/|%2f)")  # a private note, named or linked


def enrich():
    """calendar-enrich.py, beside this file: it knows how to read the calendar."""
    spec = importlib.util.spec_from_file_location("calendar_enrich", os.path.join(os.path.dirname(os.path.realpath(__file__)), "calendar-enrich.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def entries(events):
    declined, out = enrich().declined, []
    for e in events:
        if e.get("status") == "cancelled" or declined(e):
            continue
        when = {k: (e.get(k) or {}).get("dateTime") or (e.get(k) or {}).get("date") for k in ("start", "end")}
        if e.get("visibility") in ("private", "confidential") or any(PRIVATE.search(e.get(k) or "") for k in ("summary", "location", "description")):
            out.append({**when, "title": "Busy", "place": None, "unanswered": False})
            continue
        out.append({**when, "title": LINK.sub("(link)", e.get("summary") or "(no title)"), "place": LINK.sub("(link)", e.get("location") or "") or None,
                    "unanswered": any(a.get("self") and a.get("responseStatus") == "needsAction" for a in e.get("attendees") or [])})
    return out


def main():
    if sys.argv[1:] != ["--there"]:
        os.execv(PY, [PY, os.path.realpath(__file__), "--there"])
    calendar, now = enrich(), dt.datetime.now(dt.timezone.utc)
    print(json.dumps(entries(calendar.fetch(calendar.service(), now - dt.timedelta(days=BACK), now + dt.timedelta(days=AHEAD))), ensure_ascii=False))


if __name__ == "__main__":
    main()
