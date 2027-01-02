# The weekly look: nothing out of date

Finds cards that something newer has overtaken, **before** the owner is asked "do we still need this?". It proposes and changes nothing by itself.

## Starting one

`~/.claude/skills/orchestrator/bin/monthly-review stale now [PROJECT]`, 3 dollars at most, on its own and it returns at once. Nothing new since
the last look, and no AI starts. The desk starts it for one project **after a talk that settled things, and before a launch**. It also has **Run now**
and **Turn off** in Jobs. Each Sunday evening a dated look runs `monthly-review stale sunday`, which does nothing while it is turned off.

## For the session that reads

1. Run the `task-session stale` command your prompt names. It is the whole list: per project its open cards and topics, what marks them (old, a date
   gone by, done but still listed, like another card, newer lines on the same subject) and the files to read. **A mark is a reason to look, not a
   find**, and a card with no mark can be a find too.
   `news` is what was said and reported lately, newest first. Read all of it: it often says what no file says yet.
2. Per project read its `decisions.md`, then of the files under `read` those that can say what came later: a launch or test list, a plan, a page
   made for a coming day, the newest story logs. A card's own note is `<note name>.md` in its project's folder. Never open anything under `private/`.
   **A page for a test or a launch that is still to come: go through it item by item against every card.** What it already asks for need not be
   asked twice. Open the note of every plan card and see from when it needs the owner.
3. Take **every listed card** and ask of each: has anything later than the card
   - done what it asks for, or made it pointless (a reply sent, a deadline over, a newer plan, a route dropped)?
   - asked the same elsewhere: on another card, or on a page or test the owner will go through on a set day?
   - said to wait: nothing of this kind before a date or an event?
   - answered a part of it, or done one of its points, so that the card asks more than is left?
   - said that the thing to be looked at or tried is still being changed, so that a look now would be done twice? A topic that is at work on it says so too.
   Two or more cards that wait for the same thing are one find: put them away, and one card asks once it is there.
   A card that says a deadline passed: it is over where the day was the end of the matter (an offer or a credit that expired), and stays where the
   thing is still owed.
4. **No quote, no find.** Each find quotes the line that overtakes it and gives that line's date. Your opinion that a card is old or small is no line.
   When the later line leaves the card's question open, it is no find. The card command refuses a find without a quoted line.
   A line that has no date, of its own or of the message or decision it stands in, is no line. One card is in one find only.
   **Two marks say that the owner knows already:**
   - `owner_was_told`: the owner asked the desk about this very card, and was told what to do. Leave it out, whatever that reply says: telling it again
     is the noise this look is there to end. Only a line **later than that reply** can make it a find.
   - `put_off_until`: it is away until then. Leave it out, unless it can be closed, or a line names a later day than that one.
     A plan card that is put off still gets its note opened: the plan may say it needs the owner only later.
5. Topics: only where a line says plainly that a topic is over, is called something else by now, or says something that no longer holds.
6. Nothing found: write no note, file no card, and say so in your report.

## The note and the card

Write the note your prompt names, the most useful find first. It goes to the owner's phone: **no person's name, nothing on health or money**, in the
title, the summary and the parts. Name a card by what it is about, never by its id (the ids stand in `About:`). Write plainly: a fifth grader can read it.

```markdown
---
type: note
---

# The weekly look, <today>

## Parts

### Close "the card's first words"
What overtakes it: "the quoted line" (<that line's date>, <where it stands>).
What to do: close the card.
About: card 1a2b3c
```

One `###` part per find: its title starts with what to do (**Close**, **Put away**, **Put off to** a day, **Shorten**, **Rename**, **Put right**), then
which card or topic. The last line is always `About: card <id>` (the ids, with commas, if the find is about several) or `About: topic <title>`: by it the
next look knows it again.

Then: `~/.claude/skills/orchestrator/bin/monthly-review stale card "<the note's path>" "first line for the card" "second"` (one to three lines).
If last time's card is still unmarked, the command moves its finds onto this note, marked **second time**, and settles that card. Left unmarked
twice, a find rests and isn't listed again. Don't do this by hand.

## Change nothing

Close, settle, put off, rename or rewrite no card, topic, task or note but your own. Commit your note if the vault is a git folder, by pathspec.

## Report

`task-session report "<under 10 lines>" --result "<one sentence: how many finds, or none>" --left "<nothing, or what you couldn't read>"`.
Private things are a count and nothing else.

## For the desk, after each

- Do what the owner marked, and only that.
- Tasks with a passed deadline, double or old stay with the nightly job; name one here only if that job missed it.
- After a Sunday's look, set the next one:
  `task-session looks add "The weekly look: run monthly-review stale sunday" --on <next Sunday> --at 18:30 --project global-inbox --job stale-look`
