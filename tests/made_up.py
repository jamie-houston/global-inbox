"""A made-up server and folders: nothing is built in, so a test's home needs settings to find its own made-up vault."""
import json
import os

import practice_lock

SETTINGS = {"me": "jordy", "vault": "~/Documents/mynotes", "repos_folder": "~/src/jordy-porters", "server": {"hosts": ["hermes@hub.invalid", "hermes@away.invalid"],
            "scripts": "/home/hermes/.hermes/scripts"}, "dashboard": "https://box.invalid:8443", "page": "https://box.invalid:8444"}

SETTINGS["repo"] = "~/src/made-up/global-inbox"
SETTINGS["unusual_weeks"] = "none"


def made_up_settings(home, over=False, **more):
    """Write them into a made-up home that has no settings yet, or with `over` in place of those there. Only ever when locked, so never into the real home."""
    path = f"{home}/.config/gi/settings.json"
    if practice_lock.locked() and (over or not os.path.exists(path)):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(f"{path}.{os.getpid()}", "w") as f:
            json.dump(dict(SETTINGS, **more), f)
        os.replace(f.name, path)  # in one step: parts of a test run side by side in one home
