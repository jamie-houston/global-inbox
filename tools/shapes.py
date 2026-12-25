"""Written shapes. A shape is a saved example of what one part hands to another:
`shapes/NAME.json`, made from made-up data. The part that writes it must give the same fields with the same kinds of
value; the part that reads it is tested on the saved example. A list's example items together show every variant: a
field missing from some of them is optional, a field that is null in some and text in others may be either.
A null (in the example or in what is checked) matches any kind of value: it only says the value isn't set.
`shapes/rules.json`, per shape: `optional` (field names, at any depth, that some real items lack) and `free` (objects whose keys are the data's own).
A key `*` stands for any key (an object keyed by area names, say)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
FOLDER = f"{ROOT}/shapes"


def kind(v):
    return {type(None): "null", bool: "bool", int: "number", float: "number", str: "text", list: "list", dict: "object"}[type(v)]


def spec(v):
    s = {"kinds": {kind(v)}, "fields": {}, "optional": set(), "item": None}
    if isinstance(v, dict):
        s["fields"] = {k: spec(x) for k, x in v.items()}
    elif isinstance(v, list):
        for x in v:
            s["item"] = spec(x) if s["item"] is None else merge(s["item"], spec(x))
    return s


def merge(a, b):
    out = {"kinds": a["kinds"] | b["kinds"], "fields": {}, "item": a["item"] or b["item"], "optional": set()}
    if a["item"] and b["item"]:
        out["item"] = merge(a["item"], b["item"])
    for k in a["fields"].keys() | b["fields"].keys():
        if k in a["fields"] and k in b["fields"]:
            out["fields"][k] = merge(a["fields"][k], b["fields"][k])
        else:
            out["fields"][k] = a["fields"].get(k) or b["fields"][k]
    out["optional"] = a["optional"] | b["optional"] | (a["fields"].keys() ^ b["fields"].keys())
    return out


def problems(s, v, path="$", rules=None):
    """Where `v` differs from spec `s`: a list of 'path: what'. `rules`: this shape's entry in shapes/rules.json."""
    rules = rules or {}
    k = kind(v)
    if k == "null" or "null" in s["kinds"]:  # a value that is not there yet is not a different shape; null in the example allows any kind
        return []
    if k not in s["kinds"]:
        return [f"{path}: is {k}, the shape says {'/'.join(sorted(s['kinds']))}"]
    out = []
    if k == "object" and "*" in s["fields"]:  # an object keyed by names that vary: every value has the one shape
        for name in sorted(v):
            out += problems(s["fields"]["*"], v[name], f"{path}.{name}", rules)
    elif k == "object" and s["fields"]:
        for name in sorted(s["fields"]):
            if name not in v and name not in s["optional"] and name not in rules.get("optional", ()):
                out.append(f"{path}.{name}: missing")
        for name in sorted(v.keys() - s["fields"].keys()):
            if name not in rules.get("optional", ()):
                out.append(f"{path}.{name}: not in the shape")
        for name in sorted(v.keys() & s["fields"].keys()):
            if name not in rules.get("free", ()):  # `free`: an object whose keys are the data's (a task's `Name: value` lines)
                out += problems(s["fields"][name], v[name], f"{path}.{name}", rules)
    elif k == "list" and s["item"]:
        for i, x in enumerate(v):
            out += problems(s["item"], x, f"{path}[{i}]", rules)
    return out


def load(name, folder=FOLDER):
    with open(f"{folder}/{name}.json", encoding="utf-8") as f:
        return json.load(f)


def check(name, actual, folder=FOLDER, more_ok=False):
    """Raises AssertionError naming the shape and each field that differs. `folder`: another copy's shapes (the live number's).
    `more_ok`: fields the shape doesn't have don't count; -> them."""
    with open(f"{folder}/rules.json", encoding="utf-8") as f:
        rules = json.load(f).get(name, {})
    found = problems(spec(load(name, folder)), actual, "$", rules)
    more = [line for line in found if more_ok and line.endswith(": not in the shape")]
    found = [line for line in found if line not in more]
    if found:
        raise AssertionError(f"shape {name} (shapes/{name}.json): " + "; ".join(found[:12]))
    return more


def labels_missing(account, folder=FOLDER):
    """The labels in `shapes/label-names.json` (names two or more scripts use) that the Todoist account doesn't have.
    `account`: the label names read from it, read-only. A script that adds one a name the account lacks makes a new, unseen label."""
    return sorted(set(load("label-names", folder)) - set(account))
