"""Watch me: one task is shown, the steps are kept, and asking for it later uses them. Passwords are never noted."""
import unittest
from unittest import mock

from core import route, skills, tools, watchme
from tests.test_route import RouteWorld
from tests.test_screen import Sight


class Eye:
    def __init__(self, *frames):
        self.frames = list(frames)

    def glance(self):
        base = {"window": 1, "program": "paint.exe", "title": "Drawing", "ours": False, "password": False, "clicked": False, "button": "", "thing": "", "kind": "", "place": (0, 0), "field": None, "keys": ""}
        return {**base, **self.frames.pop(0)}


def click(thing="", kind="button", **k):
    return {"clicked": True, "button": "Click", "thing": thing, "kind": kind, "place": (40, 60), **k}


class WatchTest(RouteWorld):
    def follow(self, *frames):
        lesson = watchme.Lesson("export the drawing", Eye(*frames))
        for _ in frames:
            lesson.look()
        return lesson.finish()

    def test_steps_in_words(self):
        steps = self.follow({}, click("Export"), {"field": ("a", "File name", "")}, {"field": ("a", "File name", "d")}, {"field": ("a", "File name", "drawing 1")}, click("PNG", "radio button"), click(),
                            {"keys": "enter"}, {"window": 2, "ours": True, "title": "Corvigilium"})
        self.assertEqual(steps, ['In paint, window "Drawing"', 'Click the button "Export"', 'Write "drawing 1" in File name', 'Click the radio button "PNG"', "Click the place 40% from the left and 60% from the top", "Press enter"])

    def test_private_things_are_not_noted(self):
        steps = self.follow({"password": True, "field": None}, {"title": "Sign in", "field": ("a", "Name", "me")}, click("Vault", program="bitwarden.exe"),
                            {"window": 3, "field": ("b", "Note", "")}, {"window": 3, "field": ("b", "Note", "my password is hunter22")}, click("Save", window=3))
        self.assertNotIn("hunter22", str(steps))
        self.assertNotIn("Vault", str(steps))
        self.assertIn("[left out]", str(steps))

    def test_show_it_once_and_ask_for_it(self):
        self.corvus.eyes = mock.Mock(sight=Sight(), changes=[], now=None)
        with mock.patch.object(self.corvus, "new_eye", lambda: Eye()):
            self.assertIn("called", self.say("watch me do this").text)
            self.assertIn("watching", self.say("export the drawing").text)
            self.corvus.lesson.steps = ['In paint, window "Drawing"', 'Click the button "Export"']
            r = self.say("that's it")
        self.assertIn('2. Click the button "Export"', r.text)
        self.assertIsNone(self.corvus.lesson)
        got = []
        with mock.patch.object(self.corvus, "take_over", lambda task, show=False: got.append(task) or route.Reply("Exported", made=True)):
            tools.Toolbox(self.corvus, "export the drawing of the house", False, 1, "ollama:x").use("take_over", {"task": "x"})
            self.assertIn("hasn't said", tools.Toolbox(self.corvus, "move the drawing", False, 1, "ollama:x").use("take_over", {"task": "x"}))
            self.assertIn("hasn't said", tools.Toolbox(self.corvus, "how do I export the drawing", True, 1, "ollama:x").use("take_over", {"task": "x"}))
        self.assertEqual(len(got), 1)
        self.assertIn('Click the button "Export"', got[0])
        self.assertIn("take_over", skills.suggest(self.db, "export the drawing"))

    def test_stop_keeps_nothing(self):
        self.corvus.eyes = mock.Mock(sight=Sight(), changes=[], now=None)
        with mock.patch.object(self.corvus, "new_eye", lambda: Eye()):
            self.say("watch me export the drawing")
            self.corvus.lesson.steps = ["Click x"]
            self.say("stop")
        self.assertEqual(skills.listed(self.db), [])


if __name__ == "__main__":
    unittest.main()
