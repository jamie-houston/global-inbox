"""Keeps the Mac from sleeping while an agent works: macOS's own `caffeinate`, which also ends with the
worker if that is killed. The screen may still go dark, and closing the lid still sleeps it. Where there is none, nothing happens.
`idle()`: whether somebody is at it, for the push to the phone. `fully()`: is it awake, and not only up for a moment with the lid shut."""
import contextlib
import os
import re
import shutil
import subprocess


@contextlib.contextmanager
def awake():
    program = shutil.which("caffeinate")
    held = program and subprocess.Popen([program, "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        yield
    finally:
        if held:
            held.kill()
            held.wait()


def idle():
    """Seconds since the keyboard or mouse was last used, or None where macOS's `ioreg` isn't. One that can't be read counts as just used."""
    program = shutil.which("ioreg", path=f"{os.environ.get('PATH', '')}{os.pathsep}/usr/sbin")
    if not program:
        return None
    try:
        found = re.search(r'"HIDIdleTime" *= *([0-9]+)', subprocess.run([program, "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True, timeout=5).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        found = None
    return int(found[1]) // 1_000_000_000 if found else 0


def fully():
    """macOS wakes a sleeping Mac now and then without its screen; programs run then too, but it is asleep again in a moment. Can't be told: no."""
    program = shutil.which("pmset", path=f"{os.environ.get('PATH', '')}{os.pathsep}/usr/bin")
    try:
        return bool(program) and "Graphics" in subprocess.run([program, "-g", "systemstate"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False
