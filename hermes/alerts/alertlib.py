"""Shared plumbing for the modular alert system.

Spec: resources/task-system/03-alerting.md. Installed at ~/.hermes/alerts/alertlib.py.

A module is one file in ~/.hermes/alerts/modules/. Its first lines declare it:
    # alert-name: Rainy-day fund low
    # every: 1d@10:00          (or 5m / 15m / 1h / 2h …)
    # tier: alarm              (alarm | nudge — the default | log; the dashboard can override)
                               alarm = "Hermes urgent" push + Discord + a p1 task, uncapped. nudge = a task + a push
                               if under 2 a day (nudge()). log = Alerts page only. 
    # broken: nudge            (class for "check broken"; default nudge for an alarm module, else log)
    # area: financial          (the Todoist area for the alert's task; default home)
    # cooldown: 20h            (don't resend the same key within this window)
    # description: one line shown on the dashboard
    # closes: yes              (it watches a state: its own open task is closed once two whole runs in a row no longer report it.
                               Only for a check whose key stays the same for as long as the problem lasts)
It prints one line per alert — "key<TAB>message" or just "message", optionally "<TAB>class" to override the
module's class for that line — and nothing when all is well.
A mail alert prints one JSON object instead: {"key", "msg" (who, what, when, what to do; also the task's title),
"title" (the push's short title), "url" (the email), "detail" (the task's description), "class"?}. Any check may print one
for a line with a "cooldown" of its own (as in the header), over the check's.
A line starting with "#status " is not an alert: it is a current-condition summary shown on the dashboard.
A check with "closes: yes" says when it couldn't look, so that nothing is closed on a guess: "#unsure" (not the whole of
it: this run closes nothing and the next one starts counting again) or "#unsure <key>" (keep that one problem's task).
A non-zero exit is a module error (shown on the dashboard, reported once to Discord).
Private state for a module goes in $ALERT_STATE (a directory the runner creates).

An alert may also have an entry, by its id, under "alerts" in ~/.hermes/state/private.json. It holds what is the
owner's; it may override a header line, and the check gets it as JSON in $ALERT_SETTINGS. An entry with "look" needs no file
of its own: the program is looks/<look>.py, the header lines are fields of the entry (name, every, tier …), and it wins over a
module file with the same id.
"""
import fcntl, html, json, os, pwd, re, stat, subprocess, sys, urllib.parse, uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.append("/home/hermes/.hermes/scripts")
import private_settings  # noqa: E402

ROOT = Path("/home/hermes/.hermes/alerts")
MODULES = ROOT / "modules"
LOOKS = ROOT / "looks"     # the programs for entries with "look"
SETTINGS_ALERT = "alert-settings"  # not a module: the id of "the settings can't be used" (alert-runner.py)
HEADERS = ("name", "every", "tier", "cooldown", "description", "area", "broken", "closes")
SPAN = r"\d{1,4}\s*[mhd]"  # more digits than timedelta takes would stop the runner
EVERY = SPAN + r"(@([01]?\d|2[0-3]):[0-5]\d)?"
ID = r"[a-z0-9][a-z0-9-]*"  # of an entry and of its look: both become part of a path, and the Alerts page takes no other
SCRIPTS = "/home/hermes/.hermes/scripts"
CONFIG = ROOT / "config.json"      # written by the dashboard: {id: {enabled, tier}}
NUDGES = Path("/home/hermes/.hermes/state/nudges.json")  # today's nudge count and keys, the held and 08:00 queues
NUDGE_LOG = ROOT / "nudges.log"    # ts \t result \t key \t title
TASKS = ROOT / "tasks.json"        # {"<id>|<key without its date>": Todoist task id}, so one open task per problem
STATE = ROOT / "state.json"        # written by the runner
HISTORY = ROOT / "history.log"     # ts \t id \t route \t message [\t key]
REVIEWS = ROOT / "reviews.json"    # written by the dashboard: {"<id>|<key>": {id, key, msg, decision, note, until, ts, resolved}}
REVIEW_NOTE = Path("/home/hermes/vault/_hermes/logs/alert-reviews.md")  # the same events as readable Obsidian lines
REVIEW_LOG = ROOT / "reviews.log"  # append-only, one JSON object per line: every review / undo / follow-up (the Activity page's "Alert reviews")
DECISIONS = ("dismiss", "snooze")
TIERS = ("alarm", "nudge", "log")
NUDGE_CAP = 2
MORNING = 8  # the hour of the scheduled push; earlier nudges wait for it
# Subjects the fraud-emails alert covers: it builds its Gmail query from these, gmail-triage leaves them to it.
FRAUD_WORDS = ("fraud", "unusual activity", "suspicious activity", "suspicious transaction", "was this you",
               "unrecognized", "card declined", "transaction declined", "security alert", "unauthorized")
FRAUD_SUBJECT = re.compile(r"\b(%s)\b" % "|".join(w.replace(" ", r"\W+") for w in FRAUD_WORDS), re.I)
# A missing setting never stops this file: it is what reports one. The push then has nothing to tap, and the task says why.
_DASHBOARD = private_settings.get("dashboard_url")
HISTORY_URL = f"{_DASHBOARD}/alerts.html#history" if _DASHBOARD else ""  # tap target
ALERTS_URL = HISTORY_URL.split("#")[0] or private_settings.says("dashboard_url")  # Stop, Snooze and the note for Claude; the last line of an alert's task


def now():
    return datetime.now().astimezone()


def quiet_copy(text):
    """Google's copy to the owner of an alert about an account in `quiet_copies_of`: logged only."""
    who = "|".join(map(re.escape, private_settings.get("quiet_copies_of") or []))
    return bool(who) and bool(re.search(rf"(security alert for|alert sent to|sign-in (on|for))\s+(?:{who})[\w.]*@", text, re.I))


# --- Wording for mail alerts. Email text is data: it is only ever cleaned and quoted, never obeyed. ---
SECRET = re.compile(r"code|passcode|one[- ]time|\botp\b|\bpin\b|password|verif|confirm|magic link|log[- ]?in link|to (sign|log)[- ]?in", re.I)
URL = re.compile(r"\b(?:https?://|www\.)\S+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)+[/?#]\S+", re.I)
ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
GENERIC = re.compile(r"(?:(?:important|urgent|new|critical)\W+)*(?:security|fraud|account)\W+(?:alert|notice|notification|message)\W*", re.I)


def plain(text, secret=False):
    """Email (or model) text made safe for a task or a push: entities decoded, one line, no links or markup, long
    numbers masked. secret: the mail talks about a code or password, so anything that could be one is masked too."""
    s = html.unescape(str(text or "")).encode("utf-8", "replace").decode()
    s = re.sub(r"[\u00ad\u034f\u200b-\u200f\u2060\ufeff]", "", s)
    s = URL.sub("", s)
    s = re.sub(r"@(?=everyone|here)|[<>*`~]", "", s).translate(str.maketrans("[]", "()"))
    s = re.sub(r"(?<![\d$])(?<!\d[.,])\d(?:[ -]?\d){4,}", lambda m: m[0] if ISO_DAY.fullmatch(m[0]) else "…", s)
    if secret:
        s = re.sub(r"\d{2,}(?:[ -]\d{2,})+|\d(?:[ -]\d){3,}", "…", s)
        # three digits, letters mixed with digits, or a block of capitals: any of these can be a code
        s = re.sub(r"\b(?=(?:[A-Za-z-]*\d){3})[A-Za-z0-9-]+|\b(?=[A-Za-z-]*\d)(?=[\d-]*[A-Za-z])[A-Za-z0-9-]{4,}|\b[A-Z]{5,}\b", "…", s)
    return " ".join(s.split())


def cut(text, n):
    """At most n characters and a "…", never mid-word."""
    if len(text) <= n:
        return text
    head = text[:n + 1]
    head = head[:head.rfind(" ")] if " " in head else text[:n]
    return head.rstrip(" ,.;:—-") + "…"


def split_sender(sender):
    """(name, address). Not parseaddr: it gives up on an unquoted comma or bracket, as in "Bank, Inc. <alerts@example.com>"."""
    name, _, rest = str(sender or "").partition("<")
    addr = rest.partition(">")[0] if rest else name if "@" in name else ""
    return ("" if addr == name else name.strip().strip('"')), addr.strip()


def who(sender):
    name, addr = split_sender(sender)
    return cut(plain(name or addr).lstrip("-# ") or "Unknown sender", 30)


def lead(snippet, secret=False):
    """The first clause of the preview, when it reads as one; else "" (say the subject, don't guess)."""
    s = plain(snippet, secret)
    part = re.split(r"\s*(?:[\w.+-]+@[\w-]+\.[\w.]+|[.!?](?=\s|$)|\sIf\s|…)", s)[0].strip(" -–—:,")
    junk = re.match(r"(?i)(dear|hi|hello|hey|view|logo|to view|having trouble|you are receiving|you're receiving)\b", part)
    dangling = re.search(r"(?i)\b(to|for|on|at|of|from|with)$", part)  # cut off before an address
    return part if 3 <= len(part.split()) and len(part) <= 100 and not junk and not dangling else ""


def ask(text, default="Open the email and check."):
    """What to do, from the kind of alert the words name."""
    for words, todo in ((r"declined", "Check the card."),
                        (r"sign[- ]?in|log[- ]?in|was this you|new device|password (was )?(changed|reset)", "Was it you?"),
                        (r"fraud|unusual|suspicious|unrecognized|unauthorized", "Was it you? Check the account.")):
        if re.search(words, text, re.I):
            return todo
    return default


def news(mail, what, todo, secret=False):
    """A mail alert's wording: {msg, title, url, detail}. who/when come from the mail, what/todo from the caller."""
    sender = who(mail.get("from"))
    addr = plain(split_sender(mail.get("from"))[1])
    try:
        sent = parsedate_to_datetime(mail["date"]).astimezone()
    except Exception:
        sent = None
    what = plain(what, secret)
    # "Acme: Acme security alert", but not "Google: Google saw a sign-in", where the name is part of the sentence
    again = re.match(rf"{re.escape(sender)}(?:\s*[:—-]\s*|\s+(?=(?:security|fraud|account)\b))(?=\w)", what, re.I)
    if again:
        what = what[again.end():]
        what = what[0].upper() + what[1:]
    what = cut(what.rstrip(" .!,;:"), 100) or "(no subject)"
    msg = f"{sender}: {what}" + (f", {sent:%a %H:%M}" if sent else "")
    msg += ("" if msg.endswith("?") else ".") + f" {todo}"
    if SCRIPTS not in sys.path:
        sys.path.append(SCRIPTS)
    import source_gmail
    url = source_gmail.link(mail.get("threadId") or mail.get("id"))
    detail = [url, f"Gmail: {cut(plain(mail.get('subject'), secret), 150)}", f"From: {sender} {cut(addr, 80)}".rstrip()]
    if sent:
        detail.append(f"Sent: {sent:%a %b} {sent.day}, {sent:%H:%M}")
    return {"msg": msg, "title": cut(f"{sender}: {what}", 65), "url": url, "detail": "\n".join(detail)}


def parse_duration(s):
    m = re.fullmatch(r"(\d+)\s*([mhd])", s.strip())
    if not m:
        return timedelta(hours=1)
    n, u = int(m[1]), m[2]
    return timedelta(minutes=n) if u == "m" else timedelta(hours=n) if u == "h" else timedelta(days=n)


def blank(mid, path):
    return {"id": mid, "path": str(path), "name": mid, "every": "1h",
            "tier": "nudge", "cooldown": "6h", "description": "", "area": "home", "broken": "", "closes": ""}


def read_header(path):
    meta = blank(path.stem, path)
    for line in path.read_text(errors="ignore").splitlines()[:20]:
        m = re.match(r"#\s*(alert-name|every|tier|cooldown|description|area|broken|closes):\s*(.+)", line)
        if m:
            meta["name" if m[1] == "alert-name" else m[1]] = m[2].strip()
    return meta


def gi_waits(now):
    """The list the phone's page writes for the push (`write_push_list` in bin/gi): its address, ids and times. None without one to trust."""
    path = os.environ.get("GI_WAITS") or "/tmp/gi-waits.json"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as f:
            info = os.fstat(f.fileno())
            owner = os.environ.get("GI_WAITS_OWNER") or "gi"  # /tmp is everyone's: only a list this user wrote counts
            if not stat.S_ISREG(info.st_mode) or info.st_uid != pwd.getpwnam(owner).pw_uid or now - info.st_mtime > 600:
                return None  # older is from a page that is off: a push would open nothing
            return json.load(f)
    except (OSError, ValueError, KeyError):
        return None


def phone_page():
    """The address of the phone's page, or "" while it is off."""
    got = gi_waits(now().timestamp())
    url = got.get("url") if isinstance(got, dict) else None
    return url if isinstance(url, str) and url.startswith("https://") else ""


def load_json(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def save_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
    tmp.replace(path)


def alert_settings():
    """({id: entry}, why the settings can't be used, or ""). A file with no "alerts" in it is fine: it has no entries."""
    try:
        with open(private_settings.FILE, encoding="utf-8") as f:
            found = json.load(f).get("alerts", {})
    except FileNotFoundError:
        return {}, "is missing"
    except (OSError, ValueError, AttributeError):
        return {}, "can't be read"
    if not isinstance(found, dict):
        return {}, "has an 'alerts' that isn't a set of entries"
    return found, ""


def one_line(text):
    """Without what a push or a task can't take: control characters and halves of a character."""
    return re.sub(r"[\x00-\x1f\x7f\ud800-\udfff]+", " ", str(text)).strip()


def _from_settings(mid, m, entry):
    """A module (a file's, or None) with its entry over it. None: an entry that can't be used, or with neither a look nor a file."""
    if not isinstance(entry, dict) or not re.fullmatch(ID, mid):
        return m
    if "look" in entry:
        m = blank(mid, LOOKS / f"{entry['look']}.py")
        if not re.fullmatch(ID, str(entry["look"])):
            m["problem"] = f"bad 'look' in its settings: {one_line(entry['look'])!r}"
    if not m:
        return None
    m.update({k: one_line(entry[k]) for k in HEADERS if k in entry}, settings=entry)
    limit = next((entry[k] for k in ("below", "above", "equals") if k in entry), None)
    try:
        m["description"] = m["description"].format(limit=limit) if "look" in entry else m["description"]
    except Exception:
        pass  # shown as written
    # a slip in one entry must not stop the runner, which would stop every alert
    for k, shape in (("every", EVERY), ("cooldown", SPAN)):
        if not re.fullmatch(shape, m[k]):
            m["problem"] = f"bad {k!r} in its settings: {m[k]!r}"
            m[k] = "1h"
    return m


def modules():
    """All modules with their effective config (header defaults, then the owner's entry, then config.json)."""
    cfg = load_json(CONFIG, {})
    found = {p.stem: read_header(p) for p in sorted(MODULES.glob("*"))
             if p.suffix in (".py", ".sh") and not p.name.startswith("_")}
    for mid, entry in alert_settings()[0].items():
        m = _from_settings(mid, found.get(mid), entry)
        if m:
            found[mid] = m
    out = []
    for mid in sorted(found, key=lambda i: f"{i}.py"):  # as the files sort: the order decides who gets a nudge slot
        m = found[mid]
        c = cfg.get(m["id"], {})
        m["enabled"] = c.get("enabled", True)
        m["override"] = c.get("tier") in TIERS  # a class picked on the Alerts page beats a line's own
        tier = c["tier"] if m["override"] else m["tier"]
        m["tier"] = tier if tier in TIERS else "nudge"
        out.append(m)
    return out


def set_config(mid, **changes):
    cfg = load_json(CONFIG, {})
    entry = cfg.setdefault(mid, {})
    if "enabled" in changes:
        entry["enabled"] = bool(changes["enabled"])
    if changes.get("tier") in TIERS:
        entry["tier"] = changes["tier"]
        entry.pop("route", None)  # pre-tier setting
    save_json(CONFIG, cfg)


def _discord(title, message):
    env = dict(os.environ, PATH="/home/hermes/.hermes/node/bin:/home/hermes/.local/bin:/usr/local/bin:/usr/bin:/bin",
               XDG_RUNTIME_DIR=f"/run/user/{os.getuid()}")
    try:
        r = subprocess.run(["/home/hermes/.hermes/hermes-agent/venv/bin/hermes", "send", "--to", "discord:#alerts", "-s", title],
                           input=message + f"\n{HISTORY_URL}", text=True, capture_output=True, env=env, timeout=60)
    except subprocess.TimeoutExpired:  # not sent, as with the phone; it must not stop the runner, which would send the alarm again every run
        return False
    return r.returncode == 0


def _phone(title, message, channel="Hermes", priority="normal", url=HISTORY_URL):
    try:
        r = subprocess.run(["/home/hermes/.local/bin/ha-push", title, message, url, channel, priority], capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0


@contextmanager
def nudge_state():
    """nudges.json under a lock: the runner, now-push and gmail-triage can overlap. The count and keys are per day."""
    NUDGES.parent.mkdir(parents=True, exist_ok=True)
    with open(NUDGES.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        s = load_json(NUDGES, {})
        today = now().date().isoformat()
        if s.get("date") != today:
            s.update(date=today, count=0, keys=[])
        s.setdefault("held", [])
        s.setdefault("morning", [])
        yield s
        save_json(NUDGES, s)


def nudge(key, title, message, url=HISTORY_URL, morning=False, free=False, keep=True):
    """The one place a Nudge is capped and sent. Returns "phone", "queued" (before 08:00: rides that push),
    "held" (over the cap: for the next Digest), "dup" (this key already went today) or "" (the push failed).
    morning: this is the 08:00 push itself. free: it carries the Digest, so it uses no slot.
    keep=False: worth sending only now. Nothing is queued or held: before 08:00 or over the cap it returns "later", with no push tried."""
    item = {"key": key, "title": title, "msg": cut(message, 300)}
    with nudge_state() as s:
        if key in s["keys"]:
            return "dup"
        if not keep and (now().hour < MORNING or s["count"] >= NUDGE_CAP):
            return "later"
        if not morning and now().hour < MORNING:
            result = "queued"
            if item not in s["morning"]:  # still there from a push that was refused
                s["morning"].append(item)
        elif not free and s["count"] >= NUDGE_CAP:
            result = "held"
        elif _phone(title, message, url=url):
            result = "phone"
            s["count"] += 0 if free else 1
        else:
            result = ""
        if result:
            s["keys"].append(key)
        if result in ("held", "") and not morning and keep:  # the 08:00 push keeps its own queue until it gets through
            s["held"] = [h for h in s["held"] if h["key"] != key] + [item]
    if result != "dup":
        with NUDGE_LOG.open("a") as f:
            f.write(f"{now().isoformat(timespec='seconds')}\t{result or 'FAILED'}{' free' if free else ''}\t{key}\t{title}\n")
    return result


def _todoist(path, data=None):
    # Imported here, not above: a broken task store must cost an alert its task, never its phone push.
    if SCRIPTS not in sys.path:
        sys.path.append(SCRIPTS)
    import taskstore
    return taskstore.http(f"{taskstore.TODOIST}/{path}", taskstore.key(), form=data, timeout=20)


def _create_task(title, message, area, priority):
    r = subprocess.run(["/home/hermes/.hermes/hermes-agent/venv/bin/python", "/home/hermes/.hermes/scripts/todoist-ops.py", "create",
                        "--title", title, "--description", message, "--area", area, "--context", "phone",
                        "--minutes", "10", "--priority", str(priority), "--due", "today", "--via", "hermes"],
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError((r.stdout or r.stderr).strip()[-200:])
    return json.loads(r.stdout.strip().splitlines()[-1])["task_id"]


def _titles():
    """task-titles.json, beside tasks.json: {task id: the title the alert gave it}. How a task the owner renamed is known."""
    return TASKS.with_name("task-titles.json")


def task_ident(mid, key):
    """The name one problem's task goes by in tasks.json: a date on the end of the key is cut off."""
    return f"{mid}|{re.sub(r'[-|]?[0-9]{4}-[0-9]{2}-[0-9]{2}.*$', '', key)}"


def alert_task(mid, name, tier, message, key, area, title="", detail=""):
    """The alert's Todoist task, due today. A mail alert's task is titled with its news and described by detail. Reuses the open one for the same problem. Returns its id, or "" on failure."""
    ident = task_ident(mid, key)
    tasks = load_json(TASKS, {})
    try:
        if ident in tasks:
            try:
                t = _todoist(f"tasks/{tasks[ident]}")
                if not (t.get("checked") or t.get("is_deleted")):
                    return tasks[ident]
            except Exception:
                pass  # gone or unreadable: make a new one rather than none
        alarm = tier == "alarm"
        given = f"{'🔴' if alarm else '🟡'} {message if title else name}"
        tasks[ident] = _create_task(given, f"{detail or message}\n{name}: {ALERTS_URL}", area, 1 if alarm else 2)
        save_json(TASKS, tasks)
        titles = {k: v for k, v in load_json(_titles(), {}).items() if k in tasks.values()}
        save_json(_titles(), {**titles, tasks[ident]: given})
        return tasks[ident]
    except Exception as e:
        print(f"# alert task failed ({ident}): {e}")
        return ""


def _sync(kind, args):
    """One Todoist sync command. Raises unless Todoist says ok."""
    cmd = str(uuid.uuid4())
    res = _todoist("sync", urllib.parse.urlencode({"commands": json.dumps([{
        "type": kind, "uuid": cmd, "temp_id": str(uuid.uuid4()), "args": args}])}).encode())
    if res["sync_status"].get(cmd) != "ok":
        raise RuntimeError(f"{kind}: {res['sync_status'].get(cmd)}")


def _close_task(task_id):
    r = subprocess.run(["/home/hermes/.hermes/hermes-agent/venv/bin/python", f"{SCRIPTS}/todoist-ops.py", "close", task_id,
                        "--via", "hermes"], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError((r.stdout or r.stderr).strip()[-200:])


def close_cleared(mid, name, still):
    """Close this check's open tasks whose problem isn't in `still` (task_ident names): a comment, the close, a history
    line, no push. A task the owner ticked, or made their own (another title, or an open subtask: closing it would close that
    too), is left as it is and forgotten. Returns the names whose problem is over, those included.
    One that Todoist doesn't answer for stays in tasks.json and is tried again at the next run."""
    over = set()
    for ident, task_id in load_json(TASKS, {}).items():
        if not ident.startswith(f"{mid}|") or ident in still:
            continue
        try:
            t = _todoist(f"tasks/{task_id}")
            if not (t.get("checked") or t.get("is_deleted")) and t.get("content") == load_json(_titles(), {}).get(task_id, "").strip() \
                    and not _todoist(f"tasks?parent_id={task_id}")["results"]:
                said = f"Cleared by itself, {now():%H:%M}"
                _sync("note_add", {"item_id": task_id, "content": said})  # first: a task is never closed without saying why
                _close_task(task_id)
                with HISTORY.open("a") as f:
                    f.write(f"{now().isoformat(timespec='seconds')}\t{mid}\tcleared\t{said}: {name}\t{ident.split('|', 1)[1]}\n")
            tasks = load_json(TASKS, {})  # read again: gmail-triage writes it too
            if tasks.get(ident) == task_id:
                del tasks[ident]
                save_json(TASKS, tasks)
            over.add(ident)
        except Exception as e:
            print(f"# alert task not closed ({ident}): {e}")
    return over


def remind(task_id):
    """A Todoist reminder one minute out: reaches the phone when Home Assistant can't."""
    zone = private_settings.get("timezone")
    if not zone:
        print(f"# reminder failed on {task_id}: {private_settings.says('timezone')}")
        return False
    at = (now().astimezone(ZoneInfo(zone)) + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        _sync("reminder_add", {"item_id": task_id, "type": "absolute", "due": {"date": at, "timezone": zone}})
        return True
    except Exception as e:
        print(f"# reminder failed on {task_id}: {e}")
        return False


def deliver(mid, name, tier, message, key="", test=False, area="home", first=False, title="", url="", detail=""):
    """Send one alert by class. alarm: "Hermes urgent" push + Discord, and a Todoist reminder if the push fails.
    nudge: nudge(). log: history only, shown on the Alerts page. first: this key's first send, which makes its task
    (a dashboard test makes none). title, url, detail: a mail alert's short push title, its email and the task text."""
    sent = []
    head = f"{'🔴' if tier == 'alarm' else '🟡'} {title or name}"
    tap = url or HISTORY_URL
    task = alert_task(mid, name, tier, message, key, area, title, detail) if first and not test and tier != "log" else ""
    if tier == "alarm":
        if _phone(head, message, "Hermes urgent", "high", url=tap):
            sent.append("phone")
        elif not test:
            task = task or alert_task(mid, name, tier, message, key, area, title, detail)
            if task and remind(task):
                sent.append("reminder")
        if _discord(head, message + (f"\n{url}" if url else "") + ("" if "phone" in sent else "\n(phone push failed)")):
            sent.append("discord")
    elif tier == "nudge":
        if test:
            result = "phone" if _phone(head, message, url=tap) else ""
        else:
            result = nudge(f"{mid}|{key}", head, message, url=tap)
        if result == "dup":
            return ["dup"]
        if result:
            sent.append(result)
        if mid in ("phone-path", SETTINGS_ALERT) and _discord(head, message):  # the phone, or its settings, may be what is broken
            sent.append("discord")
    else:
        sent.append("dashboard")
    with HISTORY.open("a") as f:
        f.write(f"{now().isoformat(timespec='seconds')}\t{mid}\t{'+'.join(sent) or 'FAILED'}\t{message.replace(chr(10), ' / ')}\t{key.replace(chr(9), ' ')}\n")
    return sent


def history(limit=500):
    """Newest-first list of every alert sent: {ts, id, sent, message, key} (key is "" on the oldest lines)."""
    if not HISTORY.exists():
        return []
    rows = [(l.split("\t", 4) + [""])[:5] for l in HISTORY.read_text(errors="ignore").splitlines()[-limit:]]
    return [dict(zip(("ts", "id", "sent", "message", "key"), r)) for r in reversed(rows) if len(r) == 5 and r[0]]


VERBS = {"dismiss": "dismissed", "snooze": "snoozed", "undo": "undid review of", "followed-up": "followed up"}


def log_review(event, mid, key, msg, note="", until="", fixed=""):
    ts = now().isoformat(timespec="seconds")
    with REVIEW_LOG.open("a") as f:
        f.write(json.dumps({"ts": ts, "event": event, "id": mid, "key": key,
                            "msg": msg[:300], "note": note[:500], "until": until, "fixed": fixed}) + "\n")
    note_line(ts, event, mid, msg, note, until, fixed)


def note_line(ts, event, mid, msg, note="", until="", fixed=""):
    """Append the event to the vault note. A failure here (vault unmounted, etc.) must not break the review itself."""
    try:
        name = next((m["name"] for m in modules() if m["id"] == mid), mid)
        if not REVIEW_NOTE.exists():
            REVIEW_NOTE.write_text("# Alert reviews\n\nWritten by the Alerts page (`alertlib.log_review`): every dismiss, snooze, undo and "
                                   "Claude follow-up. A note on a review means Claude should follow up. Lines older than 4 weeks move to "
                                   "`_archive/logs/alert-reviews/` ([[05-scheduled-jobs]]).\n\n")
        extra = f" until {until[5:10]}" if until else ""
        tail = (f" · note: “{note}”" if note else "") + (f" · **fixed:** {fixed}" if fixed else "")
        with REVIEW_NOTE.open("a") as f:
            f.write(f"- {ts[:16].replace('T', ' ')} — {VERBS.get(event, event)}{extra}: {name} — {msg[:200]}{tail}\n")
    except OSError:
        pass


def review(mid, key, msg, decision, note="", days=0):
    """Record the owner's call on one alert. dismiss/snooze silence it; a non-empty note also queues it for Claude to follow up."""
    reviews = load_json(REVIEWS, {})
    ident = f"{mid}|{key}"
    if decision == "reopen":
        gone = reviews.pop(ident, None) or {}
        log_review("undo", mid, key, gone.get("msg", msg), gone.get("note", ""))
    else:
        until = (now() + timedelta(days=days)).isoformat(timespec="seconds") if decision == "snooze" else ""
        reviews[ident] = {"id": mid, "key": key, "msg": msg[:300], "decision": decision, "note": note[:500],
                          "until": until, "ts": now().isoformat(timespec="seconds"), "resolved": ""}
        log_review(decision, mid, key, msg, note, until)
    # forget finished reviews after 60 days; a note Claude hasn't followed up on yet is kept
    cutoff = now() - timedelta(days=60)
    reviews = {k: v for k, v in reviews.items()
               if (v["note"] and not v["resolved"]) or datetime.fromisoformat(v["ts"]) > cutoff}
    save_json(REVIEWS, reviews)
    return reviews


def resolve(mid, key, note):
    """Claude marks a reviewed alert's note handled (after changing the module) and says what was done."""
    reviews = load_json(REVIEWS, {})
    reviews[f"{mid}|{key}"]["resolved"] = f"{now().isoformat(timespec='seconds')} {note}"
    save_json(REVIEWS, reviews)
    r = reviews[f"{mid}|{key}"]
    log_review("followed-up", mid, key, r["msg"], r["note"], fixed=note)


def silenced(reviews, mid, key, msg=""):
    """True if the owner has dealt with this alert, so the runner should not send it again.
    A review made from an old history line (before keys were logged) is stored under "m:<message>"; match that too."""
    r = reviews.get(f"{mid}|{key}") or reviews.get(f"{mid}|m:{msg}")
    if not r:
        return False
    if r["decision"] == "snooze":
        return now() < datetime.fromisoformat(r["until"])
    return True


def review_items(state=None, hist=None):
    """Every alert from the last 14 days (live ones from the runner's last pass, past ones from history), one row per
    alert key, with the owner's call on it if any. History lines from before keys were logged group by message instead."""
    state = load_json(STATE, {}) if state is None else state
    hist = history() if hist is None else hist
    cutoff = (now() - timedelta(days=14)).isoformat()
    reviews = load_json(REVIEWS, {})
    items = {}
    norm = lambda m: re.sub(r"[\d$,.]+", "#", m)  # keyless history lines: same wording with different numbers/days = same alert
    legacy = {(r["id"], "m:" + norm(r["key"][2:])): r for r in reviews.values() if r["key"].startswith("m:")}
    for mid, st in state.items():
        for key, msg in (st.get("active") or {}).items():
            items[(mid, key)] = {"id": mid, "key": key, "msg": msg, "active": True, "count": 0, "last": ""}
    by_msg = {(i["id"], i["msg"]): k for k, i in items.items()}
    for h in reversed(hist):  # oldest first, so "last" ends up newest
        if h["ts"] < cutoff or h.get("sent") == "cleared":  # a task closing itself is no alert to review
            continue
        k = (h["id"], h["key"]) if h["key"] else by_msg.get((h["id"], h["message"])) or (h["id"], "m:" + norm(h["message"]))
        it = items.setdefault(k, {"id": k[0], "key": k[1], "msg": h["message"], "active": False, "count": 0, "last": ""})
        if not it["active"]:
            it["msg"] = h["message"]  # newest wording wins
        it["count"] += 1
        it["last"] = h["ts"]
    out, attached = [], set()
    for (mid, key), it in items.items():
        r = reviews.get(f"{mid}|{key}") or reviews.get(f"{mid}|m:{it['msg']}") or legacy.get((mid, key))  # the latter: made from a pre-key history line
        it["review"] = r
        if r:
            attached.add(f"{r['id']}|{r['key']}")
        if r and r["decision"] == "snooze" and now() >= datetime.fromisoformat(r["until"]) and not (r["note"] and not r["resolved"]):
            it["review"] = None  # snooze ran out
        out.append(it)
    # a note stays in the list until Claude resolves it, even once the alert is past 14 days
    out += [{"id": r["id"], "key": r["key"], "msg": r["msg"], "active": False, "count": 0, "last": r["ts"], "review": r}
            for r in reviews.values() if r["note"] and not r["resolved"] and f"{r['id']}|{r['key']}" not in attached]
    return sorted(out, key=lambda i: i["last"], reverse=True)


def review_count():
    """Alerts still waiting for the owner's call: the Alerts page's "Needs review" list (the `alerts` Review)."""
    return sum(1 for i in review_items() if not i["review"])


# What more than one check reads (the checks of the house).

def env_file():
    """~/.hermes/.env as {name: value}: the keys and passwords."""
    text = Path("/home/hermes/.hermes/.env").read_text()
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#"))


def home_assistant():
    """A GET from Home Assistant: `home_assistant()("states")` gives the open answer. The address and the token are read
    at once, so that a missing one stops the check there instead of looking like a Home Assistant that is down."""
    import urllib.request
    base = private_settings.need("home_assistant_url") + "/api/"
    headers = {"Authorization": "Bearer " + env_file()["HA_TOKEN"].strip('"')}
    return lambda path="", timeout=20: urllib.request.urlopen(urllib.request.Request(base + path, headers=headers), timeout=timeout)


def own_settings(**kinds):
    """This check's entry in the settings, as the runner hands it over, with these values in it:
    `own_settings(days=float, name=str, places=dict)`. One that is missing or of another kind stops the check with its
    name: none has a built-in value."""
    try:
        entry = json.loads(os.environ.get("ALERT_SETTINGS") or "{}")
    except ValueError:
        entry = {}
    words = lambda v: isinstance(v, str) and bool(v.strip()) and one_line(v) == v.strip()  # on one line, as an alert is
    for name, kind in kinds.items():
        value = entry.get(name)
        if kind is float:  # NaN and true would compare without a word and keep the check quiet
            ok, word = type(value) in (int, float) and -1e18 < value < 1e18, "a number"
        elif kind is str:
            ok, word = words(value), "words"
        else:
            ok, word = isinstance(value, dict) and bool(value) and all(map(words, value.values())), "a set of names"
        if not ok:
            sys.exit(f"this alert's settings need {name!r} ({word})")
    return entry
