"""A short pause ends a sentence only when it sounds finished."""
import unittest

import numpy as np

from voice import ears, turn

TALK = lambda sec: (0.2 * np.sin(np.arange(int(ears.RATE * sec)) * 0.2)).astype(np.float32)
REST = lambda sec: np.zeros(int(ears.RATE * sec), np.float32)


class TurnTest(unittest.TestCase):
    def test_time_to_think(self):
        sure = [0.1, 0.1, 0.9]
        p = ears.Pieces(lambda sound: sure.pop(0))
        self.assertEqual(p.add(np.concatenate([REST(1), TALK(1), REST(1.5), TALK(1)])), [])  # it waits through the pause
        self.assertEqual(len(p.add(REST(0.4))), 1)                                         # and answers faster than before

    def test_never_forever_and_without_the_model(self):
        self.assertEqual(len(ears.Pieces(lambda s: 0.0).add(np.concatenate([TALK(1), REST(3)]))), 1)
        self.assertEqual(len(ears.Pieces().add(np.concatenate([TALK(1), REST(0.8)]))), 1)

        def broken(sound):
            raise OSError("gone")
        self.assertEqual(len(ears.Pieces(broken).add(np.concatenate([TALK(1), REST(1)]))), 1)

    def test_what_it_hears(self):
        self.assertEqual(turn.heard(TALK(20)).shape, (80, 800))
        self.assertEqual(turn.heard(TALK(0.4)).shape, (80, 800))
        self.assertTrue(np.isfinite(turn.heard(REST(1))).all())


if __name__ == "__main__":
    unittest.main()
