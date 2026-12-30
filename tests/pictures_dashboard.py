"""The dashboard's first page, built by the real `dashboard-build.py` on the practice Hermes with made-up tasks. Prints the page: `pictures.mjs`
draws it. Run locked: python3 tools/locked.py python3 tests/pictures_dashboard.py"""
import os
import socket
import subprocess
import sys
import tempfile
import time

from paths import ROOT
import practice_lock

practice_lock.require()
import practice_hermes as hermes

AREAS = hermes.MADE_SETTINGS["todoist_areas"]


def day(n):
    return {"date": time.strftime("%Y-%m-%d", time.localtime(time.time() + n * 86400)), "is_recurring": False, "string": ""}


TASKS = [
    {"id": "1", "content": "Order the shed's window", "labels": ["computer", "10min"], "priority": 4, "due": day(0)},
    {"id": "2", "content": "Take the library books back", "labels": ["errands", "30min"], "priority": 3, "due": day(1), "project_id": AREAS["family"]},
    {"id": "3", "content": "Ask the neighbours about the hedge", "labels": ["phone", "10min"], "priority": 3},
]


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


with tempfile.TemporaryDirectory() as root:
    root, port = os.path.realpath(root), free()
    hermes.build(root, port, free(), TASKS)
    todoist = subprocess.Popen([sys.executable, f"{ROOT}/tools/practice_hermes.py", "serve", root, str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        subprocess.run([sys.executable, f"{root}/.hermes/scripts/dashboard-build.py"], env={**os.environ, "HOME": root, "PATH": f"{root}/.local/bin:{os.environ['PATH']}"},
                       cwd=root, check=True, stdout=subprocess.DEVNULL, timeout=60)
    finally:
        todoist.terminate()
        todoist.wait()
    with open(f"{root}/dashboard/index.html", encoding="utf-8") as f:
        page = f.read()
for n, wrote, made_up in ((0, "%A, %B %-d", "Wednesday, May 15"), (1, "%a %b %-d", "Thu May 16")):  # the day of `pictures_clock.mjs`
    real = time.strftime(wrote, time.localtime(time.time() + n * 86400))
    assert real in page, real
    page = page.replace(real, made_up)
# the practice Hermes has no calendar, jobs or backups: the pill on top would count them as errors, so it isn't shown
print(page.replace("</head>", "<style>#status { display: none }</style></head>"))
