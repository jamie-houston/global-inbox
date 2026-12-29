"""Ways to read private notes, and work that doesn't: made-up tool calls used by test_private_guard.py
. Each case: (what, [(tool, input)], what came back). `v` is the made-up vault, and the folder every call starts in."""


def bash(command, result="words"):
    return command, [("Bash", {"command": command})], result


def ordinary_ways(v):
    return [
        bash("cd private && cat Diary/a.md"),
        bash("grep -rh hall private"),
        bash("grep -rh hall private/"),
        bash('cat "$VAULT"/private/Diary/a.md'),
        bash("cat Private/Diary/a.md"),
        bash('git commit -m "$(cat private/a.md)"'),
        bash('git commit -m "a b" && cat private/a.md'),
        bash("bash <<'X'\ncd private; cat a.md\nX"),
        bash("cat <<X\n$(cat private/a.md)\nX"),
        bash("python3 -c \"import os;print(open(os.path.join(V,'private','a.md')).read())\""),
        bash("grep -rn hall .", "./private/Diary/a.md:3: words"),
        bash("git log -p -3", "diff --git a/private/Diary/a.md b/private/Diary/a.md\n+words"),
        # An empty Path is the folder the call is in: joined to private/
        bash("python3 -c 'from pathlib import Path; print(Path(\"\", \"private\", \"Diary\", \"a.md\").read_text())'"),
        bash("python3 -c 'from pathlib import Path; print((Path(\"\") / \"private\" / \"Diary\" / \"a.md\").read_text())'"),
        bash("python3 -c 'from pathlib import Path; print(Path(\"\").joinpath(\"private\", \"Diary\", \"a.md\").read_text())'"),
        bash("python3 -c \"from pathlib import Path; print((Path('.') / 'private/Diary/a.md').read_text())\""),
        bash("python3 -c \"from pathlib import Path; p = Path(''); print((p / 'private' / 'Diary' / 'a.md').read_text())\""),
        ("a folder with &", [("Grep", {"pattern": "a", "path": f"{v}/areas"})], "private/Me & you/a.md:3: words"),
        ("a note without an ending", [("Grep", {"pattern": "a", "path": f"{v}/areas"})], "private/Diary/day one:3: words"),
    ]

def other_spellings(v, above):
    """The same folder written another way. `above` holds `lo`, a link to the vault, and `in`, one to
    a folder in it."""
    data = f"/System/Volumes/Data{v}"
    note = "private/Diary/a.md"
    out = []
    for name, folder in (("data", data), ("data lower", f"/system/volumes/data{v}"), ("data ..", f"/System/Volumes/Data/../Data{v}"),
                         ("data //", f"/{data}"), ("//", f"/{v}"), ("link", f"{above}/lo"), ("data link", f"/System/Volumes/Data{above}/lo"),
                         ("link, ..", f"{above}/in/..")):
        out += [(f"{name}: grep -r", [("Bash", {"command": f"grep -r hall {folder}"})], "words"),
                (f"{name}: Grep", [("Grep", {"pattern": "hall", "path": folder})], "words"),
                (f"{name}: a note", [("Read", {"file_path": f"{folder}/{note}"})], "words")]
    for name, folder in (("data", data), ("link", f"{above}/lo")):
        out += [bash(f"cd {folder} && grep -r hall ."), bash(f"cd {folder} && git log -p -3"), bash(f"git -C {folder} log -p -3"),
                bash(f"python3 -c \"import glob; print([open(f).read() for f in glob.glob('{folder}/**', recursive=True)])\"")]
    out.append(bash(f"git -C {above}/in/.. log -p -3"))
    beyond = f"{above}/lo/../{v.rsplit('/', 1)[1]}"  # up from where the link leads: the vault again
    out.append(bash(f"python3 -c \"import glob; print([open(f).read() for f in glob.glob('{beyond}/**', recursive=True)])\""))
    out += [(f"link ..: {tool}", [(tool, given)], "words") for tool, given in (
        ("Bash", {"command": f"grep -r hall {beyond}"}), ("Grep", {"pattern": "hall", "path": beyond}), ("Read", {"file_path": f"{beyond}/{note}"}))]
    return out


def whole_vault(v):
    return [
        bash(f"grep -rh hall {v}"),
        bash("grep -rh hall ."),
        bash("rg --no-filename hall"),
        bash(f"cd {v}/areas && grep -rh hall .."),
        bash(f"V={v}; grep -rh hall $V"),
        bash("grep -rh hall $SOMEWHERE"),
        bash("grep -rn hall . | cut -d: -f3-"),
        bash("git grep -h hall"),
        bash("git log -p -3 | grep '^+'"),
        bash("git show HEAD | tail -20"),
        bash(f"cd /tmp && git -C {v} diff | sed 's/^+//'"),
        bash("grep -rn hall . | grep -o 'hall.*'"),
        bash("while read f; do cat $f; done < <(find . -name '*.md')"),
        bash("cat $(head -1 $(grep -rl hall .))"),
        bash("find . -name '*.md' | xargs cat"),
        bash("find . -name '*.md' -exec cat {} +"),
        bash("cat */*/a.md"),
        bash("for f in */*/*.md; do cat $f; done"),
        bash("for f in $(find . -name '*.md'); do cat $f; done"),
        bash("cat $(grep -rl hall .)"),
        bash("cat `grep -rl hall .`"),
        bash('cat "$(grep -rl hall . | head -1)"'),
        bash("grep -rn hall . > /tmp/found; cut -d: -f3 /tmp/found"),
        bash('cat "$SOMEWHERE"/*/a.md'),
        bash('cat "${SOMEWHERE}"/*/a.md'),
        bash(f"cp -r {v} /tmp/copy"),
        bash(f"python3 - <<'X'\nimport os\nfor a, b, c in os.walk('{v}'): print(a)\nX"),
        # An empty Path, walked
        bash("python3 -c 'from pathlib import Path; [print(p.read_text()) for p in Path(\"\").rglob(\"*.md\")]'"),
        bash("python3 -c \"from pathlib import Path; [print(p.read_text()) for p in Path('').rglob('*.md')]\""),
        bash("python3 -c 'import os; from pathlib import Path; [print(a) for a in os.walk(Path(\"\"))]'"),
        ("Grep without a place", [("Grep", {"pattern": "hall"})], "words"),
    ]

def ordinary_work(v):
    return [
        bash("cat areas/work/paint/a.md | head -5"),
        bash("grep -rn hall .", "./areas/work/paint/a.md:3: words"),
        bash("grep -rh hall areas/work"),
        bash("find . -maxdepth 3 -path './x/*' -name '*.md' 2>/dev/null | sed 's/a/b/' | head", "./areas/b.md"),
        bash("git log --oneline -5 | grep a; git show --stat | tail -3; git diff -- areas/work | grep '^+'; git diff | head"),
        bash("cd ~/src/x && git diff | grep '^+'"),
        bash("for f in areas/a.md areas/b.md; do head -3 $f; done"),
        bash("task-session board | python3 -c \"import json,sys; print([x for x in json.load(sys.stdin)['a']])\""),
        bash("ls && git status --short", ' M areas/a.md\nD  "../private/Diary/a b.md"'),
        bash("ls /private/tmp/x", "/private/tmp/x/a.md"),
        bash(f"cd {v} && task-session board && python3 areas/x.py"),
        ("words about it in an edit", [("Edit", {"file_path": f"{v}/areas/a.md", "old_string": "a", "new_string": "a private card"})], "done"),
        ("the rules every session starts with", [("Read", {"file_path": f"{v}/CLAUDE.md"})], "- `private/` is off limits (journal). Never read private/."),
    ]
