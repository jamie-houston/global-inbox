"""The private check at every commit and push (`tools/check-private.py`, `.githooks/`), in a made-up repo with a made-up word list.
What the check refuses is put together here from parts, so this file passes it."""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest

from paths import ROOT
import at_home
import practice_lock

practice_lock.require()

spec = importlib.util.spec_from_file_location("check_private", f"{ROOT}/tools/check-private.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
WORD = "Zanzibar"
FIRM = "a-" + "firm.com"
STRANGER = "somebody" + "@" + "a-firm.com"
OWN = "owner" + "@" + "own-domain.com"
NUMBERED = f"see chunk {2}"
BEFORE = "2020-01-01T00:00:00 +0000"


class MadeUp(unittest.TestCase):
    """What nobody owns passes without a row, and what only begins like it doesn't."""

    def found(self, words, path="core/a.py"):
        return [m[2] for m in check.finds(path, words, check.stops_of(self.words, None)[0] + check.stops_of(self.words, None)[1], [])]

    def setUp(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("quillfeather\n")
        self.words = f.name
        self.addCleanup(os.remove, f.name)

    def test_names_set_aside_for_examples_pass(self):
        for words in ("https://box.example:8443/x?a=1", "http://example.invalid", "https://a.b.test/x", "sam@shop.example", "sam@mail.example.test", "https://example.com/a", "(https://example.org),"):
            self.assertEqual(self.found(words), [], words)
        for words in (f"https://example.{FIRM}/x", f"https://{FIRM}/box.example", f"https://box.example@{FIRM}/x", f"https://example.com@{FIRM}/x", f"https://example.com:pw@{FIRM}",
                      f"https://example.com,x@{FIRM}/", f"https://box.example.{FIRM}", f"sam@example.{FIRM}", "sam@latest" + ".com", f"https://test.{FIRM}"):
            self.assertTrue(self.found(words), words)
        for words in (f"https://box.example@{FIRM}/x", f"https://example.com:pw@{FIRM}", f"https://example.com,x@{FIRM}/"):  # as an address too, not only as the mail in it
            self.assertIn(words, self.found(words))

    def test_an_id_that_is_nearly_all_one_character_passes(self):
        for words in ("1111111111111111", "a000000000000001", "3061000000000000", "11111111-2222-3333-4444-555555555555"):
            self.assertEqual(self.found(words), [], words)
        for words in ("30610000" + "00417263", "00000" + "0417263", "1234abcd" + "-0000" * 3 + "-000000000000", "a1b20000" + "00000000c3d4", "41111111" + "11111111417"):
            self.assertTrue(self.found(words), words)

    def test_a_chunk_has_a_number_in_the_tests_only(self):
        self.assertEqual(self.found("## Chunk 2: The roof", "tests/test_a.py"), [])
        self.assertTrue(self.found(f"## Chunk {2}: The roof"))
        for words in (f"story {55}", f"gi-{55}", f"chunk 5 of story {55}"):
            self.assertTrue(self.found(words, "tests/test_a.py"), words)


class Hooks(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.repo = f"{self.home}/repo"
        self.words = f"{self.home}/.local/share/global-inbox/private-words.txt"
        self.write(self.words, f"{WORD}\n", at="")
        self.env = {"HOME": self.home, "PATH": "/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1",
                    "GIT_CONFIG_NOSYSTEM": "1"}
        for name in ("tools/check-private.py", "tools/at_home.py", ".githooks/pre-commit", ".githooks/commit-msg", ".githooks/pre-push"):
            os.makedirs(os.path.dirname(f"{self.repo}/{name}"), exist_ok=True)
            shutil.copy(f"{ROOT}/{name}", f"{self.repo}/{name}")
        if os.path.exists(f"{ROOT}/tools/at_home.json"):  # a clone's made-up values: the made repo's check goes by the same ones
            shutil.copy(f"{ROOT}/tools/at_home.json", f"{self.repo}/tools/at_home.json")
        self.write("share/fine.txt", "# none\n")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", OWN)
        # what was there before the hooks: finds, and a commit not yet pushed
        self.write("old.txt", f"{WORD} was here\nsecond\n")
        self.git("init", "-q", "--bare", "-b", "main", f"{self.home}/far.git")
        self.git("remote", "add", "origin", f"{self.home}/far.git")
        self.commit("old", GIT_COMMITTER_DATE=BEFORE)
        subprocess.run(["/usr/bin/python3", "tools/check-private.py", "--on"], cwd=self.repo, env=self.env, check=True, capture_output=True)

    def write(self, name, text, at=None):
        path = os.path.join(self.repo if at is None else at, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def git(self, *args, code=0, **more):
        r = subprocess.run(["git", "-C", self.repo, *args], capture_output=True, text=True, env={**self.env, **more})
        if code is not None:
            self.assertEqual(r.returncode == 0, code == 0, f"git {args}: {r.stdout}{r.stderr}")
        return r.stdout + r.stderr

    def commit(self, message="made up", code=0, *args, **more):
        self.git("add", "-A")
        return self.git("commit", "-qm", message, *args, code=code, **more)

    def undo(self):
        self.git("reset", "-q", "--hard")
        self.git("clean", "-qfd")

    def push(self, code=0, what="main"):
        return self.git("push", "-q", "origin", what, code=code)

    def test_a_private_word_is_refused_in_a_line_a_name_and_a_message(self):
        head = self.git("rev-parse", "HEAD")
        self.write("core/a.py", f"one\n# {WORD}\n")
        self.assertIn(f"core/a.py:2: word {WORD}", self.commit(code=1))
        self.undo()
        self.write(f"core/{WORD}.py", "one\n")
        self.assertIn(f"word {WORD}", self.commit(code=1))
        self.undo()
        self.write("core/a.py", "one\n")
        self.assertIn(f"word {WORD}", self.commit(f"about {WORD}", code=1))
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_a_shared_job_is_read_too(self):
        self.write("shared/count/count.py", f"# for {WORD}\n")
        self.assertIn(f"shared/count/count.py:1: word {WORD}", self.commit(code=1))
        self.commit("past the hook", 0, "--no-verify")
        self.assertIn(f"shared/count/count.py:1: word {WORD}", self.push(code=1))

    def test_a_commit_that_a_later_one_repairs_stops_the_push(self):
        self.write("a.txt", f"{WORD}\n")
        self.commit("adds it", 0, "--no-verify")
        self.write("a.txt", "gone\n")
        self.commit("takes it out")
        self.assertIn(f"a.txt:1: word {WORD}", self.push(code=1))

    def test_what_was_there_before_does_not_count(self):
        self.push()
        self.write("old.txt", f"{WORD} was here\nsecond, changed\n")
        self.commit()
        self.git("mv", "old.txt", "moved.txt")
        self.commit()
        self.write("moved.txt", f"{WORD} was here, still\n")  # An edited line that keeps its find
        self.commit()
        self.push()
        self.write("moved.txt", f"{WORD} was here, still\n{WORD} again\n")
        self.assertIn("moved.txt:2", self.commit(code=1))

    def test_merging_an_older_branch_passes_and_what_the_merge_adds_does_not(self):
        self.git("checkout", "-qb", "other")
        self.write("old.txt", f"{WORD} was here\ntheirs\n")
        self.write("b.txt", f"{WORD}\n")
        self.commit("theirs", GIT_COMMITTER_DATE=BEFORE, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath", GIT_CONFIG_VALUE_0="/dev/null")
        self.git("checkout", "-q", "main")
        self.write("old.txt", f"{WORD} was here\nours\n")
        self.commit()
        self.git("merge", "-q", "other", code=1)
        self.write("old.txt", f"{WORD} was here\nboth\n{WORD} new\n")
        self.assertIn("old.txt:3", self.commit(code=1))
        self.write("old.txt", f"{WORD} was here\nboth\n")
        self.commit("merged")
        self.push()

    def test_public_takes_check_branches_beside_main_and_reads_every_commit_of_them(self):
        self.push()  # what is out before the switch isn't read again
        self.git("config", "user.email", "1+o@users.noreply.github.com")
        self.git("config", "globalinbox.public", "true")
        good = "check/0123456789ab-1700000000"  # the shape tools/github_run.py gives them: nobody reads a branch's name for private words
        for name in ("side", "check", "checks/a", f"x/{good}", "try-github-macs", "check/a", f"{good}/a", f"check/{WORD}-1700000000"):
            self.assertIn("only main", self.push(code=1, what=f"main:refs/heads/{name}"))
        self.git("tag", good)
        self.assertIn("only main", self.push(code=1, what=f"refs/tags/{good}"))
        self.git("tag", "-d", good)
        self.write("a.txt", "one\n")
        self.commit()
        self.push(what=f"main:refs/heads/{good}")
        self.write("a.txt", f"{WORD}\n")
        self.commit("adds it", 0, "--no-verify")
        self.write("a.txt", "gone\n")
        self.commit("takes it out")
        self.assertIn(f"a.txt:1: word {WORD}", self.push(code=1, what=f"main:refs/heads/{good}1"))
        self.git("push", "-q", "origin", f":{good}")  # and it can be taken away

    def test_an_address_of_somebody_else_and_the_switch_for_public(self):
        self.write("a.txt", "one\n")
        self.commit("not mine", 0, "--author", f"x <{STRANGER}>")
        self.assertIn(STRANGER, self.push(code=1))
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.write("a.txt", "one\n")
        self.commit()
        self.push()
        self.git("push", "-q", "origin", "main:side")
        self.git("config", "globalinbox.public", "true")
        self.assertIn("only main", self.push(code=1, what="main:side2"))
        self.git("tag", "t1")
        self.assertIn("only main", self.push(code=1, what="t1"))
        self.write("a.txt", "two\n")
        self.commit()
        self.assertIn(OWN, self.push(code=1))
        self.git("commit", "-q", "--amend", "--no-edit", "--reset-author", GIT_COMMITTER_EMAIL="1+o@users.noreply.github.com", GIT_AUTHOR_EMAIL="1+o@users.noreply.github.com")
        self.push()
        # GitHub's no-reply address holds the account's name: it is made to be published, so as this repo's own address it passes
        mine = f"1+{at_home.ME}-x@users.noreply.github.com"
        self.write("a.txt", "three\n")
        self.commit()
        self.git("commit", "-q", "--amend", "--no-edit", "--reset-author", GIT_COMMITTER_EMAIL=mine, GIT_AUTHOR_EMAIL=mine)
        self.assertIn("the owner's name", self.push(code=1))  # not this repo's address
        self.git("config", "user.email", mine)
        self.push()
        for name, text, message in (("b.txt", f"write to {mine}\n", "made up"), ("c.txt", "one\n", f"ask {mine}")):  # only as who made it
            self.write(name, text)
            self.assertIn("the owner's name", self.commit(message, code=1))
            self.commit(message, 0, "--no-verify")
            self.assertIn("the owner's name", self.push(code=1))
            self.git("reset", "-q", "--hard", "HEAD~1")
        for longer in (f"a{mine}", f"{mine}.example.com"):  # one that only holds it
            self.write("d.txt", "one\n")
            self.commit()
            self.git("commit", "-q", "--amend", "--no-edit", "--reset-author", GIT_COMMITTER_EMAIL=longer, GIT_AUTHOR_EMAIL=longer)
            self.assertIn("the owner's name", self.push(code=1))
            self.git("reset", "-q", "--hard", "HEAD~1")

    def test_the_accounts_own_no_reply_address_passes_as_an_author_in_the_private_repo_too(self):
        """A commit made on another computer keeps its author. Whose account it is, the address that is pushed to says."""
        account = f"{at_home.ME}-x"
        mine = f"12+{account}@users.noreply.github.com"
        self.git("config", "remote.origin.pushurl", f"{self.home}/far.git")
        self.git("config", "remote.origin.url", f"git@github.com:{account}/made-up.git")

        turn = iter(range(99))

        def made_by(name, address, code, **more):
            self.write("a.txt", f"{next(turn)}\n")
            self.commit("made up", 0, "--author", f"{name} <{address}>", **more)
            said = self.push(code=code)
            if code:
                self.assertIn("the owner's name", said)
                self.git("reset", "-q", "--hard", "HEAD~1")
        made_by(account, mine, 0)
        for name, address in ((account, STRANGER), (f"{account} y", mine), (account, f"12+{at_home.ME}-z@users.noreply.github.com"),
                              (account, f"{account}@users.noreply.github.com"), (account, f"{mine}.example.com"), (account, f"a{mine}")):
            with self.subTest(name=name, address=address):
                made_by(name, address, 1)
        made_by(account, mine, 1, GIT_COMMITTER_EMAIL=mine)  # who took it in is this Mac
        made_by(account, mine, 1, GIT_COMMITTER_NAME=account)
        self.write("b.txt", f"{account}\n")
        self.assertIn("the owner's name", self.commit(code=1))
        self.undo()
        self.write("b.txt", "one\n")
        self.assertIn("the owner's name", self.commit(f"by {account}", code=1))
        self.undo()
        for url in (f"https://git.example/{account}/made-up.git", f"https://github.com.example/{account}/made-up.git", "git@github.com:other/made-up.git"):
            with self.subTest(url=url):
                self.git("config", "remote.origin.url", url)
                made_by(account, mine, 1)
        self.git("config", "remote.origin.url", f"https://github.com/{account}/made-up.git")
        self.git("config", "globalinbox.public", "true")
        self.git("config", "user.email", "1+o@users.noreply.github.com")
        made_by(account, mine, 0)

    def test_what_passes(self):
        self.write("tests/t.py", "2026-01-02 March 3\n")
        self.write("shapes/s.json", "2026-01-02\n")
        self.write("core/a.py", "someone@example.com 192.0.2.7 https://example.org/a /home/hermes/x noreply@anthropic.com\n")
        self.commit(f"{NUMBERED}\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        self.write("core/b.py", "on 2026-01-02\n")
        self.assertIn("dates", self.commit(code=1))
        self.write("core/b.py", f"# {NUMBERED}\n")
        self.assertIn("story numbers", self.commit(code=1))
        self.write("core/b.py", "/home/" + "somebody/x\n")
        self.assertIn("home path", self.commit(code=1))

    def test_the_owners_name_in_an_address_that_is_fine_passes_only_there(self):
        name = at_home.ME
        address = f"https://example.org/{name}-{WORD.lower()}/x.git"
        self.write("share/fine.txt", "".join(f"{file} | {address} | where it is\n" for file in ("README.md", "share/fine.txt")))
        for file in ("README.md",):
            self.write(file, f"git clone {address} here\n")
        self.commit()
        self.push()
        for file, line in (("README.md", f"git clone {address} here, says {name}"), ("README.md", f"git clone {address} here, says {WORD}"),
                           
                           ("README.md", f"git clone {address}2 here"), ("b.md", address), ("share/fine.txt", f"b.md | {WORD} | why")):
            self.write(file, f"{line}\n")
            self.assertIn(f"{file}:1: ", self.commit(code=1), line)
            self.commit("x", 0, "--no-verify")
            self.assertIn(f"{file}:1: ", self.push(code=1), line)
            self.git("reset", "-q", "--hard", "HEAD~1")
        self.write("b.md", "one\n")
        self.assertIn(f"message:1: word {WORD}", self.commit(f"it is at {address}", code=1))

    def test_a_folder_on_an_older_branch_is_checked_too(self):
        self.git("rm", "-rq", ".githooks", "tools")
        self.commit("as before the hooks", 0, "--no-verify")
        self.git("branch", "older")
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.git("worktree", "add", "-q", f"{self.home}/side", "older")
        self.write("a.txt", f"{WORD}\n", at=f"{self.home}/side")
        self.git("-C", f"{self.home}/side", "add", "-A")
        self.assertIn(f"a.txt:1: word {WORD}", self.git("-C", f"{self.home}/side", "commit", "-qm", "x", code=1))
        self.git("-C", f"{self.home}/side", "commit", "-qnm", "x")
        self.assertIn(f"a.txt:1: word {WORD}", self.git("-C", f"{self.home}/side", "push", "-q", "origin", "older", code=1))

    def test_the_name_of_an_author_is_read(self):
        self.write("a.txt", "one\n")
        self.commit("x", 0, "--author", f"{WORD} <{OWN}>")
        self.assertIn(f"name {WORD}", self.push(code=1))

    def test_once_public_an_older_commit_is_checked_too(self):
        self.push()
        self.write("b.txt", f"{WORD}\n")
        self.commit("x", 0, "--no-verify", GIT_COMMITTER_DATE=BEFORE)
        self.git("config", "globalinbox.public", "true")
        self.assertIn(f"b.txt:1: word {WORD}", self.push(code=1))

    def test_a_word_joined_to_others_and_an_amount(self):
        fee = "1,234" + ".56"
        for line, said in ((f"open{WORD}List", f"word {WORD}"), (f"{WORD.lower()}2 = 1", f"word {WORD}"), (f"PAYMENT = {fee}  # the mortgage", "amount"),
                           ("the loan is $" + "900", "amount")):
            self.write("a.txt", f"{line}\n")
            self.assertIn(f"a.txt:1: {said}", self.commit(code=1), line)
        self.write("a.txt", f"{WORD.lower()}ish {WORD.upper()}ES, a balance of 12\n"
                   "version 1.25, $5 for lunch\n")
        self.commit()

    def test_a_very_long_line_is_read_in_time(self):
        self.write("a.txt", "aB3x" * 50000 + f" {WORD}\n")
        self.git("add", "-A")
        r = subprocess.run(["git", "-C", self.repo, "commit", "-qm", "x"], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertIn(f"word {WORD}", r.stderr)

    def test_without_the_word_list_nothing_is_committed(self):
        os.remove(self.words)
        self.write("a.txt", "one\n")
        self.assertIn("nothing was checked", self.commit(code=1))

    def test_a_folder_it_cannot_list_is_not_a_clean_one(self):
        self.write("a.txt", "one\n", at=f"{self.home}/copy/open")
        self.write("b.txt", f"{WORD}\n", at=f"{self.home}/copy/shut")
        shut = f"{self.home}/copy/shut"
        self.addCleanup(os.chmod, shut, 0o755)
        os.chmod(shut, 0o111)
        for folder in ("copy", "copy/shut", "nowhere"):
            r = subprocess.run(["/usr/bin/python3", f"{self.repo}/tools/check-private.py", f"{self.home}/{folder}"], env=self.env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, f"{folder}: {r.stdout}{r.stderr}")
            self.assertIn("nothing was checked", r.stderr)


if __name__ == "__main__":
    unittest.main()
