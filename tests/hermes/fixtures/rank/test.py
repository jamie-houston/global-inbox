#!/usr/bin/env python3
"""Fixture tests for what-now.py ranking and Steps. No network: `python3 tests/hermes/fixtures/rank/test.py`."""
import atexit, shutil
import contextlib
import importlib.util
import io
import json
import sys
import os
import tempfile
import urllib.parse
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(1, os.path.join(HERE, "..", ".."))
import made_up_private  # noqa: E402,F401
FIX = json.load(open(os.path.join(HERE, "tasks.json")))
tmp = tempfile.mkdtemp()
atexit.register(shutil.rmtree, tmp, True)
os.environ["WHAT_NOW_VAULT"] = tmp
os.environ["RANK_STATE"] = os.path.join(tmp, "rank.json")
json.dump(FIX["pins"], open(os.environ["RANK_STATE"], "w"))

spec = importlib.util.spec_from_file_location("what_now", os.path.join(HERE, "..", "..", "..", "..", "hermes", "what-now.py"))
wn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wn)


class Today(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat(FIX["today"] + "T12:00:00").replace(tzinfo=tz)


def run(tasks, done=None, *argv):
    full = [{"priority": 1, "child_order": 0, "parent_id": None, **t} for t in tasks]

    def http(url, token, body=None):
        if "/completed/" in url:
            parent = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["parent_id"][0]
            return {"items": [{}] * (done or {}).get(parent, 0)}
        return {"results": full}

    wn.datetime, wn.http, wn.key = Today, http, lambda: "x"
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert wn.main([*argv, "--json"]) == 0
    return json.loads(out.getvalue())


def ids(result):
    return [i["id"][1:] for i in result["items"]]


# decision 4 order; unlabelled pinned and past-deadline items show, an undue follow-up and a capture don't;
# A later date with no deadline ("later") ranks with the undated, so API order decides
got = run(FIX["tasks"])
order = ["pinned", "past", "start", "wait", "appt", "dl-near", "dl-far", "imp", "other", "later", "lapsed"]
assert ids(got) == order, ids(got)
assert got["untagged"] == 2, got["untagged"]  # "untagged" and "wait-not"
assert not {"pin", "important"} & set(got["facets"]["topics"]), got["facets"]["topics"]

# A device keeps the due follow-up and drops other devices' items
phone = ids(run(FIX["tasks"], None, "--device", "phone"))
assert phone == ["pinned", "past", "wait", "appt"], phone

# Steps: only sub-task 1, inheriting the parent's labels, deadline and pin
parent = {"id": "p", "content": "Taxes", "labels": ["computer", "m.30", "tax", "pin"], "deadline": {"date": "2027-01-05"}}
subs = [{"id": f"s{n}", "content": f"Sub {n}", "labels": [], "parent_id": "p", "child_order": n} for n in (3, 1, 2)]
item, = run([parent, *subs])["items"]
assert item["id"] == "ts1" and item["title"] == "Sub 1 (step 1 of 3 · Taxes)", item
assert (item["context"], item["minutes"], item["deadline"], item["pinned"], item["topics"]) == \
    ("computer", 30, "2027-01-05", True, ["tax"]), item

# ticking it surfaces sub-task 2; the step's own labels win over the parent's
own = [dict(s, labels=["phone", "m.10"]) for s in subs if s["id"] != "s1"]
item, = run([parent, *own], {"p": 1})["items"]
assert item["title"] == "Sub 2 (step 2 of 3 · Taxes)", item["title"]
assert (item["context"], item["minutes"]) == ("phone", 10), item

# A long list gets the Project hint; every sub-task ticked leaves the parent itself
many = [{"id": f"m{n}", "content": f"M{n}", "labels": [], "parent_id": "p", "child_order": n} for n in range(6)]
item, = run([parent, *many])["items"]
assert item["title"].endswith("→ Project?"), item["title"]
assert ids(run([parent])) == ["p"]

# A backlog parent's step stays a backlog item
item, = run([dict(parent, labels=["computer", "m.30", "backlog", "pin"]), subs[1]])["items"]
assert item["source"] == "backlog", item

# A real deadline today or missed, then tomorrow's (start-by come or not, labelled or not), then plain
# dates today or past; a deadline two days off stays where it was (decision 4)
def dated(tid, due=None, deadline=None, labels=("computer", "m.10")):
    return {"id": tid, "content": tid, "labels": list(labels), "due": due and {"date": due},
            "deadline": deadline and {"date": deadline}}


got = ids(run([dated("stale", "2026-12-10"), dated("in-two-days", "2026-12-19", "2026-12-20"),
               dated("tom-started", "2026-12-17", "2026-12-19"), dated("tom-not-started", "2026-12-25", "2026-12-19", ()),
               dated("today", None, "2026-12-18"), dated("missed", "2026-12-17", "2026-12-17"),
               dated("pinned", None, None, ("pin",))]))
assert got == ["pinned", "missed", "today", "tom-started", "tom-not-started", "stale", "in-two-days"], got

print("rank fixtures: all passed")
