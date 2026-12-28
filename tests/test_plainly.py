"""Sentences from a real talk that went wrong, with pretend entries and projects."""
from datetime import date, timedelta
from unittest import TestCase, mock

from core import calendar, plainly, route, understand
from models import catalog
from tools.free import world


class Heard(TestCase):
    def test_speech(self):
        self.assertEqual(plainly.heard("Open my C V"), "Open my CV")
        self.assertEqual(plainly.heard("Uh use cloud for this please"), "Uh use Claude for this please")
        self.assertEqual(plainly.heard("Save it to the cloud for me"), "Save it to the cloud for me")
        self.assertEqual(plainly.heard("Yes it is. Can you play it?"), "Can you play it?")
        self.assertEqual(plainly.heard("Yes. Open it", waiting=True), "Yes. Open it")

    def test_spelled_out(self):
        for said, meant in (("search for Yohanna Lindvik, that's spelled J O H A N N E, on Google", "search for Johanne Lindvik, on Google"),
                            ("search up Marta Solbaken spells M A R I T S O L B A K K E N on Google, please", "search up Marit Solbakken on Google, please"),
                            ("open a file called K V I K K", "open a file called Kvikk"), ("Search for Shawn Miller, spelled S-E-A-N", "Search for Sean Miller")):
            self.assertEqual(plainly.heard(said), meant)
        for text in ("I got a B and a C in maths", "the A B C song", "press W A S D to move", "is it a U S B C cable"):
            self.assertEqual(plainly.heard(text), text)

    def test_only_stop(self):
        for text in ("Sorry, stop that.", "Okay so just stop what you're doing", "Um, stop please", "No no stop, stop it", "stop whatever you’re doing right now", "Can you stop?"):
            self.assertTrue(plainly.stops(text), text)
        for text in ("stop the music", "stop the timer", "stop that song", "don't stop", "stop working on it", "when does it stop", "stop listening for your name", "stop Discord"):
            self.assertFalse(plainly.stops(text), text)

    def test_stop_while_it_works(self):
        self.assertTrue(plainly.stops("No, that's not what I meant, stop", busy=True))
        self.assertFalse(plainly.stops("No, that's not what I meant, stop"))
        self.assertFalse(plainly.stops("Then stop the music, and open Word", busy=True))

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

    def test_stop_closes_nothing(self):
        there = set(self.w.pc.there)
        self.assertEqual(self.c.hear("Okay so just stop what you're doing").text, "Stopped")
        self.assertEqual(set(self.w.pc.there), there)
        self.assertFalse(understand.own({"do": "close program", "what": "Word"}, "just stop all of that for me now", self.c))
        self.assertTrue(understand.own({"do": "close program", "what": "Discord"}, "stop Discord", self.c))

    def test_no_time_is_made_up(self):
        day = date.today() + timedelta(9)
        for text, given, starts in (("I need to go to the library that day, put it in", "14:00", f"{day}"), ("library that day after school, around three", "15:00", f"{day}T15:00")):
            route.said.save(self.db, "you", text)
            box = self.c._begin(text, "local:test")
            box.use("calendar", {"do": "add", "title": text[:12], "day": f"{day}", "time": given})
            self.assertTrue(any(e["title"] == text[:12] and e["starts"][:16] == starts for e in calendar.between(self.db, day, day)), text)

    def test_do_that(self):
        """"Do that" after it was done doesn't do it again, on another day."""
        first = self.c.hear("Library tomorrow at nine").text
        self.assertIn("Library", first)
        for text in ("Do that.", "Thank you, Corvus. Do that."):
            self.assertEqual(self.c.hear(text).text, f"That is done already. {first}")
        self.assertEqual(sum("Library" in e["title"] for e in calendar.between(self.db, date.today(), date.today() + timedelta(400))), 1)

    def test_do_that_takes_the_day_said_before(self):
        day = date.today() + timedelta((4 - date.today().weekday() - 1) % 7 + 1)
        for text in ("I need to go to the library on Friday", "Do that."):
            route.said.save(self.db, "you", text)
        box = self.c._begin("Do that.", "local:test")
        box.use("calendar", {"do": "add", "title": "The library", "day": f"{day + timedelta(1)}", "time": "17:00"})
        self.assertEqual([e["starts"] for e in calendar.between(self.db, date.today(), date.today() + timedelta(20)) if e["title"] == "The library"], [f"{day}"])

    def test_agrees(self):
        for text in ("Do that.", "Yeah, put that in", "okay go ahead", "Um, add it to my calendar please"):
            self.assertTrue(plainly.agrees(text), text)
        for text in ("do that tomorrow", "put that window away", "don't do that", "add it to my playlist", "do it again"):
            self.assertFalse(plainly.agrees(text), text)

    def test_any_music_asks_which(self):
        for text in ("play off my music", "Play off anything inside of liner", "play some of my songs"):
            self.assertEqual(self.c.hear(text).text, "Which playlist?", text)
            self.c.waiting = None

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
