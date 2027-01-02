"""The Mac's own jobs for the list of jobs: made-up launchd agents, and a stand-in for `launchctl`."""
import datetime
import importlib.machinery
import importlib.util
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import unittest.mock

from paths import ROOT
from adapters import job_notes, jobs_mac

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

    def test_jobs_json_has_one_reader_for_the_list_and_the_command(self):
        command = importlib.machinery.SourceFileLoader("global_inbox", f"{ROOT}/bin/global-inbox")
        command = importlib.util.module_from_spec(importlib.util.spec_from_loader("global_inbox", command))
        command.__spec__.loader.exec_module(command)
        import jobs_kept  # by this name, as the command imports it
        with unittest.mock.patch.object(jobs_kept, "read", return_value={"a": {}}), unittest.mock.patch.object(jobs_mac.jobs_kept, "read", return_value={"b": {}}):
            self.assertEqual((command.chosen_in_jobs(), jobs_mac.kept()), ({"a": {}}, {"b": {}}))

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

    def test_one_of_the_built_in_that_can_t_be_read_leaves_the_rest(self):
        self.agent("check", StartInterval=60)
        self.agent("look", StartInterval="soon")
        for name, text in (("sync", '<?xml version="1.0"?><plist><dict><key>'), ("cost-facts", '<plist version="1.0"><array/></plist>')):
            with open(f"{self.folder}/com.global-inbox.{name}.plist", "w") as f:
                f.write(text)
        self.assertEqual(list(self.listed()), ["mac-check"])

    def test_the_next_time_from_the_calendar(self):
        now = datetime.datetime(2026, 1, 7, 12, 0).timestamp()  # a Wednesday
        after = lambda **at: (lambda t: t and f"{datetime.datetime.fromtimestamp(t):%m-%d %H:%M}")(jobs_mac.following(at, now))
        self.assertEqual([after(StartCalendarInterval={"Hour": 3, "Minute": 0}), after(StartCalendarInterval={"Weekday": 0, "Hour": 17, "Minute": 0}),
                          after(StartCalendarInterval=[{"Weekday": 3, "Hour": 15, "Minute": 0}, {"Day": 9, "Hour": 1}]), after(StartInterval=60)],
                         ["01-08 03:00", "01-11 17:00", "01-07 15:00", None])

    def test_a_review_of_ours_with_the_notes_it_left(self):
        vault = f"{self.folder}/vault"
        os.makedirs(f"{vault}/_hermes/logs/cost")
        for day, text in (("2026-01-04", "# Cost\n\n**In one line:** 12 sessions, a quiet week\n"), ("2026-01-11", "# Cost\n\nNo such line.\n")):
            with open(f"{vault}/_hermes/logs/cost/{day}.md", "w") as f:
                f.write(text)
        self.agent("cost-facts", StartInterval=60, ReviewNotes=["_hermes/logs/cost/????-??-??.md"])
        job, = jobs_mac.listing(self.folder, run, vault=vault)
        self.assertEqual((job["group"], [(n["line"], n["note"]) for n in job["before"]]),
                         ("review", [("", "_hermes/logs/cost/2026-01-11"), ("12 sessions, a quiet week", "_hermes/logs/cost/2026-01-04")]))
        self.assertEqual(job["last"], job["before"][0]["at"])

    def test_a_vault_named_from_the_home_folder_is_read(self):
        os.makedirs(f"{self.folder}/vault/cost")
        with open(f"{self.folder}/vault/cost/2026-01-04.md", "w") as f:
            f.write("In one line: a quiet week\n")
        with unittest.mock.patch.dict(os.environ, {"HOME": self.folder}):  # as the settings have it: "~/…"
            self.assertEqual([n["note"] for n in job_notes.read("~/vault", ["cost/*.md"])], ["cost/2026-01-04"])

    def test_no_note_out_of_a_private_folder_also_by_a_link(self):
        vault = f"{self.folder}/vault"
        for folder in ("private", "open"):
            os.makedirs(f"{vault}/{folder}")
        with open(f"{vault}/private/2026-01-04.md", "w") as f:
            f.write("In one line: PRIVATEWORD\n")
        os.symlink(f"{vault}/private/2026-01-04.md", f"{vault}/open/2026-01-04.md")
        for pattern in ("private/*.md", "Private/*.md", "*/*.md", "open/*.md", "../vault/private/*.md", f"{vault}/private/*.md"):
            self.assertEqual(job_notes.read(vault, [pattern]), [], pattern)

    def test_the_one_line_of_a_note(self):
        self.assertEqual(job_notes.sentence("# Mail\n\n## What I found\n\n23 of the [[a|sampled]] fit. The rest don't.\n", "What I found"),
                         "23 of the sampled fit.")
        self.assertEqual(job_notes.sentence("## What I found\n\n| a |\n", "What I found"), "")
        self.assertEqual(job_notes.sentence("## What I found\n1. **The list** is too long. So it is.\n2. More\n", "What I found"), "The list is too long.")

    def test_only_the_day_of_a_look_that_names_a_job(self):
        line = lambda number, at, **more: {"ev": "dated", "look": number, "do": "add", "at": at, "due": at, **more}
        self.assertEqual(jobs_mac.dated([line("a", 900, job="speed-look", words="made up"), line("b", 500, job="speed-look"), line("c", 100)]),
                         {"speed-look": 500})
        got = jobs_mac.listing(self.folder, run, looks={"speed-look": 500})
        self.assertEqual([(j["id"], j["group"], j["next"], "words" in j) for j in got], [("speed-look", "look", 500, False)])

    def test_a_mac_with_none(self):
        self.assertEqual(self.listed(), {})
        self.assertEqual(jobs_mac.listing(f"{self.folder}/not-there", run), [])


def entry(**more):
    return {"name": "Weekly summary", "what": "What was done this week.", "result": "A note", "run": True, **more}


class Named(unittest.TestCase):
    """The jobs a Mac names itself, in the settings' `jobs`, and Run now on them."""
    LABEL = "com.example.weekly-summary"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.asked, self.state, self.kick = folder.name, [], "\tstate = not running\n\tlast exit code = 0\n", 0
        self.agent(self.LABEL, StartCalendarInterval={"Weekday": 5, "Hour": 15, "Minute": 0})

    def agent(self, label, **more):
        with open(f"{self.folder}/{label}.plist", "wb") as f:
            plistlib.dump({"Label": label, **more}, f)

    def run_(self, argv, **_):
        self.asked.append(argv[1:])
        if argv[1] == "kickstart":
            if isinstance(self.kick, Exception):
                raise self.kick
            return types.SimpleNamespace(returncode=self.kick, stdout="")
        return types.SimpleNamespace(returncode=0, stdout=self.state)

    def listed(self, named, buttons=True):
        return jobs_mac.listing(self.folder, self.run_, named, buttons)

    def press(self, named, do="run", ident=None):
        return jobs_mac.press(ident or f"mac-{self.LABEL}", do, named, self.folder, self.run_)

    def kicked(self):
        return [a for a in self.asked if a[0] == "kickstart"]

    def test_only_a_named_job_shows_with_its_words(self):
        self.agent("com.example.other", StartInterval=60)
        self.assertEqual(self.listed(None), [])
        got, = self.listed({self.LABEL: entry()})
        self.assertEqual((got["id"], got["name"], got["what"], got["result"], got["when"], got["status"], got["group"], got["press"], got["ai"]),
                         (f"mac-{self.LABEL}", "Weekly summary", "What was done this week.", "A note", "0 15 * * 5", "ok", "mac", ["run"], False))
        self.assertTrue(self.listed({self.LABEL: entry(ai=True)})[0]["ai"])

    def test_no_button_without_run_and_none_where_it_is_not_asked_for(self):
        self.assertEqual(self.listed({self.LABEL: entry(run=False)})[0]["press"], [])
        self.assertNotIn("press", self.listed({self.LABEL: entry()}, buttons=False)[0])

    def test_a_named_one_that_is_wrong_gets_a_line_and_the_list_holds(self):
        with open(f"{self.folder}/com.example.broken.plist", "w") as f:
            f.write("not a plist")
        named = {self.LABEL: entry(), "com.example.gone": entry(name="Gone"), "com.example.broken": entry(name="Broken"),
                 "com.example.words": "just words", "com.example.noname": {"run": True}, "../x": entry(name="Path"),
                 "com.example.flag": entry(name="Flag", run="yes")}
        got = {j["id"].removeprefix("mac-"): (j["name"], j["status"], j["error"], j["press"]) for j in self.listed(named)}
        wrong = "its entry in the settings is wrong"
        self.assertEqual(got, {self.LABEL: ("Weekly summary", "ok", "", ["run"]),
                               "com.example.gone": ("Gone", "failed", "no plist of that name in LaunchAgents", []),
                               "com.example.broken": ("Broken", "failed", "its plist can't be read", []),
                               "com.example.words": ("com.example.words", "failed", wrong, []),
                               "com.example.noname": ("com.example.noname", "failed", wrong, []),
                               "../x": ("Path", "failed", wrong, []), "com.example.flag": ("Flag", "failed", wrong, [])})
        self.assertEqual([(j["status"], j["error"]) for j in self.listed(["not", "a", "table"])], [("failed", "`jobs` in the settings is wrong")])

    def test_one_of_the_built_in_is_not_named_twice_and_has_no_button(self):
        self.agent("com.global-inbox.check", StartInterval=60)
        named = {"com.global-inbox.check": entry()}
        got, = self.listed(named)
        self.assertEqual((got["id"], got["name"], got.get("press", [])), ("mac-check", "Nightly check", ["pause"]))  # its own Off, not the named Run now
        self.assertEqual(self.press(named, ident="mac-check")[0], 409)
        self.assertEqual(self.kicked(), [])

    def test_a_press_starts_it_without_stopping_a_run(self):
        self.assertEqual(self.press({self.LABEL: entry()}), (200, "Started"))
        self.assertEqual(self.kicked(), [["kickstart", f"gui/{os.getuid()}/{self.LABEL}"]])

    def test_a_press_that_is_refused_starts_nothing(self):
        for named, do, ident in (({self.LABEL: entry(run=False)}, "run", None), ({self.LABEL: entry()}, "pause", None),
                                 ({self.LABEL: entry()}, "resume", None), ({}, "run", None),
                                 ({self.LABEL: entry()}, "run", "mac-com.example.other")):
            self.assertEqual(self.press(named, do, ident)[0], 409, (named, do, ident))
        self.assertEqual(self.kicked(), [])

    def test_one_that_launchd_says_is_running_is_marked_with_no_time(self):
        self.state = "\tstate = running\n\tlast exit code = 0\n"
        got, = self.listed({self.LABEL: entry()})
        self.assertEqual((got.get("running"), got.get("since"), got.get("usual")), (True, None, None))
        self.state = "\tstate = not running\n\tlast exit code = 0\n"
        self.assertNotIn("running", self.listed({self.LABEL: entry()})[0])

    def test_a_job_that_is_running_is_left_alone(self):
        self.state = "\tstate = running\n"
        self.assertEqual(self.press({self.LABEL: entry()}), (409, "It is running already. Nothing was done."))
        self.assertEqual(self.kicked(), [])

    def test_one_that_runs_after_it_was_killed_is_not_called_new(self):
        self.state = "\tstate = running\n\truns = 3\n"  # launchd names no exit code then, as tried; in a first run it says "(never exited)"
        got, = self.listed({self.LABEL: entry()})
        self.assertEqual((got["status"], got["error"]), ("failed", "stopped before it was done"))
        self.state = "\tstate = running\n\truns = 1\n\tlast exit code = (never exited)\n"
        got, = self.listed({self.LABEL: entry()})
        self.assertEqual((got["status"], got["error"]), ("new", ""))

    def test_a_refusal_and_a_hang(self):
        self.kick = 113
        self.assertEqual(self.press({self.LABEL: entry()}), (502, "Not done. launchd didn't start it."))
        self.kick = subprocess.TimeoutExpired("launchctl", 5)
        self.assertEqual(self.press({self.LABEL: entry()}), (504, "No answer from launchd, so it may have started. Look again."))


class Changing(unittest.TestCase):
    """Off, on and another time on this Mac's jobs, with a stand-in for `launchctl` that holds what is loaded and what is disabled."""
    LABEL = "com.example.weekly-summary"
    FRIDAY = {"StartCalendarInterval": {"Weekday": 5, "Hour": 15, "Minute": 0}}
    MONDAY = {"kind": "week", "day": 1, "hours": [9], "minute": 30}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.state = folder.name, f"{folder.name}/jobs.json"
        self.loaded, self.disabled, self.asked, self.going, self.refuse, self.server = set(), set(), [], False, 0, 0
        self.named = {self.LABEL: entry(change=True)}
        self.agent(self.LABEL, **self.FRIDAY)

    def agent(self, label, **more):
        with open(f"{self.folder}/{label}.plist", "wb") as f:
            plistlib.dump({"Label": label, "ProgramArguments": ["/made/up"], **more}, f)
        self.loaded.add(label)

    def plist(self, label=None):
        with open(f"{self.folder}/{label or self.LABEL}.plist", "rb") as f:
            return plistlib.load(f)

    def run_(self, argv, **_):
        done = lambda code, out="": types.SimpleNamespace(returncode=code, stdout=out)
        if argv[0] != "launchctl":
            self.asked.append(argv)
            return done(self.server)
        verb, last = argv[1], argv[-1].rsplit("/", 1)[-1].removesuffix(".plist")
        if verb == "print":
            return done(0, "\tstate = running\n" if self.going else "\tstate = not running\n") if last in self.loaded else done(113)
        self.asked.append([verb, last])
        if verb == "bootstrap":
            if self.refuse or last in self.disabled:
                self.refuse = max(0, self.refuse - 1)
                return done(5)
            self.loaded.add(last)
        elif verb == "bootout":
            self.loaded.discard(last)
        elif verb == "disable":
            self.disabled.add(last)
        elif verb == "enable":
            self.disabled.discard(last)
        return done(0)

    def row(self, label=None):
        label = (label or self.LABEL).removeprefix("com.global-inbox.")
        got = jobs_mac.listing(self.folder, self.run_, self.named, True, state=self.state)
        return next(j for j in got if j["id"] == f"mac-{label}")

    def press(self, do, choice=None, was=None, ident=None):
        if do == "often" and was is None:
            was = self.row()["when"] if not ident else next(j for j in jobs_mac.listing(self.folder, self.run_, self.named, True, state=self.state) if j["id"] == ident)["when"]
        with unittest.mock.patch("time.sleep"):
            return jobs_mac.press(ident or f"mac-{self.LABEL}", do, self.named, self.folder, self.run_, choice=choice, was=was, state=self.state)

    def test_only_one_that_says_change_has_the_buttons(self):
        self.assertEqual(self.row()["press"], ["run", "pause", "often"])
        self.named = {self.LABEL: entry()}
        self.assertEqual(self.row()["press"], ["run"])
        self.assertEqual(self.press("pause")[0], 409)
        self.named = {self.LABEL: entry(change="yes")}
        self.assertEqual(self.row()["error"], "its entry in the settings is wrong")

    def test_a_link_a_shared_one_and_one_that_is_kept_alive_are_not_changed(self):
        os.rename(f"{self.folder}/{self.LABEL}.plist", f"{self.folder}/real")
        os.symlink(f"{self.folder}/real", f"{self.folder}/{self.LABEL}.plist")
        self.assertEqual(self.row()["press"], ["run"])
        for label, more in ((f"{jobs_mac.SHARED}x", self.FRIDAY), ("com.example.kept", {**self.FRIDAY, "KeepAlive": True})):
            self.agent(label, **more)
            self.named = {label: entry(change=True)}
            self.assertEqual(self.row(label)["press"], ["run"], label)

    def test_off_holds_and_on_brings_it_back(self):
        self.assertEqual(self.press("pause"), (200, "Off."))
        self.assertEqual((self.loaded, self.disabled), (set(), {self.LABEL}))
        got = self.row()
        self.assertEqual((got["status"], got["error"], got["next"], got["press"]), ("off", "", None, ["resume", "often"]))
        self.assertEqual(self.press("run")[0], 409)
        self.assertEqual(self.press("resume"), (200, "On again."))
        self.assertEqual((self.loaded, self.disabled, jobs_mac.kept(self.state)), ({self.LABEL}, set(), {}))

    def test_another_time_and_back_to_the_one_it_came_with(self):
        code, said = self.press("often", self.MONDAY)
        self.assertEqual(code, 200, said)
        self.assertEqual(self.plist(), {"Label": self.LABEL, "ProgramArguments": ["/made/up"], "StartCalendarInterval": {"Weekday": 1, "Hour": 9, "Minute": 30}})
        self.assertEqual((self.row()["when"], self.row()["often"]["usual_line"]), ("30 9 * * 1", "0 15 * * 5"))
        self.assertEqual(jobs_mac.kept(self.state)[self.LABEL]["was"], self.FRIDAY)
        self.assertEqual(self.press("often", {"kind": "week", "day": 5, "hours": [15], "minute": 0})[0], 200)
        self.assertEqual((self.plist()["StartCalendarInterval"], jobs_mac.kept(self.state)), (self.FRIDAY["StartCalendarInterval"], {}))

    def test_a_time_its_own_installer_put_back_is_the_one_shown(self):
        self.press("often", self.MONDAY)
        self.agent(self.LABEL, StartCalendarInterval={"Weekday": 2, "Hour": 8, "Minute": 0})
        self.assertEqual((self.row()["when"], self.row()["often"]["usual_line"]), ("0 8 * * 2", "0 8 * * 2"))

    def test_launchd_refusing_the_new_file_gets_the_old_one_back(self):
        with open(f"{self.folder}/{self.LABEL}.plist", "rb") as f:
            before = f.read()
        self.refuse = 5  # every try with the new file
        code, said = self.press("often", self.MONDAY)
        self.assertEqual((code, said), (502, "Not done. launchd didn't take the new time, so the old one is back."))
        with open(f"{self.folder}/{self.LABEL}.plist", "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual((self.loaded, jobs_mac.kept(self.state)), ({self.LABEL}, {}))

    def test_nothing_while_it_runs_or_after_it_was_changed_meanwhile(self):
        self.assertEqual(self.press("often", self.MONDAY, was="0 1 * * *"), (409, "It was changed meanwhile. Nothing was saved."))
        self.going = True
        self.assertEqual(self.press("often", self.MONDAY), (409, "It is running now. Nothing was done."))
        self.assertEqual(self.press("pause"), (409, "It is running now. Nothing was done."))
        self.assertEqual((self.asked, self.plist()["StartCalendarInterval"]), ([], self.FRIDAY["StartCalendarInterval"]))

    def test_changed_while_off_is_saved_and_not_loaded(self):
        self.press("pause")
        self.assertEqual(self.press("often", self.MONDAY), (200, "Saved. It is off, so it starts once you turn it on."))
        self.assertEqual((self.loaded, self.row()["when"], self.row()["status"]), (set(), "30 9 * * 1", "off"))

    def test_an_hourly_interval_is_every_hour_already_and_comes_back_as_it_was(self):
        self.agent(self.LABEL, StartInterval=3600)
        self.assertEqual(self.press("often", {"kind": "hour", "minute": 0}), (200, "Saved. That is the time it has."))
        self.press("often", self.MONDAY)
        self.press("often", {"kind": "hour", "minute": 0})
        self.assertEqual(jobs_mac.times(self.plist()), {"StartInterval": 3600})

    def test_one_launchd_doesn_t_run_gets_no_next_run_said(self):
        self.loaded.clear()
        self.assertEqual(self.press("often", self.MONDAY), (200, "Saved, but launchd doesn't run it. Turn it off and on again."))
        self.press("pause")
        self.assertEqual((self.press("resume")[0], self.loaded), (200, {self.LABEL}))

    def test_what_can_t_be_written_down_isn_t_done(self):
        os.mkdir(f"{self.state}.new")
        self.assertEqual([self.press("often", self.MONDAY)[0], self.press("pause")[0]], [502, 502])
        self.assertEqual((self.loaded, self.disabled, jobs_mac.times(self.plist())), ({self.LABEL}, set(), self.FRIDAY))

    def test_launchd_refusing_leaves_nothing_written_down(self):
        self.press("pause")
        self.refuse = 5
        self.assertEqual(self.press("resume"), (502, "Not done. launchd didn't take it."))
        self.assertEqual((self.row()["status"], self.disabled), ("off", {self.LABEL}))

    def test_the_nightly_check_tells_the_server_first(self):
        label = "com.global-inbox.check"
        self.agent(label, StartCalendarInterval={"Hour": 3, "Minute": 0})
        self.assertEqual(self.row(label)["press"], ["pause"])
        self.server = 1
        self.assertEqual(self.press("pause", ident="mac-check"), (502, "Not done. The server couldn't be told, so it stays on."))
        self.assertEqual((label in self.loaded, self.disabled), (True, set()))
        self.server, self.asked = 0, []
        self.assertEqual(self.press("pause", ident="mac-check")[0], 200)
        self.assertEqual(self.asked[0], ["/made/up", "check", "--off"])
        self.assertEqual(self.press("resume", ident="mac-check")[0], 200)
        self.assertIn(["/made/up", "check", "--on"], self.asked)

    def test_what_has_no_switch_says_why(self):
        for name in ("sync", "look"):
            self.agent(f"com.global-inbox.{name}", StartInterval=60)
            got = self.row(f"com.global-inbox.{name}")
            self.assertEqual((got["press"], got["why"][:10]), ([], "Always on,"))
        self.assertNotIn("why", jobs_mac.listing(self.folder, self.run_, state=self.state)[0])  # the phone has no buttons


class When(unittest.TestCase):
    def test_what_a_cron_line_can_say(self):
        at = lambda *times: jobs_mac.when({"StartCalendarInterval": list(times)})
        self.assertEqual(at({"Hour": 8, "Minute": 0}, {"Hour": 15, "Minute": 0}), "0 8,15 * * *")
        self.assertEqual(at({"Weekday": 7, "Hour": 9, "Minute": 30}), "30 9 * * 0")
        self.assertEqual(jobs_mac.when({"StartCalendarInterval": {"Day": 1, "Hour": 9, "Minute": 0}}), "0 9 1 * *")
        self.assertEqual(at({"Minute": 15}), "15 * * * *")
        self.assertEqual(at(*({"Hour": h, "Minute": 0, "Weekday": d} for d in range(7) for h in (8,))), "0 8 * * *")

    def test_what_it_cannot_say_is_in_words(self):
        at = lambda *times: jobs_mac.when({"StartCalendarInterval": list(times)})
        self.assertEqual(at(*({"Weekday": d, "Hour": 15, "Minute": 0} for d in range(1, 6))), "0 15 * * 1-5")
        self.assertEqual(at({"Weekday": 1, "Hour": 8, "Minute": 5}, {"Weekday": 3, "Hour": 8, "Minute": 5}), "Mon, Wed 8:05")
        for odd in ([{"Hour": 8, "Minute": 0}, {"Hour": 9, "Minute": 30}], [{"Month": 1, "Day": 1, "Hour": 0, "Minute": 0}], [{"Hour": 3}],
                    [{"Weekday": 1, "Minute": 0}], [{"Hour": "three", "Minute": 0}], ["soon"]):
            self.assertEqual(at(*odd), "at set times", odd)

    def test_without_a_time(self):
        self.assertEqual(jobs_mac.when({}), "no set time")
        self.assertEqual(jobs_mac.when({}, run=True), "only with Run now")
        self.assertEqual(jobs_mac.when({"RunAtLoad": True}, run=True), "at login")
        self.assertEqual(jobs_mac.when({"KeepAlive": True}, run=True), "no set time")



class OnHermes(unittest.TestCase):
    def test_what_gi_jobs_loads_is_installed_there(self):
        """`gi jobs` runs on Hermes too, from the files that `hermes/targets` names."""
        with tempfile.TemporaryDirectory() as d, open(f"{ROOT}/hermes/targets", encoding="utf-8") as f:
            for line in f:
                _, source, to, *_ = [*line.strip().split(":"), "", "", ""]
                if "/.local/share/gi/" in to:
                    to = f"{d}/{to.split('/.local/share/gi/')[1]}"
                    os.makedirs(os.path.dirname(to), exist_ok=True)
                    shutil.copy(f"{ROOT}/hermes/{source}", to)
            r = subprocess.run([sys.executable, "-B", "-c", "from adapters import jobs_mac, news_mac; print(news_mac.row(), news_mac.line())"], cwd=d,
                               env={**os.environ, "HOME": d}, capture_output=True, text=True)
        self.assertEqual((r.stdout, r.stderr), ("[] None\n", ""))


if __name__ == "__main__":
    unittest.main()
