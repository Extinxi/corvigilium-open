"""Corvus begins to understand while the owner still talks, and does nothing before the end."""
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from core import ahead, free, understand
from tests.test_voice import TalkTest as Voice
from tools.free import world
from voice import ears

LONG = "somebody is at the door so please turn the sound off now"
QUIET = {"wish": "No sound", "meaning": understand.ORDER, "steps": [{"do": "mute all sound"}]}


class AheadTest(unittest.TestCase):
    def setUp(self):
        self.w = world.FreeWorld()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        self.c, self.plans, self.go = self.w.corvus, [], threading.Event()
        self.go.set()

        def plan(model, text, seen, context, files=(), begun=lambda s: None):
            begun(SimpleNamespace(stop=lambda: self.plans.append("stopped")))
            self.plans.append(text)
            self.go.wait(5)
            return QUIET
        self.c.meaning = plan
        for p in (mock.patch.object(understand, "plan", plan), mock.patch.object(free, "can", lambda name: True)):
            p.start()
            self.addCleanup(p.stop)
        self.c.ahead = ahead.Ahead(self.c)

    def test_the_plan_is_used_and_nothing_is_done_before(self):
        self.c.ahead.begin(LONG)
        self.assertTrue(self.c.ahead._ready.wait(5))
        self.assertFalse(self.w.pc.volume()[1])  # it only thought
        self.c.hear(LONG.capitalize() + ".")
        self.assertTrue(self.w.pc.volume()[1])
        self.assertEqual(self.plans, [LONG])

    def test_more_words_make_a_new_plan(self):
        self.go.clear()
        self.c.ahead.begin(LONG)
        end = time.monotonic() + 5
        while LONG not in self.plans and time.monotonic() < end:
            time.sleep(0.01)
        self.go.set()
        self.c.hear(LONG + " and thank you")
        self.assertEqual(self.plans.count(LONG + " and thank you"), 1)
        self.assertIn("stopped", self.plans)

    def test_what_gets_no_plan(self):
        for text in ("mute the sound", "what is the weather going to be like in Oslo tomorrow", "take over and press the big green button for me"):
            self.c.ahead.begin(text)
        time.sleep(0.05)
        self.assertEqual(self.plans, [])


class FollowTest(Voice):
    """The voice as before, with somebody who listens along."""

    def setUp(self):
        super().setUp()
        self.early = []
        self.talk.ahead = self.early.append
        self.talk.ears.model = SimpleNamespace(recognize=lambda s, sample_rate: self.heard[0] if len(self.heard) == 1 else self.heard.pop(0))

    def test_words_while_talking(self):
        self.talk.press()
        self.sound.speak(1)
        self.until(lambda: self.talk.so_far == "Open Zen")
        self.assertEqual((self.early, self.asked), ([], []))
        self.sound.speak(0.3, 0)
        self.until(lambda: self.early == ["Open Zen"])
        self.assertEqual(self.asked, [])
        self.talk._held -= 1
        self.assertEqual(self.talk.release()[0], "Open Zen")

    def test_early_only_after_its_name(self):
        pieces, told = ears.Pieces(None, lambda s: told.append(len(s))), []
        t = np.sin(np.arange(ears.RATE * 2) / 5).astype(np.float32) * 0.2
        pieces.add(np.concatenate([t, np.zeros(ears.RATE // 4, np.float32)]))
        self.assertEqual(len(told), 1)
        for heard, right in (("Something private", []), ("Corvus, open Zen", ["open Zen"])):
            self.heard[:] = [heard]
            self.talk._early(t)
            self.assertEqual(self.early, right)


for name in [n for n in dir(Voice) if n.startswith("test_")]:  # those run in test_voice already
    setattr(FollowTest, name, None)
del Voice

if __name__ == "__main__":
    unittest.main()
