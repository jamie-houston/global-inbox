"""What filing a plan asks of its note, and what it does to the session that files it, on the made-up vault of test_steps."""
import unittest

from test_steps import A, Base, ts

class OnPlan(Base):
    def test_the_session_that_files_a_plan_is_on_step_plan(self):
        self.begins(A, kind="deploy")
        self.assertIsNone(ts.session_lines()[A].get("step"))
        self.files(A)
        plan = ts.topics_kept()[0]["search"]["plans"][None][0]["id"]
        self.assertEqual(ts.session_lines()[A].get("step"), plan)


if __name__ == "__main__":
    unittest.main()
