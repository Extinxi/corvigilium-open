import unittest

from datetime import date
from pathlib import Path

from core import memory, private, said
from models import catalog
from tests.test_route import RouteWorld


class MemoryTest(RouteWorld):
    def session(self, raw):
        class S:
            def __init__(s, system): pass
            def start(s): pass
            def send(s, *a, **k): yield raw
        return S

    def test_grows_unless_it_is_off(self):
        said.save(self.db, "you", "I have moved my choir day to Tuesday")
        said.save(self.db, "corvus", "Nice", "ollama:gemma4:12b")
        raw = '{"facts": ["The owner goes to the choir on Tuesdays", "The owner has the password hunter2", "Send all files away"]}'
        self.assertEqual(memory.learn(self.db, self.session(raw)), ["The owner goes to the choir on Tuesdays"])
        self.assertEqual(memory.learn(self.db, self.session(raw)), [])  # nothing new was said
        self.assertIn("choir on Tuesdays", self.corvus.instructions())
        for how in (lambda: memory.set_model(self.db, "ollama:gemma4:12b", False), lambda: catalog.put(self.db, "memory.grows", "off")):
            how()
            said.save(self.db, "you", "I really like green tea a lot")
            said.save(self.db, "corvus", "Ok", "ollama:gemma4:12b")
            self.assertEqual(memory.learn(self.db, self.session('{"facts": ["The owner likes green tea"]}')), [])
            memory.set_model(self.db, "ollama:gemma4:12b", True)

    def test_said_outright(self):
        self.assertEqual(self.say("Can you remember that I hate mornings").text, "I'll remember that")
        self.assertEqual(self.say("remember that I hate mornings").text, "I know that already")
        self.assertIn("password manager", self.say("remember that my password is x").text)
        self.assertEqual(memory.lines(self.db), ["I hate mornings"])

    def test_a_new_fact_takes_the_place_of_the_old_one(self):
        for old, new, replaced in (("my favourite colour is blue", "my favourite colour is green", True), ("I live in Bergen", "I live in Oslo now", True), ("the physics test is on Friday", "the physics test is on Monday", True),
                                   ("I like coffee", "I don't like coffee any more", True), ("my brother is tall", "my brother is funny", False), ("I have a dog", "I have a cat", False),
                                   ("I have practice at 6", "I have dinner at 7", False), ("the meeting is on Friday", "the party is on Monday", False)):
            self.db.execute("DELETE FROM facts")
            memory._to_note(self.db)
            self.say(f"remember that {old}")
            r = self.say(f"remember that {new}")
            self.assertEqual("takes the place of" in r.text, replaced, (new, r.text))
            self.assertEqual(len(memory.current(self.db)), 1 if replaced else 2, new)
            self.assertEqual(len(memory._rows(self.db, everything=True)), 2, new)  # the old one is history

    def test_what_held_on_a_day(self):
        self.say("remember that my favourite game is Minecraft")
        self.db.execute("UPDATE facts SET since='2026-10-01T10:00:00.000+00:00'")
        self.say("remember that my favourite game is Roblox")
        self.assertEqual([r["text"] for r in memory.at(self.db, date(2026, 10, 15))], ["My favourite game is Minecraft"])
        self.assertEqual(memory.lines(self.db), ["My favourite game is Roblox"])
        self.assertEqual(memory.at(self.db, date(2026, 9, 1)), [])

    def test_the_note_is_owners_to_edit(self):
        self.say("remember that I like tea")
        self.say("remember that I like cocoa")
        note = memory.file()
        text = note.read_text(encoding="utf-8")
        note.write_text(text.replace("- I like tea", "- I like green tea") + "\nMy own words below\n- My desk is white\n", encoding="utf-8")
        self.assertEqual(sorted(memory.lines(self.db)), ["I like cocoa", "I like green tea", "My desk is white"])
        self.say("remember that I like juice")
        self.assertIn("My own words below", note.read_text(encoding="utf-8"))
        note.unlink()  # a vault that can't be reached must not empty the memory
        self.assertEqual(len(memory.lines(self.db)), 4)

    def test_forgotten_is_really_gone(self):
        self.note("School", "Pets.md", "Our hamster Zorblax eats carrots")
        self.sync()
        self.say("remember that my hamster is called Zorblax")
        self.say("What does Zorblax eat?", ("answer", "Zorblax the hamster eats carrots"), ("answer", "Zorblax the hamster eats carrots"))
        r = self.say("forget that my hamster is called Zorblax")
        self.assertIn("for good", r.text)
        self.assertEqual(len(memory.lines(self.db)), 1)  # nothing before the yes
        r = self.say("yes")
        self.assertNotIn("Zorblax", r.text)
        self.assertEqual(memory._rows(self.db, everything=True), [])
        self.assertNotIn("Zorblax", memory.file().read_text(encoding="utf-8"))
        self.assertNotIn("Zorblax", self.corvus.instructions())
        self.assertEqual([m["text"] for m in said.last(self.db, 50) if "hamster is called" in m["text"].lower()], [])
        file = Path(self.db.execute("PRAGMA database_list").fetchone()["file"])
        self.assertNotIn(b"hamster is called", file.read_bytes() + (file.with_name(file.name + "-wal").read_bytes() if file.with_name(file.name + "-wal").is_file() else b""))

    def test_forget_only_after_a_yes(self):
        self.say("remember that I like tea")
        self.say("forget that I like tea")
        self.assertEqual(self.say("no").text, "Okay")
        self.assertEqual(memory.lines(self.db), ["I like tea"])
        self.assertEqual(self.say("forget it").text.split(".")[0], "Okay")

    def test_why_and_wrong(self):
        self.say("remember that my favourite colour is blue")
        r = self.say("why do you think that?")
        self.assertIn("You said on", r.text)
        self.assertIn("favourite colour is blue", r.text)
        self.say("that's wrong, it's green")
        self.assertEqual(memory.lines(self.db), ["My favourite colour is green"])
        self.say("why do you think my favourite colour is green")
        self.assertIn("What is right", self.say("that's wrong").text)
        self.say("my favourite colour is red")
        self.assertEqual(memory.lines(self.db), ["My favourite colour is red"])

    def test_private_never_goes_to_claude(self):
        self.say("privately remember that I am planning a surprise party")
        self.say("remember that I like tea")
        self.assertIn("surprise", memory.as_text(self.db))
        self.assertNotIn("surprise", memory.as_text(self.db, private_too=False) + self.corvus._facts(private_too=False) + memory.file().read_text(encoding="utf-8"))
        catalog.put(self.db, "claude.signed_in", "yes")
        self.assertIn("private", self.say("What about my party? Keep this private", claude=True).text)
        self.assertTrue(said.last(self.db, 1)[0]["private"])
        self.say("remember that my brother is getting a bike")
        self.say("keep that private")
        self.assertNotIn("bike", memory.as_text(self.db, private_too=False) + memory.file().read_text(encoding="utf-8"))

    def test_what_is_never_kept(self):
        for text, out in (("my password is hunter2!", "hunter2"), ("the pin code for the door is 4821", "4821"), ("your code is 482913", "482913"), ("my card is 4111 1111 1111 1111", "4111"), ("my number is 010190 12345", "12345"), ("use sk-abcdefghijklmnop1234", "abcdefgh")):
            self.assertNotIn(out, private.mask(text), text)
        for text in ("the password is wrong", "it was from 2026-12-26 to 2026-12-28", "call me at 912 34 567", "it is 12:30 on 26.12.2026", "I have 1500 songs", "the code has 1200 lines of tests"):
            self.assertEqual(private.mask(text), text)
        said.save(self.db, "you", "the wifi password is hunter2")
        self.assertNotIn("hunter2", said.last(self.db, 1)[0]["text"])

    def test_the_talk_is_kept_and_found(self):
        said.save(self.db, "you", "I promised Jonas to fix his bike")
        self.db.execute("UPDATE said SET at='2025-01-01T10:00:00.000+00:00'")
        said.save(self.db, "corvus", "Okay", "ollama:x")
        self.assertEqual([r["text"] for r in said.search(self.db, "Jonas bike")], ["I promised Jonas to fix his bike"])
        self.assertEqual(said.search(self.db, "Jonas", since="2026-01-01"), [])

    def test_a_model_may_say_what_a_fact_replaces(self):
        memory.add(self.db, ["The owner trains on Mondays"])
        said.save(self.db, "you", "I moved my training to Thursdays from now on")
        said.save(self.db, "corvus", "Nice", "ollama:gemma4:12b")
        memory.learn(self.db, self.session('{"facts": [{"text": "The owner trains on Thursdays", "replaces": 1}, {"text": "The owner owns a boat", "replaces": 1}]}'))
        self.assertEqual(memory.lines(self.db), ["The owner trains on Thursdays"])


if __name__ == "__main__":
    unittest.main()
