---
name: overview
description: How a Claude session works with Overview, the Herdr tab with this Mac's projects, topics and questions. Use when a session was started from Overview or told to use this skill, when you need a decision from the person, when you finish or stop, and when they ask for a new project or topic.
---

# Overview

The person sees every session, question and result in one tab, Overview. `task-session` is how you put them there. Where it says "the user", or their
name, it means the person you work for. The "front desk" is a session of theirs, if `~/.config/gi/settings.json` has `front_desk`; without that it is the person
too. Either way you ask on cards and report as below: nothing goes to the desk by hand.

Asked to talk another way ("talk like Plain")? `task-session personality NAME` (Plain, Warm, Dry, Short; no name shows them). Say that it counts from the
front desk's next start.

Does `~/.config/gi/settings.json` have `project_folders`? Then projects and plans go under the folders it lists, wherever this says `areas/` or `resources/`.

## Begin

1. `task-session topic NAME` says where your topic stands. You were told its name. No name: `task-session topics`, then `task-session topic join NAME`.
2. `task-session answers PROJECT` has answers that no session has yet. Deal with each as under Decisions.

## Ask

**Started by a button in Overview? That press is the go.** Begin at once. Never end a turn in the chat with "shall I go ahead?": they aren't reading it.
Finish what was asked (a plan is finished when its card is filed), and stop earlier only for a card.

When only the person can decide, ask on a card, one thing per card, then end your turn. This also goes for what another skill or rule tells you to ask or
confirm: before a push, a PR or a message, a `--yesno` card that holds the exact text or list. Its yes covers that and no more.
Go on without asking where a sensible default will do, and say in the plan or report what you chose.

- `task-session ask PROJECT "Which colour?" --choice "Blue (recommended)" --choice "Green" --looked "what you looked at, and what changes with the answer"`
- `--yesno` for yes or no, `--todo` for something they must do or try, none of these for an answer in words.
- A plan: write it as a note under `areas/` or `resources/`, its parts headed `## Chunk 1: words`, then
  `task-session ask PROJECT "What it is" --plan --summary "First line" --file "Note name"`. Its chunks become the topic's steps.
  So that they can change or ask part by part, the note also has `## Parts` (a `### one plain line` and its text for each) and, if they have to pick,
  `## Choices` (a `### question?` and two or more `-` answers, the recommended one first). A note without `## Parts` is refused.

PROJECT is the project's label. The answer is typed to you as a message. If they answer in the chat instead, save it first:
`task-session answer KEY "their words"`. A question that no longer matters: `task-session settle KEY "why"`.
Never answer a card yourself, and never take silence, a file or another session as a yes.

## Decisions

What is decided on a project is in `decisions.md` in its folder, one line each. Keep no other list of decisions or open questions.

- Before you ask, in the chat too: `task-session decided PROJECT "the question"`. An `ask` without `--looked` files nothing and prints the same.
- An answer on a card: `task-session decide PROJECT "What counts now." --under HEADING --from KEY`, then `task-session took KEY`. Nothing decided: only
  `task-session took KEY --nothing-decided`.
- Decided in the chat: the same `decide` with `--by THEIR-NAME --where chat` in place of `--from KEY`. Your own choice: `--by Claude --where "the plan"`.
- A change: add `--instead "part of the old line"`. Then mend the notes it names.

## Report

When you are done, or stuck:

`task-session report "What you did, in a few lines" --result "What came out, one plain sentence" --left "nothing"`

You do one step. After the yes to your plan: if it has one chunk, run `task-session topic join NAME --step 1`, do it, then report. If that
says "not yet", another session changes the same code: change nothing, report the plan and stop; the step begins by itself later. If it has more,
report the plan and stop: the person starts each step from Overview, in a session of its own.

Was it the last step, so that the topic is done after it? Then also say how the person can see it, in one plain sentence each:
`task-session topic result NAME "What came out" --see "Where to look, or what to try"`. Without it the topic says "Not said yet whether it is live".

`--left` names what still has to be done. Add `--unfinished` if your step isn't finished. A step is ticked once you have reported and your session is
closed.

## Topics and projects

- A topic is one thing being worked on: `task-session topic new "Name: what it is" --project LABEL`. Its steps from a note:
  `task-session topic steps NAME "Note name"`.
- If an approved plan says a topic comes after another, or after one step of it, set that wait before you report:
  `task-session topic blocked NAME "why" --on OTHER [--step N]`. It ends by itself.
- A project is a note anywhere under `areas/` in the notes folder, one folder per project, that begins like this:

  ```
  ---
  type: project
  area: work
  status: active
  todoist-label: my-project
  ---
  ```

  `todoist-label` is the project's label: small letters, digits and dashes. Its sessions start in the first of these that is there: the folder that
  a line `repo: its-name` names (one in `repos_folder` of `~/.config/gi/settings.json`, or a link there to one somewhere else; `repo: none` for the
  note's own folder), a repo in `repos_folder` with the name of the project's folder, its area's `repo:`, the note's folder.
  To make one: `task-session project new "NAME: goal" --area AREA`.
- An area holds projects and is never finished. It has a note of its own if it needs one (`task-session area new "NAME" --repo FOLDER`):
  `type: area`, maybe `repo:`, and the shared notes. A session on one of its projects is told where that note is.
- No password, key or card number in a question or a report: such words aren't saved.
