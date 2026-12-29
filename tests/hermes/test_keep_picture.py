"""`keep-picture.py`: a mock-up is copied as it was, under a name that is what is in it, and never written over."""
import base64
import importlib.util
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("keep_picture", HERE / "keep-picture.py")
kp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kp)


class Keeps(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        kp.PAGES = os.path.realpath(folder.name)
        self.page("mockup-shed.html", b"<p>Red</p>")

    def page(self, name, data):
        with open(f"{kp.PAGES}/{name}", "wb") as f:
            f.write(data)
        return os.stat(f"{kp.PAGES}/{name}").st_ctime

    def kept(self):
        return sorted(n for n in os.listdir(kp.PAGES) if "kept" in n)

    def put(self, page):
        with mock.patch.object(sys, "stdin", io.StringIO(page)):
            return kp.main(["put"])

    def keeps(self):
        """As the Mac does it: `take`, then `put` what came."""
        got = kp.main(["take", "mockup-shed.html"])
        self.assertEqual(self.put(got["page"]), {"file": got["file"]})
        return got

    def test_the_copy_is_read_only_there_once_and_stays_when_the_page_is_written_over(self):
        got = self.keeps()
        self.assertEqual((base64.b64decode(got["page"]), self.kept()), (b"<p>Red</p>", [got["file"]]))
        self.assertRegex(got["file"], r"\Akept-[0-9a-f]{12}\.html\Z")  # what the dashboard gives out: lower case, digits and -
        path = f"{kp.PAGES}/{got['file']}"
        was = os.stat(path)
        self.assertEqual(was.st_mode & 0o777, 0o444)
        self.assertEqual(self.keeps(), got)
        self.page("mockup-shed.html", b"<p>Blue</p>")
        other = self.keeps()
        self.assertEqual((Path(path).read_bytes(), os.stat(path).st_mtime, self.kept()), (b"<p>Red</p>", was.st_mtime, sorted([got["file"], other["file"]])))

    def test_one_that_changed_since_the_yes_is_not_the_picture_also_with_an_old_date(self):
        at = self.page("mockup-shed.html", b"<p>Red</p>")
        self.assertIn("file", kp.main(["take", "mockup-shed.html", "--before", repr(at + 1)]))
        os.utime(f"{kp.PAGES}/mockup-shed.html", (0, 0))  # as `scp -p` leaves it
        self.assertEqual(kp.main(["take", "mockup-shed.html", "--before", repr(at - 1)]), {"why": "changed"})

    def test_gone_too_big_or_another_kind_of_name(self):
        self.page("mockup-big.html", b"x" * (kp.MOST + 1))
        self.page("index.html", b"tasks")
        self.page("mockup-shut.html", b"x")
        os.chmod(f"{kp.PAGES}/mockup-shut.html", 0)  # not an error, or the Mac would ask every minute for ever, and for no other page after it
        for name, why in (("mockup-none.html", "gone"), ("mockup-big.html", "big"), ("index.html", "gone"), ("mockup-../index.html", "gone"), ("mockup-shut.html", "gone"),
                          (f"mockup-{'x' * 300}.html", "gone")):
            self.assertEqual(kp.main(["take", name]), {"why": why}, name[:40])
        self.assertEqual(self.kept(), [])

    def test_take_only_gives_it(self):  # the Mac looks first whether it may be kept here
        self.assertIn("page", kp.main(["take", "mockup-shed.html"]))
        self.assertEqual(self.kept(), [])

    def test_put_keeps_what_comes_in(self):
        got = self.put(base64.b64encode(b"<p>Mine</p>").decode())
        self.assertEqual((self.kept(), Path(f"{kp.PAGES}/{got['file']}").read_bytes()), ([got["file"]], b"<p>Mine</p>"))

    def test_cut_off_halfway_nothing_is_left(self):
        with mock.patch.object(kp.os, "rename", side_effect=OSError("full")):
            self.assertRaises(OSError, self.keeps)
        self.assertEqual(self.kept(), [])


if __name__ == "__main__":
    unittest.main()
