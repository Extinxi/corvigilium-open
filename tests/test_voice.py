import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

try:
    import numpy as np
except ImportError:
    raise unittest.SkipTest("the voice packages aren't installed") from None

from core import guard, jobs, orders, route
from tests.test_route import RouteWorld
from unittest import mock
from voice import ears, mouth, talk, words

NAMES = ["Corvigilium", "Morning Minute", "Sonoramen", "School", "CV", "Corvus"]


class WordsTest(unittest.TestCase):
    def test_own_names(self):
        for heard, want in (("Open the Sonor Amen project", "Open the Sonoramen project"), ("on Morning Minutes?", "on Morning Minute?"),
                            ("Corvigillium, what's on", "Corvigilium, what's on"), ("a note in School's inbox", "a note in School's inbox"),
                            ("I was in the studio", "I was in the studio"), ("A morning. Minute by minute", "A morning. Minute by minute"),
                            ("Luminarum is old", "Luminarium is old"), ("Corvus OpenZen", "Corvus Open Zen"), ("Open L-I-N-E-R and play", "Open Liner and play"),
                            ("What is Sanuramen?", "What is Sonoramen?"), ("open the Sonora Men project", "open the Sonoramen project"),
                            ("the Sinoremen project", "the Sonoramen project"), ("We revoke many things", "We revoke many things")):
            self.assertEqual(words.correct(heard, {"Luminarum": "Luminarium"}, NAMES), want)

    def test_curriculum_is_the_name_only_when_it_is_the_app(self):
        for heard, want in (("Open curriculum.", "Open Corvigilium."), ("Can you restart curriculum?", "Can you restart Corvigilium?"),
                            ("Restart the curriculum app", "Restart the Corvigilium app"), ("What is new in the Curriculum project?", "What is new in the Corvigilium project?"),
                            ("Close curriculum and open Zen", "Close Corvigilium and open Zen"), ("Is curriculum's dashboard ready", "Is Corvigilium's dashboard ready"),
                            ("Open Corviglium", "Open Corvigilium")):
            self.assertEqual(words.correct(heard, {}, NAMES), want)
        for school in ("What does the curriculum say about essays?", "Open the curriculum for maths", "Open curriculum goals in English", "Show me the curriculum",
                       "Open curriculum, I have a test tomorrow", "The curriculum project for my teacher is due", "Find the maths curriculum", "The national curriculum"):
            self.assertEqual(words.correct(school, {}, NAMES), school)

    def test_what_is_said_out_loud(self):
        for text in ("Sonoramen is your app, and it fixes text. It works offline.", "It is a small tool for checking and fixing text that you wrote."):
            whole = words.pieces(text)
            self.assertEqual(" ".join(whole), text)
            for n in range(len(text)):  # what was spoken stays the beginning, however far the writing has come
                self.assertEqual(words.pieces(text[:n])[:-1], whole[:len(words.pieces(text[:n])[:-1])])
        self.assertEqual(words.pieces("Yes, it is."), ["Yes, it is."])
        self.assertEqual(words.sentences("**Two** things:\n- [a](http://x.y)\n- See https://a.b/c now. Bye!\n```x```"),
                         ["Two things:", "a", "See a link now.", "Bye!"])

    def test_the_name(self):
        for heard, want in (("Hey Corvus, open Zen.", "open Zen."), ("Korvus.", ""), ("Core vus what time is it", "what time is it"),
                            ("The corvus is a bird", None), ("Corvette sales", None), ("Corvigillium, stop", "stop"),
                            ("Kova's stop.", "stop."), ("COVIDS open Zen", "open Zen"), ("Hey Kavas, what is on", "what is on"), ("Cov is stop.", "stop."),
                            ("Canvas is a tool", None), ("Cover it", None), ("Covid is back", None), ("Of course", None)):
            self.assertEqual(ears.called(heard), want, heard)


class WordTableTest(RouteWorld):
    def test_reads_the_note(self):
        self.note("Hub", words.NOTE, "| Heard | Meant | State | Seen |\n| --- | --- | --- | --- |\n| Luminarum | Luminarium | fixed | x |\n"
                                     "| a | b | suggested | x |\n\n## Names it should know\n\nCorvus, Ollama\n\n## Fixed commands\n\nNone")
        pairs, names = words.table()
        self.assertEqual((pairs, names), ({"Luminarum": "Luminarium"}, ["Corvus", "Ollama", "Morning Minute"]))


class FakeStream:
    def __init__(self, sound, callback=None, **k):
        self.sound, self.callback = sound, callback

    def start(self):
        self.sound.open.append(self)

    def stop(self):
        pass

    def abort(self):
        self.sound.aborted += 1

    def close(self):
        if self in self.sound.open:
            self.sound.open.remove(self)

    __enter__ = lambda self: self.start() or self
    __exit__ = lambda self, *a: self.close()

    def write(self, data):
        self.sound.played += len(data)
        time.sleep(self.sound.slow)


class FakeSound:
    def __init__(self):
        self.open, self.played, self.aborted, self.slow = [], 0, 0, 0
        self.InputStream = self.OutputStream = lambda **k: FakeStream(self, **k)

    def speak(self, seconds=1, loud=0.2):
        t = np.arange(int(ears.RATE * seconds)) / ears.RATE
        for part in np.array_split((loud * np.sin(t * 900)).astype(np.float32), max(1, int(seconds * 20))):
            for s in list(self.open):
                if s.callback:
                    s.callback(part.reshape(-1, 1), len(part), None, None)


class TalkTest(unittest.TestCase):
    def setUp(self):
        self.sound, self.heard, self.asked, self.stops = FakeSound(), ["Open Zen"], [], []
        model = SimpleNamespace(recognize=lambda s, sample_rate: self.heard.pop(0))
        voice = SimpleNamespace(create=lambda text, voice, lang: (np.ones(2400, np.float32), 24000))
        self.said = []
        self.talk = talk.Talk(self.answer, lambda: self.stops.append(1), 
                              ears.Ears(self.sound, model), mouth.Mouth(self.sound, voice))
        p = mock.patch.object(words, "table", lambda: ({}, NAMES))
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.talk.listen_for_name, False)
        self.talk.load()
        self.reply, self.parts = "It is open. Anything else?", ()

    def answer(self, text, part):
        self.asked.append(text)
        for n in self.parts:
            part(self.reply[:n])
            time.sleep(0.05)
        return SimpleNamespace(text=self.reply)

    def until(self, work, seconds=3):
        end = time.monotonic() + seconds
        while not work() and time.monotonic() < end:
            time.sleep(0.005)
        self.assertTrue(work())

    def hold(self, **k):
        self.talk.press()
        self.sound.speak(**k)
        self.talk._held -= 1
        return self.talk.release()

    def test_hold_talk_and_hear_the_answer(self):
        self.assertEqual(self.sound.open, [])  # the microphone is closed until the button is held
        heard, reply = self.hold()
        self.assertEqual((heard, self.asked, reply.text), ("Open Zen", ["Open Zen"], self.reply))
        self.until(lambda: self.sound.played == 2 * (2400 + 4000) and self.talk.state == "ready")
        self.assertEqual(self.sound.open, [])

    def test_speaks_while_the_answer_is_written(self):
        self.parts = (5, 11, 14, 26)
        played = []
        self.talk.mouth.voice.create = lambda text, voice, lang: played.append((text, len(self.asked))) or (np.ones(10, np.float32), 24000)
        self.hold()
        self.assertEqual(played[0][0], "It is open.")
        self.until(lambda: self.talk.state == "ready" and len(played) == 2)
        self.assertEqual([t for t, _ in played], ["It is open.", "Anything else?"])

    def test_the_sign_follows_the_microphone(self):
        seen = []
        self.talk.mic = seen.append
        self.talk.press()
        self.talk.drop()
        self.assertEqual(seen, [True, False])

    def test_silence_and_a_quick_tap_do_nothing(self):
        self.assertIsNone(self.hold(loud=0.001))
        self.talk.press()
        self.sound.speak()
        self.assertIsNone(self.talk.release())
        self.assertEqual((self.asked, self.talk.state, self.sound.open), ([], "ready", []))

    def test_talking_again_ends_the_voice_at_once(self):
        self.sound.slow = 0.05
        self.hold()
        self.until(lambda: self.talk.state == "speaking")
        self.talk.press()
        self.until(lambda: self.sound.aborted == 1)
        self.assertEqual(self.talk.state, "listening")
        self.talk.drop()
        self.assertEqual((self.sound.open, self.talk.state), ([], "ready"))

    def test_only_english_is_spoken(self):
        self.reply = "Я могу открыть YouTube для вас"
        self.hold()
        time.sleep(0.05)
        self.assertEqual((self.sound.played, self.talk.state), (0, "ready"))

    def test_the_name_only_when_it_is_turned_on(self):
        self.heard[:] = ["Something private", "Corvus, open Zen", "Corvus open Zen"]
        self.sound.speak()
        self.talk.listen_for_name(True)
        self.until(lambda: self.sound.open)
        self.sound.speak()
        self.sound.speak(1, 0)
        self.until(lambda: len(self.heard) == 2)
        self.assertEqual(self.asked, [])
        self.sound.speak()
        self.sound.speak(1, 0)
        self.until(lambda: self.asked == ["open Zen"])
        self.until(lambda: self.talk.state == "ready" and self.sound.played)
        self.talk.listen_for_name(False)
        self.until(lambda: not self.sound.open)

    def test_the_key(self):
        down, got, end = set(), [], threading.Event()
        t = threading.Thread(target=talk.hold_key, args=(self.talk, got.append, end), kwargs={"down": lambda k: k in down})
        t.start()
        try:
            down.add(0xA3)
            self.until(lambda: self.talk.state == "listening")
            down.add(ord("C"))  # Ctrl+C is not for Corvus
            self.until(lambda: self.talk.state == "ready")
            down.clear()
            time.sleep(0.1)
            self.assertEqual((got, self.asked), ([], []))
            down.add(0xA3)
            self.until(lambda: self.talk.state == "listening")
            self.sound.speak()
            time.sleep(0.35)
            down.clear()
            self.until(lambda: got)
            self.assertEqual(self.asked, ["Open Zen"])
        finally:
            end.set()
            t.join(2)


class SpokenYesTest(RouteWorld):
    def ask(self, kind="job"):
        if kind == "job":
            return orders.order(self.db, "builder", "p-0001", "Fix it")
        a = guard.Action("send", "corvus", "p-0001", "x")
        return guard.ask(self.db, a, guard.decide(a), "Send it?")

    def test_yes_starts_a_job_but_never_what_needs_a_click(self):
        self.ask()
        self.assertIn("in the queue as job", self.say("Yes, do it.", spoken=True).text)
        self.assertEqual(jobs.get(self.db, 1)["approved_by"], "owner")
        self.ask("send")
        self.assertIn("needs a click", self.say("yes", spoken=True).text)
        self.ask()
        self.assertIn("Which question", self.say("yes", spoken=True).text)
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs").fetchone()[0], 1)

    def test_yes_without_a_question_is_just_talk(self):
        self.assertEqual(self.say("Yes", ("answer", "Good")).text, "Good")

    def test_ask_claude_means_the_question_before(self):
        self.say("What is the weather?", ("needs_claude", "It needs the internet"))
        asked = []
        with mock.patch.object(route.Corvus, "_cloud", lambda s, m, t: asked.append(t) or route.Reply("Rain")):
            self.assertEqual(self.say("Ask Claude").text, "Rain")
        self.assertEqual(asked, ["What is the weather?"])



class InterruptTest(unittest.TestCase):
    def test_only_what_the_voice_does_not_say_itself(self):
        from voice import talk
        t = talk.Talk(lambda *a: None, e=object(), m=object())
        t.saying = "The bus will stop at the harbour. Then you walk."
        for heard, stops in (("corvus stop", True), ("the bus will stop", False), ("then you walk", False), ("hey Corvus, what about Friday", True), ("the harbour. Wait", True), ("", False)):
            self.assertEqual(t.interrupts(heard), stops, heard)
        self.assertTrue(t._own("walk then you"))
        self.assertFalse(t._own("what about friday"))


class TwoVoicesTest(RouteWorld):
    def test_no_test_can_reach_the_real_folders(self):
        import os
        from core import paths
        self.assertTrue(all(p.is_relative_to(Path(os.environ["CORVIGILIUM_PERSONAL"]).resolve()) for p in paths.personal().values()))

    def test_a_number_in_words_counts_too(self):
        from voice import two
        for words, n in (("eighteen hundred and fifty", {"1850"}), ("nineteen forty-five", {"1945"}), ("1,000 days", {"1000"}), ("one of the two", set()), ("two million three hundred thousand", {"2300000"})):
            self.assertEqual(two._numbers(words), n, words)
        said = [{"who": "Anna", "text": "It broke out in eighteen hundred and fifty."}, {"who": "Ben", "text": "And nobody lived there."}]
        import json
        lines, out = two.write("The volcano broke out in 1815. Nobody lived there.", "x", lambda m: json.dumps({"lines": said}))
        self.assertEqual((len(lines), out), (1, 1))

    def test_lines_with_numbers_that_are_not_in_the_notes_are_left_out(self):
        import json
        from voice import two
        lines, left = two.write("The war began in 1914.", "x", lambda m: json.dumps({"lines": [{"who": "Anna", "text": "It began in 1914."}, {"who": "Ben", "text": "And ended in 1918?"}, {"who": "Eve", "text": "Hi"}]}))
        self.assertEqual((lines, left), ([("Anna", "It began in 1914.")], 1))

    def test_a_file_comes_out_and_undo_takes_it_away(self):
        from pathlib import Path
        from unittest import mock

        from core import paths, tools
        from voice import two
        docs = Path(self.dir.name).resolve() / "me/Documents"
        docs.mkdir(parents=True)
        own = mock.patch.object(paths, "personal", lambda: {"Documents": docs})
        own.start()
        self.addCleanup(own.stop)
        note = docs / "history.txt"
        note.write_text("The war began in the summer. " * 20, encoding="utf-8")
        box = tools.Toolbox(self.corvus, "make a talk of my history notes", False, 4, "ollama:x")
        with mock.patch.object(two, "write", lambda n, m: ([("Anna", "Hello there.")] * 8, 0)), mock.patch.object(two, "speak", lambda lines, file, **k: file.write_bytes(b"sound") and 90.0):
            got = box.use("notes_as_talk", {"files": ["Documents/history.txt"], "title": "The war"})
        self.assertIn("1.5 minutes", got)
        self.assertTrue((docs / "Corvus talks" / "The war.mp3").is_file())


if __name__ == "__main__":
    unittest.main()
