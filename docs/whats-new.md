# What's new

Newest first.

## A front desk, if you want one

One Claude session you talk to about everything: what waits, a new topic, a question. It starts no work: you still press Start. **⚙ Settings**, turn it
on, then press **Front desk**. A new install has it on; yours stays as it is. It uses your own Claude plan while you talk to it, and nothing while it is
off or not opened ([how](overview.md)).

## The weekly look: nothing out of date

Once a week, and whenever the desk starts it for one project, a look finds cards that something newer has overtaken and puts them on one card to mark, each
with the line that overtakes it. It changes nothing by itself. Jobs has **Run now** and **Turn off** for it, on the Mac and the phone; update both before the phone has them ([how](screens.md)).

## It shows you around

The first time Overview opens after a new install, a few pages say how it works and let you pick how it looks. A new install starts with the buttons at
the left on. Already using it? Nothing changes; **⚙ Settings**, **Show me around** has the pages if you want them ([how](overview.md)).

## A topic's line says when it last had news

Under a project, a topic's line ends in **last news** with the day and time, on the Mac and the phone, so you see how old it is. A card says when it was asked in the Mac's lists and on a topic's page too ([how](screens.md)).

## Copy the words of a card

The words of a card and of a topic's page can be selected over several lines and copied on the Mac. What stands between two lines of ``` is a box with one
**Copy** button, on the Mac and the phone. A very long text ends in a box too, so that it still draws.

## Mail on the phone

The phone's page has **Mail** on top: the same emails, groups and buttons as Overview's Mail on the Mac. A tap opens an email under its line ([how](phone.md#mail)).
At the foot of Mail, on both, are **What Hermes has learned** (your “always” rules, with Remove) and **Senders to leave**. The dashboard's Review page is gone:
its address leads to Alerts.

## Start waits its turn

On a Mac without a server you can press Start on all you want done. Two sessions work at once (the setting `at_once`), never two in the same code; the rest
is in the Queue under **Begins by itself**, each with what it waits for, and begins while Overview is open ([how](sessions.md#start-waits-its-turn)).

## Turn a job off, or say how often it runs

A job's page has **What starts it**: Turn off and Turn on, and **Change** for every few minutes, hour, day, weekday, week or month, with the times. It says what that costs a month
where it uses AI, and **Back to how it came** undoes it. On the Mac and the phone ([how](screens.md)). Overview's own jobs on the Mac have it on both too: from the phone the row says **Sent** until the Mac has done it. One of your own has it on the Mac only, and only with
`"change": true` in its entry of `jobs` ([how](install.md)).

## Every setting on the Settings screen

**All settings** shows each one in its group, with what holds now. `local_page` and `tasks` switch with a press; for the others it says the line to add to your
file. In a terminal: `task-session setting`.

## Hear about news for this computer

With the setting `news`, a job looks every ten minutes whether a file of the public repo changed, and asks you on a card. Yes starts one session that reads the
difference and tells you what is asked of this computer; it changes nothing by itself ([how](install.md)).

## Share a job of your own

With the setting `shared`, the page of a job you named in `jobs` has **Share**. Claude makes a copy for others, you see every line and what stops it (keys, addresses, your own list
of words), and one press sends it as a pull request. Nothing is sent before that ([how](screens.md)).

## Jobs somebody shared

Name a repo in the setting `shared`, and Jobs on the Mac has **+ Add a shared job**. You see all of one before you add it, it is added switched off, and macOS holds
it to what its page says. A newer version waits until you take it. Without AI so far ([how](screens.md), and in the terminal: [`gi shared`](install.md)).

## You are told about a new setting

After an update the top line says so, with **Choose**, and Settings has it on top under **New since your update**: what it does, what holds now, and the values to pick
from, or the line to add to your settings file. Nothing waits for it, and what you set yourself isn't changed.

## Update Overview with a press

The line that tells you about a newer version has **Update now**. Afterwards it says what is new, with **Go back to the version before**. Nothing of
yours in the folder is changed: where something is in the way it says what, and where the install fails you keep the version you had.

## Lookups can start by themselves

Type `gi alone on`, and a task you mark `agent` on the phone, with no project's label, comes back as a card with nobody at the Mac. At most five runs a day, only while
the Mac is awake. It is off until you turn it on; `gi alone off` stops it ([how](agents.md#lookups-that-start-by-themselves)).

## Jobs on the phone is a word on top

Beside **Projects** and **Messages**, with a red number if a job failed. A job opens as a page of its own, with what came of it and what ran before; **‹ Jobs** goes back.
The line at the foot of Projects is gone there too.

## Jobs is a list of its own on the Mac, with the reviews on top

Press **Jobs**, a word on top or a button at the left. A red number says how many failed. Press a job to see what it is for, what came of it and when it ran before;
a review opens its notes. The line at the foot of Projects is gone from the Mac; the phone keeps it for now.
**If you chose your own buttons at the left, Jobs isn't among them yet:** press **Edit** there and add it.

## Overview tells you when there is a newer version

On a Mac without a server, once an hour. A line on top says what is new; it never installs by itself.
**Put off** takes the line away for a while. In **Jobs**, **Is there a new Overview?** looks at once, sets how often, or pauses it.

## The server's old web pages are gone, all but two

**Alerts** and **Email** stay. The start page, Tasks, Board, Projects, Activity and System lead to Alerts: what they showed is in Overview and on the phone's page.
The answer to a question you asked opens the phone's page, or its task in Todoist.

## Your own jobs in Jobs, with Run now

Name your launchd jobs under `jobs` in `~/.config/gi/settings.json` ([how](install.md#settings)) and they stand in **Jobs**, at the foot of Projects, with what each
is for, when it runs and how it last went. With `"run": true` a job has **Run now**, which only you can press. Without `jobs`, nothing changes.

## A view of your own at the left stands alone

While its button is pressed, the row with the other views is gone. **Filter** and the choice of project stay; the views are on **Overview**.

## What a session asks in its window is a card

A choice or a permission has its answers as buttons under **Needs you**, and a line to type. "Don't ask again" stays in the session's own window.

## What a session asks in its chat is a card too

A question at the end of its message is under **Needs you** after two minutes: type the answer there, or press **No answer needed**.
A session that stopped on an error has **Continue**.

## On the Mac, cards come one after another

Press **Waiting on me** or **Plans to approve** and the first card opens. Answer it and the next one is there, as on the phone.
**Undo** stays for ten seconds and brings the card back. **Skip** and **Previous** are on top.

## Every page begins with whose turn it is

A topic's page says on top whose turn it is, **Needs you**, **With the desk**, **Working now**, **Waiting** or **Done**, and the one next thing.
Under it is what is asked of you, what is next and what came out last. The rest is folded, with its number and what is new.
The phone has the same page. If the Mac is shut, it says how old that is.

## Settings are behind one gear

**⚙** is at the foot of the buttons at the left, or beside Refresh: the buttons, the views, the look, how the front desk talks, this computer and what's new.
"Edit views" is gone, and **Edit** under the buttons opens the same screen. The phone's **⚙** has your views, your computers and what's new.

## An agent's sign-in stays out of its work

A plain copy of an agent's sign-in is never committed: if a run's work holds one, nothing is committed and it says why, without showing it.
One in another form (encoded, or cut in pieces) gets past, and so does one renewed after it was copied.

## Tests that ran over aren't failed tries

A change whose tests didn't finish in time now says so, and isn't sent back for repair. The tests after a run no longer count against the agent's 20 minutes; those it asks for while it works still do.

## A card has its yes and Send feedback

Send feedback is never a yes: your words, or a question, go to the session, and the card stays until it has taken them. Put off takes the place of Later and Snooze.
More on a bigger card unfolds there, and an opened card says when it was asked.

## Start begins at once, on a Mac without a server

Press Start and Claude begins, without a tab and without waiting for `go`. So a press now uses your plan with nothing on screen. It asks on cards, and Go to session shows it.
If Claude stops at a question of its own, such as "Trust this folder?", it gets a tab within a minute. When it has reported that its step is finished, it is closed for you, unless you opened it.
With a front desk on a server nothing changes. A Devin session still opens in a tab, and also begins at once.

## A plan's card follows its note

Change a plan's note and leave it alone for two minutes: its card then shows the new text. One you put off stays put off. A yes counts only for the plan you saw; if it changed, nothing is saved and it says so.
What you had typed on the old card on the phone is in the box of the new one.

## Details comes with `install.sh`

The tab where a card opens large is now installed too. On a card, what was looked at and the plan's points are in larger, darker letters.

## Other agents do more

Codex can have tests run while it works. Devin's command line can now be an agent for your tasks: it waits until your settings say
`"cleared": ["devin"]`, as what it reads goes to Cognition. Then type `gi try devin` once first.

## Pick how your front desk talks

Four ready ways: Plain, Warm, Dry and Short. Dry is on until you pick another. Tell the desk "talk like Plain", or type `task-session personality`
to see all four. You can also write your own in `~/.config/gi/personality.md`. It counts from the desk's next start.

## Move a topic in the queue

Press Move above the queue list, on the Mac or the phone, then Top, ▲ or ▼. It says which days change and what waits for a topic you moved down. Nothing changes until Save this order.
On the phone the days sometimes come only after Save. If the order changed in the meantime, nothing is saved and it says so.

## Small things, seen and mended

- An issue on a topic shows its title and Close in Details also when you put it there while the page is open.
- A stopped topic shows on All projects too, under what needs you. Reopen session is beside it on the Mac, and on its own page on the phone.
- On a project's page, a topic in progress with no session at work stands apart, under Open, not running. One that is built says it waits for the install.
- An opened plan shows its key and date in small letters, so you can say which one you mean.

## Your own buttons at the left

Any view can be a button at the left of Overview. Press Edit under the buttons to add, move or take off; Overview itself stays.
No buttons there? ⚙ Settings, then Buttons at the left: On. The one for all your tasks is now called Tasks.
