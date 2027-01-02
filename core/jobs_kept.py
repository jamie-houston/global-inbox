"""`jobs.json`: what was turned off or given another time in Jobs on this Mac, by label. `adapters/jobs_mac.py` writes it; `global-inbox timer on` and `check` read it too."""
import json
import os


def file(home="~"):
    return os.path.join(os.path.expanduser(os.environ.get("GI_STATE") or f"{home}/.local/state/gi"), "jobs.json")


def read(path):
    """What was chosen here; {} where nothing is."""
    try:
        with open(path, encoding="utf-8") as f:
            return {k: v for k, v in json.load(f).items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}
