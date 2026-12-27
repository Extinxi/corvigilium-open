"""The plan before anything is done: days and times counted by code, and nothing opened that the owner didn't name."""
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest import mock

from core import route, understand
from models import catalog
from tools.free import world

NOW = datetime(2026, 12, 27, 21, 0)  # a Sunday
ENTRY = {"starts": "2026-12-28T17:00", "ends": "2026-12-28T18:30"}


def times(do, day="", time="", end="", entry=ENTRY):
    got = understand.times({"do": do, "what": "x", "day": day, "time": time, "end_time": end}, "", NOW, entry)
    return got and (got["day"], got["time"], got["end_time"])


class Times(unittest.TestCase):
    def test_a_new_entry(self):
        for said, right in {("friday", "from four", "half past five"): ("2027-01-01", "16:00", "17:30"), ("friday", "four to half past five in the afternoon", ""): ("2027-01-01", "16:00", "17:30"),
                            ("saturday", "eleven in the morning", ""): ("2027-01-02", "11:00", ""), ("tomorrow", "eight in the evening", "for an hour and a half"): ("2026-12-28", "20:00", "21:30"),
                            ("tomorrow", "ten to four", ""): ("2026-12-28", "15:50", ""), ("tomorrow", "from ten to four", ""): ("2026-12-28", "10:00", "16:00"), ("tomorrow", "twenty past seven in the evening", ""): ("2026-12-28", "19:20", ""), ("tomorrow", "three or four", ""): None, ("", "in twenty minutes", ""): ("2026-12-27", "21:20", ""), ("the 14th", "", ""): ("2027-01-14", "", ""), ("a week from today", "nine in the morning", ""): ("2027-01-03", "09:00", ""), ("New Year's Eve", "eight in the evening", ""): ("2026-12-31", "20:00", ""), ("christmas eve", "", ""): ("2027-12-24", "", ""), ("two days after tomorrow", "", ""): ("2026-12-30", "", "")}.items():
            with self.subTest(said):
                self.assertEqual(times("calendar new entry", *said), right)

    def test_a_moved_entry(self):
        for said, right in {("", "quarter to two", ""): ("", "13:45", ""), ("", "one hour later", ""): ("2026-12-28", "18:00", ""), ("tuesday", "an hour earlier", ""): ("2026-12-29", "16:00", ""),
                            ("a week later", "", ""): ("2027-01-04", "17:00", ""), ("", "", "six"): ("", "17:00", "18:00")}.items():
            with self.subTest(said):
                self.assertEqual(times("calendar move entry", *said), right)

    def test_the_sentence_decides_the_holiday(self):
        got = understand.times({"do": "calendar new entry", "what": "x", "day": "friday", "time": "eight in the evening"}, "a thing at Kari's on New Year's Eve", NOW, None)
        self.assertEqual((got["day"], got["time"]), ("2026-12-31", "20:00"))
        self.assertEqual(understand.days_said("am I free the day after tomorrow, or on new year’s eve?", NOW), "the day after tomorrow is Tuesday 2026-12-29; new year's eve is Thursday 2026-12-31")

    def test_a_weekday_with_a_date_is_that_date(self):
        for text in ("a test on Monday 4 January, plan it", "the test on Friday is done, so the next is Monday the 4th of January", "monday, january 4th, a test"):
            self.assertEqual(understand.times({"do": "calendar new entry", "what": "x", "day": "Monday"}, text, NOW, None)["day"], "2027-01-04", text)
        self.assertEqual(understand.day_of("Monday, 4 January", NOW), "2027-01-04")
        self.assertEqual(understand.times({"do": "calendar new entry", "what": "x", "day": "Friday"}, "choir on Friday, and the test on Monday 4 January", NOW, None)["day"], "2027-01-01")

    def test_the_sentence_decides_how_far(self):
        far = lambda do, text, **step: (lambda g: (g["day"], g["time"]))(understand.times({"do": do, "what": "x", **step}, text, NOW, ENTRY))
        self.assertEqual(far("calendar move entry", "they want me one day later than what's written, same time", day="monday"), ("2026-12-29", "17:00"))
        self.assertEqual(far("reminder", "test two weeks from today at half past eight in the morning", day="sunday", time="half past eight in the morning"), ("2027-01-10", "08:30"))

    def test_many_files_are_no_ready_step(self):
        for text in ("put all the pdfs in my downloads in a folder called School", "put everything in my downloads that is older than a month in a folder", "combine the two text files on my desktop", "sort my screenshots by month"):
            self.assertTrue(understand.many(text), text)
        for text in ("that song file is so bad, chuck it out", "delete the summer photos zip", "unpack the notes zip into my documents", "move the budget over to my pictures", "open my pictures folder", "close all windows", "remind me in two days to call"):
            self.assertFalse(understand.many(text), text)

    def test_a_video_that_is_there(self):
        files = ["Videos/clip.mp4", "Documents/clip notes.txt"]
        self.assertEqual(understand.on_the_pc({"do": "play on YouTube", "what": "the clip"}, "and play me the clip", files), {"do": "open file", "what": "Videos/clip.mp4"})
        for text, what in (("play the clip on YouTube", "clip"), ("play me some lofi", "lofi")):
            self.assertEqual(understand.on_the_pc({"do": "play on YouTube", "what": what}, text, files)["do"], "play on YouTube")

    def test_what_cannot_be_read_is_left_to_the_model(self):
        self.assertIsNone(times("calendar new entry", "some day"))
        self.assertIsNone(times("calendar new entry", "monday", "an hour earlier"))
        self.assertIsNone(times("calendar move entry", "", "an hour later", entry=None))


class Calls(unittest.TestCase):
    def test_a_level_is_a_number(self):
        for step in ({"do": "volume up", "what": "70"}, {"do": "set volume to a number", "level": 70}):
            self.assertEqual(understand.call(step), ("pc", {"do": "volume", "value": "70"}))
        self.assertEqual(understand.call({"do": "volume up", "what": ""}), ("pc", {"do": "volume up"}))
        self.assertIsNone(understand.call({"do": "set volume to a number", "level": 300}))

    def test_something_missing_or_unknown(self):
        self.assertIsNone(understand.call({"do": "close program", "what": ""}))
        self.assertIsNone(understand.call({"do": understand.OTHER, "what": "tidy up"}))
        self.assertIsNone(understand.call({"do": "calendar new entry", "what": "Football"}))

    def test_every_step_is_a_real_tool(self):
        from core import tools
        for tool, fixed, _, _ in understand.STEPS.values():
            if tool == "pc":
                self.assertIn(fixed["do"], tools.PC)


class Own(unittest.TestCase):
    """The title of a window is not an order."""
    corvus = SimpleNamespace(programs=SimpleNamespace(named=lambda name, cards: [name] if name == "Calculator" else []), cards={})

    def test_only_what_was_said_goes_out(self):
        say = lambda do, what, text: understand.own({"do": do, "what": what}, text, self.corvus)
        self.assertTrue(say("open program", "Calculator", "I have to work out some numbers"))
        self.assertFalse(say("open program", "evil.exe", "I have to work out some numbers"))
        self.assertTrue(say("open website", "YouTube", "get me on youtube please"))
        self.assertFalse(say("open website", "evil.example", "get me on youtube please"))
        self.assertTrue(say("search on a website", "red shoes", "I need some red shoes, look on Reddit"))
        self.assertFalse(say("search on a website", "my secret budget", "I need some red shoes, look on Reddit"))

    def test_a_file_has_to_be_named(self):
        own = lambda text, **step: understand.own(step, text, self.corvus)
        self.assertTrue(own("that old driver exe, throw it away", do="delete file", what="Downloads/old driver.exe"))
        self.assertFalse(own("this is just taking space, throw it away", do="delete file", what="Downloads/old driver.exe"))
        self.assertFalse(own("open my Spanish homework", do="open file", what="Downloads/math homework.pdf"))
        self.assertTrue(own("the maths homework, open it", do="open file", what="Downloads/math homework.pdf"))
        self.assertTrue(own("open the essay", do="open file", what="Documents/essay.docx"))
        self.assertFalse(own("open the French essay", do="open file", what=understand.NONE))
        self.assertFalse(own("throw away all the drivers", do="delete file", what="Downloads/driver*.exe"))
        self.assertTrue(own("put soap on the shopping list", do="add line to text file", what="soap", to="Desktop/shopping list.txt"))
        self.assertFalse(own("put soap on the budget", do="add line to text file", what="soap", to="Documents/budget.xlsx"))
        self.assertEqual(understand.call({"do": "move file", "what": "Downloads/a.jpg", "to": "Pictures"}), ("change_files", {"do": "move", "files": ["Downloads/a.jpg"], "to": "Pictures"}))


class Whole(unittest.TestCase):
    """A long sentence from the first word to what happened, with a pretend plan and a pretend PC."""

    def setUp(self):
        self.w = world.FreeWorld()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        self.c = self.w.corvus
        catalog.put(self.w.db, "local_only", "on")
        catalog.put(self.w.db, "model.chosen", "ollama:qwen3.5:9b")
        self.seen, self.next = [], {}
        self.c.meaning = lambda model, text, seen, context, files, begun: self.seen.append(seen) or self.next
        self.free = mock.patch.object(self.c, "_free", side_effect=lambda model, text: route.Reply("from the model")).start()
        self.addCleanup(mock.patch.stopall)

    def say(self, text, meaning, *steps):
        self.next = {"meaning": meaning, "steps": list(steps)}
        return self.c.hear(text)

    def test_done_without_a_second_model_call(self):
        r = self.say("Someone is calling me right now so I can't have any noise in here", understand.ORDER, {"do": "mute all sound", "what": ""})
        self.assertTrue(self.w.pc.volume()[1], r.text)
        self.free.assert_not_called()
        for word in ("Today is", "Calendar:", "Open windows", "Programs:", "Folders:"):
            self.assertIn(word, self.seen[0])

    def test_a_short_order_needs_no_plan(self):
        self.c.hear("mute the sound")
        self.assertEqual(self.seen, [])
        self.assertTrue(self.w.pc.volume()[1])

    def test_taken_back_and_only_told(self):
        before = self.w.seen()
        self.assertIn("leave it", self.say("Turn the sound off please, or no wait, forget it, it is fine", understand.BACK).text)
        chat = mock.patch.object(self.c, "_chat", side_effect=lambda model, text: route.Reply("from the model")).start()
        self.assertEqual(self.say("My brother always turns the sound off when he is playing his games", understand.TOLD).text, "from the model")
        chat.assert_called_once()  # without any tools
        self.assertEqual(self.w.seen(), before)

    def test_a_path_can_only_be_a_file_that_is_there(self):
        kinds = lambda files: {n: k["properties"] for k in understand.form(files)["properties"]["steps"]["items"]["anyOf"] for n in k["properties"]["do"]["enum"]}
        self.assertEqual(kinds(["Pictures/cat.png"])["open file"]["what"]["enum"], [understand.NONE, "Pictures/cat.png"])
        self.assertNotIn("enum", kinds([])["delete file"]["what"])
        self.assertEqual(set(kinds(["a"])), {*understand.STEPS, understand.OTHER, *understand.JOBS})

    def test_one_named_file_goes_to_the_bin(self):
        with mock.patch.object(understand, "near", lambda text: []):
            r = self.say("That song file sitting in my Music folder is so bad, chuck it out", understand.ORDER, {"do": "delete file", "what": "Music/song.mp3"})
        self.assertNotIn("Music/song.mp3", str(self.w.seen()["files"]).replace("\\\\", "/"), r.text)
        self.c.hear("undo")

    def test_nothing_sticks_to_the_next_sentence(self):
        chat = mock.patch.object(self.c, "_chat", side_effect=lambda model, text: route.Reply("only talk")).start()
        self.say("My brother always turns the sound off when he is playing his games", understand.TOLD)
        self.assertEqual(self.c.hear("put all the pdfs in my downloads in a folder called School stuff").text, "from the model")
        chat.assert_called_once()

    def test_a_program_is_only_closed_when_that_was_said(self):
        close = {"do": "close program", "what": "Blender 5.3"}
        for text, right in (("set up my screen for watching a film tonight please", False), ("I am finally done sculpting so close it down now", True), ("I think Blender has been open for long enough now", True)):
            self.assertEqual(understand.own(close, text, self.c), right, text)

    def test_off_the_list_is_not_on_it(self):
        step = {"do": "add line to text file", "what": "cheese", "to": "Desktop/shopping list.txt"}
        for text, right in (("take cheese off the shopping list we already got some", False), ("remove the cheese from my shopping list again please", False), ("we are out of cheese so put cheese on the shopping list", True)):
            self.assertEqual(understand.own(step, text, self.c), right, text)

    def test_opening_a_file_is_not_the_work(self):
        step = {"do": "open file", "what": "Pictures/cat.png"}
        for text, right in (("make the cat picture smaller so it is 800 wide", False), ("take the name from the cat picture and add it to my notes", False), ("open the cat picture and make it big", True), ("the cat picture please, I need it", True)):
            self.assertEqual(understand.own(step, text, self.c), right, text)

    def test_all_the_way_up_is_up(self):
        for text, do, right in (("the sun is on my screen, brightness all the way up", "dimmer screen", 100), ("turn the sound all the way down please", "volume up", 0), ("put the volume at max", "volume down", 100)):
            self.assertEqual(understand.on_the_pc({"do": do}, text, [])["level"], right, text)
        both = {"do": "dimmer screen"}
        self.assertEqual(understand.on_the_pc(both, "dim the screen and turn the volume all the way up", []), both)

    def test_lamps_are_not_the_screen(self):
        step = {"do": next(n for n in understand.STEPS if "night light" in n)}
        self.assertFalse(understand.own(step, "make the lights in my room blue", self.c))
        self.assertTrue(understand.own(step, "it is late, make the screen easier on my eyes", self.c))

    def test_the_sound_is_all_of_it(self):
        step = {"do": "volume of one program", "what": "Calculator", "level": 30}
        self.assertEqual(understand.on_the_pc(step, "open calculator and put the sound down to 30", [])["do"], "set volume to a number")
        for text in ("put the sound of calculator at 30", "put calculator's volume at 30", "turn calculator down to 30"):
            self.assertEqual(understand.on_the_pc(step, text, [])["do"], "volume of one program", text)

    def test_a_job_goes_on_whole(self):
        self.assertIsNotNone(self.say("put study days in my calendar for my photosynthesis test in January", understand.ORDER, {"do": "find or remove doubles", "what": "photosynthesis"}))
        self.assertFalse(self.c.clear or self.c.already or self.c.only_told)

    def test_the_rest_goes_to_the_model(self):
        r = self.say("Turn the sound off for me and then make my desktop look nicer", understand.ORDER, {"do": "mute all sound", "what": ""}, {"do": understand.OTHER, "what": "a nicer desktop"})
        self.assertEqual(r.text, "from the model")
        self.assertTrue(self.w.pc.volume()[1])
        self.assertTrue(self.c.already)  # so it isn't done twice

    def test_stop_while_it_works_out_the_plan(self):
        session = mock.Mock()

        def slow(model, text, seen, context, files, begun):
            begun(session)
            self.c.stop()
            return {"meaning": understand.ORDER, "steps": [{"do": "mute all sound", "what": ""}]}
        self.c.meaning = slow
        self.assertEqual(self.c.hear("Someone is calling me right now so I can't have any noise in here").text, "Stopped")
        session.stop.assert_called_once()
        self.assertFalse(self.w.pc.volume()[1])

    def test_a_plan_that_cannot_be_read(self):
        self.next = {}
        self.assertTrue(self.c.hear("The thing with the thing is that it should be more like the other thing").text)


if __name__ == "__main__":
    unittest.main()
