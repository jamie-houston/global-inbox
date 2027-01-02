"""Kept pictures: the mock-up of a plan the user said yes to, as a file that never changes, and `task-session topic picture`. Moved here from bin/task-session as it was.

`ts.` is what stays in `task-session`, looked up at each use (`Lent` there)."""
import base64
import fcntl
import hashlib
import json
import os
import re
import subprocess

from core import hub, settings

ts = None  # set by task-session as it starts

PICTURE_MOST = 5_000_000  # bytes, as hermes/keep-picture.py has it


def kept_name(data):
    return f"kept-{hashlib.sha256(data).hexdigest()[:12]}.html"


def keep_here(data):
    """A page as a file that never changes: its name is what is in it. -> that name"""
    name = kept_name(data)
    if not os.path.exists(f"{ts.KEPT}/{name}"):
        os.makedirs(ts.KEPT, exist_ok=True)
        new = f"{ts.KEPT}/.{name}.{os.getpid()}"
        with open(new, "wb") as f:
            f.write(data)
        os.chmod(new, 0o444)
        os.rename(new, f"{ts.KEPT}/{name}")
    return name


def keep_both(data, private):
    """Keep a page here, and on the server unless it is private or names a private note. -> ({"file", "there"}, is it private?)"""
    private = private or ts.private_rules.names_private(data.decode("utf-8", "replace"))
    there = not (private or ts.ALONE)
    if there:
        ts.hermes("keep-picture.py", "put", given=base64.b64encode(data).decode())
    return {"file": keep_here(data), "there": there}, private


def take_picture(page, private, before=None):
    """Keep a mock-up that is on the server. -> as `keep_both`, or ({"why"}, private). Stop: the server can't be asked."""
    try:
        got = json.loads(ts.hermes("keep-picture.py", "take", page, *(["--before", repr(before)] if before else [])))
        if got.get("why") in ts.WHY_NOT:
            return {"why": got["why"]}, private
        data = base64.b64decode(got["page"], validate=True)
    except (ValueError, KeyError, AttributeError, TypeError) as e:
        raise ts.Stop(f"the server's answer can't be read: {type(e).__name__}")
    if kept_name(data) != got.get("file"):
        raise ts.Stop("the page didn't come over whole")
    return keep_both(data, private)


def page_named(text):
    """The mock-ups whose address on the server stands in this text, each once."""
    return list(dict.fromkeys(re.findall(re.escape(ts.DASHBOARD.rstrip("/")) + r"/(mockup-[a-z0-9-]+\.html)(?![\w.-]*\w)", text)))


def keep_pictures():
    """The mock-up of each plan the user said yes to, as it was then. Known by its address in the plan. With the server away the next minute tries
    again; one that is gone, too big or changed since the yes is said once and not tried again. -> was anything written?"""
    if ts.ALONE or not ts.DASHBOARD or os.path.exists(f"{ts.STATE}/{ts.TOPICS_BACK}"):
        return False
    with ts.lock_file("pictures.lock") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False  # another look is at it
        due = [(t, c, a, page) for t in ts.topics_work().values() for c, a in t["agreed"]
               for page in page_named("\n".join([c["text"], *(c.get("summary") or []), c.get("plan") or ""])) if (c["id"], page) not in t["pictures"]]
        if not due:
            return False
        pressed = {ts.made_up("press", p["id"]): p["at"] for copy in hub.copies(ts.book().record) for p in road_presses(copy)}  # on the phone, maybe long before this Mac heard of it
        wrote, saved = False, ts.labelled()
        for t, c, a, page in due:
            private = bool(t["private"] or c.get("private") or (saved.get(c.get("by")) or {}).get("private"))  # its session may have turned since
            try:
                got, private = take_picture(page, private, min(a["at"], pressed.get(a["id"], a["at"])))
            except (ts.Stop, subprocess.TimeoutExpired):
                return wrote  # the others wait for the same server
            lines = [ts.topic_line_of(t["id"], "picture", private=private, card=c["id"], page=page, words=page[len("mockup-"):-len(".html")].replace("-", " ").capitalize(), **got)]
            if "why" in got:
                mid = ts.made_up("picture", c["id"], page)
                lines += [ts.said_line("report", f"The picture of an approved plan isn't kept: {ts.WHY_NOT[got['why']]}. It is {page}, topic {t['name']}. If you have it as it was: "
                                    f"`task-session topic picture {t['name']} FILE \"WORDS\"`.", mid=mid, private=private, project=t["project"]), ts.passed_line(mid, "held")]
            ts.book().add(*lines)
            wrote = True
        return wrote


def road_presses(copy):
    return [e for e in copy.events if e.get("ev") == "press" and isinstance(e.get("id"), str) and type(e.get("at")) in (int, float)]


def topic_picture(words, where, said):
    """Keep a page by hand, as it is now: a file here, or a mock-up on the server."""
    name, said = ts.known_topic(words), " ".join(said.split())
    if not said or len(said) > 200:
        raise ts.Stop("say in a few words which picture it is")
    private = bool(ts.topics_kept()[0][name]["private"] or ts.private_caller())
    if re.match(r"https?:", where):
        page = page_named(where) if ts.DASHBOARD else []
        if [f"{(ts.DASHBOARD or '').rstrip('/')}/{p}" for p in page] != [where]:
            raise ts.Stop(f"that is no mock-up on your server: {ts.DASHBOARD or settings.says('dashboard')}/mockup-NAME.html")
        got, private = take_picture(page[0], private)
        if "why" in got:
            raise ts.Stop(f"not kept: {ts.WHY_NOT[got['why']]}")
    else:
        path = os.path.realpath(os.path.expanduser(where))
        if ts.private_rules.is_private(path):
            raise ts.Stop("not kept: that file is private")
        if not path.endswith(".html") or not os.path.isfile(path):
            raise ts.Stop(f"no page there: {where}. It is an .html file")
        with open(path, "rb") as f:
            data = f.read(PICTURE_MOST + 1)
        if len(data) > PICTURE_MOST:
            raise ts.Stop(f"not kept: {ts.WHY_NOT['big']}")
        got, private = keep_both(data, private)
    ts.topic_log("picture", name, words=said, hidden=private, by=ts.own_id(), **got)
    return f"kept for {name}: {got['file']}" + ("" if got["there"] else ", on this Mac only")
