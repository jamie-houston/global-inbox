"""Queue with times: the counting and the walk, against answers worked out by hand. Made-up records, a made-up clock.
The numbers of the made-up days: a build 40 min, a review 20, the install 15, so a step is 75 min; 9 build steps in 3 days, so 3 a day."""
import datetime
import unittest

from paths import ROOT  # noqa: F401  (puts the repo on the path)

from core import feed, pace, topics

MIN, DAY = 60, 86400
NOW = datetime.datetime(2026, 3, 10, 9, 0).timestamp()
N = {"build": 40, "build_long": 50, "review": 20, "review_long": 30, "builds": 12, "days": 3, "shared": False}
COUNTED = {"all": N, "own": {}, "pace": 3.0}


def row(name, state="planned", place=1, chunks=1, done=0, more=(), live=(), project="garden"):
    steps = [{"kind": "plan", "done": True}] + [{"kind": "build", "done": i < done} for i in range(chunks)] + [{"kind": k, "done": False} for k in more]
    return {"id": name, "project": project, "state": state, "place": place, "steps": steps if chunks or more else [], "live": list(live)}


def days(moment):
    return round((moment - NOW) / DAY, 4)


class Walk(unittest.TestCase):
    def test_one_topic(self):
        self.assertEqual(days(pace.walk([row("a", chunks=2)], COUNTED, NOW)["a"]), round(2 / 3, 4))

    def test_two_side_by_side_share_the_speed(self):
        got = pace.walk([row("a", place=1, chunks=3), row("b", place=2, chunks=1)], COUNTED, NOW)
        # each 1.5 a day: b's one build after 2/3 day; then a's other two at 3 a day
        self.assertEqual(days(got["b"]), round(2 / 3, 4))
        self.assertEqual(days(got["a"]), round(4 / 3, 4))

    def test_the_third_waits_for_a_place(self):
        got = pace.walk([row("c", place=3), row("a", place=1), row("b", place=2)], COUNTED, NOW)
        self.assertEqual([days(got[x]) for x in "abc"], [round(2 / 3, 4), round(2 / 3, 4), 1.0])

    def test_one_that_waits_takes_no_place(self):
        got = pace.walk([row("w", state="blocked", place=0, chunks=5), row("a", chunks=2)], COUNTED, NOW)
        self.assertEqual(days(got["a"]), round(2 / 3, 4))
        self.assertNotIn("w", got)

    def test_no_plan_is_not_walked(self):
        got = pace.walk([row("i", state="idea", place=0, chunks=0), row("a")], COUNTED, NOW)
        self.assertEqual(list(got), ["a"])

    def test_the_step_in_work_ends_after_what_is_left_of_it(self):
        running = row("r", state="works", chunks=2, live=[("impl", NOW - 30 * MIN)])
        # 45 of 75 minutes left, then the second build at 3 a day, nothing beside it
        self.assertEqual(days(pace.walk([running], COUNTED, NOW)["r"]), round(45 / 1440 + 1 / 3, 4))

    def test_a_build_over_the_upper_quarter_still_has_twenty_minutes(self):
        running = row("r", state="works", chunks=1, live=[("impl", NOW - 100 * MIN)])
        self.assertEqual(days(pace.walk([running], COUNTED, NOW)["r"]), round(20 / 1440, 4))

    def test_a_review_counts_the_build_before_it(self):
        running = row("r", state="works", chunks=1, live=[("review", NOW - 10 * MIN)])
        self.assertEqual(days(pace.walk([running], COUNTED, NOW)["r"]), round(25 / 1440, 4))


class Words(unittest.TestCase):
    def times(self, *rows, counted=COUNTED):
        return pace.times(list(rows), counted, NOW)

    def test_left_and_day(self):
        got = self.times(row("a", chunks=2))["a"]
        self.assertEqual(got["left"], "2 builds left · about 2½ hours of work")
        self.assertEqual(datetime.datetime.fromtimestamp(got["at"]), datetime.datetime(2026, 3, 11, 12, 0))  # the day, at noon: no hour to show
        self.assertEqual(got["steps"], [None, "about 1½ hours", "about 1½ hours"])
        self.assertIn("A build is 40 min, its review 20, the install about 15", got["counted"])
        self.assertIn("counted from all projects", got["counted"])  # "garden" has none of its own

    def test_only_the_release(self):
        self.assertEqual(self.times(row("a", chunks=1, done=1, more=["release"]))["a"]["left"], "only the release left · about 15 min of work")

    def test_two_small_ones_left_are_both_named(self):
        self.assertEqual(self.times(row("a", done=1, more=["review", "release", "check"]))["a"]["left"], "only the review and release left · about 30 min of work")

    def test_a_topic_without_a_plan_gets_no_day_from_its_release(self):
        r = {**row("a"), "steps": [{"kind": "plan", "done": False}, {"kind": "release", "done": False}]}
        self.assertEqual(self.times(r)["a"], {"left": "no plan yet, so no time"})
        self.assertEqual(pace.walk([r], COUNTED, NOW), {})

    def test_no_plan(self):
        self.assertEqual(self.times(row("i", state="idea", chunks=0))["i"], {"left": "no plan yet, so no time"})
        only_plan = {**row("p", chunks=1), "steps": [{"kind": "plan", "done": False}]}
        self.assertEqual(self.times(only_plan)["p"], {"left": "no plan yet, so no time"})
        only_plan = {**only_plan, "state": "works", "live": [("plan", NOW - 10 * MIN)]}
        self.assertEqual(self.times(only_plan)["p"]["left"], "being planned, so no time yet")

    def test_yours(self):
        got = self.times(row("n", state="needs", chunks=1))["n"]
        self.assertEqual((got["side"], got.get("at")), ("your answer", None))
        got = self.times(row("c", state="needs", chunks=1, done=1, more=["check"]))["c"]
        self.assertEqual((got["left"], got["side"]), ("built; you check it", "you check"))

    def test_waiting_has_nothing_made_up(self):
        self.assertNotIn("w", self.times(row("w", state="blocked", chunks=2)))

    def test_done_has_nothing(self):
        self.assertNotIn("d", self.times(row("d", state="done", chunks=1, done=1)))

    def test_in_work(self):
        got = self.times(row("r", state="works", chunks=1, live=[("impl", NOW - 25 * MIN)]))["r"]
        self.assertEqual(got["now"], {"role": "build", "since": NOW - 25 * MIN, "usual": 40, "long": 50})

    def test_too_few_builds(self):
        got = self.times(row("a", chunks=2), row("n", state="needs"), counted={"all": None, "own": {}, "pace": 3.0})
        self.assertEqual(got["a"], {"why": "No times: fewer than 10 builds were counted."})
        self.assertEqual(got["n"]["side"], "your answer")

    def test_no_pace(self):
        got = self.times(row("a"), counted={**COUNTED, "pace": 0})
        self.assertEqual(got["a"], {"why": "No times: no built step was ticked in the last 3 days."})

    def test_a_project_with_its_own(self):
        own = {**N, "build": 100, "days": 14}
        got = self.times(row("a"), row("b", project="shed"), counted={"all": N, "own": {"garden": own}, "pace": 3.0})
        self.assertIn("A build is 100 min", got["a"]["counted"])
        self.assertIn("counted from the last 14 days", got["a"]["counted"])
        self.assertIn("counted from all projects", got["b"]["counted"])


class Counting(unittest.TestCase):
    def made_up(self, builds=10, project="garden", ago=1):
        sessions, log = [], []
        for i in range(builds):
            sid, start = f"{project}{ago}-{i}", NOW - ago * DAY
            sessions.append({"sid": sid, "role": "impl", "project": project, "started": start, "step": f"s-{sid}"})
            log += [{"kind": "report", "by": sid, "at": start + (31 + i) * MIN}, {"kind": "report", "by": sid, "at": start + 500 * MIN}]  # the first one counts
        return sessions, log

    def test_median_upper_quarter_and_pace(self):
        sessions, log = self.made_up()
        topics = [{"steps": [{"id": s["step"], "done": NOW - 3600} for s in sessions[:9]]
                   + [{"id": "by-nobody", "done": NOW - 3600}, {"id": sessions[9]["step"], "done": NOW - 4 * DAY}]}]
        got = pace.counted(topics, sessions, log, NOW)
        # 31..40 minutes: the median is 35.5, the upper quarter the one at place int(10 * .75) = 7
        self.assertEqual((got["all"]["build"], got["all"]["build_long"], got["all"]["builds"]), (36, 38, 10))
        self.assertEqual(got["pace"], 3.0)
        self.assertEqual(got["own"]["garden"]["builds"], 10)

    def test_nine_builds_are_too_few(self):
        sessions, log = self.made_up(9)
        self.assertIsNone(pace.counted([], sessions, log, NOW)["all"])

    def test_own_from_14_days_all_from_3(self):
        sessions, log = self.made_up(10, ago=10)
        got = pace.counted([], sessions, log, NOW)
        self.assertIsNone(got["all"])
        self.assertEqual(got["own"]["garden"]["days"], 14)

    def test_a_helper_is_not_a_build(self):
        sessions, log = self.made_up()
        sessions[0]["helper"] = True
        self.assertIsNone(pace.counted([], sessions, log, NOW)["all"])


class Glance(unittest.TestCase):
    """From lines as the record has them, to what the phone gets."""
    def sent(self, cover=lambda e, text: text, live=(), **topic):
        t = {"ev": "topic", "at": NOW - 5 * DAY}
        steps = [{"id": "s0", "words": "Plan"}, {"id": "s1", "n": 1, "words": "Hang it"}, {"id": "s2", "n": 2, "words": "Paint it"}]
        lines = [{**t, "topic": "t1", "do": "new", "name": "door", "title": "The door", "project": "garden", **topic},
                 {**t, "topic": "t1", "do": "steps", "note": None, "steps": steps[:1]}, {**t, "topic": "t1", "do": "steps", "note": "door", "steps": steps[1:]},
                 {**t, "topic": "t1", "do": "step", "step": "s0", "is": "done"}]
        built = [{"ev": "session", "sid": f"b{i}", "at": NOW - DAY, "started": NOW - DAY, "state": "ended", "role": "impl", "step": "s9", "project": "garden"} for i in range(12)]
        lines += [{**t, "topic": "t9", "do": "new", "name": "gate", "title": "The gate", "project": "garden"}, {**t, "topic": "t9", "do": "steps", "note": "gate", "steps": [{"id": "s9", "n": 1, "words": "Oil it"}]},
                  {**t, "topic": "t9", "at": NOW - 3600, "do": "step", "step": "s9", "is": "done"}]
        said = [{"ev": "said", "id": f"m{i}", "kind": "report", "by": f"b{i}", "at": NOW - DAY + 40 * MIN, "text": "done"} for i in range(12)]
        on = [{"ev": "session", "sid": sid, "at": NOW - 60, "started": NOW - ago * MIN, "joined": NOW - ago * MIN, "state": "works", "topic": "t1", "step": "s1", "project": "garden", "role": role, **more}
              for sid, role, ago, more in live]
        seen = topics.glance(NOW, lines, built + on, {}, said, cover=cover, paged=True)
        return topics.views(seen)["t1"]

    def test_two_sessions_on_one_step_say_the_newest(self):
        got = self.sent(live=[("a", "impl", 90, {}), ("b", "review", 10, {})])
        self.assertEqual((got["time"]["now"]["role"], got["time"]["now"]["since"]), ("review", NOW - 10 * MIN))
        self.assertTrue(got["steps"][1]["work"])

    def test_a_private_session_on_an_ordinary_topic_says_no_role_and_no_time(self):
        cover = lambda e, text: "hidden" if e.get("private") else text
        got = self.sent(cover, [("a", "impl", 25, {"private": True})])
        self.assertIn("left", got["time"])
        self.assertNotIn("now", got["time"])
        self.assertIsNone(got["time"]["walk"])  # and the screen is told that it can't know the days

    def test_a_topic_that_is_private_sends_no_word_number_or_moment(self):
        self.assertIn("at", self.sent()["time"])
        got = self.sent(private=True, live=[("a", "impl", 25, {})])
        self.assertEqual(set(got), {"kind", "private", "state", "list", "place"})
        self.assertIn(got["list"], topics.LISTED.values())  # the group it stands in, as `state` one of a few fixed words


class Phone(unittest.TestCase):
    def test_a_private_topic_takes_its_time_and_says_nothing_of_it(self):
        secret = row("SECRET", place=1, chunks=3, project="hidden")
        public = row("b", place=2)
        third = row("c", place=3)
        self.assertGreater(pace.walk([secret, public, third], COUNTED, NOW)["c"], pace.walk([public, third], COUNTED, NOW)["c"])
        shown = {"id": "p", "private": True, "state": "planned", "place": 1, "title": "SECRET", "time": {"left": "SECRET"},
                 "steps": [{"n": 1, "name": "SECRET", "done": False, "work": "SECRET"}]}
        sent = topics.views({"projects": [{"project": "hidden", "queue": False, "topics": [shown], "cards": [], "sessions": []}], "open": []})
        self.assertNotIn("SECRET", repr(sent))
        older = {"kind": "topic", "private": True, "state": "planned", "place": 1, "made": 1, "time": {"left": "SECRET"}, "cards": []}  # a Mac that sent it all the same
        shown = feed.projects([{"ev": "view", "of": "t1", "what": older}], {}, set(), 0)
        self.assertNotIn("SECRET", repr(shown))
        self.assertIn("A private topic", repr(shown))


class ForTheScreen(unittest.TestCase):
    """What the screens walk again when something is moved."""

    def test_the_rows_give_the_same_moments(self):
        rows = [row("r", state="works", chunks=2), row("b", place=2, chunks=1), row("a", place=1, chunks=3), row("i", state="idea", chunks=0)]
        got = pace.moving(rows, COUNTED, NOW)
        self.assertEqual([x[0] for x in got["rows"]], ["r", "a", "b"])  # those in progress first, then as they are placed
        said = pace.times(rows, COUNTED, NOW)
        self.assertEqual(said["a"]["walk"], [0, 3.0, 3.0, 2])
        self.assertEqual(said["r"]["walk"][0], -75 * MIN)  # nothing says since when: from now on, and the same at the next reading
        live = [row("r", state="works", live=[("impl", NOW - 10 * MIN)])]
        self.assertEqual(pace.times(live, COUNTED, NOW)["r"]["walk"], pace.times(live, COUNTED, NOW + 500)["r"]["walk"])
        self.assertEqual(pace.run(got["rows"], got["pace"], got["side"], NOW), pace.walk(rows, COUNTED, NOW))

    def test_the_planned_keep_the_numbers_that_moving_gives_them(self):
        one = lambda name, state, place: {"title": name, "state": state, "list": "planned", "place": place}
        got = topics.arrange([{"project": "p", "cards": [], "sessions": [], "topics": [one("no plan", "idea", 1), one("b", "planned", 3), one("a", "planned", 2)]}])
        self.assertEqual([t["title"] for t in got[0]["topics"]], ["a", "b", "no plan"])

    def test_no_speed_no_rows(self):
        self.assertIsNone(pace.moving([row("a")], {**COUNTED, "pace": 0}, NOW))


if __name__ == "__main__":
    unittest.main()
