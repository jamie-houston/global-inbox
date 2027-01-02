"""Who may go round each seam. A seam is the one way in to a piece: Todoist, Gmail, sessions, the
phone push. ROUND lists the files that go round one today, with how often. The list only gets shorter: a new shortcut fails here and so
fails the install, and so does a number that is higher than what is left.
`python3 tests/test_seams.py print` prints what the code does now, with line numbers."""
import io
import json
import os
import re
import sys
import tempfile
import tokenize
import unittest

from paths import ROOT

FOLDERS = ("adapters", "bin", "commands", "core", "hermes", "screens", "skills", "sources", "tools")
SKIP = (".md", ".json", ".d.ts", ".pyc", "LICENSE")  # words and data; Herdr's own files


def command(name):
    """`name` run as a command: an item of an argument list, the end of a path, or the first word of a shell command."""
    return rf"""(?<!from )["'`/]{name}["'`]|(?:^[ \t]*|[;&|(]\s*|["'`]){name} +[a-z]"""


# The shape of a Todoist project's or section's id. The real ones are in Hermes's private.json: no file writes one down.
AREA_ID = r"\b6(?:[Cfg][A-Za-z0-9]{14}|j8q6[A-Za-z0-9]{11})\b"


# Stands in for `hc` and Herdr over a copy of today's data, and copies Claude's session files into it (`tools/rehearse.py`): it asks
# `hc` what runs before the copy is made, so it can't ask through a `task-session` that isn't installed yet.
REHEARSAL = "tools/rehearse.py"

# seam -> (what going round it looks like, what to use instead, the files that are the seam)
SEAMS = {
    "todoist": (r"api\.todoist\.com|TODOIST_API_TOKEN", "todoist-ops.py to change a task, what-now.py to read them, taskstore.py for a call of its own",
                ("hermes/taskstore.py",)),
    "todoist-link": (r"app\.todoist\.com", "LINK in taskstore.py", ("hermes/taskstore.py", "adapters/capture_dashboard.py")),  # the second runs as `gi`, which can't read the first
    "todoist-areas": (AREA_ID, "taskstore.areas() and taskstore.backlog_sections()", ()),
    "hc": (command("hc") + r"|\bhc\(", "task-session", ("tools/sessions.py", REHEARSAL)),
    "herdr": (command("herdr(?:-app)?") + r"""|^import \{[^}]*\b(?:hc|terminals|agents)\b[^}]*\} from "herdr\"""", "task-session", ("tools/sessions.py", REHEARSAL)),
    "claude-files": (r"""\.claude["']?(?:/|, *["'])(?:projects|sessions)\b""", "task-session", ("tools/sessions.py", "tools/private_rules.py", REHEARSAL)),  # the middle one only names the folder, as a place that is private
    "push": (r"HA_PUSH_WEBHOOK|/api/services/notify", "ha-push", ("hermes/ha-push",)),
    # Google's own command and Python calls, its addresses, and a mail's web address (also escaped, as in a pattern)
    "gmail": (r"""mail\\?\.google\\?\.com|gmail\.googleapis\.com|googleapis\.com/auth/gmail|build_service\(\s*["']gmail"""
              r"""|(?:google_api(?:\.py)?|\bgapi)["']?,? +["']?gmail\b|["']gmail["'], *["'](?:search|get|send|reply|labels|modify)["']"""
              r"""|\.(?:messages|threads|labels|drafts)\(\)\.(?:list|get|modify|trash|untrash|send|create|delete|batch\w+)\(""",
              "source_gmail.py", ("hermes/source_gmail.py",)),
}

# seam -> {file: how often it goes round}. Lower a number or take a file out; don't add one.
ROUND = {
    "todoist": {
        "hermes/rank-restore.py": 1,
        "tools/practice_hermes.py": 2,
    },
    "todoist-link": {
        "screens/email-review/main.js": 1,
        "screens/task-list/link-todoist.js": 1,
        "screens/tasks/main.js": 1,
        "tools/practice_hermes.py": 1,
    },
    "todoist-areas": {},
    "hc": {
        "bin/front-desk": 3,
        "bin/front-desk-hook": 4,
        "bin/global-inbox": 5,  # one of them closes a session: nothing in task-session does that
        "bin/session-start-hook": 1,
        "screens/questions/engine.js": 2,
        "screens/questions/main.js": 6,
        "screens/task-asks/main.js": 8,
    },
    "herdr": {
        "bin/global-inbox": 5,
        "screens/questions/engine.js": 1,
        "screens/questions/main.js": 1,
        "screens/questions/state.js": 1,
        "screens/task-asks/main.js": 1,
        "screens/task-asks/state.js": 1,
        # Overview's line for a session stopped at a question, from Herdr's own live list: moved from the Tasks panel below, which keeps its one until it goes
        "screens/task-list/main.js": 1,
        "screens/tasks/main.js": 1,
    },
    "claude-files": {
        "bin/cost-facts": 1,
        "adapters/shared_mac.py": 1,  # reads none of them: names the folder, to say that a job which may read it reads what was said
        "bin/global-inbox": 2,
        "hermes/links.py": 1,
        "skills/token-audit/scripts/analyze.py": 1,
    },
    "push": {},
    "gmail": {
        "adapters/store_todoist.py": 1,     # spots a mail task by its link, to keep it from less trusted agents
        "commands/cmd_mail.py": 1,          # checks that a link is Gmail's before it hands it on
        "screens/task-list/mail-lib.js": 1, # the same check before the panel opens it; the old email panel's groups.js is this file
        "tools/practice_hermes.py": 3,      # the practice Gmail: it swaps out the address, checks it is gone, and reads search's argv
    },
}


def code_of(path):
    """The file with comments and docstrings blanked, so words about a seam don't count. Line numbers stay."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if path.endswith(".py") or re.match(r"#!.*python", text):
        return without_python_words(text)
    if path.endswith((".js", ".mjs")):
        text = re.sub(r"(?ms)^[ \t]*/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m[0]), text)
        return re.sub(r"(?m)(^|[ \t])//.*$", "", text)
    return re.sub(r"(?m)(^|[ \t])#.*$", "", text)


def without_python_words(text):
    lines = text.splitlines(keepends=True)
    blank, start = [], True  # start: at the start of a statement, where a lone string is a docstring
    tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    for t, after in zip(tokens, tokens[1:] + tokens[-1:]):
        if t.type == tokenize.COMMENT or (t.type == tokenize.STRING and start and after.type == tokenize.NEWLINE):
            blank.append((t.start, t.end))
        if t.type not in (tokenize.COMMENT, tokenize.NL):
            start = t.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING)
    for (r1, c1), (r2, c2) in blank:
        for r in range(r1, r2 + 1):
            line = lines[r - 1]
            a, b = (c1 if r == r1 else 0), (c2 if r == r2 else len(line.rstrip("\n")))
            lines[r - 1] = line[:a] + " " * (b - a) + line[b:]
    return "".join(lines)


def files(root):
    """Every file with code, one time. An installed copy has real files where the repo has links (`mail-lib.js`): the same words count once."""
    seen = set()
    for folder in FOLDERS:
        for at, dirs, names in os.walk(f"{root}/{folder}"):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for name in sorted(names):
                path = os.path.join(at, name)
                if name.endswith(SKIP) or name.startswith("test_") or os.path.islink(path) or path.endswith(("/email-review/groups.js", "/core/mail-lib.js")):  # links to mail-lib.js
                    continue
                if folder == "screens":
                    with open(path, "rb") as f:
                        words = f.read()
                    if words in seen:
                        continue
                    seen.add(words)
                yield os.path.relpath(path, root)


def going_round(root):
    """seam -> {file: [line numbers]} for every file that isn't the seam itself."""
    patterns = {seam: re.compile(p, re.M) for seam, (p, _, _) in SEAMS.items()}
    found = {seam: {} for seam in SEAMS}
    for name in sorted(files(root)):
        code = code_of(f"{root}/{name}")
        for seam, pattern in patterns.items():
            at = [code.count("\n", 0, m.end()) + 1 for m in pattern.finditer(code)]
            if at and name not in SEAMS[seam][2]:
                found[seam][name] = at
    return found


def wrong(found, listed):
    """What to say about every difference between the code and the list."""
    out = []
    for seam, (_, instead, _) in SEAMS.items():
        for name in sorted({*found[seam], *listed[seam]}):
            at, allowed = found[seam].get(name, []), listed[seam].get(name, 0)
            if len(at) > allowed:
                out.append(f"{name} goes round the seam `{seam}` {len(at)} times, {allowed} allowed (lines {', '.join(map(str, at))}). Use {instead}.")
            elif len(at) < allowed:
                out.append(f"{name} goes round the seam `{seam}` only {len(at)} times now: lower its {allowed} in tests/test_seams.py.")
    return out


class Seams(unittest.TestCase):
    def test_the_phones_page_names_no_receiver(self):
        """Who gets a message, and its name, are in one adapter."""
        with open(f"{ROOT}/bin/gi", encoding="utf-8") as f:
            gi = f.read()
        texts = {"gi's page part": gi[gi.index("\ndef page("):gi.index("\ndef for_phone(")]}
        for name in ("page.py", "page.js", "page.html"):
            with open(f"{ROOT}/core/{name}", encoding="utf-8") as f:
                texts[name] = f.read()
        for name, text in texts.items():
            self.assertIsNone(re.search("(?i)hermes|todoist", text), name)

    def test_nobody_new_goes_round_a_seam(self):
        self.assertEqual(wrong(going_round(ROOT), ROUND), [])

    def test_a_new_shortcut_is_caught(self):
        """One made-up shortcut per seam, in Python, JavaScript and shell; the same words in a comment or docstring are not one."""
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(f"{root}/hermes")
            os.makedirs(f"{root}/screens/new")
            area = "6CmadeUpAreaId01"
            made = {
                "hermes/todoist.py": 'import x\nx.get("https://api.todoist.com/api/v1/tasks")\n',
                "hermes/areas.py": f'HOME = "{area}"\n',
                "hermes/calls.py": 'run(["hc", "ls"])\nrun(["herdr-app", "status"])\nopen(home + "/.claude/projects/a.jsonl")\n',
                "hermes/push.sh": "#!/bin/sh\ngrep HA_PUSH_WEBHOOK .env\nhc send t1 hello\n",
                "hermes/mail.py": 'run([PY, "google_api.py", "gmail", "search", q])\nsvc = google_api.build_service("gmail", "v1")\n'
                                  'svc.users().messages().trash(userId="me", id=i)\nurl = f"https://mail.google.com/mail/u/0/#all/{i}"\n'
                                  'label = ["--label", "gmail", "--description", "Gmail: x"]\n',
                "hermes/mail.sh": "#!/bin/sh\ngapi gmail search in:inbox\n",
                "screens/new/main.js": 'import { div, terminals } from "herdr";\nexec(`${home()}/.local/bin/hc`, ["ls"]);\nopen(`https://app.todoist.com/app/task/${id}`);\n',
                "hermes/words.py": '"""Runs `hc` and herdr-app status; reads ~/.claude/projects."""\nx = 1  # api.todoist.com\n',
                "screens/new/words.js": "// `hc` reads api.todoist.com\n/** `hc`\n *  HA_PUSH_WEBHOOK */\n",
            }
            for name, text in made.items():
                with open(f"{root}/{name}", "w") as f:
                    f.write(text)
            self.assertEqual(going_round(root), {
                "todoist": {"hermes/todoist.py": [2]},
                "todoist-link": {"screens/new/main.js": [3]},
                "todoist-areas": {"hermes/areas.py": [1]},
                "hc": {"hermes/calls.py": [1], "hermes/push.sh": [3], "screens/new/main.js": [2]},
                "herdr": {"hermes/calls.py": [2], "screens/new/main.js": [1]},
                "claude-files": {"hermes/calls.py": [3]},
                "push": {"hermes/push.sh": [2]},
                "gmail": {"hermes/mail.py": [1, 2, 3, 4], "hermes/mail.sh": [2]},
            })

    def test_one_more_in_a_listed_file_fails_and_so_does_a_number_too_high(self):
        none = {seam: {} for seam in SEAMS}
        listed = {**none, "hc": {"bin/front-desk": 2}}
        self.assertEqual(wrong({**none, "hc": {"bin/front-desk": [4, 9]}}, listed), [])
        self.assertIn("3 times, 2 allowed (lines 4, 9, 12). Use task-session.", wrong({**none, "hc": {"bin/front-desk": [4, 9, 12]}}, listed)[0])
        self.assertIn("lower its 2", wrong({**none, "hc": {"bin/front-desk": [4]}}, listed)[0])

    def test_each_seam_is_still_where_the_list_says(self):
        """If a seam's own file no longer has what its pattern looks for, the pattern finds nothing anywhere and guards nothing."""
        for seam, (pattern, _, own) in SEAMS.items():
            for name in own:
                with self.subTest(seam=seam, file=name):
                    self.assertRegex(code_of(f"{ROOT}/{name}"), re.compile(pattern, re.M))


if __name__ == "__main__":
    if sys.argv[1:2] == ["print"]:
        print(json.dumps(going_round(ROOT)).replace('}, "', '},\n"').replace('], "', '],\n   "'))
    else:
        unittest.main()
