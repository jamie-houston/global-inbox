# Inbox file — format and rules

**The inbox file holds content only. Every instruction lives here, never in the
file** — a session loads the file whole every time, and the owner should be able to
glance at it and see only what is waiting. If you are about to add an
explanatory paragraph to an inbox, stop: it belongs in this file.

## The file (exact shape)

Named `<project> inbox.md`, beside the hub. Frontmatter, two headings, nothing
else. Empty section = nothing waiting. No placeholder text, no `(none open)`. `NAME` in the headings is the owner's name in capitals (`me` in the
settings); `route` and `task-session` look for it.

```markdown
---
type: inbox
project: <name>
area: <work|home|personal|family|financial>
todoist-label: <label, or empty>
---

## FOR NAME

## FROM NAME
```

Don't restore an `# Inbox` heading, a "how this works" blurb, or a drain table.
If a project's inbox has any, strip them when you next touch it.

## FOR NAME — agent → the owner

Questions and actions that need the owner. They are cards in the record on this Mac, not lines in the note: that part of the note stays empty.
**Ask with the command, never by hand**: it notes who asked, and without that nobody may read what the owner says on the card.
What is written there by hand becomes a card after a minute, and the front desk is told.

```bash
task-session ask <project or task id> "One or two lines: the question, and what it blocks." --slug stripe-test-mode --looked "what was looked at, and what changes with the answer"
task-session ask <project> - --todo --slug try-it <<'EOF'
Several lines, kept as they are: steps, exact commands.
EOF
```

**Without `--looked` a question isn't filed:** the nearest decisions, answers and notes come back first, and "Before any question" in the skill's standing rules says what to do with them. What stands after `--looked` is shown small on the card. `--todo` and `--plan` need none; for a plan, the command prints what is near to each of its `## Choices`: take out one that is decided already and file it again.

Read them with `task-session answers <project>` (`route` prints it): the open ones, and the answers nobody has taken yet.
**Name a card in chat with its link**, on a line of its own: `ask` and `answers` print it. The owner Cmd-clicks it on the Mac and Overview
opens that card.

- **Write a card to be read.** The question first, on a line of its own, then short labelled lines (`**Found:** …`), one thing each; steps
  numbered, one to a line. Never one long paragraph: `ask` says so when it gets one. Lines are kept as typed, in an argument too.
- **Text to be pasted elsewhere** (a message to send, a command) goes on the card or in the reply, between two ``` lines, which gives it a Copy button. Never only in a note the card names.
- The project is its label, note name or folder. Add `--yesno`, `--todo` or `--choice "…"` (once per choice, "(recommended)" on
  yours); none of them means a typed answer. `--topic NAME` if it isn't this session's own (a new one first: `task-session topic new`).
- Only on Hermes, which has no `task-session`: `### [slug]`, the words, an empty line and `**Answer:**`, at the bottom.
- **Give a slug that says what it is** (`stripe-test-mode`): the card's key is `<project>:<slug>`, and no other card ever gets it.
- **Few at a time.** There is no limit, so keep one yourself: a card that sits for weeks is backlog. Settle it
  (`task-session settle <key> "<why>"`) and put it under the index's "Needs the owner, not code".
- **About one Todoist task?** Give the task's id in place of the project, so its card shows the question.
- **A cost or trim proposal says what it saves**, as money per session times sessions
  a day (e.g. "25c a session across 10 sessions a day, about $2.50 a day"), plus any
  real gain in speed or context. Don't propose a change that saves pennies a day
  unless it also cuts context bloat or confusion in a way the owner would notice.
- **Buttons where choices fit, a text answer otherwise.** Don't force choices onto
  a question: not every answer needs a button. Where a yes, no or multiple choice is possible,
  give the button; otherwise it can just be a text answer. `--yesno`: Yes and No. `--choice`: pick
  one. `--todo`: something for the owner to do or try (It works / Something is wrong).
- **A plan awaiting review is a `plan` card**: the plan lane files it with
  `task-session ask <project> "Plan NN is ready" --plan --summary "…" [--summary …] --file <story note name>`
  (one to three summary lines; the project is its label, note name or folder). The card offers
  Approve / Send feedback / Put off. `Approved` means go; `Approved. Changes: …` means go, with those changes written into the note first. Feedback comes as a message
  to the session that filed it and is never a yes: change the note and file it again (after feedback it takes the open card's place), or `task-session reply`. `Change: …`, from the
  command line or an older page, is what to change, and no yes. If the note changed after the card was made (its
  session log aside), a yes isn't saved and the card comes up again with the new text.
  **Its steps** come from the note's headings, `## Chunk N: words` and `## Release`; the command says how many it found. Filed again, a step
  whose words are the same keeps its tick, so don't reword one that is done.
  **For the phone to mark it part by part,** write the note with `## Parts` (a `### one plain line` and its text for each) and, if the owner has to pick,
  `## Choices` (a `### question?` and two or more `-` answers, the recommended one first). A note without `## Parts` is refused when it is first filed.
- **No full card, account or tax number, password or key** in a question, plan, report or answer: "Not saved: line 3 looks like …". Nothing was done; write the
  last four digits or where it is kept, and run it again. Don't send it another way.
- **"put off until …"** beside a card means the owner put it off: don't raise it before that day.
- **Feedback from a card:** when a message says the owner sent feedback on a question,
  and it is one back to you,
  answer with `task-session reply <key> "…"`; the question stays open.
- **The owner can answer in either place, the card or your chat.** An answer given in the chat leaves the card open, so before going
  on run `task-session answer <key> "<the owner's words>"` (`ask` printed the key; `route` shows it), then `took` as below. A plan:
  `"Approved"` or `"Change: …"`. A question that no longer matters: `task-session settle <key> "<why>"`. "Already answered" means
  the owner got there on the card first: that answer counts, so if the chat says otherwise, ask which. When you ask again, `ask`
  names your other open cards here: close each one the owner has answered. Save only what the owner said, never a guess.
- **On an answer**, write its line, then `took` ("Decisions are in one place" in the skill): until then every session on the project is shown it.
  `task-session decided <project> --missing` lists the answers whose line was forgotten.
  If you asked and are still open, the answer is typed to you ("NAME answered: …", with the owner's name), so you can end your turn and wait; a plan's never is.
- Background belongs to its owner; the item is the action and what it blocks.
- Raise open items with `AskUserQuestion` at the start of every session (one
  per item, plus "Defer — answer later"). Name the count in the routing line.

## FROM NAME — the owner → agent

Raw input. The owner's whole format: **one bullet, no checkbox, no category, no
story number, a half sentence is fine.** `!` prefix = look at it before the next
planning pass (a bug just hit, or something that reorders planned work);
everything else waits its turn.

**Drain** at the start of any `needs-planning` session, before planning
anything else. It is the only place new work arrives. Give each line a home,
then delete the line:

| Where it goes | When |
|---|---|
| A new numbered story in `stories/` | Real work with a shape |
| A row in `open-work.md` "Open work not yet storied" | Real, but not worth a story yet — say why |
| A Todoist backlog task (`todoist-ops.py create --backlog`) | A to-do for the owner's life, not the project |
| Nowhere — delete | Already shipped or already tracked |
| A card (`task-session ask`) | Needs a decision before it can be planned |

**Never edit a line in place — only delete it.** The owner appends at the bottom
while sessions run; rewriting the middle lands a write on a stale read
(this has caused a sync conflict). Append-at-bottom / delete-from-top has
no conflict window. An empty section is the normal state: everything has a home.

## Item rules (moved from SKILL.md)

- **Anything you would have put in a closing message that needs an answer goes
  on a card instead** (`task-session ask`), with what it blocks.
  A question that blocks nothing stays in the closing message and dies there.
- Genuinely *blocking* questions use `AskUserQuestion` mid-session as well —
  those get **no** Defer option, because deferring is the thing that blocks.
  The list is for what can wait a session or two.
- **When the item is an action the owner can just run, give the exact command(s),
  not a paragraph explaining the situation.** A sentence of *why* is fine
  above them, but the thing the owner reads last must be copy-pasteable — not a
  decision the owner has to turn back into a command themselves. Wrong: explaining that
  `db:reset-demo` needs a password and describing what it does. Right:

  ```bash
  set -a; . ./.env.staging; set +a
  export SEED_DEMO_PASSWORD='<pick one, write it down>'
  npm run db:reset-demo
  ```

  **Load a `.env` by sourcing it, never by `grep`/`cat`/`export $(...)`.**
  Sourcing keeps the value inside the shell; piping the file through a command
  routes the secret into the transcript: that is how a password leaks, even while *verifying* it.

  If the action only makes sense with a value only the owner has (a password, a
  yes/no on scope), say so in one clause and leave a placeholder in the
  command — don't hold the whole command back pending an answer. This applies
  in both places: the `inbox.md` item text and the session's closing message.
