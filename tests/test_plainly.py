"""Sentences from a real talk that went wrong, with pretend entries and projects."""
from datetime import date, timedelta
from unittest import TestCase, mock

from core import calendar, plainly
from models import catalog
from tools.free import world


class Heard(TestCase):
    def test_speech(self):
        self.assertEqual(plainly.heard("Open my C V"), "Open my CV")
        self.assertEqual(plainly.heard("Uh use cloud for this please"), "Uh use Claude for this please")
        self.assertEqual(plainly.heard("Save it to the cloud for me"), "Save it to the cloud for me")
        self.assertEqual(plainly.heard("Yes it is. Can you play it?"), "Can you play it?")
        self.assertEqual(plainly.heard("Yes. Open it", waiting=True), "Yes. Open it")

    def test_a_part_of_a_title(self):
        self.assertEqual(plainly.without("Easy walk, then swim", {"walk"}), "Swim")
        self.assertEqual(plainly.without("Morning walk", {"walk"}), "")


class Said(TestCase):
    def setUp(self):
        self.w = world.FreeWorld()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        self.c, self.db = self.w.corvus, self.w.db
        catalog.put(self.db, "local_only", "on")
        real = self.c._named
        self.c._named = lambda t: [{"id": "p-9", "name": "CV", "github": "Someone/someone.github.io"}] if "cv" in t.lower().split() else real(t)
        self.c._model = mock.Mock(side_effect=AssertionError("a model was asked"))

    def test_full_screen(self):
        for text in ("Can you make this tab yourself full screen?", "To make yourself full screen.", "make yourself take up the whole screen", "What is he talking about? Making yourself take up the full screen.", "maximize yourself"):
            self.assertEqual(self.c.hear(text).show, {"window": "full"}, text)
        self.assertEqual(self.c.hear("make yourself smaller").show, {"window": "normal"})
        for text in ("How do I make yourself full screen", "make a button yourself that goes full screen", "make the Word window full screen", "never make yourself full screen"):
            self.assertIsNone(self.c._own_window(text), text)

    def test_the_terminal(self):
        for text in ("open PowerShell", "Open PowerShell in Corvus.", "can you open the terminal", "Please open our PowerShell replica", "start power shell for me", "open up my own terminal inside Corvigilium please"):
            self.assertEqual(self.c.hear(text).show, {"page": "terminal"}, text)
        for text in ("open Windows PowerShell", "open PowerShell and format the C drive", "how do I open PowerShell", "close PowerShell", "open PowerShell as administrator", "type dir in PowerShell"):
            self.assertIsNone(self.c._terminal(text), text)

    def test_own_project_on_the_web(self):
        with mock.patch.object(self.c, "_app_command", side_effect=lambda app, name, slots: (app, name, slots)):
            open_ = self.c._at_once
            self.assertEqual(open_("Can I please open up my CV uh inside GitHub?")[2], {"site": "github.com/Someone/someone.github.io"})
            self.assertEqual(open_("maybe open the web browser version so I can see it")[2], {"site": "someone.github.io"})
            self.assertEqual(open_("open my CV in my browser")[2], {"site": "someone.github.io"})
            for text in ("open my CV", "how do I open my CV on GitHub", "open the CV folder on GitHub"):
                self.assertIsNone(open_(text), text)

    def test_music(self):
        with mock.patch.object(self.c, "_app_command", side_effect=lambda app, name, slots: (app, slots)):
            say = self.c._at_once
            self.assertEqual(say("Now a song called Harbour by Drew inside of Liner"), ("liner", {"name": "a song called Harbour", "artist": "Drew"}))
            self.assertEqual(say("Can you open Liner and play Sea and Shore by Drew"), ("liner", {"name": "Sea and Shore", "artist": "Drew"}))
            self.assertIsNone(say("Can you play Harbour?"))
            self.c.last_app = ("liner", self.c.clock())
            self.assertEqual(say("Can you play Harbour?"), ("liner", {"name": "Harbour"}))
            for text in ("play a video of cats", "play it again", "what is playing in Liner"):
                self.assertIsNone(say(text), text)

    def test_out_of_the_calendar(self):
        day = date.today() + timedelta(1)
        one = calendar.add(self.db, "Easy walk, then swim", f"{day}T08:00", repeats="FREQ=WEEKLY", details="Private: routine")
        two = calendar.add(self.db, "Easy walk", f"{day + timedelta(1)}T08:00", details="Private: routine")
        r = self.c.hear("Look at my calendar. Why does it say easy walk? I don't have a morning walk, remove that part")
        self.assertIn("becomes Swim", r.text)
        self.assertIn("goes away", r.text)
        self.assertEqual(calendar.get(self.db, one)["title"], "Easy walk, then swim")  # nothing before the yes
        self.assertEqual(self.c.hear("no").text, "Okay, nothing is changed")
        self.c.hear("take away the morning walk from my calendar")
        self.assertIn("2 changed", self.c.hear("yes").text)
        self.assertEqual(calendar.get(self.db, one)["title"], "Swim")
        self.assertIsNone(calendar.get(self.db, two))
        self.assertEqual(self.db.execute("SELECT count(*) FROM said WHERE private=0 AND text LIKE '%walk%'").fetchone()[0], 0)

    def test_private_words(self):
        day = date.today() + timedelta(1)
        calendar.add(self.db, "Easy walk, then swim", f"{day}T08:00", details="Private: routine")
        self.assertTrue(calendar.names_private(self.db, "take the walk out of my calendar"))
        self.assertFalse(calendar.names_private(self.db, "walk me through this code"))
        self.assertFalse(calendar.names_private(self.db, "what is in my calendar this morning"))

    def test_the_pointing_model_cant_be_chosen(self):
        m = {"id": f"ollama:{catalog.POINTER}", "name": catalog.POINTER, "logo": "other", "where": "local", "ready": True}
        with mock.patch.object(catalog, "local", return_value=[m]):
            self.assertNotIn(catalog.POINTER, [x["name"] for x in catalog.everything(self.db)["models"]])
