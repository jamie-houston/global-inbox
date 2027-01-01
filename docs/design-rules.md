# Design rules

What a change has to keep true. Each rule holds today; the link says how.

- **Every line of the record is added, none changed**, because every state is worked out from it, so how something came about
  can still be read ([the record](agents.md)).
- **Code works out where things stand**, because a status that a person or a model has to type goes stale
  ([steps](sessions.md)).
- **One thing has one name on every screen, Mac and phone, docs too; before a button or a part gets a name, look what the
  app calls it already**, so that a person learns each word once ([buttons](screens.md)).
- **A screen draws and runs a command; the work is done behind it**, so that two screens don't come to two answers
  ([panels](screens.md)).
- **One file per outside thing**, so that it can be replaced alone; `core/` names no agent, store or server, and the ways
  round that are left are listed in `tests/test_seams.py`, a list that only gets shorter.
- **What one part hands another has a saved example in `shapes/`**, so that a change on one side fails a test and not a
  screen ([shapes](testing.md)).
- **The Mac calls Hermes, never the other way, and only Hermes has the Todoist key**, so the server needs no way into
  the Mac and the key lives in one place ([how it fits](how-it-fits.md)).
- **The first answer counts**, because a question is on the Mac and the phone at once
  ([one answer, from start to end](how-it-fits.md#one-answer-from-start-to-end)).
- **Private notes don't go to the server or the phone**, because neither is kept as closed as the Mac; the phone only
  learns that there is something ([how it fits](how-it-fits.md#when-something-is-off)).
- **Nothing an agent makes goes in by itself**, because it worked with nobody watching ([agents](agents.md)).
- **What runs is a numbered copy of a commit, and undo changes code, never data**, so a half-written file never runs and
  going back loses nothing ([change something](code.md#change-something)).
- **Tests run on made-up data, locked away from the real thing**, so that a wrong test can't send, delete or close anything
  ([testing](testing.md)).
