"""The fence round Claude: the gatekeeper for real, on this Mac only, and Claude's rules as text, as locks don't
nest. That the rules hold is tried outside the lock: `gi try claude`."""
import fcntl
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from paths import ROOT
import practice_lock

practice_lock.require()
sys.path.insert(0, ROOT)
from adapters import agent_claude, gatekeeper

SHOWS = "import os, sys; print(os.environ['HTTPS_PROXY'], sys.argv[1], flush=True); "


class Door(unittest.TestCase):
    def asks(self, words):
        """What the gatekeeper says to a program that says this, and where it went. Its one site is made up and says `hello`."""
        here, there = socket.socketpair()
        site, far = socket.socketpair()
        went = []
        with mock.patch.object(gatekeeper.socket, "create_connection", lambda to, wait: went.append(to) or site), mock.patch.object(gatekeeper.sys, "stderr"):
            t = threading.Thread(target=gatekeeper.serve, args=(there, ["api.example"]))
            t.start()
            with here, far:
                here.sendall(words)
                said = here.recv(100)
                if went:
                    here.sendall(b"hi")
                    self.assertEqual(far.recv(10), b"hi")
                    far.sendall(b"hello")
                    self.assertEqual(here.recv(10), b"hello")
            t.join(10)
            self.assertFalse(t.is_alive())
        site.close()
        return said.split(b"\r\n")[0], went

    def test_it_leads_to_the_named_site_over_https_and_nowhere_else(self):
        self.assertEqual(self.asks(b"CONNECT api.example:443 HTTP/1.1\r\nHost: x\r\n\r\n"), (b"HTTP/1.1 200 OK", [("api.example", 443)]))
        for words in (b"CONNECT example.com:443 HTTP/1.1", b"CONNECT api.example:80 HTTP/1.1", b"CONNECT api.example:22 HTTP/1.1", b"CONNECT api.example.evil.com:443 HTTP/1.1",
                      b"CONNECT x.api.example:443 HTTP/1.1", b"CONNECT api.example.:443 HTTP/1.1", b"CONNECT localhost:443 HTTP/1.1", b"CONNECT 192.0.2.21:443 HTTP/1.1", b"CONNECT [::1]:443 HTTP/1.1",
                      b"CONNECT api.example HTTP/1.1", b"CONNECT :443 HTTP/1.1", b"GET http://api.example/ HTTP/1.1", b"GET / HTTP/1.1", b"\xff\x00"):
            self.assertEqual(self.asks(words + b"\r\n\r\n"), (b"HTTP/1.1 403 Forbidden", []), words)

    def starts(self, *argv, **more):
        return subprocess.Popen([sys.executable, "-I", f"{ROOT}/adapters/gatekeeper.py", "api.example", *argv], stdout=subprocess.PIPE, text=True, start_new_session=True, **more)

    def test_the_program_gets_the_door_the_open_files_and_its_own_exit_code(self):
        with tempfile.TemporaryFile() as held:
            with self.starts(sys.executable, "-c", SHOWS + f"os.fstat({held.fileno()}); sys.exit(7)", "GATE=", pass_fds=(held.fileno(),)) as p:
                proxy, gate = p.stdout.read().split()
        self.assertEqual(p.returncode, 7)
        self.assertEqual(gate, f"GATE=localhost:{proxy.rsplit(':', 1)[1]}")

    def test_when_the_gatekeeper_dies_the_door_is_shut_and_the_lock_stays_with_the_program(self):
        with tempfile.TemporaryDirectory() as folder, open(f"{folder}/lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            with self.starts(sys.executable, "-c", SHOWS + "import time; time.sleep(60)", "GATE=", pass_fds=(held.fileno(),)) as p:
                try:
                    port = int(p.stdout.readline().split()[0].rsplit(":", 1)[1])
                    held.close()
                    socket.create_connection(("127.0.0.1", port), 5).close()
                    p.kill()
                    p.wait(10)
                    with self.assertRaises(ConnectionRefusedError):
                        socket.create_connection(("127.0.0.1", port), 5)
                    with open(f"{folder}/lock") as again, self.assertRaises(BlockingIOError):
                        fcntl.flock(again, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    os.killpg(p.pid, signal.SIGKILL)


class Claude(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = os.path.realpath(d.name)
        self.home = os.path.realpath(os.path.expanduser("~"))

    def start(self, locked=False):
        did = []
        with mock.patch.object(practice_lock, "locked", lambda: locked), mock.patch.object(agent_claude, "renew", lambda *a: did.append(a)), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k", "HTTPS_PROXY": "p", "SSH_AUTH_SOCK": "s"}):
            return agent_claude.start({"folder": self.folder}), did

    def test_it_is_started_by_the_gatekeeper_behind_the_fence_with_no_keys(self):
        (argv, env, words), renewed = self.start()
        self.assertEqual(argv[:2] + argv[3:8], [sys.executable, "-I", "api.anthropic.com", practice_lock.SANDBOX, "-D", "GATE=", "-p"])
        self.assertEqual(os.path.basename(argv[2]), "gatekeeper.py")
        self.assertEqual(renewed, [(argv[9], {k: v for k, v in env.items() if k in agent_claude.KEEP and k != "TMPDIR"} | {"TMPDIR": os.environ["TMPDIR"]})])  # the program itself, before the run
        self.assertFalse({"ANTHROPIC_API_KEY", "HTTPS_PROXY", "SSH_AUTH_SOCK"} & set(env))
        self.assertTrue(os.path.isdir(env["TMPDIR"]) and env["TMPDIR"].startswith(self.folder))

    def test_what_its_rules_let_through(self):
        profile = self.start()[0][0][8].splitlines()
        allowed = lambda what: [l for l in profile if l.startswith(f"(allow {what}")]
        self.assertEqual(allowed("network"), ['(allow network-outbound (remote tcp (param "GATE")))'])
        (writes,), (reads,), (runs,) = allowed("file-write"), allowed("file-read* "), allowed("process-exec")
        self.assertEqual(writes, "(allow file-write* " + " ".join(f'(subpath "{self.folder}/{n}")' for n in ("work", "job", "tmp")) + ' (literal "/dev/null"))')
        self.assertEqual([p for p in reads.split('"')[1::2] if not p.startswith(self.folder + "/")][:1], [f"{self.home}/.claude/dev-mods"])
        self.assertEqual(reads.count("subpath"), 4)
        self.assertEqual(reads.count("literal"), 2)  # its own program, the keychain file
        self.assertEqual(runs.count('"'), 4)
        self.assertTrue({"(deny file-write*)", "(deny network*)", "(deny process-exec*)", "(deny appleevent-send)", "(deny lsopen)", "(deny job-creation)"} <= set(profile))
        self.assertEqual(allowed("mach-lookup"), ['(allow mach-lookup (global-name "com.apple.SecurityServer"))'])
        # each of these was open once: other programs' keys, the names of all files, what is typed in a terminal, the other temp folder
        self.assertTrue({"(deny mach-lookup)", '(deny sysctl-read (sysctl-name-prefix "kern.proc"))', "(deny file-search)"} <= set(profile))
        shut = next(l for l in profile if l.startswith("(deny file-read* "))
        for what in (f'(subpath "{self.home}")', '(subpath "/private/var/tmp")', '(regex #"^/dev/tty")'):
            self.assertIn(what, shut)

    def test_locked_already_it_still_goes_by_the_gatekeeper(self):
        (argv, env, words), renewed = self.start(locked=True)
        self.assertEqual((argv[4:6][1], renewed, practice_lock.SANDBOX in argv), ("-p", [], False))

    def test_a_shut_door_or_a_broken_fence_is_no_room_and_not_the_tasks_fault(self):
        for log in ("sandbox-exec: unbound variable: x at <input string>", "sandbox-exec: execvp() of '/x/claude' failed: No such file", "Traceback (most recent call last):\n  x", "python3: can't open file '/x/gatekeeper.py'",
                    'gatekeeper: refused \'x:443\'\n{"type":"result","is_error":true,"result":"API Error: Unable to connect to API (ConnectionRefused)"}\ngatekeeper: refused \'x:443\'',
                    '{"type":"result","is_error":true,"result":"Not logged in · Please run /login"}', '{"type":"result","is_error":true,"result":"Failed to authenticate. API Error: 401"}'):
            self.assertFalse(agent_claude.ended(1, log)[0], log)
        self.assertTrue(agent_claude.ended(0, '{"type":"result","is_error":false,"result":"I could not connect the button"}\ngatekeeper: refused \'x:443\'')[0])


if __name__ == "__main__":
    unittest.main()
