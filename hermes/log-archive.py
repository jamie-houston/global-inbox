#!/usr/bin/env python3
# Weekly cron (no LLM, silent): move log lines older than KEEP_DAYS out of the live logs into monthly archive files.
# Nothing is deleted — lines are moved, and a line already in the archive file is not added twice, so a crashed run is safe to repeat.
#   vault logs     (_hermes/logs/*.md, "- YYYY-MM-DD …" lines)  → <vault>/_archive/logs/<name>/<name>-YYYY-MM.md
#   container logs (~/.hermes/alerts, ~/.hermes/logs, ts first) → ~/.hermes/logs/archive/<name>-YYYY-MM.<ext>
# Hermes' own agent/gateway/errors logs are not touched. Each run appends a line to _hermes/logs/log-archive.md.
# Spec: resources/task-system/05-scheduled-jobs.md.
import os, re, sys
from datetime import datetime, timedelta
from pathlib import Path

KEEP_DAYS = 28
VAULT = Path("/home/hermes/vault")
H = Path("/home/hermes/.hermes")
VAULT_LOGS = [VAULT / "_hermes/logs" / f"{n}.md" for n in
              ("alert-reviews", "calendar-enrich", "todoist-ops", "task-sweep-audit", "capture-drain", "log-archive")]
LOCAL_LOGS = [H / "alerts/history.log", H / "alerts/reviews.log", H / "logs/heartbeat.log", H / "logs/ha-push.log"]
DATE = re.compile(r'^(?:- |\{"ts": ")?(\d{4}-\d{2}-\d{2})')

dry = "--dry-run" in sys.argv
cutoff = (datetime.now() - timedelta(days=KEEP_DAYS)).date().isoformat()
summary = []


def split(text):
    """(header lines before the first dated line, [(date, entry text incl. continuation lines)])."""
    header, entries = [], []
    for line in text.splitlines():
        m = DATE.match(line)
        if m:
            entries.append([m[1], line])
        elif entries:
            entries[-1][1] += "\n" + line
        else:
            header.append(line)
    return header, entries


def archive(src, dest_for):
    if not src.exists():
        return
    data = src.read_text()
    header, entries = split(data)
    old = [e for e in entries if e[0] < cutoff]
    if not old:
        return
    by_dest = {}
    for d, text in old:
        by_dest.setdefault(dest_for(d[:7]), []).append(text)
    if not dry:
        for dest, lines in by_dest.items():
            dest.parent.mkdir(parents=True, exist_ok=True)
            have = set(dest.read_text().splitlines()) if dest.exists() else set()
            new = [t for t in lines if t.splitlines()[0] not in have]
            if new:
                with dest.open("a") as f:
                    if not dest.stat().st_size and src.suffix == ".md":
                        f.write(f"# {src.stem} — archive\n\nMoved here by `log-archive.py` from `{src.name}`.\n\n")
                    f.write("\n".join(new) + "\n")
        keep = [t for d, t in entries if d >= cutoff]
        out = (("\n".join(header).rstrip("\n") + "\n\n") if header else "") + ("\n".join(keep) + "\n" if keep else "")
        tail = src.read_bytes()[len(data.encode()):]  # lines a writer appended while we were working
        tmp = src.with_name(src.name + ".tmp")
        tmp.write_bytes(out.encode() + tail)
        os.replace(tmp, src)
    summary.append(f"{len(old)} from {src.name}")


for p in VAULT_LOGS:
    archive(p, lambda ym, p=p: VAULT / "_archive/logs" / p.stem / f"{p.stem}-{ym}.md")
for p in LOCAL_LOGS:
    archive(p, lambda ym, p=p: H / "logs/archive" / f"{p.stem}-{ym}{p.suffix}")

if summary:
    print(("[dry run] " if dry else "") + "archived " + ", ".join(summary), file=sys.stderr if not dry else sys.stdout)
    if not dry:
        log = VAULT / "_hermes/logs/log-archive.md"
        if not log.exists():
            log.write_text("# Log archive\n\nWritten by `log-archive.py` (Sundays 03:00): log lines older than "
                           f"{KEEP_DAYS} days move to `_archive/logs/` (vault logs) or `~/.hermes/logs/archive/` (container logs).\n\n")
        with log.open("a") as f:
            f.write(f"- {datetime.now():%Y-%m-%d %H:%M} — archived {', '.join(summary)}\n")
