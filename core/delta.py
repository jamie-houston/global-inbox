"""What the phone's page is sent of a list it asked for before: nothing while it is the same, else what changed. `core/delta.js` puts it
together again. Of what was sent only digests and names are kept, never words: a word that turns private is nowhere here."""
import hashlib
import json
import threading

KEEP = 16  # pictures remembered, of all lists and phones; a phone whose own is forgotten gets all of it


def mark(value):
    """(digest, the same of each thing in it): enough to say later what is new, and nothing to read."""
    if isinstance(value, dict):
        kids = {k: mark(v) for k, v in value.items()}
        text = "d" + "".join(json.dumps(k) + kids[k][0] for k in sorted(kids))
    elif isinstance(value, list):
        kids = [(named(v), mark(v)) for v in value]
        text = "l" + "".join(m[0] for _, m in kids)
    else:
        kids, text = None, json.dumps(value)
    return hashlib.blake2b(text.encode(), digest_size=12).hexdigest(), kids


def named(value):
    """What a thing in a list is known by when its words change."""
    return (value.get("id") or value.get("project")) if isinstance(value, dict) else None


def patch(old, new, value):
    """What turns what had the mark `old` into `value`, whose mark is `new`. None: nothing."""
    if old[0] == new[0]:
        return None
    was, now = old[1], new[1]
    if isinstance(value, dict) and isinstance(was, dict):
        changed = {k: p for k, v in value.items() if (p := patch(was[k], now[k], v) if k in was else {"v": v})}
        gone = [k for k in was if k not in value]
        return {"d": changed, **({"x": gone} if gone else {})}
    if isinstance(value, list) and isinstance(was, list):
        same = {m[0]: i for i, (_, m) in enumerate(was)}
        known = {name: i for i, (name, _) in enumerate(was) if name is not None}
        out = []  # [from, how many] of the old list, {"i": which, "p": its patch}, or {"v": a new one}
        for (name, m), v in zip(now, value):
            i = same.get(m[0])
            if i is not None:
                if out and isinstance(out[-1], list) and sum(out[-1]) == i:
                    out[-1][1] += 1
                else:
                    out.append([i, 1])
            elif name in known:
                out.append({"i": known[name], "p": patch(was[known[name]][1], m, v)})
            else:
                out.append({"v": v})
        return {"l": out}
    return {"v": value}


def dumps(value):
    return json.dumps(value, ensure_ascii=False).encode()


class Sent:
    def __init__(self):
        self.lock, self.marks = threading.Lock(), {}  # (which list, its digest) -> its mark, the last used last

    def reply(self, which, value, have):
        """(code, bytes, headers) for a phone that has the picture `have` (its tag, or None) and asks for `value`."""
        value = json.loads(json.dumps(value))  # as the phone will read it
        new = mark(value)
        tag = new[0]
        with self.lock:
            old = self.marks.get((which, have))
            self.marks.pop((which, tag), None)
            self.marks[(which, tag)] = new
            while len(self.marks) > KEEP:
                del self.marks[next(iter(self.marks))]
        if have == tag:
            return 204, b"", {"X-Gi-Tag": tag}  # not 304: what a browser does with one it didn't ask for in its own words isn't sure
        full = dumps(value)
        if old:
            less = dumps(patch(old, new, value))
            if len(less) < len(full):
                return 200, less, {"X-Gi-Tag": tag, "X-Gi-Base": have}
        return 200, full, {"X-Gi-Tag": tag}
