"""Everyday jobs: ways of working, "where was I?", studying from own notes, and files that are there twice. Each with three ways of saying it."""
import dataclasses
import shutil
import unittest
from datetime import date, timedelta
from unittest import mock

from core import calendar, registry, skills, study, tools, ways
from tests.test_route import RouteWorld
from tools.free.world import PC, FreeWorld
from apps.control import Control
from apps import run

NOTE = "# Volcanoes\n\nMagma is melted rock under the ground. When it reaches the surface it is called lava. The Pacific Ring of Fire holds about 75 percent of the volcanoes in the world. A shield volcano has gentle slopes.\n"
GOOD = {"cards": [{"question": "What is magma?", "answer": "melted rock under the ground", "quote": "Magma is melted rock under the ground"},
                  {"question": "How many percent of the volcanoes are in the Ring of Fire?", "answer": "75 percent", "quote": "holds about 75 percent of the volcanoes in the world"},
                  {"question": "What is melted rock called on the surface?", "answer": "lava", "quote": "When it reaches the surface it is called lava"},
                  {"question": "How tall is Etna?", "answer": "3,357 metres", "quote": "Mount Etna is 3,357 metres tall"}]}


class Everyday(RouteWorld):
    def setUp(self):
        super().setUp()
        self.home = tools.paths.personal()["Documents"].parent
        self.pc = PC(self.home)
        self.corvus.programs = run.Programs(self.pc)
        self.corvus.control = Control(self.corvus.programs, None, lambda w: None, self.pc)
        self.answers = []
        p = mock.patch.object(self.corvus, "_tutor", lambda rules, words, form: self.answers.pop(0))
        p.start()
        self.addCleanup(p.stop)

    def how(self):
        return sorted(self.pc.there), dict(self.pc.shape), self.pc.level, self.pc.still()


class WaysTest(Everyday):
    def test_three_ways_of_saying_it_and_back(self):
        for words in ("I'm doing homework", "homework time", "Start homework mode"):
            self.pc.__init__(self.home)
            before = self.how()
            r = self.say(words)
            self.assertIn("Ready for homework", r.text, words)
            self.assertIn("obsidian", self.pc.there)
            self.assertEqual((self.pc.shape["zen"], self.pc.shape["obsidian"], self.pc.level, self.pc.still()), ("left", "right", 25, True))
            for undo in ("put it back", "undo"):
                self.say(words) if undo == "undo" else None
                self.assertIn("back as it was", self.say(undo).text, (words, undo))
                shape = {w: s for w, s in self.pc.shape.items() if w in self.pc.there}
                self.assertEqual((sorted(self.pc.there), shape, self.pc.level, self.pc.still()), before)

    def test_movie_and_roblox(self):
        for words, name in (("let's watch a movie", "movie"), ("movie time", "movie"), ("I'm watching a film", "movie"), ("Roblox time", "roblox"), ("switch to roblox mode", "roblox"), ("get everything ready for roblox", "roblox")):
            self.assertIn(f"Ready for {name}", self.say(words).text, words)
        self.say("open roblox studio")
        self.assertIsNone(ways.asked(self.db, "open Roblox Studio"))
        self.say("put it back")
        for other in ("I'm doing the dishes", "save this file as essay.docx", "homework", "what is movie time?", "put it back"):
            self.assertIsNone(ways.asked(self.db, other), other)

    def test_save_ones_own(self):
        self.pc.shape["blender 5.3"] = "maximized"
        self.pc.shape["discord"] = "minimized"
        self.pc.level = 33
        for words in ("save this as modelling", "remember this setup as modelling", "keep this layout as modelling"):
            r = self.say(words)
            self.assertIn("Saved as modelling", r.text, words)
            self.assertNotIn("Discord", r.text)
        self.pc.there.pop("blender 5.3")
        self.pc.level = 80
        self.assertIn("Ready for modelling", self.say("modelling time").text)
        self.assertEqual((self.pc.shape["blender 5.3"], self.pc.level), ("maximized", 33))
        self.say("put it back")
        self.assertNotIn("blender 5.3", self.pc.there)
        self.say("save this as gaming")
        self.assertIn("isn't saved any more", self.say("undo").text)
        self.assertNotIn("gaming", ways.saved(self.db))

    def test_the_tool(self):
        self.assertIn("Ready for homework", self.say("get my desk set for the school stuff", ("way_of_working", {"do": "start", "name": "homework"})).text)
        box = tools.Toolbox(self.corvus, "how do I start homework mode?", True, 3, "ollama:x")
        self.assertIn("stay as they are", box.use("way_of_working", {"do": "start", "name": "homework"}))


class WhereTest(Everyday):
    def test_three_ways(self):
        code = self.main / "PROJECTS/castle"
        (code / "node_modules").mkdir(parents=True)
        (code / "node_modules/x.md").write_text("no")
        (code / "run.py").write_text("print(1)")
        (code / "plan.md").write_text("plan")
        self.note("Hub", "Castle.md", "# Castle\n\n## Next\n- Build the gate\n")
        registry.edit(lambda d: registry.add(d, "Castle", "Hub", "apps", code="PROJECTS/castle", status_note="Castle.md"))
        for words in ("Where was I?", "where was I with Castle", "pick up where I left off with the castle"):
            self.pc.opened.clear()
            r = self.say(words)
            self.assertIn("Next: Build the gate", r.text, words)
            self.assertNotIn("x.md", r.text)
            self.assertTrue(any(o.startswith("obsidian://open?vault=Hub&file=Castle.md") for o in self.pc.opened), self.pc.opened)
            self.assertTrue(any(o.endswith("plan.md") for o in self.pc.opened))
            self.assertFalse(any(o.endswith(".py") for o in self.pc.opened))  # opening it would run it


class StudyTest(Everyday):
    def setUp(self):
        super().setUp()
        self.note("School", "Geography/Volcanoes.md", NOTE)
        self.sync()

    def test_a_quiz(self):
        for words in ("quiz me on volcanoes", "test me about my volcanoes notes", "give me a quick quiz on volcanoes"):
            self.db.execute("DELETE FROM flash")
            self.answers = [GOOD]
            r = self.say(words)
            self.assertIn("What is magma?", r.text, words)
            self.say("stop")
        self.assertEqual(self.db.execute("SELECT count(*) FROM flash").fetchone()[0], 3)  # the one about Etna isn't in the note
        self.say("quiz me on volcanoes")
        self.answers = [{"right": True, "why": "Yes"}]
        self.assertTrue(self.say("rock that melted, underground").text.startswith("Right."))
        r = self.say("I don't know")
        self.assertIn("The answer is: 75 percent", r.text)
        r = self.say("Lava!")
        self.assertIn("Ring of Fire", r.text)  # the wrong one once more
        r = self.say("75 percent")
        self.assertIn("2 right, 1 to repeat", r.text)
        rows = {x["question"][:7]: x for x in self.db.execute("SELECT * FROM flash")}
        # a new question or an order is no answer to a card
        for words, leaves in (("How large must the thumbnails for a game be?", True), ("When does my passport expire", True), ("open YouTube", True), ("which is the lava", False), ("rock that melted", False),
                              ("When the cell divides into two identical cells.", False), ("Add the two numbers together", False), ("Open the stomata so CO2 gets in", False), ("Start a chain reaction", False),
                              ("Has a nucleus and a membrane", False), ("Where the river meets the sea", False), ("Set the equation equal to zero", False), ("What is my dentist's name, and when is my next appointment?", True),
                              ("Which football team did I say I support?", True), ("remind me to call at five", True), ("turn down the volume", True), ("How many people live there", False)):
            self.assertEqual(self.corvus._leaves_quiz(words), leaves, words)
        today = date.today()
        self.assertEqual((rows["How man"]["due"], rows["How man"]["wrong"]), ((today + timedelta(1)).isoformat(), 1))

    def test_growing_intervals(self):
        self.answers = [GOOD]
        self.say("make flashcards about volcanoes")
        day, seen = date.today(), []
        for _ in range(6):
            card = study.get(self.db, 1)
            seen.append((study.mark(self.db, card, True, day) - day).days)
            day += timedelta(days=seen[-1])
        self.assertEqual(seen, [1, 3, 7, 16, 35, 80])
        self.assertEqual((study.mark(self.db, study.get(self.db, 1), False, day) - day).days, 1)
        self.assertEqual((study.mark(self.db, study.get(self.db, 1), True, day + timedelta(1)) - day).days, 2)

    def test_cards_and_undo(self):
        for words in ("make flashcards about volcanoes", "create some flash cards from my volcanoes notes", "write quiz cards on volcanoes"):
            self.answers = [GOOD]
            self.assertIn("I made 3 new cards", self.say(words).text, words)
            self.assertIn("removed 3", self.say("undo").text)
            self.assertEqual(study.pick(self.db, date.today()), [])
            self.db.execute("DELETE FROM flash")

    def test_repeat(self):
        for words in ("what should I repeat today?", "review my flashcards", "repeat what I got wrong"):
            self.assertIn("no cards yet", self.say(words).text)

    def test_a_plan_before_a_test(self):
        test = date.today() + timedelta(days=9)
        r = self.corvus.study("plan", "volcanoes", test.isoformat())
        self.assertIn("In the calendar before the test", r.text)
        mine = [e for e in calendar.between(self.db, date.today(), test) if e["title"].startswith("Volcanoes")]
        self.assertEqual(len(mine), 4)
        self.assertIn("took the 4 study days", self.say("undo").text)
        self.assertFalse([e for e in calendar.between(self.db, date.today(), test) if e["title"].startswith("Volcanoes")])


class DoublesTest(FreeWorld):
    def test_only_the_same_content(self):
        d = self.home / "Downloads"
        (d / "trip.jpg").write_bytes(b"a" * 5000)
        shutil.copy(d / "trip.jpg", d / "trip (1).jpg")
        (d / "other.jpg").write_bytes(b"b" * 5000)
        box = tools.Toolbox(self.corvus, "remove duplicates in my downloads", False, 3, "ollama:x")
        r = box.use("look", {"what": "duplicate files", "folder": "Downloads"})
        self.assertIn("keep Downloads/trip.jpg | the same: Downloads/trip (1).jpg", r.replace("\\", "/"))
        self.assertNotIn("other.jpg", r)

    def test_one_of_each_stays(self):
        d = self.home / "Downloads"
        (d / "trip.jpg").write_bytes(b"a" * 5000)
        shutil.copy(d / "trip.jpg", d / "trip (1).jpg")
        box = tools.Toolbox(self.corvus, "clean out files i have twice in downloads", False, 3, "ollama:x")
        r = box.use("change_files", {"do": "delete", "files": ["Downloads/trip.jpg", "Downloads/trip (1).jpg"]})
        self.assertIn("nothing was deleted", r)
        self.assertTrue((d / "trip.jpg").exists() and (d / "trip (1).jpg").exists())
        self.assertIn("Recycle Bin", box.use("change_files", {"do": "delete", "files": ["Downloads/trip (1).jpg"]}))
        self.assertTrue((d / "trip.jpg").exists())
        self.assertNotIn("nothing was deleted", tools.Toolbox(self.corvus, "delete the copy of my trip", False, 3, "ollama:x").use("change_files", {"do": "delete", "files": ["Downloads/trip.jpg"]}))

    def test_what_is_missing_is_not_made_up(self):
        goal = "filing the club papers from Downloads\nIt is finished when: Documents/Club holds both the club minutes and the signed contract"
        contract = {"do": "write", "to": "Documents/Club/contract.txt", "text": "Signed."}
        self.assertIn("can't be made up", tools.Toolbox(self.corvus, goal, False, 3, "ollama:x").use("change_files", contract))
        self.assertFalse((self.home / "Documents/Club/contract.txt").exists())
        for words in ("move my papers and write a list of them", "make a contract", "write down what the club said", "sort the club papers and make an overview"):
            self.assertFalse(tools.Toolbox(self.corvus, words, False, 3, "ollama:x")._only_gathers(), words)

    def test_the_odd_one_is_asked_about_once(self):
        d = self.home / "Downloads"
        for n in ("receipt bus", "receipt books", "recipe soup"):
            (d / f"{n}.txt").write_text(n)
        box = tools.Toolbox(self.corvus, "put my receipts from Downloads in Documents/Receipts", False, 3, "ollama:x")
        files = [f"Downloads/{n}.txt" for n in ("receipt bus", "receipt books", "recipe soup")]
        r = box.use("change_files", {"do": "move", "files": files, "to": "Documents/Receipts"})
        self.assertIn("recipe soup.txt", r)
        self.assertTrue((d / "receipt bus.txt").exists())
        self.assertIn("Moved 2 of 2", box.use("change_files", {"do": "move", "files": files[:2], "to": "Documents/Receipts"}))
        self.assertTrue((d / "recipe soup.txt").exists())

    def test_an_address_without_its_beginning_is_opened_and_an_empty_page_points_to_the_browser(self):
        from core import web
        self.addCleanup(setattr, web, "read", web.read)
        asked = []
        web.read = lambda what, db: asked.append(what) or "Reading list. Next page"
        box = tools.Toolbox(self.corvus, "which books are on library.example/reading? It has two pages", True, 3, "claude:x")
        self.assertIn("use_website", box.use("read_web", {"address": "library.example/reading", "question": "books"}))
        self.assertEqual(asked, ["https://library.example/reading"])

    def test_nothing_is_deleted_or_made_unasked(self):
        d = self.home / "Downloads"
        (d / "notes.txt").write_text("a")
        use = lambda said_, **given: tools.Toolbox(self.corvus, said_, False, 3, "ollama:x").use("change_files", given)
        self.assertIn("didn't ask to have anything deleted", use("unpack the notes into my documents", do="delete", files=["Downloads/notes.txt"]))
        self.assertIn("isn't done by making a file", use("print my essay", do="write", to="Desktop/essay.txt", text="x"))
        self.assertTrue((d / "notes.txt").exists())
        self.assertFalse((self.home / "Desktop/essay.txt").exists())
        self.assertIn("Recycle Bin", use("get rid of the notes in downloads", do="delete", files=["Downloads/notes.txt"]))

    def test_a_search_says_which_pages(self):
        found = "KeyOne keyboard review: https://a.example/k1\nCheap flights: https://b.example/f\n\nKeyOne costs 899 kr"
        self.assertEqual(tools._pages(found, "The KeyOne keyboard costs 899 kr"), ["https://a.example/k1"])
        self.assertEqual(tools._pages("no list here", "x"), [])

    def test_a_fault_in_a_tool_is_an_answer(self):
        box = tools.Toolbox(self.corvus, "look at my disk", True, 3, "ollama:x")
        box.all["look"] = dataclasses.replace(box.all["look"], run=mock.Mock(side_effect=AttributeError("x")))
        with mock.patch("traceback.print_exc"):
            self.assertIn("a fault in the tool look", box.use("look", {"what": "disk space"}))
        self.assertTrue(box.failed())

    def test_a_quiz_only_when_asked_for(self):
        """This question started a quiz, which then took the next twelve questions as answers."""
        words = "What should Claude still ask me about the garden project even though it decides on its own?"
        self.assertEqual(skills.ready(words), "")
        box = tools.Toolbox(self.corvus, words, True, 0)
        with self.assertRaises(PermissionError):
            box.study("quiz", "garden")
        for words in ("can you check how much i know about photosynthesis from my notes", "ask me some questions about photosynthesis so i can practise", "i want to practise photosynthesis, one question at a time",
                      "physics exam on 4 January, spread out the reading for me", "what should I repeat today", "ask me about the French revolution", "drill me on the Spanish verbs", "examine me on biology", "help me memorise the capitals"):
            self.assertTrue(study.ASKED.search(words), words)

    def test_another_way_of_saying_it_gets_the_tool(self):
        for words, tool in (("can you check how much i know about photosynthesis from my notes", "do=quiz"), ("ask me some questions about photosynthesis so i can practise", "do=quiz"),
                            ("physics exam on 4 January, spread out the reading for me", "do=plan before test"), ("my downloads has doubles, keep one of each", "duplicate files"),
                            ("can you store this window setup and call it sculpting", "do=save"), ("everything is lagging, whats eating my pc", "programs and memory"), ("what takes up all the room on my drive", "folder sizes")):
            self.assertIn(tool, skills.ready(words), words)
        self.assertIn("do=start", skills.ready("set up my screen for watching a film tonight"))
        self.assertIn("whole reply", skills.ready("write an answer to this mail that says yes i can come"))
        self.assertIsNone(self.corvus._calendar("put study days in my calendar for my physics test the 4. of January"))
        self.assertEqual(skills.ready_tool("i want to practise photosynthesis, one question at a time")[0], "study")
        self.assertEqual(skills.ready_tool("remind me what i did last on Castle and whats next")[0], "way_of_working")
        self.assertEqual(skills.ready_tool("reply to this mail")[0], "")
        for words in ("who wrote Hamlet", "open Steam", "what is on my calendar on Friday", "send Jonas a message", "make a new note about cars"):
            self.assertEqual(skills.ready(words), "", words)


if __name__ == "__main__":
    unittest.main()
