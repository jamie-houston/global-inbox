"""An earlier story: `todoist-ops.py labels` only reads: every page of label names, and no write, no log line."""
import importlib.util, json, sys, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.dont_write_bytecode = True
import made_up_private  # noqa: E402,F401
spec = importlib.util.spec_from_file_location("todoist_ops", HERE / "todoist-ops.py")
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


class Labels(unittest.TestCase):
    def test_gives_the_names_of_every_page_and_asks_with_get_only(self):
        seen = []

        def http(url, token, body=None):
            seen.append((url, body))
            if "cursor=c2" in url:
                return {"results": [{"name": "waiting"}], "next_cursor": None}
            return {"results": [{"name": "m.10"}, {"name": "backlog"}], "next_cursor": "c2"}

        with mock.patch.object(ops.wn, "http", http), mock.patch.object(ops, "log", side_effect=AssertionError("wrote a log line")):
            a = ops.parse(["labels"])
            out = ops.op_labels(a, "tok", False)
        self.assertEqual(out, {"op": "labels", "labels": ["backlog", "m.10", "waiting"]})
        self.assertEqual(len(seen), 2)
        self.assertTrue(all(body is None and "/labels?" in url for url, body in seen))

    def test_needs_no_via(self):
        self.assertEqual(ops.parse(["labels"]).cmd, "labels")


if __name__ == "__main__":
    unittest.main()
