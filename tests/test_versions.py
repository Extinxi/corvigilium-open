"""Each version of Claude can be chosen, by hand and by voice, and "opus" is still the newest."""
from unittest import TestCase

from models import catalog
from tools.free import world


class Versions(TestCase):
    def setUp(self):
        self.w = world.FreeWorld()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        catalog.put(self.w.db, "claude.signed_in", "yes")

    def test_the_list(self):
        L = catalog.cloud(self.w.db)
        self.assertEqual([m["id"] for m in L[:3]], ["claude:opus", "claude:sonnet", "claude:haiku"])
        self.assertEqual({m["label"] for m in L if m["family"] == "Haiku"}, {"Haiku", "Haiku 5.5", "Haiku 4.5"})
        self.assertEqual(len({m["id"] for m in L}), len(L))
        catalog.put(self.w.db, "claude.signed_in", "no")
        self.assertFalse(any(m["ready"] for m in catalog.cloud(self.w.db)))

    def test_by_hand_and_by_voice(self):
        self.assertEqual(catalog.choose(self.w.db, "claude:claude-opus-5-5")["label"], "Opus 5.5")
        for text, right in (("use opus 5.6", "claude:claude-opus-5-6"), ("use Claude Sonnet 5.5", "claude:claude-sonnet-5-5"), ("switch to opus", "claude:opus"), ("use haiku 4.5", "claude:claude-haiku-4-5-20251001")):
            r = self.w.corvus.hear(text)
            self.assertEqual(catalog.get(self.w.db, "model.chosen"), right, f"{text}: {r.text}")
