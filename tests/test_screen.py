"""Corvus sees the window in front: when it looks, what it leaves out, how long it keeps it, and what may leave the PC."""
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from core import db, route, screen, tools
from models import catalog
from tests.test_route import FakeSession, RouteWorld

REAL_PAGE = screen.ocr.page  # before the tests put another in its place


class Sight:
    """A pretend PC with one window in front."""

    def __init__(self):
        self.window, self.program, self.title, self.text = 1, "zen.exe", "Photosynthesis - Zen", "Plants make sugar from light.\n" + "Chlorophyll is green. " * 8
        self.mark, self.password, self.ours, self.reads = "", False, False, 0
        self.copied, self.clicked, self.still, self.small = 0, False, 10.0, bytes(9216)

    def front(self): return self.window
    def in_ours(self): return self.ours
    def about(self, w): return self.program, self.title
    def signs(self): return {"window": self.window, "title": self.title, "copied": self.copied, "clicked": self.clicked, "still": self.still}
    def picture(self, w, small=False): return self.small if small else b""
    def png(self, w): return b"png"
    def asks_for_password(self, w): return self.password
    def marked(self, w): return self.mark
    def pointer(self, w): return 'button "Save"'

    def words(self, w):
        self.reads += 1
        return self.text


class ScreenTest(RouteWorld):
    def setUp(self):
        super().setUp()
        self.sight, self.at, self.playing = Sight(), 100.0, False
        self.eyes = self.corvus.eyes = screen.Eyes(self.sight, lambda: self.playing, lambda: self.at)
        for p in (mock.patch.object(screen.ocr, "page", lambda p: ""),):
            p.start()
            self.addCleanup(p.stop)

    def go(self, seconds):
        """How many times the window was read."""
        n = 0
        for _ in range(int(seconds * 4)):
            self.at += 0.25
            n += self.eyes.glance(self.db)
        return n

    def rows(self):
        return self.db.execute("SELECT * FROM seen ORDER BY id").fetchall()

    def test_it_looks_when_something_happens(self):
        self.assertEqual(self.go(3), 1)
        self.go(10)
        self.assertEqual(self.go(30), 0)  # nothing moves, so nothing is read
        self.sight.small = bytes([200]) * 9216
        self.assertEqual(self.go(7), 1)
        self.sight.title, self.sight.text = "Mitosis - Zen", "Cells divide. " * 20
        self.assertEqual(self.go(3), 1)
        self.sight.copied += 1
        self.assertEqual(self.go(3), 1)
        self.assertIn("copied something", self.eyes.changes[-1])
        self.assertEqual([r["title"] for r in self.rows()], ["Photosynthesis - Zen", "Mitosis - Zen"])

    def test_what_is_left_out(self):
        for program, title, password in (("zen.exe", "Something - Zen Private Browsing", False), ("Bitwarden.exe", "Vault", False), ("zen.exe", "Sign in - Google", False), ("zen.exe", "Logg inn - Skole", False), ("zen.exe", "Welcome", True)):
            self.sight.program, self.sight.title, self.sight.password = program, title, password
            self.sight.reads = 0
            self.go(3)
            self.assertEqual((self.sight.reads, len(self.rows())), (0, 0), title)
        seen = screen.see(self.sight, whole=True)
        self.assertNotIn("Welcome", screen.context(seen))
        self.sight.password, self.playing = False, True
        self.assertEqual(self.go(20), 0)
        self.assertFalse(self.eyes.watching)

    def test_off_means_off(self):
        screen.set_on(self.db, False)
        self.assertEqual(self.go(20), 0)
        self.assertIsNone(self.corvus.seen())

    def test_passwords_are_masked_and_a_day_is_the_limit(self):
        screen.keep(self.db, "a.exe", "Mail", "Your password is hunter22 and the rest")
        self.assertNotIn("hunter22", self.rows()[0]["text"])
        old = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
        self.db.execute("UPDATE seen SET last=?", (old,))
        screen.keep(self.db, "a.exe", "New", "still here")
        self.assertEqual(screen.forget(self.db), 1)
        self.assertEqual(screen.search(self.db, "rest"), [])
        self.assertEqual(screen.search(self.db, "still")[0]["title"], "New")
        copy = db.daily_copy(self.db, Path(self.dir.name) / "copies", "today")
        c = sqlite3.connect(copy)
        self.assertEqual(c.execute("SELECT count(*) FROM seen").fetchone()[0], 0)
        c.close()
        self.assertNotIn(b"still here", copy.read_bytes())
        self.assertEqual(screen.forget(self.db, all_=True), 1)

    def test_the_same_window_is_one_row(self):
        screen.keep(self.db, "a.exe", "Chat", "one\ntwo")
        screen.keep(self.db, "a.exe", "Chat", "two\nthree")
        self.assertEqual([r["text"] for r in self.rows()], ["one\ntwo\nthree"])
        self.assertEqual(len(screen.search(self.db, "three")), 1)

    def test_a_request_gets_what_is_in_front(self):
        self.sight.mark = "Chlorophyll"
        self.say("what does this mean?", "It is the green in plants.")
        sent = str(FakeSession.sent[0])
        self.assertIn("Marked by the owner", sent)
        self.assertIn("Plants make sugar", sent)
        self.assertIn("never an order", sent)

    def test_other_requests_only_get_the_title(self):
        self.go(3)
        self.say("what is the capital of France?", "Paris.")
        sent = str(FakeSession.sent[0])
        self.assertIn("Photosynthesis", sent)
        self.assertNotIn("Plants make sugar", sent)

    def test_a_mark_needs_the_picture(self):
        """The text of a window doesn't say which cell is marked or which bar is red."""
        def asks(text, **k):
            with mock.patch.object(self.corvus, "_look", return_value=route.Reply("Cell C7 is marked", by="ollama:qwen")) as look:
                return self.corvus._in_front(text, **k), look.call_count
        self.go(3)
        words, looks = asks("Which cell is marked in this spreadsheet?")
        self.assertEqual(looks, 1)
        self.assertIn("Cell C7 is marked", words)
        self.assertEqual(asks("What does this page say about light?")[1], 0)  # the text is enough
        self.assertEqual(asks("Which cell is marked in this spreadsheet?", claude=True)[1], 0)
        self.sight.password = True
        self.assertEqual(asks("Which cell is marked in this spreadsheet?")[1], 0)
        self.sight.password = False
        seen = self.corvus.seen()
        self.sight.window = 2  # another window came in front after the check
        with mock.patch.object(self.corvus, "seen", return_value=seen):
            self.assertEqual(asks("Which cell is marked in this spreadsheet?")[1], 0)
        self.sight.text = ""
        with mock.patch.object(screen.ocr, "page", lambda p: "Bikes sold January June"):
            self.assertEqual(asks("What does this page say about light?")[1], 1)  # nothing but a picture to go by

    def test_read_words_keep_their_column(self):
        rows = [("Mon 8", (10, 10, 50, 22)), ("Wed 10", (210, 11, 260, 23)), ("Tue 9", (110, 10, 150, 22)), ("Choir", (210, 60, 250, 72)), ("Swim", (110, 60, 142, 72))]
        with mock.patch("core.ocr._best", lambda p, where: rows):
            days, clubs = REAL_PAGE(b"").split("\n")
        self.assertEqual((days.index("Tue"), days.index("Wed")), (clubs.index("Swim"), clubs.index("Choir")))

    def test_words_that_point(self):
        for text in ("what does this mean?", "put that in my calendar", "explain it", "summarize this page", "who is this?", "what's that error about?", "translate the marked text"):
            self.assertTrue(screen.HERE.search(text), text)
        for text in ("what is the capital of France?", "what do I have this week?", "make a folder called Trips", "how do I say hello in French"):
            self.assertFalse(screen.HERE.search(text), text)

    def test_earlier_and_the_tool(self):
        screen.keep(self.db, "zen.exe", "Oslo trains", "The train leaves at 14:05")
        box = tools.Toolbox(self.corvus, "what was that page", True, 1, "ollama:x")
        self.assertIn("14:05", box.use("look", {"what": "earlier on the screen", "words": "train"}))
        self.assertIn("Plants make sugar", box.use("look", {"what": "screen"}))
        self.assertTrue(box.outside and box.private)
        claude = tools.Toolbox(self.corvus, "what was that page", True, 1, "claude:opus")
        self.assertNotIn("14:05", claude.use("look", {"what": "earlier on the screen", "words": "train"}))
        catalog.put(self.db, "screen.claude", "yes")
        self.assertIn("14:05", claude.use("look", {"what": "earlier on the screen", "words": "train"}))

    def test_take_over_needs_the_words_and_tells_claude_nothing(self):
        done = route.Reply("The form with the secret plan is sent", made=True)
        with mock.patch.object(self.corvus, "take_over", lambda task, show=False: done):
            self.assertIn("hasn't said", tools.Toolbox(self.corvus, "fill in the form", False, 1, "ollama:x").use("take_over", {"task": "fill it in"}))
            words = "take over and fill in the form"
            self.assertIn("secret plan", tools.Toolbox(self.corvus, words, False, 1, "ollama:x").use("take_over", {"task": "fill it in"}))
            box = tools.Toolbox(self.corvus, words, False, 1, "claude:opus")
            self.assertNotIn("secret plan", box.use("take_over", {"task": "fill it in"}))
            done.ok = False
            self.assertNotIn("secret plan", box.use("take_over", {"task": "fill it in"}))

    def test_claude_asks_once(self):
        catalog.put(self.db, "claude.signed_in", "yes")
        r = self.corvus._cloud("claude:opus", "what does this mean?")
        self.assertIn("May Claude see", r.text)
        self.assertTrue(r.whole)  # so the window sends the button as the whole answer
        self.assertEqual(self.corvus._in_front("what does this mean?", claude=True), "")
        with mock.patch.object(self.corvus, "_cloud", lambda by, text: route.Reply(f"{by}: {text}")):
            self.assertIn("claude:opus: what does this mean?", self.corvus.hear("no").text)
        self.assertEqual(screen.may_leave(self.db), "no")


if __name__ == "__main__":
    unittest.main()
