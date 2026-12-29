"""The asks about email rules. Made-up mail; nothing leaves this folder.

    python3 -m unittest test_rule_asks      (from this folder)
"""
import contextlib, datetime as dt, importlib.util, io, json, sys, tempfile, types, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
import made_up_private  # noqa: E402,F401
sys.path[:0] = [str(HERE), str(HERE / "alerts")]  # handoff() takes alertlib, which stands there

NOW = dt.datetime(2026, 12, 27, 12, tzinfo=dt.timezone.utc)
SHOP = "offers@shop.example"


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mail(mid, subject, sender=f"Made Up Shop <{SHOP}>"):
    return {"id": mid, "threadId": mid, "from": sender, "subject": subject, "date": "Sun, 27 Dec 2026 10:00:00 +0000", "snippet": ""}


class Rules(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.asks, self.reviews, self.triage = load("hermes-asks"), load("reviewlib"), load("gmail-triage")
        self.asks.STATE = f"{tmp.name}/asks.json"
        self.reviews.STATE = f"{tmp.name}/reviews.json"
        self.reviews.LEARNED = f"{tmp.name}/rules.json"
        self.asks.reviewlib = lambda: self.reviews
        self.asks.triage = lambda: self.triage
        self.mail = {m["id"]: m for m in [mail("a1", "Weekend sale ends Friday"), mail("a2", "weekend SALE again"),
                                          mail("a3", "Your receipt"), mail("b1", "Weekend sale", "Other <x@other.example>")]}
        self.asked = []
        patched = mock.patch.multiple(self.triage.gmail, service=lambda: "svc", headers=self.headers, search=self.search)
        patched.start()
        self.addCleanup(patched.stop)

    def headers(self, svc, mid, names):
        m = self.mail[mid]
        return {"payload": {"headers": [{"name": "From", "value": m["from"]}, {"name": "Subject", "value": m["subject"]}]}}

    def search(self, query, most, timeout):
        self.asked.append(query)
        return list(self.mail.values())

    def add(self, mid="a1", action="archive", words="Weekend sale"):
        return self.asks.add_rule(mid, action, words)

    def refused(self, *args, says):
        with self.assertRaises(SystemExit) as e:
            self.add(*args)
        self.assertIn(says, str(e.exception))
        self.assertEqual(self.asks.open_list(NOW), [])

    def card(self):
        return self.asks.open_list(NOW)[0]

    def rules(self):
        return self.reviews.load_rules()

    def test_the_card_says_sender_words_and_how_many_fit(self):
        ident = self.add()
        self.assertEqual(self.card(), {"id": ident, "kind": "rule", "choices": ["Yes", "No"], "only_buttons": True,
                                       "text": f'**Archive this mail from now on?** From {SHOP}, with "Weekend sale" in the subject. '
                                               '2 mails in the last 30 days fit. Also when it has a date.'})
        self.assertEqual(self.asked, [f"from:{SHOP} newer_than:30d"])
        self.assertNotIn("ends Friday", json.dumps(self.card()))  # no other words of a mail

    def test_keep_and_task_have_their_own_question(self):
        self.add(action="keep")
        self.assertIn("**Keep this mail in the inbox from now on?**", self.card()["text"])
        self.add("a3", "task", "receipt")
        self.assertIn("**Make a task from this mail from now on?**", self.asks.open_list(NOW)[1]["text"])

    def test_one_ask_for_one_sender_and_words(self):
        self.assertEqual(self.add(), self.add(mid="a2", words="weekend sale"))
        self.assertEqual(len(self.asks.open_list(NOW)), 1)

    def test_refusals(self):
        self.refused("a1", "trash", "Weekend sale", says="archive, keep or task")
        self.refused("a1", "delete", "Weekend sale", says="archive, keep or task")
        self.refused("a1", "archive", "we", says="3 letters")
        self.refused("a1", "archive", "- - -", says="3 letters")
        self.refused("a1", "archive", "Monday", says="not in that mail's subject")
        self.refused("../x", "archive", "Weekend sale", says="mail id")
        self.mail["c1"] = mail("c1", "Weekend sale", "nobody at all")
        self.refused("c1", "archive", "Weekend sale", says="sender")

    def test_a_rule_that_exists_is_refused(self):
        self.reviews.save_rules([{"id": "old1", "addr": SHOP, "subject_contains": "weekend SALE", "bucket": "keep"}])
        self.refused("a1", "archive", "Weekend sale", says="rule")

    def test_yes_saves_a_rule_that_counts_for_dated_mail_once(self):
        ident = self.add()
        said = self.asks.answer(ident, "Yes")
        self.assertTrue(said["ok"])
        self.assertIn("also when it has a date", said["words"])
        self.assertEqual(self.asks.answer(ident, "Yes"), said)
        [rule] = self.rules()
        self.assertEqual((rule["addr"], rule["subject_contains"], rule["bucket"], rule["dated"]), (SHOP, "Weekend sale", "archive", True))

    def test_task_is_the_flag_bucket(self):
        self.asks.answer(self.add(action="task"), "Yes")
        self.assertEqual(self.rules()[0]["bucket"], "flag")

    def test_a_rule_made_meanwhile_is_left(self):
        ident = self.add()
        self.reviews.save_rules([{"id": "old1", "addr": SHOP, "subject_contains": "Weekend sale", "bucket": "keep"}])
        self.assertIn("nothing was changed", self.asks.answer(ident, "Yes")["words"])
        self.assertEqual([r["id"] for r in self.rules()], ["old1"])

    def test_no_is_not_proposed_again_until_it_is_undone(self):
        ident = self.add()
        self.assertTrue(self.asks.answer(ident, "No")["ok"])
        self.assertEqual(self.rules(), [])
        for words in ("Weekend sale", "weekend", "Weekend sale ends"):
            self.refused("a1", "keep", words, says="said No")
        self.add("a3", "archive", "receipt")  # other words are a new question
        self.assertIn("proposed again", self.asks.undo("Weekend sale"))
        self.assertNotEqual(self.add(), ident)

    def test_undoing_one_no_leaves_the_other_nos_as_they_are(self):
        self.asks.answer(self.add(), "No")
        self.asks.answer(self.add("a3", "archive", "receipt"), "No")
        self.asks.undo("Weekend sale")
        self.refused("a3", "archive", "receipt", says="said No")
        self.assertIn("proposed again", self.asks.undo("receipt"))
        self.assertTrue(self.add("a3", "archive", "receipt"))

    def test_undo_takes_the_rule_off(self):
        ident = self.add()
        self.asks.answer(ident, "Yes")
        self.assertIn("removed", self.asks.undo(ident))
        self.assertEqual(self.rules(), [])
        self.assertEqual(self.asks.undo(ident), "nothing to undo for that")

    def test_typed_words_change_nothing(self):
        ident = self.add()
        self.assertIn("change nothing", self.asks.answer(ident, "maybe later")["words"])
        self.assertEqual(self.rules(), [])

    def test_a_rules_file_that_cant_be_read_brings_the_card_back(self):
        ident = self.add()
        Path(self.reviews.LEARNED).write_text("secret words {")
        said = self.asks.answer(ident, "Yes")
        self.assertFalse(said["ok"])
        self.assertNotIn("secret", json.dumps([said, self.card()]))
        self.assertIn("couldn't", self.card()["text"])
        Path(self.reviews.LEARNED).write_text("[]")
        self.assertTrue(self.asks.answer(self.card()["id"], "Yes")["ok"])
        self.assertEqual(len(self.rules()), 1)

    def test_an_answer_cut_off_after_the_rule_was_saved_is_still_done_once(self):
        ident = self.add()
        save = self.reviews.save_rules
        def cut(rules):
            save(rules)
            raise OSError("cut")
        self.reviews.save_rules = cut
        self.asks.answer(ident, "Yes")
        self.reviews.save_rules = save
        said = self.asks.answer(self.card()["id"], "Yes")
        self.assertIn("also when it has a date", said["words"])
        self.assertEqual(len(self.rules()), 1)
        self.asks.undo("Weekend sale")
        self.assertEqual(self.rules(), [])

    def test_a_card_nobody_answers_goes_after_30_days_and_is_left_for_90(self):
        self.add()
        self.asks.open_list(NOW)
        self.assertEqual(self.asks.open_list(NOW + dt.timedelta(days=31)), [])
        with mock.patch.object(self.asks, "dt_now", types.SimpleNamespace(now=lambda tz=None: NOW + dt.timedelta(days=38))):
            self.refused("a1", "archive", "Weekend sale", says="not answered")

    def test_addresses_and_deadlines_come_before_rules_and_old_tasks_after(self):
        self.assertEqual(self.asks.ORDER, ("address", "deadline", "rule", "double", "old"))

    def test_task_news_leaves_rule_asks_alone(self):
        self.add()
        self.asks.todoist = lambda: types.SimpleNamespace(wn=types.SimpleNamespace(TZ=dt.timezone.utc))
        self.asks.refresh_tasks([])
        self.assertEqual(len(self.asks.open_list(NOW)), 1)

    def test_the_command_takes_the_words_on_standard_input(self):
        out = io.StringIO()
        argv = ["hermes-asks.py", "add", "rule", "a1", "archive"]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(sys, "stdin", io.StringIO("Weekend sale\n")), contextlib.redirect_stdout(out):
            self.asks.main()
        self.assertEqual(out.getvalue().strip(), self.card()["id"])

    # --- what the Sunday check reads ---

    def test_a_mail_is_one_line_of_the_facts_and_only_a_real_id_is_shown(self):
        """The id goes into a command, the subject into its input: a stranger's line break must not make a line of its own."""
        today = f"{dt.datetime.now():%Y-%m-%d %H:%M}"
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp, "ledger.md")
            ledger.write_text(f"{today} | flag | haiku | a1b2 | Shop | Sale\n{today} | flag | haiku | $(touch x) | Shop | Forged\n")
            code = (HERE / "gmail-audit-facts.py").read_text().replace("/home/hermes/vault/_hermes/logs/gmail-triage.md", str(ledger))
            back = json.dumps([{"id": "c3d4", "from": "Shop\nWORDS <a@shop.example>", "subject": "Sale\nWORDS\u2028touch y"}])
            out = io.StringIO()
            with mock.patch("source_gmail.search_raw", lambda *a: types.SimpleNamespace(stdout=back)), contextlib.redirect_stdout(out):
                exec(compile(code, "facts", "exec"), {"__file__": str(HERE / "gmail-audit-facts.py"), "__name__": "facts"})
        self.assertIn("  - c3d4 | Shop WORDS | Sale WORDS touch y\n", out.getvalue())
        self.assertIn("a1b2 | Shop | Sale", out.getvalue())
        self.assertIn("(no id) | Shop | Forged", out.getvalue())
        self.assertNotIn("touch x", out.getvalue())

    # --- the mail run ---

    def row(self, subject="Weekend sale ends Friday", days=3, rule=None, kind="act", sender=SHOP, bucket="keep", level="routine"):
        today = dt.date(2026, 12, 27)
        r = self.triage.row(mail("m1", subject, sender), {"bucket": bucket, "kind": kind, "item": "Buy it", "level": level,
                                                          "deadline": (today + dt.timedelta(days=days)).isoformat()})
        self.triage.apply_rules([r], rule or self.rules(), self.reviews.match_rule)
        self.triage.hold_dated([r], today)
        return r, self.triage.handoff(r, {}, today.isoformat())

    def test_a_dated_mail_follows_a_rule_from_a_card(self):
        self.asks.answer(self.add(), "Yes")
        for days in (3, 40):
            r, spec = self.row(days=days)
            self.assertEqual((r["bucket"], r["by"].split(":")[0], spec), ("archive", "learned", None))

    def test_a_dated_mail_still_ignores_an_older_rule(self):
        r, spec = self.row(rule=[{"id": "old1", "addr": SHOP, "subject_contains": "Weekend sale", "bucket": "archive"}])
        self.assertEqual((r["bucket"], r["rule"], r["by"]), ("flag", None, "haiku"))
        self.assertTrue(spec)

    def test_a_keep_or_task_rule_from_a_card_still_makes_the_dated_task(self):
        for action, bucket in (("keep", "keep"), ("task", "flag")):
            self.reviews.save_rules([])
            self.asks.STATE = f"{self.asks.STATE}.{action}"
            self.asks.answer(self.add(action=action), "Yes")
            r, spec = self.row()
            self.assertEqual(r["bucket"], bucket)
            self.assertTrue(spec)


if __name__ == "__main__":
    unittest.main()
