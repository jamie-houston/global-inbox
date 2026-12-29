"""tools/gi-user and its undo, offline: `/home` and `/root` are a folder here, and the programs that need root or Linux are
stand-ins. It shows the order, the stops and that the record comes through whole. It can't show the lock itself: every
"user" here is the same one, so what Linux refuses is only pretended."""
import os
import subprocess
import tempfile
import unittest

from paths import ROOT, TOOLS
import practice_lock

practice_lock.require()

KEY = ("ssh-ed25519", "A" * 68, "someone@mac")
STAND_INS = {
    "id": '[ "$1" = -u ] && { cat $R/uid; exit; }\n[ -e $R/user ] || exit 1\n[ "$1" = -Gn ] && echo gi || echo "uid=1001(gi)"',
    "getent": 'echo "gi:x:1001:1001::$R/home/gi:/bin/bash"',
    "useradd": 'touch $R/user; mkdir $R/home/gi',
    "userdel": 'rm $R/user',
    "sshd": 'cat $R/sshd',
    "sudo": 'exit $(cat $R/sudo)',
    "pgrep": 'cat $R/running 2>/dev/null',
    "sleep": 'exit 0',
    "flock": '[ -e $R/busy ] && exit 1\nshift 3; exec "$@"',
    "sha256sum": 'exec /usr/bin/shasum -a 256 "$@"',
    "runuser": 'who=$2; shift 3\necho "$who $1" >> $R/ran\ncase "$who $1 $*" in "hermes ls "*/home/gi* | "hermes cat "*/home/gi*) [ -e $R/open ]; exit;; esac\nexec "$@"',
}


class GiUser(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.r = os.path.realpath(d.name)
        self.old, self.new = f"{self.r}/home/hermes/.local/state/gi", f"{self.r}/home/gi/.local/state/gi"
        for name, body in STAND_INS.items():
            self.write(f"bin/{name}", f"#!/bin/sh\nR={self.r}\n{body}\n", 0o755)
        self.write("uid", "0\n")
        self.write("sudo", "1\n")
        self.write("sshd", "port 22\npubkeyauthentication yes\nauthorizedkeysfile .ssh/authorized_keys .ssh/authorized_keys2\n")
        os.mkdir(f"{self.r}/root")
        self.write("home/hermes/.local/state/gi/record.lock", "")
        self.write("home/hermes/.local/state/gi/from/mac/record.jsonl", '{"n": 1}\n')
        self.write("home/hermes/.local/state/gi/old/a b/record.jsonl", '{"n": 2}\n')
        self.record = self.tree(self.old)

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(f"{self.r}/{path}"), exist_ok=True)
        with open(f"{self.r}/{path}", "w") as f:
            f.write(text)
        os.chmod(f"{self.r}/{path}", mode)

    def tree(self, top):
        found = {}
        for folder, _, files in os.walk(top):
            found[os.path.relpath(folder, top)] = None
            for name in files:
                with open(f"{folder}/{name}") as f:
                    found[os.path.relpath(f"{folder}/{name}", top)] = f.read()
        return found

    def run_script(self, name, *args, code=0):
        with open(f"{TOOLS}/{name}") as f:
            text = f.read()
        path = "export PATH=/usr/sbin:/usr/bin:/sbin:/bin\n"
        self.assertEqual(text.count(path), 1)
        text = text.replace(path, f"export PATH={self.r}/bin:/usr/bin:/bin\n").replace("/home/", f"{self.r}/home/").replace("/root/", f"{self.r}/root/")
        r = subprocess.run(["/bin/bash", "-s", "--", *args], input=text, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def refused(self, words, *args):
        before = self.tree(f"{self.r}/home")
        said = self.run_script("gi-user", *(args or KEY), code=1)
        self.assertIn(words, said)
        self.assertIn("Nothing was changed", said)
        self.assertEqual(self.tree(f"{self.r}/home"), before)

    def test_there_twice_and_back(self):
        self.assertIn("DONE", self.run_script("gi-user", *KEY))
        self.assertEqual(self.tree(self.new), self.record)
        self.assertTrue(os.path.isfile(self.old))  # An old `gi` there fails instead of beginning a new record
        self.assertFalse(os.path.exists(f"{self.old}.leaving"))
        self.assertEqual(os.stat(f"{self.r}/home/gi").st_mode & 0o777, 0o700)
        keys = f"{self.r}/home/gi/.ssh/authorized_keys"
        with open(keys) as f:
            self.assertEqual(f.read(), f"restrict,pty {KEY[0]} {KEY[1]} mac\n")

        again = self.run_script("gi-user", *KEY)
        self.assertIn("moved already", again)
        self.assertEqual(self.tree(self.new), self.record)
        with open(keys) as f:
            self.assertEqual(len(f.readlines()), 1)

        self.write("home/gi/.local/state/gi/record.jsonl", '{"n": 3}\n')  # An answer given there meanwhile
        self.record["record.jsonl"] = '{"n": 3}\n'
        self.assertIn("DONE", self.run_script("gi-user-undo"))
        self.assertEqual(self.tree(self.old), self.record)
        self.assertFalse(os.path.exists(f"{self.r}/user"))
        kept, = os.listdir(f"{self.r}/root")
        self.assertEqual(self.tree(f"{self.r}/root/{kept}/.local/state/gi"), self.record)
        self.assertIn("nothing to take back", self.run_script("gi-user-undo"))
        self.assertIn("DONE", self.run_script("gi-user", *KEY))
        self.assertEqual(self.tree(self.new), self.record)

    def test_it_stops_before_changing_anything(self):
        self.refused("public key", "not-a-key", "x")
        self.write("sudo", "0\n")
        self.refused("without a password")
        self.write("sudo", "1\n")
        self.write("sshd", "pubkeyauthentication yes\nallowusers hermes\nauthorizedkeysfile .ssh/authorized_keys .ssh/authorized_keys2\n")
        self.refused("may not let gi in")
        self.write("sshd", "authorizedkeysfile .ssh/authorized_keys .ssh/authorized_keys2\n")
        self.write("uid", "1000\n")
        self.refused("needs root")
        self.write("uid", "0\n")
        os.mkdir(f"{self.r}/home/gi")
        self.refused("no user gi")

    def test_cut_off_on_the_way_it_does_nothing(self):
        with open(f"{TOOLS}/gi-user") as f:
            text = f.read().replace("/home/", f"{self.r}/home/")
        subprocess.run(["/bin/bash", "-s", "--", *KEY], input=text[:text.rindex('main "$@"')], capture_output=True, text=True)
        self.assertEqual(self.tree(self.old), self.record)
        self.assertFalse(os.path.exists(f"{self.r}/home/gi"))

    def test_a_stop_halfway_is_finished_by_the_next_run(self):
        self.write("busy", "")
        self.assertIn("Run this again", self.run_script("gi-user", *KEY, code=1))
        self.assertEqual(self.tree(self.old), self.record)
        os.remove(f"{self.r}/busy")
        os.rename(self.old, f"{self.old}.leaving")  # set aside, then half a copy
        self.write("home/gi/.local/state/gi.part/record.lock", "half")
        self.run_script("gi-user", *KEY)
        self.assertEqual(self.tree(self.new), self.record)

    def test_a_link_in_the_record_is_not_followed(self):
        os.symlink("/etc/hosts", f"{self.old}/link")
        self.assertIn("other than files", self.run_script("gi-user", *KEY, code=1))
        self.assertTrue(os.path.islink(f"{self.old}.leaving/link"))
        self.assertFalse(os.path.exists(self.new))

    def test_it_says_so_if_hermes_can_still_look(self):
        self.write("open", "")
        self.assertIn("can still look", self.run_script("gi-user", *KEY, code=1))

    def test_the_undo_waits_for_nobody_and_keeps_two_records_apart(self):
        self.run_script("gi-user", *KEY)
        self.write("running", "77 bash\n")
        self.assertIn("still runs as gi", self.run_script("gi-user-undo", code=1))
        self.assertTrue(os.path.exists(f"{self.r}/home/gi/.ssh/authorized_keys"))
        os.remove(f"{self.r}/running")
        os.remove(self.old)
        self.write("home/hermes/.local/state/gi/record.jsonl", "other\n")
        self.assertIn("Both stay", self.run_script("gi-user-undo", code=1))
        self.assertEqual(self.tree(self.new), self.record)

    def test_root_itself_never_writes_in_hermes_home(self):
        for name in ("gi-user", "gi-user-undo"):
            with open(f"{TOOLS}/{name}") as f:
                lines = f.read().splitlines()
            for line in lines:
                if line.strip().startswith(("mv", "rm", "cp", "mkdir", "touch", "chown", "tar")):
                    self.assertNotIn("$old", line)
                    self.assertNotIn("$leaving", line)


if __name__ == "__main__":
    unittest.main()
