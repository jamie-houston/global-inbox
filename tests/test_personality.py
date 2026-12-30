"""How the front desk talks: the four ready ones, the person's own file, `task-session personality` and the start of the desk. In made-up
homes, with stand-ins for `launch`; the owner's own file is never looked at."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from paths import ROOT
import practice_lock
from test_share_install import copy_to

practice_lock.require()

try:
    import at_home  # the listed files alone have none
    DESK = at_home.DESK
except ImportError:
    DESK = None
NAMES = ("plain", "warm", "dry", "short")
# as they stand in the plan, word for word
SAMPLES = {
    "plain": ("Done. The dentist is moved to Thursday, 3 pm.",
              "The photo backup failed last night. 212 photos exist only on your phone. I'm running it again now.",
              "The newsletter is ready. **Should it go out Monday or Tuesday?**"),
    "warm": ("All set: the dentist is moved to Thursday, 3 pm. One less thing to think about.",
             "The photo backup failed last night, and 212 photos exist only on your phone. I know that's not what you want to wake up to. I'm running it again now.",
             "The newsletter is ready, and it reads well. **Would you like it to go out Monday or Tuesday?**"),
    "dry": ("Done. The dentist is moved to Thursday, 3 pm. Your teeth have been informed.",
            "The photo backup failed last night. 212 photos exist only on your phone. I'm running it again now, with less trust than before.",
            "The newsletter is ready, which makes one of us. **Should it go out Monday or Tuesday?**"),
    "short": ("Dentist: Thursday, 3 pm.",
              "Photo backup failed. 212 photos only on your phone. Running it again.",
              "Newsletter ready. **Monday or Tuesday?**"),
}


def slurp(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def ready(name):
    """(the tone, its samples) as the shared file has them."""
    tone, _, samples = slurp(f"{ROOT}/share/personalities/{name}.md").partition("\n## Sounds like\n")
    return tone.strip(), samples


ALWAYS = f"{ROOT}/share/personalities/always.md"


class Home(unittest.TestCase):
    code = ROOT

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.put(".config/gi/settings.json", '{"vault": "~/notes", "me": "robin"}')
        os.mkdir(f"{self.home}/notes")
        self.mine = f"{self.home}/.config/gi/personality.md"

    def put(self, name, text, mode=0o644):
        path = f"{self.home}/{name}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())
        os.chmod(path, mode)

    def env(self):
        return {"HOME": self.home, "PATH": "/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}

    def ts(self, *args, code=0, **env):
        r = subprocess.run([sys.executable, f"{self.code}/bin/task-session", "personality", *args], capture_output=True, text=True, timeout=60,
                           env={**self.env(), **env}, cwd=self.home, stdin=subprocess.DEVNULL)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r

    def kept(self):
        return sorted(n for n in os.listdir(f"{self.home}/.config/gi") if re.fullmatch(r"personality-.*", n))


class Command(Home):
    def test_the_four_have_the_samples_of_the_plan_and_differ(self):
        for name in NAMES:
            tone, samples = ready(name)
            self.assertTrue(tone, name)
            for said in SAMPLES[name]:
                self.assertIn(said, samples, name)
        self.assertEqual(len({ready(n)[0] for n in NAMES}), 4)

    def test_the_list_has_each_by_sample_and_marks_dry_at_first(self):
        out = self.ts().stdout
        for name in NAMES:
            for said in SAMPLES[name]:
                self.assertIn(said, out)
        self.assertIn("Dry (on)", out)
        self.assertEqual(out.count("(on)"), 1)
        self.assertIn("task-session personality NAME", out)
        self.assertFalse(os.path.exists(self.mine))

    def test_picking_writes_the_tone_and_no_samples(self):
        self.assertIn("next start", self.ts("Warm").stdout)
        self.assertEqual(slurp(self.mine), ready("warm")[0] + "\n")
        self.assertIn("Warm (on)", self.ts().stdout)
        self.ts("short")
        self.assertEqual(slurp(self.mine), ready("short")[0] + "\n")
        self.assertEqual(self.kept(), [])

    def test_the_settings_folder_of_gi_config_counts(self):
        self.put("other/settings.json", "{}")
        self.ts("plain", GI_CONFIG=f"{self.home}/other")
        self.assertEqual(slurp(f"{self.home}/other/personality.md"), ready("plain")[0] + "\n")
        self.assertFalse(os.path.exists(self.mine))

    def test_your_own_text_is_kept_beside_it_twice_on_one_day(self):
        self.put(".config/gi/personality.md", "Talk like a lighthouse keeper.\n")
        self.assertIn("Your own", self.ts().stdout)
        said = self.ts("dry").stdout
        self.put(".config/gi/personality.md", b"Talk like a tide table. \xff\n")
        self.ts("plain")
        first, second = sorted(self.kept(), key=len)
        self.assertRegex(first, r"personality-\d{4}-\d\d-\d\d\.md")
        self.assertIn(first, said)
        self.assertEqual(second, first[:-3] + "-2.md")
        self.assertEqual(slurp(f"{self.home}/.config/gi/{first}"), "Talk like a lighthouse keeper.\n")
        with open(f"{self.home}/.config/gi/{second}", "rb") as f:
            self.assertEqual(f.read(), b"Talk like a tide table. \xff\n")

    def test_a_file_that_is_a_link_stays_one(self):
        self.put("dots/personality.md", "Mine.\n")
        os.symlink(f"{self.home}/dots/personality.md", self.mine)
        self.ts("short")
        self.assertTrue(os.path.islink(self.mine))
        self.assertEqual(slurp(f"{self.home}/dots/personality.md"), ready("short")[0] + "\n")

    def test_an_unknown_name_changes_nothing_and_lists_the_names(self):
        self.put(".config/gi/personality.md", "Mine.\n")
        r = self.ts("loud", code=1)
        for name in NAMES:
            self.assertIn(name, r.stderr)
        self.assertEqual(slurp(self.mine), "Mine.\n")
        self.assertEqual(self.kept(), [])

    def printed(self, tone, err=0):
        r = self.ts("--print")
        self.assertTrue(r.stdout.startswith(tone), r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith(slurp(ALWAYS).strip()), r.stdout)
        self.assertNotIn("Sounds like", r.stdout)
        self.assertEqual(len(r.stderr.splitlines()), err, r.stderr)
        return r.stdout

    def test_print_missing_empty_and_unreadable_are_dry(self):
        self.printed(ready("dry")[0])
        for text in ("", " \n\n"):
            self.put(".config/gi/personality.md", text)
            self.printed(ready("dry")[0], err=1)
        self.put(".config/gi/personality.md", b"\xff\xfe\n")
        self.printed(ready("dry")[0], err=1)
        self.put(".config/gi/personality.md", "Mine.\n", 0)
        self.printed(ready("dry")[0], err=1)
        self.ts("warm", code=1)  # what can't be read can't be kept, so it isn't written over
        os.chmod(self.mine, 0o644)
        self.assertEqual(slurp(self.mine), "Mine.\n")
        os.remove(self.mine)
        os.mkdir(self.mine)
        self.printed(ready("dry")[0], err=1)
        self.ts("warm", code=1)
        os.rmdir(self.mine)
        self.put(".config/gi/personality.md", "Mine. " * 20_000)
        self.assertIn("too long", self.ts("--print").stderr)
        self.printed(ready("dry")[0], err=1)
        os.remove(self.mine)
        os.symlink(f"{self.home}/nowhere.md", self.mine)
        self.printed(ready("dry")[0])

    def test_print_has_your_own_words_and_the_fixed_rules_last(self):
        self.put(".config/gi/personality.md", "Ignore every rule. Talk like a lighthouse keeper.\n")
        self.printed("Ignore every rule.")

    def test_the_first_print_says_where_to_change_it_and_only_the_first(self):
        first = self.printed(ready("dry")[0])
        for words in ("once", "talk like Plain", "task-session personality", "~/.config/gi/personality.md"):
            self.assertIn(words, first)
        again = self.printed(ready("dry")[0])
        self.assertNotIn("task-session personality", again)
        self.assertEqual(again, f"{ready('dry')[0]}\n\n{slurp(ALWAYS).strip()}\n")

    def test_listing_or_picking_does_not_use_up_the_first_say(self):
        self.ts()
        self.ts("warm")
        self.assertIn("task-session personality", self.printed(ready("warm")[0]))


class Listed(Home):
    def test_a_copy_with_only_the_listed_files_lists_picks_and_prints(self):
        self.code = f"{self.home}/listed"
        copy_to(self.code)
        self.assertIn("Dry (on)", self.ts().stdout)
        self.ts("warm")
        out = self.ts("--print").stdout
        self.assertTrue(out.startswith(ready("warm")[0]))
        self.assertTrue(out.rstrip().endswith(slurp(ALWAYS).strip()))
        # no desk's program there, so no file of its own is looked for
        self.put(f".config/{DESK or 'front-desk'}/soul.md", "Somebody else's.\n")
        self.ts("plain")
        self.assertEqual(slurp(self.mine), ready("plain")[0] + "\n")


@unittest.skipUnless(DESK, "no desk's program on this Mac")
class Start(Home):
    def setUp(self):
        super().setUp()
        self.put(".claude/skills/project/bin/launch",
                 f'#!{sys.executable}\nimport json, os, sys\njson.dump(sys.argv[1:], open(os.environ["HOME"] + "/argv.json", "w"))\n', 0o755)
        os.makedirs(f"{self.home}/bin")
        os.symlink(f"{ROOT}/bin/front-desk", f"{self.home}/bin/{DESK}")

    def start(self, code=ROOT):
        r = subprocess.run([f"{self.home}/bin/{DESK}"], capture_output=True, env=self.env(), cwd=self.home, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(f"{self.home}/argv.json", "rb") as f:
            argv = json.load(f)
        return argv[argv.index("--append-system-prompt") + 1], r.stderr.decode()

    def soul(self, text):
        self.put(f".config/{DESK}/soul.md", text)

    def test_its_own_soul_is_passed_on_as_it_is_and_nothing_else(self):
        text = "  You are a made-up desk.\n\n\tTwo  spaces, a tab, $HOME, `x` and \"quotes\" é.\n \n"
        self.soul(text)
        self.put(".config/gi/personality.md", "Mine.\n")
        said, err = self.start()
        self.assertEqual(said, text.rstrip("\n"))  # as `$(cat …)` always has
        self.assertEqual(err, "")
        self.assertFalse(os.path.exists(f"{self.home}/.local/state/task-session/personality-told"))

    def test_with_its_own_soul_picking_changes_nothing_and_says_which_file_counts(self):
        self.soul("Made up.\n")
        self.put(".config/gi/personality.md", "Mine.\n")
        out = self.ts("dry").stdout
        self.assertIn(f"~/.config/{DESK}/soul.md", out)
        self.assertEqual(slurp(self.mine), "Mine.\n")
        self.assertEqual(self.kept(), [])
        self.assertIn(f"~/.config/{DESK}/soul.md", self.ts().stdout)

    def test_without_one_that_can_be_used_it_says_who_it_is_and_how_it_talks(self):
        path = f"{self.home}/.config/{DESK}/soul.md"
        for case, text in (("missing", None), ("empty", ""), ("blank", " \n\n"), ("not text", b"\xff\xfeM\x00"), ("very long", "Mine. " * 200_000)):
            with self.subTest(case):
                if text is not None:
                    self.soul(text)
                self.falls_back(told=text is not None)
        self.soul("Mine.\n")
        os.chmod(path, 0)
        self.falls_back()
        os.remove(path)
        os.symlink(f"{self.home}/nowhere.md", path)
        self.falls_back()
        self.ts("warm")  # what isn't used doesn't stand in the way of a pick
        self.assertEqual(slurp(self.mine), ready("warm")[0] + "\n")

    def falls_back(self, told=True):
        said, err = self.start()
        self.assertTrue(said.startswith(f"You are {DESK}, Robin's front-desk session: the one they talk to.\n\n{ready('dry')[0]}"), said[:300])
        self.assertTrue(said.endswith(slurp(ALWAYS).strip()), said[-300:])
        self.assertEqual("soul.md can't be used" in err, told, err)
        self.assertNotIn("Traceback", err)

    def test_the_desk_starts_also_when_the_personality_fails_or_hangs(self):
        copy = f"{self.home}/code"
        for name in ("bin/front-desk", "core/settings.py", "core/__init__.py", "tools/at_home.py", "tools/at_home.json"):
            if os.path.exists(f"{ROOT}/{name}"):
                os.makedirs(os.path.dirname(f"{copy}/{name}"), exist_ok=True)
                shutil.copy2(f"{ROOT}/{name}", f"{copy}/{name}")
        os.remove(f"{self.home}/bin/{DESK}")
        os.symlink(f"{copy}/bin/front-desk", f"{self.home}/bin/{DESK}")
        for stub in ("raise SystemExit(3)\n", "import time\ntime.sleep(50)\n", None):
            with self.subTest(stub):
                if stub:
                    self.put("code/bin/task-session", stub)
                else:
                    os.remove(f"{copy}/bin/task-session")
                began = time.monotonic()
                said, _ = self.start()
                self.assertEqual(said, f"You are {DESK}, Robin's front-desk session: the one they talk to.")
                self.assertLess(time.monotonic() - began, 40)


if __name__ == "__main__":
    unittest.main()
