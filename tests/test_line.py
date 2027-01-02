"""`gi` stands by itself (vault stories an earlier story and 56): the code `share/list.txt` names in `bin/`, `core/` and `adapters/` imports,
runs and reads nothing else of this repo, and nothing in the vault. CROSSES lists what may, with the reason. It only gets shorter.
It reads the code: a name put together from parts that don't show it (`"sk" + "ills"`, a setting) gets past."""
import ast
import glob
import os
import re
import tempfile
import unittest

from paths import ROOT
import share_list

NOT_OURS = "adapters/store_todoist.py"  # Todoist, so Jordy's: loaded only by the name in the settings
SESSIONS = ("bin/task-session", "bin/session-start-hook", "bin/private-guard", "bin/shared-desk")  # A person's own Claude sessions: they use `gi`, never the other way round
FOLDERS = ("commands", "docs", "hermes", "screens", "shapes", "skills", "tests", "tools")
VAULT = r"mynotes|(?:^|/)(?:areas|resources|_hermes)/"

CROSSES = {
    "adapters/news_mac.py": ["/bin/task-session"],  # news goes on a card, and a yes starts a session: both are task-session's, which loads `gi`'s core
    "adapters/agent_antigravity.py": ["import practice_lock"],  # the lock is part of `gi`
    "adapters/agent_claude.py": ["/../skills/project/bin/launch", "import practice_lock"],  # Claude's model and effort come from the one list
    "adapters/fence_mac.py": ["import practice_lock"],
    "adapters/fences.py": ["import practice_lock"],
    # its fence uses the lock, and keeps jobs from what the private guard names; "Let Claude read it" opens a session the way the others are
    "adapters/shared_mac.py": ["/.local/share/global-inbox", "/skills/project/bin/launch", "import practice_lock", "import private_rules", "import sessions"],
    # the example of a shared job, and the patterns that stop a private word at every commit: one list of them, not two. Both go along with install.sh
    "adapters/own_job_mac.py": ["/shapes/shared-job.json", "/tools/check-private.py"],
    "bin/gi": ["/tools"],  # where the lock is
    "bin/items": ["/tools", "import private_rules"],  # which session counts as private is said in one place; that file is on the list as well
    "core/reviews.py": ["monthly-review", "monthly-review"],  # the id of its row under Jobs, which the program shares; nothing is run
    "core/computer.py": ["/docs/whats-new.md"],  # the release notes, which Settings shows: words that go to the server with `gi`; without them it shows none
}


def crossing(root):
    """{file: what it imports, runs or reads across the line}."""
    with open(f"{ROOT}/share/list.txt", encoding="utf-8") as f:  # the one list: what goes to others is what must stand alone
        listed = share_list.pick([os.path.relpath(p, root) for folder in ("bin", "core", "adapters") for p in glob.glob(f"{root}/{folder}/*") if os.path.isfile(p)], f.read())[0]
    ours = {n for n in listed if (n.endswith(".py") or n.startswith("bin/")) and n not in SESSIONS}
    others = [p for folder in ("bin", *FOLDERS) for p in glob.glob(f"{root}/{folder}/**/*", recursive=True) if os.path.isfile(p) and os.path.relpath(p, root) not in ours]
    modules = {os.path.basename(p)[:-3] for p in others if p.endswith(".py")} | {*FOLDERS, "bin"}
    programs = "|".join(re.escape(os.path.basename(p)) for p in others if os.path.dirname(p).endswith("bin") and "." not in os.path.basename(p)) or "(?!)"
    # A folder as the start of a path or after a `/`. `/tests` and the words `tests` and `commands` are a run's own, so there a file must follow the repo's folder
    path = re.compile(rf"(?:^|/)(?:{'|'.join(f for f in FOLDERS if f not in ('commands', 'docs', 'tests'))})(?:/|$)|(?:^|/)(?:commands|docs|tests)/\w|(?:^|/)(?:{programs})(?:$| +[\w-])|{VAULT}")
    out = {}
    for name in sorted(ours):
        with open(f"{root}/{name}", encoding="utf-8") as f:
            tree = ast.parse(f.read())
        words = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}  # docstrings
        found = []
        for n in ast.walk(tree):
            wanted = []
            if isinstance(n, ast.Import):
                wanted = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom) and not n.level:
                wanted = [n.module, *(f"{n.module}.{a.name}" for a in n.names)]
            elif isinstance(n, ast.ImportFrom):
                wanted = [f"{os.path.dirname(name)}.{n.module or a.name}" for a in n.names]
            elif isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) in ("import_module", "__import__"):
                wanted = [a.value for a in n.args if isinstance(a, ast.Constant)]
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in words and path.search(n.value):
                found.append(n.value)
            found += sorted({f"import {w}" if w.startswith("adapters.") else f"import {w.split('.')[0]}" for w in wanted
                             if w == NOT_OURS[:-3].replace("/", ".") or w.split(".")[0] in modules})
        if found:
            out[name] = sorted(found)
    return out


def panel_crossing(root, names):
    """What Overview's files import that isn't in `names` (a list of the share) and isn't Herdr's own, and links to what isn't there."""
    found = []
    for name in sorted(n for n in names if n.startswith("screens/")):
        folder, path = os.path.dirname(name), f"{root}/{name}"
        if os.path.islink(path) and os.path.normpath(f"{folder}/{os.readlink(path)}") not in names:
            found.append(f"{name}: a link to {os.readlink(path)}")
        if not name.endswith(".js"):
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for what in re.findall(r"""(?m)(?:^import\s+|^(?:import|export)\b[^"'\n]*\bfrom\s+|\bimport\()["']([^"']+)["']""", text):
            if what not in ("herdr", "gpui-kit", "gpui-base") and os.path.normpath(f"{folder}/{what}") not in names:
                found.append(f"{name}: {what}")
    return found


class Line(unittest.TestCase):
    def test_overview_uses_nothing_that_stays_home(self):
        with open(f"{ROOT}/share/list.txt", encoding="utf-8") as f:
            listed = share_list.pick([os.path.relpath(p, ROOT) for p in glob.glob(f"{ROOT}/**/*", recursive=True) if os.path.isfile(p)], f.read())[0]
        self.assertIn("screens/task-list/main.js", listed)
        self.assertEqual(panel_crossing(ROOT, listed), [])
        without = [n for n in listed if n not in ("core/plan.js", "screens/task-list/mail-lib.js")]  # and it would see one that isn't there
        self.assertEqual(panel_crossing(ROOT, without), [*(["screens/task-list/lib-plan.js: a link to ../../core/plan.js"] if os.path.islink(f"{ROOT}/screens/task-list/lib-plan.js") else []),
                                                         "screens/task-list/mail.js: ./mail-lib.js",
                                                         *(f"screens/view-details/{n}: a link to {to}" for n, to in (("lib-plan.js", "../../core/plan.js"), ("mail-lib.js", "../task-list/mail-lib.js"))
                                                           if os.path.islink(f"{ROOT}/screens/view-details/{n}"))])  # the whole run's copy has the files themselves

    def test_what_goes_along_imports_only_what_goes_along(self):
        """All the Python on the list, the sessions' part too. `at_home` is what only the owner's Mac has, and may be missing."""
        with open(f"{ROOT}/share/list.txt", encoding="utf-8") as f:
            listed = share_list.pick([os.path.relpath(p, ROOT) for p in glob.glob(f"{ROOT}/**/*", recursive=True) if os.path.isfile(p)], f.read())[0]
        self.assertNotIn("tools/at_home.py", listed)
        ours = {os.path.basename(p)[:-3] for folder in ("bin", "commands", "core", "adapters", "tools", "hermes") for p in glob.glob(f"{ROOT}/{folder}/*.py")}
        there = {os.path.basename(n)[:-3] for n in listed if n.endswith(".py")} | {"at_home"}
        for name in (n for n in listed if n.startswith(("bin/", "commands/", "core/", "adapters/", "tools/", "skills/")) and (n.endswith(".py") or "." not in os.path.basename(n))):
            with open(f"{ROOT}/{name}", encoding="utf-8") as f:
                tree = ast.parse(f.read())
            wanted = {part for n in ast.walk(tree) for w in ([a.name for a in n.names] if isinstance(n, ast.Import) else
                                                             [n.module or "", *(a.name for a in n.names)] if isinstance(n, ast.ImportFrom) else []) for part in w.split(".")}
            with self.subTest(name=name):
                self.assertEqual({w for w in wanted if w in ours} - there, set())

    def test_gi_uses_nothing_across_the_line(self):
        self.assertEqual(crossing(ROOT), CROSSES)

    def made(self, line, name="core/record.py"):
        """What is found in a small repo of the same shape with this one line in it."""
        with tempfile.TemporaryDirectory() as root:
            for file, text in {"bin/gi": "from core import record\n", "bin/job": "from core import job\n", "bin/task-session": "x = 1\n", "core/record.py": "import json\n",
                               "core/job.py": "import os\n", "adapters/ssh.py": "from core.record import clean\n", "tools/private_rules.py": "", "hermes/links.py": "",
                               "skills/project/bin/launch": "", NOT_OURS: 'RUN = "/home/hermes/what-now.py"\n', name: line + "\n"}.items():
                os.makedirs(os.path.dirname(f"{root}/{file}"), exist_ok=True)
                with open(f"{root}/{file}", "w") as f:
                    f.write(text)
            return crossing(root)

    def test_each_way_across_is_caught(self):
        for line, what in {
            "import private_rules": "import private_rules",
            "def f():\n    from private_rules import names_private": "import private_rules",
            "from tools import private_rules": "import tools",
            "import links as x": "import links",
            "importlib.import_module('private_rules')": "import private_rules",
            "from adapters import store_todoist": "import adapters.store_todoist",
            "import adapters.store_todoist": "import adapters.store_todoist",
            "open(f'{ROOT}/skills/project/SKILL.md')": "/skills/project/SKILL.md",
            "os.path.join(ROOT, 'skills', 'project')": "skills",
            "run(['launch', '--list'])": "launch",
            "run([f'{HOME}/.local/bin/task-session', 'cards'])": "/.local/bin/task-session",
            "run('task-session cards')": "task-session cards",
            "open(f'{ROOT}/docs/agents.md')": "/docs/agents.md",
            "open(os.path.expanduser('~/Documents/mynotes/x.md'))": "~/Documents/mynotes/x.md",
            "glob.glob(f'{HOME}/areas/**/*.md')": "/areas/**/*.md",
        }.items():
            with self.subTest(line=line):
                self.assertEqual(self.made(line), {"core/record.py": [what]})
                self.assertEqual(self.made(line, "bin/gi"), {"bin/gi": [what]})

    def test_its_own_parts_words_and_a_runs_folder_are_fine(self):
        for line in ("from core import record", "from adapters.ssh import Ssh", "from . import job", "import subprocess", '"""It reads skills/project and mynotes."""',
                     "x = 1  # as task-session does", "run(f'{folder}/tests')", "s['tests']", "'The tests failed.'", "importlib.import_module(f'adapters.store_{kind}')"):
            with self.subTest(line=line):
                self.assertEqual(self.made(line), {})


if __name__ == "__main__":
    unittest.main()
