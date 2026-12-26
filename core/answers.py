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
