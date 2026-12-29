"""Import this before a test loads one of Hermes's scripts in its own process: they stop without their private settings
, so they get made-up ones. Nothing from `tools/`: `install hermes` runs this folder beside `hermes/` alone."""
import atexit
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(1, f"{ROOT}/hermes")
import private_settings  # noqa: E402

SETTINGS = {
    "me": "pat",
    "timezone": "America/Denver",
    "todoist_areas": {a: f"madeproject-{a}" for a in private_settings.AREAS},
    "todoist_backlog_sections": {a: f"madesection-{a}" for a in private_settings.AREAS},
    "dashboard_url": "http://127.0.0.1:2",
    "home_assistant_url": "http://127.0.0.1:1/ha",
    "family_lists": {"todo.made_up": "Sam"},
    "sheet_id": "made-up-sheet",
    "employer": "acme",
    "quiet_copies_of": ["kiddo"],
    "first_labels": ["zz made-up label"],
    "calendar_home_words": ["made-up shed"],
    "proxmox_url": "http://127.0.0.1:3",
    "vault_name": "made-vault",
    "projects_folder": "areas/made-up",
    "pile_day": "2026-12-13",
    "cost_compare_from": "2026-12-14",
    "last_labels": ["save-money"],
}
_folder = tempfile.mkdtemp()
atexit.register(shutil.rmtree, _folder, True)
private_settings.FILE = f"{_folder}/private.json"


def write(**more):
    """The made-up settings, with `more` in place of some."""
    with open(private_settings.FILE, "w") as f:
        json.dump({**SETTINGS, **more}, f)


write()
