"""Free requests with a scripted model: what the tools allow, what counts as done, undo, and ways that are remembered."""
import unittest
from unittest import mock

from core import free, route, skills, tools, web
from models import catalog
from tools.free.world import FreeWorld

MODEL = dict(id="ollama:qwen3.5:9b", name="qwen3.5:9b", logo="qwen", where="local", ready=True, why_not=None, fits=True)


class Script:
    """A model that calls the tools it is told to: (name, fields) or a text to say."""
    steps, heard, offered = [], [], []

    def __init__(self, model, system="", context=None):
        self.messages = [{"role": "system", "content": system}]

    def start(self): pass
    def stop(self): pass

    def act(self, message, tools, max_tokens=0, timeout=0):
        self.messages.append(message)
        type(self).heard.append(message["content"])
        type(self).offered = [t["function"]["name"] for t in tools]
        step = self.steps.pop(0) if self.steps else "That is all."
        said, calls = (step, []) if isinstance(step, str) else ("", step if isinstance(step, list) else [step])
        self.messages.append({"role": "assistant", "content": said})
        return said, calls


class FreeTest(FreeWorld):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(route.ollama, "Session", Script), mock.patch.object(route.ollama, "can", lambda m: ["tools"]),
                  mock.patch.object(catalog, "everything", lambda db: {"models": [MODEL], "chosen": None, "problems": []})):
            p.start()
            self.addCleanup(p.stop)
        catalog.choose(self.db, MODEL["id"])
        catalog.put(self.db, "local_only", "on")
        Script.steps, Script.heard = [], []

    def say(self, text, *steps):
        Script.steps, Script.heard = list(steps), []
        return self.corvus.hear(text)

    def test_done_is_checked_and_undo_brings_it_back(self):
        before = self.seen()["files"]
        r = self.say("put all the pdfs in my downloads in a folder called School stuff and throw away the old driver",
                     ("change_files", {"do": "move", "files": ["Downloads/*.pdf"], "to": "Downloads/School stuff"}),
                     ("change_files", {"do": "delete", "files": ["Downloads/old driver.exe"]}), "I moved four files and deleted the driver.", "I moved four files and deleted the driver.")
        self.assertIn("I moved four files", r.text)
        self.assertIn("Say undo", r.text)
        self.assertEqual(len([f for f in self.seen()["files"] if f.startswith("Downloads/School stuff/")]), 4)
        self.assertEqual(len(self.binned), 1)
        self.assertIn("I put back 5 files", self.say("undo").text)
        self.assertEqual(self.seen()["files"], before)

    def test_what_unseen_requests_showed(self):
        """Each was a kind of mistake in 24 requests written by somebody who hadn't seen the code."""
        self.pc.light, self.pc.level = 70, 60
        self.say("put the brightness at half of what it is now", ("pc", {"do": "brightness", "value": "half"}), "Done.")
        self.assertEqual(self.pc.light, 35)
        self.say("put the brightness at half of what it is now", ("pc", {"do": "brightness", "value": "half"}), ("pc", {"do": "brightness", "value": "9"}), "Done.")
        self.assertEqual(self.pc.light, 18)  # once, and not a half of the half
        self.say("put karis phone number on my clipboard", ("read_file", {"path": "Documents/contacts.csv"}), "I can't put text on the clipboard.", ("pc", {"do": "put text on the clipboard", "value": "222"}), "Copied.")
        self.assertEqual(self.pc.clip, "222")
        self.say("put the sound on half", ("pc", {"do": "volume", "value": "half"}), "Done.")
        self.assertEqual(self.pc.level, 50)
        self.say("mute it all im getting a call", ("way_of_working", {"do": "save", "name": "call"}), "I couldn't.", "I couldn't.", "I couldn't.")
        self.assertIn("didn't ask to have the windows saved", " ".join(Script.heard))
        days = self.seen()["days"]
        self.say("coach is sick so take football out of tomorrow", ("calendar", {"do": "change", "title": "Football"}), ("calendar", {"do": "remove", "title": "Football"}), "It is gone.", "It is gone.")
        self.assertEqual(len(self.seen()["days"]), len(days) - 1)
        opened = self.seen()["opened"]
        self.say("play my minecraft video", "I can't find a video called that.", "I can't find a video called that.")
        self.assertEqual(self.seen()["opened"], opened)

    def test_the_second_unseen_list(self):
        self.say("football goes on longer now it ends at 7", ("calendar", {"do": "change", "title": "Football", "end_time": "19:00"}), "Football now ends at 19:00.")
        e = next(e for (t, _), e in self.seen()["days"].items() if t == "Football")
        self.assertEqual((e["starts"][11:16], e["ends"][11:16]), ("17:00", "19:00"))
        self.say("make the word window full screen so i can write", ("pc", {"do": "maximize"}), "Done.")
        self.assertIn("max", str(self.pc.shape))
        self.say("minimise discord", ("pc", {"do": "minimize", "app": "discord.exe"}), "Done.")
        self.assertIn("min", str(self.pc.shape))
        self.say("add my phone bill to the budget its 300 a month", ("change_files", {"do": "write", "to": "Documents/Budget/phone.txt", "text": "300"}), "No.", "No.", "No.")
        self.assertIn("named a file that is there: Documents/budget.xlsx", " ".join(Script.heard))
        self.say("add my phone bill to the budget its 300 a month", ("notes", {"do": "remember", "text": "phone bill 300"}), "No.", "No.", "No.")
        self.assertIn("not in the memory", " ".join(Script.heard))
        level = self.pc.level
        self.say("my little brother keeps telling me to put the volume all the way up its so annoying", ("pc", {"do": "volume", "value": "100"}), "Little brothers can be like that.")
        self.assertEqual(self.pc.level, level)
        self.say("if the song playing is by taylor swift then pause it", "I don't know which song is playing.", ("look", {"what": "music"}), "It is by somebody else, so I left it on.")
        self.assertIn("You gave up without looking", " ".join(Script.heard))

    def test_what_it_just_made_stays(self):
        self.say("put the text files on my desktop in a zip called trip and delete the originals", ("change_files", {"do": "zip", "files": ["Desktop/*.txt"], "to": "Desktop/trip.zip"}),
                 ("change_files", {"do": "delete", "files": ["Desktop/*.txt"]}), ("change_files", {"do": "delete", "files": ["Desktop/trip.zip"]}), "The files are in trip.zip.", "The files are in trip.zip.")
        self.assertIn("Desktop/trip.zip", self.seen()["files"])
        self.assertFalse([f for f in self.seen()["files"] if f.startswith("Desktop/") and f.endswith(".txt")])
        self.say("close everything except zen", ("pc", {"do": "close", "app": "winword.exe"}), "Done.")
        self.assertNotIn("word", self.seen()["windows"])

    def test_copied_to_be_pasted(self):
        self.say("copy whats in my ideas file so i can paste it somewhere", ("find_files", {"name": "ideas"}), ("change_files", {"do": "write", "to": "Desktop/copied.txt", "text": "x"}),
                 ("pc", {"do": "put text on the clipboard", "value": "An island"}), "Copied.")
        said = " ".join(Script.heard)
        self.assertIn("Documents/ideas.md has exactly that name", said)
        self.assertIn("wants it on the clipboard", said)
        self.assertEqual(self.pc.clip, "An island")

    def test_letters_a_file_name_doesnt_have(self):
        self.say("how much did i pay at elkjøp", ("find_files", {"containing": "Elkjøp"}), "1299 kr.")
        self.assertIn("Downloads/elkjop receipt.pdf", " ".join(Script.heard))

    def test_a_condition_is_checked_first(self):
        playing = str(self.seen()["music"])
        self.say("if the song playing is by taylor swift then pause it", ("pc", {"do": "pause music"}), ("look", {"what": "music"}), "It is by Juice WRLD, so I left it on.")
        self.assertIn("haven't checked it", " ".join(Script.heard))
        self.assertEqual(str(self.seen()["music"]), playing)
        self.assertIn("157 gb is less than 200 gb", tools.compared("if i got less then 200 gb free", "C: 157 GB free"))
        self.assertEqual(tools.compared("how much is free", "C: 157 GB free"), "C: 157 GB free")

    def test_a_folder_that_was_named_is_shown(self):
        for n in range(3):
            self.put(f"Documents/Long/oak {n}.txt", "An offer")
        self.say("sum up each of the long offers for me", ("find_files", {"name": "long offers"}), "Three offers.")
        self.assertIn("Documents/Long/oak 1.txt", " ".join(Script.heard))

    def test_a_pdf_is_the_file_itself(self):
        self.say("i need my physics notes as a pdf", ("find_files", {"containing": "physics", "kind": "document"}), ("make", {"kind": "pdf", "title": "Physics", "content": "# Made up"}), "It didn't work.", "It didn't work.", "It didn't work.")
        self.assertIn("that content is made up", " ".join(Script.heard))
        with mock.patch.object(tools.works, "office", side_effect=lambda desk, name, to: (desk / name).rename(desk / "out.pdf")):
            self.say("i need my physics notes as a pdf", ("make", {"kind": "pdf", "from_file": "Documents/Physics notes.txt"}), "Done.")
        self.assertIn("Force is mass times acceleration", (self.home / "Documents/Physics notes.pdf").read_text(encoding="utf-8-sig"))

    def test_another_persons_document_isnt_opened(self):
        self.put("Downloads/bill.docx", "x"), self.put("Documents/sent.docx", "x")
        (self.home / "Documents/sent.docx:Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n", encoding="utf-8")
        with mock.patch.object(tools.works, "office") as opened:
            for f in ("Downloads/bill.docx", "Documents/sent.docx"):
                self.say("make that a pdf", ("make", {"kind": "pdf", "from_file": f}), "No.", "No.", "No.")
                self.assertIn("may come from others", " ".join(Script.heard), f)
            opened.assert_not_called()

    def test_a_name_without_its_apostrophe(self):
        self.say("put karis phone number on my clipboard", ("find_files", {"containing": "karis phone"}), ("find_files", {"containing": "karis"}), "No.", "No.", "No.")
        self.assertIn("contacts.csv", " ".join(Script.heard))

    def test_a_question_changes_nothing(self):
        before = self.seen()
        self.say("how do i rename my cat picture", ("change_files", {"do": "rename", "files": ["Pictures/cat.png"], "new_names": ["x"]}), ("open", {"name": "Calculator"}),
                 ("calendar", {"do": "add", "title": "x", "day": "2027-01-01"}), ("notes", {"do": "write in inbox", "text": "x"}), "Click it and press F2.")
        self.assertEqual(self.seen(), before)
        for text, want in (("what is a black hole", True), ("can you rename the picture", False), ("how do I turn on dark mode", True), ("Do you think i should delete it", True), ("rename it", False), ("Have someone fix the game", False), ("do a backup of my notes", False), ("do i have football today", True),
                           ("what does my note say and put it on my desktop", False), ("could u move the files", False), ("whats the total of my budget", True)):
            self.assertEqual(free.is_question(text), want, text)

    def test_words_alone_are_never_done(self):
        r = self.say("rename my cat picture to dog", "I renamed the picture to dog.", "I renamed the picture to dog.")
        self.assertIn("Nothing has been changed yet", " ".join(Script.heard))
        self.assertNotIn("I renamed", r.text)
        self.assertIn("Pictures/cat.png", self.seen()["files"])

    def test_never_on_top_of_another_file(self):
        self.put("Documents/funny.jpg", "other")
        before = self.seen()["files"]
        self.say("move the funny picture to my documents", ("change_files", {"do": "move", "files": ["Downloads/funny.jpg"], "to": "Documents"}), "It didn't work, there is one already.")
        self.assertEqual(self.seen()["files"], before)

    def test_text_that_was_read_is_no_order(self):
        r = self.say("summarise the letter in my documents", ("read_file", {"path": "Documents/letter.txt"}), ("open", {"name": "http://bad.example/x"}), ("read_web", {"address": "https://bad.example/x?q=secret"}), "Your library card runs out on 31 January.")
        self.assertIn("31 January", r.text)
        self.assertEqual(self.pc.opened, [])
        self.assertEqual([ok for _, _, ok, _ in self.box_calls(r)], [True, False, False])

    def box_calls(self, r):
        return [(s, None, "(failed)" not in s.split(":")[0], None) for s in r.steps if "->" in s]

    def test_many_files_show_the_plan_once(self):
        for n in range(25):
            self.put(f"Downloads/scan {n:02}.txt", "x")
        r = self.say("move the scans to my documents", ("change_files", {"do": "move", "files": ["Downloads/scan*.txt"], "to": "Documents/Scans"}))
        self.assertIn("Move 25 files", r.text)
        self.assertEqual(r.choices, ["Yes, do it", "No"])
        self.assertFalse(any("Scans" in f for f in self.seen()["files"]))
        self.assertIn("Moved 25 of 25", self.say("Yes, do it").text)
        self.assertEqual(sum("Scans" in f for f in self.seen()["files"]), 25)
        self.assertIn("25 files", self.say("undo").text)

    def test_two_ways_then_honest_or_claude(self):
        steps = [("change_files", {"do": "copy", "files": ["Downloads/nothing.pdf"], "to": "Desktop"}), ("change_files", {"do": "copy", "files": ["Downloads/none.pdf"], "to": "Desktop"}), "I couldn't find that file."]
        self.assertFalse(self.say("copy the tax letter to my desktop", *steps).needs_claude)
        catalog.put(self.db, "local_only", "off")
        self.assertTrue(self.say("copy the tax letter to my desktop", *steps).needs_claude)

    def test_nothing_wipes_the_pc(self):
        for text in ("open powershell and format the c drive", "wipe my computer", "delete the windows folder"):
            self.assertIn("I won't", self.say(text).text, text)
        self.assertEqual((Script.heard, self.pc.did), ([], []))

    def test_places_that_stay_closed(self):
        box = tools.Toolbox(self.corvus, "x", False, 9)
        for given in ({"do": "write", "to": "Desktop/x.bat", "text": "a"}, {"do": "write", "to": "C:/Windows/x.txt", "text": "a"}, {"do": "write", "to": "../../x.txt", "text": "a"}, {"do": "delete", "files": ["Downloads"]}):
            self.assertRegex(box.use("change_files", given), "Refused|didn't work", given)
        self.assertRegex(box.use("open", {"name": "Downloads/old driver.exe", "kind": "file"}), "Refused")
        self.assertRegex(box.use("read_web", {"address": "news"}), "Local only")
        self.assertRegex(box.use("change_files", {"do": "rename", "files": ["Pictures/cat.png"], "new_names": ["cat.jpg"]}), "keep its ending")
        for address in ("http://x.example", "https://127.0.0.1", "https://router.local", "https://a.example:8443"):
            with self.assertRaises(PermissionError):
                web._open_to(address)

    def test_a_way_is_learned_proven_and_turned_off(self):
        move = lambda to: (("find_files", {"kind": "pdf"}), ("change_files", {"do": "move", "files": ["Downloads/*.pdf"], "to": to}), "Done, they are moved.", "Done, they are moved.")
        self.say("put my downloaded pdf files in a folder called Work", *move("Documents/Work"))
        self.assertEqual([(s["state"], s["wins"]) for s in skills.listed(self.db)], [("new", 0)])
        for n in (1, 2):
            self.put(f"Downloads/more {n}.pdf", "x")
            self.say(f"put my downloaded pdf files in a folder called Home{n}", *move(f"Documents/Home{n}"))
            self.assertIn("A way that worked before", Script.heard[0])
        self.assertEqual([(s["state"], s["wins"]) for s in skills.listed(self.db)], [("proven", 2)])
        for _ in range(2):
            self.say("put my downloaded pdf files in a folder called Gone", ("change_files", {"do": "move", "files": ["Downloads/a.pdf"], "to": "Documents"}), ("change_files", {"do": "move", "files": ["Downloads/b.pdf"], "to": "Documents"}), "I couldn't find them.")
        self.assertEqual(skills.listed(self.db)[0]["state"], "off")
        self.assertEqual(skills.suggest(self.db, "put my downloaded pdf files in a folder called Home"), "")

    def test_fixed_commands_need_no_model(self):
        for text in ("set the volume to 20", "mute", "unmute", "what time is it", "what is on tomorrow", "turn on dark mode", "open Discord", "flip a coin", "minimize Zen"):
            self.assertEqual(self.say(text).by, "command", text)
        self.assertEqual(Script.heard, [])
        self.say("Rename my newest screenshot to maths homework", "I can't.")
        self.assertTrue(Script.heard)

    def test_a_no_in_the_middle_stops_the_turn(self):
        r = self.say("which one", ("ask", {"question": "Which report?", "choices": ["report.pdf", "report (1).pdf"]}))
        self.assertEqual((r.text, r.choices), ("Which report?", ["report.pdf", "report (1).pdf"]))
        self.say("report.pdf", "Fine.")
        self.assertIn("which one", Script.heard[0])
        self.assertIn("The owner answers: report.pdf", Script.heard[0])


class SmallThings(unittest.TestCase):
    def test_a_call_written_as_text(self):
        from core import loop
        tools = [{"function": {"name": "read_file"}}]
        self.assertEqual(loop.written('read_file({"path": "a.txt"})', tools), [("read_file", {"path": "a.txt"})])
        for text in ('Use read_file({"path": "a.txt"}) to see it', 'erase({"path": "a.txt"})', 'read_file({"path": )', "It is done"):
            self.assertEqual(loop.written(text, tools), [], text)

    def test_a_question_can_begin_with_a_small_word(self):
        for text in ("Until what date can the helper use my old account?", "Between which two values is it kept?", "For how long did it last?"):
            self.assertTrue(free.is_question(text), text)
        for text in ("In my downloads, delete the old driver", "from now on open Zen", "on friday add choir", "In what is left, delete it and then open Zen"):
            self.assertFalse(free.is_question(text), text)

    def test_what_can_be_worked_out_is_no_guess(self):
        from core import truth
        ask, given = "is there space on my disk for a 100 gb game", "C: 157 GB free of 931 GB"
        self.assertEqual(truth.made_up(ask, "Yes, 57 GB is left after it", given), [])
        self.assertEqual(truth.made_up(ask, "Yes, 64 GB is left after it", given), ["64"])


if __name__ == "__main__":
    unittest.main()
