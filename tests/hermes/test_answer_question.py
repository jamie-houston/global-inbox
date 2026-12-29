"""A captured question is answered by an Anthropic model, whatever Hermes's default is: the run reads notes and tasks.

    python3 -m unittest test_answer_question      (from this folder)
"""
import importlib.util, sys, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True

import made_up_private  # noqa: E402,F401

sys.path[:0] = [str(HERE), str(HERE / "alerts")]  # what the script takes from the folders it has on Hermes

spec = importlib.util.spec_from_file_location("answer_question", HERE / "answer-question.py")
aq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aq)


class Model(unittest.TestCase):
    def test_the_run_names_an_anthropic_model(self):
        with mock.patch.object(aq.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="Yes.\n", stderr="")) as run:
            self.assertEqual(aq.ask("is the hall painted?"), "Yes.")
        argv = run.call_args[0][0]
        named = {flag: argv[argv.index(flag) + 1] for flag in ("-m", "--provider") if flag in argv}
        self.assertEqual(sorted(named), ["--provider", "-m"], "no model named: Hermes takes its own default")
        self.assertEqual(named["--provider"], "openrouter")
        self.assertTrue(named["-m"].startswith("anthropic/claude-"), named["-m"])


if __name__ == "__main__":
    unittest.main()
