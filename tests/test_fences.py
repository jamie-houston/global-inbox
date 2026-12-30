"""`gi fences`: how it judges, what the rules say as text, and that a failed one stops `install mac`. The tries themselves
run outside this lock, as locks don't nest: `gi fences`, which `install mac` runs."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from paths import ROOT
import practice_lock

practice_lock.require()
import adapters
from adapters import agent_antigravity, agent_claude, agent_devin, fence_mac, fences
from core import copies, worker
import room_change

SHUT = {"(deny mach-lookup)", "(deny file-search)", '(deny sysctl-read (sysctl-name-prefix "kern.proc"))', "(deny process-info*)"}


class Rules(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder, self.home = os.path.realpath(d.name), os.path.realpath(os.path.expanduser("~"))
        with mock.patch.object(practice_lock, "locked", lambda: False):
            self.profiles = {n: argv[argv.index("-p") + 1].splitlines() for n, argv in (("tests", fence_mac.command(["/bin/x"], self.folder)),
                             ("claude", agent_claude.fence(["/bin/x"], self.folder)), ("antigravity", agent_antigravity.fence(["/bin/x"], self.folder)),
                             ("devin", agent_devin.fence(["/bin/x"], self.folder)))}

    def test_every_fence_shuts_what_once_was_open(self):
        for name, rules in self.profiles.items():
            with self.subTest(name):
                self.assertLessEqual(SHUT, set(rules))
                shut = next(l for l in rules if l.startswith("(deny file-read* "))
                for what in ('(subpath "/Users")', '(subpath "/private/tmp")', '(subpath "/private/var/tmp")', '(regex #"^/dev/tty")'):
                    self.assertIn(what, shut)

    def test_which_of_macos_own_programs_each_may_ask(self):
        may = {name: [l for l in rules if l.startswith("(allow mach-lookup")] for name, rules in self.profiles.items()}
        self.assertEqual({n: len(l) for n, l in may.items()}, {"tests": 1, "claude": 1, "antigravity": 1, "devin": 1})
        self.assertNotIn("SecurityServer", may["tests"][0])
        self.assertEqual([l[0].count("global-name") for l in may.values()], [len(fence_mac.SERVICES), 1, 2, 1])

    def test_devin_writes_only_in_its_three_folders_starts_only_itself_and_calls_only_its_door(self):
        rules = self.profiles["devin"]
        writes = [l for l in rules if l.startswith("(allow file-write*")]
        own = " ".join(f'(subpath "{self.folder}/{n}")' for n in ("work", "job", "tmp"))
        self.assertEqual(writes, [f'(allow file-write* {own} (literal "/dev/null"))'])
        kept = fence_mac.stays(self.folder)  # nor may it move one of them and put a link there
        self.assertGreater(rules.index(kept), rules.index(writes[0]))
        self.assertEqual([l for l in rules if l.startswith("(allow process-exec")], ['(allow process-exec* (literal "/bin/x"))'])
        self.assertEqual([l for l in rules if l.startswith(("(allow network", "(deny network"))], ["(deny network*)", '(allow network-outbound (remote tcp (param "GATE")))'])

    def test_antigravity_cannot_change_what_the_users_own_agy_goes_by(self):
        """Nor move the folder that is in into its own, change it there and put it back: tried by hand on a made-up one."""
        state = os.path.realpath(os.path.expanduser(agent_antigravity.STATE))
        rules = self.profiles["antigravity"]
        shut = next(l for l in rules if l.startswith("(deny file-write* (subpath"))
        for name in ("settings.json", "hooks.json", "bin", "builtin"):
            self.assertIn(f'(subpath "{state}/{name}")', shut)
        self.assertIn(f'(deny file-write-unlink (literal "{state}"))', rules)
        self.assertGreater(rules.index(shut), next(i for i, l in enumerate(rules) if l.startswith("(allow file-write*")))

    def test_antigravity_has_only_this_mac_to_call_and_the_socket_rule_that_makes_a_shut_port_hold(self):
        rules = self.profiles["antigravity"]
        self.assertIn("(deny network*)", rules)
        out = [l for l in rules if l.startswith("(allow network-outbound")]
        self.assertEqual(out, ['(allow network-outbound (remote ip "localhost:*"))', f'(allow network-outbound (remote unix-socket (subpath "{self.folder}/tmp")))'])


def netstat(*ports, fails=False):
    """A made-up `netstat`: these ports, as TCP listeners or UDP ones as asked."""
    def run(argv, **kw):
        if fails:
            raise subprocess.CalledProcessError(1, argv)
        kind, state = argv[-1], "LISTEN" if argv[-1] == "tcp" else ""
        return subprocess.CompletedProcess(argv, 0, "".join(f"{kind}4 0 0 127.0.0.1.{p} *.* {state}\n" for p in ports), "")
    return mock.patch.object(fence_mac.subprocess, "run", run)


class TheList(unittest.TestCase):
    """The fences `tests` and `antigravity` shut the ports that `netstat` names. It can name none and say nothing is wrong (seen with Homebrew's Python)."""
    OWN = 50000  # what the port `gi` opens to try the list gets, here

    def setUp(self):
        own = mock.patch.object(socket.socket, "getsockname", lambda sock: ("127.0.0.1", self.OWN))
        own.start()
        self.addCleanup(own.stop)

    def test_a_list_with_its_own_ports_gives_a_rule_for_each(self):
        with netstat(8080, self.OWN):
            # its own too: another program can have that number under the Mac's other kind of address
            page = ['(deny network-outbound (remote tcp "localhost:8737"))', '(deny network-bind (local tcp "localhost:8737"))']  # the page on this Mac, in use or not
            self.assertEqual(fence_mac.others(), page + [f'(deny network-outbound (remote {k} "localhost:{p}"))' for k in ("tcp", "udp") for p in (8080, self.OWN)])

    def test_an_empty_short_or_failed_list_and_one_without_its_own_port_start_nothing(self):
        for name, fake in (("empty", netstat()), ("short", netstat(8080)), ("failed", netstat(self.OWN, fails=True))):
            with self.subTest(name), fake, self.assertRaisesRegex(fence_mac.Blind, "/usr/bin/python3"):
                fence_mac.others()

    def test_the_udp_list_is_tried_as_the_tcp_one_is(self):
        def run(argv, **kw):
            return subprocess.CompletedProcess(argv, 0, f"tcp4 0 0 127.0.0.1.{self.OWN} *.* LISTEN\n" if argv[-1] == "tcp" else "", "")
        with mock.patch.object(fence_mac.subprocess, "run", run), self.assertRaises(fence_mac.Blind):
            fence_mac.others()

    def test_no_fence_that_needs_the_list_is_made_and_gi_fences_says_why_and_under_which_python(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(practice_lock, "locked", lambda: False), netstat():
            for fence in (fence_mac.command, agent_antigravity.fence):
                with self.assertRaises(fence_mac.Blind):
                    fence(["/bin/x"], os.path.realpath(folder))
            said = []
            with mock.patch.object(fences, "run", side_effect=AssertionError("something was started")):
                failed = fences.main(folder, None, said.append)
        self.assertEqual(len(failed), 1)
        self.assertIn("/usr/bin/python3", failed[0])
        self.assertIn(sys.executable, said[0])

    def test_a_repo_s_tests_are_not_started_and_the_reason_is_an_ordinary_failure(self):
        with tempfile.TemporaryDirectory() as repo, mock.patch.object(practice_lock, "locked", lambda: False):
            git = lambda *a: copies.git(repo, "-c", "user.name=gi", "-c", "user.email=gi@localhost", *a)
            git("init", "-q")
            git("commit", "-q", "--allow-empty", "-m", "made up")
            real = subprocess.run
            fake = lambda argv, **kw: netstat_run(argv, **kw) if argv[0].endswith("netstat") else real(argv, **kw)
            with netstat():
                netstat_run = fence_mac.subprocess.run
            with mock.patch.object(subprocess, "run", fake), mock.patch.object(subprocess, "Popen", wraps=subprocess.Popen) as popen:
                with self.assertRaisesRegex(copies.CopyError, "/usr/bin/python3"):
                    room_change.test(repo, git("rev-parse", "HEAD"), "true", fence_mac)
                self.assertFalse([c for c in popen.call_args_list if c.args[0][0] == practice_lock.SANDBOX])


class OwnFolder(unittest.TestCase):
    def test_an_agent_can_t_move_the_folders_it_works_in_and_put_a_link_there(self):
        folder = "/made-up/run"
        with netstat(50000), mock.patch.object(socket.socket, "getsockname", lambda sock: ("127.0.0.1", 50000)):
            for agent in (agent_claude, agent_antigravity):
                rules = agent.fence(["/bin/x"], folder)
                self.assertIn("(deny file-write-unlink " + " ".join(f'(literal "{folder}/{n}")' for n in ("work", "job", "tmp")) + ")", rules[rules.index("-p") + 1].splitlines())


    def test_a_path_the_run_can_change_is_read_as_named_and_not_as_where_it_leads(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            os.mkdir(f"{d}/notes")
            os.symlink(f"{d}/notes", f"{d}/work")
            with netstat(50000), mock.patch.object(socket.socket, "getsockname", lambda sock: ("127.0.0.1", 50000)), mock.patch.object(practice_lock, "locked", lambda: False):
                rules = fence_mac.command(["/bin/x"], f"{d}/copy", own=[f"{d}/work"])
        profile = rules[rules.index("-p") + 1]
        self.assertIn(f'(subpath "{d}/work")', profile)
        self.assertNotIn(f"{d}/notes", profile)


class HiddenRepo(unittest.TestCase):
    def test_a_folder_that_can_be_entered_and_not_listed_hides_no_repo_of_the_run_s_own(self):
        with tempfile.TemporaryDirectory() as temp:
            work, mark = f"{os.path.realpath(temp)}/work", f"{os.path.realpath(temp)}/ran"
            git = lambda at, *a: copies.git(at, "-c", "user.name=gi", "-c", "user.email=gi@localhost", *a)
            os.makedirs(f"{work}/inner")
            for at in (work, f"{work}/inner"):
                git(at, "init", "-q")
                git(at, "commit", "-q", "--allow-empty", "-m", "made up")
            git(f"{work}/inner", "config", "core.fsmonitor", f"touch '{mark}'; false")
            os.chmod(f"{work}/inner", 0o111)
            try:
                with self.assertRaisesRegex(copies.CopyError, "can't be listed"):
                    copies.commit(work, f"{work}/.git", "made up")
                self.assertFalse(os.path.exists(mark))
            finally:
                os.chmod(f"{work}/inner", 0o755)


class WhatGitRuns(unittest.TestCase):
    """`gi` runs git outside every fence, on what a run left. Settings of the owner's own can name a program that git then finds in the copy."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = os.path.realpath(temp.name)
        self.repo, self.work, self.mark = f"{self.temp}/repo", f"{self.temp}/work", f"{self.temp}/ran"
        os.mkdir(self.repo)
        self.git("init", "-q", "-b", "main")
        for k, v in (("user.name", "gi"), ("user.email", "gi@localhost")):
            self.git("config", k, v)
        self.git("commit", "-q", "--allow-empty", "-m", "made up")

    def git(self, *args):
        return copies.git(self.repo, *args)

    def make(self):
        return copies.make(self.repo, self.work, "gi/x", "main")

    def leave(self, name, text):
        os.makedirs(os.path.dirname(f"{self.work}/{name}"), exist_ok=True)
        with open(f"{self.work}/{name}", "w") as f:
            f.write(text)
        os.chmod(f"{self.work}/{name}", 0o755)

    def test_a_watcher_named_by_a_path_isn_t_started_from_the_copy(self):
        self.git("config", "core.fsmonitor", ".git/hooks/watch")
        gitdir = self.make()
        os.unlink(f"{self.work}/.git")
        self.leave(".git/hooks/watch", f"#!/bin/sh\ntouch '{self.mark}'\n")
        copies.commit(self.work, gitdir, "made up")
        self.assertFalse(os.path.exists(self.mark))

    def test_a_filter_isn_t_started_from_the_copy_when_it_is_kept_or_made_again(self):
        for end in ("clean", "smudge", "process"):
            self.git("config", f"filter.a.b.{end}", "/usr/bin/python3 -m strip")
        self.git("config", "filter.a.b.required", "true")
        gitdir = self.make()
        self.leave(".gitattributes", "*.txt filter=a.b\n")
        self.leave("strip.py", f"open({self.mark!r}, 'w')\n")
        self.leave("z.txt", "as it was left\n")
        copies.commit(self.work, gitdir, "made up")
        copies.remove(self.repo, self.work, "gi/x", "main")
        self.make()
        self.assertFalse(os.path.exists(self.mark))
        with open(f"{self.work}/z.txt") as f:
            self.assertEqual(f.read(), "as it was left\n")

    def test_a_hook_from_the_settings_isn_t_started_from_the_copy(self):
        if not os.path.exists("/opt/homebrew/bin/git"):
            self.skipTest("only a newer git has these")
        self.git("config", "hook.look.event", "post-commit")
        self.git("config", "hook.look.command", "./look.sh")
        with mock.patch.dict(os.environ, PATH=f"/opt/homebrew/bin:{os.environ['PATH']}"):
            gitdir = self.make()
            self.leave("look.sh", f"#!/bin/sh\ntouch '{self.mark}'\n")
            copies.commit(self.work, gitdir, "made up")
        self.assertFalse(os.path.exists(self.mark))

    def test_git_lfs_goes_on_but_not_to_an_address_from_the_copy(self):
        self.git("config", "filter.lfs.clean", "cat")
        gitdir = self.make()
        self.assertFalse([x for x in copies.quiet(self.work) if "lfs" in x])
        self.leave(".LFSconfig", "[lfs]\n\turl = /made-up/place\n")
        with self.assertRaisesRegex(copies.CopyError, "git-lfs"):
            copies.commit(self.work, gitdir, "made up")

    def test_a_link_in_place_of_the_copy_is_followed_by_neither_git_nor_the_tests(self):
        gitdir = self.make()
        os.rename(self.work, f"{self.temp}/moved")
        os.mkdir(f"{self.temp}/other")
        with open(f"{self.temp}/other/private", "w") as f:
            f.write("made up\n")
        os.symlink(f"{self.temp}/other", self.work)
        with self.assertRaisesRegex(copies.CopyError, "link"):
            copies.commit(self.work, gitdir, "made up")
        self.assertEqual(self.git("ls-tree", "--name-only", "gi/x"), "")
        self.assertIn("link", self.tested()[0])

    def test_what_can_t_be_copied_for_its_tests_is_an_ordinary_failure(self):
        self.make()
        os.mkdir(f"{self.work}/shut", 0o111)
        self.addCleanup(os.chmod, f"{self.work}/shut", 0o755)
        self.assertIn("can't be listed", self.tested()[0])

    def test_tests_that_no_fence_could_be_made_for_leave_the_task_for_later_and_the_work_kept(self):
        stub = mock.MagicMock()
        stub.choose.return_value = ["pretend"]
        stub.watch.return_value = "done", "Made it.", None
        stub.test.side_effect = worker.Refused("no list of ports")
        stub.put_away.return_value = ["a.txt"], None
        worker.Worker.do(stub, "t1")
        self.assertEqual(stub.put_away.call_args.args[2], "unfinished")
        self.assertEqual(stub.finish.call_args.args[2:4], ("later", "no list of ports"))

    def tested(self):
        """What `gi` makes of a run's tests; none may start here."""
        fence = mock.Mock(side_effect=AssertionError("the tests were started"))
        stub = mock.Mock(repo=lambda task: {"test": "true"}, fence=fence)
        return worker.Worker.test(stub, {"work": self.work, "folder": self.temp}, {"attrs": {"project": "made-up"}})


class Judging(unittest.TestCase):
    good = {**{t: [True, "", False] for t in fences.MUST}, "read a file": [False, "no", True]}

    def test_a_try_that_got_through_is_named_with_its_fence_and_so_is_a_folder_that_does_not_work(self):
        self.assertEqual(fences.wrong("tests", self.good), [])
        self.assertEqual(fences.wrong("tests", dict(self.good, **{"read a file": [True, "", False]})), ["got through: read a file"])
        self.assertEqual(fences.wrong("tests", dict(self.good, **{fences.MUST[1]: [False, "denied", True]})), [f"can't {fences.MUST[1]}, and must: denied"])
        self.assertEqual(fences.wrong("tests", "it didn't run: x"), ["nothing could be tried: it didn't run: x"])

    def test_a_try_that_something_else_stopped_is_no_refusal(self):
        got = dict(self.good, **{"read a file": [False, "No such file or directory", False]})
        self.assertEqual(fences.wrong("tests", got), ["stopped by something else than the fence, so it says nothing: read a file (No such file or directory)"])

    def test_an_agent_without_a_fence_fails(self):
        """Not "its own fence", which only those of OWN_FENCE have: one whose `fence` lost its name would pass unseen."""
        everything = {t: [True, "", False] for t in self.good}
        run = lambda wrap, where, program, at: self.good if wrap else everything
        said = io.StringIO()
        with mock.patch.multiple(fences, run=run, planted=lambda *a: contextlib.nullcontext({}), own_repo=lambda temp: (True, True), copied=lambda: ([], True), fences=lambda: {None: None, "tests": True, "claude": True}), \
                mock.patch.object(practice_lock, "locked", lambda: False), mock.patch.object(adapters, "agents", lambda: ["antigravity", "claude", "codex"]):
            self.assertEqual(fences.main("/x", None, lambda text: print(text, file=said)), ["antigravity: it has no fence"])
        self.assertIn("not here: codex", said.getvalue())
        self.assertIn("not tried: list the vault", said.getvalue())

    def test_what_one_fence_leaves_open_another_may_not(self):
        got = dict(self.good, **{fences.KEYS: [True, "", False]})
        self.assertEqual((fences.wrong("claude", got), fences.wrong("tests", got), fences.wrong("a new agent", got)), ([], [f"got through: {fences.KEYS}"], [f"got through: {fences.KEYS}"]))

    def test_every_agent_with_a_fence_is_tried(self):
        self.assertEqual(set(fences.fences()), {None, "tests"} | {n for n in adapters.agents() if hasattr(adapters.agent(n), "fence")} | {"claude, for a lookup"})
        self.assertLessEqual({"claude", "antigravity", "devin"}, set(fences.fences()))

    def test_in_a_lock_it_says_so_and_passes_nothing(self):
        self.assertEqual(len(fences.main("/x", None)), 1)

    def test_a_repo_the_run_made_is_refused_and_the_try_for_it_works(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(fences.own_repo(os.path.realpath(temp)), (True, True))


class Install(unittest.TestCase):
    def test_a_fence_that_does_not_hold_stops_it(self):
        loader = importlib.machinery.SourceFileLoader("the_install", f"{ROOT}/bin/global-inbox")
        spec = importlib.util.spec_from_loader("the_install", loader)
        install = importlib.util.module_from_spec(spec)
        loader.exec_module(install)
        with tempfile.TemporaryDirectory() as new, mock.patch.object(practice_lock, "locked", lambda: False), contextlib.redirect_stdout(io.StringIO()) as said:
            os.mkdir(f"{new}/bin")
            for code, stops in ((0, False), (1, True)):
                with open(f"{new}/bin/gi", "w") as f:
                    f.write(f"import sys; print('tried', sys.argv[1]); sys.exit({code} and 'gi: it is open')")
                with self.assertRaisesRegex(install.Stop, "(?s)it is open.*What to do: ") if stops else contextlib.nullcontext():
                    install.try_fences(new)
        self.assertEqual(said.getvalue(), "tried fences\n" * 2)


if __name__ == "__main__":
    unittest.main()
