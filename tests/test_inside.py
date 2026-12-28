"""The search by words inside files, on the pretend PC."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import inside, private, route, tools, understand
from tools.free import world


class Words(unittest.TestCase):
    def test_what_counts(self):
        self.assertEqual(inside.words_of("What's Kari's phone number?"), ["kari", "phone", "number"])
        self.assertEqual(inside.words_of("the grass at Elkjøp"), ["grass", "elkjop"])

    def test_the_rare_word_decides(self):
        with tempfile.TemporaryDirectory() as d:
            for n in range(5):
                (Path(d) / f"{n}.txt").write_text("a phone\nanother phone", encoding="utf-8")
            (Path(d) / "list.txt").write_text("nothing\n" * 200 + "Jørgen 555\nnothing", encoding="utf-8")
            (Path(d) / "list.exe").write_text("jorgen", encoding="utf-8")
            read = mock.Mock(side_effect=lambda f: f.read_text(encoding="utf-8"))
            hits, nowhere = inside.look("Jorgen's phone at the zoo", Path(d).iterdir(), read)
            self.assertEqual(([h.path.name for h in hits], hits[0].lines, nowhere), (["list.txt"], ["Jørgen 555"], ["zoo"]))
            inside.look("Jorgen", Path(d).iterdir(), read)
            self.assertEqual(read.call_count, 6)  # read once, and the program not at all
            self.assertEqual(inside.look("zebra", Path(d).iterdir(), read)[0], [])
            self.assertEqual(inside.look("Jorgen", Path(d).iterdir(), read, seconds=-1)[0], [])

    def test_sums(self):
        self.assertEqual(tools._sums("Keyboard 1 099 kr, 12 500,- kr, tel 123 456 789"), "Keyboard 1099 kr, 12500,- kr, tel 123 456 789")


class OnThePC(unittest.TestCase):
    def setUp(self):
        self.w = world.FreeWorld()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        self.c, self.db = self.w.corvus, self.w.db

    def box(self, text, by="ollama:test"):
        route.said.save(self.db, "you", text)
        return self.c._begin(text, by)

    def test_lines_come_along(self):
        got = self.box("What's Ola's phone number?").find_files(name="Ola")
        self.assertIn("First,Last,Phone", got)
        self.assertIn("Ola,Vik,111", got)
        self.assertIn("No file has: number", got)
        got = self.box("What did the keyboard cost?").notes("search", "keyboard cost")
        self.assertIn("Keyboard 1099 kr", got)

    def test_another_file_is_no_help_when_one_is_moved(self):
        self.assertNotIn("Lines that fit", self.box("Move the Ola file to my desktop").find_files(name="Ola"))

    def test_closed_and_secret_stay_closed(self):
        self.w.put("Documents/logins.txt", "Zorvex password: hunter2hunter2\n")
        self.assertNotIn("hunter2", self.box("what is the Zorvex password").in_files("Zorvex"))
        with mock.patch.object(private, "closed", return_value=True):
            self.assertEqual(self.box("Ola's number", "claude:x").in_files("Ola"), "")

    def test_the_line_beside_it(self):
        self.assertIn("Hand in by", self.box("When is the math homework due").in_files("math homework"))

    def test_what_copy_means(self):
        for text in ("Copy Ola's birthday for me", "I need to paste Kari's number into a chat, so copy it for me", "put it on my clipboard"):
            self.assertTrue(tools.for_clipboard(text), text)
        for text in ("copy the essay to my desktop", "copy notes.txt", "make a copy of the budget", "copy all my photos", "what does the copy say"):
            self.assertFalse(tools.for_clipboard(text), text)

    def test_copying_adds_nothing(self):
        step = {"do": "add line to text file", "what": "Ola's birthday", "to": "Documents/birthdays.txt"}
        self.assertFalse(understand.own(step, "Copy Ola's birthday for me", self.c))
        self.assertTrue(understand.own(step, "Add Ola's birthday to my birthdays file", self.c))

    def test_pictures_only_when_asked_for(self):
        with mock.patch.object(tools.ocr, "read", return_value="zebra") as read:
            self.box("where does it say zebra").find_files(containing="zebra")
            read.assert_not_called()
            self.assertIn("cat.png", self.box("which picture says zebra").find_files(containing="zebra", kind="picture"))


if __name__ == "__main__":
    unittest.main()
