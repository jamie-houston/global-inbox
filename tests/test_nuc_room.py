"""The room on the NUC, what can be tried without a Linux: the end that takes the notes in, and what `tools/room` sends.
That the walls hold, that both scripts can be run twice and touch nothing else is tests/room_linux.sh, by hand."""
import hashlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()
spec = importlib.util.spec_from_file_location("notes_in", f"{ROOT}/room/notes_in.py")
notes_in = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notes_in)
KEY = "ssh-ed25519 " + "A" * 68 + " room-notes"


def tar(*members):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as t:
        for name, what in members:
            info = tarfile.TarInfo(name)
            if isinstance(what, bytes):
                info.size = len(what)
                t.addfile(info, io.BytesIO(what))
            else:
                info.type, info.linkname = what
                t.addfile(info)
    return out.getvalue()


class TakesIn(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)

    def take(self, data, digest=None):
        notes_in.take(self.home, digest or hashlib.sha256(data).hexdigest(), io.BytesIO(data))

    def there(self):
        now = os.path.realpath(f"{self.home}/now")
        return sorted(os.path.relpath(os.path.join(t, n), now) for t, _, names in os.walk(now) for n in names) if os.path.exists(now) else []

    def test_new_notes_take_the_place_of_the_old(self):
        one, two, three = (tar(("side-efforts/a.md", b"1")), tar(("side-efforts/b/c.md", b"2")), tar(("side-efforts/d.md", b"3")))
        self.take(one)
        self.take(one)
        self.assertEqual(self.there(), ["side-efforts/a.md"])
        self.take(two)
        self.assertEqual(self.there(), ["side-efforts/b/c.md"])
        self.assertEqual(len(os.listdir(self.home)), 3)  # A run may still read the ones before
        self.take(three)
        self.take(one)
        self.assertEqual((self.there(), len(os.listdir(self.home))), (["side-efforts/a.md"], 3))
        self.assertEqual(notes_in.now(self.home), hashlib.sha256(one).hexdigest())

    def test_it_takes_nothing_else(self):
        self.take(tar(("side-efforts/a.md", b"1")))
        before = sorted(os.listdir(self.home))
        for name, what in (("../x", b"1"), ("/etc/x", b"1"), ("side-efforts/../../x", b"1"), ("side-efforts/private/x.md", b"1"), ("side-efforts/Private.md", b"1"),
                           ("side-efforts/.x", b"1"), ("side-efforts/l", (tarfile.SYMTYPE, "/etc/passwd")), ("side-efforts/l", (tarfile.LNKTYPE, "side-efforts/a.md")),
                           ("side-efforts/l", (tarfile.FIFOTYPE, ""))):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.take(tar(("side-efforts/ok.md", b"1"), (name, what)))
        with self.assertRaises(ValueError):
            self.take(tar(("side-efforts/ok.md", b"1")), "0" * 64)
        with self.assertRaises(ValueError):
            self.take(b"", "../../x")
        self.assertEqual((self.there(), sorted(os.listdir(self.home))), (["side-efforts/a.md"], before))


class Sends(unittest.TestCase):
    def setUp(self):
        self.copy = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.copy, True)
        for d in ("room", "tools"):
            os.mkdir(f"{self.copy}/{d}")
        for f in [f"room/{n}" for n in os.listdir(f"{ROOT}/room")] + ["tools/room"]:
            shutil.copy(f"{ROOT}/{f}", f"{self.copy}/{f}")
        git = ["git", "-C", self.copy, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
            subprocess.run([*git, *args], check=True, capture_output=True)

    def send(self, *args):
        return subprocess.run([f"{self.copy}/tools/room", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def test_all_of_it_or_nothing(self):
        r = self.send("192.0.2.7", "192.0.2.8", "192.0.2.9", KEY)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertTrue(r.stdout.startswith(f"ROOM=192.0.2.7 HERMES=192.0.2.8 ASSISTANT=192.0.2.9 KEY='{KEY}' MAC_LAN="))
        self.assertTrue(r.stdout.rstrip().splitlines()[-1].startswith('main "$@"'))
        self.assertEqual(subprocess.run(["bash", "-n"], input=r.stdout, text=True).returncode, 0)
        for args in ((), ("192.0.2.7", "192.0.2.8", "192.0.2.9", ""), ("192.0.2.7; id", "192.0.2.8", "192.0.2.9", KEY), ("192.0.2.7", "192.0.2.8", "192.0.2.9", KEY + "'; id")):
            with self.subTest(args=args):
                r = self.send(*args)
                self.assertEqual((r.returncode, r.stdout), (1, ""))
        with open(f"{self.copy}/room/wall", "a") as f:
            f.write("# not saved\n")
        r = self.send("192.0.2.7", "192.0.2.8", "192.0.2.9", KEY)
        self.assertEqual((r.returncode, r.stdout), (1, ""))

    def test_what_stands_in_two_files_is_the_same(self):
        def text(name):
            with open(f"{ROOT}/{name}") as f:
                return f.read()
        keys = [re.search(r're\.compile\((rb"-----BEGIN.*?")\)', text(f), re.S).group(1) for f in ("room/check.py", "hermes/room-notes.py")]
        self.assertEqual(*[re.sub(r"\s+", " ", k) for k in keys])
        for name in ("ID=201", "WALL=/usr/local/sbin/room-wall", 'MARK="Made by tools/room (global-inbox story 73)"'):
            for f in ("tools/room", "tools/room-undo"):
                self.assertIn(name, text(f))
        self.assertIn("# Made by tools/room (global-inbox story 73)", text("room/wall"))
        self.assertIn("CARD=veth201i0", text("room/wall"))


if __name__ == "__main__":
    unittest.main()
