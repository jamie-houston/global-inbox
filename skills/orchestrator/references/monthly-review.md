# The monthly review, and the list of proposals

The only home of how global-inbox's monthly review is done and how the list of proposals is kept. Files named here are in
the project's folder in the vault, unless they start with `_hermes/`, which is at the vault's top.

## Starting one

- By date: the last Monday of each month (the first date is in `about-the-owner.md`). It comes up through Dated looks, and the desk then runs
  `~/.claude/skills/orchestrator/bin/monthly-review now`: never a session of its own, which would have no limit.
- By hand, when the owner says so: the same `now`, or `tonight [HH:MM]` (22:00 if left out; a restart of the Mac before then drops it).
  `off` takes a planned one back and stops one that runs. The monthly date stays as it was.

- By the buttons: **Run now** or **Run tonight** on the review under Jobs, on the Mac or the phone. It reaches the desk once, as the owner's
  message with the command in it (`reports`). The desk runs that command as it stands, with its `--pressed`, and says in a line what it said.
  Once one is started or planned the message leaves the list by itself; until then the screen says "Sent". If nothing was started (that
  night is over, one runs already, an error), say that and take it off with `reports --taken ID`. "Done already" needs
  nothing. The speed look comes the same way, as `monthly-review speed now`, and has its own guide (`speed-look.md`) and lock.

It runs on Opus, medium, on the topic Monthly review, without a step, with `--print` and a limit of 10 dollars. So nobody answers, and it can
stop at any moment.

## For the session that reviews

One question: how can all of this work faster, better and cheaper, and what can go?

**Change nothing** but the list, your note and the card, and commit only those two files. No install, push, setting, task or job. No helper agents. No test runs (installs do those). Left alone: `private/`, the owner's own
sessions, what is inside other projects, and what is decided already, unless something new speaks against it.

**Read, in this order:**

1. `foundation/proposals.md`, the list.
2. `decisions.md`.
3. The last review's note, the newest `foundation/review-YYYY-MM-DD.md`, if there is one.
4. `git log` of the repo, and the logs of the stories touched since the last review.
5. `front-desk.md`.
6. `_hermes/logs/cost/`: the cost weeks, and the four `speed-YYYY-MM-DD.md` (what took the time each week).
7. The Sunday check-ins since the last review, `_hermes/logs/weekly-checkin/`. Their proposals go on your card, each once, with how often it
   came up. The first review starts where `about-the-owner.md` (in the project's vault folder) says, else at the oldest one.
8. The open questions of the Sunday mail check, `_hermes/logs/gmail-audit/`, however old: each once, on your card. First
   `task-session decided global-inbox "…"`: one that is answered isn't asked.
9. Answers and reports: `task-session answers global-inbox`, and lines with `"kind": "report"` in `~/.local/state/gi/record.jsonl` (grep, never read whole).

Session transcripts are only counted by a script, never read whole.

**Then look for:** what was built, asked or read for nothing; what broke or came back; where time and money went; and **what can go**: rules,
screens, buttons and jobs that nobody used. Count what can be counted. What can't, such as whether the owner ever looks at a screen, is a question
to the owner and not a claim. Nothing goes without their OK.

**Write as you go.** Each find is a line in the list the moment you have it, so a run that hits its limit loses nothing.

**Check the list:** look up again every line that isn't done or dropped. For every "done" since the last review: did it help?

**Your note** is `foundation/review-YYYY-MM-DD.md`, with today's date. Under `## Parts`, only what is the owner's: one `### one plain line` per proposal, with what they would
notice, what it saves and what it costs. Small repairs with no choice in them aren't parts: they are the desk's. A question that has answers to
pick goes under `## Choices` (`### question?`, two or more `-` answers, the recommended one first). No person's name and nothing on health or
money in words that reach the phone.

**The card:** `~/.claude/skills/orchestrator/bin/monthly-review card foundation/review-YYYY-MM-DD.md "one summary line"`, once. A note with nothing
under `## Parts` gives no card. If the last review's card is still open: its unmarked parts move into this note, marked "second time", and the old card is
settled (`task-session settle`). One already marked "second time" rests in the list as open, and isn't asked again unless something new turns up.

**Report** (`task-session report`): what came of it in one sentence, also when it is that nothing needs the owner.

## The list's rules

They hold for every review or scan, not only the monthly one. The list is `foundation/proposals.md`.

- Each proposal has a number that never changes: `M1-3` is the first monthly review, third find; one run by hand counts too.
- One of four fates: **done**, **planned** (name its topic, never its status: the topic has that), **dropped** (with the owner's words and the day),
  **open**.
- A proposal with no topic, batch line or open-work row is a **loose end** and stands on top.
- Whoever takes an answer to such a card writes the fates in the same turn.

## For the desk, after each review

1. Give its small ones a batch line.
2. Set the next date, the last Monday of the month, as a dated look: `task-session looks add "Monthly review" --on DATE --project LABEL --job monthly-review`. Close the
   old date only once the next one stands.
3. An answered mail question that sets a rule goes, with the owner's yes, into `hermes/gmail-triage.rules.md` section 0, so the mail check stops asking.
