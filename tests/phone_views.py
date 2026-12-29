"""What the Mac's screens and the phone's page each hold of one made-up record and one made-up board, as `test_phone_views.mjs` reads them:
{mac: {glance, cards, board, overview: what Overview's own command prints}, phone: the page's list}. The real `task-session`, the real road to a made-up hub."""
import datetime
import io
import json
import time
import unittest

import test_phone_projects as projects
import test_phone_tasks as tasks
from adapters import tasks_dashboard
from core import feed

ts, OUT = projects.ts, {}


class Both(projects.Base):
    def test_all(self):
        self.switch()
        self.every_state()
        self.as_guarded(projects.E, lambda: ts.ask("proj", "Try the new door", kind="todo"))
        self.later(1)
        for name in ("rain", "glue", "both", "frost"):  # each way to wait: until a date, for another topic, for both, and `held` for neither
            ts.topic_join(name, "x", "proj")
        self.later(1)
        ts.topic_blocked("rain", "It is wet out", until=tasks.LATER)
        ts.topic_blocked("frost", "", until=(datetime.date.fromtimestamp(ts.time.time()) + datetime.timedelta(days=1)).isoformat())  # by the clock that `later` moved: past midnight in the evening
        ts.topic_blocked("glue", "It has to dry", on="next")
        ts.topic_blocked("both", "", on="next", until=tasks.LATER)
        self.as_guarded(projects.E, lambda: ts.ask("proj", "Is the lamp good? " + "It was hung over the bench on Friday. " * 30, kind="yesno", topic="bare"))
        self.carry()
        label = next(p["label"] or p["name"] for p in ts.project_notes())
        soon, task = int(time.time() * 1000) + 3600000, tasks.task
        columns = {
            "todo": [task("t1", due=tasks.TODAY, under=label, context="computer", minutes=30), task("t2", under=label, context="phone", minutes=10), task("t3", step=True, area="work", due=tasks.LATER),
                     task("t4", due=tasks.TODAY, asleep=soon, context="home"), task("t5", deadline=tasks.TOMORROW, under="credit-cards", area="financial"), task("t9", request="Pip", area="family", minutes=60)],
            "doing": [task("t11", due=tasks.TODAY, under=label), task("t12", due="2020-01-01", under=label), task("t13", deadline=tasks.TOMORROW, under=label), task("t6", due=tasks.TODAY, under=label, context="errands")], "waiting": [task("t7", due=tasks.TODAY, area="family", context="waiting")],
            "backlog": [task("t8", deadline=tasks.TODAY, area="personal"), task("t10", context="home", minutes=5)]}
        there = tasks.board(**columns)
        for items in there["columns"].values():
            for t in items:
                t.update(description="", fields={}, topics=[], note=None, project=None, labels=[])
        notes = ts.project_notes()
        there.update(notes={p["label"] or p["name"]: p["status"] in ("active", "warm") for p in notes}, areas={p["label"] or p["name"]: "home" for p in notes})
        self.addCleanup(setattr, ts, "hermes", ts.hermes)
        ts.hermes = lambda *a, **k: json.dumps(there) if a[0] == "what-now.py" else "[]"
        cards = ts.cards()
        for p in cards["projects"]:  # the made-up vault's folder is no area of life
            p["area"] = "home"
        every = {t["id"]: t for name, items in ts.load_cache()["tasks"]["columns"].items() if name != "done" for t in items}
        glance = ts.glance(paged=True)
        glance["lines"] = ts.left_side(glance["projects"], every, cards)
        page = self.phone()
        board = {**tasks.read({}), "notes": there["notes"], "areas": there["areas"], "list": tasks_dashboard.listed(there)}
        OUT.update(mac={"glance": glance, "cards": cards, "board": there, "overview": ts.overview()}, phone={**page, **feed.first_level(page["projects"], page["cards"], board=board)})


if __name__ == "__main__":
    said = io.StringIO()
    if not unittest.TextTestRunner(stream=said).run(Both("test_all")).wasSuccessful():
        raise SystemExit("the made-up record could not be made\n" + said.getvalue())
    print(json.dumps(OUT))
