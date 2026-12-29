# alert-name: Something waits for your answer (the phone)
# every: 5m
# tier: nudge
# area: home
# description: One push, "1 question waits", when a question has waited 5 minutes and you haven't touched the Mac for 5; a tap opens the phone's page (global-inbox). At most one a day and none from 21:00; it counts in the two nudges a day, makes no task, and its switch here turns it off. The class picked here changes nothing.
# It reads the list `gi`'s page service writes (`write_push_list` in bin/gi): ids and times, no words. It prints nothing for the runner to
# deliver, as that would make a task: the push goes through `alertlib.nudge` from here.
import json, os, pwd, stat
from pathlib import Path

import alertlib

PATH = os.environ.get("GI_WAITS") or "/tmp/gi-waits.json"
OWNER = os.environ.get("GI_WAITS_OWNER") or "gi"  # /tmp is everyone's: only a list this user wrote counts
TOLD = Path(os.environ["ALERT_STATE"]) / "told.json"  # `ids`: the cards a push has already covered; `tried`: when one failed, or 0; `day`: when one last went
WAIT = 300  # seconds a card has waited, and the Mac has been left alone
AGAIN = 3600  # seconds after a push that failed: it may have arrived all the same, so not at every look
OLD = 600  # a list older than this is from a page that is off: the push would open nothing
NIGHT = 21  # the hour from which none goes; before 08:00 `nudge` sends none either


def read(now):
    try:
        fd = os.open(PATH, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != pwd.getpwnam(OWNER).pw_uid or now - info.st_mtime > OLD:
                return None
            return json.load(f)
    except (OSError, ValueError, KeyError):
        return None


def main():
    clock = alertlib.now()
    now, today = clock.timestamp(), clock.date().isoformat()
    got = read(now)
    if got is None:
        return print("#status no list from the phone's page")
    cards = [ident for ident, since, until in got["cards"] if now - since >= WAIT and until <= now]
    if got["touched"] is None:  # no Mac has said when it was last used, so none is known to be left
        return print(f"#status {len(cards)} waiting; the Mac hasn't said if you are at it")
    away = now - got["touched"] >= WAIT
    print(f"#status {len(cards)} waiting; you are {'away from' if away else 'at'} the Mac")
    told = alertlib.load_json(TOLD, {"ids": [], "tried": 0})
    new = sorted(set(cards) - set(told["ids"]))
    if not (away and new) or now - told["tried"] < AGAIN or clock.hour >= NIGHT or told.get("day") == today:
        return
    alertlib.save_json(TOLD, {**told, "tried": now})  # before the push: where nothing can be saved, none goes out
    title = "1 question waits" if len(cards) == 1 else f"{len(cards)} questions wait"
    result = alertlib.nudge("waiting", title, "Tap to answer.", url=got["url"], keep=False)
    if result == "dup":  # one key, so `nudge` itself stops a second: one went today and it couldn't be noted here, or two runs at once
        told = {**alertlib.load_json(TOLD, told), "day": today}
    if result == "phone":  # added to the old ones: a card that was put off, or talked about, comes back and is no new one
        told.update(ids=(told["ids"] + new)[-500:], day=today)
    if result:
        alertlib.save_json(TOLD, {**told, "tried": 0})


main()
