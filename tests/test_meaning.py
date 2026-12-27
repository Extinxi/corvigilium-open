import re
import urllib.error
import zlib
from unittest import mock

import numpy as np

from core import meaning, paths
from models import ollama
from tests.test_registry_index import World


class Pretend:
    """Stands in for Ollama's /api/embed: texts that share words point the same way. No prefix words count."""

    def __init__(self):
        self.asked = []

    def __call__(self, path, body=None, timeout=10):
        self.asked.append(body)
        found = []
        for text in body["input"]:
            text = re.sub(r"\A(task: search result \| query: |title: .*? \| text: |Instruct: .*\nQuery:)", "", text)
            vector = np.zeros(64)
            for word in re.findall(r"\w+", text.lower()):
                vector[zlib.crc32(word.encode()) % 64] += 1
            found.append(vector.tolist())
        return {"embeddings": found}


class MeaningTest(World):
    def setUp(self):
        super().setUp()
        self.model = Pretend()
        self.patch = mock.patch.object(ollama, "ask", self.model)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def stored(self):
        return b"".join(f.read_bytes() for f in paths.data_dir().glob("meaning.db*"))

    def test_long_texts_are_cut_and_keep_their_heading(self):
        text = "# Boats\n\n" + "\n\n".join(f"part {n} " + "water " * 60 for n in range(8)) + "\n\n" + "x" * 3000
        pieces = meaning.cut(text)
        self.assertTrue(all(len(p) <= meaning.SIZE for p in pieces))
        self.assertTrue(pieces[1].startswith("# Boats\n\npart"))
        self.assertEqual(sum(p.count("x") for p in pieces), 3000)
        for n in range(8):
            self.assertTrue(any(f"part {n} " in p for p in pieces))
        self.assertEqual(meaning.cut(" \n\n "), [])

    def test_the_processor_is_asked_and_unchanged_texts_are_not_read_again(self):
        self.assertTrue(meaning.update("note", "Hub/Cats.md", "cats sleep all day"))
        self.assertEqual(self.model.asked[0]["options"]["num_gpu"], 0)
        self.assertEqual(self.model.asked[0]["input"], ["title: Cats | text: cats sleep all day"])
        meaning.update("note", "Hub/Cats.md", "cats sleep all day")
        self.assertEqual(len(self.model.asked), 1)
        meaning.update("note", "Hub/Cats.md", "cats sleep all day", model="qwen3-embedding:0.6b")
        self.assertEqual(len(self.model.asked), 2)
        meaning.update("note", "Hub/Dogs.md", "dogs bark", gpu=True)
        self.assertNotIn("num_gpu", self.model.asked[2]["options"])
        meaning.search("dogs")
        self.assertEqual(self.model.asked[3]["options"]["num_gpu"], 0)

    def test_the_nearest_come_first_one_for_each_source(self):
        meaning.update("note", "cats", "cats sleep all day\n\n" + "cats and more cats " * 80)
        meaning.update("note", "boats", "boats float on water")
        meaning.update("talk", "7", "we talked about boats and drag in water")
        hits = meaning.search("boats on water", 5)
        self.assertEqual([h[1] for h in hits], ["boats", "7", "cats"])
        self.assertEqual(hits[0][:3], ("note", "boats", "boats float on water"))
        self.assertGreater(hits[0][3], hits[1][3])
        self.assertEqual([h[1] for h in meaning.search("boats on water", 5, kinds=["talk"])], ["7"])
        self.assertEqual(meaning.search("boats", 5, kinds=[]), [])
        self.assertEqual(len(meaning.search("boats", 1)), 1)

    def test_a_changed_or_forgotten_text_is_really_gone(self):
        meaning.update("note", "a", "the secret pineapple code word")
        meaning.update("note", "b", "boats float on water")
        meaning.update("note", "a", "nothing special")
        self.assertNotIn(b"pineapple", self.stored())
        meaning.forget("note", "b")
        self.assertNotIn(b"float on water", self.stored())
        self.assertEqual([h[1] for h in meaning.search("boats", 5)], ["a"])
        meaning.update("note", "a", "")
        self.assertEqual(meaning.search("special", 5), [])

    def test_forgotten_while_the_model_was_reading_stays_forgotten(self):
        def slow(path, body=None, timeout=10):
            meaning.forget("note", "a")
            return self.model(path, body)
        with mock.patch.object(ollama, "ask", slow):
            meaning.update("note", "a", "the secret pineapple code word")
        self.assertNotIn(b"pineapple", self.stored())

    def test_nothing_breaks_without_ollama_or_the_model(self):
        meaning.update("note", "a", "boats float")
        for error in (ollama.NotRunning("off"), urllib.error.HTTPError("u", 404, "model not found", {}, None), TimeoutError()):
            with mock.patch.object(ollama, "ask", side_effect=error):
                self.assertEqual(meaning.search("boats"), [])
                self.assertFalse(meaning.update("note", "b", "new text about cats"))
                meaning.forget("note", "b")
        self.assertTrue(meaning.update("note", "b", "new text about cats"))  # read the next time
        self.assertEqual(meaning.search("cats", 1)[0][1], "b")

    def test_a_failed_change_leaves_no_old_text(self):
        meaning.update("note", "a", "old pineapple")
        with mock.patch.object(ollama, "ask", side_effect=ollama.NotRunning("off")):
            self.assertFalse(meaning.update("note", "a", "new words"))
        self.assertEqual(meaning.search("pineapple"), [])

    def test_join_prefers_what_both_lists_have(self):
        words = [("note", "w", "w", 0), ("note", "both", "from words", 0), ("note", "both", "again", 0)]
        by_meaning = [("note", "m", "m", 0.9), ("note", "both", "from meaning", 0.8)]
        joined = meaning.join(words, by_meaning)
        self.assertEqual([h[1] for h in joined], ["both", "m", "w"])
        self.assertEqual(joined[0][2], "from meaning")
        self.assertAlmostEqual(joined[0][3], 2 / 62)
        self.assertEqual(len(meaning.join(words, by_meaning, k=2)), 2)
        self.assertEqual([h[1] for h in meaning.join(words, [])], ["w", "both"])
