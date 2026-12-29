"""Hermes's own addresses and ids, in ~/.hermes/state/private.json. The one reader of
these keys. No setting has a built-in value: a script that needs one that is missing stops with its name, before it does
anything. `python3 private_settings.py NAME` prints one, for a shell script. `… alert ID FILE` changes one alert's entry."""
import json
import math
import os
import re
import shutil
import sys
from datetime import date
from zoneinfo import ZoneInfo

FILE = "/home/hermes/.hermes/state/private.json"
AREAS = ("home", "work", "personal", "family", "financial")
PER_AREA = ("todoist_areas", "todoist_backlog_sections")  # area -> Todoist project id, area -> its Backlog section's id
ADDRESSES = ("dashboard_url", "home_assistant_url", "proxmox_url")
# me: the owner's name, as messages say it. employer: the word that files a capture under Work, and its label. vault_name: as Obsidian and Syncthing call the vault.
# projects_folder: the folder of the project notes, from the vault. pile_day (YYYY-MM-DD): tasks added that day are not asked
# about. cost_compare_from (YYYY-MM-DD): the first day of the first week the cost part compares.
TEXTS = ("me", "sheet_id", "employer", "vault_name", "projects_folder", "pile_day", "cost_compare_from")
DATES = ("pile_day", "cost_compare_from")
# Lists of words, which may be empty: whose account copies stay quiet (the start of the address), the mail labels offered first,
# the words in an event's title that mean it is at home, and the task labels
# that name a task's project only when no other does.
LISTS = ("quiet_copies_of", "first_labels", "calendar_home_words", "last_labels")
NAMES = ("timezone", *PER_AREA, *ADDRESSES, "family_lists", *TEXTS, *LISTS)  # family_lists: to-do list -> whom its requests are from


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def get(name):
    """The setting, or None: not there, or nothing that can be used."""
    try:
        with open(FILE, encoding="utf-8") as f:
            value = json.load(f)[name]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if name in PER_AREA:
        return value if isinstance(value, dict) and set(value) == set(AREAS) and all(map(_text, value.values())) else None
    if name == "family_lists":
        return value if isinstance(value, dict) and value and all(map(_text, value.values())) else None
    if name in LISTS:
        return value if isinstance(value, list) and all(map(_text, value)) else None
    if not _text(value):
        return None
    if name in ADDRESSES:
        return value.rstrip("/") if value.startswith(("http://", "https://")) else None
    if name == "timezone":
        try:
            ZoneInfo(value)
        except (ValueError, KeyError, OSError):
            return None
    if name in DATES:
        try:
            date.fromisoformat(value)
        except ValueError:
            return None
    return value


def owner():
    """The owner's name as messages say it, from `me` here: `gi`'s own settings are in another user's home."""
    name = get("me")
    return f"{name[0].upper()}{name[1:]}" if name and name != "me" else "the owner"


def says(name):
    return f"private setting {name!r} missing from ~/.hermes/state/private.json (or unusable)"


def missing():
    return [name for name in NAMES if get(name) is None]


class Missing(SystemExit):
    """Ends the script with the setting's name. No `except Exception` on the way swallows it into a quiet zero."""


def need(name):
    found = get(name)
    if found is None:
        raise Missing(says(name))
    return found


def require(*names):
    """For a script that would otherwise get partway before it first needs one."""
    for name in names:
        need(name)


LIMITS = ("below", "above", "equals")
FIELDS = {"look", "source", "of", "account_name", *LIMITS, "say", "name", "every", "tier", "cooldown", "description", "area", "broken", "closes"}


def set_alert(mid, file):
    """Put the fields of FILE (JSON) into alert ID's entry, leaving its other fields. The old settings are kept beside, as
    private.json.before, and nothing is replaced unless both files can be read."""
    with open(FILE, encoding="utf-8") as f:
        settings = json.load(f)
    with open(file, encoding="utf-8") as f:
        fields = json.load(f)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", mid) or not isinstance(fields, dict):
        sys.exit("an id is small letters, digits and dashes, and the file holds one {…}; nothing changed")
    entry = settings.setdefault("alerts", {}).setdefault(mid, {})
    entry.update(fields)
    if "look" in entry:
        limits = [entry[k] for k in LIMITS if k in entry]
        if len(limits) != 1:
            sys.exit("an entry with a look needs exactly one of below, above or equals; nothing changed")
        if type(limits[0]) not in (int, float) or not math.isfinite(limits[0]):
            sys.exit("the limit isn't a number; nothing changed")
        if odd := sorted(set(entry) - FIELDS):  # a misspelled field would be saved and change nothing
            sys.exit(f"unknown: {', '.join(odd)}; nothing changed")
    shutil.copy2(FILE, f"{FILE}.before")
    shutil.copy2(FILE, f"{FILE}.new")  # for its mode
    with open(f"{FILE}.new", "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=1, ensure_ascii=False)
    os.replace(f"{FILE}.new", FILE)
    print(f"saved: {mid}. The settings before are in {FILE}.before")


if __name__ == "__main__":
    if sys.argv[1] == "alert":
        set_alert(*sys.argv[2:])
    else:
        print(need(sys.argv[1]))
