"""The cost lines of the weekly check-in's facts."""
import json, os, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import made_up_private  # noqa: E402,F401
import costsection as cs  # noqa: E402


def week(end, total, sprint=False, first=40_000, parts=None, over=0):
    return {"week_end": end, "total": total, "sessions": 5, "calls": 100, "sprint": sprint, "pro_week": 230.0, "busiest_5h": 12.5,
            "over_200k": ["x"] * over, "rewrites": 2, "rewrite_tokens": 80_000,
            "by_kind": {"impl": {"sessions": 3, "first_median": first, "parts": parts or {"memory": 12_000}}}}


class Section(unittest.TestCase):
    def test_nothing_before_the_baseline_week(self):
        self.assertEqual(cs.section([], "2026-12-27"), [])
        self.assertEqual(cs.section([week("2026-12-13", 90.0)], "2026-12-27"), [])
        self.assertEqual(cs.section([week("2027-01-03", 1)], "2026-12-27"), [])

    def test_no_earlier_week_is_compared(self):
        text = "\n".join(cs.section([week("2026-12-13", 90.0, first=20_000), week("2026-12-20", 570.0, sprint=True, first=30_000)], "2026-12-20"))
        self.assertNotIn("last week 20,000", text)
        self.assertNotIn("last normal week", text)
        self.assertIn("compared from the week of 2026-12-14 only", text)
        self.assertIn("unusual week", text)

    def test_a_setup_trim_states_money_per_session_times_sessions_a_day(self):
        r = week("2026-12-20", 100.0, parts={"CLAUDE.md mynotes": 4_000, "skill list": 1_000, "system prompt + tool schemas (not itemised)": 30_000})
        r["by_kind"]["impl"].update(sessions=7, calls=70)  # 10 calls a session, 1 session a day
        text = "\n".join(cs.section([r], "2026-12-20"))
        self.assertIn("impl: CLAUDE.md mynotes, 4,000 tokens at every start. Saving $0.02 per session x 1.0 sessions a day = $0.02 a day", text)
        self.assertNotIn("skill list, 1,000", text)  # small and cheap: skipped
        self.assertNotIn("system prompt", text)  # not trimmable

    def test_a_small_part_is_skipped_unless_it_saves_real_money(self):
        r = week("2026-12-20", 100.0, parts={"memory": 500})
        self.assertIn("nothing big enough to trim", "\n".join(cs.section([r], "2026-12-20")))
        r["by_kind"]["impl"].update(sessions=70, calls=70_000)  # 10 sessions a day, 1,000 calls each: $0.25 a session
        self.assertIn("impl: memory, 500 tokens", "\n".join(cs.section([r], "2026-12-20")))

    def test_habits_name_model_choice_long_sessions_and_idle_rewrites(self):
        r = week("2026-12-20", 100.0, over=3)
        r["sessions"] = 14
        r["by_model"] = {"claude-opus-5-5": 70.0, "claude-sonnet-5-5": 30.0}
        text = "\n".join(cs.section([r], "2026-12-20"))
        self.assertIn("Opus took $70.00", text)
        self.assertIn("$2.00 per session x 2.0 sessions a day = $4.00 a day", text)
        self.assertIn("3 of 14 sessions grew past 200k", text)
        self.assertIn("cache was re-written 2 times", text)

    def test_growth_and_a_rise_in_the_lane_start_are_named(self):
        old = week("2026-12-20", 90.0, first=28_000, parts={"memory": 100, "skill list": 1_000})
        new = week("2026-12-27", 95.0, first=32_000, parts={"memory": 100, "skill list": 2_500, "tools: new": 900})
        text = "\n".join(cs.section([old, new], "2026-12-27"))
        self.assertIn("impl: skill list 1,000 -> 2,500 tok", text)
        self.assertIn("impl: tools: new 0 -> 900 tok", text)
        self.assertIn("it rose more than 10%", text)

    def test_the_rules_line_limits_proposals(self):
        text = "\n".join(cs.section([week("2026-12-20", 1.0)], "2026-12-20"))
        self.assertIn("ONE proposal", text)
        self.assertIn("money per session x sessions a day", text)

    def test_rows_skips_a_missing_or_broken_file(self):
        self.assertEqual(cs.rows("/nonexistent/trend.jsonl"), [])
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write("not json\n")
        self.addCleanup(os.remove, f.name)
        self.assertEqual(cs.rows(f.name), [])


if __name__ == "__main__":
    unittest.main()
