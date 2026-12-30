"""How often words are refused, and how often they would be. Counts, kinds and places only, never a value.

    python3 tools/count_refused.py          what was refused since it went live, by kind, and by which command
    python3 tools/count_refused.py --try    what the rules of today would stop in the last 7 days: the calls sessions made, and the words in the record;
                                            and in the notes under areas/ and resources/

It doesn't open the vault's private/, `private.jsonl`, or the transcripts of sessions known to be private."""
import collections
import glob
import importlib.machinery
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(1, ROOT)
sys.dont_write_bytecode = True
from core import unsaved

ts = importlib.machinery.SourceFileLoader("task_session", f"{ROOT}/bin/task-session").load_module()  # it knows where sessions and the record are
GI = ts.book().record.folder
CALL = re.compile(r"\b(?:task-session|gi|hc) (?:ask|report|reply|settle|answer|talk|talk-task|leftoff|topic|discuss|open|add|send)\b")
WEEK = 7 * 86400


def rows(path):
    with open(path, "rb") as f:
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def calls():
    """(where, the command) of each shell call that hands words on."""
    private = {sid for sid, r in ts.labelled().items() if r.get("private")}
    for path in filter(os.path.isfile, ts.app.histories()):  # Claude's: a Devin session has no file of its own
        folder, sid = os.path.basename(os.path.dirname(path)), os.path.basename(path)[:-6]
        if f"{os.path.basename(ts.VAULT)}-private" in folder or sid in private or os.path.getmtime(path) < time.time() - WEEK:
            continue
        for d in rows(path):
            content = d["message"].get("content") if isinstance(d, dict) and isinstance(d.get("message"), dict) else None
            for c in content if isinstance(content, list) else []:
                given = c.get("input") if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "Bash" else None
                if given and CALL.search(given.get("command") or ""):
                    yield f"session {sid[:8]}, {d.get('timestamp')}", given["command"]


def said():
    for n, e in enumerate(rows(f"{GI}/record.jsonl"), 1):
        words = [e[k] for k in ("text", "result", "left", "plan", "about", "why") if isinstance(e.get(k), str)] + [w for k in ("choices", "summary") for w in e.get(k) or []]
        if words:
            yield f"record.jsonl line {n}", "\n".join(words)


def notes():
    for top in ("areas", "resources"):
        for path in sorted(glob.glob(f"{ts.VAULT}/{top}/**/*.md", recursive=True)):
            with open(path, encoding="utf-8", errors="replace") as f:
                yield os.path.relpath(path, ts.VAULT), f.read()


def main():
    if "--try" not in sys.argv:
        kept = list(rows(f"{GI}/refused.jsonl")) if os.path.exists(f"{GI}/refused.jsonl") else []
        print(f"{len(kept)} refused.")
        for (kind, tool, command), n in sorted(collections.Counter((k, e["tool"], e["do"]) for e in kept for k in e["kinds"]).items()):
            print(f"  {n}  {kind}, by {tool} {command}")
        for e in kept[-20:]:
            print(f"  {time.strftime('%Y-%m-%d %H:%M', time.localtime(e['at']))}  {', '.join(e['kinds'])}")
        return
    for name, found in (("calls that hand words on", calls()), ("lines with words in the record", said()), ("notes", notes())):
        total, hits = 0, []
        for where, text in found:
            total += 1
            hits += [(where, text.count("\n", 0, at) + 1, kind) for kind, at, _ in unsaved.find(text)]
        print(f"{total} {name}: {len({w for w, _, _ in hits})} would be stopped {dict(collections.Counter(k for _, _, k in hits)) or ''}")
        for where, line, kind in hits:
            print(f"  {kind}: {where}, line {line}")


if __name__ == "__main__":
    main()
