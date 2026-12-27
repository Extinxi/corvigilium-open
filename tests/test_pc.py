import os
import unittest
from pathlib import Path
from unittest import mock

from apps import cards, pc
from apps.control import Control
from core import memory, tools, route
from models import catalog
from tests.test_control import ControlWorld, Thing
from tests.test_route import MODELS, FakeSession


class Machine:
    def __init__(self, home):
        self.home, self.level, self.quiet, self.done, self.now, self.exe = home, 40, False, [], {}, {}
        self.clip, self.can_write, self.found = "", True, []

    def volume(self):
        return self.level, self.quiet

    def set_volume(self, n):
        self.level = n

    def mute(self, on):
        self.quiet = on

    def windows(self):
        return list(self.now)

    def state(self, w):
        return self.now[w]

    def arrange(self, w, how):
        self.now[w] = how

    def middle(self, w):
        return {"left": 0.25, "right": 0.75}.get(self.now[w], 0.5)

    def program(self, w):
        return self.exe.get(w, "notes.exe")

    def folders(self):
        return {n: self.home / n for n in ("desktop", "documents", "downloads", "pictures", "music", "videos")} | {"home": self.home}

    def search(self, words, under):
        return [p for p in under.rglob("*") if all(w.casefold() in p.name.casefold() for w in words)]

    def writable(self):
        return self.can_write

    def write(self, text):
        self.done.append(("write", text))
        return True

    def clipboard(self):
        return self.clip

    def copy(self, text):
        self.clip = text

    def picture(self):
        return b"PNG"

    def __getattr__(self, name):
        return lambda *a: self.done.append((name, *a)) or True


class PCWorld(ControlWorld):
    def setUp(self):
        super().setUp()
        self.home = Path(self.dir.name).resolve() / "me"
        for n in ("desktop", "documents", "downloads", "pictures"):
            (self.home / n).mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"CORVIGILIUM_PERSONAL": str(self.home)})  # never the real folders of whoever runs this
        env.start()
        self.addCleanup(env.stop)
        self.machine = Machine(self.home)
        self.pc.titles = {}
        self.corvus.control = Control(self.corvus.programs, self.media, lambda w: self.window, self.machine)
        self.window.controls = lambda: self.controls
        self.controls = []

    def tool(self, name, **given):
        """What a model gets back when it calls this tool."""
        return tools.Toolbox(self.corvus, "x", False, 1).use(name, given)


class EverydayTest(PCWorld):
    def test_numbers_and_times(self):
        self.assertEqual([pc.number(x) for x in ("50", "fifty percent", "twenty-five", "half", "30%", "lots", "")], [50, 50, 25, 50, 30, None, None])
        self.assertEqual([pc.seconds(x) for x in ("10 minutes", "an hour and a half", "half an hour", "one hour and twenty minutes", "a minute", "2 days", "zero minutes")],
                         [600, 5400, 1800, 4800, 60, None, None])

    def test_sound(self):
        self.assertEqual([self.say(x).text for x in ("Turn up the volume", "set the volume to twenty percent", "mute", "what is the volume", "unmute", "volume 300")],
                         ["The volume is 50", "The volume is 20", "The sound is off", "The volume is 20, and the sound is off", "The sound is on, at 20", "Say a number from 0 to 100"])

    def test_windows(self):
        self.pc.open.add("zen-id")
        self.machine.now = {"zen-id": "normal", "x": "maximized"}
        self.pc.titles = {"zen-id": "Home — Zen", "x": "Notes"}
        self.pc.exists = lambda w: w in self.machine.now
        self.assertEqual(self.say("minimize Zen").text, "Zen is minimized")
        self.assertEqual(self.say("put Zen on the left").text, "Zen is on the left")
        self.assertIn("don't see an open window", self.tool("pc", do="minimize", app="Photoshop"))
        self.say("show the desktop")
        self.assertEqual(set(self.machine.now.values()), {"minimized"})
        self.say("undo")
        self.assertEqual(set(self.machine.now.values()), {"normal"})
        self.machine.exe["zen-id"] = "powershell.exe"
        self.assertIn("close it yourself", self.say("close this window").text)

    def test_what_stops_the_pc_needs_a_click(self):
        with mock.patch.object(pc.threading, "Timer") as timer:
            for sentence in ("shut down the pc", "restart the pc", "empty the recycle bin"):
                r = self.say(sentence)
                self.assertTrue(r.ask, sentence)
                self.assertEqual(self.say("yes").text, "This one needs a click")
                self.say("no")
            self.assertTrue(self.say("go to sleep").ask)
            self.assertEqual(timer.call_count, 0)
            self.assertEqual(self.say("yes").text, "Good night")
        self.assertEqual(self.machine.done, [])
        self.say("lock the pc")
        self.assertEqual(self.machine.done, [("lock",)])

    def test_settings_and_folders(self):
        self.say("open the bluetooth settings")
        self.assertIn("don't know a settings page", self.say("open the banana settings").text)
        self.say("open downloads")
        self.say("open my documents folder")
        self.assertEqual(self.machine.done, [("open_address", "ms-settings:bluetooth"), ("open_path", self.home / "downloads"), ("open_path", self.home / "documents")])

    def test_timer(self):
        self.corvus.control.tell_later = self.told.append
        with mock.patch.object(pc.threading, "Timer") as timer:
            self.assertEqual(self.say("set a timer for ten minutes").text, "The timer is set for 10 minutes")
            self.assertRegex(self.say("how long is left").text, "10 minutes left|9 minutes and 59 seconds left")
            timer.call_args[0][1]()
            self.assertEqual(self.told, ["The timer for 10 minutes is done"])
        self.assertEqual(self.say("how long is left").text, "No timer is running")

    def test_numbers_and_times(self):
        self.assertEqual([pc.number(n) for n in ("fifty percent", "twelve", "fire", "to")], [50, 12, None, None])  # "fire" and "to" were numbers in Norwegian
        self.assertEqual([pc.seconds(t) for t in ("ten minutes", "an hour and twenty minutes", "half an hour", "an hour and a half", "thirty seconds")], [600, 4800, 1800, 5400, 30])

    def test_help_and_every_command_has_code(self):
        self.assertEqual(self.say("what can you do").show, {"page": "commands"})
        for a in self.corvus.cards["apps"]:
            for c in a["commands"]:
                if a["id"] not in ("any", "ollama"):
                    self.assertTrue(hasattr(self.corvus.control, f"_{a['id']}_{c['id']}"), c["id"])
                for s in c["say"]:  # each sentence has to lead to its own command
                    if a["id"] != "ollama" and c["id"] != "open_site":  # "open x.com" goes through "open {app}"
                        m = cards.find(cards.SLOT.sub("banana", s), self.corvus.cards, tested_only=False)
                        self.assertEqual((m.app, m.command), (a["id"], c["id"]), s)


class FileTest(PCWorld):
    def test_find_open_and_programs_only_shown(self):
        a = self.home / "documents/Physics report.pdf"
        a.write_text("x")
        (self.home / "documents/setup tool.exe").write_text("x")
        self.assertEqual(self.say("open the file physics report.pdf").text, "Opened Physics report.pdf")
        self.assertIn("only show it", self.say("open the file setup tool.exe").text)
        self.assertEqual(self.machine.done, [("open_path", a), ("show_in_folder", self.home / "documents/setup tool.exe")])
        (self.home / "documents/id_rsa").write_text("key")
        self.assertIn("Refused", self.tool("read_file", path="Documents/id_rsa"))

    def test_move_rename_and_back(self):
        a = self.home / "downloads/cat.png"
        a.write_text("x")
        r = self.say("move the file cat.png to pictures")
        self.assertIn("to pictures?", r.text)
        self.assertTrue(a.exists())
        self.assertEqual(self.say("yes").text, "Moved it to pictures")
        self.assertEqual(self.say("undo").text, "Moved it to downloads")
        self.assertTrue(a.exists())
        self.say("rename the file cat.png to ../../dog")
        self.say("yes")
        self.assertTrue((self.home / "downloads/dog.png").exists())

    def test_delete_goes_to_the_bin_and_asks_which(self):
        for n in ("old one.txt", "old two.txt"):
            (self.home / "documents" / n).write_text("x")
        r = self.say("delete the file old one.txt")
        self.assertIn("in the Recycle Bin?", r.text)
        gone = []
        with mock.patch.dict("sys.modules", {"apps.box": mock.Mock(recycle=gone.append)}):
            self.say("yes")
        self.assertEqual(len(gone), 1)
        outside = Path(self.dir.name).resolve() / "secret.txt"
        outside.write_text("x")
        self.assertIn("outside", self.corvus.control._pc_move_exact(str(outside), str(self.home / "x")).say)

    def test_new_folder(self):
        self.assertIn("is there", self.tool("change_files", do="make folder", to="documents/Trip 2027"))
        self.assertTrue((self.home / "documents/Trip 2027").is_dir())


class HandsTest(PCWorld):
    def setUp(self):
        super().setUp()
        self.machine.now = {"w": "normal"}
        self.pc.titles = {"w": "Letter"}
        self.pc.exists = lambda w: True
        self.pressed = []

    def button(self, name):
        return ("button", Thing(name, press=lambda: self.pressed.append(name)))

    def test_typing(self):
        self.say("type Hello\nyou")
        self.assertEqual(self.machine.done, [("write", "Hello you")])
        self.machine.can_write = False
        self.assertIn("password", self.say("type Hello").text)
        self.machine.can_write, self.machine.exe = True, {"w": "powershell.exe"}
        self.assertIn("never type there", self.say("type rm x").text)
        self.assertEqual(len(self.machine.done), 1)

    def test_clipboard(self):
        self.machine.clip = "hunter2hunter2"
        self.assertIn("could be a password", self.say("read my clipboard").text)
        self.say("what time is it")
        self.say("copy that")
        self.assertRegex(self.machine.clip, r"It is \d\d:\d\d")

    def test_press_and_careful_buttons(self):
        self.pc.windows_of = lambda app: [7]
        self.machine.exe = {7: "notes.exe"}
        self.controls = [self.button("Bold"), self.button("Send now")]
        self.assertEqual(self.say("press bold in Zen").text, "Pressed Bold in Zen")
        r = self.say("press send now in Zen")
        self.assertEqual((r.text, self.pressed), ("Press Send now in Zen?", ["Bold"]))
        self.assertEqual(self.say("yes").text, "This one needs a click")
        self.machine.exe = {7: "zen.exe"}
        self.assertIn("web pages", self.say("press bold in Zen").text)

    def test_step_by_step(self):
        self.pc.windows_of = lambda app: [7]
        self.controls = [self.button("New"), ("field", Thing("Title")), self.button("Delete all")]
        with mock.patch.object(route, "PAUSE", 0):
            r = self.say("use kalkulator to write a title", ("use_program", {"app": "kalkulator", "task": "write a title"}))
            self.assertIn("Use the buttons in Kalkulator to write a title?", r.text)
            self.assertEqual(self.pressed, [])
            r = self.say("yes", '{"do":"press","thing":"button New","text":""}', '{"do":"write","thing":"field Title","text":"Hi"}', '{"do":"done","thing":"none","text":"The title is Hi."}')
            self.assertEqual((self.pressed, self.controls[1][1].value), (["New"], "Hi"))
            self.assertIn("The title is Hi. What I did: Pressed New; Wrote it in Title", r.text)
            self.say("use kalkulator to clean up", ("use_program", {"app": "kalkulator", "task": "clean up"}))
            r = self.say("yes", '{"do":"press","thing":"button Delete all","text":""}')
            self.assertTrue(r.ask)
            self.assertEqual(self.pressed, ["New"])

    def test_the_list_for_the_model(self):
        display = Thing("Display", "42")
        display.fixed = True
        names, shown = route.named([("button", Thing("1")), ("button", Thing("1")), ("field", display)])
        self.assertEqual(names, {"button 1": 0, "button 1 (2)": 1})
        self.assertIn("It shows: Display (now: 42)", shown)

    def test_look_uses_a_model_that_sees(self):
        seeing = [{**MODELS[0], "sees": True}]
        got = []

        def send(s, text, timeout=0, picture=None):
            got.append((text, picture))
            yield "A cat"
        with mock.patch.object(catalog, "everything", lambda db: {"models": seeing, "chosen": None, "problems": []}), mock.patch.object(FakeSession, "send", send):
            self.assertEqual(self.say("look at my screen and count the cats").text, "A cat")
        self.assertEqual(got, [("count the cats", b"PNG")])
        self.assertIn("can see pictures", self.say("what is on my screen").text)

    def test_the_model_finds_the_command(self):
        for a in self.corvus.cards["apps"]:
            a["state"] = "tested"
            for c in a["commands"]:
                c.pop("state", None)
        self.assertEqual(self.say("make it a bit louder please", ("pc", {"do": "volume up"}), ("answer", "The volume is 50")).text, "The volume is 50")
        self.say("how do I get louder music", ("pc", {"do": "volume up"}), ("answer", "Say it"))
        self.assertEqual(self.machine.level, 50)


class KeepTest(PCWorld):
    """"Remember this" for anything that isn't a sentence."""
    def setUp(self):
        super().setUp()
        self.machine.now, self.pc.titles, self.pc.exists = {"w": "normal"}, {"w": "Ferry times"}, lambda w: True
        self.machine.clip = "what was there"

    def inbox(self):
        return [f.read_text(encoding="utf-8") for f in sorted((self.main / "VAULTS/Hub/Inbox").iterdir(), key=lambda f: f.stat().st_ctime_ns)]

    def marked(self, text):
        self.machine.shortcut = lambda *keys: setattr(self.machine, "clip", text)

    def test_marked_text(self):
        self.note("School", "Ferry trip.md", "The ferry trip to Bastoy with the class")
        self.sync()
        self.marked("The ferry to Bastoy leaves at noon. The door code is 4821")
        r = self.say("remember this")
        self.assertIn("Saved in your inbox", r.text)
        self.assertIn("left out what looked like a password", r.text)
        self.assertIn("Ferry trip", r.text)
        self.assertEqual(self.machine.clip, "what was there")
        self.assertIn("leaves at noon", self.inbox()[0])
        self.assertIn("marked by the owner in Ferry times", self.inbox()[0])
        self.assertNotIn("4821", self.inbox()[0])

    def test_nothing_marked_takes_the_last_answer(self):
        self.say("How do volcanoes work?", ("answer", "Hot rock rises from deep below and breaks through"))
        self.say("remember that")
        self.assertIn("Hot rock rises", self.inbox()[0])
        self.assertIn("Mark it", self.say("save the marked text").text)

    def test_never_in_a_window_with_commands(self):
        self.machine.exe = {"w": "powershell.exe"}
        self.marked("must not be copied")
        self.say("remember this")
        self.assertEqual(self.machine.clip, "what was there")

    def test_a_link_a_file_and_the_screen(self):
        self.controls = [("field", Thing("Search with Google or enter address", "www.yr.no/en/bergen"))]
        self.say("remember this page")
        self.assertIn("https://www.yr.no/en/bergen", self.inbox()[-1])
        with mock.patch("core.ocr.read", lambda p: "Exam on 12 January in room 4"):
            self.say("remember what's on the screen")
        self.assertIn("room 4", self.inbox()[-1])
        f = self.home / "documents/Budget.csv"
        f.write_text("food;200", encoding="utf-8")
        with mock.patch.object(tools, "everything", lambda root: [f]), mock.patch.object(tools.Own, "allowed", lambda *a: None):
            r = self.say("remember the file budget")
        self.assertIn("food;200", self.inbox()[-1], r.text)
        self.assertTrue(f.is_file())

    def test_sentences_stay_sentences(self):
        self.say("remember that the file is late")
        self.say("remember this: I like tea")
        self.assertEqual(memory.lines(self.db), ["The file is late", "I like tea"])
        self.assertEqual(self.inbox(), [])


if __name__ == "__main__":
    unittest.main()
