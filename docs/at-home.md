# With a server of your own: tasks, mail, alerts

`install.sh` sets up none of this but [the last part](#new-may-still-change). Most of the rest needs a server of your own (here called Hermes), and your own Todoist, Gmail and other accounts.
[The phone's page](phone.md) needs that server too. The code is in this repo ([how it is run](code.md)). What is private is not: the owner's settings,
rules and prompts for Hermes, the code about money and the house, and their notes, tasks and mail. You bring your own.

[Overview itself](overview.md) comes first. Everything in the pictures is made up.

1. [Overview with your tasks and mail](#overview-with-your-tasks-and-mail)
2. [All tasks](#all-tasks)
3. [Mail](#mail)
4. [Say it to your phone](#say-it-to-your-phone)
5. [Alerts](#alerts)
6. [The dashboard](#the-dashboard)
7. [The front desk](#the-front-desk)
8. [When there is room](#when-there-is-room)
9. [Questions for one other person](#questions-for-one-other-person)
10. [New, may still change](#new-may-still-change)

## Overview with your tasks and mail

![Overview with due tasks and a word for mail](pictures/home-projects.png)

With tasks and mail there are two things more: **Due** and **All other tasks**, from Todoist, and the word **Mail**.

A topic that is done has **Send feedback** in place of Put it back on the list: say what isn't, and it goes to the front desk.

## All tasks

![The table of tasks, with one open](pictures/home-tasks.png)

1. Press **Filter**, then **What**, then tasks.
2. Pick **Where** you are and how much **Time** you have.
3. Press a task. **Done** closes it in Todoist too, **Start with Claude** opens a session for it.

The box to add a task is at the bottom.

## Mail

![Mail: what needs a decision, with a suggestion for each](pictures/home-mail.png)

Hermes sorts your mail three times a day. Only what needs you is here.

1. Press an email. **Why** says why it is here.
2. Press what to do. The lit button is what Hermes suggests.
3. A whole group at once: the button at its right.

**Undo** takes the last one back.

## Say it to your phone

1. Tap the shortcut and say it.
2. It lands in Todoist, and Hermes puts it where it belongs, in about two minutes.
3. Can't it tell? Then it asks you.

Begin with **question** and you get an answer instead of a task.

## Alerts

| Kind | What it does |
|---|---|
| **Alarm** | A push at once, and a task for today: what can't wait, such as the server gone |
| **Nudge** | At most two a day, none before 08:00 |
| **Log** | No push. Only on the dashboard's Alerts page |

Too many of one kind? Switch it off on that Alerts page.

One nudge is about questions: **1 question waits**. It comes if you have left the Mac for 5 minutes, at most once a day and not after 21:00. Tap it to answer.

*Every alert is described in the owner's own notes, which aren't in this repo.*

## The dashboard

<img src="pictures/home-dashboard.png" width="300" alt="The dashboard's first page">

An older web page for the phone and the Mac. It is still there, and it is planned to go: first all but its **Alerts** and **Review** (mail) pages, then Review too, once
[the phone's page](phone.md) has mail. **Alerts** stays. Until then use it for **Alerts**,
**Activity** (what Hermes did) and **System** (is everything running).

*Each page is described in the owner's own notes, which aren't in this repo.*

## The front desk

The one Claude session you talk to. The others report to it, and it hands out the work.

1. Go to its tab, or type the front desk's command in a terminal: its name is `desk` in your `at-home.json` ([settings](install.md#settings)).
2. Say what you want, in your own words.
3. What comes out stands in Overview, under **Finished**. Something wrong there, or a question? Type it under it and press **Send feedback**.

An answer for a session that is closed goes to the front desk.

## When there is room

For something small that can wait. On a topic, press **More**, then **When there is room**.

1. It starts by itself when nothing else works, and only while Overview is open.
2. It looks, and reports on the topic's page.
3. Would a small change in the code solve it? It tries that in a copy, and asks you. Nothing goes in without your yes.

It stops at about 5 dollars of what your plan covers. *More: [sessions.md](sessions.md#when-there-is-room).*

## Questions for one other person

<img src="pictures/home-one-person.png" width="300" alt="The page with questions for one person">

A page where somebody else answers a few questions, with a link and no login.

1. A session writes the question, and you get a card with the exact words.
2. Nothing goes out before you press **Send**.
3. The answers come back to you on one card.

*How it is kept safe, and whether it is online: [ask.md](ask.md).*

## New, may still change

**Views.** The buttons over All projects, each showing one part of it. [How to make one](overview.md#all-projects). Or ask the front desk, in your own words.

![Views: buttons over All projects](pictures/home-views.png)

**Details in the main pane.** Rather read large? Cmd-Shift-P, `Overview settings`, then **Overview: details open in**. With **Main pane** what you press opens in a tab called Details, and the list
stays beside it.

