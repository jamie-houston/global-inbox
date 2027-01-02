# Overview, screen by screen

Not set up yet? The [README](../README.md) at the top comes first. Everything in the pictures is made up.

Open it in Herdr: press Cmd-Shift-P, type `Overview`, pick **Overview: projects and tasks**.

1. [All projects](#all-projects): what needs you
2. [A question](#a-question)
3. [A plan](#a-plan)
4. [A queue](#a-queue)
5. [A project](#a-project)
6. [A topic](#a-topic)
7. [A topic that is done](#a-topic-that-is-done)
8. [Messages](#messages)
9. [Search](#search)
10. [Jobs: what runs by itself](#jobs-what-runs-by-itself)
11. [In a narrow column](#in-a-narrow-column)
12. [In your browser](#in-your-browser)
13. [What is behind it](#what-is-behind-it)

## All projects

![All projects: what needs you, with one question open](pictures/overview-projects.png)

This is where it opens. **Left:** your projects, by where they stand (with a task list, tasks of no project are under **No project, by area**). **Right:** what needs you.

1. Look at the number beside **Projects**: so many things wait for you.
2. Press a line at the right. It opens in its place.
3. Answer it. The next one opens at once, and **Undo** is there for ten seconds. **Skip** leaves one for later, **Previous** goes back to it.
   **Waiting on me** and **Plans to approve** open their first card by themselves. Private cards, tasks and stopped sessions don't come in such a row.

Under each question stands what it asks of you and how long that takes, as a guess: "yes or no, 10 sec".

Number gone? You are done here. **Finished**, further down, says what came out this week. Lines like that one, with **▸** and a number, are folded: press one to open it.

**Red** needs you, or stopped. **Green** is being worked on, or came out. **Yellow** waits for something else.

- **With the desk:** below what needs you stand the topics the front desk has to do something for: a session ended without a report or sits idle with nothing asked, or nobody took your answer. You have to do nothing. With no front desk, or after a day, such a topic stands under **Needs you**. **Reopen session**, where it stands, goes back into that session.
- **A session that asks in its own window** or at the end of its message, or that stopped on an error, is a card here too. Type your answer on it, or press **No answer needed**. A question in a message comes after two minutes, and not while you have that window in front.
- **Answers nobody took,** on top: what you answered and no session has read. Press one to see its card.
- **N with news** and **Next new**, on top at the right: the topics with something you haven't seen.
- **Put off**, folded further down: what you put off. **Bring it back** takes it up again.


**Too much on the page?** Show a part of it:

1. Press **Filter** and pick: what, which project, in which state. This is also how you keep the page to one project.
2. Want it again tomorrow? Press **Save as a view** and give it a name. It becomes a button on top.
3. Press that button to see it, press it again for everything. **⚙ Settings** renames, moves and deletes them.

**⚙ Settings,** one screen for all of it: the buttons at the left, your views, the look, how the front desk talks, this computer and what is new.

**New here?** The first time Overview opens after a new install, it shows you around: a few pages on how it works, where it looks for your notes and code,
and how it should look. Made-up examples, nothing to clean up. **Back**, **Next** or **Skip all**; closed halfway, it comes back on the same page. After
**Done** or **Skip all** it never opens by itself again. **⚙ Settings**, **Show me around** brings it back, for anyone. A new install starts with the
buttons at the left and the front desk on; an update changes nothing you have.

![The walk-through of a new install: the page about how it should look](pictures/overview-walk.png)

**Rather press than open?** **⚙ Settings** (beside **Refresh**, or at the foot of the buttons at the left) has **Show as: Lines or Cards**. A card has the thing's buttons on it. Where you couldn't see all of what you'd say yes to (a plan, a small change, a long question), it has **Read it** instead. Private things stay lines. It is for the Mac you press it on; **Lines** puts everything back.

![Overview with bigger cards: each thing with its buttons on it](pictures/overview-cards.png)

**Which sessions are open?** **⚙ Settings** has **All live sessions: Off or On**. On puts **Sessions** on top, after Projects, with the number that waits for you. Every open session is there once: those that wait for you, those at work, then the idle ones, in each the longest first. Each has its project, its topic and **Go to session**. A private one says no more than on its project's page. **Off** takes it away again.

**One project at a time?** **⚙ Settings** has **Pick a project once: Off or On**. On puts **All projects ▾** under the words: pick one there, or press it in the list, and Projects, Sessions and Messages show only that project until **✕** or **‹ Projects**. A red line says how much waits for you elsewhere; press it to see everything again. Mail belongs to no project, and Search looks everywhere. **Off** takes it away.

![A picked project, its list of projects open, and what waits elsewhere](pictures/overview-pick.png)

**Buttons at the left?** **⚙ Settings** has **Buttons at the left: Off or On**. On puts **Overview, Sessions, Tasks, Messages, Mail** and **Jobs** in a narrow strip in place of the words on top. **Tasks** is all your tasks, or the picked project's. A red number says how many there need you. Sessions is there only with **All live sessions** on. Without a server there is no **Mail**, and **Tasks** has only those of the agent that works alone (or your own list, if you turned one on). It takes a little room, so drag the column wider if titles break too soon.

**Your own buttons?** Any view can be one. **Edit**, at the foot of the strip, adds a button, moves it with the arrows or takes it off (nothing is deleted; Overview stays), and **Back to the starting buttons** puts the row as it was. Every change has **Undo**. After **Save as a view** there is **Put it at the left**. A view with a button leaves the row over the list, and while you have one pressed that row is gone: **Overview** has it, **Filter** stays. Renaming or deleting a view takes its button along. The same from a terminal: `gi buttons`, `gi buttons --add Work --place 2`, `gi buttons --take-off Messages`, `gi buttons --reset`.

![Buttons at the left, two of them views of your own](pictures/overview-rail.png)

![Every open session in one list, those that wait first](pictures/overview-sessions.png)

**Topics and sessions in one list?** Ask for the view **Work** (`gi view Work what=work`), then press its button. Every open topic is there once, with its sessions under it, and so is every session on no topic. **Needs you** comes first (a session that asks brings its topic there by itself), then what is **With the desk**, then what is **Working now**, then **Sessions on no topic**. **Planned** and **Waiting** are folded: press one to open it. Done isn't in it. Filter narrows it by project or area; a session on no project has no area, and a line says how many that leaves out. It is on the Mac only.

![Topics and their sessions in one list, what needs you first](pictures/overview-work.png)

Six are there from the start:

- **Waiting on me:** what needs an answer from you.
- **Due today:** tasks for today, and late ones.
- **Plans to approve:** plans that wait for your yes.
- **Ready to start:** topics with a next step that you can start.
- **Needs a plan:** topics that are only an idea so far.
- **In Progress:** topics that are being worked on or checked, with their last result.

If something waits for you and your pick hides it, one line on top says so. Nothing in it, but a topic fits? Press **Show topics**.

## A question

It is the open card in the picture above. A session that can't go on without you asks one.

1. Press an answer. Or type your own, or a question back, and press **Send feedback**.
2. Pressed the wrong one? **Undo** stands there for ten seconds. On a card you opened from a link or a search, for 4.

Something to try, and not a question? Press **It works**, or type what you saw and press **Send feedback**.

- **Send feedback** is never a yes. An answer in your own words, and the session goes on; a question, and the reply comes under your words. Its line in the list then says **replied**.
- A card from another agent's queue (`gi`) keeps **Send**: `gi` can't take feedback.
- **Topic: …** on top goes to its topic. **‹** there brings you back to the card.
- **Put off:** not now. It asks for how long, and comes back by itself.

## A plan

![A plan's card, with buttons for each part](pictures/overview-plan.png)

Before a session builds something bigger, it shows you its plan.

1. Press a part to read it.
2. Something to say about a part? Press **+ note** there.
3. Pick under **Choices for you**. The recommended one is picked already.
4. Press **Approve**. It is a yes, and your notes go with it: they are built in.

Not a yes yet? Press **Send feedback**: its session changes the plan or answers you, on the same card. What you type is kept until you send it.

Nothing is built before you approve.

A plan whose note changed gets its new text on the card, two minutes after the last change. A yes counts only for the text you saw.

## A queue

Every topic in one list, by where it stands: the planned ones are numbered, in one order over all your projects. A topic's line says how much work is left and about which day it is done, as a guess from what earlier steps took; with too little to count from, it says neither.

It is a view you make once: press **Filter**, pick **What: topics** and **Group: as a queue**, then **Save as a view**. From a terminal: `gi view Queue what=topic group=queue`.

**What runs now, and what next?** Over all projects the queue says it in two lines on top. Test runs and going live stand among the topics worked on, the planned ones show the first and how many more, and small wishes built together are one line to press.

**Another order?** Press **Move** above the list, then **Top**, **▲** or **▼**. It says which days change, and what waits for a topic you moved down. Nothing changes until **Save this order**; **Cancel** leaves it as it was. If the order changed in the meantime, nothing is saved and **Show it with my moves** puts your moves on the new one. **Move** is on the phone's page too, where the days may come only after you save.

## A project

![A project's page: a box to write in, what needs you, its topics](pictures/overview-project.png)

Press a project at the left.

- **The box on top:** type a question and press **Ask**, or a name and press **New topic**. With a server, **More** there also has **Add as a task**. What you asked stands under the box as a talk, with its reply: press it to read it all. **Make it a topic** there goes on with it.
- **The view buttons:** those of All projects that can show one project. Press one, and press it again for everything.
- **Needs you:** only this project's questions and plans.
- **Below that:** its topics. A topic is one thing being worked on. What is with the desk or worked on now is open; **Planned**, **Waiting** and **Done** are a line each: press one to open it.
- **Go to session** opens the Claude tab that works on it.
- **Decisions,** beside the project's name: what is decided on it and still counts. See [below](#a-projects-decisions).

### A project's decisions

The button is there once the project has a `decisions.md` in its folder, which comes with its first decision. It opens where your details open.

1. Press a subject to open or shut it. The first is open.
2. Looking for one? Type a word in **Search these decisions**. It looks in every subject.
3. Press **⋯** on a line. **Ask** puts a question about it: an answer comes under the line, usually in half a minute. **Change** gives you the line's words to rewrite; **Send** waits 4 seconds, and **Undo** stops it.
4. A table has **Ask about this table**. Change a table in Obsidian: **Open in Obsidian** is on top. A change shows here within seconds.
5. At the foot are the project's **Open questions**: the same cards as on its page. A private one is only the word "Private".

If a line was changed or taken away while you typed, nothing is written and your words stay in the box. Press **Send** again to replace what stands there now.

"Syncthing kept two versions" on top means a second copy of the file lies beside it, under the name shown: compare them and delete one.

## A topic

![A topic's page: where it stands, its steps, your answers, what came out](pictures/overview-topic.png)

Press a topic. From the top:

1. **Whose turn it is,** in one strip, and the one next thing. **Needs you** is for you; **With the desk**, **Working now** and **Waiting** ask nothing of you. The page of a task, a session, a message and a result begins with the same strip.
2. **What is asked of you,** if anything. Something came since you last looked? It says how much is **new since you looked**: press it to go there.
3. **Next:** the steps that are still to do. Tasks that are yours to do stand there under **For you to do**.
4. **Done:** the newest three things that came out.
5. **What you wrote:** your answer, as long as nobody has taken it. Changed your mind? Press **Change my answer**.
6. The rest is folded, each with its number, and with how much of it is new. Press one to open it; it stays as you leave it:
   - **What you decided on:** the plan you approved, word for word as it was then.
   - **Your answers,** each with **Change my answer**.
   - **What came out, in full:** all that the sessions reported.
   - **What it is, notes and issues.**
   - **Who worked on it:** the sessions.
   - **Talks:** what was asked about it. Type in the box under it to ask something; the reply comes there.
7. **Start,** at the bottom, hands the next step to the front desk, which runs it in the background. With no plan yet it says **Make a plan**. Without a front
   desk the press is the go: a session begins at once, without a tab, and asks on cards. **Go to session** shows it.

In the picture the topic waits for an answer, so its buttons are on the question.

You don't see **Start** while a session is open on it, or while its plan waits for your yes. Handed over, the topic says so. **More** has the rest, such as
**Start it here, in a tab**, First, Put off and Done.

## A topic that is done

![Topics that are done: what came out of each, with OK](pictures/overview-done.png)

It stands under **Done** on its project's page. Press it: its page says what came out and how to see it.

- **OK:** you have seen it and it is good. **Undo** stands there for 4 seconds, and **Take the OK back** after that.
- **Put it back on the list:** it isn't good yet. Then press **Start** on its page, and tell the session what is wrong.

All of them in one list, as in the picture: press **Filter** on All projects, then **topics** and **Done**. There **OK to all** signs a whole group at once.

"Not said yet whether it is live" means that no session wrote that one sentence. What was reported is on the topic's page.

## Messages

![Messages: what you said, and what came back](pictures/overview-messages.png)

What you said to a session, and what became of it. Look here when you think an answer got lost.

The box on top takes a quick question: **Ask**. With a server it also has **Add as a task**, for something to do: it goes on your task list, and is not taken for a question. **With you** and **Between agents** switch between your own talks and what sessions said to each other.

- **no answer yet:** the session has it. Other words there say where it is, such as **not picked up yet** or **no answer came**.
- **answered:** press the line to read what came back.
- What was said back and forth about one thing is one line. A blue dot says there is a reply you haven't read.
- A card you answered is here too. The page lists the last 30 days, and nothing is deleted from the record.
- What you asked on a topic, a project or a plan is here too: press it to go there.
- Did a session end without answering? Then a card comes up with **Send again** and **No answer needed**.

**The front desk** is one Claude session that you talk to about everything: what waits, a new topic, a question. It starts no work. On a Mac without a
server it has a switch in **⚙ Settings** (a new install has it on) and a **Front desk** button that opens it; until you press that, it uses nothing of
your plan.

**Do you have a front desk,** one session that you talk to about all the others? It talks Dry unless you pick another: Plain, Warm, Dry or Short. Say "talk like Plain", type `task-session personality` to see all four, or write your own in `~/.config/gi/personality.md`. **⚙ Settings** has the choice too. It counts from the desk's next start.

## Search

![Search: everything with the word in it](pictures/overview-search.png)

Type a word at the top right. It looks in topics, questions, plans, messages and finished work. **Esc** ends it.

## Jobs: what runs by itself

**Jobs** is a word on top, or a button at the left, with a red number if some failed; on the phone it is a word on top. Press it for the list: what failed or is late comes first, then the reviews. Press a job to see what it is for, when it runs, what came of it and when it ran before. It opens where topics do; in a narrow column **‹ Jobs** brings the list back. A review's notes open in Obsidian. A job's page has **What starts it**, on the Mac and the phone alike: **Turn off** (it asks once more) and **Turn on**, and **Change** for how often it runs. Some of the server's jobs also have **Run now**.

It needs jobs to show. They are a server's, timers of this project's own that `install.sh` doesn't set up, and jobs of your own that you name in the settings ([install.md](install.md#settings)). So on a Mac without a server the list can be empty until you name one. Yours can have **Run now**, on the Mac only.

With the setting `shared`, the Mac's page also has **+ Add a shared job**, a job somebody else wrote ([screens.md](screens.md)). Before you add one, its page shows every line of its program and what it can reach, and under **It asks you** you type what it needs from you. It is added switched off. When its repo has a newer one, its page says **A new version is there**, and yours stays until you take it.

A job of your own that you named in the settings then has **Share** on its page. Claude makes a copy that others can use, you see every line of it and **What stays here**. The first time it asks for your employer's name and your own, under **First: words that must never go**. What stops it stands under **Looked for: keys, addresses, folders with your name, and your own list of words**. **Send as a proposal** makes a pull request of those files and nothing else. Until that press nothing is sent; Claude, when it makes the copy, reads the program with the keys it knows taken out.

## In a narrow column

<img src="pictures/overview-column.png" width="340" alt="Overview in a narrow column: one thing at a time">

Make the tab narrow and it shows one thing at a time. Press a line to go in. The **‹** button on top goes back one page at a time, as it does in the wide tab.

## In your browser

For a Mac without a server: what waits for you, on a page in the same Mac's own browser. There you can answer a card or a plan and put one off; everything else you do in Overview. It is off until you turn it on: [the README](../README.md#your-own-work) says how.

## What is behind it

1. **You press.** Overview runs one command for it, `task-session`.
2. **It is written down** in the record: a file on your Mac that lines are only ever added to. Every screen is worked out from it.
3. **The session hears it.** Your answer is typed into it, with a tab or without. Is it closed? Then the answer waits until you reopen it.
4. **The session reports.** Its step gets a tick once it has reported and is closed. One that Start began without a tab is closed for you, unless you opened it.
   Is it stuck where no card can come from, such as "Trust this folder?"? Then it gets a tab within a minute.

There is also `gi`: it gives a task to an agent that works alone, in a copy of your code. Its questions come up in Overview too. `gi --help` has the commands.
