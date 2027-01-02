# The panels in Herdr

What each screen looks like and how to use it: [overview.md](overview.md). Here is how they behave, for whoever changes them.

A page that reads data has **Refresh** at its top, the phone's too.

Each folder in `screens/` is a Herdr mod, installed under the same name in `~/.config/herdr-app/mods/`. A panel only draws:
the work is done by `task-session`, `gi`, or the dashboard server on Hermes.

| Folder | What it shows | Runs |
|---|---|---|
| `tasks` | the old Tasks and Projects panels: the task board with a box to add a task, or with `"view": "projects"` the project list. No longer in the layout, as Overview has both; installed until they are taken out | `task-session`; the dashboard server for the add box. Pause shows for a task in Doing with a session, and for one the front desk has or whose session is open |
| `task-cards` | the front desk, projects and everything waiting, as cards | `task-session cards` and its buttons |
| `task-list` | "Overview" (first called "Needs me"): the projects with what needs the owner and every task, messages, and mail to decide under "Mail" | `gi`, `task-session`; the dashboard server for mail |
| `email-review` | the old email Review, with the tabs of the old column in its header. No longer in the layout, as Mail is in Overview; installed until it is taken out | the dashboard server |
| `questions` | questions waiting, recorded ones and live ones | `task-session`, `hc` |
| `task-asks` | the old Asks pane. No longer in the layout, as Overview has a session's questions; installed until it is taken out | `hc`, `task-session` |
| `view-details` | "Details": one question, plan, topic or task, large, in the main pane | what Overview runs for it, less `presses` and `room` |

- **Where a question, plan, topic or task opens** is the layout's option `details` (Settings, Look; "Overview settings" in the palette): `column`, or `main`
  for the one tab Details. Anything but `main`, also a layout without the option, is the column. `opens` in `lib.js` is the one rule, for the column's
  lines and a card's link. The option is added to a layout by hand, with a fresh copy kept:
  `"details": {"kind": "choice", "label": "Overview: details open in", "description": "A question, plan, topic or task you press.", "default": "column", "choices": [{"value": "column", "label": "Column"}, {"value": "main", "label": "Main pane"}]}`.
- With `main` the list stays as it is and marks the open line. Projects, messages, mail, search and answers on no topic stay in the column. Pressed again in the same space the tab is selected;
  from another space a new one opens and the old one closes. After an answer the next question of the list it was pressed in opens, then any other that waits.
- `view-details` is Overview's own code (`base.js` is a link to `task-list/main.js`) with its own drawing. **Two copies, one state:** half-typed words and a plan's marks are
  under `needs-me.typed`, where each copy writes only what changed in it and takes in what the other changed. An answer on its way from one copy
  can't be pressed in the other (`sentThere`). Details takes Overview's reading (`overviewCopies`, in Herdr's memory) and reads by itself only if that is over 25 seconds old.
  Switched back to Column, it closes once what was pressed has gone out; closed by hand, a held answer goes out at once.
- The choices of a pick under Overview's Filter and under the phone's (`numbers`, `offered` in `core/view.js`) say how many things each gives with the other
  picks as they are, and one with none is left out until "Show all", last in the row; "everything" and the picked one always stand. Over a view of tasks
  Overview counts its table, so what is due and doesn't fit isn't in the number. No number: not all it goes by is read. What a view keeps doesn't change. The phone's "Show all" is one, under its drop-downs, for all of them, and it says
  no number beside everything when no view is pressed, as that list has none.
- The tab "Any view" (`view-any`) was taken out: Filter and the saved views do the same. An install takes it off the Mac, `undo` brings it back, and Overview closes a tab of it that was left open.
- What fits a view, its order and its words are `core/view.js`, for every screen, as `core/plan.js` is for plans. `lib-view.js` in each screen is a link to it: what needs the owner is worked out by one set of rules. A line is worded only when it is drawn.
- `task-list` is the column at the left, where the layout has a block of it with the prop `column`: 300 px, 280 to 600, in every
  space. Without that block it is a tab, opened from the command palette: "Overview: projects and tasks" (typing "overview" or "needs me" finds it). The block is
  added to the layout by hand, after an install, on a layout with a fresh copy kept.
- With the column in the layout there is one Overview: the column closes a tab of it when it starts, a tab just opened (the palette) shows
  the column and closes, and a card's link shows the column (`layout.show`) and opens the card there. The column has no "Session:" button.
- Under 700 px (`lib.TWO_SIDES`, the measured width at Herdr's zoom; a tab too) one thing shows at a time: the projects, or a page of one, or
  a card, over the whole width, with "‹ Back" on top, which returns to the same place in the list.
- **One Back** (column, Details and phone alike): each page opened from a page is a step. "‹ name" on top goes to the page before, at
  its line, with half-typed words still in the box. Picking in the list at the left, or a word on top, starts again. The trail holds which pages, never
  their words: a name is read when it is drawn (`trail` in `topics.js`; `level` in `core/page.js`). So do All tasks, Messages, Search and Mail;
  their lines are mark, title and date, and on All projects the project stands under the title. There nothing opens by itself, and an
  answered card gives the list back (Mail goes on to the next email, as when wide).
- A button pressed in Overview, or Enter that sends an answer, runs `task-session looked`, at most once a minute. Opening a line or
  scrolling doesn't count.
- **Which buttons a card has** is one table, `core/buttons.py`: by its kind and its state, with their words, their order, which is the main one (blue), what is under More, and which
  need the Mac. `of(kind, thing)` gives them, `task-session` and `gi` put them on each topic, card, message, result and project as `buttons`, and both screens draw that list and
  add none. It isn't told in which view or pane a card is open, so a card has the same ones everywhere. `tests/test_buttons.mjs` (the Mac) and `tests/page_check.mjs` (the phone) hold
  the screens to the table, `tests/test_topic_presses.py` presses every button of a topic in every state. Of a task the phone gets which of a few lists it has (`tasks.buttons`), as hundreds share them. A word the other side is too old to take isn't offered (`road.VERSION`).
- **A topic that is done** shows what came out, whole, and how to see it, with **OK** and **Send feedback**, or "Take the OK back" once it is signed off; without a sentence it says "Not said yet whether it is live".
  It is the same in every view and on its page, as it goes by the topic (`doneOf` in `core/view.js`). OK waits 4 seconds for Undo. "OK to all N" stands beside a group with more than one to sign, and signs those on the
  screen by their ids (`allOk`; "OK to these N" if the list goes on): it leaves one without a sentence, a private one, and one that finished or got its sentence after what is shown. Signed ones have the status `signed`; under a view of what is done they are
  folded as "Signed off". These lines are tall, so the Mac draws 30 and a press shows the next 30 in their place (`DONE_SHOWN`). `done-*` in `tests/screens_check.mjs` draws 200.
- **What you decided on**, on a topic's page: the plan's text opens under its line, two hundred lines at a time, the picture in the browser (the copy on this Mac, else the server's). On a done topic's line it says "Plan and picture
  kept". The rows are `decidedOf` in `core/view.js`, for both screens; on the phone, what only the Mac has says "On the Mac".
- Under the words, one line says what the picked one shows (`ABOUT` in `lib.js`).
- A family request stands first under Needs you, "From the family", with who asked. Its card, also under All tasks, has Do it, Not
  now, Done and Can't (`task-session request`) and nothing else. The phone's page counts it in what needs the owner too (`core/one_view.py` `for_you`).
- The two cards about [the person outside](ask.md#asking-and-answers): "Send this to NAME?" (Send, Don't ask, Change with words) and "NAME answered" (Go ahead with
  these, Change, Put off, Open the pictures). Their words are drawn as plain text, never as links or markup.
- A task's card has the buttons of that table too, wherever it is opened; `task-session` adds what only this Mac knows (`task_buttons`: is a session on it, can it be paused).
  "Wait until", "Date" and "Place" under "More" ask first, and so does "Put off". "Bring it back" is there on a task that waits, is in the backlog or is put off. Under "More" is also the
  task's note or folder. Where a task with a session was left stands on the card while nobody is on it.
- A session stopped at a question in its own window, a worker's too, is a card under Needs you with its real answers. Which are stopped comes from Herdr's
  live list (`terminals()`, `status: blocked`), looked at every 5 s; what stands in the window is read by `task-session prompt ADDRESS` (`core/prompts.py`), and
  the same command presses: `--is FINGERPRINT` with `--pick N` or `--text WORDS`. It first waits until nobody types there (hc would hold the key back
  and press it seconds later), then reads the window again and presses nothing if anything changed. Only Overview may run it: its parent has to be Herdr
  itself. Words after No are sent only once the session rests, else it says that they weren't sent. A choice has its answers and a line to type. A permission has the whole command, "Yes, this once" and "No", is
  orange, and shows its answers only after a press on "Show the answers" if it wasn't opened by hand. "Don't ask again", several questions in one dialog, a cut-off command,
  more than nine answers and agents other than Claude Code have only Go to session. The words stay in memory: not in the record, a log or anything sent; the phone doesn't have them.
  Overview's tab has the number of what needs you in its name.
- A question a session only wrote in its chat is a card too (`core/chats.py`, the same command). Two minutes after a turn ended, the last message is read from
  Claude's own transcript, once a turn, and only its last 256 KB; no hook. By rule: a "?" in its last two lines, without the "Session: done" line under them, and not one
  it only shows (a quote, code, another session's words). An error (`status: error`) is a card at once, with "Continue". None for a worker, for a session with an open card,
  or while its window is in the tab in front; a new turn takes it away. A session that repeats the question makes no second card, also after a word of yours: you have seen it
  by then. Only a short one ("Shall I go on?") is new after your word. "No answer needed" keeps only a mark of the message, a hash (`needs-me.chats`).
  Words go only if it is still that session, turn and message, looked at once more right before, and only into an empty input line: a half-typed line would go along with them,
  and a menu would take their Enter. `input_free` sees that with `hc attach --observe`, which types and resizes nothing; what is grey there is Claude's own suggestion.
  hc's own check (`--if`) knows only `idle` and `working`: for one that is `done`, a turn that another session begins in the instant between the last look and the sending
  can't be ruled out. A person who types there holds the words back, and after two seconds they are dropped.
- "Projects" (`topics.js`) has at the left (a third, 280 to 480 px) "All projects", then every project by where it stands, then what has
  no project, by area (`leftSide` in `lib.js`, from the `lines` of [the one reading](sessions.md#steps-and-where-a-topic-stands)). More than six in a
  state shows five and "N more". One whose topics all wait has at its right the day the first is back, or "no date". A project with nothing has a line under "Nothing open", and its page says so. At the right is what is picked: All projects, a project, or a topic. The column's width is on a box
  round the scrolled list, and each line takes all of it (on the list itself, the lines filled only part).
  All projects has a button for each [view](agents.md#views) (`list-views.js`), and under them "Filter" (below). While a view's button at the left is pressed the row of
  views is gone, on a project's page too (`alone`); the line with Filter and what it hides stays. The word is `topics` in the
  code; `mode` in the kept state is "need" (everything, or the pressed view, kept as `view`) or "tasks" (the table). A tab
  kept on `needs` or `tasks` opens that. A card opens in its place in the list, and
  a plan's "Approve all" or "Send answers" also stands apart, at the bottom of the right side. The number on the word counts every card that needs
  the owner, shown or folded, and is the sum over the left side.
- With no view pressed All projects shows everything once: what needs the owner, then a line each, with its number, for "All other tasks" (`otherTasks`; pressed: by where they stand, fifty and "N more", then the backlog)
  and what is below. A pressed view shows its things in its own order, fifty and "N more"; a second press, or a word on top, shows everything again. Whatever is
  pressed, answers nobody took stay on top and the rest is folded below. One narrowed by place or minutes has "Due, whatever fits" first, one line if it is more than three. An empty one says what it looks for, and if topics fit its other picks (they are only in a view of topics, so nothing stands twice) "1 topic is in progress. Show topics", in Any view too (`instead` in `lines.js`).
  A view of tasks is the table with its filters set. The line under the buttons says in words what is shown, with its number. `core/view.js` says what fits and `lines.js` makes the things; both are worked out before the
  draw (`prepare`: after a reading, a press and "N more", narrow too), as Herdr stops a draw that takes about 50 ms. `views-*` in `tests/screens_check.mjs` draws them with 200 and 400 tasks.
- A view of `what=work` is topics and sessions in one list, grouped one way (`WORK` in `core/view.js`): the open topics, each with its sessions, and the sessions of `sessionList` on no topic. A session that waits puts its topic under Needs you. Herdr's live list is read while such a view is shown, also with "All live sessions" off, and the 5 s look works it out again. Mac only: the phone's list of sessions runs minutes behind, so `gi` refuses the view for the phone and the Mac's page in a browser leaves it out.
- "Filter" opens a drop-down for each pick that means something (`picks` in `core/view.js`; a pick that no longer does is dropped). What is picked shows at once
  and is kept by nobody (`draft` in `list-views.js`; it comes back with the page, and another view or a word on top drops it) until "Save as a view", or "Change NAME" on
  a pressed one; "Put back" or "Clear" drops it. While it isn't kept, what waits for the owner or is due and isn't in it is one line on top, "Waits for you or is due, and isn't in
  this (N)": with what is in it, that is the number on Projects. The Settings screen renames (Enter or Done), moves and deletes them. Every change is a `gi view` command
  (`list-shaping.js` draws and runs them, `list-shape.js` words them) and leaves an "Undo". `shape-*` in `tests/screens_check.mjs` draws it all.
- Settings (`settings.js`): the gear, at the foot of the buttons at the left or, with those off, beside Refresh. One page that scrolls, in this order: after an update, "New since your update" (`core/settings_list.py`, [install.md](install.md#after-an-update-new-settings-and-changed-defaults); the line's **Choose** opens it), Buttons at the left, Views on this Mac, Look (the switches, and the four ready ways the front desk talks), All settings (every one of the settings file that counts here, in groups, with buttons for the two the screen may write), This computer (read only: its version, server or not, its sources' names) and What's new (`docs/whats-new.md`, eight at a time). "Edit" under the buttons at the left opens it, and so does nothing else; Done, the gear again or any button or word, or a search, closes it, and names typed over are saved. What it reads is `task-session this-computer` (`core/computer.py`), at its opening, at Refresh and after a choice; a choice is `gi jobs --press mac-setting-NAME`.
- Bigger cards: "Show as: Lines or Cards" on the Settings screen, kept as `cards` in `needs-me.view`, only when on. What needs the owner, tasks and topics are then cards with
  the buttons in sight of the opened thing (`cardThing`, `cardButtons` in `lib.js`, from `core/buttons.py`); a press runs what the opened thing runs, and isn't taken
  in the half second after anything on the page moved (`placed`). A plan, a small change and words that aren't whole on the card (`wholeWords`: 64 letters in the column, 100
  wide, with what they are about, no line break) get "Read it" and Put off only. Private (a private topic's tasks too, and everything while the topics aren't read), done and
  folded things, messages and search results stay lines, and the table of tasks has no column names over its cards (the view's order sorts them); sessions, issues and pull requests only get a border. At most 20 cards on a page (`CARDS_MOST`), the rest
  are lines, as Herdr stops a draw that takes about 50 ms; a page of more than 150 lines has
  none, and one that was stopped is drawn again at once, as lines. `cards-*` in `tests/screens_check.mjs` draws the heaviest pages so.
- All live sessions: a switch on the Settings screen, kept as `sessions` in `needs-me.view`, only when on. Off, nothing of it is read. On, the word "Sessions" (`sessionList` in `lib.js`, `drawSessions` in `topics.js`) joins the glance's `running` (every open session of the record, named as on its project's page) with `terminals()` by window; Herdr's state wins, and the 5 s look moves the list. They stand under whose turn it is (`turn` and `kept`, from `why_kept` in `core/topics.py`), with "Yours, on no topic" apart and "Finished, kept until live" folded. One the record hasn't read yet is "a session with no name yet", as it may be a private one. An agent's own `projects-at-a-glance --json` has no `running`. A press in the half second after the list moved does nothing.
- Pick a project once: a switch on the Settings screen, kept as `pickOne` in `needs-me.view`, only when on (`pick.js`). The pick is the open project page (`topics.proj`), nothing beside it; a page of an area or of no project is no pick, and Details narrows nothing. Sessions keeps the rows of that project (a private one only if it stands on the project's page), Messages goes through `whose` (a project chosen in its Filter is the pick; a question from the box on no project still shows), Projects shows the page. Mail and Search stay whole and say so. The second line under the words keeps its room whatever it says, so no list moves when its number changes, and there a project that is gone or renamed is named, after a whole reading only. The red line's press shows everything: an area in Messages' Filter and a view under Projects go too. A pick under another word doesn't count as having looked at the project's page. After two draws in a row that Herdr broke off, the open list of projects closes. With the switch on, "Whose" is always a row, never the popup, which is another copy and can't set the pick.
- Buttons at the left: a switch on the Settings screen, kept as `rail` in `needs-me.view`, only when on (`rail.js`). A strip of 58 px in Overview's own panel stands in place of the words. Which buttons, in what order, is `buttons.json` beside `views.json` (`core/strip.py`): each entry a fixed list's key or a view's name, never a copy of a view; no file, the starting row, and the starting row is kept as no file. `gi buttons` is the one way to change it, on screen and in a terminal, and the screen reads it with the other lists, so a change made elsewhere shows within 10 s. Undo takes back its own change only. A rename or delete of a view changes it in the same go; a file that doesn't read is said and not written over (`--reset` keeps it as `buttons.json.before`). A list's button does what its word does (`choose()`), a view's button what its button over the list does, without the second press for everything; under a pick it is narrowed as on that project's page, and says so where it means nothing there. Tasks is the table of tasks, or under a pick that project's page with its tasks only (not kept over a restart, nor is a view's page: Overview then); another pick, or none, stays where it was. A list's number is what waits or is due in it, a view's what is red among the things it shows, worked out once for a reading; Messages and Mail have the word's own. A list that was taken off and is opened by a link stands at the foot until you leave. With "details" on main, what was last open under each button is kept there as an id (`under`) and opened in Details again, if it is still there; one that is gone, answered or private isn't kept. A press just after the row moved does nothing. The names take two lines of about nine letters; only the buttons scroll, and "Edit" and the gear stay. Not in Details, not on the phone.
- A project's own page has the same buttons, for the views that can show one project (`inProject` in `core/view.js`, both screens): not a view of
  projects, nor one of another project or area. What is pressed there is kept nowhere; All projects' own stays. Its tasks are lines, on the Mac too (no table).
- A view of tasks has a drop-down for priority and for label too (`picks` in `list-shape.js`), kept in its `filters`. Each filter there stands beside the words with a ✕, also one that has no
  drop-down (an agent's name; `gi view … filters=` makes it), and stays until that is pressed. An Undo that is refused stays, to press again.
- What needs the owner there (`oneList`): on top, answers nobody took, not counted. What waits for the owner comes first, then, under "Due",
  the Todoist tasks that are only due. Both by project (`grouped` takes what to group by), the fewest first; in a group plans
  first, then the oldest; more than three shows two, but every plan. More than three due tasks are one line, "Due · 12, 11 late" (`dueFold`). Below: emails to decide, and a line each for
  Finished (the week's reports, grouped the same way) and Put off ("Bring it back" runs `task-session unsnooze`). A card that waits for a reply, and what was answered, are talks in Messages. A task in no project note stands under its label ([sessions.md](sessions.md)).
- **A question's line** is its short line, two rows at most, with its size and age under it: "yes or no, 10 sec · 3h". `gist` and `size` in `core/cards.py` work both out, and `task-session cards`
  and `gi questions` print them as `short` and `size`; no screen has a rule of its own. The short line is the bold opening of the first line, else its first sentence, cut at a word at 90 letters. The size is a guess: 0.3 s a word (of
  a plan its parts and choices), 30 s for each numbered step of a thing to try, at least 10 s. The opened card has all of it, and a button to its topic.
- **What a page folds comes from the state**: `OPEN` in `core/topics.py` (needs, stopped, works), given with the glance as `open`. Every other state is one line with its number and what helps most: "Planned · 3, next: Done list",
  "Waiting · 12, first back <month day> · 4 without a date", "Done · 7, 2 to sign off". Opened, it shows 25 topics, and 25 more at a press. If a press would put more than some 150 lines on a page (`ROWS_MOST`), what else is unfolded there folds, never a question; and after two draws in a row that Herdr broke off, everything unfolded folds (`cut` in `main.js`), or the page would be cut off each time. What is unfolded is kept with the view (`unfolded`). `calm-*` in `tests/screens_check.mjs` draws it folded and unfolded, with 90 topics that wait. The words beside a number and the groups of what waits are in `core/view.js`, as the phone's page has the same; `tests/test_calmer_phone.mjs` holds the two together.
- **Times and the queue** (`core/pace.py`, `timeWords` in `core/view.js`): a topic's line, in a queue and on its project's page, says how much work is left and about which day it is done, never an hour or a date; its page says it step by step and what was counted. Nothing is stored: `glance` counts it from the last days of the record each time, and says nothing where there is too little to count. A view with `group=queue` shows topics by where they stand, "Planned, in this order" numbered over all projects, with "Needs you", "Waiting" and "Done" folded to a line each, 25 topics at a press; any other view says what it said without times. A private topic's time counts in the walk and isn't sent to the phone, nor is since when a private session works.
- **Last news** (`lastNews` in `core/view.js`): a topic's line on its project's page ends in "last news", the day and the time: the newest reply, report or finished step, read or not, or since when the topic stands as it does if that is later. A private topic has none, nor has a line about the queue's times (one in work or planned that says a day or its minutes). Where it doesn't fit beside the topic's words, the Mac puts it under them.
- **A card's date**: both screens say when each card was asked. On the Mac a list's row for a question, plan or waiting card has how long it has waited, and a card's one line on a topic's or project's page ends in the date and time.
- **The desk's line-up** is that view over all projects (not on one project's page): two lines on top say what runs now and what is next (`queueHead` in `core/view.js`). Test runs and going live stand among the topics worked on (`going_now` in `commands/cmd_views.py`), planned topics show the first and "N more", and the small wishes, built together, are one fold (the phone gets only how many: their names stay on the Mac). A press on a topic shows its steps, and under them "Open its page" (`stepRows`). A test run that waits for its turn says so and isn't counted as running. A branch that waits for another says so with `task-session topic blocked NAME "why" --on OTHER`, so it leaves the line until that one is done. With the Mac off the phone says that and shows what was last heard.
- **Jobs in the line-up** (`jobThings` and `byClock` in `core/view.js`): Working now has a job you pressed Run now on, or a session or command started ("by hand"), which stays 10 minutes after it ends with how it went, and any other that runs longer than a minute. "You" is said only where a press on Run now was seen just before the run. "Longer than usual" is half as long again as the middle one of its last runs, and more than a minute. **By the clock** is a fold before what waits: the jobs that run less often than every hour until tomorrow evening, how many checks the front desk has today and tomorrow (never their words), and one line for the jobs that run every hour or more often. A press on a running job unfolds who started it and when it goes next by itself, with "Open its page"; one in By the clock opens its page under Jobs. Times come from Hermes's record of runs and its jobs' kept output, read only (`hermes/jobslist.py`); the Mac's own jobs get "running" from launchd and no time. A run whose process is gone counts as stopped. Where Hermes can't be reached, a Mac is asleep or the reading is older than five minutes, the top says how old it is, and nothing of theirs counts as still running.
- A project's page: "Needs you" with its questions and plans, then a topic in that state with no card here, then due tasks; the topics With the desk and those Working now, each with its open sessions
  under it (name, state, Go to session); then a line each for Planned, Waiting (pressed: by date, after another topic, without a date; `waitsOf` in `core/view.js`), Tasks (in rank order, fifty at first, then the backlog; a press opens the task's card there) and Done, with a topic without a plan under Planned;
  answers and reports on no topic, folded, each with "Put it in a topic"; tasks worked on with no topic; sessions on no topic, each with "Put in a
  project" (`task-session file SESSION LABEL`, or `none`). Under the name of a project (not of an area) a box: "Ask" or Enter (`topic ask`, a quick
  question) and "New topic" (`NAME: what it is`, or one line that is both); under More "Add as a task" (the capture line, then `task-session captured ID LABEL`; Hermes picks the project and
  the label can be lost, which it says) and "When there is room" (`topic room`: the same, and handed over; the name of a topic that is there hands that one over). Under it the talks of the project, a line each: what it began with, the newest words, a dot if new; the newest ten, then "N older". A line opens the talk's own page (`talk:ID`): the chat, the box, "Make it a topic" (`topic make`), and Back to where it was opened from. A topic's page shows its talks as one chat, each with "Reply to this". A card and a message are drawn the same way (`talks.js`): yours right, replies left. On top of Messages on the Mac is a box, Ask (Enter) and Add as a task (`ask-box.js`; a Mac without a server has only Ask). Under a question from it stands what became of it, and the reply in up to six lines, until the talk is opened once; the number beside Messages counts the replies not opened (`boxUnder`, `boxNew` in `core/view.js`). The talk's page has "Not this project" where the words named one. The phone has the same box and lines ([phone.md](phone.md#messages)).
- A topic's page (`topicView` in `lib.js`; `topicView` in `core/page.js` on the phone), in one order for both screens (`PAGE_ORDER` in `core/view.js`): the strip; what needs you, with how much is new since you looked
  (a press opens the folds it is in and goes to it) and its cards; Next; Done, the newest three; what you wrote, until somebody took it; and the rest folded, each with its number and how much of it is new. The strip says whose turn it is in one of five:
  Needs you, With the desk, Working now, Waiting, Done (or Planned, with nothing begun). `stands` in `core/topics.py` works it out, once; `strip` in `core/view.js` words it, and no screen works it out again. The phone gets `turn` and `act` with the topic, of a private one only
  its `list`. With the Mac shut or Hermes away the phone's strip says "as of 14:05" and nothing is green. `tests/test_phone_strip.mjs` holds the two together. Then its buttons by where it stands (`core/buttons.py`). Start is the next step, or
  "Make a plan" (`topic start`), which hands the topic to the front desk; the topic says "Handed over" until a session is on it, and More has "Start it here, in a tab" (`topic start-here`). Without a front desk Start opens the tab itself. Not while a session is open there (then Go to session), on a private topic, or while the plan waits for your yes (its card has the buttons, and the page says so). Where one idle session is open there is also **Hand off** ([sessions.md](sessions.md#hand-off)), and while its note waits Start is called **Go on**. Under More, as far
  as the state has them: "When there is room" ([sessions.md](sessions.md#when-there-is-room)), First (`topic order`), Put off, which asks how long (`topic blocked … --until`), and Done. A blocked one has "Bring it back"
  (`topic unblock`), one that was handed over "Start it now" and "Not any more" in place of Start. Each old answer has "Change"
  (`topic change`), which says that it undoes no work. One whose task is still
  open has a second Done, for the task. Over the right side, while anything is new: "N with news" (the list) and "Next new"; a reply to a quick question counts as news of its project until its page was open. A topic is marked looked at
  when it is opened or left.
- A session's line says how long it has worked or been idle, and of one that waits how long its cache lasts (`sessionTimes` in `core/view.js`). The Mac keeps the end with a transcript's other facts, read again only when it changed (`cache_in` in `tools/sessions.py`), and goes by Herdr's live state; the phone gets the times with the topic's picture, of a private session none, and counts down by itself.
- A job that hasn't started, opened, says where Start is, with a press that goes there: **Go to Start** closes the card, under the worker's line;
  where no pressed view has the job, **Show the views**. The press starts nothing. The phone's page has no jobs and no Start.
- The table of tasks is what a view of tasks shows, and "Filter" with What on tasks (All tasks in the code; `taskList` in `lib.js`): the worker's line, the columns, the
  lines and at the bottom the add box. The view's project or area narrows the table only, not the rest of the page. The list shows fifty lines and "N more";
  every group keeps its name and number. An opened task stands under its line over the full width, and a second press shuts it. Nothing
  opens by itself. Narrowed by place or time, what is due and doesn't fit stands on top under "Due, whatever fits" (due by today, or a
  deadline by tomorrow; only drawn, so the view and the worker don't take it), and one line counts the rest that have no place or time.
- Search, the box at the top right, looks in tasks, questions, plans (with their full text), finished work and messages (`search` in `lib.js`,
  the phone page's rules plus tasks). It looks everywhere, whatever Filter says, but not in Mail. Topics are a group too, and "Your answers", of any age: one opens its topic at the right, or
  itself with "Put it in a topic" and "Open on" its project. Results come in groups with a number each; a
  group's name shows only that one; 50 a group, then "N more". A result opens its card and the search stays. Esc or an emptied box puts the list
  back as it was; a word on top ends the search too. A put-off card can't be opened: its line has "Bring it back". It holds what the tab holds:
  the newest 200 messages and a week of reports. A task list kept from the last opening has titles only until it is read again.
- What was written on a topic, a project or a plan is among the messages (`say` rows with `asked`, [sessions.md](sessions.md#messages)) and is found by its words and its reply, there and on the topic itself. A press opens
  where it was written, with the reply there (`askedAt` in `core/view.js` for both screens, `askedOn` in `lib.js`, `toAsked` in `topics.js`), and Back comes to the list with its search. One its page no longer shows opens as a message.
- An answer pressed on a card (a choice, Approve, typed words, Change) is held back 4 seconds with "Undo", as Done on a task is; so is a changed one.
  A part of a plan that changed since the last card shows "What it said before", folded. What comes of a press is where it was pressed: what you said last on a card, a result
  ("Send feedback"), a topic or a project and its reply stand open under it, what came before is folded, and while there is no reply it says that it comes here, or why
  none does, with "Send again". Its line in a list begins with "replied" until you answer or write again. What you write on a topic's plan is answered in that topic (a `say` line with the card's key) and
  shows on both. What goes elsewhere leaves a line: "Your new topic: NAME ›", "The front desk has it.", "A session has it.", and an added task with "Your tasks ›", kept with the view until it is pressed.
  `tests/places.json` has a row for every button of `core/buttons.py`; a button without one fails the tests. A card, a result, a message and a task on a topic have "Topic: NAME ›" on top, and Back
  there is one step, to the same card in the list it was opened in (`fromCard` in `topics.js`, `toTopic` in `page.js`).
- A finished report of the last week has a box "What isn't right? Or a question" with "Send feedback", and no Ask beside it: `task-session not-right` sends the words and which report to the front desk, told they may be a question (on a Mac without one, to the session that made the report, reopened if it is closed). Under it the talks on that result; an opened job and an area's page have a foot with talks and Ask (`thingFoot`, on the Mac and the phone). `task-session topic --kind=result|job|area -- ask ID words` saves the question: with the result's topic or project, else as one from Messages. An older phone page still sends `ask` on a result; the phone sends `box-on` on the box ("area home | words"), both since road 9. A task's opened line on the phone has its talk and the same box ("task ID | words"): the words go where those of Send feedback on the Mac's task go, its session or the front desk, saved first and told after, so they wait while neither can be reached (`save_task_talk`, `tell`). What is said on a task that names something private, or whose topic is private, stays on the Mac, and is taken off the phone if it turns so later (`task_private`, `turned_since`). On the Mac Enter in that box sends.
- What was said on a card (a question, a plan, a task, a result that wasn't right) is one talk, a line under it (`cardTalk`): open while a reply has the last word, a press folds or opens it. No answer yet, or none came: that and "Send again" stand in sight. A task's card has a box, with its Send feedback beside it and not under More. Under a line of the decisions stand its talks as lines, which open the talk's page.
- A card's words are laid out line by line (`planRules.cardLines`, core/plan.js): steps and bullets as a list, **bold** tinted on the Mac (Herdr's
  font has one weight) and bold on the phone, an old one-paragraph card cut before its bold labels and numbered steps. An address is pressed where
  it stands: https only, and on the Mac plain http to the Mac itself (`localhost`, `*.localhost`, 127.0.0.1, `[::1]`: a dev server) and a `file://` that only shows something (html, pdf, picture, md, txt; never a program, Downloads or
  private/, also not by a link on this Mac: `realpath` is asked first). A link in a plan is shown as its words and where it goes (`lib.planText`), and
  only what shows can be pressed. After 60 lines a card's words are plain (`lib.LINES`): Herdr breaks off a draw that takes too long. The phone says such a file opens on the Mac only. The words of the person outside are never pressable. `ask` keeps a card's lines.
- A card's link in a chat (`task-session ask` and `answers` print it, `route` with them) is the phone page's address with the card's name after
  `#`, which a browser never sends. Cmd-click: `link.js` leaves the name and brings Overview forward, or opens it as the first tab; the tab asks
  `task-session linked NAME` and opens the card under All projects, on top of the list, which is scrolled to it as to any card just opened (its top showing), or says it is answered (with the answer), put off (with "Bring it back"), closed or
  gone. A plain click does nothing: Herdr works that way. Herdr adds `task-list` to `link_handlers` of the layout in use when an install first
  brings the rule; `undo mac` leaves that name there, where it does nothing without the rule. Elsewhere than in Herdr the link opens the page, on that card ([agents.md](agents.md#the-phones-page)).
- With nothing picked the first line at the right opens, and an answered card gives way to the next one (`settle` in `main.js`); for half a second after,
  its buttons don't press. A card with words in its box stays. A list not read yet never counts as a card gone.
- Cards one after another (`row.js`, `cardRow` in both panels): **Waiting on me**, **Plans to approve** or a card pressed in a list begins a row, and an answer,
  Put off or feedback brings the next card at once. The order and the words are `viewRules.row` in `core/view.js`, the same rules as the phone's page.
  What was pressed is held for ten seconds with the name and words of its own card, and goes out sooner when the next one is pressed or the panel closes. **Undo** brings
  that card back with its words. A card answered elsewhere gives way too, unless words are typed in it. Private cards, tasks, topic pages and stopped
  sessions are in no row, and a card opened from a link or a search stands alone. `row` in `needs-me.view` keeps the place, by card id only.
- Whose (all, an area or a project) is behind "Filter" on Messages and narrows Messages only. Projects has one "Filter", the views', with its Project pick. The button
  is lit and names what hides while something does. The worker's line is over the table of tasks only.
- A plan's card shows the plan itself, marked part by part as [on the phone's page](agents.md#a-plan-the-page-can-mark-part-by-part)
  (`card-plan.js`): the same parts, choices and answer, from one file of rules, `core/plan.js`. `lib-plan.js` here is a link to it. The text comes
  from `task-session plan` when the card is opened. "Approve all" or "Send answers" (beside "Approve with my changes"; `planReply` in `core/plan.js`) is inside the card after the last choice and in the bar under it
  (none while the text is being read or can't be; its line says how many choices were picked). Marks and typed words
  are kept with the view; in a newer version of a plan an unchanged part says "as before" and keeps its OK. "Go to session" opens the session
  that asked. A picture in a plan is only its link, and HTML shows as text. `task-cards` still shows the summary only.
- Herdr reloads a panel at each file an install saves, in name order. So a new file that another imports needs a name that sorts before it.
- A task's card, on a project's page and in All tasks, is the same as under Needs you. "Put off" is only on one to do or in progress: no other ever needs the owner.
- In All tasks a click on a column sorts by it, which is a pick like any other; the one that sorts stands out. There is no direction.
- An agent is started on a view of tasks as it is kept: not while its picks are changed, nor on one of "active" projects, which the worker doesn't know.
- An error is in plain words (`plain` in `lib.js`) and goes with the next button or word pressed. A tab still named "Needs me" renames itself.
- Its views and the worker's Start, Stop and "What it did" are `gi`'s (`docs/agents.md`). Nothing starts without a click.
- Each card runs its own command, so two may overlap; one card can't be pressed twice.
- A card the owner discussed waits under the others, uncounted, until `task-session reply` answers it or a day passes. `task-session
  cards` says so (`waits_for_reply`); the front-desk cards show it under Running.
- `email-review` keeps mail in memory only. Its grouping and button words are those of `mail-lib.js`.
- An email's card has a box with Send feedback, and its talk (`talks` of `task-session mail`): the front desk gets sender, subject and link, and reads the email itself. The question and the reply are for this Mac only.
- Mail in `task-list` is `mail.js`. Hermes has the list and does every action; only a click or Enter starts one. `mail-lib.js` has
  the groups and words; `email-review/groups.js` is a link to it until the old panel goes. Snoozed mail
  is kept with the other snoozes (`task-session snooze e:ID,ID WHEN`). It draws 50 lines at most: Herdr stops a slow draw.
  Under the list are the learned rules (Remove asks once more) and the senders to leave (Done, Skip), each a page of its own. The phone's page has the same ([phone.md](phone.md#mail)).
- `task-list` also runs `task-session presses` once a minute, shown or not: it takes in what was pressed on the phone's page ([agents.md](agents.md#what-was-pressed-there)).
- "Messages" in `task-list` draws what `gi messages --json` and `task-session messages` work out; what the states mean is in
  [sessions.md](sessions.md#messages). It has no number. A list that can't be read is named there and nowhere else. It shows 50 a page.
- A question from the box on Messages sees, besides the notes, the open tasks and the main calendar from 14 days back to 60 days ahead (`core/at_hand.py`, and `calendar-ahead.py` on the server), on the Mac and
  the phone alike. They are read for each question, as two files in a folder of its own in the state folder, gone when the run ends; a crash's folder goes at the next question. Claude Code keeps no transcript of such a run, as that would hold what it opened:
  asking on is a new run that is told what was said. Never in them: descriptions, links, guests, comments, what was declined, a task that names a private note or is on a private topic, and its steps; an entry marked private, or that names a private note, is only "Busy". Code writes under the
  reply when they were read, or which couldn't be read within 15 seconds. A title can be a stranger's, so a reply that used them, or goes on one that did, never goes to the front desk by itself: **Send to the front desk** does it.
- The word is `topics` in the code and in the kept view; a view kept on `needs` opens All projects, and `gi mixes` still says `needs`
  of a view of what needs the owner. What is picked (`proj`, `topic`, `pick`) is kept with the view. Filter narrows the projects too. Search finds a topic by its
  name and words. A Todoist label is `topic` in commands and views but "label" on screen, so the two can't be mixed up.
- A task's deadline is beside its date and can be filtered, grouped and sorted by, but not changed: `task-session set` has no word for it.
- On a Mac with no server Overview leaves out what needs one: Mail, the add boxes, and the task list, so All tasks is the agents' own.
  With `"tasks": "local"` in the settings the task list and the box for a task are there, from `sources/local` through `adapters/own_tasks.py`. No session is started from
  such a task yet, so it has no buttons for that.
  That is a settings file that reads and names no `server`, `dashboard`, `page`, `hub` or `store` (`alone` in `lib.js` and `core/settings.py`: one
  rule, held together by `test_alone.mjs`). A file that is gone, doesn't read or names part of it is a broken setup, and says so. Except a lost `hub` or `store`
  beside the rest: `gi status` says "No hub.", Overview doesn't yet.
- "Jobs" (`jobs.js`) is a list of its own on the Mac, a word on top or the button `jobs` at the left, with how many failed in red. A press opens the job as the topic
  `jobs:ID`: beside the list, in Details, or under 700 px in the list's place with "‹ Jobs". One that is gone while open says so. A button row somebody kept isn't changed:
  they add Jobs under Edit. The phone has the word Jobs on top, with that number: the list in place of the projects, a job as a page of its own with "‹ Jobs" (two sides on a wide screen; `jobsList` and `jobPage` in `core/page.js`). Reviews come first (`review` in `JOB_GROUPS`), with one line from their newest note: its "In one line",
  or the first sentence under the heading named for it, else "open the note" (`adapters/job_notes.py`, which opens nothing under `private/`). Earlier runs of other jobs are times only: no word of a job's kept output leaves
  Hermes. Which notes: `_reviews`, and `notes` of a review the front desk starts (`desk`), in the home's `jobs.about.home.json`; `ReviewNotes` in a Mac job's agent.
  It is what runs by itself: Hermes's jobs from `/api/jobs`, asked through `gi jobs --json
  --server`, and each Mac's own from launchd. Some of Hermes's jobs have buttons, the same on the Mac and the phone: Run now, Turn off (asks once
  more, and says what stops) and Turn on. Which job has which is the `press` word in `hermes/jobs.about.json`; the server decides, whatever a screen sends, and says
  what Hermes said. A job that is off stands under Off. An agent's session is refused a press by `gi`.
  **How often** (the box "What starts it" on a job's page, `jobStarts` and `jobEditor` in `core/view.js`): Change offers only the kinds that job's words allow
  (`often`, `mins`, `only_day`), every few minutes, every hour, day, weekday, week or month, with the times; nobody types cron. The price a month is from what a run
  cost; from $5 more a month Save asks once more with the amount on the button. **Back to how it came** (`usual`) is one press. A time no choice stands for is
  shown "(as it is now)". The server takes a choice only against the time the screen showed, makes the cron line itself (`core/often.py`), gives Hermes nothing but the
  schedule and reads the list again before it says "Saved". The guards can't be turned off. Backup and the update check, systemd timers, can be turned off and run every day or week: another time is a drop-in beside the timer (`NAME.timer.d/often.conf`), so its own file stays as it came, and "Off" is told from a timer that stopped by a mark left there. A Mac's own jobs have their buttons in the Mac's own list, and `gi jobs --press mac-LABEL …` does them there, without a server (`adapters/jobs_mac.py`). The phone has Off, On and how often for Overview's own of them, never Run now and nothing for a job the settings name: the press is saved on the server, the row says "Sent", and the Mac does it with its next look (a sleeping Mac when it wakes; while that job runs, after the run). Of each of on/off and the time the newest press counts; a time picked over one the Mac no longer has is refused and said (`road.ON_MAC`). What there is: the Nightly check Off and on (while off, the server is told and no alert waits for it), What Claude cost Off and its weekly day and time, lookups by themselves Off and on, the two jobs that run every minute nothing (the page says why), and of those the settings name under `jobs`, Run now with `"run": true` and off, on and how often with `"change": true`. A job that is off on the Mac has no Run now: launchd starts nothing it has disabled. What was chosen there is in `jobs.json` beside the other state, and `global-inbox timer on` keeps to it. Failed, undelivered and late ones come first, and "all went well" is only said when each job that is on is known to have; "Keep it running" and "On the Mac" are folded.
  **Run now on a review the front desk starts** (`speed-look`: Run now; `monthly-review`: Run now and Run tonight; `stale-look`, the weekly look: Run now and Turn off or on; `core/reviews.py`, with their prices in
  `core/view.js`): from a dollar on the button asks once more. The press starts nothing itself. It becomes the user's message to the front desk
  (`task-session review-run`, which refuses a session), saved first, so with the desk closed it waits there; the desk runs `monthly-review`. Turn off and on are
  no message: the switch is written on the Mac there and then. From the phone it goes
  by the road (`review`, `review-tonight`, `review-off`, `review-on`), which an older Mac is not given. The row says "Sent", "Planned for tonight" or "Runs since HH:MM", and has no button
  meanwhile; "Runs" is the review's own lock, so a run that died is no longer said, and a Mac that is away isn't said to run one. A finished one shows its note as before.
  The rows and words are one set of rules in `core/view.js`, for Overview, Details and the phone. Hermes not reached: the Mac says so and shows its
  own, the phone too. A Mac away for five minutes: its part says as of when. No server in the settings: the Mac's own only. The words for a job are
  `hermes/jobs.about.json`, for a Mac's `adapters/jobs_mac.py`: a new job gets a line there, or the Sunday report says so. A job of your own has its words in the settings.
- Jobs somebody shared (`screens/task-list/shared.js`, [the setting `shared`](install.md#settings)). Without the setting there is no button and nothing is read. With it,
  **+ Add a shared job** under the list opens what the places have, and one press shows all of one before anything of it runs: what it is for, what it can reach, what it asks
  and every line of its files, all as plain words, nothing opened or rendered. **Add, switched off** adds it; **Let Claude read it with me** opens a session with
  Read, Glob and Grep only, on a copy of the files, which can't add it. An added job stands in Jobs with "From …": its page has **Run now**, **Switch on** and **Off**,
  and **Take it off this Mac**, which asks once more. A newer version is looked for when Jobs is opened, once a day at most. Its page then shows the changed lines, in red
  what it reaches more than yours, and **Take the new version** or **Leave mine**; yours stays until you take it. The phone shows an added job like the others, without
  buttons.
- Share a job of your own (`screens/task-list/own-job.js`, `adapters/own_job_mac.py`). With the setting `shared`, the page of a job you named in `jobs` has **Share**, on the
  Mac only. Its page says where to and who can see it there ("may be public" when GitHub's `gh` can't tell), every line that goes, what stays, and what stops it. **Make it with
  Claude** opens a session that has files only, in a copy, and goes by [share-your-job.md](../share-your-job.md); your own job isn't touched. The check has the patterns of
  `tools/check-private.py` and your own words (`~/.local/share/global-inbox/words-that-stay.txt`, or the owner's `private-words.txt` where that is; empty, it first asks for your employer's name and your own),
  also joined, written as codes or in base64. It finds words, not meaning. A program's keys that it knows are taken out of the copy before Claude reads it. **Send as a proposal** is there once nothing stops it: one commit with exactly what was shown, on a branch `share/NAME-…`, and a pull request if `gh` is there and signed in, else it
  names the branch. Anything changed since it was shown sends nothing, and it says so when a job of that name there would be replaced. The commit has your no-reply address, never your mail address. You need the right to push a branch there.
- **A newer version**, on a Mac without a server that has Overview as a git clone: a line on top of Overview, "A new version of Overview: 3 things new"
  with the newest title. It is no card and isn't counted among what waits on you. **Update now**, **What's new** and **Put off** (1 hour, Tomorrow,
  Until the next update); a folder with changes, commits or a branch of its own gets the reason in place of the commands. It is told at the look that
  finds it. After **Update now** it says **Updated** with **OK**, **What's new** and **Go back to the version before** (not where the folder changed
  since); where the install failed, that you have the version you had, and the installer's words, with **Try again**; cut off halfway, **Finish**, and where git left a lock, what to do and the command for it. In Jobs the row **Is there a new Overview?** has **Run now** (looks at once and brings the line back), **Bring it back** where it is put off,
  **Turn off** or **Turn on**, and under **Change** every hour, day or week. Overview reads what the look wrote; it fetches nothing itself. Not on
  the phone or the browser page.
- With the setting [`news`](install.md#settings), Jobs has a row **News in FILE** for each look. Its page has the last look (or since when the repo wasn't
  reached), **Run now**, **Off** (which also puts its open card away) or **Ask me**, and the last five that set it off: time, the two ids, your answer and what
  came of it. The card says which file changed and the two ids, never a word of the file; only you can answer it, not a session.
- `questions` needs a second, 0 px block with `"engine": true`, which notices questions while the tab is closed.
- In `task-list`, a new attribute of a task shows by itself; making it changeable takes a line in the panel and in `task-session set`.
  `preview.js` there is empty when live; `tests/screens_check.mjs` writes made-up states into a throwaway copy.
- `questions` and `task-asks` are adapted from [herdr-agent-ask](https://github.com/sachin-philip/herdr-agent-ask) 0.3.5
  (MIT; the notice is in each folder's `LICENSE`). How a dialog is read in `core/prompts.py` was
  taken from it too, with the notice on top of that file. Its updates are not followed.

## The page in this Mac's own browsers

For a Mac without a server, once its settings have `"local_page": true`: what waits, in a browser on the same Mac, where you can answer it. The phone's own files draw it
(`core/page.js`), with `core/page.local.js` before them; where that is loaded, `LOCAL` in them leaves out all that sends but a card's buttons. The phone's page and its lock aren't touched by it.

- **Three presses, and no other:** an answer to a card, a plan's answers and notes, and Put off. Everything else says to do it in Overview: starting a session, changing a topic, a
  message, a card to or from somebody outside, a change to code, and a private card, which has no button at all.
- **A press is yours,** saved by `task-session local-page press` as `task-session answer` saves one. It is refused if the card was answered or turned private since it was shown, or
  its plan changed. One that is sent twice counts once, also after the page was started again. What is typed gets the same check for passwords and card numbers.
- **Notes in Documents:** macOS keeps the page's program out of them. It can't compare a plan with its note then, so such a plan has no buttons here and is answered in Overview.
- **The ten seconds of Undo run in the browser.** Leaving the tab or closing it sends what waits at once.

- **Overview has two buttons for it** at the foot of Projects: **Open in the browser** and **Forget all browsers** (`in-browser.js`). They run `task-session local-page open` and
  `forget`, which refuse a session. `task-session local-page off` takes all of it away, as does `install.sh --remove`.
- **launchd holds the port,** 8737 on `127.0.0.1` and `::1` (`adapters/local_page_mac.py`), and starts the page when a browser asks; it ends after ten minutes in which none did. So no other
  program can stand in its place. macOS says once that something was added that runs in the background.
- **Who gets in** is at the top of `core/local_page.py`. A browser gets its key for a code that is good once and for a minute; on disk (`~/.local/state/gi/local-page`) are hashes. It keeps out web pages and
  other people's computers.
- **What isn't shut out:** an add-on in your browser, or a program that runs as you, can press in your name. It can read the page's key or your files, and it can run
  `task-session` itself. An answer from this page is no more proof of who gave it than one typed in a terminal. While nothing holds the port, such a program could also show a page of
  its own there.
- **What it shows** went through the filter of what may leave this Mac, as for a phone, and nothing is written in the record for it. A private card is there without a word. The topics are read anew at most every
  20 seconds while a browser asks (`task-session local-page read`); if that fails the page says from when they are.
- **It goes by itself.** At every request it looks whether the settings still ask for it. Once they don't, launchd starts it for that change and it takes away its keys, its agent and the port.
- **An agent's tests can't reach it** (`others` in `adapters/fence_mac.py`), nor take its port, whether it is on or not.
- A card's link in a chat still opens Overview.
- **Before going back to an older version, take `local_page` out** and wait a few seconds. An older version doesn't know the page, so its launchd entry would stay.
- `tests/test_local_page.py` and `.mjs` try all but launchd and a real browser. Those by hand: with the setting on, press Open in the browser, answer a made-up card and a made-up plan and see both in Overview, press Undo on one, reload, press Forget all browsers and reload again; then take the setting out, and
  `nc -z localhost 8737` finds nobody.

## How Herdr loads a panel

An installed panel is a real folder of real copies. Herdr refuses an import through a link that leaves the panel's folder, so
never link these files. Each file is replaced in one step, which Herdr sees as a save: a panel on screen reloads in place, and
one not shown yet starts with the new code when it first shows. No restart. An install fails if `herdr-app status` then
shows a new error.

Herdr writes `gpui-kit.d.ts` and `jsconfig.json` into every panel folder it sees. They help an editor, are ignored by git, and
an install leaves them alone.
