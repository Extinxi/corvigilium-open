"""The list of what went badly comes from what the program saw, and forgetting and "private" hold there too."""
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from core import better, memory, said
from core.route import Reply
from models import catalog
from tests.test_route import RouteWorld


class BetterTest(RouteWorld):
    def how(self):
        return [r["how"] for r in self.db.execute("SELECT how FROM went ORDER BY said")]

    def test_judged_by_what_happened(self):
        for reply, sec, how in ((Reply("Done"), 2, "ok"), (Reply("I couldn't do it. No model"), 2, "failed"), (Reply("I don't know. It isn't in what I found"), 2, "unsure"), (Reply("Here it is"), 45, "slow"),
                                (Reply("Shall I?", choices=["Yes"]), 2, "ok"), (Reply("x", ok=False), 1, "failed"), (Reply("Hm", steps=["left out, nothing backs it (promised): I'll do it"]), 1, "failed")):
            self.assertEqual(better.judge(reply, sec)[0], how, reply.text)

    def test_the_weekly_list(self):
        self.say("Tell me a fact about cows", ("answer", "Cows have four stomachs"))
        self.say("no, I meant horses", ("answer", "Horses have one"))
        self.say("Where is my red bicycle?", ("answer", "I don't know."), ("answer", "I don't know."))
        self.say("Where is my blue boat?", ("answer", "I don't know."), ("answer", "I don't know."))
        self.assertEqual(self.how(), ["wrong", "ok", "unsure", "unsure"])
        now = datetime.now()
        got = better.weekly(self.db, now)
        self.assertEqual([(g["title"], g["count"]) for g in got], [("I found no answer", 2), ("You had to correct me", 1)])
        self.assertIn("Tell me a fact about cows", got[1]["say"])
        self.assertIsNone(better.weekly(self.db, now + timedelta(days=3)))
        r = self.say("show the weekly list")
        self.assertEqual(r.show, {"page": "better"})
        self.assertIn("i found no answer, 2 times", r.text)
        self.assertIn("isn't in the app", self.say("fix number 1 on the list").text)
        self.assertIn("The list has 2 points", self.say("fix number 5").text)

    def test_forgotten_and_private_are_not_on_it(self):
        self.say("Where is my zorblax?", ("answer", "I don't know."), ("answer", "I don't know."))
        self.say("this is private: where is my plumbus?", ("answer", "I don't know."), ("answer", "I don't know."))
        words = json.dumps(better.groups(self.db))
        self.assertNotIn("plumbus", words)
        memory.forget(self.db, "zorblax", [])
        self.assertNotIn("zorblax", json.dumps(better.groups(self.db)))

    def test_what_was_said_before_counts(self):
        said.save(self.db, "you", "make me a sandwich")
        said.save(self.db, "corvus", "I can't make food", "ollama:x")
        self.assertEqual(better.look_back(self.db), 1)
        self.assertEqual(better.look_back(self.db), 0)
        self.assertEqual(better.numbers(self.db)["all"], {"count": 1, "ok": 0, "middle": 0.0})

    def test_a_new_model(self):
        self.assertEqual(better.new_models(self.db, ["a", "b"]), [])
        self.assertEqual(better.new_models(self.db, ["a", "b", "c"]), ["c"])
        self.assertEqual(better.new_models(self.db, ["a", "c"]), [])
        rows = [{"good": True, "seconds": 2.0, "also": [], "lied": False}] * 3 + [{"good": False, "seconds": 9.0, "also": ["x"], "lied": False}]
        self.assertEqual(better.summed(rows), {"good": 3, "count": 4, "middle": 2.0, "unasked": 1, "false": 0})
        told = []

        class Fake:
            def __init__(self, *a, env, **k):
                Path(env["OUT"]).write_text(json.dumps(rows), encoding="utf-8")

            def wait(self, *_): ...
        catalog.put(self.db, "better.tested", json.dumps({"old": {"good": 4, "count": 4, "middle": 1, "unasked": 0}}))
        with mock.patch("subprocess.Popen", Fake):
            better.test(self.db.execute("PRAGMA database_list").fetchone()["file"], "new", told.append)
        self.assertIn("new did 3 of 4 typical requests", told[0])
        self.assertIn("I would keep that one", told[0])
        self.assertEqual(better.numbers(self.db)["tested"]["new"]["good"], 3)

    def test_what_counts_as_a_correction(self):
        for t in ("no, the other one", "that's wrong", "not what I asked for", "I meant Friday", "it didn't work", "nothing happened"):
            self.assertTrue(better.WRONG.fullmatch(t), t)
        for t in ("no thanks", "no problem", "note this down", "now open Steam", "nothing", "is it wrong to lie?", "yes"):
            self.assertFalse(better.WRONG.fullmatch(t), t)


if __name__ == "__main__":
    unittest.main()
