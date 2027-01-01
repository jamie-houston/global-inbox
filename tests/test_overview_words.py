"""The guide says what is there: every heading, every list at the left and every ready view of Overview is named in docs/overview.md.
One that is new fails here until it is, or until it stands in NO_NEED. A heading with a number ("Stopped · 3") counts by its words."""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import strip, views  # noqa: E402

HEADING = re.compile(r"""\.head\(\w+, ["`]([^"`$]+?)(?: · \$\{[^"`]*)?["`]""")
NO_NEED = set()  # headings that say all there is to say


class Named(unittest.TestCase):
    def test_the_guide_names_each(self):
        heads = [m[1] for f in sorted(ROOT.glob("screens/task-list/*.js")) for m in HEADING.finditer(f.read_text())]
        self.assertIn("What came of it", heads)
        guide = " ".join(re.sub(r"[*`]", "", (ROOT / "docs" / "overview.md").read_text()).split()).lower()
        names = {*heads, *strip.FIXED.values(), *(name for name, _ in views.START)}
        new = sorted(n for n in names - NO_NEED if n.lower() not in guide)
        self.assertEqual(new, [], "Say in docs/overview.md what these are, or put them in NO_NEED here")


if __name__ == "__main__":
    unittest.main()
