#!/usr/bin/env python3
"""locked.py COMMAND...: run a test of this repo locked (practice_lock.py), on a throwaway copy, in a throwaway home folder with
stand-ins, so it can't write anywhere else, leave this Mac, or start a real agent. Needs macOS.
  python3 tools/locked.py python3 tests/test_gi.py
  python3 tools/locked.py node --test tests/FILE.mjs"""
import os
import shutil
import subprocess
import sys
import tempfile

import practice_lock

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def main(argv):
    if not argv:
        sys.exit(__doc__)
    program = sys.executable if argv[0] == "python3" else shutil.which(argv[0])
    if not program:
        sys.exit(f"locked: no {argv[0]} on PATH")
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)  # the lock matches real paths
        os.makedirs(f"{home}/.local/bin")
        os.mkdir(f"{home}/tmp")
        shutil.copytree(ROOT, f"{home}/code", symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        for name in ("ssh", "claude", "codex", "agy"):  # anything else of the real home isn't on PATH
            with open(f"{home}/.local/bin/{name}", "w") as f:
                f.write("#!/bin/sh\necho 'stand-in: not available in tests' >&2\nexit 1\n")
            os.chmod(f.name, 0o755)
        env = {"HOME": home, "PATH": f"{home}/.local/bin:/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "LANG": os.environ.get("LANG", "en_US.UTF-8"),
               "TMPDIR": f"{home}/tmp", practice_lock.MARK: "1"}
        command = [program, *argv[1:]]
        if not practice_lock.locked():  # locks don't nest
            command = practice_lock.command(command, [home])
        return subprocess.run(command, cwd=f"{home}/code", env=env).returncode


sys.exit(main(sys.argv[1:]))
