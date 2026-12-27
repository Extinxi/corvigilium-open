"""How the owner writes: learned only from chosen texts, with examples that really stand there, and never sent out when it is local only."""
import json
import unittest
from unittest import mock

from core import manner
from tests.test_route import RouteWorld

TEXT = "okay so this map took me three weeks and i don't regret it. the trees sway now! " * 12


class Pretend:
    asked = []

    def __init__(self, *a): pass
    def start(self): pass

    def send(self, words, form=None, **k):
        self.asked.append(words)
        yield json.dumps({"habits": ["Talks like to a friend."], "examples": ["the trees sway now", "never written by them"]})


class MannerTest(RouteWorld):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(manner.ollama, "Session", Pretend), mock.patch("models.catalog.for_work", lambda db: {"name": "x"})):
            p.start()
            self.addCleanup(p.stop)

    def test_learned_shown_used_and_forgotten(self):
        self.assertIn("haven't learned", self.say("How do I write?").text)
        r = self.say(f"Learn how I write: {TEXT}")
        self.assertIn("Talks like to a friend", r.text)
        self.assertIn("the trees sway now", r.text)
        self.assertNotIn("never written by them", r.text)
        self.assertIn("small letter", r.text)
        self.assertIn("friend", manner.for_draft(self.db, "write a post about my new map"))
        self.assertEqual(manner.for_draft(self.db, "write a prompt for a picture"), "")
        self.assertIn("friend", manner.for_draft(self.db, "write a post", claude=True))
        self.assertIn("forgot", self.say("forget how I write").text)
        self.assertIsNone(manner.known(self.db))

    def test_local_only_stays_here(self):
        manner.learn(self.db, TEXT, "x", local_only=True)
        self.assertTrue(manner.for_draft(self.db, "write a post"))
        self.assertEqual(manner.for_draft(self.db, "write a post", claude=True), "")

    def test_too_little_and_other_requests(self):
        self.assertIn("too little", self.say("learn how I write: I like maps and I write about them a lot").text)
        self.assertIn("Add a few texts", self.say("learn how I write from this").text)
        for words in ("learn how I write better essays about history", "remember my style exam on friday", "how do I write a letter?", "turn my voice down"):
            self.assertFalse(manner.LEARN.fullmatch(words) or manner.SHOW.fullmatch(words) or manner.FORGET.fullmatch(words), words)


if __name__ == "__main__":
    unittest.main()
