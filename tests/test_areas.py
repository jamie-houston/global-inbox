"""Areas of one's own: a note of `type: area` with its `repo:`, where a project's sessions start, the list of areas, and the commands
`project new` and `area new`. A made-up home."""
import json
import os
import subprocess
import sys
import unittest

from paths import ROOT
import test_project_repo as made

from core import areas, one_view, talks, views

ASK = """import json, runpy, sys
ts = runpy.run_path(sys.argv[1] + "/bin/task-session", run_name="ts")
print(json.dumps(ts[sys.argv[2]](*json.loads(sys.argv[3]))))"""


class Areas(made.Repo):
    def area(self, label, repo=None, name=None):
        self.write(f"notes/areas/{label}/{label}.md", f"---\ntype: area\n{f'repo: {repo}' if repo else ''}\n---\n# {name or label.title()}\n")

    def project(self, label, repo=None, folder=None, area="garden"):
        self.write(f"notes/{folder or f'areas/{label}'}/{label}.md",
                   f"---\ntype: project\narea: {area}\nstatus: active\ntodoist-label: {label}\n{f'repo: {repo}' if repo else ''}\n---\n")

    def ask(self, function, *args):
        return json.loads(self.python(ASK, function, json.dumps(args)))

    def command(self, *args, fails=False):
        return self.python(made.OPEN, *args, fails=fails)

    def test_the_four_places_a_session_can_start_in_order(self):
        self.project("pond", "green-things")
        self.code("green-things", "pond", "yard")
        self.area("garden", "yard")
        self.assertEqual(self.reads("pond")[1], f"{self.src}/green-things")
        self.project("pond")
        self.assertEqual(self.reads("pond")[1], f"{self.src}/pond")
        self.project("shed")
        self.assertEqual(self.reads("shed"), [[f"{self.notes}/areas/shed", f"{self.src}/yard"], f"{self.src}/yard"])
        self.assertIn(f"OPENS {self.src}/yard\n", self.command("begin", "shed"))
        self.command("topic", "new", "Roof: mend it", "--project", "shed")
        self.assertIn(f"OPENS {self.src}/yard\n", self.command("topic", "start", "roof"))
        self.assertEqual(self.of(f"{self.src}/yard"), "none")  # by hand in the area's folder: several can share it

    def test_repo_none_is_the_notes_folder_whatever_else_there_is(self):
        self.code("pond", "yard")
        self.area("garden", "yard")
        self.project("pond", "none")
        self.assertEqual(self.reads("pond"), [[f"{self.notes}/areas/pond", None], f"{self.notes}/areas/pond"])
        self.assertEqual([self.of(f"{self.src}/pond"), self.of(f"{self.notes}/areas/pond")], ["none", "pond"])

    def test_an_area_without_a_note_or_without_repo_changes_nothing(self):
        self.code("yard")
        self.project("shed")
        self.assertEqual(self.reads("shed"), [[f"{self.notes}/areas/shed", None], f"{self.notes}/areas/shed"])
        self.area("garden")
        self.assertEqual(self.reads("shed"), [[f"{self.notes}/areas/shed", None], f"{self.notes}/areas/shed"])

    def test_an_areas_folder_that_cannot_be_used_stops_a_start_and_is_named(self):
        self.project("shed")
        os.makedirs(f"{self.home}/elsewhere")
        for named in ("not-there", "~", "~/elsewhere"):
            with self.subTest(named=named):
                self.area("garden", named)
                self.assertIn("`repo:` in the area note areas/garden/garden.md names", self.command("begin", "shed", fails=True))

    def test_a_private_one_is_refused(self):
        self.write("notes/private/x.md", "")
        self.settings(private=True)
        self.code("green-things")
        os.symlink(self.notes, f"{self.src}/all-notes")
        self.project("shed")
        self.area("garden", "all-notes/private")
        self.assertIn("is private", self.command("begin", "shed", fails=True))

    def test_the_left_side_goes_by_the_areas_that_have_a_note(self):
        tasks = {n: {"id": n, "under": None, "area": a} for n, a in (("1", "work"), ("2", "garden"))}
        names = lambda: [x["name"] for x in self.ask("left_side", [], tasks, {"projects": [], "items": [], "snoozed": []})]
        self.assertEqual(names(), ["Work", "Garden"])
        self.area("garden", name="Back Garden")
        self.assertEqual(names(), ["Back Garden", "Work"])

    def test_a_session_on_a_project_is_told_its_areas_note(self):
        self.project("shed")
        self.assertEqual(self.command("decided", "shed", "--start").strip(), "")
        self.area("garden")
        self.assertIn(f"{self.notes}/areas/garden/garden.md", self.command("decided", "shed", "--start"))

    def test_a_new_area_and_a_new_project_in_it(self):
        self.code("yard")
        self.command("area", "new", "Back Garden", "--repo", "yard")
        with open(f"{self.notes}/areas/back-garden/back-garden.md") as f:
            self.assertEqual(f.read(), "---\ntype: area\nrepo: yard\n---\n# Back Garden\n")
        self.command("project", "new", "Shed: a roof that holds", "--area", "back-garden")
        with open(f"{self.notes}/areas/back-garden/shed/shed.md") as f:
            self.assertEqual(f.read(), "---\ntype: project\narea: back-garden\nstatus: active\ntodoist-label: shed\n---\na roof that holds\n")
        self.assertEqual(self.reads("shed", "areas/back-garden/shed")[1], f"{self.src}/yard")

    def test_what_the_two_commands_refuse(self):
        self.command("area", "new", "Garden")
        self.command("project", "new", "shed: a roof", "--area", "garden")
        for args, says in ((("project", "new", "shed: again", "--area", "garden"), "already"),
                           (("project", "new", "pond: dig", "--area", "nowhere"), "no area"),
                           (("project", "new", "pond", "--area", "garden"), "NAME: goal"),
                           (("project", "new", "../x: y", "--area", "garden"), "letters"),
                           (("area", "new", "Garden"), "already"),
                           (("area", "new", "Yard", "--repo", "not-there"), "isn't a folder")):
            with self.subTest(args=args):
                self.assertIn(says, self.command(*args, fails=True))


class Lists(unittest.TestCase):
    NOTED = {"garden": {"name": "Back Garden"}, "attic": {"name": "Attic"}}

    def test_without_a_note_there_is_no_list_of_ones_own(self):
        self.assertIsNone(areas.known({}, ["work", "cellar"]))

    def test_noted_and_used_ones_by_name(self):
        self.assertEqual(list(areas.known(self.NOTED, ["work", "", "garden", "inbox"]).items()),
                         [("attic", "Attic"), ("garden", "Back Garden"), ("work", "Work")])

    def test_what_has_no_project_goes_by_that_list(self):
        tasks = [{"id": "1", "under": None, "area": "work"}, {"id": "2", "under": None, "area": "garden"}]
        got = one_view.lines([], tasks, [], areas=areas.known(self.NOTED, ["work"]))
        self.assertEqual([x["name"] for x in got], ["Back Garden", "Work"])
        self.assertEqual([x["name"] for x in one_view.lines([], tasks, [])], ["Work", "Garden"])

    def test_a_view_takes_an_area_of_ones_own(self):
        view = {**views.PLAIN, **views.MORE, "name": "x"}
        self.assertEqual(views.changed(view, ["area=garden"], ("garden",))["area"], "garden")
        with self.assertRaisesRegex(ValueError, "garden"):
            views.changed(view, ["area=pond"], ("garden",))
        old = views.changed(view, ["area=garden"], ("garden",))
        self.assertEqual(views.changed(old, ["status=needs"])["area"], "garden")  # gone, and still changed in another field

    def test_an_area_and_a_project_with_one_name(self):
        notes = [{"label": "garden", "name": "garden", "area": "garden"}, {"label": "work", "name": "work", "area": "work"}]
        self.assertEqual(talks.named("look at garden", notes), "garden")
        self.assertIsNone(talks.named("this is work", notes))


for name in [n for n in vars(made.Repo) if n.startswith("test_")]:
    setattr(Areas, name, None)  # they run in their own file
del made.Repo  # else this file finds it and runs it again


if __name__ == "__main__":
    unittest.main()
