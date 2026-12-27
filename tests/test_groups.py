"""One agent for easy things and for steps, a group for parts that don't need each other. Code decides it, not the mood of a small model."""
import json
from pathlib import Path
from unittest import mock

from core import crew, groups, orders, paths, registry, tools
from tests.test_route import RouteWorld

LONG = [(f"Documents/Long/{n}.txt", 11_000) for n in range(8)]


class GroupsTest(RouteWorld):
    def setUp(self):
        super().setUp()
        self.add("Paint Tool"), self.add("Bird House"), self.add("Red Boat")

    def test_every_agent_is_in_one_group(self):
        members = [m for g in groups.GROUPS for m in g["members"]]
        self.assertEqual(sorted(members), sorted(set(orders.WHO) - {"corvus"}))

    def test_when_several_read(self):
        wide, single = "Compare the offers. Which one is cheapest?", "Which offer is from Oak?"
        self.assertEqual(len(groups.for_helpers(wide, LONG)), 8)
        self.assertEqual(groups.for_helpers(single, LONG), [])
        self.assertEqual(groups.for_helpers(wide, LONG[:2]), [])                                 # few
        self.assertEqual(groups.for_helpers(wide, [(n, 700) for n, _ in LONG]), [])              # short
        self.assertEqual(groups.for_helpers(wide, [(f"{n}.jpg", 9_000_000) for n in range(9)]), [])  # nothing to read
        self.assertEqual(groups.for_helpers("Compare 1 and 2", LONG), [])                                 # those two, and not the whole folder
        for text in ("Go through every offer and list the guarantee", "what do the eight reports say about cost", "summarize all my chapters"):
            self.assertTrue(groups.for_helpers(text, LONG), text)

    def test_parts_in_different_projects(self):
        ids = {p["name"]: p["id"] for p in registry.projects(registry.load())}
        split = lambda t: groups.divide(t, self.corvus._named)
        self.assertEqual(split("Fix the door in Bird House, and at the same time check the code in Paint Tool"),
                         [("builder", ids["Bird House"], "Fix the door in Bird House"), ("checker", ids["Paint Tool"], "check the code in Paint Tool")])
        self.assertEqual(len(split("Fix the door in Bird House and write the readme for Paint Tool and clean up Red Boat")), 3)
        self.assertEqual(split("Fix the door and the roof in Bird House and write the readme for Paint Tool")[0][2], "Fix the door and the roof in Bird House")
        for one in ("Fix the door in Bird House", "Fix the door in Bird House and then use it in Paint Tool", "Fix the door in Bird House and Paint Tool",
                    "Fix the door in Bird House and write the readme for Paint Tool and test Bird House"):
            self.assertEqual(split(one), [], one)

    def test_work_in_other_words(self):
        """From 24 requests written by somebody who hadn't seen the rules."""
        split = lambda t: groups.divide(t, self.corvus._named)
        for t in ("Bird House needs a high score list and Paint Tool needs a fill bucket, get both of those going",
                  "can you clean up the code in Paint Tool and meanwhile someone else writes a guide for Bird House"):
            self.assertEqual(len(split(t)), 2, t)
        for t in ("Paint Tool needs a fill bucket", "in Paint Tool make the eraser bigger", "Bird House should have a shop"):
            self.assertTrue(groups.in_code(t), t)
        for t in ("add a note about Bird House", "make a reminder for Paint Tool on friday", "which one sounds more fun, Bird House or Paint Tool", "add a task to Red Boat", "change the deadline of Bird House"):
            self.assertFalse(groups.in_code(t), t)

    def test_one_yes_for_both_parts(self):
        r = self.corvus.hear("Fix the door in Bird House, and at the same time write the readme for Paint Tool")
        self.assertIn("Shall 2 agents share this", r.text)
        made = json.loads(self.db.execute("SELECT action FROM asks WHERE id=?", (r.ask,)).fetchone()[0])
        self.assertEqual(made["target"], "team")
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)  # nothing starts before the yes

    def test_long_files_are_shared_out(self):
        docs = Path(self.dir.name).resolve() / "me/Documents"
        docs.mkdir(parents=True)
        for n in range(5):
            (docs / f"offer {n}.txt").write_text("word " * 2500, encoding="utf-8")
        with mock.patch.object(paths, "personal", lambda: {"Documents": docs}):
            box = tools.Toolbox(self.corvus, "Go through every offer and list the price", True, 1, "ollama:x")
            self.assertIn("Use helpers", box.use("find_files", {"name": "offer"}))
            self.assertIn("Use helpers", box.use("read_file", {"path": "Documents/offer 1.txt"}))
            with mock.patch.object(crew, "run", return_value=[{"part": "a", "answer": "5", "good": True, "private": True}]):
                box.use("helpers", {"parts": ["Read Documents/offer 1.txt", "Read Documents/offer 2.txt"]})
            self.assertIn("<file>", box.use("read_file", {"path": "Documents/offer 1.txt"}))  # afterwards one can be looked at again
            box = tools.Toolbox(self.corvus, "Go through every text in documents and list the price", True, 1, "ollama:x")
            self.assertIn("Use helpers", box.use("read_file", {"path": "Documents/offer 1.txt"}))  # also when it didn't look at the folder first
            for text, by in (("What does offer 1 say?", "ollama:x"), ("Go through every offer", "claude:sonnet")):  # Claude has room, and no local helpers
                box = tools.Toolbox(self.corvus, text, True, 1, by)
                self.assertNotIn("helpers", box.use("find_files", {"name": "offer"}))
                self.assertIn("<file>", box.use("read_file", {"path": "Documents/offer 1.txt"}))
