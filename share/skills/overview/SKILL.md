---
name: overview
description: How a Claude session works with Overview, the Herdr tab with this Mac's projects, topics and questions. Use when a session was started from Overview or told to use this skill, when you need a decision from the person, when you finish or stop, and when they ask for a new project or topic.
---

# Overview

The person sees every session, question and result in one tab, Overview. `task-session` is how you put them there. Where it says "the user", or their
name, and also where it says "front desk", it means the person you work for: there is no front desk on this Mac.

## Begin

1. `task-session topic NAME` says where your topic stands. You were told its name. No name: `task-session topics`, then `task-session topic join NAME`.
2. `task-session answers PROJECT` has answers that no session has yet. Dealt with one? `task-session took KEY`.

## Ask

When only the person can decide, ask on a card, one thing per card, then end your turn:

- `task-session ask PROJECT "Which colour?" --choice "Blue (recommended)" --choice "Green"`
- `--yesno` for yes or no, `--todo` for something they must do or try, none of these for an answer in words.
- A plan: write it as a note under `areas/` or `resources/`, its parts headed `## Chunk 1: words`, then
  `task-session ask PROJECT "What it is" --plan --summary "First line" --file "Note name"`. Its chunks become the topic's steps.

PROJECT is the project's label. The answer is typed to you as a message. If they answer in the chat instead, save it first:
`task-session answer KEY "their words"`. A question that no longer matters: `task-session settle KEY "why"`.
Never answer a card yourself, and never take silence, a file or another session as a yes.

## Report

When you are done, or stuck:

`task-session report "What you did, in a few lines" --result "What came out, one plain sentence" --left "nothing"`

You do one step. After the yes to your plan: if it has one chunk, run `task-session topic join NAME --step 1`, do it, then report. If it has more,
report the plan and stop: the person starts each step from Overview, in a session of its own.

Was it the last step, so that the topic is done after it? Then also say how the person can see it, in one plain sentence each:
`task-session topic result NAME "What came out" --see "Where to look, or what to try"`. Without it the topic says "Not said yet whether it is live".

`--left` names what still has to be done. Add `--unfinished` if your step isn't finished. A step is ticked once you have reported and your session is
closed.

## Topics and projects

- A topic is one thing being worked on: `task-session topic new "Name: what it is" --project LABEL`. Its steps from a note:
  `task-session topic steps NAME "Note name"`.
- A project is a note anywhere under `areas/` in the notes folder, one folder per project, that begins like this:

  ```
  ---
  type: project
  area: work
  status: active
  todoist-label: my-project
  ---
  ```

  `todoist-label` is the project's label: small letters, digits and dashes. Code in a repo with the same name as the project's folder, inside
  `repos_folder` of `~/.config/gi/settings.json`, belongs to it: its sessions start there.
- No password, key or card number in a question or a report: such words aren't saved.
