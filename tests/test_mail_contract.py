"""The contract of a mail program from outside, as for-work.md draws it: `"mail": {"run": "FULL-PATH/outlook-mail"}`. The tests here try the check
on made-up programs: nothing in this repo reads such a program yet. Your own, which reads your real mail: `python3 tests/test_mail_contract.py FULL-PATH`.
It calls `about`, `list` and one call that is none, never `do`, started and limited as a source is, and says which field of which mail is wrong, never
what stands in it."""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(1, ROOT)  # not by `paths`: on a computer without the owner's values that goes on in a locked copy, where no mail is
from core import sources  # noqa: E402

CAN = {"file", "flag", "trash", "restore"}
SNIPPET = 400
WORDS = ("id", "thread", "sender", "addr", "subject", "sent", "snippet", "link")


def call(program, name):
    """(what it printed, read as JSON, what is wrong with the call), one of them None."""
    try:
        got = sources.ask(sources.Source("mail", {"run": program}), name)
    except sources.Failed as e:  # its words are ours, none of the program's
        return None, f"{name}: {e}"
    return (got, None) if isinstance(got, dict) else (None, f"{name}: isn't an object")


def wrong(program):
    """What of the contract this program doesn't keep. No value from it is ever in these words."""
    if not os.path.isabs(program):
        return ["`run` isn't a full path"]
    about, why = call(program, "about")
    if why:
        return [why]
    found, prefix = [], about.get("link")
    if not (isinstance(prefix, str) and re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]+)?/([^\s]*/)?", prefix)):
        return ["about: `link` isn't an https address that ends with /"]
    can = about.get("can")
    if not (isinstance(can, list) and all(isinstance(c, str) and c in CAN for c in can)):
        found.append(f"about: `can` isn't a list from {', '.join(sorted(CAN))}")
    listed, why = call(program, "list")
    if why:
        return [*found, why]
    if not isinstance(listed.get("complete"), bool):
        found.append("list: `complete` isn't true or false")
    mails = listed.get("mails")
    if not isinstance(mails, list):
        return found + ["list: `mails` isn't a list"]
    ids = set()
    for n, mail in enumerate(mails, 1):
        if not isinstance(mail, dict):
            found.append(f"mail {n}: isn't an object")
            continue
        bad = [k for k in WORDS if not isinstance(mail.get(k), str)]
        found += [f"mail {n}: `{k}` isn't there as words" for k in bad]
        if "id" not in bad:
            if not mail["id"] or mail["id"] in ids:
                found.append(f"mail {n}: `id` is empty or there twice")
            ids.add(mail["id"])
        if "link" not in bad and not mail["link"].startswith(prefix):
            found.append(f"mail {n}: `link` doesn't start with the address in `about`")
        if "snippet" not in bad and len(mail["snippet"]) > SNIPPET:
            found.append(f"mail {n}: `snippet` is over {SNIPPET} characters")
        if "sent" not in bad:
            try:
                if datetime.datetime.fromisoformat(mail["sent"].replace("Z", "+00:00")).tzinfo is None:
                    raise ValueError
            except ValueError:
                found.append(f"mail {n}: `sent` isn't a time with its zone")
    _, why = call(program, "no-such-call")
    if why != "no-such-call: broken: `no-such-call` ended with 2":
        found.append("a call that is none doesn't end with 2")
    return found


ABOUT = {"link": "https://mail.example/", "can": []}
MAIL = {"id": "a1", "thread": "t1", "sender": "Garden Club", "addr": "news@garden-club.example", "subject": "This week",
        "sent": "2030-02-20T10:00:00+00:00", "snippet": "At most 400 characters.", "link": "https://mail.example/mail/a1"}


class MadeUp(unittest.TestCase):
    def program(self, about=ABOUT, mails=(MAIL,), complete=True, other=2, first=""):
        """A mail program that writes down its calls beside itself. `first`: Python it runs before it answers; `call` is the call."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        said = {"about": about, "list": {"complete": complete, "mails": mails if isinstance(mails, str) else list(mails)}}
        path = f"{folder.name}/made-up-mail"
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"#!{sys.executable}\nimport json, os, subprocess, sys, time\nsaid, call = json.loads({json.dumps(said)!r}), sys.argv[1]\n"
                    f"with open({folder.name + '/calls'!r}, 'a') as f:\n    f.write(' '.join(sys.argv[1:]) + '\\n')\n{first}\n"
                    f"if call not in said:\n    sys.exit({other})\nprint(json.dumps(said[call]))\n")
        os.chmod(path, 0o700)
        return path

    def test_the_example_keeps_it(self):
        self.assertEqual(wrong(self.program()), [])
        self.assertEqual(wrong(self.program(about={**ABOUT, "can": sorted(CAN)}, mails=[], complete=False)), [])
        self.assertEqual(wrong(self.program(mails=[{**MAIL, "sent": "2030-02-20T10:00:00Z"}])), [])

    def test_the_example_is_the_one_in_for_work(self):
        with open(f"{ROOT}/for-work.md", encoding="utf-8") as f:
            drawn = re.search(r"// outlook-mail about\n(.*?)// outlook-mail list\n(.*?)```", f.read(), re.S)
        self.assertEqual([json.loads(d) for d in drawn.groups()], [ABOUT, {"complete": True, "mails": [MAIL]}])

    def test_it_is_never_told_to_do_anything(self):
        program = self.program(about={**ABOUT, "can": sorted(CAN)})
        wrong(program)
        with open(f"{os.path.dirname(program)}/calls", encoding="utf-8") as f:
            self.assertEqual(f.read().split("\n"), ["about", "list", "no-such-call", ""])

    def test_each_rule_is_seen(self):
        for says, given in (
                ("`link` isn't an https", {"about": {**ABOUT, "link": "https://mail.example"}}),
                ("`link` isn't an https", {"about": {**ABOUT, "link": "file:///x/"}}),
                ("`link` isn't an https", {"about": {**ABOUT, "link": "https:///"}}),
                ("`link` isn't an https", {"about": {**ABOUT, "link": ABOUT["link"][:-1] + "@other.example/"}}),
                ("about: isn't an object", {"about": []}),
                ("`can`", {"about": {**ABOUT, "can": ["send"]}}),
                ("`can`", {"about": {"link": ABOUT["link"]}}),
                ("`complete`", {"complete": "yes"}),
                ("`mails` isn't a list", {"mails": "none"}),
                ("mail 1: isn't an object", {"mails": ["a1"]}),
                *((f"`{k}` isn't there", {"mails": [{n: v for n, v in MAIL.items() if n != k}]}) for k in MAIL),
                ("`id` is empty", {"mails": [{**MAIL, "id": ""}]}),
                ("mail 2: `id` is empty or there twice", {"mails": [MAIL, MAIL]}),
                ("doesn't start with", {"mails": [{**MAIL, "link": "https://mail.example.other.example/a1"}]}),
                ("over 400", {"mails": [{**MAIL, "snippet": "a" * 401}]}),
                ("with its zone", {"mails": [{**MAIL, "sent": "2030-02-20T10:00:00"}]}),
                ("about: broken", {"first": "if call == 'about': sys.exit(1)"}),
                ("list: not signed in", {"first": "if call == 'list': sys.exit(4)"}),
                ("list: broken: what `list` gave isn't JSON", {"first": "if call == 'list': print('[' * 100000); sys.exit()"}),
                ("doesn't end with 2", {"other": 0}),
                ("doesn't end with 2", {"other": 1})):
            with self.subTest(says=says):
                found = wrong(self.program(**given))
                self.assertEqual(len(found), 1, found)
                self.assertIn(says, found[0])

    def test_one_that_goes_on_and_on_is_stopped_with_all_it_started(self):
        program = self.program(first="if call == 'list':\n    c = subprocess.Popen(['/bin/sleep', '60'])\n"
                                     "    open(os.path.dirname(sys.argv[0]) + '/child', 'w').write(str(c.pid))\n    time.sleep(60)")
        with mock.patch.object(sources, "PATIENCE", 2):
            self.assertEqual(wrong(program), ["list: no answer in 2 seconds"])
        with open(f"{os.path.dirname(program)}/child", encoding="utf-8") as f:
            child = int(f.read())
        for _ in range(50):
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)
        os.kill(child, 9)
        self.fail("what it started is still at work")

    def test_one_that_says_too_much_is_stopped_at_once(self):
        began = time.monotonic()
        with mock.patch.object(sources, "MOST", 1000):
            found = wrong(self.program(first="if call == 'list':\n    print('a' * 100_000, flush=True)\n    time.sleep(20)"))
        self.assertEqual(found, ["list: broken: it said too much"])
        self.assertLess(time.monotonic() - began, 15)

    def test_one_that_others_can_change_is_not_run(self):
        program = self.program()
        os.chmod(program, 0o722)
        self.assertIn("others can write to it", " ".join(wrong(program)))
        self.assertFalse(os.path.exists(f"{os.path.dirname(program)}/calls"))

    def test_nothing_of_the_mail_is_said(self):
        """Typed as its user types it: neither in what it finds wrong, nor by the program itself, nor in a traceback."""
        secret = "Zebra appointment"
        loud = f"print({secret!r}, file=sys.stderr)\n"
        for given in ({"mails": [{**MAIL, "id": "", "subject": 1, "sender": secret, "link": secret, "sent": secret, "snippet": secret * 40}]},
                      {"mails": [{**MAIL, "sender": {secret: secret}, "id": [secret]}, secret]}, {"mails": secret}, {"about": {"link": secret, "can": [secret]}},
                      {"first": f"if call == 'list': print({secret!r}); sys.exit()"}, {"first": f"if call == 'list': raise ValueError({secret!r})"}):
            with self.subTest(given=sorted(given)):
                r = typed(self.program(**{**given, "first": loud + given.get("first", "")}))
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertTrue(r.stdout.strip())
                self.assertEqual(r.stderr, "")
                self.assertNotIn("Zebra", r.stdout)

    def test_a_full_path_only(self):
        self.assertEqual(wrong("outlook-mail"), ["`run` isn't a full path"])
        for short in ("outlook-mail", "./outlook-mail"):
            r = typed(short)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (1, "`run` isn't a full path\n", ""))

    def test_the_users_own_run_doesnt_go_by_paths(self):
        """On a computer without the owner's values `paths` goes on in a locked copy with an empty home, and no mail is there."""
        with tempfile.TemporaryDirectory() as copy:
            shutil.copytree(f"{ROOT}/core", f"{copy}/core")
            os.mkdir(f"{copy}/tests")
            here = shutil.copy(os.path.abspath(__file__), f"{copy}/tests")
            with open(f"{copy}/tests/paths.py", "w", encoding="utf-8") as f:
                f.write("raise SystemExit('went by paths')\n")
            r = typed(self.program(), here)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "It keeps the contract.\n", ""))

    def test_one_that_keeps_it_hears_so(self):
        r = typed(self.program())
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "It keeps the contract.\n", ""))


def typed(program, here=os.path.abspath(__file__)):
    return subprocess.run([sys.executable, here, program], capture_output=True, text=True)


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith(("-", "MadeUp")):  # those are unittest's: one test of the ones above
        found = wrong(sys.argv[1])
        print("\n".join(found) or "It keeps the contract.")
        sys.exit(1 if found else 0)
    unittest.main()
