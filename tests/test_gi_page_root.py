"""tools/gi-page and its undo, offline: `/home` and `/run/user` are a folder here, and Tailscale and the programs that need root or Linux are
stand-ins. It shows the order, the stops, and that the other two addresses stay. It can't show the lock itself."""
import json
import os
import socket
import subprocess
import tempfile
import unittest

from paths import TOOLS
import practice_lock

practice_lock.require()

NAME = "server.example"
PHONE = {"ID": "1", "HostName": "the phone", "OS": "android", "TailscaleIPs": ["192.0.2.7", "2001:db8::7"]}
OTHERS = {"TCP": {"443": {"HTTPS": True}, "8443": {"HTTPS": True}},
          "Web": {f"{NAME}:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:1"}}}, f"{NAME}:8443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:2"}}}},
          "AllowFunnel": {f"{NAME}:443": True}}
TAILSCALE = '''#!/usr/bin/python3
import json, os, sys
R, args = %r, sys.argv[1:]
read = lambda name: open(f"{R}/{name}").read()
def save(d): open(f"{R}/serve.json", "w").write(json.dumps(d))
open(f"{R}/asked", "a").write("tailscale " + " ".join(args) + "\\n")
if args == ["version", "--daemon"]: print("Client: 1.98.4\\n  go version: go1\\nDaemon: " + read("version"))
elif args == ["debug", "prefs"]: print(read("prefs"))
elif args == ["status", "--json"]: print(read("net.json"))
elif args == ["serve", "status", "--json"]: print(read("serve.json"))
elif args[0] == "serve" and args[-1] == "off":
    d = json.loads(read("serve.json")); port = args[1].split("=")[1]
    del d["TCP"][port], d["Web"]["server.example:" + port]; save(d)
elif args[:2] == ["serve", "--bg"]:
    d = json.loads(read("serve.json")); port = args[2].split("=")[1]
    d.setdefault("TCP", {})[port] = {"HTTPS": True}
    d.setdefault("Web", {})["server.example:" + port] = {"Handlers": {"/": {"Proxy": args[3]}}}
    if os.path.exists(f"{R}/meddle"): d["TCP"].pop("8443")
    save(d)
else: sys.exit("not a command this script may give: " + " ".join(args))
'''
STAND_INS = {
    "id": '[ "$2" = gi ] && { [ -e $R/user ] && echo 1001; exit; }\ncat $R/uid',
    "sudo": "exit $(cat $R/sudo)",
    "stat": 'cat $R/mode',
    "sleep": "exit 0",
    "pgrep": "[ -e $R/still ] && echo 77",
    "loginctl": 'echo "loginctl $*" >> $R/asked',
    "systemctl": 'echo "systemctl $*" >> $R/asked; case "$*" in *restart*) echo 403 > $R/page;; *stop*) rm -f $R/page;; esac',
    "curl": '[ -e $R/page ] && cat $R/page || { echo 000; exit 7; }',
    "runuser": 'who=$2; shift 3\ncase "$who $1" in "hermes test"|"hermes curl") [ -e $R/open ]; exit;; esac\nexec "$@"',
}


class GiPage(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.r = os.path.realpath(d.name)
        for name, body in STAND_INS.items():
            self.write(f"bin/{name}", f"#!/bin/sh\nR={self.r}\n{body}\n", 0o755)
        self.write("bin/tailscale", TAILSCALE % self.r, 0o755)
        for name, text in {"uid": "0\n", "user": "", "sudo": "1\n", "mode": "gi 700\n", "version": "1.98.4-t9e69045b2\n", "prefs": '{\n"ControlURL": "x"\n}',
                           "serve.json": json.dumps(OTHERS), "asked": "", "home/gi/.config/systemd/user/gi-page.service": "x"}.items():
            self.write(name, text)
        self.write("net.json", json.dumps({"Self": {"DNSName": f"{NAME}.", "TailscaleIPs": ["192.0.2.9"]},
                                           "Peer": {"a": PHONE, "b": {"ID": "2", "HostName": "mac", "OS": "macOS", "TailscaleIPs": ["192.0.2.8"]}, "c": {"ID": "3"}}}))
        self.settings()
        os.makedirs(f"{self.r}/run/user/1001/systemd")
        here = os.getcwd()
        os.chdir(f"{self.r}/run/user/1001/systemd")  # macOS allows a socket 104 characters
        s = socket.socket(socket.AF_UNIX)
        s.bind("private")
        self.addCleanup(s.close)
        os.chdir(here)
        self.address = f"unix:{self.r}/run/user/1001/gi-page.sock"

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(f"{self.r}/{path}"), exist_ok=True)
        with open(f"{self.r}/{path}", "w") as f:
            f.write(text)
        os.chmod(f"{self.r}/{path}", mode)

    def read(self, path):
        with open(f"{self.r}/{path}") as f:
            return f.read()

    def settings(self, address=f"https://{NAME}:8444", phones=("192.0.2.7", "2001:db8::7")):
        self.write("home/gi/.config/gi/page.json", json.dumps({"address": address, "phones": list(phones), "dashboard": 8095}))

    def text(self, name):
        with open(f"{TOOLS}/{name}") as f:
            text = f.read()
        path = "export PATH=/usr/sbin:/usr/bin:/sbin:/bin\n"
        self.assertEqual(text.count(path), 1)
        return text.replace(path, f"export PATH={self.r}/bin:/usr/bin:/bin\n").replace("/home/", f"{self.r}/home/").replace("/run/user/", f"{self.r}/run/user/")

    def run_script(self, name, code=0):
        r = subprocess.run(["/bin/bash", "-s"], input=self.text(name), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def serve(self):
        return json.loads(self.read("serve.json"))

    def changes(self):
        """What it asked for that changes something."""
        return [l for l in self.read("asked").splitlines() if not l.endswith(("--daemon", "prefs", "--json"))]

    def refused(self, words):
        said = self.run_script("gi-page", code=1)
        self.assertIn(words, said)
        self.assertIn("Nothing was changed", said)
        self.assertEqual(self.changes(), [])

    def test_there_twice_and_back_twice_and_the_others_stay(self):
        said = self.run_script("gi-page")
        self.assertIn("'the phone' (android)", said)
        self.assertIn(f"DONE. On that phone, with Tailscale on: https://{NAME}:8444", said)
        now = self.serve()
        self.assertEqual(now["TCP"].pop("8444"), {"HTTPS": True})
        self.assertEqual(now["Web"].pop(f"{NAME}:8444"), {"Handlers": {"/": {"Proxy": self.address}}})
        self.assertEqual(now, OTHERS)  # the public one too, and nothing new is public
        self.assertEqual(self.changes(), ["loginctl enable-linger gi", "systemctl --user daemon-reload", "systemctl --user enable gi-page",
                                          "systemctl --user restart gi-page", f"tailscale serve --bg --https=8444 {self.address}"])
        self.write("asked", "")
        self.assertIn("DONE", self.run_script("gi-page"))
        self.assertFalse([l for l in self.changes() if l.startswith("tailscale")])

        self.write("asked", "")
        self.assertIn("DONE", self.run_script("gi-page-undo"))
        self.assertEqual(self.serve(), OTHERS)
        self.assertEqual(self.changes(), ["tailscale serve --https=8444 off", "systemctl --user stop gi-page", "loginctl disable-linger gi"])
        self.assertIn("had no address", self.run_script("gi-page-undo"))
        self.assertIn("DONE", self.run_script("gi-page"))

    def test_it_stops_before_changing_anything(self):
        for file, bad, words in (("uid", "1000\n", "needs root"), ("sudo", "0\n", "without a password"), ("version", "1.99.0-t1\n", "isn't 1.98.4"),
                                 ("prefs", "{}", "don't read"), ("prefs", '{"ControlURL": "x", "OperatorUser": "hermes"}', "has an operator")):
            with self.subTest(words):
                was = self.read(file)
                self.write(file, bad)
                self.refused(words)
                self.write(file, was)
        for changes, words in (({"address": f"https://{NAME}:8443"}, "not this server"), ({"address": "https://other.example:8444"}, "not this server"), ({"phones": []}, "no phone"),
                               ({"phones": ["192.0.2.9"]}, "not one device"), ({"phones": ["192.0.2.7", "192.0.2.8"]}, "not one device"), ({"phones": ["192.0.2.7", "192.0.2.99"]}, "not one device")):
            with self.subTest(changes):
                self.settings(**changes)
                self.refused(words)
        self.settings()
        for ours in ({"TCP": {"8444": {"TCPForward": "127.0.0.1:1"}}}, {"TCP": {"8444": {"HTTPS": True}}, "Web": {f"{NAME}:8444": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:3"}}}}},
                     {"TCP": {"8444": {"HTTPS": True}}, "Web": {f"{NAME}:8444": {"Handlers": {"/": {"Proxy": self.address}}}}, "AllowFunnel": {f"{NAME}:8444": True}}):
            with self.subTest(ours):
                self.write("serve.json", json.dumps(ours))
                self.refused("used for something else")
        self.write("serve.json", json.dumps(OTHERS))
        for gone, words in (("home/gi/.config/systemd/user/gi-page.service", "isn't installed"), ("home/gi/.config/gi/page.json", "no page.json"), ("user", "no user gi")):
            os.remove(f"{self.r}/{gone}")
            self.refused(words)
            self.write(gone, "x")

    def test_a_lock_that_does_not_hold_gets_no_address(self):
        for file, text, words in (("open", "", "hermes can reach"), ("mode", "gi 755\n", "open to others")):
            with self.subTest(words):
                was = self.read(file) if os.path.exists(f"{self.r}/{file}") else None
                self.write(file, text)
                self.assertIn(words, self.run_script("gi-page", code=1))
                self.assertEqual(self.serve(), OTHERS)
                os.remove(f"{self.r}/{file}") if was is None else self.write(file, was)
        self.write("bin/systemctl", f"#!/bin/sh\necho 200 > {self.r}/page\n", 0o755)  # A page that lets root in, who isn't the phone
        self.assertIn("doesn't answer as it should (200)", self.run_script("gi-page", code=1))
        self.assertEqual(self.serve(), OTHERS)

    def test_it_says_so_if_another_address_changed(self):
        self.write("meddle", "")
        said = self.run_script("gi-page", code=1)
        self.assertIn("another address changed", said)
        self.assertIn('"8443"', said)  # how it was

    def test_the_undo_leaves_what_isnt_ours_and_works_without_gi(self):
        other = {"TCP": {"8444": {"TCPForward": "127.0.0.1:1"}}}
        self.write("serve.json", json.dumps(other))
        self.assertIn("something else", self.run_script("gi-page-undo", code=1))
        self.assertEqual((self.serve(), self.changes()), (other, []))
        self.write("serve.json", json.dumps(OTHERS))
        os.remove(f"{self.r}/user")
        self.assertIn("DONE", self.run_script("gi-page-undo"))
        self.write("user", "")
        self.write("still", "")
        self.assertIn("still runs", self.run_script("gi-page-undo", code=1))

    def test_cut_off_on_the_way_it_does_nothing(self):
        for name in ("gi-page", "gi-page-undo"):
            text = self.text(name)
            subprocess.run(["/bin/bash", "-s"], input=text[:text.rindex('main "$@"')], capture_output=True, text=True)
            self.assertEqual(self.read("asked"), "")

    def test_never_public(self):
        for name in ("gi-page", "gi-page-undo"):
            for line in self.text(name).splitlines():
                self.assertNotIn("funnel", line.split("#")[0])


if __name__ == "__main__":
    unittest.main()
