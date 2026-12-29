#!/usr/bin/env python3
"""rank-mirror.py against a fake Todoist. No network: `python3 tests/hermes/fixtures/rank/test_mirror.py`."""
import atexit, shutil
import contextlib
import importlib.util
import io
import json
import sys
import os
import tempfile
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(1, os.path.join(HERE, "..", ".."))
import made_up_private  # noqa: E402,F401
TODAY = "2026-12-18"
tmp = tempfile.mkdtemp()
atexit.register(shutil.rmtree, tmp, True)
os.makedirs(os.path.join(tmp, "_hermes", "logs"))
os.environ["WHAT_NOW_VAULT"] = tmp
os.environ["RANK_STATE"] = os.path.join(tmp, "rank.json")
os.environ["ASKS_STATE"] = os.path.join(tmp, "asks.json")
os.environ["REVIEWLIB_STATE"] = os.path.join(tmp, "reviews.json")

spec = importlib.util.spec_from_file_location("rank_mirror", os.path.join(HERE, "..", "..", "..", "..", "hermes", "rank-mirror.py"))
rm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rm)


class Today(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat(TODAY + "T12:00:00").replace(tzinfo=tz)


TASKS, CREATED, WRITES = {}, [], []


def task(tid, labels=(), p=3, due=None, deadline=None, description="", parent=None, recurring=False):
    TASKS[tid] = {"id": tid, "content": tid, "labels": list(labels), "priority": 5 - p, "parent_id": parent,
                  "child_order": 0, "description": description, "project_id": "made-inbox",
                  "due": {"date": due, "is_recurring": recurring} if due else None,
                  "deadline": {"date": deadline} if deadline else None}


def http(url, token, body=None):
    if "/completed/" in url:
        return {"items": []}
    if body is None:
        if url.split("?")[0].endswith("/tasks"):
            return {"results": [dict(t) for t in TASKS.values()]}
        return dict(TASKS[url.rsplit("/", 1)[1]])
    WRITES.append((url, body))
    if url.endswith("/tasks"):
        CREATED.append(body)
        return {"id": f"new{len(CREATED)}", **body}
    t = TASKS[url.rsplit("/", 1)[1]]
    for k, v in body.items():
        if k == "due_date":
            t["due"] = {"date": v}
        elif k == "deadline_date":
            t["deadline"] = {"date": v} if v else None
        else:
            t[k] = v
    return dict(t)


rm.wn.datetime = rm.ops.datetime = Today
rm.wn.http, rm.wn.key = http, lambda: "x"


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = rm.main(list(argv))
    assert code == 0, out.getvalue()
    return out.getvalue()


def p(tid):
    return 5 - TASKS[tid]["priority"]


def state():
    return json.load(open(os.environ["RANK_STATE"]))


# important: only open undated p1/p2, backlog included, never captures or reviews
task("u1", p=1)
task("u2", ["backlog"], p=2)
task("u3", p=3)
task("d1", p=1, due="2026-12-30")
task("dl", p=1, deadline="2026-12-30")
task("rev", ["review"], p=1)
assert "u1" in run("important", "--dry-run") and not WRITES
run("important")
assert [t for t in TASKS if "important" in TASKS[t]["labels"]] == ["u1", "u2"]

# mirror: top 5 p1, next 10 p2, rest p3, backlog p4, skipped labels untouched
TASKS.clear(), WRITES.clear()
for n in range(20):
    task(f"n{n:02}", deadline=f"2027-01-{n + 1:02}")
task("back", ["backlog", "pin"], p=1)
task("backstep", parent="back")
task("rev", ["review"], p=1)
task("cap", ["capture"], p=1)
task("wait", ["waiting"], p=1, due="2026-12-30")
assert run("--dry-run") and not WRITES
run()
assert [p(f"n{n:02}") for n in range(20)] == [1] * 5 + [2] * 10 + [3] * 5
assert (p("back"), p("backstep"), p("wait"), p("rev"), p("cap")) == (4, 4, 3, 1, 1)
# writes only on change
WRITES.clear()
assert run() == "" and not WRITES

# pins lapse after their end date; a hand-added one stays. A dragged date is kept and recorded.
TASKS.clear(), WRITES.clear()
task("old", ["pin"])
task("live", ["pin"])
task("hand", ["pin"])
task("drag", due="2026-12-28", deadline="2026-12-31")
json.dump({"old": {"pin_until": "2026-12-17"}, "live": {"pin_until": TODAY},
           "drag": {"wrote_due": "2026-12-26"}}, open(os.environ["RANK_STATE"], "w"))
run()
assert ["pin" in TASKS[t]["labels"] for t in ("old", "live", "hand")] == [False, True, True]
assert TASKS["drag"]["due"]["date"] == "2026-12-28" and state()["drag"]["wrote_due"] is None
edit, = [json.loads(l) for l in open(rm.ops.LEAD_EDITS)]
assert (edit["old"], edit["new"], edit["deadline"]) == ("2026-12-26", "2026-12-28", "2026-12-31"), edit

# rot: cadence rolls (keeping a lead of a week or more), no cadence asks once on a card, recurring and today are left alone
TASKS.clear(), CREATED.clear()
task("roll", due="2026-12-05", deadline="2026-12-10", description="pay it\ncadence: monthly")
task("ask", deadline="2026-12-17")
task("rec", due="2026-12-01", deadline="2026-12-02", recurring=True)
task("now", deadline=TODAY)
run()
run()
assert (TASKS["roll"]["deadline"]["date"], TASKS["roll"]["due"]["date"]) == ("2027-01-10", "2027-01-03")
asked, = json.load(open(os.environ["ASKS_STATE"]))["asks"].values()
assert not CREATED and (asked["kind"], asked["task"], asked["deadline"]) == ("deadline", "ask", "2026-12-17"), asked
assert TASKS["rec"]["deadline"]["date"] == "2026-12-02" and TASKS["now"]["deadline"]["date"] == TODAY

assert rm.next_deadline(date(2026, 1, 31), "monthly", date(2026, 2, 1)) == date(2026, 2, 28)
assert rm.next_deadline(date(2026, 1, 31), "monthly", date(2026, 3, 1)) == date(2026, 3, 31)
assert rm.next_deadline(date(2026, 12, 4), "weekly", date(2026, 12, 18)) == date(2026, 12, 18)

print("mirror fixtures: all passed")
