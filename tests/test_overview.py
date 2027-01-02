"""What Overview's Projects draws: the real `task-session` on a made-up vault gives how each session can be
gone to, in the order the phone has. Made-up words only."""
import json
import os
import unittest

from paths import ROOT  # noqa: F401
import test_steps
from test_topics import A, B

ts = test_steps.ts
C, D = "33333333-3333-3333-3333-333333333333", "44444444-4444-4444-4444-444444444444"


class Doors(test_steps.Base):
    def sessions(self):
        return {e["id"]: e for t in next(p for p in ts.overview()["projects"] if p["topics"])["topics"] for e in t["sessions"]}

    def saved_in(self, sid, folder):
        os.makedirs(folder, exist_ok=True)
        with open(f"{ts.app.PROJECTS}/p/{sid}.jsonl", "a") as f:
            f.write(json.dumps({"type": "user", "cwd": folder, "timestamp": "2000-01-01T00:00:00Z", "message": {"content": "go"}}) + "\n")

    def test_a_button_only_where_there_is_something_to_go_to_and_words_where_there_isnt(self):
        for pid, sid in enumerate((A, B, C, D), 1):
            self.saved_in(sid, f"{self.root}/work{pid}")
            self.begins(sid, pid=pid)
        for pid in (2, 3, 4):
            self.ends(pid)
        os.rmdir(f"{self.root}/work3")
        os.remove(f"{ts.app.PROJECTS}/p/{D}.jsonl")
        ts.look()
        by = self.sessions()
        self.assertEqual({k: (e.get("button"), e.get("args"), e.get("note")) for k, e in by.items()}, {
            A: ("Go to session", ["resume", A], None), B: ("Reopen session", ["resume", B], None),
            C: (None, None, "its folder is gone"), D: (None, None, "no longer saved")})

    def test_one_that_runs_outside_herdr_says_so(self):
        self.begins(A)
        self.status.clear()  # Herdr has no tab of it
        self.assertEqual(self.sessions()[A]["note"], "open outside Herdr")

    def test_a_tasks_own_session_is_gone_to_with_continue(self):
        self.begins(A)
        cache = ts.load_cache()
        cache["tasks"] = {"at": 0, "columns": {"todo": [{"id": "t5", "title": "x", "topics": [], "description": f"Continue: mac {A} /tmp"}], "done": []}}
        ts.save_cache(cache)
        self.assertEqual(ts.cmd_views.doors()(A)["args"], ["continue", "t5"])

    def test_a_closed_task_takes_its_session_from_nobody(self):
        self.begins(A)
        task = lambda tid: {"id": tid, "title": "x", "topics": [], "description": f"Continue: mac {A} /tmp"}
        columns = {"todo": [], "done": [task("t9")]}
        cache = ts.load_cache()
        cache["tasks"] = {"at": 0, "columns": columns}
        ts.save_cache(cache)
        self.assertEqual(ts.cmd_views.doors()(A)["args"], ["resume", A])  # `continue` knows only open tasks
        columns["todo"].append(task("t5"))
        ts.save_cache(cache)
        self.assertEqual(ts.cmd_views.doors()(A)["args"], ["continue", "t5"])

    def test_20_the_screen_has_the_macs_command_and_the_order_it_has(self):
        self.files()
        ts.topic_join("zeta", "x", "proj")
        ts.topic_join("alpha", "x", "other")
        seen, shown = ts.overview(), ts.glance()
        order = lambda data: [(p["project"], [t["name"] for t in p["topics"]]) for p in data["projects"]]
        self.assertEqual(order(seen), order(shown))
        self.assertEqual(seen["stands"], ts.record_topics.STANDS)
        card = next(t for p in seen["projects"] for t in p["topics"] if t["name"] == "search")["cards"][0]
        self.assertIn(card["id"], {i["id"] for i in ts.cards(old_ok=True)["items"]})  # the screen draws it with that id

    def test_65_one_reading_gives_the_cards_too_and_never_from_an_old_list(self):
        self.files()
        ts.ask("proj", "Galah or not?", slug="galah-card")
        board = {"columns": {"todo": [{"id": "t5", "title": "Errand", "topics": [], "description": "", "due": "2000-01-01", "area": "home"}], "done": []}}
        ts.hermes = lambda *a, **k: json.dumps(board)
        seen = ts.overview()
        self.assertEqual(seen["cards"], ts.cards())
        self.assertIsNone(seen["cards_error"])
        needs = [i["id"] for i in seen["cards"]["items"] if i["needs"]]
        self.assertEqual(sorted(i for l in seen["lines"] for i in l["ids"]), sorted(needs))

        def away(*a, **k):
            raise ts.Stop("Hermes didn't answer")
        ts.hermes = away
        seen = ts.overview()
        self.assertEqual((seen["cards"], seen["cards_error"]), (None, "Todoist can't be reached"))
        self.assertTrue(seen["tasks_as_of"])  # the projects still show, on the last list

    def test_a_session_that_may_not_read_private_words_gets_none_of_a_private_topics(self):
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("zanzibar", "Quokka matters", "proj")
        ts.topic_log("made", "zanzibar", todo="t5")
        ts.ask("proj", "Galah or not?", slug="galah-card")  # on the project, on no topic
        os.environ.pop("GI_PRIVATE")
        board = {"columns": {"todo": [{"id": "t5", "title": "Wombat errand", "topics": [], "description": "", "due": None}], "done": []}}
        ts.hermes = lambda *a, **k: json.dumps(board)
        self.assertIn("Wombat errand", json.dumps(ts.overview()))  # Jordy sees it
        ts.HIDE = True
        out = json.dumps(ts.overview()).lower()
        for word in ("zanzibar", "quokka", "wombat", "galah"):
            self.assertNotIn(word, out)


if __name__ == "__main__":
    unittest.main()
