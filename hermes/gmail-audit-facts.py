#!/home/hermes/.hermes/hermes-agent/venv/bin/python
"""Facts for the weekly Gmail-triage audit (no LLM). Printed to stdout; the audit agent reads them.

Last 7 days of _hermes/logs/gmail-triage.md: counts by action and tier, what the owner reverted,
archived mail that is back in the inbox (a sign the owner disagreed), flags, proposed deletes, and a
sample of archived mail to spot-check
(25 random).
"""
import json, os, random, re, sys
from collections import Counter
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import private_settings  # noqa: E402
import source_gmail  # noqa: E402

LEDGER = "/home/hermes/vault/_hermes/logs/gmail-triage.md"
since = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

rows = [l.rstrip("\n").split(" | ") for l in open(LEDGER, encoding="utf-8") if l.count(" | ") >= 5]
rows = [r for r in rows if r[0][:10] >= since]
acts = [r for r in rows if r[1] in ("archive", "flag", "delete-proposed", "trash")]
undone = [r for r in rows if r[1] == "undone"]


def mail_id(i):
    """The audit agent puts it into a command, so nothing but an id is shown."""
    return i if re.fullmatch(r"[0-9A-Za-z_-]+", i) else "(no id)"


def line(t):
    """A sender or subject on one line: a stranger's line break would read as a line of these facts."""
    return " ".join(t.split())


print(f"## Gmail triage, since {since}")
print("Actions:", dict(Counter(r[1] for r in acts)))
print("Archive by tier:", dict(Counter(r[2].split()[0] for r in acts if r[1] == "archive")))
print(f"Reverted with `undo`: {len(undone)}")
for r in undone:
    print(f"  - {mail_id(r[3])} | {line(r[4])} | {line(r[5])}")

try:
    q = source_gmail.search_raw("label:Triaged in:inbox newer_than:8d", 50, 300)
    back = json.loads(q.stdout[q.stdout.find("["):]) if "[" in q.stdout else []
except Exception as e:
    back = []
    print("(could not check restored mail:", e, ")")
print(f"Archived by triage but back in the inbox ({private_settings.owner()} moved them): {len(back)}")
for m in back:
    print(f"  - {mail_id(m['id'])} | {line(m['from'].split('<')[0])} | {line(m['subject'])}")

print("\n### Flagged (Action Needed)")
for r in acts:
    if r[1] == "flag":
        print(f"  - [{r[2]}] {mail_id(r[3])} | {line(r[4])} | {line(r[5])}")
print("\n### Delete proposed (never executed)")
for r in acts:
    if r[1] == "delete-proposed":
        print(f"  - [{r[2]}] {mail_id(r[3])} | {line(r[4])} | {line(r[5])}")

print(f"\n### Trashed by a learned rule ({private_settings.owner()} confirmed the rule; Gmail keeps them 30 days)")
for r in acts:
    if r[1] == "trash":
        print(f"  - [{r[2]}] {mail_id(r[3])} | {line(r[4])} | {line(r[5])}")

arch = [r for r in acts if r[1] == "archive"]
random.seed(datetime.now().strftime("%G-%V"))
sample = random.sample(arch, min(25, len(arch)))
print(f"\n### Spot-check sample of archived mail ({len(sample)} of {len(arch)})")
for r in sample:
    print(f"  - [{r[2]}] {mail_id(r[3])} | {line(r[4])} | {line(r[5])}")
