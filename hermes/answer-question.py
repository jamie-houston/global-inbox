#!/usr/bin/env python3
"""Answer a question the owner captured ("question …" by voice, or "?" / "question" in the dashboard box).

Started detached by capture-fast.py with the Todoist task id. Asks the Hermes agent (read-only by
instruction), then delivers the answer three ways: a comment on the task (which is then completed),
~/.hermes/answers.jsonl (shown on the dashboard), and a phone push that opens the dashboard.
Spec: resources/task-system/02-capture.md#Questions.

    answer-question.py <todoist-task-id>
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import private_settings  # noqa: E402
from taskstore import TODOIST, http, key  # noqa: E402

HOME = Path("/home/hermes")
ANSWERS = HOME / ".hermes/answers.jsonl"
URL = f"{private_settings.need('dashboard_url')}/index.html#answers"
private_settings.require("home_assistant_url")  # the answer is pushed to the phone
# The run reads notes and tasks, and personal data goes to Anthropic only: named here, as Hermes's default is another maker's
MODEL = "anthropic/claude-haiku-5.5"
PREFIX = re.compile(r"^\s*(question\b[\s:,.\-—]*|\?\s*)", re.I)
PROMPT = """{owner} asked a question about their personal task system (Hermes, Todoist, phone capture, alerts,
dashboard, Home Assistant, the vault). Their question:

{q}

Find the answer before replying. Start with /home/hermes/vault/resources/task-system/README.md, then the
specs it links, and /home/hermes/vault/_hermes/task-system.md (the rulebook). You may check live state
read-only: `hermes cron list`, ~/.hermes/alerts/state.json and history.log, Todoist, the vault.
Do NOT change anything — no edits, no task changes, no cron changes, no messages. If answering would need a
change, say what would need to change; this reply can't make changes, so don't offer to ({owner} can ask on
Telegram or in Claude Code). Never open, search or quote anything under a folder called private/, in the vault or
anywhere; if the question needs what is there, say so.{more} Reply in plain text for a phone screen — no markdown, no ** or backticks: the
direct answer in the first sentence, under 150 words total. If you don't know, say so."""


# for a message from the phone's page (`via-page`), which may be about anything
ANYTHING = " If the question isn't about that system, answer from what you know, and say that you didn't look it up."


def ask(question, more=""):
    try:
        r = subprocess.run([str(HOME / ".hermes/hermes-agent/venv/bin/hermes"), "chat", "-Q", "-m", MODEL, "--provider", "openrouter",
                            "--max-turns", "20", "-q", PROMPT.format(q=question, more=more, owner=private_settings.owner())],
                           capture_output=True, text=True, timeout=600, cwd=HOME)
    except subprocess.TimeoutExpired:
        print("no answer: stopped after 600 s", file=sys.stderr)
        return None
    if r.returncode:
        print(f"no answer: hermes chat ended with {r.returncode}: {(r.stderr.strip() or r.stdout.strip())[-300:]}", file=sys.stderr)
    lines = [l for l in r.stdout.splitlines() if not l.startswith("session_id:")]
    return re.sub(r"\*\*|`", "", "\n".join(lines)).strip() if r.returncode == 0 else None


def main():
    tid = sys.argv[1]
    token = key()
    task = http(f"{TODOIST}/tasks/{tid}", token)
    question = PREFIX.sub("", task["content"]).strip() or task["content"]
    answer = ask(question, ANYTHING if "via-page" in task.get("labels", []) else "")
    ok = bool(answer)
    answer = answer or "Hermes couldn't answer this one (the agent failed or timed out). Try again, or ask on Telegram."
    via = next((l for l in task.get("labels", []) if l.startswith("via-")), "via-voice")
    with ANSWERS.open("a") as f:
        f.write(json.dumps({"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "task": tid,
                            "via": via, "question": question, "answer": answer, "ok": ok}) + "\n")
    http(f"{TODOIST}/comments", token, {"task_id": tid, "content": "💬 Hermes: " + answer})
    if ok:
        http(f"{TODOIST}/tasks/{tid}/close", token, {})
    short = answer if len(answer) <= 220 else answer[:217].rsplit(" ", 1)[0] + "…"
    subprocess.run([str(HOME / ".local/bin/ha-push"), "💬 " + question[:60], short, URL, "Hermes", "high"], timeout=30)
    subprocess.run([str(HOME / ".hermes/hermes-agent/venv/bin/python"), str(HOME / ".hermes/scripts/dashboard-build.py")],
                   capture_output=True, timeout=120)


if __name__ == "__main__":
    main()
