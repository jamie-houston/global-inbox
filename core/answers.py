"""Who hears an answer, and which ones still wait. Kept apart from how a session is found and told, which is the caller's.
A version with this file keeps held answers in the record only; one without it reads them in `task-session`'s state.json."""


def hears(card, own, desk, up):
    """The session an answer to this card is typed into or kept for, or None: it waits for the front desk. The first that fits:
    a plan goes to nobody by itself, as a lane that hears "Approved" might start building; `own`, the session of the card's task (None: it has none);
    the one that asked, if it is `up(sid)` and not the `desk(sid)`, into which nothing is typed."""
    if card.get("ask") == "plan":
        return None
    if own is not None:
        return own
    by = card.get("by")
    return by if by and not desk(by) and up(by) else None


def untold(m):
    """Is this a Discuss from the phone that no session was told of yet? It is saved first and told after, so it is held in between."""
    return m["kind"] in ("discuss", "say") and m["held"] and not m["sent"] and not m["over"] and not m.get("failed") and (m["kind"] == "say" or not m.get("moved"))  # those from the older files were typed first


def waits(m):
    """Is this message an answer still kept for a session? It is let go only after telling: cut off in between, it is told again, never not at all."""
    return m["kind"] == "answer" and m["held"] and not m["sent"] and not m["over"]


SAYS = {"saved": "Saved. No session has it yet: the next one on this reads it.",
        "held": "Held on this Mac: its session hasn't been opened since. Go to session hands it over.",
        "sent": "Handed to the session. Not seen arriving yet.",
        "arrived": "The session has it and is still open. No answer yet.",
        "answered": "The session answered.",
        "ended": "The session got it, and ended without answering.",
        "never": "The session ended, and these words were never seen in it."}


def stands(m, live, now, seen=False, starting=60, by=None):
    """(where these words of the user's stand, in one word, and what to say of it). The only place that works it out: every screen gets both from here and
    puts its own label to the word. `m`: the message, folded. `live`: the sessions that run now. `seen`: were the words seen in their session's transcript?
    `starting`: seconds a session may take to begin. `by`: the name of the program that carries this answer out, if no session does."""
    if by:  # what it did is in `came`
        return ("answered", f"{by} has it.") if m["came"] else ("saved", f"Waiting for {by}. It is tried again each minute.")
    if m["dealt"]:
        how, text = m["dealt"]["how"], m["dealt"].get("text")
        return "dealt", "Dealt with. " + ("Nothing was decided." if how == "nothing" else f"Written down: {text}" if text else "It is written down.")
    if m["over"]:
        return "dealt", "Dealt with."
    if m["came"]:
        return "answered", SAYS["answered"]
    if m["sent"]:
        up = m["sent"].get("sid") in live
        if up and seen:
            return "arrived", SAYS["arrived"]
        if up or m["sent"]["at"] > now - starting:
            return "sent", SAYS["sent"]
        return "ended", SAYS["ended" if seen else "never"]
    word = "held" if m.get("todo") and waits(m) else "saved"
    return word, SAYS[word]
