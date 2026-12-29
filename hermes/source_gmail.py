"""The one way in to Gmail: every other script asks this one, so Gmail's commands,
calls, label names and web addresses are here and nowhere else (tests/test_seams.py, `gmail`).

`svc` is what service() gives. Where it looks for Google's own helper is counted from this file, so it works in any copy
of Hermes's folder."""
import json, os, re, subprocess, sys

HERMES = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the folder above scripts/
GW = f"{HERMES}/skills/productivity/google-workspace/scripts"
PY = f"{HERMES}/hermes-agent/venv/bin/python"
TRIAGED, ACTION = "Triaged", "Action Needed"
WEB = "https://mail.google.com/mail"
# a link to one thread or message in a task's text; the second form is `thread-f:<decimal>`, the same id
LINK_RE = re.compile(r"https://mail\.google\.com/mail/[^\s#]*#[a-z]+/(?:([0-9a-f]{12,})|thread-f:(\d+))")
# what do() can do: the labels it puts on and takes off
DOES = {"file": ((TRIAGED,), ("INBOX",)),           # triage archives
        "flag": ((ACTION,), ()),
        "unflag": ((), (ACTION,)),
        "done": ((), (ACTION, "INBOX")),            # The owner archives it, or is done with it
        "restore": (("INBOX",), (TRIAGED,)),
        "keep": (("INBOX",), (ACTION, TRIAGED))}


def link(thread):
    return f"{WEB}/u/0/#all/{thread}"


def search_link(domain):
    return f"{WEB}/u/0/#search/from%3A{domain}"


def search_raw(query, most, timeout):
    return subprocess.run([PY, "google_api.py", "gmail", "search", query, "--max", str(most)],
                          cwd=GW, capture_output=True, text=True, timeout=timeout)


def search(query, most, timeout):
    """[{id, threadId, from, subject, date, snippet, …}]"""
    r = search_raw(query, most, timeout)
    if r.returncode:
        raise SystemExit(f"gmail search failed: {r.stderr.strip()[-200:]}")
    return json.loads(r.stdout[r.stdout.find("["):]) if "[" in r.stdout else []


def service():
    sys.path.insert(0, GW)
    import google_api
    return google_api.build_service("gmail", "v1").users()


def label_ids(svc):
    have = {l["name"]: l["id"] for l in svc.labels().list(userId="me").execute()["labels"]}
    for name in (TRIAGED, ACTION):
        if name not in have:
            have[name] = svc.labels().create(userId="me", body={"name": name}).execute()["id"]
    return have


def inbox_ids(svc):
    """Every message id now in the inbox."""
    out, tok = set(), None
    while True:
        r = svc.messages().list(userId="me", labelIds=["INBOX"], maxResults=500, pageToken=tok).execute()
        out.update(m["id"] for m in r.get("messages", []))
        tok = r.get("nextPageToken")
        if not tok:
            return out


def labels_on(svc, mid):
    return svc.messages().get(userId="me", id=mid, format="minimal").execute().get("labelIds", [])


def headers(svc, mid, names):
    """The message with only the headers `names` (and its snippet)."""
    return svc.messages().get(userId="me", id=mid, format="metadata", metadataHeaders=names).execute()


def do(svc, mid, what, ids):
    """`what` is a key of DOES, or `trash`. `ids` is what label_ids() gave."""
    if what == "trash":
        svc.messages().trash(userId="me", id=mid).execute()
        return
    add, remove = ([ids.get(x, x) for x in part] for part in DOES[what])
    body = {k: v for k, v in (("addLabelIds", add), ("removeLabelIds", remove)) if v}
    svc.messages().modify(userId="me", id=mid, body=body).execute()


def put_back(svc, mid, before, ids, trashed):
    """The inbox and our two labels as they were in `before`, and out of the Trash."""
    if trashed:
        svc.messages().untrash(userId="me", id=mid).execute()
    ours = ["INBOX", ids[ACTION], ids[TRIAGED]]
    svc.messages().modify(userId="me", id=mid, body={"addLabelIds": [x for x in ours if x in before],
                                                     "removeLabelIds": [x for x in ours if x not in before]}).execute()


def own_labels(svc):
    """The owner's own labels, {id: name}."""
    return {x["id"]: x["name"] for x in svc.labels().list(userId="me").execute().get("labels", [])
            if x.get("type") == "user" and x["name"] not in (TRIAGED, ACTION)}


def tag(svc, mid, lid, on):
    """Puts one label on, or takes it off. Returns the label ids the message has now."""
    return svc.messages().modify(userId="me", id=mid, body={"addLabelIds" if on else "removeLabelIds": [lid]}).execute().get("labelIds", [])


def gone(svc, mid):
    """True only when Gmail says the message or thread doesn't exist. Archived and trashed both still exist."""
    for call in (lambda: svc.messages().get(userId="me", id=mid, format="minimal").execute(),
                 lambda: svc.threads().get(userId="me", id=mid, format="minimal").execute()):
        try:
            call()
            return False
        except Exception as e:  # googleapiclient.errors.HttpError; any other error means "couldn't look"
            status = getattr(getattr(e, "resp", None), "status", None)
            if status != 404:
                raise
    return True
