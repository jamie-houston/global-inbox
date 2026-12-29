# How it fits together

![The parts and what goes between them](pictures/how-it-fits.svg)

Blue is what you touch. Yellow is the memory. Green does the work. Purple is the server at home.

| Part | What it is |
|---|---|
| **The record** | One file on the Mac: everything asked, said and done. Lines are only added, never changed |
| **Overview** | Draws the record, with your tasks and mail. Each button runs one command |
| **Claude sessions** | Tabs you can talk to. They ask on a card, and report when they are done |
| **The worker** (`gi`) | Gives a task to an agent that works alone, in a copy of the code. Nothing it makes goes in by itself |
| **The hub** | A copy of the record on Hermes, so the phone works. The Mac calls it once a minute; it never calls the Mac |
| **Hermes** | Your server. Its jobs sort mail and voice, build the dashboard and send the pushes |
| **Todoist** | Holds the tasks. Only Hermes has the key, so the Mac asks Hermes |

## One answer, from start to end

1. A session asks: the question goes in the record.
2. Overview shows it. Within a minute the hub has it, and the phone too.
3. You press an answer, on either one. The first counts.
4. The Mac gives it to the session, which goes on.
5. It reports, and that stands under **What came out**.

## When something is off

| Off | What still works |
|---|---|
| **The Mac** | The phone's page, as it last was. Your answers wait there. Tasks, mail and alerts go on |
| **Hermes** | Questions, plans, projects and sessions on the Mac. No mail; the tasks are the last list read |
| **Overview is shut** | Sessions go on. What you press on the phone waits until it is open |

Private notes stay on the Mac: the phone only learns that there is something private.

*The detail: [the record, the worker and the hub](agents.md), [sessions](sessions.md), [the server's side](install.md#hermes).*
