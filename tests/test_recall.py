"""One search over notes, talk, facts and documents, and what is marked private."""
import os
import re
import shutil
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import numpy as np

from core import documents, hands, meaning, memory, paths, private, recall, said, tools
from tests.test_route import FakeSession, RouteWorld


class RecallTest(RouteWorld):
    def setUp(self):
        super().setUp()
        self.own = Path(self.dir.name).resolve() / "me"
        self.docs = self.own / "Documents"
        self.docs.mkdir(parents=True)
        own = mock.patch.object(paths, "personal", lambda: {"Documents": self.docs})
        own.start()
        self.addCleanup(own.stop)

    def file(self, name, text):
        f = self.docs / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        return f

    def test_only_chosen_folders_are_read(self):
        f = self.file("trip.txt", "The ferry to Bastoy leaves at noon")
        self.file("id_rsa", "ferry key")
        documents.sync(self.db)
        self.assertEqual(recall.find(self.db, "when does the ferry leave"), [])
        self.assertIn("also search", self.say("search my Documents too").text)
        documents.sync(self.db)
        self.assertEqual([h["ref"] for h in recall.find(self.db, "when does the ferry leave")], [str(f)])
        f.write_text("The ferry is cancelled, take the bus. My password is hunter2", encoding="utf-8")
        os.utime(f, (1, 1))
        documents.sync(self.db)
        self.assertIn("bus", documents.text(self.db, str(f)))
        self.assertNotIn("hunter2", documents.text(self.db, str(f)))
        self.say("stop searching my Documents")
        self.assertEqual(recall.find(self.db, "ferry"), [])

    def test_text_in_a_picture(self):
        try:
            from winrt.windows.media import ocr  # noqa: F401
        except ImportError:
            self.skipTest("Windows' text recognition isn't here")
        shutil.copy(Path(__file__).with_name("letter.png"), self.docs / "IMG_1.png")
        documents.choose(self.db, self.docs)
        documents.sync(self.db, 10)
        self.assertEqual([h["title"] for h in recall.find(self.db, "how many kroner for the choir")], ["IMG_1.png"])

    def test_meaning_is_read_in_the_background_and_forgotten(self):
        def vectors(texts, model, timeout, *more, **how):  # dog and puppy point the same way
            return np.array([[1.0, 0.1] if re.search("dog|puppy|hund", t) else [0.1, 1.0] for t in texts], dtype=np.float32)
        self.note("School", "Pets.md", "Our dog sleeps a lot")
        self.note("School", "Cars.md", "The car is red")
        self.sync()
        with mock.patch.object(recall, "meaning", meaning), mock.patch.object(meaning, "_vectors", vectors):
            self.assertEqual(recall.find(self.db, "hvor er hunden"), [])
            self.assertFalse(recall.read_on(self.db, 10))
            self.assertEqual(recall.find(self.db, "hvor er hunden")[0]["ref"], "School/Pets.md")
            self.say("remember that my puppy is called Zorblax")
            recall.read_on(self.db, 10)
            self.assertIn("Zorblax", str(meaning.search("puppy", 9)))
            self.say("forget that my puppy is called Zorblax")
            self.say("yes")
            self.assertNotIn("Zorblax", str(meaning.search("puppy", 9)))
            (self.main / "VAULTS/School/Pets.md").unlink()
            self.sync()
            recall.read_on(self.db, 10)
            self.assertNotIn("sleeps", str(meaning.search("puppy", 9)))

    def test_a_question_without_my_still_finds_the_notes(self):
        def vectors(texts, model, timeout, *more, **how):
            return np.array([[1.0, 0.0] if re.search("logo|skrift", t) else [0.0, 1.0] for t in texts], dtype=np.float32)
        self.note("School", "Look.md", "The logo is written in Zorblax Sans")
        self.sync()
        with mock.patch.object(recall, "meaning", meaning), mock.patch.object(meaning, "_vectors", vectors):
            recall.read_on(self.db, 10)
            hits = recall.find(self.db, "Hvilken skrifttype er det i navnet?")
            self.assertTrue(recall.near(hits))
            self.assertIn("Zorblax Sans", recall.as_text(hits))
            self.assertFalse(recall.near(recall.find(self.db, "How long do I boil an egg?")))

    def test_all_places_at_once_and_when(self):
        self.note("School", "Jonas.md", "Jonas plays the cello")
        self.sync()
        self.file("list.txt", "Jonas owes 200 kroner")
        documents.choose(self.db, self.docs)
        documents.sync(self.db)
        said.save(self.db, "you", "I promised Jonas to fix his bike")
        self.db.execute("UPDATE said SET at='2026-10-05T10:00:00.000+00:00'")
        memory.add(self.db, ["The owner has a friend called Jonas"])
        self.assertEqual({h["kind"] for h in recall.find(self.db, "what about Jonas")}, {"note", "talk", "fact", "file"})
        october = recall.find(self.db, "Jonas", first=date(2026, 10, 1), last=date(2026, 10, 31))
        self.assertEqual([(h["kind"], h["at"]) for h in october], [("talk", "2026-10-05")])

    def test_its_own_answers_are_no_source(self):
        """A wrong answer once came back as a fact the next time."""
        said.save(self.db, "corvus", "The baboon was paid 45 dollars for the signals")
        own = lambda q: [h for h in recall.find(self.db, q) if h["title"] == "Corvus answered"]
        self.assertEqual(own("what was the baboon paid for the signals"), [])
        self.assertTrue(own("what did you say the baboon was paid for the signals"))

    def test_what_was_thought_before(self):
        memory.add(self.db, ["The owner's favourite game is Minecraft"])
        self.db.execute("UPDATE facts SET since='2026-10-01T10:00:00.000+00:00'")
        memory.add(self.db, ["The owner's favourite game is Roblox"])
        box = tools.Toolbox(self.corvus, "x", True, 1)
        self.assertIn("Minecraft", box.use("notes", {"do": "search", "text": "favourite game", "from_day": "2026-10-01", "to_day": "2026-10-31"}))
        now = box.use("notes", {"do": "search", "text": "favourite game"})
        self.assertIn("Roblox", now)
        self.assertNotIn("Minecraft", now)

    def test_it_reads_the_nearest_notes_before_it_gives_up(self):
        self.note("School", "Bees.md", "The hive count for my garden bees. " + "Bees are kept with care. " * 300 + "In the hive there are 4812 bees")
        self.sync()
        r = self.say("How many bees are in my garden hive?", ("answer", "I don’t know how many bees there are."), ("answer", "I don’t know how many bees there are."), ("answer", "There are 4812 bees in your garden hive."))
        self.assertIn("4812", r.text)
        self.assertIn("Bees", r.source)
        self.assertEqual(FakeSession.script, [])

    def test_a_note_without_the_answer_is_no_source(self):
        self.note("School", "Bees.md", "The hive count for my garden bees")
        self.sync()
        r = self.say("What is the name of my garden bee?", *[("answer", "I don't know the name of your garden bee. It isn't in the notes about the hive count.")] * 5)
        self.assertNotIn("Bees", r.source)

    def test_the_answer_says_where_it_is_from(self):
        said.save(self.db, "you", "The spare key is under the blue flowerpot")
        said.save(self.db, "corvus", "Okay", "ollama:x")
        r = self.say("Where is my spare key?", ("answer", "Under the blue flowerpot"), ("answer", "Under the blue flowerpot"))
        self.assertIn("what you said on", r.source)
        self.assertEqual(recall.find(self.db, "the zebra"), [])

    def test_nothing_private_reaches_claude(self):
        self.note("School", "Diary.md", "---\nprivate: true\n---\nThe walrus is sad")
        self.note("School", "Walrus.md", "The walrus is big")
        self.sync()
        f = self.file("walrus.txt", "The walrus file")
        documents.choose(self.db, self.docs)
        documents.sync(self.db)
        said.save(self.db, "you", "My walrus secret", secretly=True)
        memory.add(self.db, ["The owner has a hidden walrus"], secretly=True)
        self.assertEqual(len(recall.find(self.db, "walrus")), 5)
        self.assertIn("private now", self.say("mark the file walrus.txt private").text)
        self.assertEqual([h["ref"] for h in recall.find(self.db, "walrus", for_claude=True)], ["School/Walrus.md"])
        claude = tools.Toolbox(self.corvus, "x", False, 1, "claude:opus")
        self.corvus._box = claude
        for name, given in (("read_file", {"path": "Documents/walrus.txt"}), ("notes", {"do": "read", "text": "School/Diary.md"}), ("notes", {"do": "read", "text": str(f)}), ("find_files", {"name": "walrus"}),
                            ("run_script", {"code": "1", "files": ["Documents/walrus.txt"]}), ("notes", {"do": "read", "text": f"talk:{said.last(self.db, 1)[0]['id']}"})):
            got = claude.use(name, given)
            self.assertFalse("sad" in got or "walrus file" in got or "secret" in got or "walrus.txt |" in got, (name, got))
        self.corvus._box = None
        self.assertIn("walrus file", tools.Toolbox(self.corvus, "x", False, 1, "ollama:x").use("read_file", {"path": "Documents/walrus.txt"}))
        self.assertIn("no longer private", self.say("walrus.txt is not private").text)
        self.assertFalse(private.closed(self.db, f))

    def test_an_agent_with_claude_leaves_it_alone(self):
        self.note("School", "Diary.md", "---\nprivate: yes\n---\nThe walrus is sad")
        self.sync()
        path = str(self.main / "VAULTS/School/Diary.md")
        for model, works in (("claude:haiku", False), ("ollama:x", True)):
            h = hands.Hands(self.db, {"id": 1, "agent": "librarian", "project": "p-0001", "goal": "x", "model": model})
            if works:
                h.allowed("read", path)
                self.assertIn("Diary", h.search_notes("walrus"))
            else:
                with self.assertRaisesRegex(PermissionError, "private"):
                    h.allowed("read", path)
                self.assertNotIn("Diary", h.search_notes("walrus"))


if __name__ == "__main__":
    unittest.main()
