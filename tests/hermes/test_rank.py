"""The two ranking scripts in `fixtures/rank/` are plain asserts, so no run found them. Each is a test here."""
import os
import subprocess
import sys
import unittest

RANK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "rank")


class Rank(unittest.TestCase):
    def script(self, name):
        done = subprocess.run([sys.executable, os.path.join(RANK, name)], capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-4000:])

    def test_the_ranking_and_the_steps(self):
        self.script("test.py")

    def test_the_mirror_of_the_ranking(self):
        self.script("test_mirror.py")


if __name__ == "__main__":
    unittest.main()
