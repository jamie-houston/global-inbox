#!/home/hermes/.hermes/hermes-agent/venv/bin/python
"""reviewlib — standing Review lists. One list per kind on Hermes, one Todoist task per kind.

    reviewlib.py list [KIND]                   open items (all kinds, or one) as JSON
    reviewlib.py act KIND ITEM_ID ACTION       one decision; ITEM_ID `all` runs it on every open item that allows it,
                                               `all:GROUP` on one group's (cleanup needs the group).
                                               ACTION `undo` reverses a decision (Gmail put back; a made task stays)
    reviewlib.py act email ITEM_ID unsub       one-click unsubscribe from that email's sender (cannot be undone)
    reviewlib.py act email ITEM_ID correct     log an override as a one-off ("just this one"); makes no rule
    reviewlib.py act email dated:ID drop       the task triage made is not wanted: label it `dropped`, close it,
                                               archive the email. `undo` reopens the task and restores the email
    reviewlib.py rules                         the learned rules
    reviewlib.py headers                       read the unsubscribe headers for open emails that lack them
    reviewlib.py sync KIND                     bring the Todoist task in line with the list
    reviewlib.py actions                       which actions each kind/group allows

State: ~/.hermes/state/reviews.json = {kind: {"task": id|null, "title": str, "items": [...]}}. An item is
{id, title, detail, link, group, added, status, meta}; status open | done | skipped | tasked | handled. `id` is stable per
kind (Gmail message id, unsubscribe domain), so add() twice is a no-op. Finished items are dropped after 30 days.

`sync` is the only code that touches the review task: items → create / retitle / reopen; none → close. A no-op
sync makes no Todoist write. The list, not the checkbox, decides open/closed. The `alerts` kind has no items
here: its count comes from alertlib's Needs-review queue (Alerts page).

The `cleanup` kind: accept applies the item's proposed changes, backlog demotes, drop labels the task
`dropped` and closes it, edit and skip write nothing (an edit is made with todoist-ops.py first). Every decision is
appended to picks.jsonl beside STATE. It has no undo.

Todoist writes go through todoist-ops.py; Gmail effects through source_gmail.py.
A failed side effect leaves the item open and raises. Never reads private/.

Learned rules: LEARNED holds the standing rules the owner confirmed on the Review page; gmail-triage.py applies
them in code after Haiku answers. One-off overrides are only logged, in CORRECTIONS, for the weekly audit.
"""
import fcntl, importlib.util, ipaddress, json, os, re, secrets, socket, subprocess, sys, urllib.error, urllib.parse, urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import private_settings  # noqa: E402
import source_gmail as gmail  # noqa: E402

STATE = os.environ.get("REVIEWLIB_STATE", "/home/hermes/.hermes/state/reviews.json")
LEARNED = os.environ.get("REVIEWLIB_LEARNED", "/home/hermes/vault/_hermes/gmail-learned-rules.json")
CORRECTIONS = os.environ.get("REVIEWLIB_CORRECTIONS", "/home/hermes/vault/_hermes/logs/gmail-corrections.md")
SCRIPTS = os.path.dirname(os.path.abspath(__file__))
OPS = os.path.join(SCRIPTS, "todoist-ops.py")
KEEP_DAYS = 30
LINKS = {"cleanup": "In the Orchestrator chat say: cleanup review\n"   # what a kind's Todoist task says of where it is done
                    "obsidian://open?vault={vault}&file=_hermes%2Flogs%2Fcleanup.md",
         "email": "Open Mail, on the phone's page or in Overview on the Mac.",
         "unsub": "Open Mail, on the phone's page or in Overview on the Mac: Senders to leave."}
CLEANUP_GROUPS = ("fake date", "needs deadline", "needs steps", "stale", "other")
CLEANUP_ACTIONS = ("accept", "edit", "skip", "backlog", "drop")

# kind -> display name, groups in title order (group -> label), allowed actions per group
KINDS = {
    "email": {"name": "Email", "area": "personal",
              "groups": {"followup": "follow-ups", "delete": "to delete", "archived": "archived", "dated": "dated"},
              "actions": {"followup": ("done", "task", "skip"), "delete": ("trash", "keep"),
                          "archived": ("ok", "restore"), "dated": ("ok",)},
              # Extra choices for named items only (the card screen). Never for `all`: a "Trash all" must
              # stay inside the delete group.
              # `drop` acts on a dated item and the same email's other item together
              "more": {"followup": ("archive", "trash", "keep", "ok", "drop"), "delete": ("archive", "task", "ok", "drop"),
                       "archived": ("archive", "trash", "task", "keep", "drop"), "dated": ("drop",)}},
    "unsub": {"name": "Unsubscribe", "area": "personal", "groups": {"sender": "senders"},
              "actions": {"sender": ("done", "skip")}},
    # the one-off migration cleanup. No screen of its own, so its task links the log (LINKS).
    "cleanup": {"name": "Cleanup", "area": "personal",
                "groups": {**{g: g for g in CLEANUP_GROUPS}, "applied": "applied-fix list"},
                "actions": {**{g: CLEANUP_ACTIONS for g in CLEANUP_GROUPS}, "applied": ("ok",)}},
    "alerts": {"name": "Alerts", "area": "home", "groups": {}, "actions": {}},   # count from alertlib
    "test": {"name": "Test", "area": "personal", "groups": {"item": ""}, "actions": {"item": ("done", "skip")}},
}
REC = {"followup": "read", "delete": "trash", "archived": "archive", "dated": "made"}  # when an item has none
DONE_STATUS = {"archive": "done", "done": "done", "ok": "done", "trash": "done", "restore": "done", "keep": "skipped",
               "skip": "skipped", "task": "tasked", "accept": "done", "edit": "done", "backlog": "done", "drop": "done"}
BUCKET = {"archive": "archive", "trash": "delete", "task": "flag", "keep": "keep"}  # a Review choice -> a rule's bucket


def now():
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def locked():
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        yield


def load():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {}


def save(data):
    tmp = STATE + ".tmp"
    json.dump(data, open(tmp, "w"), indent=1, sort_keys=True)
    os.replace(tmp, STATE)


def kind_of(data, kind):
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}: {', '.join(KINDS)}")
    return data.setdefault(kind, {"task": None, "title": "", "items": []})


def add(kind, items):
    """Add items (dicts with id, title, group; optional detail, link, meta). Existing ids are left alone. Returns how many were new."""
    n = 0
    with locked():
        data = load()
        k = kind_of(data, kind)
        have = {i["id"] for i in k["items"]}
        for it in items:
            if it["group"] not in KINDS[kind]["groups"]:
                raise ValueError(f"{kind}: unknown group {it['group']!r}")
            if it["id"] in have:
                continue
            k["items"].append({"detail": "", "link": "", "meta": {}, **it, "added": now(), "status": "open"})
            have.add(it["id"])
            n += 1
        save(data)
    if kind == "email":
        try:
            fill_unsub()
        except Exception as e:  # the button can wait for the next run; the items are already saved
            print(f"# unsubscribe headers: {e}", file=sys.stderr)
    return n


def update(kind, metas):
    """Merge {item id: meta fields} into items that are still open. Returns how many changed."""
    with locked():
        data = load()
        hit = [i for i in kind_of(data, kind)["items"] if i["status"] == "open" and i["id"] in metas]
        for i in hit:
            i["meta"].update(metas[i["id"]])
        save(data)
    return len(hit)


def close_handled(inbox):
    """Close open follow-up / delete emails whose message is no longer in the inbox (a set of ids): the owner dealt with
    them in Gmail. Archived items left the inbox by design, so they stay. Returns the closed message ids."""
    with locked():
        data = load()
        gone = [i for i in open_items(data, "email") if i["group"] in ("followup", "delete") and i["id"] not in inbox]
        for i in gone:
            i["status"], i["decided"] = "handled", now()
        save(data)
    return [i["id"] for i in gone]


def close_task_gone(refs):
    """Close cards whose task is closed (the nightly comparison): each still-open `kind:id` of `refs` is `handled`.
    The email isn't touched. Returns [(kind, id, old status)]."""
    done = []
    with locked():
        data = load()
        for ref in refs:
            kind, _, item_id = ref.partition(":")
            for i in open_items(data, kind):
                if i["id"] == item_id:
                    done.append((kind, item_id, i["status"]))
                    i["status"], i["decided"] = "handled", now()
        if done:  # load() gives {} for a file it can't read; that is never written over it
            save(data)
    return done


def settle_closed():
    """Close the email cards whose task is closed, now rather than on the second nightly look. Both cards of one email
    go by the task made from it, so the one that names none goes with the one that does. The email isn't touched.
    A "to delete" card stays (the email is still in the inbox), and so does one the owner used Undo on. A task Todoist
    won't give is left for the next look. Each closed card is a line in settled-cards.log, beside STATE.
    Raises if Todoist can't be asked. Returns how many were closed."""
    items = load().get("email", {}).get("items", [])
    made = {i["id"].removeprefix("dated:"): i["meta"]["made_task"] for i in items if i["meta"].get("made_task")}
    cards = {i["id"]: made[m] for i in items if i["status"] == "open" and i["group"] in ("followup", "dated", "archived")
             and not i["meta"].get("undone") and (m := i["id"].removeprefix("dated:")) in made}
    if not cards:
        return 0
    listed, cursor = set(), None
    while True:
        r = todoist_get("tasks?" + urllib.parse.urlencode({"limit": 200, **({"cursor": cursor} if cursor else {})}))
        listed |= {t["id"] for t in r["results"]}
        cursor = r.get("next_cursor")
        if not cursor:
            break
    closed = set()
    for tid in set(cards.values()) - listed:  # a list may leave one out, so each is asked for by its id
        try:
            t = todoist_get(f"tasks/{tid}")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                continue  # this one only: its cards stay
            t = {"is_deleted": True}
        if t.get("checked") or t.get("is_completed") or t.get("is_deleted"):
            closed.add(tid)
    done = close_task_gone([f"email:{i}" for i, tid in cards.items() if tid in closed])
    if done:
        with open(os.path.join(os.path.dirname(STATE), "settled-cards.log"), "a", encoding="utf-8") as f:
            f.writelines(f"{now()}\t{kind}\t{item}\t{old} -> handled\n" for kind, item, old in done)
    return len(done)


def open_items(data, kind, group=None):
    return [i for i in data.get(kind, {}).get("items", []) if i["status"] == "open" and (group is None or i["group"] == group)]


def title_for(kind, counts, alerts_n=0):
    spec = KINDS[kind]
    if kind == "alerts":
        return f"Alerts: {alerts_n} to review"
    parts = [f"{counts[g]} {label}".strip() for g, label in spec["groups"].items() if counts.get(g)]
    return f"{spec['name']}: " + " · ".join(parts)


def counts_for(data, kind):
    c = {}
    for i in open_items(data, kind):
        c[i["group"]] = c.get(i["group"], 0) + 1
    return c


def ops(*args):
    r = subprocess.run([sys.executable, OPS, *args, "--via", "hermes"], capture_output=True, text=True, timeout=90)
    out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    if r.returncode or "error" in out:
        raise RuntimeError(out.get("error") or r.stderr.strip()[-200:] or f"todoist-ops {args[0]} failed")
    return out


def todoist_get(path):
    """One Todoist read; writes all go through ops()."""
    sys.path.insert(0, SCRIPTS)
    spec = importlib.util.spec_from_file_location("what_now", os.path.join(SCRIPTS, "what-now.py"))
    wn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wn)
    return wn.http(f"{wn.TODOIST}/{path}", wn.key())


def task_closed(tid):
    """True when the Todoist task is checked or gone."""
    try:
        t = todoist_get(f"tasks/{tid}")
    except Exception:
        return True
    return bool(t.get("checked") or t.get("is_completed") or t.get("is_deleted"))


def sync(kind, alerts_n=None):
    """Bring the kind's Todoist task in line with its list. Returns what it did: none | create | retitle | reopen | close."""
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    import private_settings
    base = private_settings.need("dashboard_url")  # first: a task without its link is never made
    with locked():
        data = load()
        k = kind_of(data, kind)
        if kind == "alerts":
            if alerts_n is None:
                sys.path.insert(0, "/home/hermes/.hermes/alerts")
                import alertlib
                alerts_n = alertlib.review_count()
            n, counts = alerts_n, {}
        else:
            counts = counts_for(data, kind)
            n = sum(counts.values())
        title = title_for(kind, counts, n)
        did = "none"
        if n and not k["task"]:
            url = (f"{base}/alerts.html#review" if kind == "alerts" else LINKS[kind].format(vault=private_settings.need("vault_name")) if kind in LINKS
                   else f"{base}/alerts.html")
            out = ops("create", "--title", title, "--area", KINDS[kind]["area"], "--context", "phone", "--minutes", "10",
                      "--label", "review", "--description", url)
            k["task"], k["title"], did = out["task_id"], title, "create"
        elif n:
            reopened = task_closed(k["task"])
            if reopened:
                ops("reopen", k["task"])
                did = "reopen"
            if title != k["title"] or reopened:
                ops("edit", k["task"], "--title", title)
                k["title"] = title
                did = did if did != "none" else "retitle"
        elif k["task"] and not task_closed(k["task"]):
            ops("close", k["task"])
            did = "close"
        save(data)
    return did


def archived_today():
    """How many emails were archived today by itself, from gmail-triage's log; None where that can't be read."""
    day, put_away = datetime.now().strftime("%Y-%m-%d"), set()
    try:
        with open(os.path.join(os.path.dirname(CORRECTIONS), "gmail-triage.md"), encoding="utf-8") as f:
            for row in (line.split(" | ") for line in f if line.startswith(day)):
                if len(row) > 3 and row[1] == "archive":
                    put_away.add(row[3])
                elif len(row) > 3 and row[1:3] == ["undone", "archive"]:
                    put_away.discard(row[3])
    except OSError:
        return None
    return len(put_away)


def _triage():  # for its ledger
    spec = importlib.util.spec_from_file_location("gmail_triage", os.path.join(SCRIPTS, "gmail-triage.py"))
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g


def _cleanup(item, action):
    """accept / backlog / drop on one migration proposal. A retry after a half-applied accept is safe."""
    if action not in ("accept", "backlog", "drop"):
        return
    tid, changes = item["id"], item["meta"].get("changes") or {}
    if action == "accept" and not changes:
        raise ValueError("no change proposed: edit, skip, backlog or drop")
    if task_closed(tid):
        raise ValueError("already completed or deleted (or Todoist is unreachable): skip it")
    t = todoist_get(f"tasks/{tid}")
    due = (t.get("due") or {}).get("date")
    if action == "backlog":
        ops("demote", tid)
        return
    if action == "drop":
        if (t.get("due") or {}).get("is_recurring"):
            ops("due", tid, "none")  # closing a recurring task only moves it to its next date
        ops("label", tid, "--add", "dropped")  # task-completion-sweep.py: not done work
        ops("close", tid)
        return
    was = item["meta"].get("was") or {}
    if t["content"] not in (was.get("title"), changes.get("title")) or due != was.get("due"):
        raise ValueError("the task changed since the proposal: use edit")
    drop, deadline = changes.get("labels_drop") or [], changes.get("deadline")
    if "backlog" in t["labels"] and ("backlog" in drop or deadline not in (None, "none")):
        ops("promote", f"t{tid}")  # also leaves the Backlog section; a dated task is never backlog
    gone = [x for label in drop if label != "backlog" and label in t["labels"] for x in ("--remove", label)]
    if gone:
        ops("label", tid, *gone)
    if changes.get("title"):
        ops("edit", tid, "--title", changes["title"])
    if changes.get("note_link"):
        link = f"obsidian://open?vault={private_settings.need('vault_name')}&file=" + urllib.parse.quote(changes["note_link"], safe="")
        if link not in t.get("description", ""):
            ops("edit", tid, "--append", link)
    if changes.get("steps"):
        have = {c["content"] for c in todoist_get(f"tasks?parent_id={tid}")["results"]}
        for step in changes["steps"]:
            if step not in have:
                ops("step", tid, "--title", step)
    if deadline:  # last: it is the one change that moves the due date
        lead = changes.get("lead")
        ops("deadline", tid, deadline, *(["--lead", str(lead)] if lead is not None and deadline != "none" else []))


def pick(item, action):
    """The owner's taste log (read later, to learn from)."""
    with open(os.path.join(os.path.dirname(STATE), "picks.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": now()[:10], "source": "cleanup", "task_id": item["id"],
                            "group": item["group"], "action": action}) + "\n")


def task_for_thread(link):
    """The one open task whose description has this Gmail thread link: for cards made before the task id was stored."""
    hit, cursor = [], None
    while True:
        r = todoist_get("tasks?" + urllib.parse.urlencode({"limit": 200, **({"cursor": cursor} if cursor else {})}))
        hit += [t["id"] for t in r["results"] if re.search(re.escape(link) + r"(?![0-9A-Za-z])", t.get("description") or "")]
        cursor = r.get("next_cursor")
        if not cursor:
            break
    if len(hit) != 1:
        raise ValueError(f"{len(hit)} open tasks link to this email, so none was dropped. If it is already done, choose Keep the task")
    return hit[0]


def _restore_task(tid):
    ops("reopen", tid)
    ops("label", tid, "--remove", "dropped")


def _drop(item):
    """The owner does not want the task triage made: `dropped` and closed (not done, so the sweep logs nothing), then the
    email archived. A task the owner already ticked stays done and only the email moves."""
    meta = item["meta"]
    if not meta.get("made_task"):
        meta["made_task"] = task_for_thread(item["link"])
    tid, dropped = meta["made_task"], False
    try:
        t = todoist_get(f"tasks/{tid}")
    except urllib.error.HTTPError as e:  # anything else must not read as "already ticked"
        if e.code != 404:
            raise
        t = None
    if t and not t.get("is_deleted"):
        closed = bool(t.get("checked") or t.get("is_completed"))
        if not closed or "dropped" in t["labels"]:
            if (t.get("due") or {}).get("is_recurring"):
                ops("due", tid, "none")  # closing a recurring task only moves it to its next date
            ops("label", tid, "--add", "dropped")
            if not closed:
                ops("close", tid)
            dropped = True
    try:
        g = _triage()
        svc = gmail.service()
        mid, ids = item["id"].removeprefix("dated:"), gmail.label_ids(svc)
        before = gmail.labels_on(svc, mid)
        gmail.do(svc, mid, "done", ids)
    except Exception:
        if dropped:
            _restore_task(tid)  # the card stays open, so "Keep the task" must still find it open
        raise
    meta["before"] = before
    if dropped:
        meta["dropped_task"] = tid
    _ledger(g, item, "review-drop")


def _effect(kind, item, action):
    """The side effect of one decision. Raises on failure, leaving the item open."""
    if kind == "email" and action == "drop" and item["group"] == "dated":
        _drop(item)  # the card's other item is the same message: nothing more to do for it
    if kind == "cleanup":
        _cleanup(item, action)
    if kind != "email" or action not in ("done", "archive", "trash", "restore", "keep", "task"):
        return
    if action == "archive" and item["group"] == "archived":
        return  # already done by triage
    if action == "task" and item["meta"].get("task"):
        return  # made before an undo; never a second one
    g = _triage()
    svc = gmail.service()
    mid = item["id"]
    if action == "task":
        m = item["meta"]
        out = ops("create", "--backlog", "--title", m.get("item") or item["title"], "--area", m.get("area", "personal"),
                  "--context", m.get("ctx", "computer"), "--minutes", "10", "--label", "gmail",
                  "--description", f"{item['link']}\nGmail: {item['title'][:80]}")
        item["meta"]["task"] = out["task_id"]
        _ledger(g, item, "review-task")
        return
    ids = gmail.label_ids(svc)
    before = gmail.labels_on(svc, mid)
    gmail.do(svc, mid, {"archive": "done"}.get(action, action), ids)
    item["meta"]["before"] = before
    _ledger(g, item, {"restore": "undone"}.get(action, f"review-{action}"))


def _ledger(g, item, act_name):
    who = (item["meta"].get("sender") or "")[:40]
    g.ledger([f"{datetime.now():%Y-%m-%d %H:%M} | {act_name} | review | {item['id']} | {who} | {item['title'][:80]}"])


def _undo(kind, item):
    """Put the message's inbox / label state back to what it was before the decision. A made task is not deleted."""
    if kind != "email":
        return
    if item["meta"].get("dropped_task"):
        _restore_task(item["meta"]["dropped_task"])
    before, mid = item["meta"].get("before"), item["id"].removeprefix("dated:")
    if before is None:
        return
    g = _triage()
    svc = gmail.service()
    ids = gmail.label_ids(svc)
    gmail.put_back(svc, mid, before, ids, trashed=item["meta"].get("action") == "trash")
    _ledger(g, item, "review-undo")


def labels(ids, name=None, on=True):
    """The panel's Label button: the owner's own Gmail labels, which are on every one of these emails, and with
    `name` adds or removes that one. Never creates a label."""
    items = [i for i in load().get("email", {}).get("items", []) if i["id"] in set(ids)]
    if not items:
        raise ValueError("that email is not on the Review")
    g = _triage()
    svc = gmail.service()
    own = gmail.own_labels(svc)
    lid = next((k for k, v in own.items() if v == name), None)
    if name is not None and not lid:
        raise ValueError(f"no Gmail label {name!r}")
    have = {}
    for mid in dict.fromkeys(i["id"].removeprefix("dated:") for i in items):
        now_on = gmail.tag(svc, mid, lid, on) if lid else gmail.labels_on(svc, mid)
        have[mid] = sorted(own[x] for x in now_on if x in own)
    update("email", {i["id"]: {"labels": have[i["id"].removeprefix("dated:")]} for i in items})
    if lid:
        for i in items:
            _ledger(g, i, "review-label" if on else "review-unlabel")
    import private_settings
    first = private_settings.get("first_labels") or []  # offered first in the Label list
    return {"labels": sorted(own.values(), key=lambda n: (n not in first, n.lower())),
            "on": sorted(set.intersection(*map(set, have.values())))}


def unsub_info(headers):
    """What a message's List-Unsubscribe headers allow: oneclick (RFC 8058), page, mail or none. The text is untrusted."""
    h = {x["name"].lower(): x["value"] for x in headers}
    urls = [re.sub(r"\s", "", u) for u in re.findall(r"<([^>]+)>", h.get("list-unsubscribe", ""))]
    web = next((u for u in urls if u.lower().startswith("https://")), None)
    if web and h.get("list-unsubscribe-post", "").strip().lower() == "list-unsubscribe=one-click":
        return {"kind": "oneclick", "url": web}
    web = web or next((u for u in urls if u.lower().startswith("http://")), None)
    if web:
        return {"kind": "page", "url": web}
    mail = next((u for u in urls if u.lower().startswith("mailto:")), None)
    return {"kind": "mail", "url": mail} if mail else {"kind": "none"}


def fill_unsub():
    """Store unsub_info on every open email item that has none. Returns how many were read."""
    todo = [i["id"] for i in open_items(load(), "email") if "unsub" not in i["meta"]]
    if not todo:
        return 0
    svc, metas = gmail.service(), {}
    for iid in todo:
        try:
            m = gmail.headers(svc, iid.removeprefix("dated:"), ["List-Unsubscribe", "List-Unsubscribe-Post"])
        except Exception:
            continue  # deleted or unreachable: try again next time
        metas[iid] = {"unsub": unsub_info(m.get("payload", {}).get("headers", []))}
    return update("email", metas)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def one_click(url):
    """The RFC 8058 POST. The URL comes from an email, so only public addresses and no redirects."""
    host = urllib.parse.urlsplit(url)
    if host.scheme != "https" or not host.hostname:
        raise ValueError("not an https address")
    for a in socket.getaddrinfo(host.hostname, host.port or 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(a[4][0]).is_global:
            raise ValueError("refusing a private address")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    opener.open(urllib.request.Request(url, data=b"List-Unsubscribe=One-Click", method="POST",
                                       headers={"Content-Type": "application/x-www-form-urlencoded"}), timeout=20).close()


def unsubscribe(item_id):
    """Unsubscribe from one email's sender. The email stays on the list: archiving it is a separate decision."""
    item = next((i for i in open_items(load(), "email") if i["id"] == item_id), None)
    info = (item or {}).get("meta", {}).get("unsub") or {}
    if info.get("kind") != "oneclick":
        raise ValueError(f"no one-click unsubscribe for {item_id!r}")
    try:
        one_click(info["url"])
    except Exception as e:
        return {"errors": [f"unsubscribe failed: {e}"], "failed": [item_id]}
    addr = item["meta"].get("addr")
    same = [i for i in open_items(load(), "email") if i["id"] == item_id or (addr and i["meta"].get("addr") == addr)]
    update("email", {i["id"]: {"unsubscribed": now()} for i in same})
    _ledger(_triage(), item, "review-unsubscribe")
    return {"errors": [], "failed": []}


def load_rules():
    """The learned rules. A missing file is no rules; an unreadable one raises, so it is never overwritten."""
    if not os.path.exists(LEARNED):
        return []
    rules = json.load(open(LEARNED, encoding="utf-8"))
    if not isinstance(rules, list) or not all(isinstance(r, dict) and r.get("id") and r.get("addr") and r.get("bucket") in BUCKET.values() for r in rules):
        raise ValueError("gmail-learned-rules.json is not a list of rules")
    return rules


def save_rules(rules):
    tmp = LEARNED + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rules, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, LEARNED)


def match_rule(rules, addr, title):
    """The rule for one email, or None. `title` is the masked, clipped subject Review items show, because that is the
    text the owner picked their words from. A subject rule beats a sender rule, a longer subject a shorter one, then the newest."""
    hit = [r for r in rules if r["addr"] == addr and (r.get("subject_contains") or "").lower() in title.lower()]
    return max(hit, key=lambda r: (len(r.get("subject_contains") or ""), r.get("added", "")), default=None)


def email_item(item_id):
    item = next((i for i in load().get("email", {}).get("items", []) if i["id"] == item_id), None)
    if not item or not item["meta"].get("addr"):
        raise ValueError(f"no email {item_id!r} with a sender address")
    return item


def add_rule(item_id, action, subject=None):
    """Make a standing rule from a decided email: its sender, and `subject` when given. Replaces one with the same match."""
    if action not in BUCKET:
        raise ValueError(f"no rule for {action!r}")
    if subject is not None and len(subject := " ".join(subject.split())) < 3:
        raise ValueError("the subject text needs at least 3 characters")
    item = email_item(item_id)
    if subject and subject.lower() not in item["title"].lower():
        raise ValueError("that text is not in this email's subject")
    rule = {"id": secrets.token_hex(3), "addr": item["meta"]["addr"], "subject_contains": subject, "bucket": BUCKET[action],
            "added": now(), "example": item["title"]}
    same = lambda r: (r["addr"], (r.get("subject_contains") or "").lower()) == (rule["addr"], (subject or "").lower())
    with locked():
        save_rules([r for r in load_rules() if not same(r)] + [rule])
    return rule


def remove_rule(rule_id):
    with locked():
        rules = load_rules()
        left = [r for r in rules if r["id"] != rule_id]
        if len(left) == len(rules):
            raise ValueError(f"no rule {rule_id!r}")
        save_rules(left)


def from_sender(item_id):
    """Subjects of the last 30 days' Review emails from one email's sender, newest first: the preview of a rule."""
    addr = email_item(item_id)["meta"]["addr"]
    since = (datetime.now() - timedelta(days=KEEP_DAYS)).isoformat()
    hit = [i for i in load()["email"]["items"] if i["meta"].get("addr") == addr and i["group"] != "dated" and i["added"] > since]
    return {"addr": addr, "titles": [i["title"] for i in sorted(hit, key=lambda i: i["added"], reverse=True)]}


def correction(item, change, n=1):
    if not os.path.exists(CORRECTIONS):
        open(CORRECTIONS, "w").write("# Gmail corrections\n\nAppend-only. One-off overrides from the Review page (\"Just this one\"), read by the "
                                     "weekly gmail-audit: `date | address | subject | recommended → chosen`. They change nothing by themselves.\n\n")
    more = f" (one card, {n} emails)" if n > 1 else ""
    with open(CORRECTIONS, "a", encoding="utf-8") as f:
        f.write(f"- {datetime.now():%Y-%m-%d} | {item['meta'].get('addr', '')} | {item['title'][:80]} | {change}{more}\n")


def correct(item_id):
    """Log the decision on an item (or a card's list of ids) as a one-off. One line per card; an undo adds its own line."""
    ids = [item_id] if isinstance(item_id, str) else item_id
    with locked():
        data = load()
        hit = [i for i in kind_of(data, "email")["items"] if i["id"] in ids and i["meta"].get("action") and not i["meta"].get("corrected")]
        if not hit:
            raise ValueError("no decided email to log")
        hit.sort(key=lambda i: ids.index(i["id"]))
        m = hit[0]["meta"]
        hit[0]["meta"]["corrected"] = f"{m.get('rec') or REC.get(hit[0]['group'], '')} → {m['action']}"
        correction(hit[0], m["corrected"], len(hit))
        save(data)
    return {"errors": [], "failed": []}


def act(kind, item_id, action):
    """Apply one decision to an item id, a list of ids, or 'all' (every open item whose group allows it in bulk).
    Action `undo` reopens decided items. Returns counts, what failed, tasks an undo left behind, and the sync result."""
    if action == "unsub" and kind == "email":
        if not isinstance(item_id, str):
            raise ValueError("unsubscribe takes one item")
        return unsubscribe(item_id)
    if action == "correct" and kind == "email":
        return correct(item_id)
    with locked():
        data = load()
        k = kind_of(data, kind)
        spec, undo = KINDS[kind], action == "undo"
        if kind == "cleanup" and (undo or item_id == "all"):
            raise ValueError("cleanup has no undo" if undo else "name the group: all:GROUP")
        if isinstance(item_id, str) and (item_id == "all" or item_id.startswith("all:")):
            group = item_id.partition(":")[2]
            todo = [i for i in k["items"] if i["status"] == "open" and action in spec["actions"].get(i["group"], ())
                    and group in ("", i["group"])]
        else:
            wanted = {item_id} if isinstance(item_id, str) else set(item_id)
            todo = [i for i in k["items"] if i["id"] in wanted and
                    (i["status"] in ("done", "skipped", "tasked") and "action" in i["meta"] if undo else
                     i["status"] == "open" and action in spec["actions"].get(i["group"], ()) + spec.get("more", {}).get(i["group"], ()))]
        if not todo:
            raise ValueError(f"no open {kind} item {item_id!r} allows {action!r}")
        if not isinstance(item_id, str):
            todo.sort(key=lambda i: item_id.index(i["id"]))  # the card's newest email names the task
        drop = kind == "email" and (action == "drop" or undo and any(i["meta"].get("action") == "drop" for i in todo))
        if drop:  # the dated item does the work, so it goes first; the other item only follows it
            dated = {i["id"] for i in todo if i["group"] == "dated"}
            todo = sorted((i for i in todo if i["group"] == "dated" or "dated:" + i["id"] in dated),
                          key=lambda i: i["group"] != "dated")
            if not todo:
                raise ValueError("there is no task to drop on this email")
        errors, failed, tasks, made = [], [], [], None
        for it in todo:
            if drop and "dated:" + it["id"] in failed:
                failed.append(it["id"])
                continue
            if action == "task" and made:
                it["meta"]["task"] = made  # one card, one task
            try:
                _undo(kind, it) if undo else _effect(kind, it, action)
            except Exception as e:
                errors.append(f"{it['id']}: {e}")
                failed.append(it["id"])
                continue
            if undo:
                if it["meta"].pop("action") == "task" and it["meta"].get("task"):
                    tasks += [t for t in [it["meta"]["task"]] if t not in tasks]
                it["meta"].pop("before", None)
                it["meta"].pop("dropped_task", None)
                if it["meta"].pop("corrected", None):
                    correction(it, "undone")
                it.pop("decided", None)
                it["status"] = "open"
                it["meta"]["undone"] = True  # The owner wants it on the list: a closed task no longer takes it off
            else:
                it["status"], it["decided"] = DONE_STATUS[action], now()
                it["meta"]["action"] = action
                if kind == "cleanup" and it["group"] != "applied":
                    pick(it, action)
                made = made or (it["meta"].get("task") if action == "task" else None)
                if drop and it["group"] == "dated":  # read by the weekly audit, like any override
                    it["meta"]["corrected"] = "made → drop"
                    correction(it, "made → drop")
        cutoff = (datetime.now() - timedelta(days=KEEP_DAYS)).isoformat()
        k["items"] = [i for i in k["items"] if i["status"] == "open" or i.get("decided", "9") > cutoff]
        save(data)
    try:
        did = sync(kind)
    except Exception as e:  # the decisions are made and saved; a Todoist hiccup must not report them as failed
        did = f"failed: {e}"
    return {"acted": len(todo) - len(failed), "errors": errors, "failed": failed, "tasks": tasks, "sync": did}


def card_fields(item):
    """What the card screen needs beyond the list view. All of it is model or mail text: the page escapes it."""
    m = item["meta"]
    return {"rec": m.get("rec") or REC.get(item["group"], ""), "level": m.get("level") or "know",
            **{k: m.get(k) or "" for k in ("summary", "why", "addr", "sender", "sent", "type")},
            "labels": m.get("labels") or [],
            "unsub": {**m.get("unsub", {"kind": "none"}), "done": bool(m.get("unsubscribed"))}}


def payload(kind=None):
    data = load()
    out = {}
    for name in ([kind] if kind else [k for k in KINDS if k not in ("alerts", "test")]):
        spec = KINDS[name]
        out[name] = {"name": spec["name"], "title": data.get(name, {}).get("title", ""),
                     "groups": [{"group": g, "label": label, "actions": spec["actions"][g],
                                 "items": [{**{k: i[k] for k in ("id", "title", "detail", "link", "added")},
                                            **(card_fields(i) if name == "email" else {})} for i in open_items(data, name, g)]}
                                for g, label in spec["groups"].items()]}
    return out


def main(argv):
    cmd = argv[0] if argv else ""
    try:
        if cmd == "list":
            out = payload(argv[1] if len(argv) > 1 else None)
        elif cmd == "act" and len(argv) == 4:
            out = act(*argv[1:])
        elif cmd == "rules":
            out = load_rules()
        elif cmd == "headers":
            out = {"read": fill_unsub()}
        elif cmd == "sync" and len(argv) == 2:
            out = {"sync": sync(argv[1])}
        elif cmd == "actions":
            out = {k: v["actions"] for k, v in KINDS.items() if v["actions"]}
        else:
            print(__doc__)
            return 2
    except Exception as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(out, ensure_ascii=False))
    return 1 if isinstance(out, dict) and out.get("errors") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
