"""route --lane prints only what a lane acts on."""
import os
import re
import subprocess
import sys
import tempfile
import unittest

from paths import made_up_settings, ROOT

ROUTE = f"{ROOT}/skills/project/bin/route"
INDEX = """# alpha

> **Phase:** one
> **Next:** two

## What is unusual about this project

Rule: no deploy lane.

## Lanes in flight

| Lane | Story | Step | Started |
|---|---|---|---|

## Stories

| # | Story | Status |
|---|---|---|
| 1 | [[01-a-thing]] | `in-progress` 2026-12-01 — half built |
| 2 | [[02-other]] | `needs-planning` — a draft is wanted |
| 3 | [[03-ready]] | `verified` 2026-12-02 — built |
| 4 | [[04-old]] | `done` |

## Open work not yet storied

| Item | Stays until |
|---|---|
"""
INBOX = """## FOR JORDY
### [open-one]
Needs a pick.
**Kind:** choose

### [settled-one]
Was asked.
**Answer:** yes

## FROM JORDY
"""


def without_take_in(out):
    """Without an earlier story's "Not taken in yet", which these stories now get."""
    return re.sub(r"\n## Not taken in yet\n[^\n]*\n", "", out)


class Route(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        made_up_settings(self.home)
        folder = f"{self.home}/Documents/mynotes/areas/work/making/side-efforts/alpha"
        os.makedirs(f"{folder}/stories")
        for path, text in ((f"{folder}/stories/README.md", INDEX), (f"{folder}/alpha inbox.md", INBOX)):
            with open(path, "w") as f:
                f.write(text)

    def route(self, *args):
        r = subprocess.run([sys.executable, "-I", ROUTE, "alpha", *args], capture_output=True, text=True,
                           env={"HOME": self.home, "PATH": "/usr/bin:/bin"})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_without_a_lane_everything_is_shown(self):
        out = self.route()
        self.assertIn("[[01-a-thing]]", out)
        self.assertIn("[[02-other]]", out)
        self.assertIn("settled-one", out)

    def test_impl_sees_its_stories_in_full_the_others_as_numbers(self):
        out = self.route("--lane", "impl")
        self.assertIn("[[01-a-thing]]", out)
        self.assertIn("[[03-ready]]", out)
        self.assertNotIn("[[02-other]]", out)
        self.assertIn("needs-planning: 02", out)
        self.assertIn("Rule: no deploy lane.", out)  # the project's own rules stay

    def test_plan_sees_what_needs_planning(self):
        out = self.route("--lane", "plan")
        self.assertIn("[[02-other]]", out)
        self.assertNotIn("[[01-a-thing]]", out)

    def test_only_the_open_questions_are_shown_to_a_lane(self):
        out = self.route("--lane", "impl")
        self.assertIn("open-one", out)
        self.assertNotIn("settled-one", out)
        self.assertIn("1 answered card(s) not shown", out)

    def test_the_cards_come_from_the_record_where_there_is_one(self):
        tool = f"{self.home}/.local/bin/task-session"
        os.makedirs(os.path.dirname(tool))
        for code, there, gone in ((0, "asked alpha", "open-one"), (1, "open-one", "asked alpha")):
            with open(tool, "w") as f:
                f.write(f'#!/bin/sh\n[ "$1" = answers ] && echo "asked $2"\nexit {code}\n')
            os.chmod(tool, 0o755)
            out = self.route("--lane", "impl")
            self.assertIn(there, out)
            self.assertNotIn(gone, out)
            self.assertIn("0 bullets to drain", out)
            self.assertEqual("answers alpha` failed" in out, code == 1)

    def with_topics(self, says, code=0):
        tool = f"{self.home}/.local/bin/task-session"
        os.makedirs(os.path.dirname(tool), exist_ok=True)
        with open(tool, "w") as f:
            f.write(f'#!/bin/sh\n[ "$1" = projects-at-a-glance ] && {{ echo "{says}"; exit {code}; }}\nexit 1\n')
        os.chmod(tool, 0o755)

    def test_with_topics_they_are_shown_and_what_is_left_in_the_index_too(self):
        """An earlier part."""
        self.with_topics("alpha: 1 of 3 done")
        out = self.route()
        self.assertIn("## Topics (task-session projects-at-a-glance alpha)\nalpha: 1 of 3 done\n", out)
        self.assertNotIn("## Lanes in flight\n", out)
        self.assertIn("[[01-a-thing]]", out)  # the ledger still has statuses
        index = f"{self.home}/Documents/mynotes/areas/work/making/side-efforts/alpha/stories/README.md"
        text = INDEX.replace("|---|---|---|---|\n", "|---|---|---|---|\n| impl | 01 | x | today |\n", 1)
        for status in ("`in-progress` 2026-12-01 — half built", "`needs-planning` — a draft is wanted", "`verified` 2026-12-02 — built", "`done`"):
            text = text.replace(status, "what it is")
        with open(index, "w") as f:
            f.write(text)
        out = self.route()
        self.assertIn("impl | 01 | x | today", out)  # A session with older rules
        self.assertNotIn("## Stories", out)
        self.assertNotIn("status unreadable", out)
        self.assertRegex(out, r"(?m)^impl +sonnet")

    def test_topics_from_an_errand_leave_the_queue_to_the_index(self):
        """Fault 2 of the review of an earlier part: only the mark (`topic queue`) makes the topics the queue."""
        before = self.route()
        self.with_topics("alpha: 0 of 1 done\nThe queue and the statuses are still in the project's index: that counts.")
        out = self.route()
        self.assertIn("## Topics", out)
        rest = lambda text: without_take_in(text[text.index("## Lanes in flight"):].partition("## FOR JORDY")[0])
        self.assertEqual(rest(out), rest(before))

    def test_a_failing_command_is_said_and_not_taken_for_no_topics(self):
        self.with_topics("Traceback: broken", 1)
        self.assertRegex(self.route(), r"## Topics\n`task-session projects-at-a-glance alpha` failed \(Traceback: broken\)")

    def test_without_a_topic_it_prints_what_it_printed(self):
        """Criterion 11: the command is refused, or isn't there."""
        for lane in ((), ("--lane", "impl"), ("--lane", "plan")):
            with self.subTest(lane):
                if os.path.exists(f"{self.home}/.local"):
                    os.remove(f"{self.home}/.local/bin/task-session")
                before = self.route(*lane)
                self.with_topics("no topic on alpha", 1)
                failed = "This is only what stands in the note: `task-session answers alpha` failed. Run it to see why.\n"
                self.assertEqual(without_take_in(self.route(*lane).replace(failed, "")), before)

    def test_an_unknown_lane_is_refused(self):
        r = subprocess.run([sys.executable, "-I", ROUTE, "alpha", "--lane", "boss"], capture_output=True, text=True,
                           env={"HOME": self.home, "PATH": "/usr/bin:/bin"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--lane takes one of", r.stderr)

    def tool(self, said, code=0):
        """A stand-in for `task-session`: what `projects-at-a-glance` says."""
        os.makedirs(f"{self.home}/.local/bin")
        path = f"{self.home}/.local/bin/task-session"
        with open(path, "w") as f:
            f.write(f'#!/bin/sh\n[ "$1" = projects-at-a-glance ] || exit 1\necho "{said}"\nexit {code}\n')
        os.chmod(path, 0o755)

    def test_a_project_whose_stories_are_not_in_the_topics_says_so(self):
        """An earlier part."""
        self.tool("no topic on 'alpha'", 1)
        self.assertIn("task-session topic take-in alpha", self.route("--lane", "impl"))

    def test_also_with_some_topics_while_the_index_counts(self):
        self.tool("alpha: 0 of 1 done\nThe queue and the statuses are still in the project's index: that counts.")
        self.assertIn("Not taken in yet", self.route())

    def test_one_that_is_taken_in_says_nothing_of_it(self):
        self.tool("alpha: 0 of 1 done")
        self.assertNotIn("Not taken in", self.route())

    def test_nothing_is_said_without_topics_or_when_they_cannot_be_read(self):
        self.assertNotIn("Not taken in", self.route())
        self.tool("the record is broken", 1)
        self.assertNotIn("Not taken in", self.route())


if __name__ == "__main__":
    unittest.main()
