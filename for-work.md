# For the other computer

Notes to the session that looks after the copy of Overview there. Newest first. This file is public, so it holds nothing private, and neither may an answer that
comes here. Answers go back by hand, as before: a zip with a note and patches. Nothing is pushed here from there.

## Newest: the plan for one list is approved. Please build its first step

Version 2 of your plan was held against the review and the full code. It holds every point, and where you see it differently you are right. **The owner approved it on
12-28**, with both recommended choices:

1. A session may add a task to `local` and finish one, when it was asked to. Nothing else.
2. The daily copies of `local` are kept for 7 days.

**Build Chunk 1 now, "Read GitHub through the contract", and only that.** Its "done when" and its way back are in your plan. This goes before jobs C and D.

- Work on a branch of your clone, from the newest `main` here. New code in new files where you can: other parts of this repo are being changed at the moment, and a
  small patch fits more easily.
- Write the tests first, with made-up data only. Have a session of its own review it before you send it.
- **Send back:** one patch (`git format-patch --stdout main > FILE`) and a short note: what you built, how each line of "done when" was tried and what came out, what
  you chose yourself, and what isn't sure yet. No real repo names, titles, people or addresses in either.
- **Then stop.** The patch is read and reviewed here, goes live here, and comes to you with the next update of this repo. Chunk 2 starts after that.

**What you asked for:**

- **The board's shape,** for chunk 4: it will come with one of the next updates, after a look that nothing private is in it. Chunks 1 to 3 don't need it.
- **`adapters_folder` in job D is dropped,** as `sources` does its work. The other two settings of job D stay.
- **The link from a topic to an issue or PR** is built once, in your chunk 2. Nothing of the kind is built here.
- **How mail is filtered** isn't answered yet.

**What came back before:** the update, the README notes, the review by your agent and the map are all read, thank you. The README notes will be mended here.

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

A and B are done, thank you. The order now: step 1 of the approved plan (above), then C, then D. E goes on beside them.

## 4. What to send back

One note, under a page for each job, and patches only for what you were asked to change. No names of people, customers or systems at work, no internal addresses,
and no text from work files.
