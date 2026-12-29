"""Mail alerts say who, what, when and what to do, on made-up mail; nothing leaves this file.

    python3 -m unittest test_alert_wording      (from this folder)
"""
import contextlib, io, json, runpy, subprocess, sys, types, unittest
from datetime import datetime
from unittest import mock

import test_reaching as tr
from test_reaching import HERE, alertlib

SENT = "Sat, 19 Dec 2026 11:04:00 " + datetime(2026, 12, 19).astimezone().strftime("%z")
GOOGLE = {"id": "m1", "threadId": "t1", "from": "Google <no-reply@accounts.example.com>", "subject": "Security alert", "date": SENT,
          "snippet": "A new sign-in on Mac OS owner@example.com We noticed a new sign-in to your Google Account. If this was you, you don&#39;t need to do anything"}
LINK = "https://mail.google.com/mail/u/0/#all/t1"


def mail(**kw):
    return {**GOOGLE, **kw}


class Fraud(tr.Base):
    def lines(self, *mails):
        out = io.StringIO()
        found = types.SimpleNamespace(returncode=0, stdout=json.dumps(list(mails)), stderr="")
        with mock.patch.object(subprocess, "run", lambda *a, **k: found), contextlib.redirect_stdout(out):
            runpy.run_path(str(HERE / "alerts/modules/fraud-emails.py"))
        return [json.loads(l) for l in out.getvalue().splitlines()]

    def test_who_what_when_what_to_do_and_the_link(self):
        d, = self.lines(GOOGLE)
        self.assertEqual(d["key"], "m1")  # the dedupe key is still the message id alone
        self.assertEqual(d["msg"], "Google: A new sign-in on Mac OS, Sat 11:04. Was it you?")
        self.assertEqual(d["title"], "Google: A new sign-in on Mac OS")
        self.assertEqual(d["url"], LINK)
        self.assertTrue(d["detail"].startswith(LINK + "\n"))
        self.assertIn("no-reply@accounts.example.com", d["detail"])

    def test_a_long_first_clause_counts_and_the_sender_is_not_said_twice(self):
        d, = self.lines(mail(snippet="You allowed Some Long App Name access to some of your Google Account data owner@example.com If not"))
        self.assertIn("Google: You allowed Some Long App Name access to some of your Google Account data, Sat", d["msg"])
        d, = self.lines(mail(**{"from": "Acme <a@example.com>"}, subject="Acme security alert: new device", snippet=""))
        self.assertTrue(d["msg"].startswith("Acme: Security alert: new device, Sat"), d["msg"])
        d, = self.lines(mail(snippet="This is a copy of an alert sent to owner@example.com"))
        self.assertTrue(d["msg"].startswith("Google: Security alert, Sat"), d["msg"])

    def test_entities_are_decoded_and_no_word_is_cut(self):
        d, = self.lines(mail(subject="Fraud alert: we didn&#39;t recognise " + "something " * 30))
        self.assertIn("didn't recognise", d["msg"])
        self.assertNotIn("&#39;", d["msg"] + d["detail"])
        self.assertIn("something…", d["msg"])
        self.assertLessEqual(len(d["msg"]), 300)

    def test_no_code_reset_link_or_account_number(self):
        d, = self.lines(
            mail(subject="Security alert: 482913 is your verification code, QXRTZ", snippet="Your code is G-771204 or 55 10 93"))
        e, = self.lines(mail(subject="Security alert for account 4111 1111 1111 1111",
                             snippet="Reset at https://bank.example.com/reset?token=abc123 or bank.example.com/r/zz9 now"))
        text = json.dumps([d["msg"], d["title"], d["detail"], e["msg"], e["title"], e["detail"].replace(LINK, "")])
        for secret in ("482913", "QXRTZ", "771204", "55 10 93", "4111", "token", "/reset", "/r/zz9"):
            self.assertNotIn(secret, text)

    def test_email_text_is_plain_text(self):
        d, = self.lines(mail(from_="x", **{"from": "-# [Bank] <a@example.com>"},
                             subject="Fraud [click](http://evil.example.com) **now** <b>@everyone\tlog\nx</b>", snippet=""))
        for bad in ("[", "](", "**", "<b>", "@everyone", "\t", "\n", "evil.example"):
            self.assertNotIn(bad, d["msg"])
        self.assertTrue(d["msg"].startswith("(Bank): "))
        self.assertNotIn("class", d)

    def test_who(self):
        for sender, name in (("Bank, Inc. <a@example.com>", "Bank, Inc."), ('"Google" <a@example.com>', "Google"),
                             ("a@example.com", "a@example.com"), ("<a@example.com>", "a@example.com"), ("", "Unknown sender")):
            self.assertEqual(alertlib.who(sender), name)

    def test_unreadable_mail_falls_back_to_sender_and_subject(self):
        d, = self.lines(mail(date="not a date", snippet="Dear Customer, view this in your browser"))
        self.assertEqual(d["msg"], "Google: Security alert. Open the email and check.")
        with mock.patch.object(alertlib, "lead", side_effect=ValueError("odd mail")):
            d, = self.lines(GOOGLE)
        self.assertEqual((d["key"], d["msg"], d["url"]), ("m1", "Google: Security alert, Sat 11:04. Open the email and check.", LINK))

    def test_runner_sends_the_news_once_and_old_keys_still_count(self):
        (self.tmp / "modules").mkdir()
        line = json.dumps({"key": "m1", "title": "Google: A new sign-in", "msg": "Google: A new sign-in, Sat 11:04. Was it you?",
                           "url": LINK, "detail": LINK + "\nSubject: Security alert"})
        (self.tmp / "modules" / "mail.py").write_text(f"# tier: alarm\nprint({line!r})\n")
        real = subprocess.run
        run = lambda cmd, **kw: real([sys.executable, cmd[1]], **kw)
        urls, tasks = [], []

        def phone(title, message, channel="Hermes", priority="normal", url=""):
            self.pushes.append((title, message))
            urls.append(url)
            return True

        with mock.patch.object(subprocess, "run", run), mock.patch.object(alertlib, "_phone", phone), \
                mock.patch.object(alertlib, "_create_task", lambda title, desc, area, p: tasks.append((title, desc)) or "T1"), \
                mock.patch.dict(sys.modules, {"reviewlib": types.SimpleNamespace(sync=lambda k: None)}):
            runpy.run_path(str(HERE / "alerts/alert-runner.py"))
            runpy.run_path(str(HERE / "alerts/alert-runner.py"))
        self.assertEqual(self.pushes, [("🔴 Google: A new sign-in", "Google: A new sign-in, Sat 11:04. Was it you?")])
        self.assertEqual(urls, [LINK])
        self.assertEqual(tasks, [("🔴 Google: A new sign-in, Sat 11:04. Was it you?", LINK + f"\nSubject: Security alert\nmail: {alertlib.ALERTS_URL}")])
        self.assertIn("\tm1\n", (self.tmp / "history.log").read_text())
        state = json.loads((self.tmp / "state.json").read_text())
        self.assertEqual(list(state["mail"]["sent"]), ["m1"])


class Triage(tr.Urgent):
    MAIL = [("u1", "482913 is your sign-in code", "now", None)]

    def test_urgent_task_and_push_say_what_happened(self):
        created = []
        done = types.SimpleNamespace(returncode=0, stdout='{"task_id": "T1"}', stderr="")
        (self.tmp / "sample.json").write_text(json.dumps([mail(id="u1", threadId="t1", subject="482913 is your sign-in code")]))
        answer = {"u1": {"bucket": "keep", "level": "now", "deadline": None, "item": None, "kind": "info", "area": "home",
                         "ctx": "phone", "maint": None, "summary": "Google saw a sign-in; code 482913 &amp; a new Mac.",
                         "why": "", "suggest": "read", "type": "other"}}
        with mock.patch.object(self.gt, "urgent_task", self.real_urgent_task), \
                mock.patch.object(self.gt, "haiku", lambda *a: answer), \
                mock.patch.object(self.gt.subprocess, "run", lambda cmd, **kw: created.append(cmd) or done), \
                mock.patch.object(alertlib, "MORNING", 0):
            self.run_triage()
        cmd, = created
        title = cmd[cmd.index("--title") + 1]
        self.assertEqual(title, "Google: Google saw a sign-in; code … & a new Mac, Sat 11:04. Was it you?")
        self.assertTrue(cmd[cmd.index("--description") + 1].startswith(LINK + "\nGmail: … is your sign-in code"))
        (head, msg, *_), = self.pushes
        self.assertTrue(head.startswith("✉️ Google: "))
        self.assertIn("Was it you?", msg)
        self.assertNotIn("482913", " ".join(cmd) + head + msg)

    test_two_tasks_one_nudge_and_nothing_twice = test_task_is_made_over_the_cap = None
    test_future_date_not_marked_act_gets_a_dated_task = None


class Cut(tr.Base):
    def test_a_held_push_is_not_cut_mid_word(self):
        for k in "abc":
            alertlib.nudge(k, k, "word " * 100)
        self.assertTrue(self.state()["held"][0]["msg"].endswith("word…"))


if __name__ == "__main__":
    unittest.main()
