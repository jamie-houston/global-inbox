"""What a session asks in its own window, read off that window: which dialog it is, its answers, and a mark of this very one. It reads and
decides; it presses nothing (`task-session prompt`). On any doubt there are no answers, only "Go to session".

How a dialog's options are read (`parseScreen`, `parseReport`), and that several questions in one dialog are told apart (`wizardOn`), was taken from
herdr-agent-ask 0.3.5 by sachin-philip, and written anew in Python:

MIT License. Copyright (c) 2026 sachin-philip

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to
deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or
sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE."""
import hashlib
import json
import re

from core import buttons

OPTION = re.compile(r"^\s*(❯\s*)?(\d{1,2})\.\s+(.*?)\s*$")
TOP, INNER = re.compile(r"^─{20,}\s*$"), re.compile(r"^╌{20,}\s*$")  # at the very left: what a session shows inside a dialog is always further in
TABS = re.compile(r"^\s*←\s+.*[☐☒].*→\s*$", re.M)  # several questions in one dialog: a key would answer the wrong one
CUT = re.compile(r"…\s*\+?\s*\d+ (more )?lines|ctrl\+o|\[[ x✔]\]|[☐☒]")  # not all of it is in sight, or more than one may be ticked
LASTS = re.compile(r"\b(always|never|again)\b|for (this|the) (session|project)", re.I)  # more than this once
OWN = "Type something"  # the line for an answer of one's own


def squash(text):
    return re.sub(r"[\s│❯]+", "", text)


def moment(term):
    """What changes when a dialog goes or another one comes, also where both read the same."""
    s = term.get("status") or {}
    return [term.get("address"), term.get("turn"), term.get("status_ms"), s.get("state"), s.get("kind"), s.get("msg")]


def dialog(text):
    """The dialog at the bottom of the window: (all of it, the words over its options, the options), or None."""
    lines = (text or "").replace("\r", "").split("\n")
    top = max((i for i, l in enumerate(lines) if TOP.match(l)), default=None)
    if top is None:
        return None
    block = lines[top + 1:]
    inner = [i for i, l in enumerate(block) if INNER.match(l)]
    start = inner[-1] + 1 if inner else 0  # a numbered list in what it wants to write is no list of answers
    at = [i for i in range(start, len(block)) if OPTION.match(block[i])]
    first = max((i for i in at if OPTION.match(block[i])[2] == "1"), default=None)
    if first is None:
        return None
    options = []
    for line in block[first:]:
        m = OPTION.match(line)
        if m:
            options.append({"n": int(m[2]), "label": m[3], "under": "", "cursor": bool(m[1])})
        elif re.match(r"^\s{4,}\S", line):
            options[-1]["under"] += line.strip() + " "
        else:
            break
    if [o["n"] for o in options] != list(range(1, len(options) + 1)) or len(options) > 9:  # "10" would be the key 1 first
        return None
    over = [re.sub(r"^\s?(│ ?)?", "", l).rstrip() for l in block[:first] if not INNER.match(l)]
    return block, over, options


def read(term, text):
    """{kind, is, title, text, choices: [{n, label}], own, no, buttons}. `kind`: choice, permission, or unread (only Go to session).
    `text`: its window, or nothing where the caller doesn't know that agent's dialogs."""
    status = term.get("status") or {}
    if term.get("state") != "live" or status.get("state") != "blocked":
        return None
    found = None if TABS.search(text or "") else dialog(text or "")
    out = found and not CUT.search("\n".join(found[0])) and {"question": choice, "permission": permission}.get(status.get("kind"), lambda *a: None)(status.get("msg") or "", *found)
    out = out or {"kind": "unread", **several(text or ""), "choices": [], "own": False, "no": None}
    out["is"] = hashlib.sha256(json.dumps([*moment(term), squash("\n".join(found[0])) if found else ""]).encode()).hexdigest()[:20]
    out["buttons"] = buttons.of("prompt", {**out, "choices": [c["label"] for c in out["choices"]]})
    for b in out["buttons"]["show"]:
        if b.get("id") == "answer":
            b["value"] = str(next(c["n"] for c in out["choices"] if c["label"] == b["value"]))
    return out


def several(text):
    bar = TABS.search(text)
    names = [n.strip() for n in re.findall(r"[☐☒]\s+(.*?)(?=\s{2,}|\s+[☐☒✔→])", bar[0])] if bar else []
    return {"title": f"{len(names)} questions in one window" if len(names) > 1 else "",
            "text": f"{' · '.join(names)}. Answer these in its own window: from here a press could land on the wrong one." if len(names) > 1 else ""}


def choice(msg, block, over, options):
    """Only where the window and what the session reports say the same answers."""
    m = re.match(r"^answer:\s*(.*?)\s*\(((?:[^()]|\([^()]*\))*)\)\s*$", msg, re.S)
    told = [s.strip() for s in m[2].split(" · ")] if m else []
    own = [o for o in options if o["label"].startswith(OWN)]
    given = options[:len(told)]
    if not told or len(options) != len(told) + 1 or options[-1:] != own or len(set(told)) != len(told) or squash(m[1]) not in squash("".join(over)):
        return None
    if not all(squash(o["label"] + o["under"]).startswith(squash(t)) for o, t in zip(given, told)):
        return None
    main = next((n for n, t in enumerate(told) if re.search(r"\(recommended\)", t, re.I)), None)
    return {"kind": "choice", "title": m[1], "text": "\n".join(f"{t}: {o['under'][len(t):].strip() if o['label'] != t else o['under'].strip()}" for o, t in zip(given, told) if o["under"].strip()),
            "choices": [{"n": o["n"], "label": t} for o, t in zip(given, told)], "recommended": main, "own": True, "no": None,
            "typing": own[0]["cursor"]}


def permission(msg, block, over, options):
    """Yes only as the one bare "Yes": what allows more than this once is in its own window. All of what it wants must be in sight."""
    yes, no = [o for o in options if o["label"] == "Yes"], [o for o in options if re.match(r"No\b", o["label"])]
    m = re.match(r"^approve\s+([^:]+):\s*(.*)$", msg, re.S)
    words = "\n".join(over).strip("\n")
    if len(yes) != 1 or len(no) != 1 or not m or m[1] == "Bash" and squash(m[2]) not in squash(words):
        return None
    lines = [l for l in words.split("\n") if l.strip()]
    asks = lines.pop() if lines and lines[-1].endswith("?") else "May it do this?"
    if yes[0]["under"] or LASTS.search(" ".join([asks, no[0]["label"], no[0]["under"]])):
        return None
    return {"kind": "permission", "title": asks.strip(), "text": "\n".join([*([] if m[1] == "Bash" else [f"{m[1]}: {m[2]}"]), *lines]),
            "choices": [{"n": yes[0]["n"], "label": "Yes, this once"}, {"n": no[0]["n"], "label": "No"}], "own": True, "no": no[0]["n"], "typing": False}
