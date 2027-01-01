"""What the skills say about questions and decisions: each command they name exists with its flags, and the page
others give their Claude, `your-own-skills.md`, works from top to bottom on a made-up project."""
import glob
import re
import shlex
import subprocess
import sys
import unittest

from paths import PARTS, ROOT
import practice_lock

practice_lock.require()
from test_answers import Scene, WORKER

PAGE = f"{ROOT}/your-own-skills.md"
SPAN = re.compile(r"`(task-session [^`]+)`|^\s*(task-session .+)$", re.M)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def told():
    """[(file, command)] of every `task-session` command in a skill, or in the page others give their Claude."""
    files = glob.glob(f"{ROOT}/skills/**/*.md", recursive=True) + glob.glob(f"{ROOT}/share/**/*.md", recursive=True) + [PAGE]
    return [(path[len(ROOT) + 1:], a or b) for path in sorted(files) for a, b in SPAN.findall(read(path))]


class Commands(unittest.TestCase):
    def test_every_command_and_flag_a_skill_names_exists(self):
        helps, wrong = {}, []
        for path, command in told():
            verb = command.split()[1]
            if verb not in helps:
                r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", verb, "--help"], capture_output=True, text=True)
                helps[verb] = r.stdout if r.returncode == 0 else None
            flags = re.findall(r"(?<![\w-])--[a-z][a-z-]*", re.sub(r'"[^"]*"', "", command))
            if helps[verb] is None or [f for f in flags if not re.search(rf"{f}(?![\w-])", helps[verb])]:
                wrong.append(f"{path}: {command}")
        self.assertEqual(wrong, [])

    def test_a_question_in_a_skill_says_what_was_looked_at(self):
        """A session that types an example as it stands isn't stopped. `…` and a bare `ask` are no example, and a plan or a thing to do has no stop."""
        short = [f"{path}: {c}" for path, c in told() if c.split()[1] == "ask" and '"' in c and not re.search(r"--(looked|plan|todo)\b", c)]
        self.assertEqual(short, [])

    def test_who_decided_comes_with_where(self):
        """`decide` refuses `--by` alone, also for what a session chose itself."""
        files = glob.glob(f"{ROOT}/skills/**/*.md", recursive=True) + glob.glob(f"{ROOT}/share/**/*.md", recursive=True)
        alone = [f"{path[len(ROOT) + 1:]}: {span}" for path in sorted(files) for span in re.findall(r"`([^`\n]*--by [^`\n]*)`", read(path)) if "--where " not in span]
        self.assertEqual(alone, [])


class ThePage(Scene):
    """The commands of the page's table, in its order, by a session; the answer in between is the user's."""

    def test_the_table_works_as_it_stands(self):
        folder = f"{self.vault}/areas/home/paint"
        self.put(f"{folder}/Shed plan.md", "## Chunk 1: Paint it\n" + PARTS)
        self.cmd("topic", "new", "Shed: gets a colour", "--project", "paint", by=WORKER)
        rows = [line for line in read(PAGE).split("\n") if line.startswith("| ")]
        commands = [c for row in rows for c, _ in SPAN.findall(row)]
        self.assertEqual([c.split()[1] for c in commands], ["topic", "decided", "ask", "decide", "took", "took", "decide", "decide", "ask", "report"])
        fill = {"PROJECT": "paint", "NAME": "shed", "NOTE": "Shed plan", "KEY": "paint:colour", "THEM": "Sam", "HEADING": "Colours"}
        nothing = 0
        for command in commands:
            args = [fill.get(a, a) for a in shlex.split(command)[1:]]
            if args[0] == "took" and "--nothing-decided" in args:  # the other way to end an answer: on a question of its own
                self.cmd("ask", "paint", "Is it dry?", "--slug", "dry", "--looked", "the shed itself, it is wet", by=WORKER)
                self.cmd("answer", "paint:dry", "Never mind")
                args[1], nothing = "paint:dry", nothing + 1
            if args[0] == "ask" and "--plan" not in args:
                args += ["--slug", "colour"]
            if args[0] == "decide" and "--instead" in args:
                args[args.index("--instead") + 1] = "The shed is blue"
            elif args[0] == "decide" and "--from" in args:
                args[2] = "The shed is blue."
            self.cmd(*args, by=WORKER)
            if args[0] == "ask" and "--plan" not in args:
                self.cmd("answer", "paint:colour", "Blue")
        self.assertEqual(nothing, 1)
        self.assertIn("(was: The shed is blue.", read(f"{folder}/decisions.md"))
        self.assertEqual(self.cmd("decided", "paint", "--missing").strip(), "Nothing is missing.")


if __name__ == "__main__":
    unittest.main()
