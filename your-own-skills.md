# Your own skills, together with Overview

Overview shows every question, plan and result in one tab, and keeps what is decided in one file per project, `decisions.md`. A skill of your own only fits in
if it puts them there too. **For you:** in Terminal, go to the repo your skills are in (any folder will do if they are in
`~/.claude/skills`), type `claude`, and paste this, with the names of your own skills:

> Check my /project and /story against ~/global-inbox/your-own-skills.md and propose the lines to add. Change nothing before I say yes.

## What a skill does, and with which command

| A skill that… | does it with |
|---|---|
| starts | `task-session topic join NAME`, then `task-session decided PROJECT`: it says where `decisions.md` is and its headings. Read the part you work on |
| asks the person | `task-session ask PROJECT "The question?" --looked "what I looked at, and what changes with the answer"`, one thing per card, then it ends its turn |
| gets an answer | `task-session decide PROJECT "What counts now." --under HEADING --from KEY`, then `task-session took KEY`. Was nothing decided? Only `task-session took KEY --nothing-decided` |
| interviews the person in the chat | one question at a time. Before each, `decided` with the question; after each answer, before the next question: `task-session decide PROJECT "What counts now." --under HEADING --by THEM --where chat` |
| changes a decision | `task-session decide PROJECT "What counts now." --by THEM --where chat --instead "part of the old line"`. The change came on a card? `--from KEY` in place of `--by THEM --where chat` |
| has a plan | a note in the project's folder, its parts headed `## Chunk N: words`, then `task-session ask PROJECT "What it is" --plan --summary "First line" --file NOTE` |
| is done, or stuck | `task-session report "What I did" --result "What came out" --left "nothing"` |
| keeps no | list of its own of open questions, decisions or status |

- PROJECT is the project's label, NAME the topic, KEY what `ask` printed, NOTE the note's name, THEM the person's name. What Claude chose itself is
  `--by Claude --where "the plan"`, or where else the why stands.
- **`ask` without `--looked` files nothing.** It prints the nearest decisions, answers and notes. If one of those answers the question, use it and don't ask.
  The same look without asking: `task-session decided PROJECT "the question"`. It finds words, not meaning, so try another word for the thing too.
- A card answered in the chat: first `task-session answer KEY "their words"`, then as in "gets an answer".
- A question that only helps the talk along ("this file or that one?") stays in the chat. One whose answer still counts tomorrow doesn't.
- A project without a note yet, or a topic that isn't there: the skill `overview` says how to make them.

## For Claude: the check

1. Find the skills: `~/.claude/skills`, the repo's `.claude/skills` and `.claude/commands`, and those of plugins. Read the ones the person named, whole, with the
   files they point to; of the others, those that ask, plan, decide or finish something. Read the `CLAUDE.md` files too, as a rule there can say the opposite.
2. In each, find the lines that do one of these another way: ask in the chat or in a question dialog, several at once, or without a look first; keep a list of
   questions, decisions or status; have a plan that nobody approves on a card; stop without a report.
3. Show a table: the skill, the line as it stands, what is wrong with it, and the least to add or change, with the full command. Skills that are fine: only
   their names. A list that is there already: say where its lines would go, and move none.
4. A plugin's own file is replaced at its next update. Propose a line for the person's `CLAUDE.md` in its place.
5. **Change nothing before a yes.** After it, change only those lines and show the difference.
6. **Send nothing anywhere:** no web search, no issue, no message with words from these skills.
