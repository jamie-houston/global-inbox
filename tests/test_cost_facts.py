"""cost-facts: a week of Claude sessions, priced and sorted by kind."""
import importlib.machinery
import json
import os
import subprocess
import sys
import tempfile
import unittest

from paths import ROOT, SETTINGS

SCRIPT = f"{ROOT}/bin/cost-facts"
LANE = "11111111-1111-1111-1111-111111111111"
HAND = "22222222-2222-2222-2222-222222222222"

def call(rid, ts, model="claude-sonnet-5-5", read=0, w5m=0, out=0, inp=0):
    return {"type": "assistant", "requestId": rid, "timestamp": ts,
            "message": {"model": model, "usage": {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": read,
                                                  "cache_creation": {"ephemeral_5m_input_tokens": w5m, "ephemeral_1h_input_tokens": 0}}}}

def attach(kind, **body):
    return {"type": "attachment", "attachment": dict(type=kind, **body)}

class CostFacts(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.realpath(d.name)
        self.settings()
        self.projects = f"{self.dir}/projects/-some-folder"
        os.makedirs(self.projects)
        self.out = f"{self.dir}/out"
        self.state = f"{self.dir}/state"
        os.makedirs(self.state)
        with open(f"{self.state}/sessions.json", "w") as f:
            json.dump({LANE: {"project": "global-inbox", "role": "impl", "from": "launch", "started": "2026-12-15T10:00"}}, f)

    def settings(self, **more):
        os.makedirs(f"{self.dir}/.config/gi", exist_ok=True)
        with open(f"{self.dir}/.config/gi/settings.json", "w") as f:
            json.dump(dict(SETTINGS, **more), f)

    def transcript(self, sid, rows):
        with open(f"{self.projects}/{sid}.jsonl", "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))

    def run_it(self, end="2026-12-20", *extra):
        env = dict(os.environ, TASK_SESSION_STATE=self.state, TZ="UTC", HOME=self.dir)
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--end", end, "--projects-dir", f"{self.dir}/projects", "--out", self.out, *extra],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def trend(self):
        with open(f"{self.out}/trend.jsonl") as f:
            return [json.loads(line) for line in f]

    def week(self, memory_chars=1000):
        self.transcript(LANE, [
            attach("account_memory_recall", content="m" * memory_chars),
            attach("skill_listing", content="s" * 3500),
            attach("deferred_tools_delta", addedNames=["mcp__home-assistant__a", "Cron"]),
            call("r1", "2026-12-15T10:00:00Z", read=0, w5m=40_000, out=100),
            call("r2", "2026-12-15T10:01:00Z", read=40_000, w5m=1_000, out=200),
            call("r3", "2026-12-15T10:30:00Z", read=0, w5m=41_000, out=100),  # idle 29 min: the prefix is written again
        ])
        self.transcript(HAND, [call("h1", "2026-12-16T09:00:00Z", model="claude-opus-5-5", read=30_000, w5m=2_000, out=1000)])

    def test_kinds_come_from_the_record_and_no_record_is_hand(self):
        self.week()
        self.run_it()
        kinds = self.trend()[0]["by_kind"]
        self.assertEqual(kinds["impl"]["sessions"], 1)
        self.assertEqual(kinds["hand"]["sessions"], 1)
        self.assertEqual(self.trend()[0]["hand_of_launched"], 0)

    def test_first_call_prefix_and_priced_by_family(self):
        self.week()
        self.run_it()
        row = self.trend()[0]
        self.assertEqual(row["by_kind"]["impl"]["first_median"], 40_000)
        # the published prices of 2026-12-23: Sonnet 5.5 $2 in, $10 out, Opus 5.5 $4/$20, a cache read a twentieth of the input price
        sonnet = (40_000 * 1.25 + 41_000 * 1.25 + 1_000 * 1.25 + 40_000 * 0.05) * 2 / 1e6 + 400 * 10 / 1e6
        opus = (30_000 * 0.05 + 2_000 * 1.25) * 4 / 1e6 + 1000 * 20 / 1e6
        self.assertAlmostEqual(row["by_model"]["claude-sonnet-5-5"], sonnet, places=2)
        self.assertAlmostEqual(row["by_model"]["claude-opus-5-5"], opus, places=2)
        self.assertEqual(row["by_project"].keys(), {"global-inbox", "none"})

    def test_haiku_is_dearer_over_100000_tokens_in_a_request(self):
        an = importlib.machinery.SourceFileLoader("analyze", f"{ROOT}/skills/token-audit/scripts/analyze.py").load_module()
        self.assertEqual([an.price_for("claude-haiku-5-5", n) for n in (100_000, 100_001)], [(0.10, 0.50), (0.50, 2.50)])
        self.assertEqual((an.read_for("claude-fable-5-2"), an.read_for("claude-opus-5"), an.price_for("claude-opus-5")), (0.025, 0.10, (5.0, 25.0)))

    def test_prefix_parts_and_cache_rewrite_after_idle(self):
        self.week()
        self.run_it()
        row = self.trend()[0]
        parts = row["by_kind"]["impl"]["parts"]
        self.assertEqual(parts["memory"], 286)
        self.assertEqual(parts["skill list"], 1000)
        self.assertIn("tools: home-assistant", parts)
        self.assertIn("tools: built-in", parts)
        self.assertEqual((row["rewrites"], row["rewrite_tokens"]), (1, 41_000))

    def test_a_week_named_unusual_is_tagged_and_a_later_one_is_not(self):
        self.settings(unusual_weeks="2026-12-14..2026-12-27")
        self.week()
        self.assertTrue(self.run_it().endswith("(unusual week)\n"))
        self.transcript(HAND, [call("h1", "2027-02-01T09:00:00Z", read=1, w5m=1, out=1)])
        os.remove(f"{self.projects}/{LANE}.jsonl")
        self.run_it("2027-02-02")
        self.assertEqual([r["sprint"] for r in self.trend()], [True, False])
        with open(f"{self.out}/2026-12-20.md") as f:
            self.assertIn("unusual week", f.read().splitlines()[0])

    def test_a_rerun_replaces_the_week_and_a_part_that_grew_is_flagged(self):
        self.week()
        self.run_it("2026-12-20", "--days", "7")
        self.run_it("2026-12-20", "--days", "7")
        self.assertEqual(len(self.trend()), 1)
        # next week the memory list is 3x as big, and there is a new part
        self.transcript(LANE, [
            attach("account_memory_recall", content="m" * 3000),
            attach("mcp_instructions_delta", addedBlocks=["x" * 700]),
            call("r9", "2026-12-23T10:00:00Z", w5m=40_000),
        ])
        os.remove(f"{self.projects}/{HAND}.jsonl")
        self.run_it("2026-12-27")
        with open(f"{self.out}/2026-12-27.md") as f:
            text = f.read()
        self.assertIn("impl: memory 286 -> 857 tok", text)
        self.assertIn("impl: new part MCP instructions", text)

    def test_no_write_prints_and_writes_nothing(self):
        self.week()
        text = self.run_it("2026-12-20", "--no-write")
        self.assertIn("# Cost facts", text)
        self.assertFalse(os.path.exists(self.out))

    def test_sessions_outside_the_week_are_left_out(self):
        self.week()
        self.run_it("2026-12-10")
        self.assertEqual(self.trend()[0]["sessions"], 0)

    def test_a_blocked_vault_is_written_on_hermes_with_its_earlier_weeks_kept(self):
        self.week()
        out = f"{self.dir}/Documents/mynotes/_hermes/logs/cost"  # the default folder, as launchd sees it: there, but refused
        os.makedirs(out)
        os.chmod(out, 0)
        self.addCleanup(os.chmod, out, 0o755)
        far = f"{self.dir}/far/vault/_hermes/logs/cost"
        os.makedirs(far)
        with open(f"{far}/trend.jsonl", "w") as f:
            f.write(json.dumps({"week_end": "2026-12-13", "by_kind": {}}) + "\n")
        os.mkdir(f"{self.dir}/bin")
        def ssh(body):
            with open(f"{self.dir}/bin/ssh", "w") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(f.name, 0o755)
        def run():
            return subprocess.run([sys.executable, "-I", SCRIPT, "--end", "2026-12-20", "--projects-dir", f"{self.dir}/projects"], capture_output=True, text=True,
                                  env=dict(os.environ, TASK_SESSION_STATE=self.state, TZ="UTC", HOME=self.dir, PATH=f"{self.dir}/bin:{os.environ['PATH']}"))
        ssh("exit 1")
        r = run()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Hermes didn't answer", r.stderr)
        ssh(f'cd {self.dir}/far && exec sh -c "$2"')
        r = run()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("written on Hermes", r.stdout)
        with open(f"{far}/trend.jsonl") as f:
            self.assertEqual([json.loads(line)["week_end"] for line in f], ["2026-12-13", "2026-12-20"])
        self.assertEqual(sorted(os.listdir(far)), ["2026-12-20.md", "trend.jsonl"])

if __name__ == "__main__":
    unittest.main()
