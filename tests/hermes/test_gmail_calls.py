"""Which calls each script makes to Gmail, on made-up mail. The saved list in
fixtures/gmail_calls.json was written by the code as it was before the calls moved into source_gmail.py, so a difference
means a script now asks Gmail for something else, or builds another link. Nothing here leaves this file.

    python3 -m unittest test_gmail_calls            (from this folder)
    python3 test_gmail_calls.py write               save the list again, after a change that is meant
"""
import builtins, contextlib, importlib.util, io, json, os, runpy, subprocess, sys, tempfile, time, types, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
SAVED = Path(__file__).resolve().parent / "fixtures" / "gmail_calls.json"
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE / "alerts")]
import alertlib  # noqa: E402

ARCH, FLAG, BIN, URGENT, DATED, KEEP = (c * 16 for c in "abcdef")
MAIL = [
    {"id": ARCH, "threadId": ARCH, "from": "Shop <news@deals.example.test>", "subject": "Weekend sale", "date": "", "snippet": "Big sale"},
    {"id": FLAG, "threadId": "1" * 16, "from": "School <school@example.test>", "subject": "Trip form", "date": "", "snippet": "Please look"},
    {"id": BIN, "threadId": BIN, "from": "Spam <win@example.test>", "subject": "You won", "date": "", "snippet": "Claim"},
    {"id": URGENT, "threadId": URGENT, "from": "Library <desk@example.test>", "subject": "Overdue book", "date": "", "snippet": "Now"},
    {"id": DATED, "threadId": "2" * 16, "from": "City <bill@example.test>", "subject": "Water bill", "date": "", "snippet": "Pay it"},
    {"id": KEEP, "threadId": KEEP, "from": "Friend <f@example.test>", "subject": "Hello", "date": "", "snippet": "Hi"},
    {"id": "0" * 16, "threadId": "0" * 16, "from": "Bank <alert@bank.example.test>", "subject": "Security alert", "date":
     "Sat, 2 Jan 2027 11:04:00 +0000", "snippet": "A new sign-in"},
]
ANSWERS = {ARCH: ("archive", "routine", None, "info"), FLAG: ("flag", "know", None, "info"), BIN: ("keep", "routine", None, "info"),
           URGENT: ("flag", "now", None, "info"), DATED: ("flag", "know", "2099-01-20", "act"), KEEP: ("keep", "know", None, "info")}


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Gmail:
    """Stands for google_api.build_service(...).users(): every call is written down, with what it was given."""
    def __init__(self, said):
        self.said, self.labels_of, self.named = said, {}, [{"id": "INBOX", "name": "INBOX", "type": "system"},
                                                          {"id": "L1", "name": "Receipts", "type": "user"}]

    def build(self, name, version):
        self.said.append(["build", name, version])
        return types.SimpleNamespace(users=lambda: types.SimpleNamespace(
            messages=lambda: self.part("messages"), threads=lambda: self.part("threads"), labels=lambda: self.part("labels")))

    def part(self, what):
        def method(name):
            return lambda **kw: types.SimpleNamespace(execute=lambda: self.answer(what, name, kw))
        return types.SimpleNamespace(**{n: method(n) for n in ("list", "get", "modify", "trash", "untrash", "create")})

    def answer(self, what, name, kw):
        self.said.append([f"{what}.{name}", kw])
        if what == "labels":
            if name == "create":
                self.named.append({"id": "L-" + kw["body"]["name"], "name": kw["body"]["name"], "type": "user"})
                return self.named[-1]
            return {"labels": list(self.named)}
        if name == "list":
            return {"messages": [{"id": i} for i in (ARCH, URGENT, DATED)]}
        if kw["id"] == "9" * 16:
            raise Gone()
        have = self.labels_of.setdefault(kw["id"], ["INBOX"])
        if name == "modify":
            have[:] = [x for x in have if x not in kw["body"].get("removeLabelIds", [])] + kw["body"].get("addLabelIds", [])
        return {"id": kw["id"], "labelIds": list(have), "snippet": "made up", "payload": {"headers": [
            {"name": "From", "value": "A <a@example.test>"}, {"name": "Subject", "value": "Made up"},
            {"name": "List-Unsubscribe", "value": "<https://deals.example.test/u>"},
            {"name": "List-Unsubscribe-Post", "value": "List-Unsubscribe=One-Click"}]}}


class Gone(Exception):
    resp = types.SimpleNamespace(status=404)


@contextlib.contextmanager
def utc():  # the alert's "Sat 11:04" is in local time
    try:
        with mock.patch.dict(os.environ, {"TZ": "UTC"}):
            time.tzset()
            yield
    finally:
        time.tzset()


def transcript(tmp):
    said = []
    box = Gmail(said)
    real_open = builtins.open
    ledger = f"{tmp}/ledger.md"

    def opening(path, *a, **kw):
        return real_open(ledger if path == "/home/hermes/vault/_hermes/logs/gmail-triage.md" else path, *a, **kw)

    def run(argv, **kw):
        if len(argv) > 1 and argv[1] == "google_api.py":
            said.append(["run", argv[1:], os.path.basename(kw["cwd"]), kw["timeout"]])
            return types.SimpleNamespace(returncode=0, stdout=json.dumps(MAIL), stderr="")
        return types.SimpleNamespace(returncode=0, stdout='{"task_id": "T9"}\n', stderr="")  # todoist-ops.py

    fakes = {"google_api": types.SimpleNamespace(build_service=box.build)}
    with mock.patch.dict(sys.modules, fakes), mock.patch.object(subprocess, "run", run), \
            mock.patch.object(builtins, "open", opening), mock.patch.object(alertlib, "nudge", lambda *a, **k: "phone"):
        rl = load("reviewlib")
        sys.modules["reviewlib"] = rl
        gt = load("gmail-triage")
        rl.STATE, rl.CORRECTIONS, rl.LEARNED = f"{tmp}/reviews.json", f"{tmp}/corrections.md", f"{tmp}/rules.json"
        rl.sync = lambda *a, **k: "none"
        rl.one_click = lambda url: None
        rl._ledger = lambda g, item, act: said.append(["ledger", act, item["id"]])
        rl.ops = lambda *a: {"task_id": "T1"}
        rl.load_rules = lambda: [{"id": "r1"}]
        rl.match_rule = lambda rules, addr, title: {"id": "r1", "bucket": "delete"} if title == "You won" else None
        gt.STATE, gt.LEDGER = f"{tmp}/state.json", ledger
        gt.env = lambda name: "k"
        gt.haiku = lambda key, msgs, today: {m["id"]: {
            "bucket": b, "level": lv, "deadline": d, "item": "Pay the bill" if d else None, "kind": k, "area": "home", "ctx": "phone",
            "maint": None, "summary": "", "why": "", "suggest": "read", "type": "other"}
            for m in msgs for b, lv, d, k in [ANSWERS.get(m["id"].removeprefix("dated:"), ("keep", "know", None, "info"))]}
        gt.thread_links = lambda: ""
        gt.unsub_domains = lambda: ["deals.example.test"]

        def step(name, do):
            said.append(["step", name])
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    got = do()
            except (Exception, SystemExit) as e:
                got = f"{type(e).__name__}: {e}"
            if got is not None:
                said.append(["got", got])

        args = lambda **kw: types.SimpleNamespace(**{"sample": None, "apply": True, "quiet": True, "max": 60, **kw})
        step("dry run", lambda: gt.run(args(apply=False)))
        step("triage", lambda: gt.run(args()))
        said.append(["reviews", [[i["id"], i["group"], i["link"]] for i in rl.load()["email"]["items"]],
                     [[i["id"], i["link"]] for i in rl.load().get("unsub", {}).get("items", [])]])
        said.append(["ledger file", [l.split(" | ")[1:4] for l in real_open(ledger) if l[:1].isdigit()]])
        step("seed", lambda: gt.seed(args()))
        step("undo one", lambda: gt.undo(ARCH))
        step("backfill", lambda: gt.backfill(args()))
        step("labels", lambda: rl.labels([FLAG]))
        step("label on", lambda: rl.labels([FLAG], "Receipts"))
        step("label off", lambda: rl.labels([FLAG], "Receipts", False))
        for n, action in enumerate(("done", "archive", "trash", "keep", "restore", "task")):
            for group in ("followup", "archived", "delete"):
                ident = f"{n}{group[0]}".encode().hex().ljust(16, "0")
                rl.add("email", [{"id": ident, "title": "Made up", "group": group, "link": "", "meta": {}}])
                step(f"{action} {group}", lambda: rl.act("email", [ident], action)["errors"] or None)
                step(f"undo {action} {group}", lambda: rl.act("email", [ident], "undo")["errors"] or None)
        step("add", lambda: rl.add("email", [{"id": "7" * 16, "title": "Unsub", "group": "followup", "link": "", "meta": {}}]) and None)
        step("unsubscribe", lambda: rl.act("email", "7" * 16, "unsub") and None)
        rl.add("email", [{"id": "dated:" + "8" * 16, "title": "Form", "group": "dated", "link": "", "meta": {"made_task": "T1"}}])
        rl.todoist_get = lambda path: {"id": "T1", "labels": ["gmail"], "checked": True}
        step("drop", lambda: rl.act("email", ["dated:" + "8" * 16], "drop")["errors"] or None)
        rl.add("email", [{"id": "6" * 16, "title": "Gone from the inbox", "group": "followup", "link": "", "meta": {}}])
        step("handled in Gmail", lambda: gt.publish_reviews([], [], box.build("gmail", "v1").users()))

        links = load("links")
        links.STATE, links.VAULT = rl.STATE, tmp
        os.makedirs(f"{tmp}/areas", exist_ok=True)
        tasks = [{"id": "A", "content": "Kept", "labels": [], "description": "https://mail.google.com/mail/u/0/#all/" + KEEP},
                 {"id": "B", "content": "Gone", "labels": [], "description": "https://mail.google.com/mail/u/0/#all/" + "9" * 16},
                 {"id": "C", "content": "Legacy", "labels": [], "description": "https://mail.google.com/mail/u/0/#all/thread-f:255000000000000"}]
        links.load_wn = lambda: types.SimpleNamespace(key=lambda: "k", open_tasks=lambda t: tasks, LINK="x", TODOIST="x",
                                                      http=lambda url, t: {"id": "T"})
        step("links", lambda: [[f["kind"], f["ref"]] for f in links.gather()["finds"]])
        out = io.StringIO()
        said.append(["step", "fraud-emails"])
        with contextlib.redirect_stdout(out):
            runpy.run_path(str(HERE / "alerts/modules/fraud-emails.py"))
        said.append(["got", [json.loads(l) for l in out.getvalue().splitlines()][-1]])
        out = io.StringIO()
        said.append(["step", "audit"])
        with contextlib.redirect_stdout(out):
            runpy.run_path(str(HERE / "gmail-audit-facts.py"))
        said.append(["got", out.getvalue().count(" | Security alert")])
    return json.loads(json.dumps(said))


class Calls(unittest.TestCase):
    def test_every_script_asks_gmail_what_it_asked_before(self):
        with tempfile.TemporaryDirectory() as tmp, utc():
            got = transcript(tmp)
        for n, (now, before) in enumerate(zip(got, json.loads(SAVED.read_text()))):
            self.assertEqual(now, before, f"call {n}, after {[s[1] for s in got[:n] if s[0] == 'step'][-1:]}")
        self.assertEqual(len(got), len(json.loads(SAVED.read_text())))


if __name__ == "__main__":
    if sys.argv[1:2] == ["write"]:
        with tempfile.TemporaryDirectory() as tmp, utc():
            said = transcript(tmp)
        SAVED.write_text("[\n" + ",\n".join(json.dumps(s) for s in said) + "\n]\n")
    else:
        unittest.main()
