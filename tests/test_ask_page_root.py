"""tools/ask-page and its undo, offline: the folders of the server are in one here, and Tailscale and the programs that need root or Linux are
stand-ins. It shows the order, the stops, and that the other addresses stay. That Linux holds the walls is not shown here: tests/ask_page_linux.sh."""
import concurrent.futures
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import paths
import practice_lock

practice_lock.require()

NAME, OURS = "server.example", "/for-sam"
OTHERS = {"TCP": {"443": {"HTTPS": True}, "8443": {"HTTPS": True}},
          "Web": {f"{NAME}:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:1"}}}, f"{NAME}:8443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:2"}}}},
          "AllowFunnel": {f"{NAME}:443": True}}
# As the code of Tailscale 1.98.4 does it: `serve` takes the port off the internet, `funnel` puts it there, `off` without a path takes every path away.
TAILSCALE = '''#!%s -IS
import json, os, sys
R, args = %r, sys.argv[1:]
d = json.load(open(f"{R}/serve.json"))
open(f"{R}/asked", "a").write("tailscale " + " ".join(args) + "\\n")
port = next(a.split("=")[1] for a in args if a.startswith("--https="))
mount = next((a.split("=")[1] for a in args if a.startswith("--set-path=")), None)
at = "server.example:" + port
if args[-1] == "off":
    if os.path.exists(f"{R}/stuck"): sys.exit("error: try again")
    if mount: del d["Web"][at]["Handlers"][mount]
    else: del d["Web"][at], d["TCP"][port]
else:
    if os.path.exists(f"{R}/no-funnel"): sys.exit("error: no funnel")
    d["Web"][at]["Handlers"][mount or "/"] = {"Proxy": args[-1]}
    if args[0] == "funnel": d["AllowFunnel"][at] = True
    else: d["AllowFunnel"].pop(at, None)
    if os.path.exists(f"{R}/meddle"): d["TCP"].pop("8443")
    print("Available on the internet: https://" + at)
json.dump(d, open(f"{R}/serve.json", "w"))
'''
STAND_INS = {
    "tailscale": 'case "$*" in "serve status --json") [ ! -e $R/silent ] && exec cat $R/serve.json; exit 1;; esac\nexec $R/bin/tailscale-change "$@"',
    "id": 'case "$*" in -u) cat $R/uid;; "-Gn ask") cat $R/groups;; gi) [ -e $R/gi ];; ask) [ -e $R/ask ];; esac',
    "getent": 'cat $R/ask',
    "git": 'cat $R/unsaved',
    "useradd": 'echo "useradd $*" >> $R/asked; echo "ask:x:998:998::/nonexistent:/usr/sbin/nologin" > $R/ask',
    "sleep": "exit 0",
    "timeout": 'shift; exec "$@"',
    # `flock -w SECONDS 9`, without the wait: the lock stays with the shell that opened 9
    "flock": f"exec {sys.executable} -ISc 'import fcntl; fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)' 2>/dev/null",
    "journalctl": 'echo "shut  one"; echo "OPEN  socket files: /run/x"',
    # `install -d -o OWNER -g GROUP -m MODE FOLDER…`: who owns it is written down, as only root can give it away
    "install": 'for f in "$@"; do case $f in /*) mkdir -p "$f"; echo "$f $3 $5 $7" >> $R/owners;; esac; done',
    "stat": 'case $3 in */proc/*) cat $R/runs-as;; *) awk -v f="$3" \'$1 == f {o = $2} END {print o}\' $R/owners;; esac',
    "readlink": 'case $1 in */self/*) echo net:1;; *) cat $R/net;; esac',
    "curl": '[ -e $R/on ] || { echo 000; exit 7; }; case "$*" in *//localhost/mine) cat $R/mine;; *) echo 200;; esac',
    # Who may do what: gi and ask by the list `may`, all else is refused, as it is for `hermes`
    "runuser": 'who=$2; shift 3\ncase "$who $1 $2" in "gi test -f"|"gi test -e"|"gi cat "*|"gi sh -c") exec "$@";; esac\ngrep -qxF "$who $1 ${2#-} ${3#$R}" $R/may || grep -qxF "$who $1 ${2#$R}" $R/may',
    "systemctl": '''echo "systemctl $*" >> $R/asked
case "$*" in
  "restart ask") [ ! -e $R/a-door-is-open ] || exit 1; : > $R/on; mkdir -p $R/var/lib/ask/out/pictures;;
  "enable ask") : > $R/enabled;;
  "stop ask") rm -f $R/on;;
  "disable --now ask") [ -e $R/clings ] || rm -f $R/on $R/enabled;;
  "is-active ask") [ ! -e $R/no-systemd ] || exit 1; if [ -e $R/on ]; then echo active; else echo inactive; exit 3; fi;;
  "is-enabled -q ask") [ -e $R/enabled ];;
  *MainPID*) echo 77;;
  *ControlGroup*) echo /system.slice/ask.service;;
esac''',
}
MAY = ["gi test w /var/lib/ask/in", "gi test r /var/lib/ask/out", "gi test r /var/lib/ask/out/pictures"]
UNIT, TOLD, GROUP = "etc/systemd/system/ask.service", "home/gi/.config/gi/ask.json", "sys/fs/cgroup/system.slice/ask.service"
OPENED = f"tailscale funnel --bg --https=443 --set-path={OURS} unix:R/run/ask/ask.sock"
CLOSED = f"tailscale serve --https=443 --set-path={OURS} off"
SAFE = "The page is off and has no address"


class AskPage(unittest.TestCase):
    sent = ""  # the same for every test

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.r = os.path.realpath(d.name)
        for name, body in STAND_INS.items():
            self.write(f"bin/{name}", f"#!/bin/bash\nR={self.r}\n{body}\n", 0o755)
        self.write("bin/tailscale-change", TAILSCALE % (sys.executable, self.r), 0o755)
        os.symlink(sys.executable, f"{self.r}/bin/python3")  # the Mac's own is slow to start
        for name, text in {"uid": "0\n", "groups": "ask\n", "gi": "", "unsaved": "", "asked": "", "owners": "", "runs-as": "ask\n", "net": "net:2\n", "mine": "403\n",
                           "may": "\n".join(MAY) + "\n", "serve.json": json.dumps(OTHERS), "home/gi/.config/gi/page.json": "{}",
                           "home/gi/.local/share/gi/adapters/ask_folder.py": "", "etc/systemd/system/other.service": "", "run/other": "", "proc/77/status": "Name:\tpython3\nSeccomp:\t2\n",
                           f"{GROUP}/memory.max": "314572800\n", f"{GROUP}/pids.max": "64\n"}.items():
            self.write(name, text)

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(f"{self.r}/{path}"), exist_ok=True)
        with open(f"{self.r}/{path}", "w") as f:
            f.write(text)
        os.chmod(f"{self.r}/{path}", mode)

    def read(self, path):
        with open(f"{self.r}/{path}") as f:
            return f.read()

    def there(self, path):
        return os.path.lexists(f"{self.r}/{path}")

    def moved(self, text):
        """A script with this folder in place of the server's own."""
        text = text.replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin\n", f"export PATH={self.r}/bin:/usr/bin:/bin\n")
        return re.sub(r"(?<![\w/.])/(home/gi/|opt/ask|var/lib/ask|run/ask|etc/systemd/system/|proc/(?=\$pid|self/ns)|sys/fs/cgroup)", rf"{self.r}/\1", text)

    def pack(self, *args, code=0):
        """What the Mac sends."""
        env = {**os.environ, "PATH": f"{self.r}/bin:{os.environ['PATH']}"}
        with open(f"{paths.TOOLS}/ask-page") as f:
            text = f.read().replace("export PATH=/usr/sbin:", f"export PATH={self.r}/bin:/usr/sbin:", 1)
        os.makedirs(f"{self.r}/repo/tools", exist_ok=True)
        shutil.copytree(f"{paths.ROOT}/ask", f"{self.r}/repo/ask", dirs_exist_ok=True)
        for name in ("ask-walls", "ask-page-undo"):
            shutil.copy(f"{paths.TOOLS}/{name}", f"{self.r}/repo/tools/{name}")
        self.write("repo/tools/ask-page", text, 0o755)
        r = subprocess.run([f"{self.r}/repo/tools/ask-page", *args], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout.replace(f"export PATH={self.r}/bin:/usr/sbin:", "export PATH=/usr/sbin:") if code == 0 else r

    def run_text(self, text, code=0):
        r = subprocess.run(["/bin/bash", "-s"], input=self.moved(text), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def turn_on(self, code=0):
        if not AskPage.sent:
            AskPage.sent = self.pack(OURS)
        return self.run_text(AskPage.sent, code)

    def undo(self, code=0):
        with open(f"{paths.TOOLS}/ask-page-undo") as f:
            return self.run_text(f.read(), code)

    def serve(self):
        return json.loads(self.read("serve.json"))

    def changes(self):
        """What it asked for that changes something, since the last look."""
        lines = [l.replace(self.r, "R") for l in self.read("asked").splitlines() if not re.search(r" (show|is-\w+) ", l)]
        self.write("asked", "")
        return lines

    def is_open(self):
        now = self.serve()
        ours = now["Web"][f"{NAME}:443"]["Handlers"].pop(OURS, None)
        self.assertEqual(now, OTHERS)
        self.assertIn(ours, (None, {"Proxy": f"unix:{self.r}/run/ask/ask.sock"}))
        return bool(ours)

    def refused(self, words):
        said = self.turn_on(code=1)
        self.assertIn(words, said)
        self.assertIn("Nothing was changed", said)
        self.assertEqual(self.changes(), [])

    def test_there_twice_and_back_twice_and_the_others_stay(self):
        said = self.turn_on()
        self.assertIn("DONE", said)
        self.assertTrue(self.is_open())
        start = ["systemctl daemon-reload", "systemctl enable ask", "systemctl restart ask", OPENED]
        self.assertEqual(self.changes(), ["useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin ask", *start])
        self.assertEqual([l.replace(self.r, "") for l in self.read("owners").splitlines()],
                         ["/opt/ask root root 755", "/var/lib/ask root root 755", "/var/lib/ask/in gi ask 750", "/var/lib/ask/out ask gi 2750"])
        for name in ("ask.py", "page.html", "page.css", "page.js"):
            with open(f"{paths.ROOT}/ask/{name}") as f:
                self.assertEqual(self.read(f"opt/ask/{name}"), f.read())
        self.assertEqual(json.loads(self.read(TOLD)), {"folder": f"{self.r}/var/lib/ask"})

        self.write("var/lib/ask/out/answers.json", "hers")
        self.assertIn("DONE", self.turn_on())
        self.assertTrue(self.is_open())
        self.assertEqual(self.changes(), [CLOSED, "systemctl stop ask", *start])  # shut while it is worked on, and open last

        self.assertIn("DONE", self.undo())
        self.assertFalse(self.is_open())
        self.assertEqual(self.changes(), [CLOSED, "systemctl disable --now ask"])
        self.assertIn("DONE", self.undo())
        self.assertEqual(self.read("var/lib/ask/out/answers.json"), "hers")
        self.assertTrue(self.there(TOLD))  # what was answered last still reaches gi
        self.assertIn("DONE", self.turn_on())
        self.assertTrue(self.is_open())
        self.assertEqual(self.read("var/lib/ask/out/answers.json"), "hers")

    def test_the_unit_has_every_wall_and_looks_before_it_starts(self):
        self.turn_on()
        unit = self.read(UNIT).replace(self.r, "").splitlines()
        with open(f"{paths.TOOLS}/ask-walls") as f:
            walls = f.read()
        listed = re.search(r"^WALLS=\((.*?)\)$", walls, re.S | re.M)[1]
        names = [w.strip('"') for w in re.findall(r'"[^"]+"|\S+', listed)]
        self.assertGreater(len(names), 25)
        for wall in names:
            self.assertIn(wall, unit)
        self.assertLess(unit.index("ExecStartPre=/usr/bin/python3 -I /opt/ask/walls.py"), unit.index("ExecStart=/usr/bin/python3 -I /opt/ask/ask.py /var/lib/ask /tmp/ask/ask.sock"))
        for line in ("User=ask", "RuntimeDirectoryMode=0700", "BindReadOnlyPaths=/var/lib/ask", "BindPaths=/run/ask:/tmp/ask /var/lib/ask/out"):
            self.assertIn(line, unit)
        self.assertIn(self.read("opt/ask/walls.py").strip(), self.moved(walls))
        subprocess.run([sys.executable, "-I", "-c", "import ast, sys; ast.parse(open(sys.argv[1]).read())", f"{self.r}/opt/ask/walls.py"], check=True)

    def test_it_stops_before_changing_anything(self):
        mine = {"Proxy": f"unix:{self.r}/run/ask/ask.sock"}
        web = lambda port, mount, to, funnel=True: json.dumps({**OTHERS, "Web": {**OTHERS["Web"], f"{NAME}:{port}": {"Handlers": {**OTHERS["Web"][f"{NAME}:{port}"]["Handlers"], mount: to}}},
                                                              "AllowFunnel": {f"{NAME}:443": True} if funnel else {}})
        for file, bad, words in (("uid", "1000\n", "needs root"), ("ask", "ask:x:5:5::/home/ask:/bin/bash\n", "another user ask"), (TOLD, "{}", "says something else"),
                                 ("opt/ask/x", "", "no user ask"), (UNIT, "[Service]\n", "isn't the page's"), ("serve.json", web(443, OURS, {"Proxy": "http://127.0.0.1:3"}), "something else at"),
                                 ("serve.json", web(443, OURS + "/", {"Proxy": "http://127.0.0.1:3"}), "something else at"), ("serve.json", web(443, "/", {"Proxy": "http://127.0.0.1:1"}, False), "isn't public"),
                                 ("serve.json", web(443, "/for-kim", mine), "another address already"), ("serve.json", web(8443, OURS, mine), "another address already")):
            with self.subTest(words):
                was = self.read(file) if self.there(file) else None
                self.write(file, bad)
                self.refused(words)
                if was is None:
                    os.remove(f"{self.r}/{file}")
                    if file.startswith("opt"):
                        os.rmdir(f"{self.r}/opt/ask")
                else:
                    self.write(file, was)
        for gone, words in (("gi", "no user gi"), ("home/gi/.local/share/gi/adapters/ask_folder.py", "doesn't know the page")):
            os.remove(f"{self.r}/{gone}")
            self.refused(words)
            self.write(gone, "")
        self.write("silent", "")
        self.turn_on(code=1)
        self.assertEqual(self.changes(), [])

    def test_a_folder_that_was_swapped_is_not_touched(self):
        self.turn_on()
        self.undo()
        self.changes()
        os.rename(f"{self.r}/var/lib/ask/out", f"{self.r}/kept")
        os.symlink(f"{self.r}/home", f"{self.r}/var/lib/ask/out")
        self.refused("isn't the page's")

    def test_whatever_is_wrong_the_path_does_not_open(self):
        self.every_wrong(again=False)

    def test_whatever_is_wrong_a_path_that_was_open_is_shut(self):
        self.every_wrong(again=True)

    def every_wrong(self, again):
        wrong = (("a-door-is-open", "", "OPEN  socket files: /run/x"), ("mine", "200\n", "without a key"), ("runs-as", "root\n", "doesn't run as ask"), ("net", "net:1\n", "this machine's network"),
                 ("proc/77/status", "Seccomp:\t0\n", "any system call"), (f"{GROUP}/memory.max", "max\n", "limits"), (f"{GROUP}/pids.max", "max\n", "limits"), ("may", "\n".join(MAY[1:]) + "\n", "gi can't"),
                 *(("may", "\n".join([*MAY, extra]) + "\n", words) for extra, words in (
                     ("ask test w /opt/ask/ask.py", "could write"), ("ask test w /var/lib/ask/in", "could write"), ("ask test w /run/ask", "another socket"), ("hermes ls /var/lib/ask/in", "hermes can look"),
                     ("hermes ls /var/lib/ask/out", "hermes can look"), ("hermes ls /run/ask/ask.sock", "hermes can look"))))
        for file, bad, words in wrong:
            with self.subTest(words, file=file):
                if again:
                    self.assertIn("DONE", self.turn_on())
                    self.assertTrue(self.is_open())
                    self.changes()
                was = self.read(file) if self.there(file) else None
                self.write(file, bad)
                said = self.turn_on(code=1)
                self.assertIn(words, said)
                self.assertIn(SAFE, said)
                self.assertFalse(self.is_open())
                self.assertNotIn(OPENED, self.changes())
                self.assertFalse(self.there("on") or self.there("enabled"))
                os.remove(f"{self.r}/{file}") if was is None else self.write(file, was)

    def test_cut_off_anywhere_it_can_be_undone_and_run_again(self):
        """Each command that changes something fails once."""
        for name in ("useradd", "install", "base64", "chmod", "mv", "systemctl"):
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                was = self.read(f"bin/{name}") if self.there(f"bin/{name}") else None
                text = self.pack(OURS)
                self.write(f"bin/{name}", "#!/bin/bash\nexit 9\n", 0o755)
                blind = name == "systemctl"  # then nobody can say that the page is off, only that its path is closed
                said = self.run_text(text, code=2 if blind else 1)
                self.assertIn("the path is closed. THE PAGE MAY STILL RUN" if blind else SAFE, said)
                self.assertFalse(self.is_open())
                os.remove(f"{self.r}/bin/{name}") if was is None else self.write(f"bin/{name}", was, 0o755)
                self.assertIn("DONE", self.undo())
                self.assertFalse(self.is_open())
                self.assertIn("DONE", self.turn_on())
                self.assertTrue(self.is_open())

    def test_an_address_that_changes_or_a_path_that_does_not_open(self):
        self.write("no-funnel", "")
        self.assertIn(SAFE, self.turn_on(code=1))
        self.assertFalse(self.is_open())
        os.remove(f"{self.r}/no-funnel")
        self.write("meddle", "")
        said = self.turn_on(code=1)
        self.assertIn("another address changed", said)
        self.assertIn('"8443"', said)  # how it was
        self.assertNotIn(OURS, self.serve()["Web"][f"{NAME}:443"]["Handlers"])
        self.assertFalse(self.there("on"))

    def test_a_path_that_does_not_close_is_said_and_the_page_stops(self):
        self.turn_on()
        self.write("stuck", "")
        self.assertIn("THE PATH MAY STILL BE OPEN", self.turn_on(code=2))
        self.assertFalse(self.there("on"))
        self.write("on", "")
        self.assertIn("didn't close", self.undo(code=1))
        self.assertFalse(self.there("on"))
        os.remove(f"{self.r}/stuck")
        self.assertIn("DONE", self.undo())
        self.assertFalse(self.is_open())

    def after(self, line, more):
        """What the Mac sends, with something that happens after a line of it."""
        text = self.pack(OURS)
        self.assertEqual(text.count(line), 1, line)
        return text.replace(line, f"{line}\n{more}\n")

    def test_a_signal_after_a_command_that_went_well(self):
        """A connection that is cut is PIPE at the next word; the cut itself is in ask_page_linux.sh, as the Mac's old bash differs there."""
        opened = '"unix:$SOCK" </dev/null >/dev/null'
        for line in (opened, "  systemctl enable ask </dev/null 2>/dev/null"):
            for signal in ("TERM", "HUP", "PIPE"):
                with self.subTest(signal, line=line):
                    r = subprocess.run(["/bin/bash", "-s"], input=self.moved(self.after(line, f"  true; kill -{signal} $$; true")), capture_output=True, text=True, timeout=60)
                    self.assertIn(SAFE, r.stderr)
                    self.assertFalse(self.is_open() or self.there("on") or self.there("enabled"))

    def test_one_at_a_time(self):
        """While one is at work a second changes nothing, and the undo doesn't say that all is off."""
        self.turn_on()
        self.changes()
        self.write("run/ask-page.lock", "")
        with open(f"{self.r}/run/ask-page.lock") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.refused("at work already")
            self.assertTrue(self.is_open())
            said = self.undo(code=1)
            self.assertIn("still at work", said)
            self.assertNotIn("DONE", said)
            self.assertFalse(self.is_open() or self.there("on"))
        self.assertIn("DONE", self.undo())

    def test_the_undo_closes_the_path_whatever_became_of_the_unit(self):
        self.turn_on()
        self.write(UNIT, "")  # as after a power cut
        said = self.undo(code=1)
        self.assertIn("has no address", said)
        self.assertIn("isn't the page's", said)
        self.assertFalse(self.is_open())
        os.remove(f"{self.r}/{UNIT}")
        os.remove(f"{self.r}/enabled")
        self.assertTrue(self.there("on"))
        self.assertIn("DONE", self.undo())  # its unit is gone, and it still ran
        self.assertFalse(self.there("on"))
        self.turn_on()
        self.write("no-systemd", "")
        self.assertNotIn("DONE", self.undo(code=1))  # nobody says that it is off
        self.assertFalse(self.is_open())

    def test_the_folder_of_the_socket_is_roots_once_it_is_there(self):
        self.turn_on()
        line = next(l for l in self.read(UNIT).replace(self.r, "").splitlines() if l.startswith("ExecStartPost="))
        self.assertTrue(line.startswith("ExecStartPost=+"))  # as root
        self.assertIn("chown root:root /run/ask && [ -S /run/ask/ask.sock ] && [ ! -L /run/ask/ask.sock ]", line)

    def test_the_undo_leaves_what_isnt_ours(self):
        self.write(UNIT, "[Service]\n")
        self.assertIn("isn't the page's", self.undo(code=1))
        self.assertEqual(self.changes(), [])
        os.remove(f"{self.r}/{UNIT}")
        self.assertIn("DONE", self.undo())  # nothing there at all
        self.assertEqual((self.changes(), self.is_open()), (["systemctl stop ask"], False))
        self.turn_on()
        self.write("clings", "")
        self.assertIn("still runs", self.undo(code=1))
        self.assertFalse(self.is_open())
        self.write("uid", "1000\n")
        self.assertIn("needs root", self.undo(code=1))

    def test_the_mac_sends_all_or_nothing(self):
        for args in ((), ("/",), ("for-sam",), ("/for sam",), ("/for-sam/x",), ("/x';reboot;'",)):
            self.assertEqual(self.pack(*args, code=1).stdout, "", args)
        self.write("unsaved", " M ask/ask.py\n")
        self.assertIn("in git", (r := self.pack(OURS, code=1)).stderr)
        self.assertEqual(r.stdout, "")
        self.write("unsaved", "")
        os.remove(f"{self.r}/repo/ask/page.js")
        whole = shutil.copytree
        shutil.copytree = lambda *a, **k: None
        self.addCleanup(setattr, shutil, "copytree", whole)
        self.assertEqual(self.pack(OURS, code=1).stdout, "")

    def test_cut_off_on_the_way_it_does_nothing(self):
        text = self.pack(OURS)
        for part in (text[:text.rindex('main "$@"')], text[:len(text) // 2], text[:300]):
            subprocess.run(["/bin/bash", "-s"], input=self.moved(part), capture_output=True, text=True)
            self.assertEqual((self.read("asked"), self.is_open()), ("", False))

    def test_it_never_takes_the_card_app_along_and_never_says_an_address(self):
        said = self.turn_on() + self.turn_on() + self.undo()
        self.assertNotRegex(said, rf"https?://|#|{re.escape(NAME)}|{OURS}")
        for name in ("ask-page", "ask-page-undo"):
            with open(f"{paths.TOOLS}/{name}") as f:
                code = [l.split(" # ")[0] for l in f if not l.lstrip().startswith("#")]
            for line in code:
                if re.search(r"tailscale (serve|funnel) -", line):
                    self.assertIn("--set-path=", line)
                    self.assertTrue("funnel --bg" in line or " off " in line, line)


def main():
    """Each test in a process of its own, four at a time: they start many programs and mostly wait."""
    names = [f"AskPage.{n}" for n in unittest.defaultTestLoader.getTestCaseNames(AskPage)]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda n: subprocess.run([sys.executable, os.path.realpath(__file__), n], capture_output=True, text=True), names))
    paths.summary(done)
    failed = [r.stdout + r.stderr for r in done if r.returncode]
    if failed:
        sys.exit("\n".join(failed))


if __name__ == "__main__":
    unittest.main() if sys.argv[1:] else main()
