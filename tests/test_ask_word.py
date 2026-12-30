"""One word, Ask: no button or box says "Discuss" or "Write here"."""
import pathlib
import re
import unittest

from test_steps import ts
from core import buttons

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCREENS = [ROOT / "core" / "page.js", *sorted(ROOT.glob("screens/*/*.js"))]
SHOWN = re.compile(r"""["'`]\(?(?:Discuss\b|Write here)[^"'`]*["'`]""")


class OneWord(unittest.TestCase):
    def test_the_button_says_ask_on_a_card_and_a_task(self):
        self.assertEqual(buttons.WORDS["discuss"], "Ask")

    def test_no_screen_says_the_old_words(self):
        found = [f"{f.relative_to(ROOT)}: {m[0]}" for f in SCREENS for m in SHOWN.finditer(f.read_text())]
        self.assertEqual(found, [])

    def test_a_press_with_nothing_written_says_ask_and_the_old_line_is_still_known(self):
        self.assertEqual(ts.NO_WORDS, "(Ask, no words yet)")
        for line in (ts.NO_WORDS, "(Discuss, no words yet)"):
            self.assertIn(line, ts.NO_WORDS_LINES)


if __name__ == "__main__":
    unittest.main()
