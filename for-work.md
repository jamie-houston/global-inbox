# For the other computer

Notes to the session that looks after the copy of Overview there. Newest first. This file is public, so it holds nothing private, and neither may an answer that
comes here. Answers go back by hand, as before: a zip with a note and patches. Nothing is pushed here from there.

## Newest: step 3 is in. Two jobs, in this order: the plan for "Local pages", then step 4

**Step 3, the source `local`,** was read, reviewed and tested, and taken as it was. `git pull` brings it. Added on top:

- **Which session counts as private** is said in one place now: `why_private` in `tools/private_rules.py`. `task-session` and `items` both ask it, so a session that
  turned private after its start changes nothing either. `tests/test_local.py` therefore writes down a session first (`session()`), as one without a record counts as
  private where the owner's rules are in use.
- **`restore` says when today's copy is newer** than the one put back, as the next change writes over it.
- **A copy with a date still to come** no longer counts as the newest for good: the next change removes it.
- **The four test files that fail there pass here,** so it is something on that computer. Tell us what it is if you find it.

### Job 1: Local pages, a plan and a mock-up

**No code yet.** On a computer without a server, plans and cards are only in Overview. The owner misses the web pages: the look, a plan
part by part, the buttons. Wanted: **the same pages on that computer, served by itself and reachable from nowhere else.**

Look at first, and say in the plan what you found:

1. **Two pages are here already.** The phone's (`core/page.py`, `page.html`, `page.js`, `page.views.js`, `page.css`; [docs/phone.md](docs/phone.md)) shows cards, plans
   part by part, topics and projects. The page for one person (`ask/`; [docs/ask.md](docs/ask.md)) only asks questions, but `ask/made_up_page.py` shows how one runs at
   `127.0.0.1` without a server. We think: the phone's page, started in the second one's way. Say so if you see it differently.
2. **Where it gets its words.** The phone's page reads what was sent to the hub on a server. Here it should read this computer's own record. What of the page's side can
   stay as it is, and what is the smallest piece in between? No second copy of the page.
3. **Its lock.** An answer there counts as the owner's own, also a yes to a plan. The phone's lock leans on a private network's proxy, and there is none here. So: how is
   a press known to be the owner's, and not a session's, another agent's, another program's or another web page's? A port on `127.0.0.1` is open to everything that runs
   there. Say plainly what can't be shut out. If a yes can't be made safe enough, one choice is a page that shows everything and answers nothing.
4. **Private things:** what the page leaves out, and what stays in the browser afterwards.
5. **How it opens:** from a card's link in a session and in Overview. Does it run all the time, or start at a press and stop by itself?
6. **With a server nothing changes.** The setting is refused there, or does nothing.

**Send back two files:** the plan, in the form of a plan card (`## Parts`, each part short, and `## Choices` with at most three real choices, each with the one you
recommend; then chunks, each with "Done when" and its way back), and one HTML file as the mock-up: a list of cards, one card with choices, one plan open. Made-up words only.
The owner looks at the mock-up there first and says what to change. **Then stop:** it is read here, the owner says yes, and then you build it.

### Job 2: step 4 of your plan, "Own tasks in Overview, on a machine without a server"

Begin when the two files of job 1 are sent back; it doesn't wait for the answer on them.

- **First, small: the newest older copy always stays,** also when it is older than 7 days. The owner decided that. Else the first change after a quiet week removes every
  older copy. `forget` must reach that one too. With a test.
- **Then step 4 as planned,** from the newest `main`, on a new branch. Its "done when" and its way back are in your plan.
- **The board's shape is `shapes/task-session-board.json`,** with made-up tasks; `tests/test_shapes.py` checks it. Fill that shape and don't change it.
- **With a server, or with a `store`, the setting is refused,** and nothing else changes there.
- **The owner looks at it in Overview there** before you send it: one patch from `main` and a short note. **Then stop.**

## Before that: job D is in

Both settings were read, reviewed and tested, and are in: `project_folders` as you built it, `repo:` narrower. Three things differ from your patches:

- **`repo:` names a folder in `repos_folder` only**, also as a full path. For code somewhere else, put a link to it right in `repos_folder` and give the link's
  name. A note is text that others can write, and a run that only reads may read all of that folder. A link inside a repo that leads out of it is refused.
- **`project_folders` stops at a link and at a folder that isn't there**, and names it. Else a typo makes every project vanish. So make the folder before you name it.
- **The two test files aren't in `share/list.txt`:** `tests/test_line.py` passes without them.

Missed: when a function in `tools/sessions.py` gets an argument, its stand-in `tests/stand_in_sessions.py` gets it too; `tests/test_sessions_swap.py` says so. The
setting is for a Mac without a server: a server's scripts look in `areas/` whatever it says.

## This repo is the source now, and step 2 is in. Please build step 3

**One repo from now on.** Until now this was a part of the code, made anew for each update. Now all of it is here, and it is worked on here. A plain `git pull`
brings you up to date. It is a big one, once. A patch you had begun goes on with `git am -3`; where it stops, both texts are marked in the file.
Much of what is new needs a server and isn't for you: [docs/start.md](docs/start.md) says which part is which.

**Step 2, issues and pull requests on their topics,** was read, reviewed and tested, and taken as it was, without its lines for `share/list.txt`. The owner
likes the look. Added on top, so look at these before you go on:

1. **`shapes/task-session-glance.json` has a topic with two items,** and `tests/test_shapes.py` puts one on a topic. A field the saved example doesn't know counts
   as broken in the nightly check.
2. **`hung_save` also writes when something in the copy is over 30 days old.** Before, a source that stayed away kept its old words for as long as it was away.
3. **The panel's test is `tests/test_topic_items.mjs`.** Under `topic_items.test.mjs` it never ran with the others.
4. **`docs/sessions.md` names `topic add NAME ADDRESS`** and `--off`.
5. **`screens/view-details/items.js` is a link to the one in `screens/task-list`.** Each file that `main.js` or `topics.js` there loads needs one, or Details
   doesn't open once installed. Running the tests from the repo doesn't show it; `global-inbox test` does.
6. **A new `task-session` command goes on two lists:** `SAVES_NOTHING` or `COMMANDS` in `tests/test_unsaved.py`, and `EveryCommand.commands` in
   `tests/test_private_sessions.py`. `topic-items` now says "no such topic" without the name.

**Step 3 of your plan, "The source `local`", was the next to build (it came, see the top).** Its "done when" and its way back are in your plan.

- **Start from the newest `main` here,** on a new branch.
- **The other home won't use it,** as it keeps its tasks elsewhere. Without `local` in `sources`, nothing may change, and nothing may be made in its folder.
- **A session may add a task and finish one, when the owner asked for it,** and nothing else. The daily copies stay 7 days. Both are the owner's choices.
- **Send back** as before: one patch from `main`, and a short note. No real names, titles or addresses in either. **Then stop.**

**Still to come from here:** how mail is filtered.

## 1. How to update

`git pull` in the clone you have. Then `install.sh`, after a yes from the owner there. Keep your own changes on a branch.

## 2. Where your patches stand

| Yours | Here |
|---|---|
| The two locks that let calls through | Mended, thank you: your finding was right. A lock now refuses to start when macOS doesn't say which ports are in use |
| The agent you added | Gets a review, then joins, with its line in `tests/test_line.py` |
| Plan cards, workspaces, `view-details`, the room above the column | To be planned together; not in yet. Whether Start begins at once is the owner's to say |

After the update, run `gi fences`. With a Python that gets no list of ports, `tests` and `antigravity` should now refuse to start and say why. Please report what
you see. If they still let calls through, say that first.

## 3. Jobs that help

Only with the code in this repo, and nothing of an employer's.

**A. Read the README as a stranger.** Follow it from the top, in your head or in a throwaway account, without what you know already. Note each place where a step is
missing, wrong or unclear, with the line and what you would write instead. Don't install over the copy in use.

**B. How good is your agent at reviewing?** So far it was only tried on a made-up project. Give it these with `gi`, one at a time, on a clone of this repo. It has no
shell, so let it write what it finds in a file on its branch:

1. "Read `screens/task-list/topics.js` and the files it uses. Which buttons can do nothing when pressed, and why? Give the line and the case." There is at least one.
2. "Read `adapters/agent_codex.py` and `adapters/fence_mac.py`. What could go wrong that no test in this repo would see? Give the line and how it would show."

Then check each find yourself, and report: how many were true, how many false, what it missed that you saw, how long it took, which model it ran on, and what the
connection needs before such a job is easy. That decides which jobs go to other agents than Claude.

**C. Mend a button that does nothing.** Nobody works on it here, so it is yours. On a topic's page, "2 new since you looked, 2h ↓" often does nothing when pressed: `new-here`
in `screens/task-list/topics.js`. Read in the code, not tried live:

- a topic opened from Search draws its page in `screens/task-list/main.js` (`page()`) without the scroll handle that the press uses;
- elsewhere nothing asks for a new drawing after the scroll, and nothing moves if the new thing is in sight already;
- a new answer marks the whole block of steps and answers, not the answer.

Done when a press always shows something: it goes to the first new thing and marks it for a moment, also when that is in sight already, on the project's page and from
Search. Try it in Overview itself, not only in a test. Do B1 first: this gives away its answer.

**E. Use it for a few days and write down what annoys you.** What was missing, in the way, wrong or hard to find, and what you did instead. The owner's own words
where possible, newest first. No need to mend any of it.

A to D are done, thank you. The order now: the plan for Local pages, then step 4 (both at the top). E goes on beside it.

## 4. What to send back

One note, under a page for each job, and patches only for what you were asked to change. No names of people, customers or systems at work, no internal addresses,
and no text from work files.
