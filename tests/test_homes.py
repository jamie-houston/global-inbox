"""One home for every fact.

This fails when a second home for a fact appears: a new state file, a new kind of entry in an old one, a screen that works a state out or
words it itself, or a Mac and a phone that say different things of the same answer or card. The lists below are what there is today. A new
row needs one line that says what fact it is, and whether it is that fact's home or a copy (and how the copy is made again).

DEBTS are the second copies we know of, with the chunk of an earlier story that takes each away. That list only gets shorter.
`python3 tests/test_homes.py print` prints what the code has now.

What it can't see: a file whose name is put together at run time or has no .json/.jsonl/.log ending, a key of a file other than the Mac's
record and state.json, and notes in the vault."""
import ast
import json
import os
import re
import sys
import time
import unittest
import unittest.mock

from paths import ROOT
import practice_lock
import test_seams

FOLDERS = (*test_seams.FOLDERS, "ask", "room")

# --- every state file the code names: the fact, and `home` or `copy` -----------------------------------------------------------------------

FILES = {
    # the owner's own values (tools/at_home.py)
    "at-home.json": "home: the notes' folder, the owner's name and the like, outside the code; the owner writes it",
    "at_home.json": "copy: `at-home.json` as `install mac` put it into a numbered copy",
    "commit.json": "copy: a numbered copy's own note of its commit, made from its tag (`note_commits`); what is left once the repo starts anew",
    "added.json": "home: of a shared job on this Mac, the repo and commit it came from, what was answered and its files' hashes (`adapters/shared_mac.py`)",
    "newer.json": "home: of a shared job on this Mac, that the repo has a newer version and whether it was left (`adapters/shared_mac.py`)",
    "source.json": "home: of a shared job's folder on this Mac, which job the results in it are of, also after it was taken off (`adapters/shared_mac.py`)",
    "shared-job.json": "copy: the example of a `job.json` from `shapes/`, laid beside the copy that a session makes of a job to share (`adapters/own_job_mac.py`)",
    "job.json": "copy: what a shared job says of itself, read from its repo (`core/shared.py`)",
    "test_seconds.json": "copy: each test file's usual seconds, in the repo, for splitting a run over machines",
    "walk.json": "home: how far the walk-through of a new install has come (`commands/cmd_settings.py`), read by its screen",
    "desk-told.json": "home: what the front desk was told of an untaken answer or a stopped session, so none is told twice",
    # the Mac's record and what lies beside it
    "record.jsonl": "home: questions, answers, reports, messages, topics, tasks of `gi`",
    "private.jsonl": "home: the words of private cards and messages, which stay out of the record",
    "refused.jsonl": "home: how often words were refused, without the words",
    "skipped.json": "home: which broken record lines were already told of",
    "held.json": "copy: which tasks a session has, written by `task-session` for `gi`'s worker at each look",
    "split.json": "home: where the hub's record was split off (`core/hub.py`)",
    "heard.json": "home: what the other machine last said (`core/hub.py`)",
    "phone-pictures.json": "copy: the phone's picture of each topic and project, made again from the record and the notes at the next look (`core/snapshots.py`); on the hub, what that machine sent",
    "phone-projects.json": "copy: the projects the phone may show, worked out by `task-session` from the notes",
    "keys.json": "home: which browsers of this Mac may see its page, as hashes, and that page's own secret (`core/local_page.py`)",
    "covered.json": "copy: what turned private, for that page, found again at its next look at the topics",
    "presses.json": "home: which presses on that page were saved in the last week, by the name the page gave each, so one sent twice counts once",
    # `task-session`'s own, on the Mac
    "state.json": "home: the front desk's id, its tasks, put-offs (the Mac); the alert runner's own (Hermes)",
    "sessions.json": "home: who a session is, written by its start hook",
    "projects-cache.json": "copy: tasks, projects and session facts, read again from their sources",
    "on_task.json": "home: which session was started on which task",
    "looked.json": "home: since when a session works or waits, until that is written down",
    "looks-try.json": "home: the dated looks being typed to the front desk, so ones that may have been typed aren't typed again each minute",
    "asked.jsonl": "old: questions asked before the record had them",
    "said.jsonl": "old: what was said before the record had it; written for an undo",
    "topics.jsonl": "old: topics before the record had them; written for an undo",
    "task-session-state.json": "copy: state.json as it was before an install, to check the undo",
    "settings.json": "settings: of `gi`, and of other programs read by it",
    # `gi`
    "mixes.json": "old: saved views before views.json, read once",
    "views.json": "home: the saved views",
    "buttons.json": "home: the order of the buttons at the left of Overview (`core/strip.py`)",
    "ask.json": "settings: the folder shared with Dana's page",
    "page.json": "settings: the phone page's address and phones",
    "worker.log": "log: `gi`'s worker",
    "alone.json": "home: of lookups that start by themselves, since when they are on, the Claude that passed `gi try`, the day the fences held and the day they stopped; how many ran is counted from the record",
    "alone.log": "log: their timer",
    # Dana's page
    "questions.json": "copy: the questions for Dana's page, written by `gi` from the record",
    "answers.json": "home: what was answered on Dana's page, until `gi` takes it in",
    # Hermes
    "answer-question.log": "log: the answering job",
    "answers.jsonl": "home: Hermes's answers to questions",
    "asks.json": "home: what Hermes asked and what it did about it",
    "behind-since.json": "home: alert, since when the vault copy is behind",
    "owed.json": "home: alert, behind copies still to be told as caught up",
    "calendar-enrich.json": "home: which events were already filled in",
    "jobs.about.json": "home: the words for each job that runs by itself (Hermes)",
    "jobs.about.home.json": "home: those of the private jobs, in the vault; the install joins them in (Hermes)",
    "model-prices.json": "copy: what each model costs, read again from its provider each day (Hermes)",
    "usage_audit.jsonl": "home: what each run of a job used, written by Hermes, another program",
    "capture-fast-deferred.json": "home: captures that wait for another try",
    "cleanup-proposals.json": "home: clean-ups proposed and not yet answered",
    "config.json": "home: alert switches set on the dashboard (also another program's settings)",
    "daily.json": "home: alert, spending per day",
    "family-requests.json": "home: which request became which task",
    "gmail-learned-rules.json": "home: the mail rules learned from picks",
    "gmail-triage.json": "home: which mails were already sorted",
    "ha-push.log": "log: pushes sent",
    "global-inbox-monthly-review.log": "log: the monthly review's runs",
    "global-inbox-speed-look.log": "log: the speed look's runs",
    "global-inbox-stale-look.log": "log: the weekly look's runs",
    "heartbeat.log": "log: that the jobs run",
    "history.log": "log: alerts raised",
    "jobs.json": "not ours: Hermes's cron jobs",
    "executions.db": "not ours: Hermes's record of its runs, only read",
    "made.json": "home: what install.sh made on this Mac, and whether the timer that looks for a newer version is among it",
    "news.json": "home: what each look saw, whether it is paused, how often it looks and what was put off; of a look for news also which session a yes started",
    "settings-seen.json": "home: which settings and built-in defaults were seen, so what an update brings is told once; no value of the owner's",
    "walk.json": "home: the page the walk-through of a first install is on; gone once it ended",
    "known.json": "home: alert, devices already known",
    "lead-edits.jsonl": "home: start-by dates moved by hand",
    "mac-check.json": "copy: what the Mac sees, sent for the nightly comparison",
    "nightly-comparison.json": "home: differences the nightly comparison has told of",
    "nightly-comparison.log": "log: the nightly comparison",
    "nudges.json": "home: today's nudges and the held and 08:00 queues",
    "nudges.log": "log: nudges",
    "picks.jsonl": "log: what was picked on review cards",
    "whole-runs.jsonl": "log: each passed whole run with its files' seconds; only counted from",
    "github-runs.jsonl": "log: each run that was to go to GitHub's Macs, where it ran and why; only counted from",
    "private.json": "settings: Hermes's ids and accounts",
    "rank.json": "home: what the ranking last saw",
    "reviews.json": "home: what was decided about each alert",
    "reviews.log": "log: alert reviews",
    "room.json": "home: the room's address and sign-in day",
    "settings-told.json": "home: alert, settings already told of",
    "settled-cards.log": "log: review cards settled",
    "snooze.json": "home: what is put off, tasks and mail",
    "put-off.json": "home: put-off presses Hermes hasn't got yet, and what the two last agreed",
    "snooze-said.json": "home: when each put-off was last said, so the later of two presses counts",
    "task-titles.json": "copy: alert tasks' titles, from Todoist",
    "tasks.json": "home: which alert has which task",
    "told.json": "home: cards a push already covered",
    "gi-waits.json": "copy: what waits for the user, written by `gi` on Hermes for the alert",
    "unavailable.json": "home: alert, what was unavailable",
    "needs-me.json": "settings: of the screen that lists what waits",
    "sent.json": "home: words sent to the dashboard's capture, with their id",
    "claude-limits-latest.json": "not ours: the plan's limits, kept by Herdr's usage plugin",
    "history.jsonl": "not ours: Antigravity's",
    "hooks.json": "not ours: Antigravity's",
    "mcp_config.json": "not ours: Antigravity's",
    "auth.json": "not ours: Codex's sign-in, looked for in a run's work so it isn't committed",
    "trend.jsonl": "home: cost per day",
    "rules.json": "copy: the mail rules, in a rehearsal",
    "board.json": "copy: a made-up board for a rehearsal",
    "ls.json": "copy: a made-up `hc ls` for a rehearsal",
    "gmail.json": "made up: practice Hermes",
    "calendar.json": "made up: practice Hermes",
    "lists.json": "made up: practice Hermes",
    "todoist.json": "made up: practice Hermes",
    "asked.log": "made up: practice Hermes",
    "unknown.log": "made up: practice Hermes",
    "writes.log": "made up: practice Hermes",
    "asks.log": "log: the old task-asks panel",
    "global-inbox-check.log": "log: the nightly check",
    "global-inbox-cost.log": "log: the cost job",
    "sessions.db": "not ours: Devin writes it, and it is only read",
    "jsconfig.json": "not ours: Herdr writes it",
    "tsconfig.json": "not ours: Herdr writes it",
    "11111111-1111-1111-1111-111111111111.jsonl": "made up: the install's trial session",
}

# --- the kinds of entry in the two files that hold state on the Mac -------------------------------------------------------------------------

LINES = {  # `ev` of a line in the record, on either machine
    "message": "a task, question, answer or report of `gi`",
    "said": "what the user or a session said", "passed": "what became of it (see MARKS)",
    "card": "a question was asked", "card_end": "how it ended", "snooze": "a card was put off",
    "dated": "a look promised for a day: added, told, moved, ended (`core/looks.py`); a topic's day and words stay on its topic",
    "topic": "a topic and what happened to it", "session": "which session is on what, at each look",
    "view": "copy: the phone's picture, only for a side that is an older number (`core/snapshots.py`)", "moved": "where `gi old-pictures` took one out", "cover": "a thing turned private since the phone got it",
    "started": "a run began", "ended": "and ended", "worker": "`gi`'s worker", "seen": "what a task list said of a task",
    "told": "a line was written back to that list", "tick": "and ticked there", "closed": "a task closed", "stop": "`gi stop`",
    "refused": "an answer wasn't used", "forward": "an answer given for the other machine", "skipped": "the other machine skipped a line",
    "phone": "what goes to the phone", "press": "a press on the phone's page", "taken": "what this machine did with it",
    "claim": "a machine is at a press", "heard": "the other machine visited", "guest": "Dana's page",
    "words": "a press's words, in the private file",
}
MARKS = ("held", "over", "closed", "written", "nothing", "sent", "came", "taken", "failed", "desk", "stands")  # `how` of a `passed` line
STATE_KEYS = {  # of the Mac's state.json
    "main": "the front desk's session", "in_main": "tasks the desk holds", "wrapped": "the desk ended its day",
    "snoozed": "copy: of Hermes's list of what is put off, made again at each read of the board; `a:` is at home here",
    "panel_snoozed": "what the old Tasks panel sent last, to see what it changed", "later": "inbox questions put off",
    "handover": "a desk handing over", "answers": "old: held answers, for an undo", "begun": "old: moved to the record",
}

# --- the second copies we know of. Only take rows out --------------------------------------------------------------------------------------

DEBTS = (
    # (what is kept twice, what takes it away, the rows above that are the second copy)
    ("a story's own `status:` beside its topic (in the vault: no test can see it)", "the front desk, item 4 of the review", ()),
    ("the front desk's note repeats sessions, order of work and what waits (in the vault: no test can see it)", "a later part of that work", ()),
    ("\"doing\" is read by the label alone on Hermes, with sessions too on the Mac", "nothing: left alone, no harm seen", ()),
    ("sessions.json and the record's `session` lines both say what a session is on", "nothing: left alone, they haven't disagreed", ("line session",)),
    ("whether a reply is still to come: `talks.talked` (Talks) and `said.turns` (cards) each work it out", "no part takes it away yet", ()),
)

# --- who may look at the marks of an answer or a card ---------------------------------------------------------------------------------------

HOMES = ("core/answers.py", "core/record.py", "core/said.py")  # where a state is worked out from its lines
PLACES = ("bin/", "commands/", "core/", "adapters/")
PY_MARKS = ("over", "held", "sent", "dealt")
# Functions outside the homes that look at a mark today: to decide what to DO, or (talks, topics) as that fact's own home. None words an answer's state.
LOOKERS = {
    "adapters/mail_dashboard.py": ("at",),  # when an email was sent, for the list's order: no answer's mark
    "bin/gi": ("forward",),
    "bin/task-session": ("blocks_over", "came_back", "messages",
                         "takes_work", "topic_blocked",
                         "waiting_reports", "written"),
    "commands/cmd_cards.py": ("answered_questions", "passed_on", "took", "untaken"),
    "commands/cmd_decisions.py": ("decided",),
    "commands/cmd_mail.py": ("discuss",),
    "commands/cmd_moves.py": ("back_cards", "shown", "take_held", "unsent_asks"),
    "commands/cmd_say.py": ("next_for_a_run", "sent_waits", "told", "topic_change"),
    "commands/cmd_views.py": ("write_stands",),
    "commands/cmd_news.py": ("news_start",),
    "commands/cmd_person.py": ("ask_person",),
    "core/buttons.py": ("task",),
    "core/guest.py": ("look",),
    "core/reviews.py": ("waits",),
    "core/talks.py": ("talked",),
    "core/topics.py": ("glance", "handed_waits", "holds", "listed"),
}
# (file, function) that has a sentence right behind a look at a mark, about something else than where an answer stands
WORDED = {("bin/gi", "forward")}  # why an answer can't be passed on
JS_READS = {}  # `m.over`, `m.held`, `m.sent`, `m.dealt` (also `msg`, `message`, `answer`) in a screen: none today
# A sentence of `answers.stands`, or a label as a text of its own, or a table from state to label, outside their two files: {file: how often}
WORDS_ELSEWHERE = {}
LABELS = ("not picked up yet", "handed over", "no answer yet", "no answer came", "ended, no answer", "no reply yet")
# `ev` of a line that isn't in the record: `task-session`'s log of questions, and a word `core/hub.py` answers with
NOT_RECORD = ("new", "add", "done", "reopen", "other")


def code():
    """(path, its code without comments) for every file with code."""
    was, test_seams.FOLDERS = test_seams.FOLDERS, FOLDERS
    try:
        return [(p, test_seams.code_of(f"{ROOT}/{p}")) for p in test_seams.files(ROOT)]
    finally:
        test_seams.FOLDERS = was


def read(path):
    with open(f"{ROOT}/{path}", encoding="utf-8") as f:
        return f.read()


def tree(path, text):
    """The Python file parsed, or None for one in another language."""
    return ast.parse(read(path)) if path.endswith(".py") or re.match(r"#!.*python", read(path)) else None


def constant(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def key_read(node):
    """(the dict, the key) of `x["key"]` or `x.get("key")`, else (None, None)."""
    if isinstance(node, ast.Subscript):
        return node.value, constant(node.slice)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("get", "pop", "setdefault") and node.args:
        return node.func.value, constant(node.args[0])
    return None, None


def state_files(sources):
    found = {}
    for path, text in sources:
        for name in re.findall(r"""(?<=["'`/}])([A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:json|jsonl|db|sqlite|tsv|csv|log))(?=["'`])""", text):
            found.setdefault(name, set()).add(path)
    return found


def line_kinds(sources):
    found = {}
    for path, text in sources:
        if path.startswith(PLACES):
            names = re.findall(r"""["']ev["']: *["']([a-z_]+)["']|\bev=["']([a-z_]+)["']""", text)
            if path == "core/record.py":
                names += re.findall(r"def (?:fits|on)_([a-z_]+)\(", text)
            for name in (n for group in names for n in ([group] if isinstance(group, str) else group) if n):
                found.setdefault(name, set()).add(path)
    helpers = ("its_topic", "link", "page", "plan", "plans", "result", "talk", "topics")  # `on_…` of `core/record.py` that are no line
    return {n: where for n, where in found.items() if n not in (*helpers, *NOT_RECORD)}


def marks(sources):
    from core import said
    found = set(said.FLAGS) | set(said.DEALT)
    for path, text in sources:
        found |= set(re.findall(r"""\bpassed_line\([^,()]*(?:\([^()]*\)|\[[^\]]*\])?[^,()]*, *["']([a-z_]+)["']""", text))
        if path == "core/said.py":
            for one, many in re.findall(r"""e\["how"\] (?:== "([a-z]+)"|in \(([^)]*)\))""", text):
                found |= {one} if one else set(re.findall(r'"([a-z]+)"', many))
    return found


def state_keys(sources):
    """The keys of state.json that `task-session` reads or writes: on `state()` and on a name that was given `state()`."""
    parsed = [tree(*s) for s in sources if s[0] == "bin/task-session" or s[0].startswith("commands/")]
    called = lambda n, name: isinstance(n, ast.Call) and name in (getattr(n.func, "id", ""), getattr(n.func, "attr", ""))  # `ts.state()` in `commands/`
    loads = lambda n: called(n, "state")
    found = set()
    for f in (n for t in parsed for n in ast.walk(t) if isinstance(n, ast.FunctionDef)):
        names = {t.id for a in ast.walk(f) if isinstance(a, ast.Assign) and loads(a.value) for t in a.targets if isinstance(t, ast.Name)}
        names |= {w.optional_vars.elts[0].id for w in ast.walk(f) if isinstance(w, ast.withitem) and called(w.context_expr, "put_kept")
                  and isinstance(w.optional_vars, ast.Tuple)}
        for node in ast.walk(f):
            base, key = key_read(node)
            if key and (loads(base) or isinstance(base, ast.Name) and base.id in names):
                found.add(key)
    return found


def looks(node):
    """Does this read a mark of an answer, or ask whether a card has one?"""
    if key_read(node)[1] in PY_MARKS and not isinstance(getattr(node, "ctx", None), (ast.Store, ast.Del)):
        return True
    return isinstance(node, ast.Compare) and constant(node.left) in ("answer", *PY_MARKS) and isinstance(node.ops[0], (ast.In, ast.NotIn))


def lookers(sources):
    """{file: the functions that look at a mark of an answer, or whether a card has one}, in `PLACES` outside the homes."""
    found = {}
    for path, text in sources:
        parsed = path.startswith(PLACES) and path not in HOMES and tree(path, text)
        if not parsed:
            continue

        def walk(node, inside):
            if isinstance(node, ast.FunctionDef):
                inside = node.name
            if looks(node):
                found.setdefault(path, set()).add(inside)
            for child in ast.iter_child_nodes(node):
                walk(child, inside)
        walk(parsed, "<top>")
    return found


def worded(sources):
    """{(file, function)} where a mark or a state is turned into a sentence on the spot, also in a function on LOOKERS. A screen's is called "screen"."""
    found = set()
    for path, text in sources:
        if path.endswith((".js", ".mjs")):
            if path.startswith(("core/", "screens/")) and re.search(
                    r"""(?:\.(?:over|held|sent|dealt)|\bstate *===? *["'](?:saved|held|sent|arrived|answered|ended|dealt)["']) *\? *(["'`])\w[^"'`]* [^"'`]*\1""", text):
                found.add((path, "screen"))
            continue
        parsed = path.startswith(PLACES) and path not in HOMES and tree(path, text)
        for f in (n for n in ast.walk(parsed) if isinstance(n, ast.FunctionDef)) if parsed else ():
            for node in (n for n in ast.walk(f) if isinstance(n, (ast.If, ast.IfExp)) and any(map(looks, ast.walk(n.test)))):
                branches = [node.body, node.orelse] if isinstance(node, ast.IfExp) else [*node.body, *node.orelse]
                if any(" " in (constant(c) or "").strip() for b in branches for c in ast.walk(b)):
                    found.add((path, f.name))
    return found


def js_reads(sources):
    counts = {p: len(re.findall(r"\b(?:m|msg|message|answer)\??\.(?:over|held|sent|dealt)\b(?!\()", text)) for p, text in sources if p.endswith((".js", ".mjs"))}
    return {p: n for p, n in counts.items() if n}


def words_elsewhere(sources):
    from core import answers
    sentences = [s.rstrip(".") for s in (*answers.SAYS.values(), "Dealt with. Nothing was decided.")]
    labels = re.compile("[\"'`](?:" + "|".join(map(re.escape, LABELS)) + ")[.]?[\"'`]")
    found, homes = {}, ("core/answers.py", "core/view.js")
    theirs = [test_seams.code_of(f"{ROOT}/{p}") for p in homes]  # An installed copy has real files where the repo has links (`lib-view.js`)
    for path, text in sources:
        if path in homes or text in theirs:
            continue
        n = sum(text.count(s) for s in sentences) + len(labels.findall(text))
        keys = [set(re.findall(r"""(?:^|[{,]) *["']?(saved|held|sent|arrived|answered|ended|dealt)["']?: *["'`]""", block, re.M))
                for block in re.findall(r"\{[^{}]*\}", text)]
        n += sum(len(k) >= 3 for k in keys)  # A table of its own from state to label
        if n:
            found[path] = n
    return found


FIRST = ("\nA fact has one home; everything else reads it from there, or is a copy that says how it is made again.\n"
         "What to do: use the home that is already there. If this really is a new fact, or a copy that is made again from its home, "
         "add one line for it in tests/test_homes.py and say which. Don't add to DEBTS.\n")
GONE = "\nListed in tests/test_homes.py and no longer in the code. Take these out (and out of DEBTS), so they can't come back unseen: "


class Homes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = code()

    def listed(self, what, found, listed, where=None):
        new = {n: sorted(where[n]) if where else "" for n in found if n not in listed}
        self.assertFalse(new, f"\nNew {what}: {new}{FIRST}")
        gone = sorted(set(listed) - set(found))
        self.assertFalse(gone, f"{GONE}{gone}")

    def test_no_new_state_file(self):
        found = state_files(self.sources)
        self.listed("state file(s), with the code that names them", found, FILES, found)

    def test_no_new_kind_of_line_in_the_record(self):
        found = line_kinds(self.sources)
        self.listed("kind(s) of line in the record", found, LINES, found)

    def test_no_new_mark_on_a_message(self):
        self.listed("mark(s) on a message (`how` of a `passed` line): a mark is a new state, so `answers.stands` must have words for it", marks(self.sources), MARKS)

    def test_no_new_key_in_state_json(self):
        self.listed("key(s) in the Mac's state.json", state_keys(self.sources), STATE_KEYS)

    def test_the_debts_are_still_rows_and_name_what_takes_them_away(self):
        rows = {*(f"line {n}" for n in LINES), *(f"key {n}" for n in STATE_KEYS), *(f"file {n}" for n in FILES)}
        for what, takes, names in DEBTS:
            self.assertTrue(takes, what)
            self.assertFalse(set(names) - rows, f"{GONE}{sorted(set(names) - rows)}: the debt \"{what}\" is paid")

    def test_no_new_place_works_out_where_an_answer_stands(self):
        found = {(p, f) for p, names in lookers(self.sources).items() for f in names}
        listed = {(p, f) for p, names in LOOKERS.items() for f in names}
        self.assertFalse(found - listed, f"\nNew code that looks at an answer's marks itself (file, function): {sorted(found - listed)}\n"
                         "What to do: to say or show where it stands, call `answers.stands` (core/answers.py) and use its word and sentence. "
                         "Only if the function decides what to DO (send, route, close), add it to LOOKERS in tests/test_homes.py.\n")
        self.assertFalse(listed - found, f"{GONE}{sorted(listed - found)}")

    def test_no_listed_function_and_no_screen_words_a_state(self):
        self.assertEqual(worded(self.sources), WORDED, "\nA mark or state of an answer is turned into a sentence here (left: now, right: listed).\n"
                         "What to do: for where it stands, use the word and sentence of `answers.stands` (core/answers.py), and `viewRules.saidWord` for the "
                         "label. If the sentence says something else (an error, what to do), add the function to WORDED in tests/test_homes.py.\n")

    def test_no_new_screen_works_a_state_out(self):
        self.assertEqual(js_reads(self.sources), JS_READS, "\nA screen reads `.over`, `.held`, `.sent` or `.dealt` in a new place (left: now, right: listed).\n"
                         "What to do: if that is an answer's or a message's mark, don't work its state out in the screen: take `state` and `says` from the core "
                         "(`answers.stands`; `viewRules.saidWord` for the label). If it is something else, or the number went down, set it in JS_READS.\n")

    def test_no_new_words_for_a_state(self):
        self.assertEqual(words_elsewhere(self.sources), WORDS_ELSEWHERE, "\nWords for where an answer stands are written in a new place (left: now, right: listed).\n"
                         "What to do: the sentence comes from `answers.stands` (core/answers.py), the short label from `viewRules.saidWord` (core/view.js). "
                         "Use those; don't write a second set.\n")


class Catches(unittest.TestCase):
    """What the review put in by hand and saw slip by: each is a second home, in made-up code."""

    def put(self, path, text):
        with unittest.mock.patch(f"{__name__}.read", lambda p: text):
            return lookers([(path, text)]), worded([(path, text)])

    def test_a_listed_function_that_starts_to_word_a_state(self):
        for test in ('m["over"]', 'm.get("held")', '"sent" in m'):
            for body in (f'    return "Delivered to it" if {test} else ""', f'    if {test}:\n        return "Delivered to it"'):
                self.assertEqual(self.put("bin/task-session", f"#!/usr/bin/env python3\ndef shown(m):\n{body}\n")[1], {("bin/task-session", "shown")}, body)

    def test_deciding_what_to_do_is_no_wording(self):
        self.assertEqual(self.put("core/topics.py", 'def glance(m):\n    if m["over"]:\n        return "gone"\n    return "a b" if m["text"] else ""\n')[1], set())

    def test_the_phone_pages_adapter_and_a_mark_asked_with_in(self):
        self.assertEqual(self.put("adapters/x.py", 'def f(m):\n    return m["held"]\n')[0], {"adapters/x.py": {"f"}})
        self.assertEqual(self.put("core/x.py", 'def f(m):\n    return "over" in m\n')[0], {"core/x.py": {"f"}})

    def test_a_screen_that_words_a_state(self):
        for test in ("row.held", "m?.sent", 'm.state === "sent"', "x.state == 'ended'"):
            self.assertEqual(worded([("core/page.js", f'const f = (m, row, x) => {test} ? "Delivered to it" : "";')]), {("core/page.js", "screen")}, test)
        self.assertEqual(worded([("core/page.js", 'const f = (p) => p.sent ? new Date(p.sent) : "never sent";')]), set())


practice_lock.require()
from core import feed, road
from test_answers import DESK, WORKER, Scene


class SameWords(Scene):
    """One made-up answer and card, from the Mac's side and from the phone's: what goes to Hermes is read by the code its page uses."""

    def phone(self):
        self.ts.cmd_views.write_views()
        events = self.ts.book().record.refresh().events
        lines = [{**e, "n": n, "ts": events[0]["ts"], "machine": "mac"} for n, (_, e) in enumerate(sorted(road.outgoing(events, set()).items()), 1)]
        copy = unittest.mock.Mock(events=lines, machine="mac", heard={"road": road.VERSION})
        copy.state = lambda: unittest.mock.Mock(skipped=[])
        return feed.show([], copy)

    def same(self, state):
        """The one answer: its word and sentence are those of the Mac's Messages, on the phone too."""
        mac, = (m for m in json.loads(self.cmd("messages"))["messages"] if m["kind"] == "answer")
        phone, = (m for m in self.phone()["msgs"] if m["kind"] == "answer")
        self.assertEqual(mac["state"], state)
        self.assertEqual((phone["state"], phone["says"], phone["text"]), (mac["state"], mac["says"], mac["text"]),
                         "\nThe phone says something else of this answer than the Mac.\nWhat to do: both take `state` and `says` from `answers.stands`; "
                         "the phone gets them by `write_stands` (commands/cmd_views.py) and core/feed.py. Don't word it in either.\n")

    def filed(self, words="Which colour?"):
        self.ts.book().add(road.line(True))
        return self.ask(WORKER, "paint", words, "--looked", "the notes; the order goes by it")

    def test_a_card_reads_the_same_and_leaves_both_when_answered(self):
        self.ts.book().add(road.line(True))
        key = self.ask(WORKER, "paint", "Which colour?", "--looked", "the notes", "--choice", "red", "--choice", "blue")
        mac, = json.loads(self.cmd("questions"))
        phone, = self.phone()["cards"]
        for field in ("text", "choices", "recommended", "project"):
            self.assertEqual(phone[field], mac[field], f"The phone shows another {field} than the Mac for the same card.")
        self.cmd("answer", key, "blue")
        self.assertEqual((json.loads(self.cmd("questions")), self.phone()["cards"]), ([], []), "An answered card is still open on one of the two.")

    def test_an_answer_reads_the_same_from_saved_to_dealt_with(self):
        key = self.filed()
        self.cmd("answer", key, "blue")
        self.same("saved")
        self.cmd("took", key, "--nothing-decided", by=DESK)
        self.same("dealt")

    def test_an_answer_reads_the_same_when_its_session_gets_it_and_ends(self):
        self.open(WORKER)
        self.cmd("answer", self.filed(), "blue")
        self.same("sent")
        self.close(WORKER)
        self.same("ended")


def show():
    sources = code()
    print("files", sorted(state_files(sources)), "\nlines", sorted(line_kinds(sources)), "\nmarks", sorted(marks(sources)),
          "\nstate keys", sorted(state_keys(sources)), "\nlookers", {p: sorted(n) for p, n in lookers(sources).items()},
          "\njs reads", js_reads(sources), "\nwords elsewhere", words_elsewhere(sources))


if __name__ == "__main__":
    show() if sys.argv[1:] == ["print"] else unittest.main()
