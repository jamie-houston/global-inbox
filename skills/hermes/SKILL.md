---
name: hermes
description: Work on the owner's Hermes task-system pipeline (cron jobs, scripts, alert modules, dashboard, Todoist structure, capture, HA push, servers, credentials). Use when the owner types /hermes, or says "fix Hermes", "Hermes is down", "change a cron job / alert / dashboard", "add an alert module", or reports a symptom from the task system (push didn't arrive, capture not filed, dashboard stale).
---

# /hermes — operate the task-system pipeline

Vault: the notes folder (`vault` in `~/.config/gi/settings.json`). Hermes: `ssh hermes`, a name in `~/.ssh/config`.
If the vault has `global-inbox/about-the-owner.md` in its side projects folder (find it: `find VAULT/areas -name about-the-owner.md`), read it first: where the repo and the project's folder are and which machine Hermes runs on. Without that note, take them from your own setup.

## Before touching anything

1. Read `resources/task-system/README.md` (spec table + change log).
2. Read only the spec(s) for the part being changed (01 todoist · 02 capture · 03 alerting · 04 dashboard · 05 scheduled-jobs · 06 platform · 07 credentials · 09 claude-on-hermes).
3. Symptom, not a change? Start at `resources/task-system/08-runbook.md` (symptom → check → fix). If Hermes seems unresponsive, check host load first (on the Proxmox host, as root over ssh: `uptime; pct status CONTAINER`).
4. After any install or undo, run `global-inbox check` (the nightly `check --report` and Hermes's `system-check` alert do the same overnight; runbook: "System check").
5. Rule change (labels, filters, routing)? `_hermes/task-system.md` is the rulebook.

## Making a change

1. Edit code in the **git repo**, its `hermes/` folder, and commit; edit rules, prompts and skills in the `hermes/` folder of the project's vault folder. Install with `global-inbox install hermes`. Never edit only on the container.
2. Todoist writes go through `todoist-ops.py` over ssh (`create` / `promote` / `due` / `edit` / `label` / `demote`); close with `what-now.py done`. Never copy the token to the Mac.
3. Dry-run first where the script supports `--dry-run`.
4. Never read or write `private/`; a session is refused it unless the owner had it started with `launch KIND --private`. Never put secret values in the vault; specs say where keys live.
5. Surgical edits only (Syncthing is live). Commit to `main`.

## Done means docs match (same turn)

1. Update every affected spec in `resources/task-system/`.
2. Add a dated line to the README **Change log**.
3. If a rule changed, update `_hermes/task-system.md`.
4. In the reply, name the docs updated.

This covers anything in the pipeline: Hermes cron jobs, scripts, skills, alert modules, the dashboard, HA automations, Tasker, Todoist structure, servers, Tailscale, credentials.
A change is **not done** until its docs match. Use the README's spec table to find the specs (`08-runbook` and `07-credentials` count when symptoms or keys change).
Code goes in the git repo and is installed with `global-inbox install hermes`; rules, prompts and skills go in the `hermes/` folder of the project's vault folder. Never only on the container.

The Sunday `weekly-facts.py` reports **docs drift** as a backstop (cron jobs missing from `05-scheduled-jobs.md`, alert modules missing from `03-alerting.md`, deployed scripts that differ from the installed version); don't rely on it.

## Todoist ↔ Obsidian ↔ Hermes rules (summary)

- **One item, one home.** Promotion of a Todoist backlog task is a label move on the same task
  (`todoist-ops.py promote t<id>`); the old vault backlog lines have all been moved and show as
  `- [>] … → in Todoist`; completion logs a dated line back to the project's `## Activity log`. Nothing is hand-synced.
- **Working lists stay small** — only now/soon actions; backlog tasks are hidden from every working
  filter (`& !@backlog`), and Hermes promotes 1–2 at a time.
- **One write path into Todoist:** Claude Code sessions and Hermes's agent (its Todoist MCP is reads only) use `todoist-ops.py` on the Hermes container
  (`create` / `promote` / `due` / `edit` / `label` / `demote`, over ssh) — never a token copied to the Mac. Closing is `what-now.py done`.
  Spec: `resources/task-system/06-platform.md`.
- **Backlog first, in Todoist:** a new item from any source (a Claude session, Hermes, a
  voice capture) that isn't dated or being worked now is a **Todoist backlog task** —
  `todoist-ops.py create --backlog …` (area's `Backlog` section, label `backlog`, no date) — **not** a
  vault `## Backlog` line. `/now` and the dashboard read Todoist only, so a vault line would not be seen.
- **Due dates mean actually due** (deadlines, appointments, recurring, follow-up nudges).
  Importance is priority, not fake dates.
- **Follow-up workflow:** a `waiting` vendor → a Todoist task with `@waiting` + a real
  follow-up date; Hermes's weekly review surfaces overdue follow-ups.
- **Task lines are Obsidian Tasks syntax**: any `- [ ]` carrying an `@context`, outside
  `private/`, with optional `#topic` / ⏫🔼🔽 / 📅 last. Format: `_hermes/task-system.md` rule 2.
- Full detail (router table, label taxonomy, rank rules) lives in
  `_hermes/task-system.md`.

