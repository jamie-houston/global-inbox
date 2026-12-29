"""The Mac's own jobs for the list of jobs: made-up launchd agents, and a stand-in for `launchctl`."""
import os
import plistlib
import tempfile
import types
import unittest

from paths import ROOT  # noqa: F401
from adapters import jobs_mac

SAID = {"com.global-inbox.check": "\tstate = not running\n\tlast exit code = 1\n", "com.global-inbox.sync": "\tstate = running\n\tlast exit code = 0\n",
        "com.global-inbox.cost-facts": "\tstate = not running\n\tlast exit code = (never exited)\n"}


def run(argv, **_):
    label = argv[-1].rsplit("/", 1)[-1]
    return types.SimpleNamespace(returncode=0 if label in SAID else 113, stdout=SAID.get(label, ""))


class Mac(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def agent(self, name, **more):
        with open(f"{self.folder}/com.global-inbox.{name}.plist", "wb") as f:
            plistlib.dump({"Label": f"com.global-inbox.{name}", **more}, f)

    def listed(self):
        return {j["id"]: j for j in jobs_mac.listing(self.folder, run)}

    def test_each_agent_with_its_words_time_and_how_it_went(self):
        log = f"{self.folder}/check.log"
        open(log, "w").close()
        os.utime(log, (1000, 1000))
        self.agent("check", StartCalendarInterval={"Hour": 3, "Minute": 0}, StandardOutPath=log)
        self.agent("cost-facts", StartCalendarInterval={"Weekday": 0, "Hour": 17, "Minute": 0})
        self.agent("sync", StartInterval=60, StandardOutPath=os.devnull)
        self.agent("look", StartInterval=60)  # its plist is there and launchd doesn't have it
        got = self.listed()
        self.assertEqual({i: (j["when"], j["status"], j["last"], j["error"]) for i, j in got.items()},
                         {"mac-check": ("0 3 * * *", "failed", 1000, "exit code 1"), "mac-cost-facts": ("0 17 * * 0", "new", None, ""),
                          "mac-sync": ("*/1 * * * *", "ok", None, ""), "mac-look": ("*/1 * * * *", "failed", None, "launchd doesn't run it")})
        self.assertEqual((got["mac-check"]["group"], got["mac-check"]["name"], got["mac-check"]["ai"]), ("mac", "Nightly check", False))
        self.assertTrue(all(j["what"] != "no description yet" for j in got.values()))

    def test_one_that_was_killed_has_no_exit_code_and_is_not_new(self):
        self.agent("sync", StartInterval=60)
        said = lambda *_, **__: types.SimpleNamespace(returncode=0, stdout="\truns = 2\n\tlast exit reason = JETSAM_REASON_MADE_UP\n")
        self.assertEqual([(j["status"], j["error"]) for j in jobs_mac.listing(self.folder, said)], [("failed", "stopped before it was done")])

    def test_a_mac_with_none(self):
        self.assertEqual(self.listed(), {})
        self.assertEqual(jobs_mac.listing(f"{self.folder}/not-there", run), [])


if __name__ == "__main__":
    unittest.main()
