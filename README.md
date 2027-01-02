# Global Inbox

One tab in [Herdr](https://herdr.dev) that shows your projects, what each Claude Code session is doing, and what it needs from you; the screen is called
Overview. You press Start, a session asks its questions on a card, you press an answer, and you see what came out. Global Inbox keeps all of it in files on
your Mac and has no server. What Claude reads goes to Anthropic, as in any Claude Code session.

This repository holds all of the code. This page sets up the part that works on any Mac: the tab, its commands and the agent. What the rest is, and
how to change the code, is in [docs/code.md](docs/code.md).

There is also [a guide with pictures](https://jamie-houston.github.io/global-inbox/).

![Overview: the projects, and what needs you in each, with one question open to answer](docs/pictures/overview-projects.png)

## What it does

- **Projects and topics:** one page says where each stands and which needs you, what stopped, and what is new since you looked.
- **Questions on a card:** a session asks, you press an answer or type your own, and it goes on. Or put it off, and it comes back by itself. What a session asks
  only in its window or its chat becomes a card too.
- **Plans:** read the plan, or part by part, change or ask about it, and approve before anything bigger is built.
- **Sessions:** start Claude on a topic's next step, go to its tab, and read what came out.
- **Messages:** what you said, what came back, and what is still unanswered.
- **Decisions:** what is decided on a project, in one file, by subject.
- **A queue:** the planned topics of all projects in one order, and about which day each is done once there is enough to count from. Move one and see what changes.
- **Search and saved views:** find a word, or keep a filter as a button.
- **Your own buttons:** put the views you use most in a strip at the left.
- **Quick questions:** ask about a project or a topic without opening a session.
- **An agent that works alone:** give it a task, and it works on a branch of its own or looks something up.

Each screen with a picture: [docs/overview.md](docs/overview.md). Setting it up is below.

## The pieces

| Piece | What it is | Where it is |
|---|---|---|
| Overview | The tab you look at and press in | In Herdr |
| `task-session` | The command behind its buttons, which your sessions use too | This folder, `bin/` |
| The record | What was asked, answered and reported | `~/.local/state/task-session` and `~/.local/state/gi` |
| `gi` | The agent that works alone | This folder, `bin/` |
| Skill `overview` | Tells a session how to ask and report | This folder, `share/skills/` |
| Your notes folder | A note for each project, and its decisions | `~/overview-notes` |
| Herdr and Claude Code | Other people's, which you need first | Steps 2 and 3 below |

**Before you start:** Claude can read and change files here, with the same permissions as any Claude Code session you start yourself. Use it only on code
your employer allows it on.

You need a Mac with an Apple chip, and a Claude account that includes Claude Code. It takes four downloads.

## What it touches on your Mac

- **Reads:** your notes folder (`areas/` and `resources/` in it, or the folders you [name yourself](#your-own-work)), and what Claude Code itself keeps of every session on this Mac (`~/.claude/sessions` and
  `~/.claude/projects`), also of those you started elsewhere. That is how it knows how a session is doing.
- **Sends:** Overview itself sends nothing. Claude sends what it reads to Anthropic, under your account.
- **Costs:** what your sessions use of your Claude plan. No session starts by itself: you press a button. An answer you press makes
  the session that asked go on. **Ask**, on a topic or a project, starts a short run that can only read, stopped after two minutes or $0.25 at list price, which
  your plan covers. Which model each kind of session gets: `~/global-inbox/skills/project/bin/launch --list`.
- **Changes in Claude's settings:** one line in `~/.claude/settings.json`, under `hooks`, `SessionStart`. It runs whenever a Claude session starts on this Mac,
  yours too, and writes down which session it is, when it began and for which project, in `~/.local/state/task-session`. It gives Claude no permission. Every
  session can also see one new skill, `overview`.
- **Is no lock:** Claude Code's own permissions decide what Claude may do, not the cards. If it says `auto mode on` under Claude's box, which can be how it
  starts, Claude runs what it judges safe without asking you; Shift-Tab there changes that. A session could answer its own card, though it is told never to.
- **Runs from this folder:** whoever can change it can run things as you, so don't keep it in a shared folder. `install.sh` takes macOS's "downloaded" mark
  off it: only run it if you trust who gave it to you.
- **Stop it:** close a session's tab and that session stops (one with no tab gets it from **Go to session**). Close the Overview tab and nothing looks any more. [Take it off](#take-it-off) removes the rest.

## Set it up

Each command goes in Terminal: press Cmd-Space, type `Terminal`, press Enter. Paste one line at a time and press Enter.

Steps 1 to 3 are other people's installers. They weren't tried on a brand-new Mac or one that an employer manages, so a window there can look a little
different.

**1. Apple's command line tools**

```sh
xcode-select --install
```

You should see: a window that asks to install. Click Install and wait until it says it is done.
"Already installed" is fine too.

**2. Claude Code**

Type `claude --version` first. If it says a number, type `claude`: if it opens without asking you to sign in, type `/exit` and go on to step 3.

```sh
curl -fsSL https://claude.ai/install.sh | bash
```

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zprofile
```

You should see: "Claude Code successfully installed". If it also says to paste a line about PATH, the second line above has done that.

Close Terminal's window, open a new one, and type `claude`.

You should see, one after the other:

1. A choice of colours: press Enter.
2. How you want to sign in: pick the account you have. At work, the one your employer gave you.
3. Your browser: sign in there, then go back to Terminal.
4. Some security notes: press Enter.
5. "Trust this folder?": press Enter (No, exit). You are signed in, and that was all it was for.

**3. Herdr**

```sh
curl -fsSL https://releases.herdr.dev/app/install.sh | sh
```

```sh
open ~/Applications/Herdr.app
```

You should see: Herdr's window with a welcome. Press Next (on the page about other machines: Not now) until the button says **Open a space**. Press it.
You now have a tab with a terminal.

**4. Global Inbox**

This is the folder that this guide is in. It has to stand in your home folder and be called `global-inbox`:

- **You have it as a folder:** in Finder press Cmd-Shift-H, which is your home folder. Drag this folder there and name it `global-inbox`.
- **You get it with git:**

  ```sh
  git clone https://github.com/jamie-houston/global-inbox.git ~/global-inbox
  ```

It runs from there, so keep it. Then, in Terminal:

```sh
sh ~/global-inbox/install.sh
```

You should see:

```
Overview is installed from ~/global-inbox. Keep that folder: it runs from there.
Made your settings: ~/.config/gi/settings.json
Made a notes folder with a first project: ~/overview-notes
Next: in Herdr press Cmd-Shift-P, type Overview, pick Overview: projects and tasks.
```

**5. Open it**

In Herdr press Cmd-Shift-P, type `Overview`, pick **Overview: projects and tasks**.

You should see: a tab named Overview, with **first-project** on the left. Keep this tab open: once a minute it looks how your sessions are doing.

## Your first session

The first time, Overview shows you around: a few pages you can page through or **Skip all**. The buttons at the left are on from the start.

1. Click **first-project**. Type this in the box and press **New topic**:

   ```
   Cat poem: four lines about a cat, in poem.txt. Plan it as one chunk, and ask me on a card if the cat is black or orange
   ```

2. Press **Your new topic: Cat poem**, under the box, then **Make a plan**. That is the go: Claude begins at once, and no tab opens. **Go to session** shows it.
3. "Trust this folder?" Within a minute Claude gets a tab, as it waits for that. Click the tab, press the down arrow, then Enter (Yes). It is the folder of this one project, and Yes lets Claude work in it. Claude asks this once
   for each project.
   Go back to the Overview tab.
4. Claude may ask before it runs a command or writes a file. It gets a tab for that too, within a minute, and the question is also a card under **Needs you**.
   For `task-session`, answer in the tab and choose the answer that says not to ask again: the card has no such button.
5. Within a minute you see **Needs you. Is the cat black or orange?** Press one. (In a hurry? Press **Refresh**.)
6. Next comes the plan. Read it to the end and press **Approve**.
7. Under **What came out** it says that the poem is there. It is in `~/overview-notes/areas/work/first-project/poem.txt`.
8. Within five minutes Claude's session is closed and the topic is **Done**. Did you open it with **Go to session**? Then close it: click its tab, press Cmd-W. Good? Press **OK**. Not good? Press **Put it back on the list**.

A plan with more parts stops after step 6. The topic's page then has a button that starts the next part.

## Your own work

- **A project:** ask Claude, in any session: `Use the overview skill and make a project for the billing app`. It is one note in a folder of its own,
  like the first one.
- **Its code:** sessions start in a folder in `~/src` that has the same name as the project's folder, if it is a git clone. Deeper folders aren't searched.
  Another place or name? Add a line `repo: billing-service` at the top of the project's note, under `type: project`: a folder in `~/src`.
  Is it somewhere else? Put a link to it in `~/src` and give the name of the link.
- **Your own skills:** if you have skills that plan, ask or keep lists, give Claude [your-own-skills.md](your-own-skills.md). It says which lines to add so that
  they work together with Overview, and changes nothing before your yes.
- **The same in your browser:** add `"local_page": true` in `~/.config/gi/settings.json`. Then **Open in the browser** stands at the foot of Projects in Overview. The page is for the
  browsers on this Mac alone: it shows what waits, and you can answer a card or a plan there, or put one off. Take the line out and the page is gone.
- **Other folders:** change them in `~/.config/gi/settings.json`. `vault` is your notes folder (projects are under `areas/` in it), `repos_folder` where
  your repos are. Add `"me": "sam"` and sessions call you Sam.
- **Notes in folders of another name:** add `"project_folders": ["projects", "plans"]` there. Projects and plans are then looked for in those folders of your
  notes folder, and no longer in `areas/` and `resources/`.
- **Your own launcher:** `"launcher"` in that file is the full path of a program of yours that starts sessions in place of `skills/project/bin/launch`, called the same way.

## If something goes wrong

| You see | Do this |
|---|---|
| `command not found: claude` | Do the second line of step 2 again, and open a new Terminal window |
| An installer is blocked, or macOS won't open Herdr | Your employer manages this Mac: ask them to allow Apple's command line tools, Claude Code and Herdr |
| `Stopped, nothing changed` | It names what is missing or in the way. It never replaces a file it didn't make: rename that file, then run it again |
| `settings.json can't be written` | Something else manages Claude's settings. Overview needs [one line there](#the-line-for-claudes-settings): ask whoever manages it to add it, then run step 4 again |
| "macOS doesn't show this Python which ports other programs have" | `gi` runs under Homebrew's Python, and no agent or test is started so. In a new Terminal window, type `export PATH="/usr/bin:$PATH"` and start `gi` there. That holds for this window only |
| Cmd-Shift-P finds no Overview | Run step 4 again. Then type `herdr-app status` in Terminal: it names an error in a panel |
| "no space yet" | Press Cmd-N in Herdr first |
| Claude's tab says `command not found: claude` | As the first line here. Then press the button again |
| A session runs, but its topic doesn't show it | Claude's hooks are off. At work they can be switched off for everybody: ask whoever manages Claude |
| Claude stops to ask before each `task-session` command | Choose the answer that says not to ask again |
| A finished session's step isn't ticked | Leave Overview open for five minutes. A session you opened yourself you also close yourself |
| A topic is done and says "Not said yet whether it is live" | Nothing is wrong: its session left out one sentence. What it reported is on the topic's page |

## The line for Claude's settings

Only where `install.sh` says it can't write `settings.json`. Under `hooks`, `SessionStart` is a list, in square brackets: add this as one entry of it.
Where there is none, make it, with this inside the brackets:

```json
{"hooks": [{"type": "command", "command": "[ -x \"$HOME/.local/bin/session-start-hook\" ] && \"$HOME/.local/bin/session-start-hook\" || true"}]}
```

## Bring it up to date, or move it

**With git, Overview tells you.** Once an hour it looks whether there is a newer version. If there is, a line on top of the Overview tab says what is new,
with **Update now**. It never installs by itself.

- **Update now** takes the version the line told you about and runs `install.sh`. The line then says **Updated**, with **Go back to the version
  before**, until you press **OK**. Open sessions go on, but the commands they use are the new ones at once.
- It changes nothing of yours: where you changed a file, made commits or switched branch in that folder, it says which and doesn't update. Where the
  install fails, you get the version you had back, and what the installer said. Cut off halfway, it offers **Finish**.
- **What's new** on that line shows the release notes. **Put off** takes the line away for 1 hour, until tomorrow, or until the next update.
- In **Jobs**, **Is there a new Overview?** says when it last looked. **Run now** looks at once. **Turn off** switches it off, and it
  stays off until you press **Turn on**. **Change** sets how often: every hour, day or week.

To do it without the line, or to move it: put the new folder in the place of the old one (with git: `git -C ~/global-inbox pull`) and run `sh ~/global-inbox/install.sh` again. The same after you move or
rename the folder. Your settings, notes, topics and answers stay. An open Overview tab takes the new version by itself; a session that is open goes on as it was.

## Take it off

Close Claude's tabs and the Overview tab, then:

```sh
sh ~/global-inbox/install.sh --remove
```

This takes away the commands, the Overview tab, the skill and the line in Claude's settings. If you changed one of its files, that one stays and it says so.
What is yours stays: your settings (`~/.config/gi`), the record of what was said (`~/.local/state/gi` and `~/.local/state/task-session`), your notes, and
this folder. Delete those yourself if you want.

## What isn't here

- Other computers than a Mac with an Apple chip.
- A task list, mail or a page on your phone: their code is here, for a server of your own, but `install.sh` sets up
  none of it ([docs/code.md](docs/code.md)). Nor a session that watches and closes the others: the **Front desk** that comes with it makes topics and
  says what waits, and no more. Some help texts still name them. **Jobs** is there, with what runs on this Mac alone.
- With an API key and no plan login: the quick replies to **Ask**. It says so and stops. Sessions do work.
- A folder that Claude is kept out of. The code is here (`bin/private-guard`), but nothing switches it on, except for the
  **Front desk**, which is kept out of `private` in your notes.
- Help: nobody promises to answer.

## Tasks for an agent that works alone

`gi`, also in here, gives a task to an agent that works by itself, in a copy of your repo. You type it in Terminal; its questions come up in Overview.

1. `gi try claude` checks that it works here: two short runs of Claude in a made-up project, a minute or two.
2. Name your repo in `~/.config/gi/settings.json`: add the `repos` entry inside the braces, with a comma before it. `test` is what checks its work.

   ```json
   {
     "vault": "~/overview-notes",
     "repos_folder": "~/src",
     "repos": {"billing": {"path": "~/src/billing", "test": "npm test"}}
   }
   ```

3. `gi add "Mend the typo in the README" --repo billing`, then `gi run`. What it made stays on a branch of its own: nothing is merged or pushed.
   `gi questions` says what waits for you, and `gi answer 1 close` ends a task that is finished.

`gi add "What is new in Python 3.14?" --lookup` looks something up on the web and needs no repo. The words of such a task go to a search engine and to web sites, so
put nothing of your employer's in it.

For some agents its fences rest on `sandbox-exec`, which Apple calls deprecated; `gi fences` tries them for real, at no cost. Claude must be the one its own
installer puts in `~/.local/bin`, not npm's, or `gi` starts nothing. All commands: `gi --help`.

## Licence

[MIT](LICENSE). All code here was written for it, except two screens of the full setup, `screens/questions` and `screens/task-asks`: they are adapted from
herdr-agent-ask, also MIT, with its notice in each folder's `LICENSE`, and how a dialog is read in `core/prompts.py`, with the notice on top. Herdr and Claude Code are other people's, with terms of their own, and aren't
included.
