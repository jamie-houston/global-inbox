"""The contract of a mail program from outside, as for-work.md draws it: `"mail": {"run": "FULL-PATH/outlook-mail"}`. The tests here try the check
on a made-up program. Your own, which reads your real mail: `python3 tests/test_mail_contract.py FULL-PATH`. It calls `about`, `list` and one call
that is none, never `do`, and says which field of which mail is wrong, never what stands in it."""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

PATIENCE, MOST = 30, 5_000_000  # seconds and bytes one call may take, as for a source
CAN = {"file", "flag", "trash", "restore"}
SNIPPET = 400
WORDS = ("id", "thread", "sender", "addr", "subject", "sent", "snippet", "link")


def call(program, *args):
    """(exit code, what it printed as JSON or None, what is wrong with the call)"""
    env = {name: os.environ[name] for name in ("HOME", "PATH", "LANG") if name in os.environ}
    with tempfile.TemporaryFile() as out:  # stderr is dropped: it may name a mail
        try:
            code = subprocess.run([program, *args], env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL, timeout=PATIENCE).returncode
        except subprocess.TimeoutExpired:
            return None, None, [f"{args[0]}: no answer in {PATIENCE} seconds"]
        except OSError:
            return None, None, [f"{args[0]}: the program doesn't start"]
        if out.tell() > MOST:
            return code, None, [f"{args[0]}: prints more than {MOST} bytes"]
        out.seek(0)
        try:
            return code, json.loads(out.read()), []
        except ValueError:
            return code, None, []


def wrong(program):
    """What of the contract this program doesn't keep. No value from it is ever in these words."""
    if not os.path.isabs(program):
        return ["`run` isn't a full path"]
    code, about, found = call(program, "about")
    if found or code != 0 or not isinstance(about, dict):
        return found or ["about: doesn't end with 0 and an object"]
    prefix = about.get("link")
    if not (isinstance(prefix, str) and prefix.startswith("https://") and "/" in prefix[8:] and prefix.endswith("/")):
        return ["about: `link` isn't an https address that ends with /"]
    can = about.get("can")
    if not (isinstance(can, list) and all(isinstance(c, str) and c in CAN for c in can)):
        found.append(f"about: `can` isn't a list from {', '.join(sorted(CAN))}")
    code, listed, late = call(program, "list")
    if late or code != 0 or not isinstance(listed, dict):
        return found + (late or ["list: doesn't end with 0 and an object"])
    if not isinstance(listed.get("complete"), bool):
        found.append("list: `complete` isn't true or false")
    mails = listed.get("mails")
    if not isinstance(mails, list):
        return found + ["list: `mails` isn't a list"]
    ids = set()
    for n, mail in enumerate(mails):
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
                if datetime.datetime.fromisoformat(mail["sent"]).tzinfo is None:
                    raise ValueError
            except ValueError:
                found.append(f"mail {n}: `sent` isn't a time with its zone")
    code, _, late = call(program, "no-such-call")
    if late or code != 2:
        found += late or ["a call that is none doesn't end with 2"]
    return found


ABOUT = {"link": "https://mail.example/", "can": []}
MAIL = {"id": "a1", "thread": "t1", "sender": "Garden Club", "addr": "news@garden-club.example", "subject": "This week",
        "sent": "2030-02-20T10:00:00+00:00", "snippet": "At most 400 characters.", "link": "https://mail.example/mail/a1"}


class MadeUp(unittest.TestCase):
    def program(self, about=ABOUT, mails=(MAIL,), complete=True, other=2):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        said = {"about": about, "list": {"complete": complete, "mails": list(mails)}}
        path = f"{folder.name}/made-up-mail"
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"#!{sys.executable}\nimport json, sys\nsaid = json.loads({json.dumps(said)!r})\n"
                    f"if sys.argv[1] not in said:\n    sys.exit({other})\nprint(json.dumps(said[sys.argv[1]]))\n")
        os.chmod(path, 0o700)
        return path

    def test_the_example_keeps_it(self):
        self.assertEqual(wrong(self.program()), [])
        self.assertEqual(wrong(self.program(about={**ABOUT, "can": sorted(CAN)}, mails=[], complete=False)), [])

    def test_each_rule_is_seen(self):
        for says, given in (
                ("`link` isn't an https", {"about": {**ABOUT, "link": "https://mail.example"}}),
                ("`link` isn't an https", {"about": {**ABOUT, "link": "file:///x/"}}),
                ("`can`", {"about": {**ABOUT, "can": ["send"]}}),
                ("`complete`", {"complete": "yes"}),
                ("`thread`", {"mails": [{k: v for k, v in MAIL.items() if k != "thread"}]}),
                ("there twice", {"mails": [MAIL, MAIL]}),
                ("doesn't start with", {"mails": [{**MAIL, "link": "https://mail.example.other.example/a1"}]}),
                ("over 400", {"mails": [{**MAIL, "snippet": "a" * 401}]}),
                ("with its zone", {"mails": [{**MAIL, "sent": "2030-02-20T10:00:00"}]}),
                ("doesn't end with 2", {"other": 0})):
            with self.subTest(says=says):
                found = wrong(self.program(**given))
                self.assertEqual(len(found), 1, found)
                self.assertIn(says, found[0])

    def test_nothing_of_the_mail_is_said(self):
        secret = "Zebra appointment"
        found = wrong(self.program(mails=[{**MAIL, "id": "", "subject": 1, "sender": secret, "link": secret, "sent": secret, "snippet": secret * 40}]))
        self.assertTrue(found)
        self.assertNotIn("Zebra", " ".join(found))

    def test_a_full_path_only(self):
        self.assertEqual(wrong("outlook-mail"), ["`run` isn't a full path"])


if __name__ == "__main__":
    if len(sys.argv) == 2 and os.sep in sys.argv[1]:
        found = wrong(os.path.abspath(os.path.expanduser(sys.argv[1])))
        print("\n".join(found) or "It keeps the contract.")
        sys.exit(1 if found else 0)
    unittest.main()
