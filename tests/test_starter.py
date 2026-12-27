"""A vault made from nothing works at once, and nothing that is there already is changed."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import db, index, memory, paths, registry, starter, topics
from tests.test_route import RouteWorld


class FirstTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        (self.root / "Me/Documents").mkdir(parents=True)
        env = {k: v for k, v in os.environ.items() if k != "CORVIGILIUM_MAIN"}
        p = mock.patch.dict(os.environ, {**env, "CORVIGILIUM_DATA": str(self.root / "data"), "CORVIGILIUM_PERSONAL": str(self.root / "Me")}, clear=True)
        p.start()
        self.addCleanup(p.stop)
        # the app's own folder may lie in a main folder already, so the look upwards starts somewhere empty
        p = mock.patch.object(paths, "__file__", str(self.root / "app/core/paths.py"))
        p.start()
        self.addCleanup(p.stop)

    def test_the_first_start(self):
        made = starter.when_missing()
        self.assertEqual(made, self.root / "Me/Documents/Corvigilium/VAULTS/My notes")
        self.assertIsNone(starter.when_missing())
        data = registry.load()
        registry.check(data)
        self.assertEqual([p["name"] for p in registry.projects(data)], ["Corvus"])
        self.assertTrue(registry.symbols(data))
        self.assertEqual(topics.folder(), made / "Private")
        base = db.connect()
        self.addCleanup(base.close)
        index.sync(base, registry.vault_dirs(data))
        self.assertTrue(index.for_question(base, "how is this vault sorted?"))
        memory.add(base, ["Likes tea"])
        self.assertTrue(memory.file().is_file())

    def test_a_list_from_before_is_used(self):
        top = self.root / "Me/Documents/Corvigilium/VAULTS"
        top.mkdir(parents=True)
        (top / "vaults.json").write_text('{"vaults": [], "hub": "X"}', encoding="utf-8")
        self.assertIsNone(starter.when_missing())
        self.assertEqual((top / "vaults.json").read_text(encoding="utf-8"), '{"vaults": [], "hub": "X"}')
        self.assertEqual(paths.main_dir(), top.parent)


class MoreTest(RouteWorld):
    def test_another_one_on_request(self):
        r = self.corvus.hear("Can you make me an Obsidian vault called garden?")
        self.assertIn("The vault Garden is made", r.text)
        folder = registry.vault_dirs(registry.load())["Garden"]
        self.assertTrue((folder / "How this vault works.md").is_file())
        self.assertEqual(json.loads((folder / ".obsidian/app.json").read_text(encoding="utf-8"))["newFileFolderPath"], "Inbox")
        self.assertIn("already", self.corvus.hear("make a vault called Garden").text)
        self.assertIn("What shall the vault be called", self.corvus.hear("make your own Obsidian vault").text)

    def test_a_project(self):
        self.assertIn("Which subject", self.corvus.hear("add a project called Bird house").text)
        subject = next(b["name"] for b in registry.load()["buildings"] if b["id"] != "corvus")
        r = self.corvus.hear(f"Add a project called Bird house in {subject}")
        self.assertIn("The project Bird house is added", r.text)
        p = next(p for p in registry.projects(registry.load()) if p["name"] == "Bird house")
        self.assertIn("## Next steps", (registry.vault_dirs(registry.load())[p["vault"]] / p["status_note"]).read_text(encoding="utf-8"))
        self.assertIn("already", self.corvus.hear(f"add a project called bird house in {subject}").text)
        for other in ("add project notes to the list", "make a project plan for the garden"):
            self.assertIsNone(self.corvus._new_project(other), other)

    def test_what_is_there_stays(self):
        old = registry.file().parent / "Boat/mine.md"
        old.parent.mkdir()
        old.write_text("mine", encoding="utf-8")
        self.assertIn("already, with something in it", self.corvus.hear("make a vault called Boat").text)
        self.assertEqual([p.name for p in old.parent.iterdir()], ["mine.md"])
        for bad in ("con", "a" * 60):
            with self.assertRaises(ValueError):
                starter.add(bad)


if __name__ == "__main__":
    unittest.main()
