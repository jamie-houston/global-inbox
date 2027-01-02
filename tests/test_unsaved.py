"""Words that are never saved: what is caught and what isn't, that every command which saves words refuses them,
and that where refusing would lose work the value is cut out. All numbers are made up here, most put together so that no line of this file looks like one."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from paths import PARTS, ROOT
import practice_lock

practice_lock.require()
import test_gi
import test_private_sessions
from core import unsaved


def check_digit(digits):
    """The number with its check digit, as a card has it."""
    return next(digits + d for d in "0123456789" if unsaved.checks(digits + d))


VISA, MASTER, AMEX = check_digit("453298104417263"), check_digit("540392817365204"), check_digit("37918264053719")
IN_FOURS = " ".join(VISA[i:i + 4] for i in range(0, 16, 4))
NUMBER = "80417" + "26395"  # An account's
SSN = "-".join(("271", "46", "8093"))
IBAN = "DE89" + "370400440532013000"
CAUGHT = {
    "card": [f"My card is {VISA}", f"card {IN_FOURS}, exp 09/27", IN_FOURS.replace(" ", "-"), f"**{MASTER}**", f"| Visa | {VISA} |", f"card={MASTER}", f"Amex {AMEX}",
             f"{AMEX[:4]} {AMEX[4:10]} {AMEX[10:]}", f"#{VISA}.", f"{IN_FOURS} 09/27 123"],
    "account": [f"account {NUMBER}", f"Account number: {NUMBER}", f"acct #{NUMBER}", f"loan no. {NUMBER}", f"The loan number is {NUMBER}.", f"| Account | {NUMBER} |", f"**Account:** {NUMBER}",
                f"**Loan number**: `{NUMBER}`", f"routing 0210{'00089'}", f"account=8041{'7263'}", f"checking account 8041 {'7263'} 95", f"account - {NUMBER}", f"- [ ] Loan Number - {NUMBER} (paid)", f"Account:\n{NUMBER}",
                f"account_number: {NUMBER}", f"Account ID {NUMBER}", f"mortgage # {NUMBER}", f"account 8041{'72'}", f"account {NUMBER} 2026-12-22", f"IBAN {IBAN}", f"pay to {IBAN[:4]} 3704 0044 0532 0130 00"],
    "tax": [f"EIN 12-{'3456789'}", f"EIN: 12{'3456789'}", f"tax ID {NUMBER[:9]}", SSN, f"her SSN is {SSN}", f"SSN {SSN.replace('-', '')}", f"Social Security number {SSN.replace('-', ' ')}"],
    "password": ["password: Hunter" + "22", "The password is Hunter" + "22", "**Password:** Hunter" + "22", "PIN: 48" + "13", "the PIN is 48" + "13", "passcode = 48" + "1322", "pwd=tr0ub4" + "dor&3",
                 "token: 9f8a7b6c" + "5d4e3f2a", "API key: a8Kd92" + "mfQ7xLp", "secret=Zx81" + "kQp20Lm", "Password: \"blue-Horse" + "-7\"", "the token is 9f8a7b6c" + "5d4e3f2a"],
    "key": ["ghp_" + "a1B2" * 9, "use sk-ant-" + "api03-" + "x9Y8" * 6, "AKIA" + "QX7RT2LM9PWZ4KDE", "-----BEGIN RSA PRIVATE" + " KEY-----"]}
ORDINARY = [
    "It costs 1,250.00 dollars", "$48,300 is left on the loan", "The loan is $250000", "a loan of 250,000", "The loan: 312000", "loan 312500 USD", "account balance 12,345.67", "Pay 199.99 by Friday",
    "2026-12-22", "Closed the account 2026-12-22", "account 20261222", "tax 2025-04-15", "loan 2026-12-22 to 2027-01-05", "at 13:45:10 on 12/22/2026", "Call 555-867-5309", "account phone (555) 867-5309",
    "+1 555 867 5309", "account 800-555-0142", "order 112-8839201-5523311", "Order #4417263958", "order number 80417263951", "tracking 1Z999AA10123456784", "1766390400", "at 1766390400123 ms",
    "b1c70000-0000-4000-8000-000000000000", "session 11111111-1111-1111-1111-111111111111", "commit 386137d", "386137 and 7505647 are commits", "d9f0c2a4e1b84c3390aa", "account ending in 1234",
    "the card ending in 1234", "Visa ...1234", "account x1234", "acct. 1234", "loan 0142", "card 4242 4242 4242 4242", "4111111111111111", "5555555555554444", "1234567890123456", VISA[:-1] + str((int(VISA[-1]) + 1) % 10),
    "The token is SHA-256", "token: sha256", "the password is wrong", "password: <pick one>", "password: $DB_PASS1", "password: ********", "token = os.environ[\"TOKEN1\"]", "password=${PASS2}", "PIN: 4-digit code",
    "the password is 12 characters", "Password: 1Password", "The secret is base64", "the token is 32 bytes long", "a password reset (56-password-reset)", "the token count was 200000", "token: {token1}", "api key: see 07-credentials", "RESEND_API_KEY: \"e2e-is-fake\"", "token: refresh_token_v2",
    "12 accounts, 340 tasks", "mac-109 and hermes-31", "t:6XGgm2vqMx9p4 and p:q-1", "account: Citi", "test 100 of 1000, 250000 tokens", "ghp_… and AKIA are beginnings", "the key is under the mat 2 doors down",
    "an EIN is 9 digits", "routing by rule 3", "192.0.2.22:8123", "macOS 25.6.0 (build 25G61)", "v2.1.0-rc.4", "https://example.com/account/80417263", "loan-term plan, 30 years"]


class Words(unittest.TestCase):
    def test_what_is_caught(self):
        self.assertGreaterEqual(sum(map(len, CAUGHT.values())), 40)
        for kind, lines in CAUGHT.items():
            for line in lines:
                with self.subTest(line=line):
                    self.assertEqual([k for k, _, _ in unsaved.find(line)], [kind])

    def test_what_is_ordinary(self):
        self.assertGreaterEqual(len(ORDINARY), 60)
        for line in ORDINARY:
            with self.subTest(line=line):
                self.assertEqual(unsaved.find(line), [])

    def test_it_says_the_kind_and_the_line_and_never_the_value(self):
        for kind, lines in CAUGHT.items():
            for line in lines:
                said = unsaved.told(f"One\n\n{line}")
                self.assertRegex(said, r"^line [34] looks like an? (card|account|tax) number\. Write the last four digits, or say where it is kept\.$" if kind in ("card", "account", "tax") else
                                 r"^line 3 looks like a (password|key)\. Say where it is kept instead\.$")
        self.assertIsNone(unsaved.told("\n".join(ORDINARY)))

    def test_the_value_is_cut_out_and_the_rest_stays(self):
        self.assertEqual(unsaved.cut(f"Paid from account {NUMBER}, all fine"), "Paid from account (looked like an account number, left out), all fine")
        self.assertEqual(unsaved.cut({"a": [f"x {VISA} y", 3, None], "b": (True, f"EIN 12{'3456789'}")}),
                         {"a": ["x (looked like a card number, left out) y", 3, None], "b": (True, "EIN (looked like a tax number, left out)")})
        key = "-----BEGIN PRIVATE" + " KEY-----\n" + "Ab3" * 20 + "\n" + "Cd4" * 20 + "\n-----END PRIVATE" + " KEY-----"
        self.assertEqual(unsaved.cut(f"It printed\n{key}\nand stopped"), "It printed\n(looked like a key, left out)\nand stopped")
        for line in [x for lines in CAUGHT.values() for x in lines]:
            once = unsaved.cut(line)
            self.assertEqual((unsaved.find(once), unsaved.cut(once)), ([], once))
        for line in ORDINARY:
            self.assertEqual(unsaved.cut(line), line)

    def test_long_words_take_no_time(self):
        began = time.monotonic()
        for text in ("account " * 20_000, "account" + " " * 100_000, "1234 " * 40_000, "password is " * 20_000, "A1" * 100_000, "-----BEGIN PRIVATE" + " KEY-----\n" * 5_000, "|" * 100_000, "4" * 100_000):
            unsaved.find(text)
        self.assertLess(time.monotonic() - began, 5)

    def test_a_key_that_never_ends_right_does_not_keep_it_busy(self):
        """In a process of its own: one pattern that hangs can't be stopped from within."""
        code = "import sys; from core import unsaved; print(len(unsaved.find(sys.stdin.read())))"
        for tail in ("a" * 200 + "!", "Ab3" * 20_000 + "!", "a b " * 10_000 + "!"):
            r = subprocess.run([sys.executable, "-c", code], input="-----BEGIN PRIVATE" + " KEY-----" + tail, capture_output=True, text=True, cwd=ROOT, timeout=10)
            self.assertEqual((r.returncode, r.stdout), (0, "1\n"), r.stderr)


def everything_in(folder):
    """{path: what is in it} of every file under this folder, links not followed."""
    out = {}
    for at, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(at, name)
            if not os.path.islink(path):
                with open(path, "rb") as f:
                    out[os.path.relpath(path, folder)] = f.read().decode(errors="replace")
    return out


BAD = f"account {NUMBER}"
# every command of `task-session`: with BAD (as `@`) wherever words, or anything else that is typed, can stand
COMMANDS = {
    "decide": [["paint", "@", "--under", "Hall", "--by", "desk", "--where", "here"], ["paint", "Red", "--under", "@", "--by", "desk", "--where", "here"], ["paint", "Red", "--instead", "Blue", "--by", "@", "--where", "here"], ["paint", "Red", "--under", "Hall", "--from", "@"]], "decided": [["paint", "@"]],
    "ask": [["paint", "@"], ["paint", "Hm?", "--looked", "@"], ["@", "Hm?"], ["paint", "Hm?", "--slug", "@"], ["paint", "Hm?", "--topic", "@"], ["paint", "Hm?", "--choice", "red", "--choice", "@"],
            ["paint", "Hm?", "--plan", "--summary", "@", "--file", "07-paint"], ["paint", "@", "--plan", "--summary", "One", "--file", "07-paint"], ["paint", "Hm?", "--plan", "--summary", "One", "--file", "@"],
            *(["paint", "Hm?", "--for", "Sam", f"--{k}", "@"] for k in ("why", "title", "group", "link"))],
    "person": [["@"], ["close", "@"]],
    "looks": [["add", "@", "--on", "2030-01-01"], ["add", "Check", "--on", "@"], ["add", "Check", "--on", "2030-01-01", "--at", "@"], ["add", "Check", "--on", "2030-01-01", "--project", "@"], ["move", "@", "--to", "2030-01-01"], ["done", "a", "@"], ["drop", "a", "@"]],
    "tell": [["@"]], "report": [["@"], ["Fine", "--result", "@"], ["Fine", "--left", "@"], ["Fine", "--left=@"]], "handed-off": [["@"], ["--held", "@"]], "reply": [["KEY", "@"], ["t:t11", "@"]], "settle": [["KEY", "@"]], "answer": [["KEY", "@"]], "talk": [["KEY", "@"]],
    "talk-task": [["t11", "@"]], "leftoff": [["t11", "@"]], "discuss": [["19abc", "--comment", "@"], ["19abc", "--comment=@"]], "open": [["t11", "--brief", "@"]],
    "topic": [["new", "Shed: @"], ["new", "Shed:", *BAD.split()], ["join", "shed", "--about", "@"], ["add", "hall", "@"], ["hall", "--result", "@"], ["@"], ["blocked", "hall", "@"], ["steps", "hall", "@"], ["order", "@"], ["join", "hall", "--step", "@"],
              ["ask", "paint", "@"], ["change", "x", "@"], ["make", "@"], ["room", "@"], ["hand-off", "@"], ["ok", "@"], ["not-right", "hall", "@"], ["result", "hall", "@"], ["result", "@", "It works"]], "captured": [["@", "paint"], ["x", "@"]], "projects-at-a-glance": [["@"]],
    **{name: [["@"]] for name in ("start", "doing", "continue", "pause", "link", "done", "not-now", "bring-back", "unattended", "again", "enough", "took", "answers", "resume", "begin", "project-of", "unsnooze")},
    "file": [["x", "@"]], "project": [["new", "Shed: @", "--area", "work"], ["new", "Shed: a roof", "--area", "@"]], "area": [["new", "@"], ["new", "Shed", "--repo", "@"]], "later": [["@", "week"]], "snooze": [["@", "day"]], "waiting": [["t11", "@"]], "plan": [["@"]], "set": [["t11", "topic", "@"]], "request": [["@", "done"]], "back": [["@"]], "answer-run": [["@"]], "room-run": [["@"]], "room-again": [["@"]], "room-see": [["@"]], "presses": [["@"], ["--tell", "@"]], "not-right": [["@", "Not so"], ["19abc", "@"]],
    **{name: [["@"]] for name in ("questions", "projects", "cards", "private", "local-page", "messages", "mail", "look", "looked", "review", "release", "topics", "reports", "handover", "main", "room", "front-desk")},  # they take no words, and refuse them all
    "personality": [["@"]], "news-look": [["@"], ["for-work", "--blob", "@"]],
    "told": [["@"], ["hall", "@"], ["hall", "Which?", "@"], ["say:x", "--not-needed", "@"], ["say:x", "--started", "@"]],
    "prompt": [["@"], ["t9", "--is", "x", "--text", "@"], ["t9", "--is", "x", "--text=@"], ["t9", "--is", "@", "--pick", "1"]],
    "board": [["--area", "@"]], "may-go": [["@"], ["--", "Paint", "@"]]}
SAVES_NOTHING = {"find": "it only looks", "stale": "it only reads", "walk": "it takes only a page's number or done", "linked": "it only reads", "snoozes": "the panel's own list of ids and times",
                 "read": "it only reads", "review-run": "its words are the program's own, and a review it doesn't know is refused", "this-computer": "it only reads this Mac's version, its sources' names and the release notes", "setting": "it takes only a listed name and one of that setting's listed words", "topic-items": "it only reads", "url": "it only makes an address, of hashed or changed ids"}


class Commands(test_private_sessions.Sessions):
    def setUp(self):
        super().setUp()
        for name in ("ssh", "hc"):
            shutil.move(f"{self.home}/.local/bin/{name}", f"{self.home}/.local/bin/{name}-real")
            self.put(f"{self.home}/.local/bin/{name}", f'#!/bin/sh\nprintf "%s " "$@" >> "$HOME/{name}.log"\nexec "$0-real" "$@"\n', 0o755)
        with open(f"{ROOT}/shapes/what-now-board.json") as f:
            shape = json.load(f)
        task = {"id": "t11", "title": "Task 11", "description": "", "topics": [], "folder": None, "project": None}
        self.board = lambda **more: self.put(f"{self.home}/board", json.dumps({**shape, "columns": {"todo": [{**task, **more}], "done": []}}))
        self.board()

    def tried(self, *args, given=""):
        r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", *args], input=given, capture_output=True, text=True, cwd=self.vault, timeout=60,
                           env={"HOME": self.home, "PATH": f"{self.home}/.local/bin:/usr/bin:/bin", "TMPDIR": self.home, "TASK_SESSION_NO_FOCUS": "1", **test_private_sessions.COMPILED})
        self.assertNotIn("Traceback", r.stderr, args)
        return r

    def nowhere(self, what):
        for path, text in everything_in(self.home).items():
            self.assertNotIn(NUMBER, text, (what, path))

    def test_every_command_refuses_and_the_number_is_nowhere(self):
        known = self.run_it("task-session", "--help").split("{", 1)[1].split("}")[0].replace("\n", "").replace(" ", "").split(",")
        self.assertEqual(sorted([*COMMANDS, *SAVES_NOTHING]), sorted(known), "a new command: add it to COMMANDS")
        key = self.ask("paint", "Red?", None)
        before = {p: t for p, t in everything_in(self.home).items() if "refused" not in p}
        calls = [(name, *(key if a == "KEY" else a.replace("@", BAD) for a in args)) for name, ways in COMMANDS.items() for args in ways]
        with ThreadPoolExecutor(6) as pool:  # none of them changes anything, so they may run beside each other
            for (name, *args), r in zip(calls, pool.map(lambda call: self.tried(*call), calls)):
                self.assertEqual(r.returncode, 1, (name, args, r.stdout, r.stderr))
                self.assertRegex(r.stderr, r"^task-session: Not saved: line 1( of --\w+)? looks like an account number\. ", (name, args))
                self.assertNotIn(NUMBER, r.stdout + r.stderr, (name, args))
        self.nowhere("all of them")
        self.assertEqual({p: t for p, t in everything_in(self.home).items() if "refused" not in p}, before)  # nor did anything else happen
        kept = [json.loads(line) for line in self.read(f"{self.home}/.local/state/gi/refused.jsonl").splitlines()]
        self.assertEqual(len(kept), sum(map(len, COMMANDS.values())))
        self.assertEqual({(e["tool"], *e["kinds"]) for e in kept}, {("task-session", "account")})
        self.assertEqual(set(kept[0]), {"at", "tool", "do", "kinds"})

    def test_the_last_four_digits_are_fine(self):
        key = self.ask("paint", "Which account, the one ending in 1234?", None)
        self.run_it("task-session", "answer", key, "Yes, account ending in 1234, $250000")
        self.run_it("task-session", "report", "Moved 1,250.00 from the account ending in 1234", "--result", "Done on 2026-12-22")
        self.assertFalse(os.path.exists(f"{self.home}/.local/state/gi/refused.jsonl"))

    def test_a_question_from_stdin(self):
        r = self.tried("ask", "paint", "-", given=f"Pay this?\n\nFrom {BAD}\n")
        self.assertEqual((r.returncode, r.stderr), (1, "task-session: Not saved: line 3 looks like an account number. Write the last four digits, or say where it is kept.\n"))
        self.nowhere("stdin")

    def test_a_plans_note(self):
        note = f"{self.vault}/areas/work/paint/09-pay.md"
        ask = ("ask", "paint", "Pay it", "--plan", "--summary", "One", "--file", "09-pay")
        self.put(note, f"---\ntype: story\n---\n\nPay it.\nFrom {BAD}\n{PARTS}\n## Session log\n\nx\n")
        r = self.tried(*ask)
        self.assertEqual((r.returncode, r.stderr), (1, "task-session: Not saved: line 6 of the note [[09-pay]] looks like an account number. Write the last four digits, or say where it is kept.\n"))
        os.remove(note)
        self.nowhere("a plan")
        self.put(note, f"Pay it.\n{PARTS}\n## Session log\n\nIt was {BAD}\n")  # the card doesn't keep the log
        self.assertEqual(self.tried(*ask).returncode, 0)
        os.remove(note)
        self.nowhere("a plan's log")

    def test_a_plan_changed_after_it_was_asked(self):
        note = f"{self.vault}/areas/work/paint/09-pay.md"
        self.put(note, "Pay it.\n" + PARTS)
        key = self.tried("ask", "paint", "Pay it", "--plan", "--summary", "One", "--file", "09-pay").stdout.split(" as ")[1].split(";")[0]
        self.put(note, f"Pay it from {BAD}, soon.\n")
        self.assertIn("the plan changed", self.tried("answer", key, "Approved").stderr)
        self.assertEqual(self.tried("answer", key, "Approved").returncode, 0)  # the card made again fits the note, though a word of it was cut
        os.remove(note)
        self.nowhere("the card made again")
        self.assertIn("(looked like an account number, left out), soon.", self.read(f"{self.home}/.local/state/gi/record.jsonl") + self.read(f"{self.home}/.local/state/gi/private.jsonl"))

    def test_a_question_in_a_note_is_taken_in_without_it(self):
        self.put(self.inbox, f"## FOR JORDY\n\n### [pay]\nPay from {BAD}, soon?\nKind: yesno\n\n**Answer:**\n\n### [paid]\nPaid?\n\n**Answer:** yes, from {BAD}, all\n\n## FROM JORDY\n")
        os.utime(self.inbox, (time.time() - 900,) * 2)
        for _ in range(2):  # the second time finds the cards there
            asked = json.loads(self.run_it("task-session", "questions"))
        self.assertIn("Pay from account (looked like an account number, left out), soon?", json.dumps(asked))
        self.nowhere("a note")
        kept = self.read(f"{self.home}/.local/state/gi/private.jsonl")
        self.assertIn("yes, from account (looked like an account number, left out), all", kept)
        self.put(self.inbox, f"## FOR JORDY\n\n### [pay]\nPay from {BAD}, soon?\nKind: yesno\n\n**Answer:**\n\n## FROM JORDY\n")  # An old copy of the note comes back
        os.utime(self.inbox, (time.time() - 900,) * 2)
        self.assertEqual(len(json.loads(self.run_it("task-session", "questions"))), len(asked))
        self.nowhere("a note that came back")

    def test_a_question_on_a_task_is_taken_in_without_it(self):
        self.board(description=f"Question: Pay from {BAD}, soon?")
        self.run_it("task-session", "questions")
        self.assertIn("soon?", self.read(f"{self.home}/.local/state/gi/private.jsonl"))
        os.remove(f"{self.home}/board")
        shutil.rmtree(f"{self.state}/", ignore_errors=True)  # what the task list itself says is kept there for a while
        self.nowhere("a task")

    def test_what_a_session_says_back_is_kept_without_it(self):
        ts = self.module()
        for private in (False, True):
            mid = ts.note_said("discuss", "Which one?", about=f"Task about {BAD}", mark="x", private=private)
            ts.note_passed(mid, "came", text=f"It is {BAD}, I think", **({"private": True} if private else {}))
        self.nowhere("what came back")
        self.assertEqual(self.read(f"{self.home}/.local/state/gi/record.jsonl").count("left out), I think"), 1)
        self.assertEqual(self.read(f"{self.home}/.local/state/gi/private.jsonl").count("left out), I think"), 1)

    def test_old_files_with_one_are_taken_in_once(self):
        """An older version, after an undo, saves what this one refuses. It must not stay stuck on that."""
        self.put(f"{self.state}/said.jsonl", json.dumps({"ev": "said", "id": "a1", "at": time.time() - 60, "kind": "discuss", "text": f"See {BAD}, ok", "by": None, "key": "t:t11", "task": "t11",
                                                         "project": None, "about": "", "mark": "x"}) + "\n")
        self.put(f"{self.state}/state.json", json.dumps({"main": None, "in_main": [], "threads": {"t:t11": [{"who": "jordy", "text": f"See {BAD}, ok", "at": time.time() - 60}]}}))
        r = self.tried("messages")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertFalse(os.path.exists(f"{self.state}/said.jsonl"))
        self.assertNotIn(NUMBER, self.read(f"{self.home}/.local/state/gi/private.jsonl"))


class Agents(test_gi.Loop):
    def read(self, path):
        with open(f"{self.home}/{path}") as f:
            return f.read()

    def nowhere(self, *but):
        for path, text in everything_in(self.home).items():
            if not any(b in path for b in but):
                self.assertNotIn(NUMBER, text, path)

    def test_every_command_of_gi_refuses(self):
        self.agent("job('ask', 'Which?')")
        self.add()
        self.worker()
        self.until(lambda: self.json("questions"))
        help_ = self.gi("--help")
        for args in (["add", BAD, "--repo", "made-up"], ["add", "x", "--repo", BAD], ["answer", "1", BAD], ["answer", "1", *BAD.split()], ["answer", "1", "it", "is", *BAD.split()],
                     ["answer", BAD, "x"], ["save", "x", "--mix", json.dumps({"name": BAD})], ["forget", BAD], ["close", BAD], ["show", BAD], ["phone", BAD], ["try", BAD], ["run", "--mix", BAD],
                     ["start", "--agent", BAD], ["queue", BAD], ["nosuch", BAD]):
            said = self.gi(*args, code=1)
            self.assertRegex(said, r"^gi: Not saved: line 1( of --\w+)? looks like an account number\. ", args)
            self.assertNotIn(NUMBER, said)
            self.assertIn(f"gi {args[0]}" if args[0] != "nosuch" else "gi", help_)
        self.nowhere()
        self.assertEqual({e["tool"] for e in map(json.loads, self.read("state/refused.jsonl").splitlines())}, {"gi"})
        self.gi("answer", "1", "the one ending in 1234")

    def test_what_an_agent_says_is_kept_without_it(self):
        self.agent(f"""
if "Answer from" not in task:
    job('report', 'I saw {BAD}, there')
    job('ask', 'Use {BAD}, yes?', '--choice', '{BAD}', '--choice', 'no')
else:
    job('end', 'done', 'Used {BAD}, all good')
""")
        self.add()
        self.worker()
        self.until(lambda: self.json("questions"))
        self.assertIn("left out), yes?", self.json("questions")[0]["text"])
        self.gi("answer", "1", "no")
        self.until(lambda: any(q["kind"] == "finished" for q in self.json("questions")))
        self.assertIn("left out), all good", self.json("questions")[0]["text"])
        self.assertIn("left out), all good", self.read("state/worker.log"))
        self.nowhere("agent.py", "job/said.jsonl", "/log")  # what the agent itself wrote, in its run's folder

    def test_a_failing_test_that_prints_one(self):
        self.set(test=f"echo 'It has {BAD}, sorry'; exit 1")
        self.agent("job('end', 'done', 'Did it')")
        self.add()
        self.worker()
        self.until(lambda: self.json("questions"))
        self.assertIn("left out), sorry", self.json("questions")[0]["text"])
        self.nowhere("config/settings.json", "/tests")


class Net(unittest.TestCase):
    def test_nothing_gets_past_the_record_itself(self):
        """Whoever writes it: the last place, for a way in that nobody thought of."""
        from core import hub, said
        with tempfile.TemporaryDirectory() as folder:
            book = said.Said(folder, "mac")
            line = {"ev": "said", "id": "a", "at": 1.0, "kind": "report", "text": f"It is {BAD}, yes"}
            book.add(line, {**line, "id": "b", "private": True})
            book.record.write({"ev": "message", "text": BAD})
            for path, text in everything_in(folder).items():
                self.assertNotIn(NUMBER, text, path)
            self.assertEqual([e["text"] for e in book.log()], ["It is account (looked like an account number, left out), yes"] * 2)
            copy = hub.Copy(folder, "hermes")  # A copy of another machine's stays as it came
            copy.keep("x", [{"n": 1, "ts": "2026-01-01T00:00:00+00:00", "machine": "hermes", "ev": "other", "text": BAD}])
            self.assertEqual(copy.events[0]["text"], BAD)

    def test_a_task_from_the_list_joins_without_it(self):
        from core import record, routes, store

        class List:
            name, ticked = "List", ()

            def read(self):
                return [{"ref": "r1", "title": f"Pay {BAD}, now", "text": f"From {BAD}, ok", "labels": ["paint"], "agent": None, "never": None, "private": None, "busy": None, "has": {}}]
        with tempfile.TemporaryDirectory() as folder:
            r = record.Record(folder, "mac")
            link = store.Link(r, List(), {"paint": {}}, routes.Routes(None, folder), lambda text: self.assertNotIn(NUMBER, text))
            link.look()
            seen = lambda: {k: v for k, v in r.state().tasks["t1"]["seen"].items() if k != "mark"}
            first = seen()
            self.assertIn("left out), ok", first["text"])
            link.look()
            self.assertEqual(seen(), first)  # what it says now is still what it said
            self.assertNotIn(NUMBER, everything_in(folder)["record.jsonl"])


for _class in (Commands, Agents):
    for _name in [n for n in dir(_class) if n.startswith("test_") and n not in vars(_class)]:
        setattr(_class, _name, None)  # only the helpers of what it is built on are wanted


if __name__ == "__main__":
    unittest.main()
