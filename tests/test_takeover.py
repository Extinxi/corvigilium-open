"""Take over: the right place is clicked, it stops before what needs a yes, and the owner always wins."""
import re
import threading
import time
import unittest

from apps import wheel
from core import takeover
from core.soon import soon

CAREFUL = re.compile(r"\b(?:buy|send)\b", re.I)


def bmp(wide=1001, high=501, shade=0):
    bits = bytes([shade]) * (wide * high * 4)
    return b"BM" + bytes(8) + (54).to_bytes(4, "little") + (40).to_bytes(4, "little") + wide.to_bytes(4, "little") + (-high).to_bytes(4, "little", signed=True) + bytes(28) + bits


class Sight:
    def __init__(self):
        self.window, self.program, self.title, self.shade, self.password, self.name = 5, "paint.exe", "Drawing", 0, False, ""

    def front(self): return self.window
    def about(self, w): return self.program, self.title
    def picture(self, w): return bmp(shade=self.shade)
    def rect(self, w): return (100, 50, 1101, 551)
    def owns(self, w, x, y): return True
    def named_at(self, x, y): return self.name
    def asks_for_password(self, w): return self.password


class Hand:
    def __init__(self, sight):
        self.sight, self.did = sight, []
        self.guard = wheel.Guard(cursor=lambda: (0, 0), down=lambda k: False)

    def __getattr__(self, name):
        def work(*a):
            self.guard.check()
            self.did.append((name, *a[:-1]))
            self.sight.shade = (self.sight.shade + 60) % 250
        return work

    def let_go(self): self.did.append(("let go",))


def act(do, target="", **k):
    return {"see": "", "state": "go on", "actions": [{"do": do, "target": target, **k}], "say": ""}


END = {"see": "", "state": "done", "actions": [], "say": "It is drawn"}


class TakeoverTest(unittest.TestCase):
    def setUp(self):
        self.sight = Sight()
        self.hand = Hand(self.sight)

    def test_numbers_and_words_in_the_wrong_field(self):
        """What qwen really answered with the real mouse."""
        from types import SimpleNamespace as Named
        from apps import pc
        things = lambda w: [("field", Named(name="Name", place=(150, 100))), ("button", Named(name="Save", place=(200, 200))), ("button", Named(name="Save as", place=(300, 200)))]
        def drive(*answers):
            left = [*answers, END]
            self.hand.did.clear()
            d = takeover.Drive("x", lambda words, form, picture=None: left.pop(0), self.sight, self.hand, things=things, careful=pc.CAREFUL, zoom=False, rest=lambda s: time.sleep(0.001))
            return d.run()
        nothing = dict(x=0, y=0, to_x=0, to_y=0, text="")
        drive(act("press", "{2}", **{**nothing, "number": 2}))
        self.assertIn(("click", 200, 200), self.hand.did)
        drive(act("press", "button 2", **{**nothing, "number": 1}))
        self.assertIn(("click", 200, 200), self.hand.did)
        drive(act("press", "Save as", **{**nothing, "number": 2}))
        self.assertIn(("click", 300, 200), self.hand.did)
        drive(act("type", "The owner", **{**nothing, "number": 0, "text": "field 'Name'"}))
        self.assertIn(("type", "The owner"), self.hand.did)
        r = drive(act("type", "the Name field", **{**nothing, "number": 1, "text": "field 'Name'"}))
        self.assertFalse([d for d in self.hand.did if d[0] == "type"], r)
        self.assertIsNone(pc.CAREFUL.search("the center of the empty circle"))
        for name in ("Empty", "Empty Recycle Bin", "Empty list", "Empty page", "Delete"):
            self.assertTrue(pc.CAREFUL.search(name), name)

    def test_another_button_than_the_task_names_and_a_search_not_sent(self):
        from types import SimpleNamespace as Named
        things = lambda w: [("field", Named(name="Search", place=(150, 100))), ("button", Named(name="Save", place=(200, 200)))]
        nothing = dict(x=0, y=0, to_x=0, to_y=0, text="")
        def drive(task, *answers):
            left = [*answers, END, END]
            self.hand.did.clear()
            return takeover.Drive(task, lambda words, form, picture=None: left.pop(0), self.sight, self.hand, things=things, zoom=False, rest=lambda s: time.sleep(0.001)).run()
        stuck = {"see": "", "state": "stuck", "actions": [], "say": "There is no Print button"}
        r = drive("Press the Print button", act("press", "Save", **{**nothing, "number": 2}), stuck, stuck)
        self.assertEqual((r.state, [d for d in self.hand.did if d[0] == "click"]), ("stuck", []))
        drive("Press Save", act("press", "Save", **{**nothing, "number": 2}))
        self.assertIn(("click", 200, 200), self.hand.did)
        drive("Search for Oslo", act("type", "", **{**nothing, "number": 1, "text": "Oslo"}), END, act("keys", "", **{**nothing, "text": "enter"}))
        self.assertIn(("press", "enter"), self.hand.did)

    def test_words_in_the_picture_get_a_number_but_never_the_x_in_the_corner(self):
        read = lambda picture: [("Drawing", (20, 10, 90, 30)), ("X", (960, 10, 975, 25)), ("Page 40", (100, 200, 180, 220))]
        nothing = dict(x=0, y=0, to_x=0, to_y=0, text="")
        asked, left = [], [act("press", "Page 40", **{**nothing, "number": 1}), act("double", "the file Page 40", **nothing), END]
        def think(words, form, picture=None):
            asked.append(words)
            return left.pop(0)
        d = takeover.Drive("Open page 40", think, self.sight, self.hand, reads=read, rest=lambda s: time.sleep(0.001))
        # the picture is small, so it is read twice as large, and the places are halved
        d.reads = lambda picture: [(w, tuple(v * 2 for v in p)) for w, p in read(picture)]
        d.run()
        self.assertIn('1. text "Page 40"', asked[0])
        self.assertNotIn('"X"', asked[0])
        self.assertNotIn('text "Drawing"', asked[0])
        self.assertEqual([x for x in self.hand.did if x[0] in ("click", "double")], [("click", 240, 260), ("double", 240, 260)])

    def test_a_field_that_holds_something_gets_exactly_the_new_words(self):
        from types import SimpleNamespace as Named
        field = Named(name="Name", place=(150, 100), holds="Old")
        note = Named(name="Text", place=(150, 300), holds="a long note\nwith lines")
        nothing = dict(x=0, y=0, to_x=0, to_y=0, text="")
        asked = []
        def drive(*answers):
            left = [*answers, END]
            self.hand.did.clear()
            def think(words, form, picture=None):
                asked.append(words)
                return left.pop(0)
            return takeover.Drive("x", think, self.sight, self.hand, things=lambda w: [("field", field), ("field", note)], zoom=False, rest=lambda s: time.sleep(0.001)).run()
        keys = lambda: [d for d in self.hand.did if d[0] in ("press", "type")]
        drive(act("type", "", **{**nothing, "number": 1, "text": "The owner"}))
        self.assertIn('1. field "Name", holds "Old"', asked[0])
        self.assertEqual(keys(), [("press", "ctrl+a"), ("type", "The owner")])
        drive(act("type", "", **{**nothing, "number": 2, "text": "more"}))
        self.assertEqual(keys(), [("type", "more")])  # never writes over a longer text
        drive(act("type", "", **{**nothing, "number": 1, "text": "Old"}))
        self.assertEqual(keys(), [])

    def test_it_scrolls_on_while_the_list_moves(self):
        stuck = {"see": "", "state": "stuck", "actions": [], "say": "Page 40 isn't there"}
        place = dict(number=0, x=500, y=500, to_x=0, to_y=0, text="")
        left = [act("scroll_down", **place), stuck, act("scroll_down", **place), END]
        r = takeover.Drive("Find page 40", lambda *a, **k: left.pop(0), self.sight, self.hand, rest=lambda s: time.sleep(0.001)).run()
        self.assertEqual((r.state, len([d for d in self.hand.did if d[0] == "scroll"])), ("done", 2))

    def test_what_the_review_found(self):
        """Four ways it could press or overwrite the wrong thing."""
        from types import SimpleNamespace as Named
        from apps import pc
        place = dict(number=0, x=500, y=500, to_x=0, to_y=0, text="")
        city = Named(name="City", place=(150, 100), holds="Oslo")
        def drive(*answers, read=(), things=(), point=lambda *a: {"x": 700, "y": 700}):
            left = [*answers, END]
            self.hand.did.clear()
            self.sight.named_at = lambda x, y: ""
            return takeover.Drive("Do it", lambda *a, **k: left.pop(0), self.sight, self.hand, reads=lambda p: list(read), things=lambda w: list(things), careful=pc.CAREFUL,
                                  point=point, rest=lambda s: time.sleep(0.001)).run()
        clicks = lambda: [d for d in self.hand.did if d[0] == "click"]
        # the words are in the field already, and only the enter is missing
        drive(act("type", "", **{**place, "number": 1, "text": "Oslo\n"}), things=[("field", city)])
        self.assertIn(("press", "enter"), self.hand.did)
        self.assertFalse([d for d in self.hand.did if d[0] == "type"])
        drive(act("type", "", **{**place, "number": 1, "text": "Oslo\n"}), things=[("field", Named(name="Send a message", place=(150, 100), holds="Oslo"))])
        self.assertNotIn(("press", "enter"), self.hand.did)
        # what qwen did with a form of two fields: clicked City, and gave Name's number with the words
        name, town = Named(name="Name", place=(150, 100), holds="The owner"), Named(name="City", place=(150, 200), holds="")
        form = [("field", name), ("field", town)]
        r = drive(act("press", "field 'City'", **{**place, "number": 2}), act("type", "", **{**place, "number": 1, "text": "Bergen"}), things=form)
        self.assertEqual(r.steps[-1], 'wrote "Bergen" in the field City')
        name.holds = ""
        def drive_form():
            left = [act("type", "", **{**place, "number": 1, "text": "The owner"}), act("type", "", **{**place, "number": 1, "text": "Bergen"}), act("type", "", **{**place, "number": 2, "text": "Bergen"}), END]
            def think(*a, **k):
                if len(left) == 3:
                    name.holds = "The owner"
                return left.pop(0)
            return takeover.Drive("Fill it in", think, self.sight, self.hand, things=lambda w: form, careful=pc.CAREFUL, rest=lambda s: time.sleep(0.001)).run()
        r = drive_form()
        self.assertIn('Is "Bergen" for City (number 2)?', r.steps[1])
        self.assertEqual((r.steps[0], r.steps[2]), ('wrote "The owner" in the field Name', 'wrote "Bergen" in the field City'))
        # one digit on a calculator is pointed at, and a word that isn't there still isn't
        drive(act("press", "text '7'", **{**place, "number": 1}), read=[("Ready", (400, 200, 500, 240))])
        self.assertEqual(len(clicks()), 1)
        # a name that isn't there is not looked for in the middle of the window
        r = drive(act("press", "Next", **{**place, "number": 9}))
        self.assertEqual(clicks(), [], r)
        # "Order" isn't meant by "the border colour", and a careful text is asked about
        r = drive(act("click", "the border colour", **place), read=[("Order", (400, 200, 500, 240))])
        self.assertNotIn(("click", 325, 160), clicks())
        r = drive(act("click", "the word Order", **place), read=[("Order", (400, 200, 500, 240))])
        self.assertEqual((r.state, clicks()), ("ask", []))
        # ctrl+a only when the cursor was put in that very field
        drive(act("press", "City", **{**place, "number": 1}), act("click", "the letter", **place), act("type", "", **{**place, "text": "Kind regards"}), things=[("field", city)])
        self.assertNotIn(("press", "ctrl+a"), self.hand.did)
        self.assertIn(("type", "Kind regards"), self.hand.did)
        # a text is clicked only while it still stands there
        shades = iter([0] + [120] * 40)
        real, self.sight.picture = self.sight.picture, lambda w: bmp(shade=next(shades))
        r = drive(act("press", "Continue", **{**place, "number": 1}), read=[("Continue", (400, 200, 520, 240))])
        self.sight.picture = real
        self.assertEqual(clicks(), [], r)
        for words in ("Empty canvas", "Empty area", "Empty space", "Empty"):
            self.assertTrue(pc.CAREFUL.search(words), words)

    def test_the_circle_is_not_the_word_circle(self):
        """What qwen did with "fill the circle": it clicked the word under it, and then gave up."""
        place = dict(number=0, x=500, y=500, to_x=0, to_y=0, text="")
        read = lambda picture: [("Circle", (400, 800, 500, 840))]  # read twice as large
        left = [act("click", "the circle", **place), act("click", "[105, 147]", **place), END]
        self.sight.named_at = lambda x, y: ""
        r = takeover.Drive("Fill the circle", lambda *a, **k: left.pop(0), self.sight, self.hand, reads=read, point=lambda *a: {"x": 300, "y": 300}, rest=lambda s: time.sleep(0.001)).run()
        clicks = [d for d in self.hand.did if d[0] == "click"]
        self.assertEqual(len(clicks), 1, r)
        self.assertNotEqual(clicks[0], ("click", 325, 460))
        self.assertIn("must say in words", " ".join(r.steps))

    def test_the_frames_own_buttons_are_left_out(self):
        from types import SimpleNamespace as Named
        there = [("button", Named(name=n)) for n in ("Open", "Minimer", "Maksimer", "Lukk")]
        for task, names in (("open the report", ["Open"]), ("close the window", ["Open", "Minimer", "Maksimer", "Lukk"])):
            d = takeover.Drive(task, None, self.sight, self.hand, things=lambda w: there)
            self.assertEqual([t.name for _, t in d._named(5)], names)
        d = takeover.Drive("answer it", None, self.sight, self.hand, things=lambda w: [("button", Named(name="Close"))])
        self.assertEqual(len(d._named(5)), 1)  # a dialog with only Close

    def drive(self, *answers, **k):
        answers, self.asked = list(answers), []

        def think(words, form, picture):
            self.asked.append(words)
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a() if callable(a) else a
        k = {"zoom": False, "careful": CAREFUL, "closed": {"cmd.exe"}, **k}
        return takeover.Drive("draw", think, self.sight, self.hand, **k)

    def did(self):
        return [d for d in self.hand.did if d != ("let go",)]

    def test_a_place_in_the_picture_is_a_place_on_the_screen(self):
        r = self.drive(act("click", "the pen", x=500, y=1000), act("drag", x=0, y=0, to_x=1000, to_y=500), END).run()
        self.assertEqual((r.state, r.say), ("done", "It is drawn"))
        self.assertEqual(self.did(), [("click", 600, 550), ("drag", 100, 50, 1100, 300)])
        self.assertIn("click the pen", self.asked[1])

    def test_a_slider_that_shows_its_number(self):
        """One drag by guess, and then code works out the rest. The knob follows the mouse, 6 points for each step, from x=200."""
        shows, hand, sight = [20], self.hand, self.sight

        class Drags(Hand):
            def drag(self, x, y, to_x, to_y, window):
                self.did.append(("drag", x, y, to_x, to_y))
                shows[0] = max(0, min(100, round((to_x - 200) / 6)))
                sight.shade = (sight.shade + 60) % 250
        self.hand = Drags(sight)
        reads = lambda png: [(f"Brightness {shows[0]}", (200, 200, 400, 220)), ("Page 3 of 9", (600, 200, 700, 220))]
        d = self.drive(act("drag", "the knob", x=220, y=400, to_x=500, to_y=400, text="80"), END, reads=reads)
        d.task = "Set the brightness to about 80 by dragging"
        r = d.run()
        self.assertEqual((r.state, abs(shows[0] - 80) <= 3), ("done", True), (shows, self.did()))
        self.assertLessEqual(len([x for x in self.did() if x[0] == "drag"]), 4)
        self.assertIn("That is what the task asks for", self.asked[1])
        shows[0], self.hand.did = 20, []
        d = self.drive(act("drag", "the card", x=220, y=400, to_x=500, to_y=400), END, reads=reads)
        d.task = "Drag the card to the box Done"
        d.run()
        self.assertEqual(len([x for x in self.did() if x[0] == "drag"]), 1)  # nothing with a number was asked for

    def test_small_targets_are_pointed_at_twice(self):
        self.drive(act("click", "the pen", x=500, y=500), {"there": True, "x": 0, "y": 0}, END, zoom=True).run()
        _, x, y = self.did()[0]
        self.assertTrue(400 < x < 500 and 170 < y < 260, (x, y))

    def test_one_yes_before_what_cant_be_undone(self):
        r = self.drive(act("click", "the button Send", x=1, y=1)).run()
        self.assertEqual((r.state, r.before, self.did()), ("ask", "the button Send", []))
        self.sight.name = "Buy now"
        r = self.drive(act("click", "blue button", x=1, y=1)).run()
        self.assertEqual((r.state, r.before), ("ask", "Buy now"))
        r = self.drive(act("click", "blue button", x=1, y=1), END, allowed=["Buy now"]).run()
        self.assertEqual((r.state, len(self.did())), ("done", 1))

    def test_it_hears_what_appeared_and_presses_by_name(self):
        class Thing:
            name, place = "Save", (300, 200)

            def press(self): return False

        class Field(Thing):
            name, place = "City", (400, 200)
        texts = iter(["Ready", "Last: wrote", "Last: wrote", "Last: saved Bergen"])
        self.sight.words = lambda w: next(texts, "")
        r = self.drive(act("type", "City", text="Bergen", number=1), act("click", "the Save button", x=0, y=0, number=0), END, things=lambda w: [("field", Field()), ("button", Thing())]).run()
        self.assertEqual(r.state, "done")
        self.assertEqual([d for d in self.hand.did if d[0] == "click"], [("click", 400, 200), ("click", 300, 200)])
        self.assertIn("Then this appeared: Last: saved Bergen", self.asked[-1])
        self.assertNotIn("saved Bergen", str(r.steps))

    def test_words_that_come_with_a_field_are_written_there(self):
        class Field:
            name, place = "Search", (400, 200)
        things = lambda w: [("field", Field())]
        self.drive(act("press", "Search", text="Oslo", number=1), END, things=things).run()
        self.assertEqual([d[0] for d in self.did()], ["click", "type"])
        self.sight.password = True
        self.assertEqual(self.drive(act("press", "Search", text="Oslo", number=1), END, things=things).run().state, "stuck")

    def test_closed_programs_and_passwords(self):
        for program, title, password in (("cmd.exe", "", False), ("zen.exe", "Sign in", False), ("zen.exe", "Page", True), ("RobloxPlayerBeta.exe", "Roblox", False)):
            self.sight.program, self.sight.title, self.sight.password = program, title, password
            self.assertEqual(self.drive(act("type", text="hello")).run().state, "stuck")
        self.sight.program, self.sight.title, self.sight.password = "paint.exe", "Drawing", False
        self.assertEqual(self.drive(act("type", text="my password is hunter22")).run().state, "stuck")
        self.assertEqual(self.did(), [])

    def test_it_gives_up_when_nothing_changes(self):
        self.sight.picture = lambda w: bmp()
        r = self.drive(*[act("click", "x", x=1, y=1)] * 9).run()
        self.assertEqual((r.state, len(self.did())), ("stuck", 4))
        self.assertIn("nothing changed", self.asked[1])

    def test_the_mouse_pauses_it_and_it_goes_on(self):
        self.hand.guard.paused.set()
        threading.Timer(0.2, self.hand.guard.paused.clear).start()
        begun = time.monotonic()
        self.assertEqual(self.drive(act("click", "x", x=1, y=1), END).run().state, "done")
        self.assertGreater(time.monotonic() - begun, 0.2)

    def test_a_program_that_hangs_holds_up_neither_it_nor_stop(self):
        hangs = threading.Event()
        self.addCleanup(hangs.set)
        self.sight.words = lambda w: hangs.wait(20) and ""
        d = self.drive({"state": "done", "say": "x", "actions": []})
        got = []
        t = threading.Thread(target=lambda: got.append(d.run()))
        t.start()
        time.sleep(0.2)
        begun = time.monotonic()
        d.guard.end()
        t.join(2)
        self.assertLess(time.monotonic() - begun, 0.5)
        self.assertEqual(got[0].state, "stopped")
        self.assertEqual(soon(lambda: hangs.wait(20), "none", 0.1), "none")
        with self.assertRaises(KeyError):
            soon(lambda: {}["x"], 0)

    def test_stop_works_while_the_model_hangs(self):
        for _ in range(20):
            self.hand = Hand(self.sight)
            hang = threading.Event()
            drive = self.drive(lambda: hang.wait(5))
            at = []
            threading.Timer(0.05, lambda: (at.append(time.monotonic()), self.hand.guard.end())).start()
            self.assertEqual(drive.run().state, "stopped")
            self.assertLess(time.monotonic() - at[0], 0.5)
            self.assertIn(("let go",), self.hand.did)
            hang.set()


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.at, self.esc, self.time, self.free = (10, 10), False, 0.0, 0
        self.g = wheel.Guard(lambda: self.at, lambda k: self.esc, self.let_go, lambda: self.time)

    def let_go(self):
        self.free += 1

    def tick(self, seconds, esc=False):
        self.time += seconds
        self.esc = esc
        self.g.look()

    def test_moving_the_mouse_pauses(self):
        self.tick(1)
        self.assertFalse(self.g.paused.is_set())
        self.at = (60, 10)
        self.tick(0.1)
        self.assertTrue(self.g.paused.is_set() and self.free == 1)
        with self.assertRaises(wheel.Paused):
            self.g.check()
        self.tick(3)
        self.assertFalse(self.g.paused.is_set())

    def test_esc_twice_ends_and_once_doesnt(self):
        self.tick(1, True); self.tick(0.1); self.tick(2, True); self.tick(0.1)
        self.assertFalse(self.g.ended.is_set())
        self.tick(0.2, True)
        self.assertTrue(self.g.ended.is_set() and self.free == 1)
        with self.assertRaises(wheel.Ended):
            self.g.check()

    def test_keys(self):
        self.assertEqual(wheel.keys("Ctrl+S"), [0x11, 0x53])
        for bad in ("win+r", "alt+f4", "ctrl+shift+esc", "", "nothing", "ctrl+alt+delete"):
            self.assertRaises(ValueError, wheel.keys, bad)


if __name__ == "__main__":
    unittest.main()
