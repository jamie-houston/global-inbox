"""A record cut off by a crash, on records in a throwaway folder."""
import os
import tempfile
import unittest

from paths import ROOT  # noqa: F401 (the folders)
from core.hub import Copy
from core.record import Record


class CutOff(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = d.name

    def record(self):
        return Record(self.folder, "mac").refresh()

    def cut(self, path, by):
        os.truncate(path, os.path.getsize(path) - by)

    def test_no_number_twice_wherever_the_last_line_was_cut(self):
        self.record().write({"ev": "one"}, {"ev": "two"})
        with open(f"{self.folder}/record.jsonl", "rb") as f:
            whole = f.read()
        last = len(whole) - whole[:-1].rfind(b"\n") - 1
        for by in range(1, last):  # 1: the line is whole, only its end is missing
            with open(f"{self.folder}/record.jsonl", "wb") as f:
                f.write(whole)
            self.cut(f"{self.folder}/record.jsonl", by)
            self.record().write({"ev": "three"})
            r = self.record()
            self.assertEqual([(e["n"], e["ev"]) for e in r.events], [(1, "one"), (2, "two"), (3, "three")] if by == 1 else [(1, "one"), (2, "three")])
            self.assertEqual(len(r.broken), by != 1)

    def test_a_copy_of_another_machines_lines_takes_none_twice(self):
        lines = [{"n": n, "ev": "x", "ts": "2030-01-01T10:00:00+00:00"} for n in (1, 2, 3)]
        Copy(self.folder, "hermes").keep("a", lines[:2])
        self.cut(f"{self.folder}/from/hermes/record.jsonl", 1)
        Copy(self.folder, "hermes").keep("a", lines[1:])
        self.assertEqual([e["n"] for e in Copy(self.folder, "hermes").events], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
