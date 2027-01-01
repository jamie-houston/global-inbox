# The speed look

The only home of how the weekly look at building speed is done. Files named here are in the project's folder in the vault.

It is started by `~/.claude/skills/orchestrator/bin/monthly-review speed now`, which the front desk runs when the owner presses Run now on it:
never a session of its own, which would have no limit. It runs on Opus, medium, on the topic Speed look, without a step, with `--print` and a
limit of 5 dollars. So nobody answers, and it can stop at any moment.

One question: what holds up building now, and what would make it faster?

**Change nothing** but your note and the card, and commit only your note. No install, push, setting, task or job. No helper agents. No test runs.
Left alone: `private/`, and what is decided already, unless something new speaks against it.

**Read, in this order:**

1. The newest `foundation/speed-YYYY-MM-DD.md`: the goal, what was approved, what was looked at and not proposed, and how it was counted.
2. `decisions.md`.
3. `python3 foundation/speed-count.py FROM TO`, from the project's folder, both days counted, FROM the day of that note. It only reads, and takes seconds.
   The lines in capitals are the goal and its guards. What it can't see is in its own head and in the last note; where it is wrong, say so and why.
4. `git log` of the repo and the story logs touched since, only where a number needs its why. Session logs are counted by a script, never read whole.

**Your note** is `foundation/speed-YYYY-MM-DD.md`, with today's date. Write it as you go, so a run that hits its limit loses nothing.

- `# Faster building` and the dates it covers.
- First, one sentence that names the bottleneck. Then one line: a step takes about N minutes against M last time, and where the goal stands.
- A table: what | last time | now | how sure. "Counted" with how many, or "guess". A number you couldn't get says so.
- The guards, and what the failed runs or the reviews found: a faster way that lets faults through is not faster.
- What came of the last note's approved parts: built or not, and did each save what it said?
- `## Parts`: three proposals at most, the biggest saving first, each under `### one plain line`, with **Saves:** (minutes a step; say if a guess),
  **Could slip through:** and **Way back:**. Only what is the owner's. No person's name and nothing on health or money in words that reach the phone.
- `## The desk just does`: small things with no choice in them.
- `## Looked at, and not proposed`, each with why.
- `**How it was counted:**` the command and what else you ran, and what was not measured.

**The card:** `~/.claude/skills/orchestrator/bin/monthly-review speed card foundation/speed-YYYY-MM-DD.md "one summary line"`, once. A note with
nothing under `## Parts` gives no card.

**Report** (`task-session report`): what came of it in one sentence, also when it is that nothing needs the owner.
