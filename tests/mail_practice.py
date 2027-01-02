"""The Mail word of "Needs me" against the practice Hermes: mail_practice.mjs presses every
button with the real server code, a made-up Gmail and Todoist, and stand-ins for Herdr. No real email can be reached."""
import json
import os
import socket
import subprocess
import sys
import time
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()

import test_shapes as made

SID = "11111111-2222-3333-4444-555555555555"


def mail(mid, title, group, sender, **meta):
    return {"id": mid, "title": title, "link": f"https://mail.google.com/mail/u/0/#all/th-{mid}", "group": group, "detail": sender,
            "meta": {"sender": sender, "sent": "2000-01-04T10:00:00+00:00", "item": "", "area": "home", "ctx": "computer",
                     "deadline": None, "summary": "Made up.", "why": "", **meta}}


class MailPractice(unittest.TestCase):
    def test_every_button_does_its_work_on_the_practice_hermes(self):
        m = made.Made(self)
        scripts = f"{m.root}/.hermes/scripts"
        items = made.REVIEW_ITEMS + [
            mail("m4", "Receipt 7", "archived", "The bakery", addr="bakery@example.test", rec="archive", level="routine", type="receipt"),
            mail("m5", "Form for the school trip", "followup", "School", addr="school@example.test", rec="read", level="know", type="other")]
        gmail = {**made.GMAIL, "labels": made.GMAIL["labels"] + [{"id": "L4", "name": "Action Needed", "type": "user"}], "messages": {**made.GMAIL["messages"], "m4": {"labelIds": ["L1"], "headers": []},
                                            "m5": {"labelIds": ["INBOX"], "headers": []}}}
        with open(f"{m.root}/gmail.json", "w") as f:
            json.dump(gmail, f)
        with open(f"{m.root}-items.json", "w") as f:
            json.dump(items, f)
        r = m.run([sys.executable, "-c", f"import json, reviewlib; print(reviewlib.add('email', json.load(open({m.root + '-items.json'!r}))))"], cwd=scripts)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "6"), r.stderr)
        with open(f"{scripts}/reviewlib.py") as f:
            source = f.read()
        head, body = source.split("def one_click(url):\n", 1)  # the only call that would leave this Mac: written down instead
        with open(f"{scripts}/reviewlib.py", "w") as f:
            f.write(head + f"def one_click(url):\n    open({m.root + '/unsub.log'!r}, 'a').write(url + '\\n')\n\n\ndef _real_one_click(url):\n" + body)
        with open(f"{scripts}/gmail-triage.sh", "w") as f:
            f.write(f"#!/bin/sh\necho run >> '{m.root}/checked.log'\n")

        stand_in = f"{m.home}/.local/bin"
        terminal = {"address": "t1", "argv": ["claude", SID], "foreground": None, "labels": {}, "state": "live"}
        with open(f"{stand_in}/hc", "w") as f:
            f.write(f"""#!{sys.executable}
import json, sys, time
t = {{**json.loads({json.dumps(terminal)!r}), "created_ms": time.time() * 1000}}
if sys.argv[1] in ("ls", "get"):
    print(json.dumps({{"terminals": [t]}} if sys.argv[1] == "ls" else t))
else:
    open({m.home + "/hc.log"!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
""")
        with open(f"{stand_in}/herdr-app", "w") as f:
            f.write("""#!/bin/sh
[ "$1" = ls ] && echo '{"spaces": [{"tabs": [{"terminals": [{"terminal": "t1", "pane": "p1"}]}]}]}' || echo '{}'
""")
        for name in ("hc", "herdr-app"):
            os.chmod(f"{stand_in}/{name}", 0o755)
        env = {**m.env, "TASK_SESSION_STATE": f"{m.home}/state"}
        first = m.run([sys.executable, "-c", f"{made.TS_LOAD % (ROOT + '/bin/task-session', m.home)}\ns = ts.state(); s['main'] = {SID!r}\n"
                       f"import os; ts.STATE = {m.home + '/state'!r}; os.makedirs(ts.STATE); ts.save(s)"])
        self.assertEqual(first.returncode, 0, first.stderr)
        vault = m.json([sys.executable, "-c", f"{made.TS_LOAD.replace('ts.VAULT = %r', '# %r') % (ROOT + '/bin/task-session', '')}\nprint(json.dumps([ts.VAULT, ts.cmd_mail.TRIAGE_LOG]))"])
        self.assertTrue(vault[0].startswith(m.home), vault)  # not the real vault
        os.makedirs(os.path.dirname("/".join(vault)))
        with open("/".join(vault), "w") as f:
            f.write(f"{time.strftime('%Y-%m-%d')} 08:00 | archive | haiku | m1 | Hardware store | Your receipt\n")

        server = subprocess.Popen([sys.executable, f"{scripts}/dashboard-server.py"], env=m.env, cwd=m.root,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (server.terminate(), server.wait()))
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", m.dash), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        learned = m.run([sys.executable, "-c", "import reviewlib; print(reviewlib.LEARNED)"], cwd=scripts).stdout.strip()
        self.assertTrue(learned.startswith(m.root), learned)
        env |= {"MAIL_RULES": learned, "MAIL_PRACTICE": json.dumps({"root": m.root, "dash": m.dash, "home": m.home, "python": sys.executable,
                                                                    "taskSession": f"{ROOT}/bin/task-session"})}
        r = subprocess.run([os.environ["NODE"], f"{ROOT}/tests/mail_practice.mjs"], env=env, cwd=m.root, capture_output=True, text=True, timeout=180)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ok server away and back", r.stdout)


if __name__ == "__main__":
    unittest.main()
