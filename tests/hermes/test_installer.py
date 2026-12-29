"""Stops `global-inbox install hermes` by a copy from before the vault's `targets.home`: it would take the private alerts off
Hermes. An install runs this folder beside `hermes/` alone, with the vault's part joined in, and moves the vault's tests here."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Installer(unittest.TestCase):
    def test_it_knows_the_private_files(self):
        if (ROOT / "bin").exists():  # the whole repo: no install on Hermes
            return
        self.assertTrue((ROOT / "hermes/targets.home").is_file(), "the vault's hermes/ has no targets.home")
        self.assertEqual(list((ROOT / "hermes/tests").glob("*")), [],
                         "this `global-inbox` doesn't know the private files. First `global-inbox install mac`, then `install hermes`")


if __name__ == "__main__":
    unittest.main()
