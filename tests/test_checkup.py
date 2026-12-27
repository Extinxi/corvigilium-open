import subprocess
import unittest
from datetime import date
from unittest import mock

from core import calendar, checkup, jobs, registry
from sources import github, posts, notes, projects
from tests.test_registry_index import World

DAY = date(2027, 1, 11)


class CheckupTest(World):
    def setUp(self):
        super().setUp()

        def change(d):
            d["vaults"].append({"name": "Morning Minute", "folder": "Morning"})
        (self.main / "VAULTS/Morning/Published/Posts").mkdir(parents=True)
        registry.edit(change)

    def post(self, name, day, views=""):
        self.note("Morning", f"Published/Posts/{name}.md", f"---\ntype: post\npost_date: {day}\nviews_7d: {views}\n---\n")

    def test_every_source_is_named_when_it_fails(self):
        with mock.patch.object(github, "get", side_effect=RuntimeError("GitHub didn't answer")):
            self.add("A", github="x/y")
            r = checkup.run(self.db, DAY)
        self.assertEqual(r["not_checked"], [{"source": "GitHub", "why": "GitHub didn't answer"}])
        self.assertEqual(len(checkup.read(self.db, date(2027, 1, 12))["not_checked"]), len(checkup.SOURCES))
        with mock.patch.object(github, "get", side_effect=RuntimeError("x")):
            (self.main / "VAULTS/Morning/Published/Posts").rmdir()
            self.assertEqual(len(checkup.run(self.db, DAY)["not_checked"]), 2)

    def test_today_in_order_and_as_text(self):
        calendar.add(self.db, "Dentist", "2027-01-11T10:00")
        calendar.add(self.db, "Far away", "2027-03-11T10:00")
        for n, d in enumerate(["2027-01-11"] * 3 + ["2027-01-12"] * 3 + ["2027-01-13"]):
            self.post(f"P{n}", d, 100 + n)
        self.note("Hub", "S.md", "---\ntype: project\n---\n## Next\n- **Do** the [[Long name|thing]]\n- other\n")
        self.add("A", status_note="S.md")
        job = jobs.add(self.db, "p-0001", "builder", "ollama:x", "Tidy", "tidy", approved_by="owner", max_steps=1, max_minutes=1)
        jobs.start_next(self.db, {})
        jobs.finish(self.db, job, "ok", proof="a.txt is there")
        self.db.execute("UPDATE jobs SET ended='2027-01-11T01:00'")
        text = checkup.as_text(checkup.run(self.db, DAY))
        self.assertEqual(text, "Nothing waits for you. Today 10:00, Dentist; A, next: Do the thing; 3 Shorts planned for today; "
                               "Full days of Shorts are ready until 12 January; Most seen in its first week: P6, 106 views. Jobs: Tidy (done).")

    def test_backup(self):
        def git(*c):
            subprocess.run(["git", "-C", str(folder), "-c", "user.name=x", "-c", "user.email=x", *c], check=True, capture_output=True)
        folder = self.main / "PROJECTS/Game"
        folder.mkdir()
        self.add("Game", code="PROJECTS/Game")
        self.assertEqual(projects.backup(None, DAY), [])
        git("init")
        (folder / "a").write_text("x")
        self.assertEqual([f.text for f in projects.backup(None, DAY)], ["Game has no backup outside this PC (0 saved versions, 1 changed file)"])
        git("add", "."), git("commit", "-m", "x")
        self.assertIn("(1 saved version, 0 changed files)", projects.backup(None, DAY)[0].text)
        git("remote", "add", "origin", "nowhere")
        (folder / "b").write_text("x")
        self.assertEqual([f.text for f in projects.backup(None, DAY)],
                         ["Game has 1 changed file not saved in Git", "Game has 1 saved change not sent to GitHub"])

    def test_github(self):
        self.add("A", github="someone/a")

        def get(address):
            if "issues" in address:
                return [{"title": "Broken", "html_url": "u", "user": {"login": "stranger"}, "created_at": "2027-01-10T1"}]
            if "runs" in address:
                return {"workflow_runs": [{"conclusion": "failure", "html_url": "u"}]}
            if "commits" in address:
                return [1, 2]
            return {"default_branch": "main", "private": True, "stargazers_count": 0}
        with mock.patch.object(github, "get", get):
            facts = github.collect(None, DAY)
        self.assertEqual([(f.text, f.waits) for f in facts], [("A, open report: Broken", True),
                         ("A: the last automatic run on GitHub failed", True), ("A: 2 changes since yesterday", False)])

    def test_empty_stock_is_shown(self):
        self.post("P", "2027-01-11")
        self.assertTrue(posts.collect(None, DAY)[1].waits)

    def test_broken_note_settings(self):
        self.assertEqual(notes.head("---\na: [\n---\n"), {})


if __name__ == "__main__":
    unittest.main()
