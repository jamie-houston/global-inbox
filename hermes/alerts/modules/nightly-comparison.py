# alert-name: Nightly comparison (global-inbox)
# every: 1d@09:55
# tier: nudge
# area: home
# description: What the Mac found comparing itself with Hermes and the phone's page (the two records, the open cards, closed tasks, anything shown twice or missing from Overview), and the links between tasks, emails, review cards and projects. One message with what is new; a link counts on its second night; a look that fails seven times in a row is said once. It changes one thing: a review card whose task was closed on two nights is closed.
import hashlib, json, subprocess, sys
from datetime import datetime
from pathlib import Path

STATE = Path.home() / ".hermes/state"
SCRIPTS = Path.home() / ".hermes/scripts"
NAMES = {"record": "the two records", "page": "the phone's page", "closed": "closed tasks", "twice": "what shows twice", "overview": "Overview"}
ROW = 7  # a look that fails this often in a row is said
HEAD, TAIL = "Nightly comparison: ", ". Nothing was changed. Tell the front desk: nightly comparison."
LONG = 300  # what a push holds
KINDS = {"card-task-closed": "a review card's task is closed: {}", "dated-card-no-task": "a dated email has no task: {}",
         "task-email-gone": "the email of task {} was deleted for good", "task-project-gone": "task {} belongs to a project marked done",
         "question-task-closed": "a question's task is closed: {}"}


def read(name):
    try:
        return json.loads((STATE / name).read_text())
    except (OSError, ValueError):
        return {}


def write(said):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / "nightly-comparison.tmp"
    tmp.write_text(json.dumps(said))
    tmp.replace(STATE / "nightly-comparison.json")


def message(items, changed):
    """As many as fit, then how many more. `changed`: cards were closed in this run, so it mustn't say that nothing was."""
    tail = TAIL.replace(" Nothing was changed.", "") if changed else TAIL
    for n in range(len(items), 0, -1):
        more = f"; +{len(items) - n} more" if n < len(items) else ""
        text = f"{HEAD}{'; '.join(items[:n])}{more}{tail}"
        if len(text) <= LONG:
            return text
    return f"{HEAD}{len(items)} differences{tail}"


def named(find):
    """A link find in words. Its title is a task's or an email's, so it is cleaned as mail text is."""
    import alertlib
    title = alertlib.plain(find["title"], bool(alertlib.SECRET.search(find["title"])))
    return KINDS.get(find["kind"], "{}").format(f"“{alertlib.cut(title, 60)}”")


def gather():
    """What `links.py` found, or {"why": ...} when it couldn't look."""
    try:
        r = subprocess.run([sys.executable, str(SCRIPTS / "links.py"), "--json"], capture_output=True, text=True, timeout=100)  # the runner stops the module at 180
        got = json.loads(r.stdout)
        if r.returncode or not ("why" in got or "finds" in got):
            raise ValueError
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        return {"why": "links.py gave no answer"}
    return got


def close_cards(finds):
    """The cards of these finds become `handled`; each is written down with its old status. Returns [(kind, id, old status)]."""
    sys.path.insert(0, str(SCRIPTS))
    import private_settings
    private_settings.require("dashboard_url")  # before a card closes: its review task links there
    try:
        import reviewlib
        done = reviewlib.close_task_gone([f["ref"] for f in finds])
    except Exception as e:  # they are told instead. The runner sends every other line of stdout, so errors don't go there
        print(f"couldn't close cards: {type(e).__name__}", file=sys.stderr)
        return []
    with (STATE / "nightly-comparison.log").open("a") as log:
        for kind, item, old in done:
            log.write(f"{datetime.now().isoformat(timespec='seconds')}\t{kind}\t{item}\t{old} -> handled\n")
    return done


def sync_tasks(kinds):
    """Each kind's review task: its count, or closed when no card is left. Returns False if one couldn't be written."""
    import reviewlib
    ok = True
    for kind in kinds:
        try:
            reviewlib.sync(kind)
        except Exception as e:  # the cards are closed; the next run of that kind syncs again
            print(f"review task not updated ({kind}): {type(e).__name__}", file=sys.stderr)
            ok = False
    return ok


def links(said, today, new):
    """The link look, once a day. A find counts when it was there on an earlier day too. Adds to `new`; returns how many cards it closed."""
    got = gather()
    seen, told = said.get("seen", {}), set(said.get("told", []))
    said["day"] = today
    if "why" in got:  # no finds and no card closed; what it knew is kept
        said["rows"] = said.get("rows", 0) + 1
        said["status"] = f"links couldn't look ({got['why']})"
        if said["rows"] == ROW:
            new.append(("blind:links", f"couldn't look at the links {ROW} times in a row ({got['why']})"))
        return 0
    found = {f"{f['kind']}:{f['ref']}": f for f in got["finds"]}
    seen = {k: seen.get(k, today) for k in found}
    due = [k for k in found if seen[k] < today]
    before = set(said.get("closed", []))  # closed once: one that is open again was put back, and stays
    cards = [found[k] for k in due if found[k]["kind"] == "card-task-closed" and found[k]["ref"] not in before]
    done = close_cards(cards) if cards else []
    closed = {f"{kind}:{item}" for kind, item, _ in done}
    synced = True
    if done:
        said["closed"] = sorted(before | closed)
        on_disk = read("nightly-comparison.json")  # only this is saved now: a run stopped in sync tells the rest next time
        on_disk.setdefault("links", {})["closed"] = said["closed"]
        write(on_disk)
        synced = sync_tasks(sorted({k for k, _, _ in done}))
    tell = [k for k in due if k not in told and not (found[k]["kind"] == "card-task-closed" and found[k]["ref"] in before | closed)]
    new += [(k, named(found[k])) for k in tell]
    said.update(rows=0, seen=seen, told=sorted((told & set(found)) | set(tell)))
    parts = [f"links {'differs (' + str(len(found)) + ')' if found else 'same'}"]
    if len(found) > len(due):
        parts.append(f"{len(found) - len(due)} to be seen a second night")
    if closed:
        parts.append(f"closed {len(closed)} review card{'s' if len(closed) > 1 else ''}")
    if not synced:
        parts.append("review task not updated")
    said["status"] = ", ".join(parts)
    return len(closed)


mac = read("mac-check.json")
try:
    looks, lines, ts = mac["compared"]["looks"], mac["compared"]["lines"], mac["ts"]
    age = datetime.now().astimezone() - datetime.fromisoformat(ts)
except (KeyError, TypeError, ValueError):
    looks, lines, ts, age = {}, None, None, None

said, new, closed = read("nightly-comparison.json"), [], 0
if ts and said.get("used") != ts:  # each result once
    finds, rows = said.get("finds", {}), said.get("rows", {})
    for name, look in looks.items():
        blind = "why" in look  # it didn't see everything, so what it knew is kept
        kept = finds.get(name, {})
        now = dict(kept) if blind else {}
        for f in look["finds"]:
            if f["id"] not in kept:
                new.append((f["id"], f["says"]))
            now[f["id"]] = kept.get(f["id"], ts)
        finds[name] = now
        rows[name] = rows.get(name, 0) + 1 if look["state"] == "couldn't look" else 0
        if rows[name] == ROW:
            new.append((f"blind:{name}", f"couldn't look at {NAMES.get(name, name)} {ROW} times in a row ({look.get('why')})"))
    said.update(used=ts, finds=finds, rows=rows)

today = datetime.now().date().isoformat()
link = said.setdefault("links", {})
if link.get("day") != today:
    closed = links(link, today, new)

write(said)
if new:  # a key of its own each time, so what came back gets a push and a task again
    key = hashlib.sha1("|".join([ts or today, *(i for i, _ in new)]).encode()).hexdigest()[:10]
    print(f"new-{key}\t{message([s for _, s in new], closed)}")

status = []
for name, look in looks.items():
    extra = f" ({len(look['finds'])})" if look["finds"] else f" ({look.get('why')})" if look["state"] == "couldn't look" else ""
    status.append(f"{name} {look['state']}{extra}")
if ts:
    count = f"; {lines['mac']} lines of the Mac's, {lines['hermes']} of Hermes's" if lines else ""
    hours = int(age.total_seconds() // 3600)
    mac_said = f"{', '.join(status)}{count}; compared {f'{hours} h' if hours < 48 else f'{age.days} days'} ago"
else:
    mac_said = "no comparison from the Mac yet"
print(f"#status {mac_said}; {link.get('status', 'links not looked at')}")
