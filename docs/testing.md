# Testing and practice

## Running tests

Run every test locked (below). Those that could reach something real refuse to run any other way.

```bash
global-inbox test                                                      # all of tests/ and tests/hermes/, of the worktree you are in
global-inbox practice run python3 tests/test_route.py                  # one Python file
global-inbox practice run node --test tests/test_panel.mjs             # one file of the panels'
global-inbox practice run python3 tests/hermes/test_reaching.py        # one of the server's
```

**The whole set** is `global-inbox test`; write no script of your own for it.

- It tests the worktree it is typed in, uncommitted changes and all, on the same kind of copy an install makes: what git has or
  would add, and a git of its own that reads the repo's history, for the tests that run an older version. Typed outside a worktree,
  it tests the copy the command is in, which has no git: those tests are skipped there, and only those (`needs_old`), also in `gi`'s test
  of an agent's change.
- The command you type is the installed one. After a change to the runner itself (`tools/one_run.py`), type `./bin/global-inbox test`.
- Each file runs locked, in a home folder and a copy of the code of its own, with its own `TMPDIR`. Six run side by side on a Mac with ten cores or more, else four; those in
  `ALONE` (`tools/one_run.py`) run one at a time after them (`ALONE_SIDE`). A new file that fails only beside others goes there.
- `global-inbox test --part 2/5` runs one of five parts of them, so that five machines can share a run
  (`.github/workflows/check.yml`). The split goes by the seconds in `tools/test_seconds.json`; a file that isn't in it counts as a
  middle one. A part counts for no install, and one with a skipped test fails.
- A line per file with its seconds and how many of its tests were skipped, the output of each that failed, exit code 1 if any did.
  A whole run that passed keeps each file's seconds, a line in `~/.local/state/global-inbox/whole-runs.jsonl`.
  Every file runs, every time. A file in which no test ran (empty, none in it, every one skipped) fails.
- **One whole run at a time on this Mac.** Another one says it waits and starts by itself; an install that has to run the tests goes
  before any that waits. One that skips them waits for no run, only for another install.
  A killed run lets go. A run inside `gi`'s fence can't see the others and doesn't wait.
- **A whole run that passed counts for exactly the same files.** `global-inbox test` writes it down under
  `~/.local/state/global-inbox/passed/`, by one hash of every file in the copy it ran, the macOS, the language, the Python and the node. `install mac` with the same
  hash, within 24 hours and with the same test runner, says `TESTS SKIPPED`, which run it trusts, and goes on to the try on today's data, the
  fences and `check`. Anything else runs everything. A run takes the pass for its files away when it begins, so one that fails or is cut off
  leaves none. A run in which a test was skipped (no git, no browser, a fence) writes nothing, and says so. A record that no run wrote doesn't count;
  that stops a slip, not someone who sets out to fake one. `install hermes` always runs its tests: it runs them on other files.
- **`global-inbox test --tell`** is the whole run a review doesn't wait for. In a committed worktree it starts a process of its own and
  comes back at once. A pass types one line into the front desk and wakes nobody. A failure also types the failed files' last lines
  into the session that started it (else the front desk). A run that dies, a commit made before its turn came and a Mac that slept are
  said too. If the process that was to say it is gone (a restart), the minute's `task-session look` says it (`timer on`). With no front
  desk open, the line waits under `task-session reports`. Notes and output: `~/.local/state/task-session/test-waits/`.
- **`global-inbox test --tell --join BRANCH=COMMIT…`** is one such run for reviewed branches that wait together. It merges them on top of
  `main` in a new branch `join-…`, in a worktree beside the others (`<repo>-wt/`); a conflict is named and nothing is kept. COMMIT is the
  one the review of that branch ended with: a branch that is past it is refused, as the run can publish it. No other
  branch or folder changes, and `main` stays. The line about the run names the branches and their commits; a pass holds exactly
  `join-…`, which `git merge --ff-only` can take while `main` hasn't moved.
- **`global-inbox live BRANCH=COMMIT [--close NAME]…`** is for the front desk, after a review called that commit safe. A process of its own
  waits until exactly those files have a pass that an install would trust, it is between 7:00 and 22:00 and no install or whole run is at work. Then
  `main` takes the commit (fast forward only), `install hermes`, `install mac`, push, `hc kill` of each named session, and a `join-…`
  worktree and branch are removed. Each install has to end with its check's own "ok"; an exit code isn't enough. Before each step it looks again: a quiet Mac
  (45 minutes at most), before 23:00, `main` still on that commit. It stops at the first that is off, undoes nothing, and tells the desk one line.
  An install that hangs for 45 minutes is told, not killed. A session at work by then stays open. Only the front desk's session can type it, and it
  closes neither that one nor one the owner started. It refuses a branch
  with a `By-hand:` line in a commit message, a `main` that has moved, uncommitted changes, and a push without the private check. One at
  a time; `live --off` withdraws one that still waits. Ticking the release step and the topic's result stay the desk's.
- **In the clone that pushes to the public repo, `test --tell` runs on GitHub's Macs** (`tools/github_run.py`): the commit goes up
  as a branch `check/…`, after the private check has read each commit; `check.yml` runs the five parts; the branch is deleted.
  A pass of all five counts for exactly those files, as a run here does. It runs here instead, and says why, when: `.github/`,
  `tools/test_seconds.json`, `bin/global-inbox` or a file it loads (`AS_ON_MAIN` in `tools/github_run.py`) differ from
  `main`; another run has GitHub's Macs; GitHub or the push fails; a part fails, or has no machine after 6 minutes; no answer in 20 minutes.
  A line for each goes to `~/.local/state/global-inbox/github-runs.jsonl`. A pass there says nothing about this Mac's macOS or the
  owner's own values; the try on a copy and the fences still run here, at the install. Off: `git config globalinbox.githubchecks false`.
- A file is given 10 minutes.
- `install mac` runs `tests/` this way. `install hermes` runs `tests/hermes/`, the shapes, the seams and the homes. The ranking scripts in
  `tests/hermes/fixtures/rank/` are started by `tests/hermes/test_rank.py`. One set runs only by hand: `skills/project/bin/test_launch.py`.
- A test that makes a temporary folder removes it (`addCleanup`, `atexit`, `t.after`).
- What a killed run leaves goes too. Python: `tests/clean_up.py`, which `paths.py` imports, takes every folder made with `tempfile`, what
  still runs in them, and the practice `hc` if the run said `clean_up.starts_hc()`; only in a locked run. Node: `goesWithMe(folder)` in `tests/browser.mjs`.
- Wait for the thing itself, never for a time in which it is usually done: `until`, `settle` and `hold` in the tests of `gi`, `tests/ready.py` for a server.
- `test_said.py` starts its own eight parts, for 1,000 random runs, and takes the versions before the move from git (`mac-98`, `mac-101`).
  `test_cards.py` does the same with `mac-103` and `mac-104`: run the two one after the other.
- `test_road.py` starts its own six parts, for 300 random runs of what goes to Hermes for the phone, with a restore of either machine in them; a run's number is its seed
  (`test_road.py random 17 1` does number 17 again). The older Hermes in half of them comes from git, so not in an install's copy.
- `test_presses.py` cuts the Mac off at every write of taking a press in, and in the middle of each. It writes the presses itself; that the page writes
  them is `test_gi_feed.py`'s.
- `test_gi_feed.py` is what the page shows of the Mac's record and takes as a press. Nothing drives the page in a browser.
- `test_sessions_alone.mjs` is somebody else's Mac: only the files of `share/list.txt`, an empty settings file, stand-ins for Herdr and Claude
  (`made_up_herdr.py`, `made_up_claude.py`). One of its tests waits the minute after which a closed session counts as closed.
- Run `test_gi.py` in the foreground: started with `&` it ignores Ctrl-C, and one test fails.
- `test_gi_page.py` plays Tailscale's proxy and `test_gi_page_root.py` runs the two root scripts on stand-ins. Neither can show that the real
  Tailscale and Linux hold the lock; only tries as `hermes` on the server can.
- `node tests/screens_check.mjs` is by hand, and not locked: it has the real `herdr-app` draw the "Overview" screen off screen.
- `node --test tests/page_check.mjs` is by hand too, and not locked: inside the lock it finds no browser, and fails. It drives Playwright's headless shell (`tests/browser.mjs`), never your Chrome, and a second run
  waits for the first. `GI_WIDTHS=374` runs one of its three widths; a script that starts several side by side takes the turn itself (`myTurn`) and gives them `GI_TURN=held`. Any other browser a test needs comes from there.
- `tests/ask_page_linux.sh` is by hand, and needs Docker: `tools/ask-walls`, `ask-page` and its undo on a throwaway Ubuntu with Hermes's systemd. Run it after a change to one of them.
  `test_ask_page_root.py` runs the last two on stand-ins.
- `tests/room_linux.sh` is by hand, and needs Docker: `tools/room` and its undo on a made-up Proxmox with a real container in it, three side by side. What it can't show is at its top. Run it after a change to [the room](room.md).
- `node --test tests/ask_check.mjs` is by hand as well: the page in `ask/` on two made-up devices, with the same browser and the same turn.
- A Python test imports `tests/paths.py` first, which finds the repo's folders. New test files are picked up by name.

## The private check

`tools/check-private.py` runs at every commit and push (`.githooks/`). Only what is new counts: a find the code already held stays.
It needs the word list in `~/.local/share/global-inbox/` and refuses without one. A find that is fine gets a line in `share/fine.txt`.

- On: `python3 tools/check-private.py --on`. It covers every working folder, also one on an older branch, with the hooks of the main one. A push checks the commits made from then on; with the public setting below, every commit that isn't there yet.
- Off: `git config --unset core.hooksPath`. Past it once: `--no-verify`.
- It doesn't see: a private thing that is no word on the list and fits no pattern, a word split over lines or written in code (base64, `%20` before it), what a
  picture shows (it asks for a look), and the names of branches and tags. A rebase or cherry-pick, an author, and a message line that begins with `#` are looked at only at the push.
- In a clone that pushes to the public repo: `git config globalinbox.public true` lets only `main` and `check/…` out and stops excusing this Mac's own mail address, unless it is GitHub's no-reply one.

## The pictures in the docs

`node tests/pictures.mjs` makes every one in `docs/pictures/` again, `node tests/pictures.mjs overview-plan phone-topic` only those two. By hand, after a
screen changed. `how-it-fits.svg` is drawn by hand.

- **A Herdr window opens** for some twenty seconds and closes by itself: a Herdr of its own, with its own home and core. Overview's real files draw a made-up state there and run
  nothing. The phone's page and the dashboard are drawn headless, and nothing leaves this Mac.
- What is on them is `tests/pictures_world.mjs`. Only made-up words go in: a picture is read by no check.
- It needs `magick` (ImageMagick), and says `BIG` for one of 200 KB or more.
- The prints of those named `overview-*` are in `share/fine.txt`. Look at a new one, then put its print there
  ([somebody else's Mac](install.md#somebody-elses-mac)). They show Overview as it is without a server. The day on every picture is made up (`tests/pictures_clock.mjs`).

## The lock

`tools/practice_lock.py` uses macOS `sandbox-exec`: no writing outside one folder, no network but this Mac, no signals
to other programs, no keychain, no `open`. Reading is not locked.

`global-inbox practice run COMMAND` runs a command inside it with a made-up home folder,
`~/.local/share/global-inbox/practice/`. There it finds this working folder's commands, its own `hc`, and stand-ins for
`claude` and `herdr-app` that only write down what they were asked. Nothing real is ever copied in.

## The practice server

In practice, `ssh` runs on a copy of Hermes in `practice/hermes/`: the real scripts, with live addresses swapped for
made-up ones (`swaps()` in `tools/practice_hermes.py`). The build stops if a live address is left. Todoist and Gmail are
made up too, so triage, the fraud check and the audit run there. `tests/test_mail_practice.mjs` presses every Mail button against them. To use it by hand:

```bash
global-inbox practice run python3 tools/practice_hermes.py serve       # the made-up Todoist; Ctrl-C stops it
global-inbox practice run task-session board                           # in another terminal
```

To start over: `global-inbox practice run hc server stop`, then delete the practice folder. That is also how it picks up
changed server scripts, as the copy is made once.

## Shapes

`shapes/NAME.json` is a saved example of what one part hands to another, made from made-up data. `tests/test_shapes.py`
makes each one again and wants the same fields with the same kinds of value; `tests/test_shapes_readers.mjs` and
`tests/test_list.mjs` run the panels' readers on the saved ones. So a renamed field fails a test, by name
(`columns.todo[0].priority: missing`), before it is installed.

- An install also holds the new copy's answers on today's data against these ([install.md](install.md#the-rehearsal)). A field real data
  has and the example lacks stops it: add it to the example or to `rules.json`.
- In an example, the key `*` means any key. `rules.json` lists, per shape, fields real data sometimes lacks (`optional`)
  and objects whose keys are the data's own (`free`).
- `label-names.json` lists the Todoist labels that two or more scripts use, with those scripts.
- `hc-ls` and `hc-get` hold only the fields our code reads. `practice run` compares them with the real `hc`; an install, where
  `hc` is a stand-in, only runs their readers. `ha-push` holds each caller's arguments, compared word for word, as they go by position.
- To change a shape on purpose, then read the diff (NAME is the file's name, like `task-session-cards`):

  ```bash
  global-inbox practice run python3 tests/test_shapes.py print NAME > shapes/NAME.json
  ```

## Gmail calls

`tests/hermes/test_gmail_calls.py` runs every script that reaches Gmail on made-up mail and compares each call and link with the saved list
(`tests/hermes/fixtures/gmail_calls.json`). A change that is meant: `python3 tests/hermes/test_gmail_calls.py write`, then read the diff.

## Seams

A seam is the one way in to a piece: `hermes/taskstore.py` for Todoist, `hermes/source_gmail.py` for Gmail, `task-session` for sessions
(and in it `tools/sessions.py`), `ha-push` for the phone.
`taskstore.py` alone knows Todoist's address, key and ids. Change a task with `todoist-ops.py` and read the list with
`what-now.py`; a script that needs a call of its own uses `taskstore.http` or `pages`, and a shell script `taskstore.py get`.
`alertlib.py` imports it only when it makes a task, so a broken task store can't stop a phone push (`test_reaching.py`). `tests/test_seams.py` searches the code for anything that goes round one (Todoist's address or key, a copied area id, a
task link, `hc`, Herdr, Claude's folders, the push key, Gmail's command, calls and web addresses). Its `ROUND` lists the files that do so today, with how often.

- **Another session app** in the place of `tools/sessions.py` is `tests/stand_in_sessions.py`: `test_sessions_swap.py` runs the real `task-session` on it, with
  `hc`, Herdr and Claude's folders out of reach. A function `task-session` starts to use must be in both files, with the same arguments, or that test names it.
- **The list only gets shorter.** If the test fails on your change, use the seam it names; don't add to the list.
- Took a shortcut out? Lower its number, or the test fails for that too.
- `tests/test_line.py` keeps `gi` apart: `bin/gi`, `bin/job`, `core/` and `adapters/` (without `store_todoist.py`) import, run and read
  nothing else here and nothing in the vault. Its `CROSSES` lists what may. It misses a name the code puts together from parts.
  Overview (`screens/task-list`) may import only what `share/list.txt` names, Herdr's own aside.
- `python3 tests/test_seams.py print` gives the line numbers. Comments, docstrings, `.md` and `.json` files don't count.

`tests/test_homes.py` keeps one home for every fact. It lists each state file, each kind of line in the record, each mark on a message and
each key of state.json, with whether it is that fact's home or a copy, and the second copies we still have. It fails on a new one, on a new
function or screen that works out or words where an answer stands, and when the Mac and the phone differ on a made-up answer or card. Its
message says what to do; `global-inbox practice run python3 tests/test_homes.py print` shows what the code has now.
