# The look "limit": one number from a source, against the limit in the alert's settings entry. alert-runner runs
# this for every entry with "look": "limit"; the name, schedule and class are fields of the entry, so there is no header here.
# The source is sources/<name>.py beside this folder, with `value(of, entry)`: it returns one number, or ends with why
# it couldn't look. A source may be one computer's own file (the list in the settings folder's `targets.home`).
import json, math, operator, os, re, runpy, sys

sys.path.append("/home/hermes/.hermes/scripts")
import private_settings  # noqa: E402

WHEN = {"below": ("low", operator.lt), "above": ("high", operator.gt), "equals": ("equal", operator.eq)}  # field: (key, test)
SOURCES = os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "sources")


def source_of(name):
    """The `value` of sources/NAME.py. No such file or no such function ends the look, which is shown as a broken check."""
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        sys.exit(f"unknown source {name!r} in this alert's settings")
    path = os.path.join(SOURCES, f"{name}.py")
    if not os.path.isfile(path):
        sys.exit(f"unknown source {name!r} in this alert's settings: there is no alerts/sources/{name}.py")
    value = runpy.run_path(path).get("value")
    if not callable(value):
        sys.exit(f"the source {name!r} has no value() to ask")
    return value


def main():
    entry = json.loads(os.environ["ALERT_SETTINGS"])
    for name in ("source", "of", "say"):
        if name not in entry:
            sys.exit(f"this alert's settings have no {name!r}")
    when = [k for k in WHEN if k in entry]
    if len(when) != 1:
        sys.exit("this alert's settings need exactly one of 'below', 'above' or 'equals'")
    limit = entry[when[0]]
    try:
        source = source_of(entry["source"])
        value = source(private_settings.need(entry["of"]), entry)  # "of" names the setting that holds the account or id
    except SystemExit as e:
        if not e.code:  # a source that just stops would look like a quiet day
            sys.exit(f"the source {entry['source']!r} ended without an answer")
        raise
    key, hit = WHEN[when[0]]
    over = hit(value, limit)
    for what, n in (("source's answer", value), ("limit", limit)):  # NaN is never below anything: that would be quiet
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n):
            sys.exit(f"the {what} isn't a number")
    words = entry["say"].format(value=value, limit=limit)  # also on a quiet day, so that a slip in the words shows at once
    words = " ".join(" ".join(words.splitlines()).split("\t"))  # a tab or a new line would be read as a class or a second alert
    if over:
        print(f"{key}\t{words}")


main()
