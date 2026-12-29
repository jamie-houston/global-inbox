"""What a test run made goes when it ends, also when it is killed (`clean_up.py`). A made-up run in a process of its own."""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()

# behind the fence `gi` runs an agent's changes in, no program can be looked for, and what `pkill` would end stays
BLIND = subprocess.run(["/usr/bin/pgrep", "-x", "no-such-program"], capture_output=True).returncode > 1
RUN = f"""
import os, subprocess, sys, tempfile, time
sys.path.insert(0, {ROOT + "/tests"!r})
import paths, still_running
folder = tempfile.TemporaryDirectory(prefix="made-").name if sys.argv[1] == "gone" else tempfile.mkdtemp(prefix="made-")
os.makedirs(folder, exist_ok=True)  # "gone": removed by the test itself, and made again by a program that came late
still_running.watch(folder + "/alive")
forever = "import time\\nwhile True: time.sleep(0.05)"
own = subprocess.Popen([sys.executable, "-c", forever, folder], start_new_session=True)  # it names the folder
said = subprocess.Popen([sys.executable, "-c", forever], start_new_session=True, env=dict(os.environ, PYTHONPATH=folder + "/alive"))  # as `gi run`: it doesn't
while not still_running.running(folder + "/alive"): time.sleep(0.05)
print(folder, own.pid, said.pid, flush=True)
if sys.argv[1] == "killed": time.sleep(600)
if sys.argv[1] == "fails": raise SystemExit(1)
"""


def runs(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class CleanUp(unittest.TestCase):
    @unittest.skipIf(BLIND, "no program can be looked for here")
    def test_folders_and_programs_go_however_the_run_ends(self):
        for how in ("ends", "fails", "gone", "killed"):
            with self.subTest(how):
                run = subprocess.Popen([sys.executable, "-c", RUN, how], stdout=subprocess.PIPE, text=True, start_new_session=True)
                self.addCleanup(run.stdout.close)
                folder, *pids = run.stdout.readline().split()
                if how == "killed":
                    self.assertTrue(os.path.isdir(folder) and all(runs(int(p)) for p in pids))
                    os.killpg(run.pid, signal.SIGKILL)
                run.wait(60)
                end = time.monotonic() + 60  # A killed run can't wait for it
                while (os.path.exists(folder) or any(runs(int(p)) for p in pids)) and time.monotonic() < end:
                    time.sleep(0.05)
                self.assertEqual((os.path.exists(folder), [p for p in pids if runs(int(p))]), (False, []))

    def test_a_run_without_the_lock_ends_nothing(self):
        """There a process number used again could be anybody's."""
        env = {k: v for k, v in os.environ.items() if k != practice_lock.MARK}
        code = f"import sys; sys.path.insert(0, {ROOT + '/tests'!r}); import tempfile; its = tempfile.mkdtemp; import paths, clean_up; print(clean_up._beside, tempfile.mkdtemp is its)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env).stdout, "None True\n")

    @unittest.skipIf(BLIND, "no program can be looked for here")
    def test_only_the_run_that_started_the_practice_hc_stops_it(self):
        """Every run by hand shares it: another one's may have no terminal yet when this one ends."""
        for mine in (False, True):
            with self.subTest(mine=mine):
                home = tempfile.mkdtemp()
                os.makedirs(f"{home}/.local/bin")
                hc = f"{home}/.local/bin/hc"
                with open(hc, "w") as f:
                    f.write(f"#!/bin/sh\necho \"$*\" >> {home}/asked\necho '{{\"terminals\": []}}'\n")
                os.chmod(hc, 0o755)
                run = subprocess.Popen([sys.executable, "-c", f"import sys; sys.path.insert(0, {ROOT + '/tests'!r}); import paths, clean_up\n"
                                        f"if {mine}: clean_up.starts_hc()\nprint('up', flush=True); input()"],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={**os.environ, "HOME": home, "HC_SESSION": "p"})
                run.stdout.readline()
                serve = subprocess.Popen([f"{hc} serve"], executable="/bin/cat", stdin=subprocess.PIPE)  # looks like it to `pgrep`
                try:
                    run.communicate("\n", timeout=60)
                finally:
                    serve.kill()
                    serve.communicate()
                asked = open(f"{home}/asked").read() if os.path.exists(f"{home}/asked") else ""
                self.assertEqual("server stop" in asked, mine)


if __name__ == "__main__":
    unittest.main()
