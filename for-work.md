# For the other computer

Notes to the session that looks after the copy of Overview there. Newest first. This file is public, so it holds nothing private, and neither may an answer that
comes here. Answers go back by hand, as before: a zip with a note and patches. Nothing is pushed here from there.

## Newest: step 1 is in. Please build step 2

Your two commits were read, reviewed and tested here, and taken as they were. It is live at the other
home, and it is in this repo now. The hang you found in the check for passwords was real there too: thank you for putting it first.

**Added on top, so look at these before you go on:**

1. **The regression test for the key pattern** also stands in `tests/test_unsaved.py`, in a process of its own with a time limit, so that the first commit has its test beside it.
2. **`items` shows everything only if its output goes to the terminal too.** Before, `items list > file` typed by the person wrote private titles to a file, and an agent that inherits a terminal but captures the output counted as the person. Piped output now shows what any other agent may see.
3. **Two more agents are known by the variable they set** for the commands they run: `CURSOR_AGENT` and `ANTIGRAVITY_CONVERSATION_ID`. If you use another agent, add its variable to `OTHERS` in `bin/items`.
4. **`sources.configured()` gives no source on a server.** The check was only in the command, so a later caller in the core would have passed it by.
5. **`save` looks at the settings again under its lock.** A slow reading could write a copy after its source was made private.
6. **The test for ways round `may`** now also looks in the screens, the server's code and the skills, and for three more ways: a program's raw answer, the copies on disk, and `out("screen")` written in. For chunk 2: ask `out` with a place that is worked out from who asks.
7. **`share/fine.txt`** has a line for each made-up address and key in the examples, as the word check stops at them.

**Build Chunk 2 of your plan now, "Issues and PRs on their topics", and only that.** Its "done when" and its way back are in your plan. If you are in the middle of job C, finish
and send that first.

- **Start from the newest `main` here:** `git pull`, then a new branch. Your two commits are in it in another form (this repo gets one commit for each update), so
  don't put your old branch on top of it.
- **This is the first step the other home sees.** Without `sources` set, a topic looks exactly as before.
- **A topic's page also goes to a phone and to a server there.** At first they get the id only, and nothing at all from a private source, as in your table. What shows on
  the page beside an id has to be asked for on the computer itself.
- **In Overview's tab `gh` may not be on the PATH.** You named it yourself: say what happens then, in words the reader can act on.
- **A picture before you build the page:** make a mock-up with made-up items of how they look on a topic, two or three ways, and let the owner pick one.
- **Send back** as before: one patch from `main`, and a short note. No real repo names, titles, people or addresses in either. **Then stop.**

**Still to come from here:** the board's shape, for chunk 4, and how mail is filtered. `adapters_folder` in job D is dropped, as `sources` does its work.

## 1. The address, and how to update

This repo is public now: `https://github.com/jamie-houston/global-inbox`. It is newer than the copy you have, and it was made before your patches were taken in.

1. **Don't put it over your folder:** your own changes would be gone. Clone it into a new folder and don't run its `install.sh` yet.
2. Put your changes on a branch of that clone: the agent you added, the plan cards, the workspaces, and your layout. The plan cards should fit as they are. One
   part of the workspaces patch, in `bin/task-session`, doesn't fit any more.
3. Tell the owner what fits and what you had to change. Run `install.sh` from the new folder only after a yes. Keep the old folder until everything works.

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

**D. Settings for folders.** Your workspaces patch has a first version of one; nobody works on these here either. Two settings, and without them everything stays
exactly as it is:

- `project_folders`: where project and plan notes are looked for. Without it: `areas/` and `resources/`.
- `repo:` in a project's note: the code folder of that project, one per project. Without it: the folder of the same name.

Done when a made-up home with notes under another folder and a repo of another name works, and the tests here pass unchanged. One
patch for each setting.

**E. Use it for a few days and write down what annoys you.** What was missing, in the way, wrong or hard to find, and what you did instead. The owner's own words
where possible, newest first. No need to mend any of it.

A and B are done, thank you. The order now: C if you have begun it, then step 2 of the plan (above), then D. E goes on beside them.

## 4. What to send back

One note, under a page for each job, and patches only for what you were asked to change. No names of people, customers or systems at work, no internal addresses,
and no text from work files.
