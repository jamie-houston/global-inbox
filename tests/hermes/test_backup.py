"""The weekly backup, run whole in a made-up home with a made-up Drive: what it takes, and that a path
that isn't there neither stops it nor goes unnoticed. No network.

    python3 tests/hermes/test_backup.py
"""
import os, shutil, subprocess, sys, tarfile, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "hermes" / "hermes-backup.sh"
# A made-up list, as ~/.hermes/backup.list has the real one.
WANTED = [".hermes/SOUL.md", ".hermes/state", ".hermes/skills/game-picker", ".claude/settings.json", "marvin-cards"]
FOLDERS = {".hermes/state", ".hermes/skills/game-picker", "marvin-cards"}
LIST = "# made up\nfolder Made Up Backups\n" + "".join(f"{p}\n" for p in WANTED) + f"end {len(WANTED)}\n"
# Stands in for Hermes's Python: Drive is the folder ~/drive; anything else is the real Python.
DRIVE = f"""#!/bin/sh
[ "$1" = google_api.py ] || exec {sys.executable} "$@"
case "$3 $4" in "search $(cat "$HOME/silent" 2>/dev/null || echo none)"*) exit 1;; esac
case "$3" in
  create-folder) touch "$HOME/made-a-folder"; echo '{{"id": "drive"}}';;
  search) case "$4" in name=*) {sys.executable} -c '
import json, os
d = os.path.expanduser("~")
print(json.dumps([{{"id": n}} for n in ("old", "drive") if n == "drive" or os.path.isdir(f"{{d}}/{{n}}")]))';; *) {sys.executable} -c '
import json, os, sys
d = os.path.expanduser("~/" + sys.argv[1].split(chr(34))[1])
names = os.listdir(d) if os.path.isdir(d) else []
print(json.dumps([{{"id": n, "name": n, "modifiedTime": n}} for n in names]))' "$4";; esac;;
  upload) [ "$8" = drive ] && cp "$4" "$HOME/drive/$6" && echo '{{"status": "uploaded"}}';;
  delete) rm "$HOME/drive/$4";;
esac
"""


class Backup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        for p in WANTED:
            self.put(f"{p}/a-file" if p in FOLDERS else p)
        self.put(".hermes/backup.list", LIST)
        for p in (".hermes/state/private.json", ".hermes/.backup_pass", "marvin-cards/.venv/big"):
            self.put(p)
        self.put(".hermes/hermes-agent/venv/bin/python3", DRIVE)
        self.put(".local/bin/hermes", '#!/bin/sh\n{ echo "$@"; cat; } >> "$HOME/told"\n')
        # the Mac's `mktemp -d` ignores TMPDIR, which is the only place a locked test may write
        self.put(".local/bin/mktemp", f'#!/bin/sh\nexec /usr/bin/mktemp -d "{self.home}/tmp.XXXXXX"\n')
        (self.home / ".hermes/skills/productivity/google-workspace/scripts").mkdir(parents=True)
        for n in range(8):  # eight older copies, all older than any new name
            self.put(f"drive/hermes-config-20260101-00000{n}.tar.gz.enc")

    def put(self, path, text="made up\n"):
        f = self.home / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        f.chmod(0o755)

    def run_it(self):
        return subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True,
                              env={"HOME": str(self.home), "PATH": os.environ["PATH"]})

    def names(self):
        """The names in the newest copy, fetched and opened the way a restore would."""
        newest = sorted((self.home / "drive").iterdir())[-1]
        out = self.home / "opened.tar.gz"
        subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-in", newest, "-out", out,
                        "-pass", f"file:{self.home}/.hermes/.backup_pass"], check=True)
        with tarfile.open(out) as t:
            return {n.rstrip("/") for n in t.getnames()}

    def told(self):
        f = self.home / "told"
        return f.read_text() if f.exists() else ""

    def test_takes_everything_and_keeps_eight(self):
        done = self.run_it()
        self.assertEqual((done.returncode, done.stderr, self.told()), (0, "", ""))
        names = self.names()
        self.assertEqual([p for p in [*WANTED, ".hermes/state/private.json"] if p not in names], [])
        self.assertEqual([n for n in names if ".venv" in n or n == ".hermes/.backup_pass"], [])
        self.assertEqual(len(list((self.home / "drive").iterdir())), 8)

    def test_a_list_that_is_missing_or_cut_short_makes_no_backup(self):
        lines = LIST.splitlines(keepends=True)
        for what, text in (("missing", None), ("empty", ""), ("end line lost", "".join(lines[:-1])), ("cut in a line", LIST[:-20]),
                           ("a path lost", "".join(lines[:2] + lines[3:])), ("no folder", "".join(lines[:1] + lines[2:])),
                           ("a path after the end", LIST + ".hermes/more\n"), ("no paths", "folder X\nend 0\n")):
            with self.subTest(what):
                (self.home / ".hermes/backup.list").unlink(missing_ok=True)
                if text is not None:
                    self.put(".hermes/backup.list", text)
                (self.home / "told").unlink(missing_ok=True)
                self.assertEqual(self.run_it().returncode, 1)
                self.assertIn("backup.list", self.told())
                self.assertEqual(len(list((self.home / "drive").iterdir())), 8)  # nothing added, nothing removed
                self.assertFalse((self.home / "made-a-folder").exists())

    def test_a_path_that_is_gone_is_named_and_the_rest_still_goes(self):
        (self.home / ".hermes/SOUL.md").unlink()
        shutil.rmtree(self.home / ".hermes/skills/game-picker")
        (self.home / ".hermes/state/private.json").unlink()
        done = self.run_it()
        self.assertEqual(done.returncode, 3)
        for p in (".hermes/SOUL.md", ".hermes/skills/game-picker", ".hermes/state/private.json"):
            self.assertIn(p, done.stderr)
            self.assertIn(p, self.told())
            self.assertIn(p, (self.home / ".hermes/.backup_missing").read_text().split())
        self.assertNotIn(".claude/settings.json", done.stderr)
        self.assertIn(".claude/settings.json", self.names())
        self.assertEqual(len(list((self.home / "drive").iterdir())), 9)  # no old copy removed: one may hold the last of it

    def test_of_two_folders_of_the_name_the_one_with_the_newest_copy_is_taken(self):
        self.put("old/hermes-config-20250701-000000.tar.gz.enc")  # "old" is the one Drive gives first
        done = self.run_it()
        self.assertEqual((done.returncode, self.told()), (0, ""))
        self.assertEqual(len(list((self.home / "drive").iterdir())), 8)
        self.assertEqual(len(list((self.home / "old").iterdir())), 1)  # nothing there is touched

    def test_a_drive_that_doesnt_answer_fails_the_run_and_gets_no_new_folder(self):
        for silent, said in (("name=", "could not search Drive"), ('"', "could not look into a Drive folder")):
            with self.subTest(silent=silent):
                self.put("silent", silent)
                self.assertEqual(self.run_it().returncode, 1)
                self.assertIn(said, self.told())
                self.assertFalse((self.home / "made-a-folder").exists())  # it would have the newest copy from then on
                self.assertEqual(len(list((self.home / "drive").iterdir())), 8)

    def test_a_failed_upload_is_still_a_failure(self):
        shutil.rmtree(self.home / "drive")
        done = self.run_it()
        self.assertEqual(done.returncode, 1)
        self.assertIn("Drive upload failed", self.told())


if __name__ == "__main__":
    unittest.main()
