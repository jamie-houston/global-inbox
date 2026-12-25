"""The lock itself: from inside it, nothing live can be written or reached.
Each target is a new file with a made-up name, so a lock that failed would leave one harmless file (the test says so)."""
import os
import pwd
import socket
import subprocess
import unittest

import paths  # noqa: F401 (the folders)
import practice_lock

practice_lock.require()

REAL = pwd.getpwuid(os.getuid()).pw_dir
DOCUMENTS = f"{REAL}/Documents"


class Locked(unittest.TestCase):
    def refused_write(self, folder):
        path = f"{folder}/gi36-lock-probe-{os.getpid()}"
        try:
            open(path, "w").close()
        except PermissionError:
            return
        os.remove(path)  # only reached if the lock failed
        self.fail(f"the lock let a file be made in {folder}")

    def test_new_files_in_live_places_are_refused(self):
        for folder in (f"{REAL}/.local/state/task-session", f"{REAL}/.claude", f"{REAL}/.local/share/global-inbox/versions",
                       f"{REAL}/.local/bin", f"{REAL}/.config/herdr-app/mods", DOCUMENTS, "/tmp"):
            if os.path.isdir(folder):
                with self.subTest(folder=folder):
                    self.refused_write(folder)

    def test_live_files_cannot_be_opened_for_writing(self):
        for path in (f"{REAL}/.local/state/task-session/state.json", f"{REAL}/.claude/settings.json"):
            if os.path.exists(path):
                with self.subTest(path=path), self.assertRaises(PermissionError):
                    os.close(os.open(path, os.O_WRONLY | os.O_APPEND))

    def test_the_live_hc_another_machine_and_the_internet_are_out_of_reach(self):
        live = f"{REAL}/.local/state/herdr-core/default/default.sock"
        if os.path.exists(live):
            with self.assertRaises(PermissionError), socket.socket(socket.AF_UNIX) as s:
                s.connect(live)
        for address in (("192.0.2.1", 22), ("192.0.2.2", 22), ("1.1.1.1", 443)):
            with self.subTest(address=address), self.assertRaises(PermissionError):
                socket.create_connection(address, 3)

    def test_this_mac_still_works(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen()
        socket.create_connection(server.getsockname(), 3).close()
        server.close()

    def test_a_second_lock_cannot_loosen_this_one(self):
        # a signal that stops a program is refused too, shown by hand against a throwaway `sleep`, not here
        other = subprocess.run(["/bin/sh", "-c", "echo $PPID"], capture_output=True, text=True).stdout.strip()
        self.assertEqual(subprocess.run(["kill", "-0", other]).returncode, 0)
        self.assertNotEqual(subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"],
                                           capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
