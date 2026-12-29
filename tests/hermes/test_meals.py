"""The Sunday card of dinners (chefplanner plan 01). Made-up dinners, log and calendar.

    python3 -m unittest test_meals      (from this folder)
"""
import datetime as dt
import pathlib
import tempfile
import unittest
from zoneinfo import ZoneInfo

from test_asks import load

ZONE = ZoneInfo("America/Matamoros")
SUNDAY = dt.date(2027, 1, 10)
BEFORE = SUNDAY - dt.timedelta(days=7)

DINNERS = """# Dinners

| Dinner | Effort | Main | Method | Usual side | Other sides | Favorite | Recipe | Notes |
|---|---|---|---|---|---|---|---|---|
| Tacos | quick | beef | stovetop |  |  | yes |  |  |
| Hamburgers | quick | beef | grill | fries |  | yes |  |  |
| Spaghetti | medium | pasta | stovetop | green beans |  | yes | [[long-spaghetti]] |  |
| Homemade chicken skewers | medium | chicken | oven | fries | potato salad | yes |  |  |
| One pot chicken | medium | chicken | oven | pea couscous | bread, rice | no | [[one-pot-chicken]] |  |
| Lasagna | involved | pasta | oven |  | salad | no |  |  |
| Mushroom penne | quick | pasta | stovetop |  |  | no |  |  |
| Pork buns | quick | pork | stovetop |  |  | no |  |  |
| Chicken and dumplings | medium | chicken | stovetop |  |  | no |  |  |
| Ham | quick | pork | stovetop |  |  | no |  |  |
"""
HEAD = "# Dinner Log\n\n| Date | Day | Meal | Effort | Notes |\n|---|---|---|---|---|\n"
# a log may have doubled pipes, and no newline at the end
LOG = HEAD + """|| 2026-12-01 | Tue | Pork buns & hams | quick | Easy |
| 2026-12-02 | Wed | Corner shop taco dinner | quick | |
| 2026-12-03 | Thu | Burgers and fries | quick | |
| 2026-12-04 | Fri | Tacos | quick | |
| 2026-12-08 | Tue | Hamburgers & fries | quick | |
| 2026-12-09 | Wed | Homemade chicken skewers & fries | medium | |
| 2026-12-10 | Thu | Homemade chicken skewers & potato salad | medium | |
| 2026-12-11 | Fri | Spaghetti & green beans | medium | |
| 2026-12-12 | Sat | Frozen mushroom penne | quick | |
| 2026-12-13 | Sun | Frozen mushroom penne | quick | |
| 2026-12-14 | Mon | Pork bun & ham | quick | |
| 2026-12-15 | Tue | Spaghetti | medium | |
| 2026-12-16 | Wed | Ham | quick | |
| 2026-12-17 | Thu | Ham | quick | |"""


class Calendar:
    def __init__(self):
        self.events, self.down = [], False

    def fetch(self, svc, start, end):
        if self.down:
            raise OSError("away")
        return self.events

    def service(self):
        return None

    def declined(self, e):
        return any(a.get("self") and a.get("responseStatus") == "declined" for a in e.get("attendees", []))


class Meals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = pathlib.Path(tmp.name)
        self.meals, self.asks = load("meals"), load("hermes-asks")
        self.meals.MEALS = str(self.folder)
        self.asks.STATE = str(self.folder / "asks.json")
        self.calendar = Calendar()
        self.meals.enrich = lambda: self.calendar
        self.meals.asks = lambda: self.asks
        self.meals.zone = lambda: ZONE
        self.asks.meals = lambda: self.meals
        self.write("dinners.md", DINNERS)
        self.write("log.md", LOG)

    def write(self, name, words):
        (self.folder / name).write_text(words)

    def read(self, name):
        path = self.folder / name
        return path.read_text() if path.exists() else ""

    def busy(self, date, start="16:00", end="18:00", **more):
        self.calendar.events.append({"summary": "Secret recital", "start": {"dateTime": f"{date}T{start}:00-06:00"},
                                     "end": {"dateTime": f"{date}T{end}:00-06:00"}, **more})

    def propose(self, today=BEFORE, **more):
        return self.meals.propose(today, **more)

    def week(self, today=BEFORE):
        """{date: (dinner, side)} of the seven new days."""
        return {d: (r["dinner"], r["side"]) for d, r in self.meals.read_week().items() if d > today}

    def cards(self):
        return self.asks.open_list()

    def card(self):
        card, = self.cards()
        return card

    def answer(self, words, card=None):
        return self.asks.answer((card or self.card())["id"], words)

    def fixed_week(self, today=SUNDAY):
        """A week that is known: the one before `today`'s card, and the new one, proposed by hand."""
        names = ["Tacos", "One pot chicken", "Open", "Hamburgers", "Open", "Lasagna", "Spaghetti"]
        rows = [(today - dt.timedelta(days=6 - n), name) for n, name in enumerate(names)]
        self.meals.write_week({d: self.meals.row(n) for d, n in rows})
        self.propose(today)
        week = self.meals.read_week()
        for n, name in enumerate(names):
            d = today + dt.timedelta(days=n + 1)
            week[d] = self.meals.row(name)
        self.meals.write_week(week)

    def latest(self, date):
        return self.meals.eaten().get(date)


class Picking(Meals):
    def names(self, today=BEFORE):
        return [name for name, _ in (self.week(today)[d] for d in sorted(self.week(today)))]

    def test_five_dinners_and_two_open_nights_with_their_usual_side(self):
        self.propose()
        names = self.names()
        self.assertEqual((len(names), names.count("Open")), (7, 2))
        sides = dict(self.week().values())
        for name, side in sides.items():
            if name != "Open":
                self.assertEqual(side, self.meals.dinners()[name]["usual"])

    def test_a_busy_evening_gets_a_quick_dinner(self):
        monday, friday = BEFORE + dt.timedelta(days=1), BEFORE + dt.timedelta(days=5)
        self.busy(monday), self.busy(friday, "18:30", "19:30")
        self.propose()
        for d in (monday, friday):
            self.assertEqual(self.meals.dinners()[self.week()[d][0]]["effort"], "quick", d)

    def test_what_counts_as_busy(self):
        day = BEFORE + dt.timedelta(days=1)
        for start, end, more, till in (("16:00", "18:00", {}, "6"), ("17:00", "18:30", {}, "6:30"), ("12:00", "17:00", {}, None),
                                       ("19:00", "20:00", {}, None), ("16:00", "18:00", {"transparency": "transparent"}, None),
                                       ("16:00", "18:00", {"attendees": [{"self": True, "responseStatus": "declined"}]}, None)):
            self.calendar.events = []
            self.busy(day, start, end, **more)
            self.assertEqual(self.meals.busy([day])[0].get(day), till, (start, end, more))
        self.calendar.events = [{"summary": "Trip", "start": {"date": str(day)}, "end": {"date": str(day)}}]
        self.assertEqual(self.meals.busy([day])[0], {})

    def test_nothing_twice_within_two_weeks_except_favorites(self):
        self.write("log.md", HEAD + "| 2026-12-30 | Wed | Lasagna | medium | |\n| 2026-12-29 | Tue | One pot chicken | medium | |\n")
        self.propose()
        names = self.names()
        self.assertFalse({"Lasagna", "One pot chicken"} & set(names[:4]), names)
        picked = [n for n in names if n != "Open"]
        self.assertEqual(len(picked), len(set(picked)))

    def test_never_the_same_main_ingredient_two_nights_running(self):
        for today in (BEFORE, SUNDAY, SUNDAY + dt.timedelta(days=7)):
            self.propose(today)
            known, week = self.meals.dinners(), self.meals.read_week()
            for d, r in week.items():
                before = week.get(d - dt.timedelta(days=1))
                if before and r["dinner"] in known and before["dinner"] in known:
                    self.assertNotEqual(known[r["dinner"]]["main"], known[before["dinner"]]["main"], (d, week))

    def test_one_rare_dinner_on_a_quiet_night(self):
        for d in range(1, 5):
            self.busy(BEFORE + dt.timedelta(days=d))
        self.propose()
        count = self.meals.made_counts()
        rare = [(d, n) for d, (n, _) in self.week().items() if n != "Open" and count.get(n, 0) <= 1]
        self.assertEqual(len(rare), 1, rare)
        self.assertGreater(rare[0][0], BEFORE + dt.timedelta(days=4))

    def test_a_rare_dinner_is_marked_on_the_card(self):
        self.propose()
        count = self.meals.made_counts()
        for d, r in self.meals.read_week().items():
            self.assertEqual("rarely made" in r["note"], r["dinner"] != "Open" and count[r["dinner"]] <= 1, r)
        self.assertIn("(rarely made)", self.card()["text"])

    def test_the_two_weeks_give_way_first_and_the_card_says_so(self):
        only = [line for line in DINNERS.splitlines() if not line.startswith("|") or any(
            f"| {n} |" in line for n in ("Dinner", "Lasagna", "One pot chicken", "Pork buns", "Mushroom penne", "Ham"))]
        self.write("dinners.md", "\n".join(only) + "\n")
        self.write("log.md", HEAD + "".join(f"| 2026-12-{30 - n} | x | {name} | quick | |\n" for n, name in
                                            enumerate(("Lasagna", "One pot chicken", "Pork buns", "Mushroom penne", "Ham"))))
        self.propose()
        self.assertEqual(self.names().count("Open"), 2)
        self.assertIn("within two weeks", self.card()["text"])

    def test_too_few_dinners_give_a_card_that_says_so(self):
        self.write("dinners.md", "\n".join(DINNERS.splitlines()[:6]) + "\n")  # tacos and hamburgers, both beef
        self.propose()
        self.assertEqual(sorted(n for n in self.names() if n != "Open"), ["Hamburgers", "Tacos"])
        self.assertIn("Only 2 dinners could be planned", self.card()["text"])

    def test_no_list_of_dinners_gives_a_card_that_says_so(self):
        (self.folder / "dinners.md").unlink()
        self.propose()
        self.assertIn("Only 0 dinners could be planned", self.card()["text"])


class TheCard(Meals):
    def test_it_shows_last_week_and_this_one_and_no_event_name(self):
        self.busy(SUNDAY + dt.timedelta(days=1))
        self.fixed_week()
        text = self.card()["text"]
        self.assertTrue(text.startswith("**Dinners this week?**\n"), text)
        self.assertIn("Last week, as planned: Mon tacos, Tue one pot chicken, Thu hamburgers, Sat lasagna. Open: Wed, Fri.", text)
        self.assertIn("you're out till 6", text)
        self.assertNotIn("recital", text.lower() + self.read("week.md").lower() + self.read("log.md").lower())
        self.assertEqual((self.card()["kind"], self.card()["choices"]), ("dinners", ["Looks good"]))

    def test_a_calendar_that_cannot_be_read_is_said(self):
        self.calendar.down = True
        self.propose()
        self.assertIn("couldn't read the calendar", self.card()["text"])

    def test_a_dry_run_writes_and_files_nothing(self):
        said = self.propose(dry_run=True)
        self.assertIn("Dinners this week?", said)
        self.assertEqual((self.read("week.md"), self.read("log.md"), self.cards()), ("", LOG, []))

    def test_run_twice_one_card(self):
        self.propose()
        week = self.read("week.md")
        self.propose()
        self.assertEqual((self.read("week.md"), len(self.cards())), (week, 1))

    def test_the_next_sundays_card_settles_the_one_before_and_logs_the_week_as_planned(self):
        self.propose()
        first, planned = self.card(), self.week()
        self.propose(SUNDAY)
        self.assertNotEqual(self.card()["id"], first["id"])
        self.assertIn("isn't asked any more", self.asks.answer(first["id"], "Looks good")["words"])
        for d, (name, _) in planned.items():
            if d < SUNDAY and name != "Open":
                self.assertEqual((self.latest(d)[0], "planned" in self.latest(d)[1]), (name, True), d)
        self.assertIsNone(self.latest(SUNDAY), "tonight's isn't eaten yet")
        self.assertEqual(self.meals.read_week()[SUNDAY]["dinner"], planned[SUNDAY][0], "it stays for tonight")
        self.assertTrue(self.read("log.md").startswith(LOG + "\n"), "rows are appended, never rewritten")

    def test_it_does_not_count_toward_the_five(self):
        with self.asks.asks() as found:
            for n in range(6):
                found[f"a{n}"] = {"id": f"a{n}", "kind": "rule", "action": "keep", "addr": f"{n}@shop.example", "words": "x", "title": "x", "count": 1,
                                  "added": f"2027-01-0{n + 1}", "status": "open", "shown": False}
        self.propose()
        kinds = [c["kind"] for c in self.cards()]
        self.assertEqual((kinds.count("rule"), kinds.count("dinners")), (5, 1))


class TheWayBack(Meals):
    def test_the_card_is_made_on_sundays_only_so_the_running_week_is_never_replaced(self):
        with self.assertRaises(SystemExit):
            self.propose(BEFORE + dt.timedelta(days=2))
        self.assertIn("Dinners this week?", self.propose(BEFORE + dt.timedelta(days=2), dry_run=True))
        self.assertEqual((self.read("week.md"), self.cards()), ("", []))

    def test_run_now_after_this_weeks_card_changes_nothing_and_does_not_fail(self):
        files = lambda: (self.read("week.md"), self.read("log.md"), self.read("asks.json"))
        self.propose()
        for answered in (False, True):
            if answered:
                self.answer("Tue tacos")
            was = files()
            for today in (BEFORE, BEFORE + dt.timedelta(days=2), BEFORE + dt.timedelta(days=6)):
                self.assertIn("is there already", self.propose(today))
            self.assertEqual(files(), was)

    def test_stop_takes_the_card_away_and_logs_nothing_more(self):
        self.propose()
        log = self.read("log.md")
        self.meals.stop()
        self.assertEqual((self.cards(), self.read("log.md")), ([], log))


class Answers(Meals):
    def setUp(self):
        super().setUp()
        self.fixed_week()
        self.mon, self.tue = (SUNDAY + dt.timedelta(days=n) for n in (1, 2))
        self.last_wed = SUNDAY - dt.timedelta(days=4)

    def test_looks_good_confirms_last_week_and_changes_nothing_else(self):
        week = self.read("week.md")
        self.assertTrue(self.answer("Looks good")["ok"])
        self.assertEqual(self.read("week.md"), week)
        self.assertEqual(self.latest(SUNDAY - dt.timedelta(days=6)), ("Tacos", "confirmed"))
        self.assertEqual(self.cards(), [])

    def test_a_dinner_for_a_day(self):
        self.assertTrue(self.answer("Tue tacos")["ok"])
        self.assertEqual(self.week(SUNDAY)[self.tue], ("Tacos", ""))

    def test_a_side_changes_only_the_side(self):
        self.answer("tue rice")
        self.assertEqual(self.week(SUNDAY)[self.tue], ("One pot chicken", "rice"))

    def test_more_than_one_change_and_part_of_a_name(self):
        said = self.answer("Mon skewers with potato salad, Tuesday burgers\nThu open")
        self.assertTrue(said["ok"], said)
        week = self.week(SUNDAY)
        self.assertEqual((week[self.mon], week[self.tue], week[SUNDAY + dt.timedelta(days=4)]),
                         (("Homemade chicken skewers", "potato salad"), ("Hamburgers", "fries"), ("Open", "")))

    def test_last_week_takes_what_was_eaten(self):
        week = self.read("week.md")
        self.answer("last Wed pizza")
        self.assertEqual(self.latest(self.last_wed), ("Pizza", "confirmed"))
        self.assertEqual(self.read("week.md"), week)

    def test_nonsense_changes_nothing_and_brings_the_card_back_saying_which_words(self):
        first, week, log = self.card(), self.read("week.md"), self.read("log.md")
        said = self.answer("Tue tacos, Wed flibbertigibbet", first)
        self.assertFalse(said["ok"])
        self.assertIn("Wed flibbertigibbet", said["words"])
        self.assertEqual((self.read("week.md"), self.read("log.md")), (week, log))
        again = self.card()
        self.assertNotEqual(again["id"], first["id"])
        self.assertIn("Wed flibbertigibbet", again["text"])
        self.assertTrue(self.answer("Tue tacos", again)["ok"])

    def test_words_without_a_day_or_a_dinner_that_could_be_two(self):
        for words in ("more cheese please", "Tue chicken", "Tue", "last pizza"):
            said = self.answer(words)
            self.assertFalse(said["ok"], words)

    def test_two_nights_of_last_week_are_never_logged_as_one_dinner(self):
        self.assertTrue(self.answer("last Wed pizza and last Thu ribs")["ok"])
        self.assertEqual((self.latest(self.last_wed)[0], self.latest(self.last_wed + dt.timedelta(days=1))[0]), ("Pizza", "Ribs"))

    def test_a_second_day_without_a_comma_brings_the_card_back(self):
        log = self.read("log.md")
        for words in ("last Wed pizza last Thu ribs", "last Tue ribs Wed pizza"):
            self.assertFalse(self.answer(words)["ok"], words)
        self.assertEqual(self.read("log.md"), log)

    def test_looks_good_beside_a_change_and_a_day_with_a_dot(self):
        said = self.answer("Looks good, Tue. tacos")
        self.assertTrue(said["ok"], said)
        self.assertEqual(self.week(SUNDAY)[self.tue], ("Tacos", ""))
        self.assertIn("The rest of last week is logged as eaten", said["words"])

    def test_it_says_nothing_of_a_last_week_that_is_not_on_the_card(self):
        with self.asks.asks() as found:
            for a in found.values():
                a["last"] = []
        self.assertEqual(self.answer("Looks good")["words"], "Good. The week stands.")

    def test_a_week_with_a_broken_or_missing_night_is_not_written_over(self):
        for old, new in ((f"| {self.mon} ", "| 2027-01-33 "), (f"| {self.mon} ", f"{self.mon} "), (self.read("week.md"), "")):
            whole = self.read("week.md")
            self.write("week.md", whole.replace(old, new))
            broken = self.read("week.md")
            said = self.answer("Tue tacos")
            self.assertFalse(said["ok"])
            self.assertIn("Mon", said["words"])
            self.assertEqual(self.read("week.md"), broken)
            self.write("week.md", whole)

    def test_lines_the_user_wrote_in_the_week_stay(self):
        self.write("week.md", self.read("week.md").replace("| Date | Day |", "| Date       | Day |").replace("|---|---|", "| ---------- | --- |")
                   + "\nBuy buns\n| 2027-01-33 | Wed | Ribs |  |  |\n")
        self.answer("Tue tacos")
        self.propose(SUNDAY + dt.timedelta(days=7))
        week = self.read("week.md")
        self.assertEqual([week.count(w) for w in ("Buy buns", "| 2027-01-33 | Wed | Ribs |", "| Date", "---")], [1, 1, 1, 5])

    def test_an_answer_while_the_next_card_is_made_stays_confirmed(self):
        card, fetch = self.card(), self.calendar.fetch
        self.calendar.fetch = lambda *a: (self.answer("last Wed pizza", card), self.meals.append(self.mon, "Ribs", "confirmed"), fetch(*a))[-1]
        self.propose(SUNDAY + dt.timedelta(days=7))
        self.assertEqual(self.latest(self.mon), ("Ribs", "confirmed"))

    def test_the_same_answer_twice_counts_once(self):
        card = self.card()
        first = self.answer("Tue tacos, last Wed pizza", card)
        week, log = self.read("week.md"), self.read("log.md")
        self.assertEqual(self.asks.answer(card["id"], "Tue tacos, last Wed pizza"), first)
        self.assertEqual((self.read("week.md"), self.read("log.md")), (week, log))

    def test_a_write_that_fails_brings_the_card_back_and_a_second_try_adds_each_row_once(self):
        write, self.meals.write_week = self.meals.write_week, lambda week: (_ for _ in ()).throw(OSError("full"))
        said = self.answer("Tue tacos")
        self.assertEqual((said["ok"], "OSError" in said["words"]), (False, True))
        self.meals.write_week = write
        self.assertTrue(self.answer("Tue tacos")["ok"])
        self.assertEqual(self.read("log.md").count("confirmed"), 4)

    def test_undo_puts_the_week_back_and_the_log_says_planned_again(self):
        week = self.read("week.md")
        self.answer("Tue tacos, last Wed pizza, last Mon hamburgers")
        self.assertIn("undone", self.asks.undo("Dinners"))
        self.assertEqual(self.read("week.md"), week)
        self.assertEqual(self.latest(SUNDAY - dt.timedelta(days=6)), ("Tacos", "planned"))
        self.assertIsNone(self.latest(self.last_wed))
        self.assertEqual(self.asks.undo("Dinners"), "nothing to undo for that")

    def test_undo_leaves_a_week_that_was_changed_since(self):
        self.answer("Tue tacos")
        self.meals.swap("Tue", "lasagna", SUNDAY)
        self.assertIn("changed since", self.asks.undo("Dinners"))
        self.assertEqual(self.week(SUNDAY)[self.tue][0], "Lasagna")


class Commands(Meals):
    def test_tonight(self):
        self.meals.write_week({SUNDAY: self.meals.row("One pot chicken", "rice"), BEFORE: self.meals.row("Open")})
        self.assertEqual(self.meals.tonight(SUNDAY), "One pot chicken with rice")
        self.assertEqual(self.meals.tonight(BEFORE), "Open")
        self.assertEqual(self.meals.tonight(SUNDAY + dt.timedelta(days=1)), "")

    def test_swap_takes_the_same_words_as_the_card(self):
        self.propose()
        said = self.meals.swap("Mon", "lasagna with salad", BEFORE)
        self.assertEqual(self.week()[BEFORE + dt.timedelta(days=1)], ("Lasagna", "salad"))
        self.assertEqual(said, "Mon: lasagna with salad")
        with self.assertRaises(SystemExit):
            self.meals.swap("Mon", "flibbertigibbet", BEFORE)

    def test_log_appends_one_row_once(self):
        for _ in range(2):
            self.meals.log_dinner("chicken and dumplings", SUNDAY, "backfilled")
        self.assertEqual(self.read("log.md"), LOG + "\n| 2027-01-10 | Sun | Chicken and dumplings | medium | backfilled |\n")


if __name__ == "__main__":
    unittest.main()
