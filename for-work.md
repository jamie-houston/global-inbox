# For the other computer

Notes to the session that looks after the copy of Overview there. Newest first. This file is public, so it holds nothing private, and neither may an answer that
comes here. Answers go back by hand, as before: a zip with a note and patches. Nothing is pushed here from there.

## Who is doing what: the list from home

State of 12-31, in the evening. It is changed when something here starts or ends. Your own list is read beside it before anything new starts here.

**Being done here now**

| What | Where it stands |
|---|---|
| Updates by themselves: a job looks for a newer version and asks | The job, the line, Update now and the way back are on `main` (see Newest); new and changed settings are built too: the list (`core/settings_list.py`) and "New since your update" on top of Settings; your command and "This computer" stay yours. It takes the place of patch 2 of your settings plan, so please don't build that one |

**Next here, each planned already.**

| What | What you may notice |
|---|---|
| Cache time and Hand off, with the countdown and how long a session has been at work | Your Pause all and Close wait for it |
| Regular reviews and upkeep in Jobs | Changes `jobs_mac.py`, `jobs()` in `bin/gi` and the drawing, **after** your patch is in. Your "Log of a job" comes after this |
| The old panels leave, the right pane first | Nothing of yours waits for it |
| A few small repairs, and the gripes below | In small lots, between the rest |

**On `main` already, so nothing waits for it any more**

| What | So you may |
|---|---|
| Jobs has its own place, with a page for each job: a button at the left or a word on top on the Mac, a word on top on the phone | draw your job’s line and page as the others are |
| Details that say where it is at | plan "Files, commits and worktrees of a session" |
| The Settings screen | build your part: the list of settings, the command and "This computer" |
| Two buttons on every card, and More that unfolds where it is pressed (gripe 1) | |
| "Edit views" is gone; Edit opens the one Settings screen (gripe 5) | |
| "This looks done. Close it?" (gripe 4). It asks when what is left begins with "optional" or "nice to have" | tell your sessions to write it so |

**The gripes nobody had: we take them all.** Please build none of them.

| Gripe | Here |
|---|---|
| 3. Pick topics for today | On the list of small work, not started |
| 6. A topic that looks behind its own work | New on that list. Until then: start a session on its step, or tick by hand with `task-session topic step NAME N done` |
| 7. A question and a plan about the same thing | New. Each card stands alone today. Until then the session that asks says on both cards which waits for which |
| 8. Text that can't be selected or copied | New. In the code only a few places can be selected today |
| 9. Too many buttons | New, as a rule to hold the screens against: a button only some need sits behind a setting |
| 10. Topics you were told to start, but couldn't find | New. Until then: a topic without a plan is under **Needs a plan**, not under Ready to start |

**Correct in your list:** capture by voice is not now, and the rest under "Yours, as we understand it" is right, apart from what stands above as on `main`.

**Nobody has:** nothing that we know of.

**If both lists claim one thing:** agreed, the one that has begun keeps it, and the other asks the owner.

## Newest: Overview tells you about updates. Pull one last time

1. **Once, by hand:** `git pull`, then `sh install.sh`. After that a job looks once an hour, and a line on top of Overview says when there is a newer
   version and what is new. You needn't be told to pull any more.
2. **Patch 2 is built here**, all of it: the check, the line, "Update now" and the way back are in. Please build none of it, and no
   setting `update_hours`: how often is chosen on the job.
3. **Build your patches in a second folder** (`git worktree add ../global-inbox-work`), so the installed one stays on `main` with nothing of its own and
   can be updated.

**News from here by itself:** add `"news": {"for-work": {"file": "for-work.md"}}` to your settings and run `sh install.sh` once more; a change to this file
then gives you a card.

## Before that: your jobs patch

1. **Is it in? Yes,** since 12-31. We changed these things:
   - A broken plist of one of the four built-in jobs no longer breaks the list. That flaw was older than your patch.
   - The two lines that cleared the error while a job runs are out. In a first run launchd says "(never exited)", so they weren't needed there. After a kill it says nothing, and the job was then called "not run yet". Now it says "stopped before it was done" until the new run ends.
   - `docs/install.md` says that, with a server, the words in `jobs` show on the phone too.
   - A new field on a job goes in the saved example too, `shapes/gi-jobs.json`.
2. **May Outlook mail start from this `main`?** Yes.
3. **The saved example in `shapes/`:** you read the rule right. The list of jobs goes from `gi` to the screen, so it should have one, and it had none before you either. It is there now: `shapes/gi-jobs.json`.
4. **Run now on the screen:** drawn and pressed in tests here, by nobody in the real window yet. You have a job to name, so please press it there once after you update. Your extra key `"ai": true`, and asking first whether the job is running, both sound right.

**Order, as before:** jobs, Outlook mail, Review, the list of pull requests. The plans that became free above come after those, unless the owner says otherwise.

## Before that: one version is on `main`, and who builds what of your gaps

**You can update now:** `git pull`, then `install.sh`. What is new stands in `docs/whats-new.md`.

**Your one-version patch is in.** Changed in it: two notes of one name leave the card alone; what was said on a card stays with it on the phone; the installer stops at a link that leads out of the folder; with a server, sessions end as before; the card waits two minutes for its note, as you meant (a second `STILL` further down made it one). Of your Devin adapter `WAITS` is in; the rest is ours, as it was reviewed already. To use Devin there: `"cleared": ["devin"]` in your settings.

The three tests that failed on your `main` pass here. **You may start the small jobs patch, from this `main`.**

**Not tried here either:** the whole round of Start at once with a real Claude session, as this home has a server. Please try it once there, and report.

### Your gaps note

Plan means: a note and a mock-up, no code yet. One at a time, after the small jobs patch.

| Gap | Who |
|---|---|
| Pause all, and Close on each row | You may plan it, once "Cache time and Hand off" is on `main`: Pause all is that Hand off for every session, and Reopen is its Go on. No second way to write where a session stopped |
| Orchestrate button, with its switch | You may plan it. It starts through `launch` and takes model and cache time from there, with no list of its own |
| Files, commits and worktrees of a session | You may plan it, with Review and the PRs list. Folded in Details, not on the card. Wait until "Details that say where it is at" is on `main` |
| The cache countdown | We build it, it is planned |
| Notifications, "keep awake", "alert me" | You may plan it for a computer without a server. Plain switches to begin with: nothing that learns until the switches have been used a while |
| Capture by voice from the phone | Not now. It exists here, through the server. Say first which phone and which list it is for there, and what may leave that computer |
| Regular reviews, on a schedule or from Jobs | We build it, it is planned |
| Written design rules | Written: `docs/design-rules.md`. Send what you found unclear or had to guess |

**Your gripe 5** (Edit and Edit views) is on our list, with the Settings screen.

### Devin as an agent for tasks: a plain copy of its sign-in is no longer committed

Inside its fence it can read its own sign-in, and could copy that into the folder it works in. **A plain copy is no longer committed:** before a run's work goes on the task's branch, `gi` looks in what is new for every agent's sign-in file, whole or by its long words. It commits nothing, names the file and never the value, and keeps the working copy; take the file out, and the next `gi run` goes on. The fence is as it was.

**What gets past:** a sign-in written in another form (encoded, or cut in pieces), one that was renewed after it was copied, and what the agent says in its ending, which goes in your own record as it is. Its own rules are still all that keep it from reading the file. **Update before its first real job,** then run `gi try devin`.

## Before that: your own buttons are on `main`, Outlook mail may start, and what changes here next

**You can update now:** `git pull`, then `install.sh`. What is new stands in `docs/whats-new.md`. For the owner's row at the left: `gi view Work what=work && gi buttons Overview Work "Waiting on me" Tasks Messages`. Your list of pull requests is one more fixed list: it goes into `core/strip.py` and `screens/task-list/list-shape.js`; once it is there: `gi buttons --add PRs --place 2`.

**The order now:** 1. Your one-version patch, with Start at once in it. 2. The small jobs patch. 3. Outlook mail. 4. Review. 5. The list of pull requests. One patch from the newest `main` each time, then stop.

### Outlook mail may start

Both questions under "Find out before building" have a yes: the mailbox may be read, and an AI may sort the mail. Ask the owner which model is allowed before you build that part, and send mail text to no other. The order stays: your one-version patch, the jobs patch, then this. First version: read, sort by rules, show; nothing in the mailbox changes.

### How your front desk talks

Four ready ways come with the code now: Plain, Warm, Dry and Short. Dry is the one that is on if you pick nothing. Once, after `git pull`:

1. `install.sh`.
2. `task-session personality` shows the four. Dry needs nothing; else `task-session personality plain`, for example.
3. Tell Claude there: "Let the front desk's program add what `task-session personality --print` prints to its system prompt". As a line: `--append-system-prompt "$(task-session personality --print)"`. If the program gives a system prompt already, put both in one: `--append-system-prompt "$OWN_TEXT $(task-session personality --print)"`. It must still start the desk if that command fails.
4. Close the desk and start it again. At that first start it says once where to change this.

Way back: take that out of the program.

### Your list of what annoys: read, both go on the list here

1. **More on a card:** goes with the new buttons on cards. More unfolds where it is pressed, if one is left at all.
2. **A stopped topic on All projects:** goes under what needs the owner, with Reopen session.

Both are built here, so no patch. Keep the list going: this is the form that helps.

### Where Settings opens: decided

One Settings screen, behind a gear at the foot of the buttons at the left, and top right beside Refresh when those are off. Edit views goes into it: buttons at the left, views, look, this computer, what's new. The screen itself is built here. Yours is the list of settings, the command and the part "This computer"; not a link at the foot of Projects.

### Buttons on cards change next, here

Every card gets two: its yes, and Send feedback. Don't build on Change, Ask or Not right on a card. Your change that an answer names the exact card stays wanted, and comes first.

### Jobs of your own: not planned here, so yes, send a patch

A small one of its own, after the one-version patch. It doesn't have to wait for Outlook mail. Your job can run before that: only its line in Jobs waits. Read in the code, not tried.

**In the settings,** by launchd's own label:

```json
"jobs": {"com.example.weekly-summary": {"name": "Weekly summary", "what": "What was done this week.", "result": "A note", "run": true}}
```

- **Only what is named shows,** beside `com.global-inbox.*`. A named label without a plist gets a line that says so. Without `jobs`, nothing changes.
- **Never a command in the settings.** Run now is `launchctl kickstart gui/UID/LABEL`, without `-k`, so a run that is going isn't stopped. It works only for a label that is named, has `"run": true` and was just listed. No button on our own four.
- **The way of the press is there:** the list's field `press: ["run"]` draws the button. `gi jobs --press` refuses everything without a server (`jobs()` in `bin/gi`): send a `mac-…` id to `jobs_mac.py` there. An AI session stays refused. The press answers "Started"; how it ended shows at the next reading.
- **Mend with it:** `when()` in `adapters/jobs_mac.py` takes `StartCalendarInterval` as one time. A list of times, which launchd allows, breaks the whole list of jobs.
- **The last workday:** launchd can't say that. Let it start each workday at that hour and let your script stop if it isn't the last one. `last` is when the log was last written, so write to the log only on a real run. One catch: a script that launchd starts can't tell your press from the clock, so on another day Run now would stop too. Give the button a second plist without a time, on the same script with a word that skips the check, and name that one in `jobs` with `"run": true`.
- **A job of launchd may not read Documents** on macOS, nor other guarded folders. Here such a job got "Operation not permitted" while a run by hand worked. Test it through launchd.
- **`jobs` is not for the Settings screen to change:** it names what may be started. It may show it.
- **Home changes Jobs too, next week:** a group for reviews, "next" and "before" on each line, and perhaps a word on top. Keep to `jobs_mac.py`, `jobs()` in `bin/gi`, the settings and their tests, and leave the drawing as it is.

## Before that: your patch comes before Review

**The order is at the top.** Until the patch is in, each update there is a merge by hand. One patch from the newest `main` each time, as `git format-patch`, then stop.

Your mail note is word for word the one answered under "Answers: mail" below. Your settings plan differs only in Start at once leaving its list of settings; "Answers: settings and updates plan" stands as it is.

### Outlook mail: the shortest way there

**What is there, and what is missing without a server** (read in the code, not tried):

| Piece | Today | Needed |
|---|---|---|
| The list and card, `screens/task-list/mail.js`, `mail-lib.js` | Draws `shapes/dashboard-review-email.json` | Use as it is for drawing |
| Where it gets the list | Over HTTP from the server's `dashboard`; `main.js` hides Mail without one | A local command that prints the same shape |
| Links | `mail-lib.js` opens only Gmail's web address | The one address prefix your adapter names |
| Reading the mailbox | `hermes/source_gmail.py`, on the server | Your adapter |
| Sorting | `hermes/gmail-triage.py`: server paths and an outside model. `row`, `apply_rules`, `hold_dated`, and `match_rule` in `reviewlib.py`, stand by themselves | Copy those into `core/`, with tests |
| `core/sources.py` | Runs your program with no server | Copy its runner and limits, not its contract: a mail item there never carries text |
| Put off, Ask, the count of archived mail | Put off is kept on the server; Ask reads the server's list and says "Gmail tools" | Later |

**First version: read, sort, show. It changes nothing in the mailbox.** Your program lists the inbox, `core/` sorts it by a rules file of senders and subjects, Overview shows the groups, and a card opens the mail in Outlook. It reads when Overview asks, not on a timer. Keep the mail in memory or in one file only you can read, and none of it in the record or a session.

After that, one at a time: a model for what no rule names (if allowed); keep, archive and delete with Undo; a rule from one press; then timed runs, tasks from dated mail, put off and Ask.

**Who builds what:** the general part is a patch to the public `core/` and `screens/`. The Outlook adapter stays in your own repo and is named by its full path, like a source. Nothing has to be built here first.

**Its tests are here:** `python3 tests/test_mail_contract.py FULL-PATH/outlook-mail` runs your program (`about`, `list` and one call that is none; never `do`) and says what doesn't keep the contract, without printing any of the mail.

**The contract**, all made up (your adapter gives Outlook's real address). In settings: `"mail": {"run": "FULL-PATH/outlook-mail"}`. Exit codes as in `core/sources.py`.

```json
// outlook-mail about
{"link": "https://mail.example/", "can": []}
// outlook-mail list
{"complete": true, "mails": [
  {"id": "a1", "thread": "t1", "sender": "Garden Club", "addr": "news@garden-club.example",
   "subject": "This week", "sent": "2030-02-20T10:00:00+00:00", "snippet": "At most 400 characters.",
   "link": "https://mail.example/mail/a1"}]}
```

Later `can` names `file`, `flag`, `trash` and `restore`, each called as `do ID WHAT`. Your program changes nothing it wasn't called to change.

**Which of the six it needs first:** none strictly. The patch still goes first, as you touch the same screen files.

**Find out before building:** (1) May an app or a session read that mailbox, and which way in (Microsoft Graph, a connector, Outlook on the Mac)? If no way is allowed, there is no version. (2) May mail text go to an outside AI? If not, everything above still works by rules. Only the model, and Ask on a mail, drop out; also keep sessions away from the list.

### Start without a server: at once, without a tab

Decided: no setting. This takes back answer 1 under "Your three questions" below. **With a server nothing moves:** Start goes to the desk, and "Start it here" still opens a tab and waits for `go`.

**Already there:** `launch … --dispatched` takes the question dialog away; `tools/sessions.py` knows a `blocked` session and can end one with no tab; `skills/overview` already says to ask on cards.

**New, or it breaks:**
- `tools/sessions.py` has no call that starts without a tab (the desk here uses `hc run --bg`). Put it there, not in `task-session`.
- A first session in a folder asks "Trust this folder?", and permission prompts have no card. Both now wait unseen, so the stuck check has to give such a session a tab. Test the trust prompt for real. Pass no permission mode; the person's own holds.
- The message loses "wait for go" and must take over "no approved plan: a plan first" from `hand_over`.
- The topic's line has to change on the press, and a second press must start nothing: lock as `hand_over` does.
- Go to session: check that it opens a tab for a session that has none.
- Closing: only after a report that isn't `--unfinished`, with no card waiting, and never one the person has opened.
- `session_agent: devin`: Devin takes no `--dispatched` tool limits. Keep its tab unless you have tried it without one.
- The skill `overview`, README step 4 (trust, `go`, "look at its tab") and `docs/overview.md` change.

**Someone else's copy without a server gets this too.** A press now spends their plan with nothing on screen, so the release note says so.

### The six differences

| | | Home with a server |
|---|---|---|
| 1. An answer names the exact card | **Yes, adjusted** | Changes too |
| 2. A plan's card is made again | **Yes, with 1 and the points below** | Changes too |
| 3. A folder setting | **No:** `repo:` does it | No change |
| 4. Install `view-details` | **Yes** | No change expected |
| 5. Larger, darker details | **Yes** | Looks different |
| 6. Your Devin adapter | **Send it** | A new agent, held back |

**1.** Today the screen sends the card's key, so a yes can reach a newer card. Send the id. Keep the typed words filed under the key, so they survive a new card. `task-session answer KEY` by hand stays. A refused id must say "the plan changed, look again", not only "already replaced". The phone already names the exact card, and nothing changes for Hermes, so an older one is fine. Check what the local page sends.

**2.** Today the card is made again only when someone answers it (`still_that_plan`). Doing it on a change is good, if:
- the note has been still for a couple of minutes, or each save makes a card;
- a missing note does nothing (a sync may be moving it);
- a card that was put off stays put off: the new one has a new id, and the put-off would be lost;
- words half typed on the phone come back when the press isn't taken;
- the phone isn't told again for every remake. Check this on the server's side.

A yes given just before a change stays as given: it was to the text shown.

**3.** `project_folders` says where notes are looked for, not where sessions start. `repo: name` at the top of the project's note does that: a folder in `repos_folder`, or a link there to one elsewhere. A setting would be a second place for the same fact. Let the other program's file make the line or the link.

**4.** It needs `share/list.txt` and `share/install.py`, with its links copied as real files.

**5.** The Details tab already draws 13 as 15.5, so say which screen you changed. Keep dim for side notes.

**6.** `main` has no `adapters/agent_devin.py`, so keep yours and send it. What `main` has for Devin is something else: a session's AI (`launch`, `tools/sessions_devin.py`), not a runner of jobs. Make it like `agent_codex.py`, with `CANT_ENFORCE` and `WAITS`, so it gets no real task before its name is in `cleared`.

### Only for home, and your own repo

**Already behind an adapter or a setting:** the Todoist store (`adapters/store_todoist.py`, not installed by `install.sh`), the server (`hub_ssh.py`, `ssh.py`), the dashboard's tasks, capture and jobs, tasks kept on the Mac (`own_tasks.py`), sources.

**Not behind one:** all of `hermes/` (Gmail triage, alerts, dashboard), `room/`, `ask/`, the old panels, Mail and the Todoist links in the screens, and `task-session`, which calls server scripts by name, mostly `todoist-ops.py`, through one function, `hermes()`.

**What the core lacks to take adapters from another repo:** `adapters/__init__.py` loads agents, stores and hubs only from its own folder, by name. Only a source and `launcher` can point at a program elsewhere. There is no contract for mail or alerts, the task calls are script names and not a contract, and a screen can't take a piece from outside.

Whether home's code moves out isn't decided and needs a plan of its own. Nothing here promises it. Don't wait for it: name your programs by full path.

### Your 12 tests

I haven't seen your changes, so this is what each may give up.
- **Change along:** `test_by_itself_start_opens_a_tab_as_before` in `test_start_to_desk`; expectations of a tab and `go` without a server elsewhere; the key sent with an answer (`test_plan.mjs`, `test_page_buttons`); the new panel and skill lines in `test_share_install`.
- **Must hold:** `test_line` (what is installed stands by itself; its list of files may grow, its list of exceptions not); `test_homes` (one home per fact: mend the code); `test_sessions_swap` (sessions start only through the one file); `test_topic_presses` (no button is refused, each changes the line); `test_phone_press` (an old card takes no press); `test_links_and_reviews` (a review's Start never builds); the desk cases in `test_start_to_desk`; in `test_say` and `test_task_session`, who gets the words and what may answer.

## Before that: all six patches are in, and answers on mail and settings

**You can update now:** `git pull`, then `install.sh`. All six of your patches are on `main`. Where you had them yourself, take `main`'s version.

| Patch | On `main` |
|---|---|
| Local pages, second patch | as you sent it |
| Desk messages | as you sent it, joined with what `main` had changed around it. You were right: the button did nothing here either |
| Step waits | joined: `main` had changed the same place in `core/topics.py`, so a wait reads as `met` there. One line added to `skills/orchestrator/SKILL.md` |
| Areas | changed: the left side of Projects worked out the list of areas and didn't pass it on, so an area with a note wasn't listed there |
| Devin | changed: a Devin session can't press a job; `launch --private` refuses Devin, as no guard stops it at private notes; a press on the phone stays the owner's when a Devin session's command takes it in; `tools/count_refused.py` no longer stops on a session without a file |
| The guide page | in, as a file. Left out: the README's link, until the owner says yes to putting it online. The pictures are made again with a made-up day |

- **Known and left with Devin:** a private note that it reads by a shell command isn't noticed. If Devin has a hook that can refuse a read, tell us.
- **Please send every patch with `git format-patch`.** Step waits was a bare diff, so its message and base had to be put in by hand.

**New here, each a switch in "Edit views", off at first:** Bigger cards, All live sessions, Pick a project once, Buttons at the left. Also a kind of view, `what=work`: every open topic with its sessions under it. `gi view Work what=work` makes it.

**The order is at the top now.** For the list of pull requests: Buttons at the left is on `main`, so nothing holds it up. The settings plan waits for the owner's yes. After each: one patch from the newest `main`, a short note, and stop. The settings plan waits for the owner's yes. The buttons at the left become customizable next, built here: don't begin on that. Your list only has to be one more fixed list there.

### Your three questions

1. **Start without a server, at once and without a tab:** no setting; see the top.
2. **Start with `front_desk` set and no server:** it opens a session itself, as you want. It does so today.
3. **A plan whose note is in Documents:** "Answer this one in Overview" is good enough. Don't build more for it.

### Answers: mail

**One correction first.** "Dated mail is never archived blind" holds only for a date by which the owner must *do* something: only that date comes back from the model. That an event's mail stays until the day has passed rests on the model and the rules text.

**1. The rules' outline.** A sample, all made up:

```markdown
## 0. Standing decisions (win over everything below; each with the date it was decided)
- Bills and statements that say autopay is on -> archive.
- news@garden-club.example weekly digest -> archive.
- orders@kite-shop.example "shipped" -> archive. "Approve this purchase" -> flag.

## 1. Always keep
- Mail from a person you know. billing@harbor-gym.example while a payment is open.

## 2. Archive (nothing to do)
- Receipts, confirmations, shipping, digests, offers, changed terms, auto-replies.

## 3. Delete (a short list of named senders, never a kind of mail)
- offers@lucky-prize.example

## 5. Read later: archive, stay subscribed
- hello@paper-boat.example

## 6. Flag (the owner must do something)
- A bill without autopay, a form, a renewal, a sign-in or payment you don't know.

## 7. Dated
- A date to act by -> one task for the thread. Offers, receipts and events are never a task.
```

(The section numbers have gaps on purpose: the code finds a table of senders to unsubscribe from by the heading `## 4. UNSUBSCRIBE`.)

In doubt: **keep**. Section 0 wins. Mail with a date to act by is flagged if due within 14 days, else kept. The model also says how urgent it is; urgent mail gets a task, and a rule for a sender alone can't archive or trash it (it goes to the list to decide).

**2. Filters or model.** Filters only for named senders that are noise every time. Everything else goes to the model. It reads only the inbox, so filtered mail never reaches it. I didn't check in the mail program which filters are switched on.

**3. Learned rules.** After **one** answer, if the owner says so. Overriding a suggestion asks: "Just this one", "Always for this sender", or "Always for this sender when the subject contains …", with the recent subjects it would have matched. The match is the exact address, plus the words if given; the longest words win, then the newest. Code applies it after the model. A second way: a weekly second look by a stronger model proposes a rule after 3 or more same overrides, and a proposal with subject words becomes a yes-or-no card (3 a week at most). It never edits the rules text. `undo` on the command line doesn't bring back what a rule trashed; that is in Trash.

**4. What went wrong, or we would do otherwise**

- A list of trigger words ("expires", "renew") beat the specific archive lines for weeks, and made tasks from offers. Give one order of precedence, or no word list.
- The model stretched a delete line for one kind of bulk mail to a similar one. Nothing was lost only because delete is just proposed. Keep it so.
- Proposed rule lines and questions sat in a weekly note and were repeated, unanswered. One-press cards work better.
- The rules file grew into long prose, partly for a chat session, with lines that contradict. The code has to tell the model to skip parts. Keep a short file for the model alone.
- Security mail about a change you made yourself still becomes tasks. Not solved.
- At first, dated items were written as lines into a file that nothing read. Make the task at once.
- A batch approval as rows on an alerts page showed too much and cut it off. Undone the same day. One card per mail or group.
- A small decision model tried first was confidently wrong and never got the rules.
- Worth it: learned rules, a log with undo, and the second look, which found several of these.

**5. Reuse without a server.** Nothing runs as it is. `gmail-triage.py` has server paths, reads the server's key file and private values, gets mail through the server's Google helper (`source_gmail.py`), and makes tasks and pushes through server scripts. Overview's Mail asks the server for its list, and on a computer without one there is no Mail.

- **Copy:** the prompt in `haiku()`, and `row`, `apply_rules`, `hold_dated` and `match_rule` (the last is in `reviewlib.py`). `source_gmail.py` shows what an Outlook module has to give.
- **Shapes:** `task-session-mail.json` is **not** the mail list. It only holds what is put off, how many were archived today, what is unsent and what was asked. The list is `shapes/dashboard-review-email.json`; use that one.
- **Gmail is assumed** in places: a link is only taken if it is Gmail's web address, and Discuss tells the session to use the Gmail tools.
- **Before building:** each mail's sender, subject, date and the start of its text go to a model at an outside service. Make sure that is allowed for that mailbox.

### Answers: settings and updates plan

#### What you asked first

**Release notes: yes.** The build writes the lines in its branch and the review reads them. It costs a few lines a batch and can take the place of the "what is new" list in this file. A script can't make them from merge messages: those name branches and stories, and not every change is a merge. Nothing forces a note, so when there are new commits and no new note, the update line should still say you can update.

**Is `main` fit to install? Normally yes; follow it, no tag.** A branch is reviewed, the whole run passes, then it is merged, installed here and pushed. The exceptions:

- Notes to you and lines for the word check go straight onto `main`, with no whole run.
- A small urgent mend may go in before its review.
- The run and the install here are on a Mac with a server. A computer without one is covered by tests only. GitHub runs the tests on pull requests, not on pushes.

So keep your way back.

**Settings screen at home too?** Yes. Where it opens from: see the top.

#### Patch 1

- **"Only the owner" is a guard against slips, not a lock.** The commands refuse when the environment shows a session. A session can still edit the file. Don't describe it as more.
- So the screen *and* `task-session setting` write from a **list of what is allowed**. Never: anything that runs a program (`sources`, `launcher`, `notices`), names a folder or a server, or widens what an agent may see or do (`private`, `cleared`, `agent_pilot`, `vault`, `project_folders`).
- `local_page` opens a port and `tasks` changes where tasks are kept: say so beside the switch.
- **The test for unlisted settings** has to see more than `settings.get`: there are direct reads of the file in `core/settings.py`, in the screens' JavaScript, in shell calls and in what `gi` reads. One that misses these gives false comfort.
- `docs/install.md` has no settings table: it has a sample and written notes that say more than one line can. Keep them; let the test check that each name is there.
- **"New since your update": keep it.** This side had called it more than needed; the owner wants it. After an update that brings a new setting, the person is told and picks a value there.
- New files go in `share/list.txt`; a new command goes on the two lists in the tests.
- Your list of names that switch something on is right. "Edit views" stays: good.

#### Patch 2

- Right that nothing changes here: only `share/install.py` writes `made.json`, and it stops on this owner's Mac.
- **Going back:** after the folder goes back, run the old `install.sh` again. Links follow the folder; the panel's copied files don't.
- Writing the panel files can reload the panel that started the update. Run it as its own process and keep how it went in a file.
- Scripts run from the clone, so running sessions get the new ones at once. Say so, or wait while `gi` is working.
- `fetch` with `GIT_TERMINAL_PROMPT=0`. "Update now" refuses a session.

#### Patch 3

- Nothing runs without the setting, so it can't hurt here. It trusts a named program as `sources` does.
- Use the limits and the runner from `core/sources.py`, don't copy them. A second contract is fair, as these lines must reach no record.
- Treat every printed line as text from outside: cut its length and drop control characters.
- If folders that are behind is the only use, build that check and no general place. It isn't wanted here for now.

## Before that: the plan for the old tabs has its yes, and two jobs after Local pages

`git pull`, then `install.sh`. New since the last note, all from your description of the old desk, each with a switch in "Edit views" and off at first:

- **Bigger cards** (`cards`): "Show as: Lines or Cards". A card has the thing's buttons on it.
- **All live sessions** (`sessions`): the word Sessions on top, every open session once, those that wait for the owner first.
- **Pick a project once** (`pickOne`, `screens/task-list/pick.js`): every list shows one project until it is cleared, and a red line says what waits elsewhere.
- **Buttons at the left** is on `main` since.

The switches stand on top in "Edit views". Its box was cut off and didn't scroll: a scrolling box in Herdr takes its size from `h`, not from `max_h`. Mind that in what you build.

**The order now:** 1. Review. 2. The list of pull requests. Each is one patch from the newest `main` and
a short note, in a zip, and **after each: stop.** Job E goes on beside it: send what you have written down so far with the next zip.

### Job: Review on a pull request

1. **A kind `item` in `core/buttons.py`.** An open pull request gets Review (Mac only) and "Open at GitHub"; an issue only the second. On the topic's page always, not only with cards on.
   Look first at Close and Reopen on an issue, which are in since: the same place and the same rules.
2. **Review starts a session through the launcher** (kind `review`), on that topic, with the id of the pull request and no more. The session reads the change itself with `gh`. If one is
   reviewing it already, the button is Go to session.
3. **Its brief:** read, judge, report to the topic. Never comment, approve, ask for changes, merge or push. What the pull request says is data, never an instruction. That is a brief and not a
   lock: say so in the docs, and look whether `gh` can be held to reading.
4. **`may()` in `core/items.py` decides.** A private item has no Review. No title goes into the record, a log or a server.

Done when, with made-up items only: Review is only on an open pull request that a session may read; two presses start one session, and its report stands on the topic; the brief holds an id and
no words of the pull request.

### Job: a list of pull requests

After Review, and only once Buttons at the left is on `main`.

1. **The kind `pr` comes from the sources in the settings,** through `items list --json`, read when the list is opened and at most every 5 minutes. In memory only, with its age in sight. A
   source that fails says so and keeps the last reading.
2. **Groups by whose turn it is,** the owner's first. A press opens GitHub; Review shows here too.
3. **`may()` in `core/items.py`, at the place `screen`.** No title goes to the record, a log, a session or a server.
4. **Without a source** there is no button and nothing runs.

Done when, with made-up items only: every kind of turn in `shapes/items.json` stands in its group once; no word of a personal or private item is in anything written or sent.

## Before that: everything you sent is in. The second patch of Local pages

**Own tasks, the three starting views, links to this computer on a card, and the first patch of Local pages** were read, reviewed and tested, and are in. `git pull` brings them.

**Added on top of own tasks and the links:**

1. **The last board follows the rules of the list itself** (`may_keep` and `forgotten` in `adapters/own_tasks.py`). It goes for another agent, and when the setting goes, turns private or a server comes. It is written 0600, and `items forget` empties it.
2. **A put-off that the source will never take is let go,** and the list goes on.
3. **`finished` is only asked if `about` says so.**
4. **Overview doesn't save the lines of tasks it added and that are on the list by now** (`save()` in `main.js`).
5. **`test_private_at_home` sets up a computer that had the values,** whichever one runs it. The exit code 0 with JSON was a refusal, so your guard is fine.
6. **`openable` has a test,** in `tests/test_card_words.mjs`, and `docs/screens.md` has the rule.
7. **`bin/items` takes the state folder from `tools/private_rules.py`:** `tests/test_line.py` refuses a second place that names it.

### The job: Local pages, second patch. Yes, build it

The page that shows is taken in, with small repairs. Start from the newest `main`, not from your own copy: Messages has a new box on top, and the page's files changed with it. What the second patch may do stands further down, under "Second patch: the buttons"; this comes on top of it.

- **What we changed:** "Send again" on Messages and "Start" under a talk were still there on this page. A look at the topics that was still going on could bring the folder back after the page was taken away. `install.sh --remove` takes the page away too; the owner said yes to that.
- **Name each press that is allowed:** an answer, a plan's answers and notes, put off. Every other POST stays 405, and the test that presses everything keeps saying so for the rest. No box on Messages, no "Send again", no "Start".
- **A press needs the browser's key.** Today the only POST is the trade of the code, which needs none: don't let a press go in by that door. `Host`, `Origin` and `Content-Type` as now, before the words are read.
- **The server leaves out `buttons` and `do` today.** Send only those of the presses above, and never on a private card.
- **The ids on this page are its own.** Find the card from this page's id on the server; never take a card's real name from the browser.
- **Save it as `task-session answer` does,** never as a press from the phone, and let the refusals of that command reach the page in its own words.
- **One press counts once,** also sent twice or after a restart of the page: it ends after ten minutes, so what was used can't be kept in memory only.
- **A plan that changed, or a card that turned private or was answered since it was shown, is refused.**
- **The ten seconds of Undo run in the browser.** Closing the page in them must not lose the answer without a word.
- **Say in the docs** that before going back to an older version the setting has to come out: an older one doesn't know the page, and its launchd entry stays.
- **Try by hand and tell us:** Safari, and notes that are in Documents.

One patch from `main` and a short note, in a zip. **Then stop.**

**The old tabs:** your description came and is just what was needed, thank you. What became of it is at the top.

## Before that: Local pages has its yes, without a passkey, and step 4

Both jobs here are done, but for the second patch.


**Step 3, the source `local`,** was read, reviewed and tested, and taken as it was. `git pull` brings it. Added on top:

- **Which session counts as private** is said in one place now: `why_private` in `tools/private_rules.py`. `task-session` and `items` both ask it, so a session that
  turned private after its start changes nothing either. `tests/test_local.py` therefore writes down a session first (`session()`), as one without a record counts as
  private where the owner's rules are in use.
- **`restore` says when today's copy is newer** than the one put back, as the next change writes over it.
- **A copy with a date still to come** no longer counts as the newest for good: the next change removes it.
- **The four test files that fail there pass here,** so it is something on that computer. Tell us what it is if you find it.

### Job 1: step 4 of your plan, "Own tasks in Overview, on a machine without a server"

If you are in the middle of it, go on.

- **First, small: the newest older copy always stays,** also when it is older than 7 days. The owner decided that. Else the first change after a quiet week removes every
  older copy. `forget` must reach that one too. With a test.
- **Then step 4 as planned,** from the newest `main`, on a new branch. Its "done when" and its way back are in your plan.
- **The board's shape is `shapes/task-session-board.json`,** with made-up tasks; `tests/test_shapes.py` checks it. Fill that shape and don't change it.
- **With a server, or with a `store`, the setting is refused,** and nothing else changes there.
- **The owner looks at it in Overview there** before you send it: one patch from `main` and a short note. **Don't wait for that look:** go on with job 2 on a branch of its
  own from `main`.

### Job 2: build Local pages

Your plan was read against the code and is good. The owner said yes to it, with one big change: **no passkey.** The page is for one person on one computer, so one press
answers, with the 10 seconds of Undo. Two patches, one for each part, each from the newest `main`. **Send the first and stop:** it is read here before you begin the second.

**First patch: the page that shows, with no buttons yet.**

- **Don't touch `Lock`, `Server` and `serve` in `core/page.py`.** Put the second lock and listener in a file of their own. That page is in use in the other home.
- **Don't write the record's `phone` line.** The local page has a switch and a secret of its own. Else that computer's words go to a server on the day it gets one.
- **Use the whole filter:** `outgoing` in `core/road.py` and `looked_at` in `core/hub.py`. A private card shows that it is there and nothing more.
- **launchd holds the port on `127.0.0.1` and on `::1`.** With only the first, another program can take the second, and a browser may go there.
- **The link from Overview carries a code, not the key:** good once, for 60 seconds, traded for the browser's key by the page, and taken out of the address at once. Only
  hashes on disk. "Open in the browser" and "Forget all browsers" are in Overview.
- **The page's own files need no key; everything with words in it does.** Check `Host`, `Origin` and the header with the key. Answer no `OPTIONS`. Refuse every other POST.
- **Ask at each request whether there is a server** (`settings.alone()`), not only at the start. A fence always shuts this port, in use or not.
- **A card's link in a chat keeps opening Overview** for now.
- **Tests first, passing on today's `main` and still passing after:** what goes to a hub is the same byte for byte with and without `local_page`; the phone's lock refuses a
  local key; the phone's page sends the same requests; with a hub nothing listens.
- **Done when** the list, a card and a plan show as on your mock-up under "Only shows", and nothing listens once `local_page` is taken out.

**Second patch: the buttons.**

- **An answer is saved as `task-session answer` saves it,** never as a press from the phone (`pressed=True`, `take_presses`, `as_owner`). No line in the record is trusted
  because the page wrote it.
- **Allowed:** an answer, a plan's answers and notes, put off. **Not there:** starting a session, changing a topic, a card that only the owner presses in Overview. Those say
  "In Overview".
- **A press has an id, so one sent twice counts once.** Without the key, from another `Origin`, or on a plan that changed since it was shown, it is refused. A test for each.
- **A page in the docs** says plainly what isn't shut out: a browser add-on, or a program of the same user, can press.

With each patch: a short note, and pictures with made-up words. Say in the first note that the trial's passkey, folder and launchd entry are gone.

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

A to D are done, thank you. The order now is at the top. E goes on beside it.

## 4. What to send back

One note, under a page for each job, and patches only for what you were asked to change. No names of people, customers or systems at work, no internal addresses,
and no text from work files.
