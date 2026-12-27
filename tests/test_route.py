import json
import unittest
from datetime import date, timedelta
from unittest import mock

from core import calendar, english, registry, route, said
from models import catalog
from tests.test_apps import FakePC
from tests.test_registry_index import World
from apps import run


class FakeSession:
    script, sent, again = [], [], False

    def __init__(self, model, system="", context=None):
        self.messages = [{"role": "system", "content": system}]

    def start(self):
        pass

    def stop(self):
        pass

    def act(self, message, tools, max_tokens=0, timeout=0):
        """A step is ("answer", words), or (a tool, its fields). Asked again after its last answer, it says the same once more."""
        type(self).sent.append((message["content"], None, [*self.messages, message]))
        last = self.messages[-1]
        step = ("answer", last["content"]) if not self.script and self.again and last["role"] == "assistant" and last["content"] else self.script.pop(0)
        self.again = True
        if isinstance(step, Exception):
            raise step
        if callable(step):
            step = step()
        said, calls = (step, []) if isinstance(step, str) else (step[1], []) if step[0] == "answer" else ("", [step])
        assert not calls or isinstance(step[1], dict), step
        self.messages += [message, {"role": "assistant", "content": said}]
        return said, calls

    def send(self, text, schema=None, max_tokens=0, timeout=0):
        type(self).sent.append((text, schema, list(self.messages)))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        if callable(step):
            step = step()
        yield step if isinstance(step, str) else json.dumps({"action": step[0], "text": step[1]})


MODELS = [dict(id="ollama:qwen3.5:9b", name="qwen3.5:9b", logo="qwen", where="local", ready=True, why_not=None, fits=True),
          dict(id="ollama:qwen3:8b", name="qwen3:8b", logo="qwen", where="local", ready=True, why_not=None, fits=True),
          dict(id="ollama:deepseek-chat:9b", name="deepseek-chat:9b", logo="deepseek", where="local", ready=True, why_not=None, fits=True),
          dict(id="claude:opus", name="opus", logo="claude", where="cloud", ready=False, why_not="Not signed in to Claude yet")]


class RouteWorld(World):
    def setUp(self):
        super().setUp()
        (self.main / "VAULTS/Hub/Inbox").mkdir()
        for p in (mock.patch.object(route.ollama, "Session", FakeSession), mock.patch.object(route.ollama, "can", lambda m: [] if "deepseek-chat" in m else ["tools"]),
                  mock.patch.object(catalog, "everything", lambda db: {"models": MODELS, "chosen": None, "problems": []})):
            p.start()
            self.addCleanup(p.stop)
        FakeSession.script, FakeSession.sent = [], []

        def change(d):
            d["vaults"][0]["inbox"] = "Inbox"
            registry.add(d, "Morning Minute", "Hub", "apps")
        registry.edit(change)
        catalog.choose(self.db, "ollama:qwen3.5:9b")
        self.pc = FakePC()
        self.corvus = route.Corvus(self.db, run.Programs(self.pc), lambda: self.time)

    def say(self, text, *script, **k):
        FakeSession.script = list(script)
        return self.corvus.hear(text, **k)


class RouteTest(RouteWorld):
    def test_commands_use_no_model(self):
        self.assertEqual(self.say("Stop.").text, "Stopped")
        self.assertEqual(self.say("Corvus, open Zen").text, "Zen is open")
        self.assertEqual(self.say("open Morning Minute").show, {"project": "p-0001"})
        self.assertEqual(self.say("Open the city!").show, {"page": "universe"})
        self.assertEqual(self.say("which model are you?").text, "I use qwen3.5:9b")
        self.assertIn("nothing about cheese", self.say("search my notes for cheese").text)
        self.assertEqual(FakeSession.sent, [])

    def test_switch_model(self):
        self.assertIn("deepseek-chat:9b", self.say("use deepseek").text)
        self.assertIn("qwen3:8b", self.say("switch to qwen3 8b").text)
        self.assertIn("Not signed in", self.say("use opus").text)
        self.assertEqual(self.say("which model").text, "I use qwen3:8b")

    def test_write_down(self):
        self.say("Write this down: buy milk\nand æbler")
        note = next((self.main / "VAULTS/Hub/Inbox").iterdir())
        self.assertIn("status: inbox", note.read_text(encoding="utf-8"))
        self.assertTrue(note.read_text(encoding="utf-8").endswith("buy milk\nand æbler\n"))

    def test_search_read_answer(self):
        self.note("School", "Math.md", "The test is on Friday")
        self.sync()
        r = self.say("When is my test?", ("notes", {"do": "search", "text": "test"}), ("notes", {"do": "read", "text": "School/Math.md"}), ("answer", "On Friday"))
        self.assertEqual((r.text, r.by), ("On Friday", "ollama:qwen3.5:9b"))
        self.assertIn("The test is on Friday", FakeSession.sent[0][0])  # looked up before the model answers
        self.assertIn("<note>\nThe test is on Friday", FakeSession.sent[2][0])
        self.assertIn("Morning Minute (active)", FakeSession.sent[0][2][0]["content"])
        self.assertEqual(said.last(self.db, 1)[0]["model"], "ollama:qwen3.5:9b")

    def test_a_subject_or_group_opens_by_its_name(self):
        def change(d):
            next(b for b in d["buildings"] if b["id"] == "school").update(name="School", also=["School"])
            d["groups"] = [{"id": "g", "name": "Games", "building": "school"}]
        registry.edit(change)
        for words, level in (("open School", "school"), ("Open School.", "school"), ("show me School", "school"), ("go to School", "school"),
                             ("open the project Games", "g"), ("open games", "g")):
            self.assertEqual(self.say(words).show, {"level": level}, words)

    def test_a_named_project_comes_first(self):
        (self.main / "PROJECTS/stars-zen").mkdir()
        (self.main / "PROJECTS/stars-zen/README.md").write_text("# Stars\nA dark look for Zen.\n")
        self.note("Hub", "S.md", "---\naliases: [+1, Jumper]\n---\nA jumping game.\n## Next\n- Make it higher\n")
        self.add("Stars", code="PROJECTS/stars-zen")
        self.add("Skyjump", status_note="S.md")
        for n in range(5):
            self.note("School", f"Library {n}.md", "stars jump")
        self.sync()
        self.say("What is Stars?", ("answer", "A dark look for Zen"))
        self.assertIn("About the project Stars (active): A dark look for Zen.", FakeSession.sent[-1][0])
        self.say("How is my +1 game going?", ("answer", "The next step is to make it higher"))
        self.assertIn("\nNext for it: Make it higher", FakeSession.sent[-1][0])

    def test_a_model_never_acts_unasked(self):
        self.say("What is Zen?", ("notes", {"do": "write in inbox", "text": "Zen is a browser"}), ("open", {"name": "zen"}), ("answer", "A browser"))
        self.assertEqual((self.pc.started, list((self.main / "VAULTS/Hub/Inbox").iterdir())), ([], []))
        self.say("Could you please open that browser of mine", ("open", {"name": "zen"}), ("answer", "Zen is open"))
        self.assertEqual(self.pc.started, ["zen-id"])
        self.say("Can you save in my notes that I like tea", ("notes", {"do": "write in inbox", "text": "The owner likes tea"}), ("answer", "Written in your inbox"))
        note = next((self.main / "VAULTS/Hub/Inbox").iterdir()).read_text(encoding="utf-8")
        self.assertIn('source: "written by ollama:qwen3.5:9b when the owner asked', note)

    def test_what_counts_as_an_order(self):
        for words, action in (("Open Zen", "open"), ("Hey Corvus, can you please open it", "open"),
                              ("I'm bored. Start something", "open"), ("Show me the city", "open"),
                              ("Remember that I like tea", "write_inbox")):
            self.assertTrue(route.MAY[action].search(words), words)
        for words in ("Show me what Sonoramen is", "What does my note about email say?", "When does the shop open?",
                      "Do you remember my test?", "What did I write and save about email?", "Vis meg hva Sonoramen er"):
            self.assertFalse([a for a, order in route.MAY.items() if order.search(words)], words)

    def test_the_answer_so_far(self):
        catalog.choose(self.db, "ollama:deepseek-chat:9b")
        got = []

        def pieces(s, text, schema=None, timeout=0):
            yield from ("It is good. ", "And", " done")
        with mock.patch.object(FakeSession, "send", pieces):
            r = self.corvus.hear("How is it?", part=got.append)
        self.assertEqual((r.text, got[-1]), ("It is good. And done", "It is good. And done"))

    def test_gives_up_and_suggests_claude(self):
        r = self.say("Copy the tax thing", ("read_file", {"path": "tax"}), ("fly", {}), ("answer", "I can't find it"))
        self.assertTrue(r.needs_claude)
        self.assertTrue(self.say("Hard", RuntimeError("x")).needs_claude)

    def test_deepseek_only_chats(self):
        catalog.choose(self.db, "ollama:deepseek-chat:9b")
        r = self.say("Hi", '{"action":"open","text":"zen"}')
        self.assertEqual((r.text, self.pc.started), ('{"action":"open","text":"zen"}', []))
        self.assertIsNone(FakeSession.sent[0][1])

    def test_ask_a_named_model(self):
        r = self.say("Ask Qwen 3 8B why the sky is blue", '{"action":"open","text":"zen"}')
        self.assertEqual((r.by, FakeSession.sent[-1][0], FakeSession.sent[-1][1]), ("ollama:qwen3:8b", "why the sky is blue", None))
        self.assertEqual(self.pc.started, [])
        r = self.say("ask a local model what 2 plus 2 is", "4")
        self.assertEqual((r.text, r.by), ("4", "ollama:qwen3.5:9b"))
        self.assertEqual(self.say("ask mum about dinner", ("answer", "I can't")).text, "I can't")

    def test_remembers_the_talk(self):
        self.say("My cat is Bob", ("answer", "Nice"), ("answer", "Nice"))
        self.say("What is its name?", ("answer", "Bob"))
        talk = [m["content"] for m in FakeSession.sent[-1][2][1:-1]]
        self.assertEqual(talk, ["My cat is Bob", "Nice"])

    def test_stop_during_an_answer(self):
        def stop():
            self.corvus.stop()
            return ("notes", {"do": "write in inbox", "text": "should not happen"})
        self.assertEqual(self.say("Hi", stop).text, "Stopped")
        self.assertEqual(list((self.main / "VAULTS/Hub/Inbox").iterdir()), [])

    def test_its_own_calendar(self):
        monday = date.today() + timedelta((7 - date.today().weekday()) % 7 or 7)
        r = self.say("Can you go can you add to my calendar I need to go to the store on Monday?")
        e = calendar.between(self.db, monday, monday)
        self.assertEqual([(x["title"], x["starts"]) for x in e], [("Go to the store", str(monday))], r.text)
        self.assertEqual(self.say("add the dentist to my calendar").text, "Which day?")
        self.assertIn("Dentist", self.say("on Monday at two").text)
        self.assertIn("Monday", self.say("when is the dentist").text)
        self.assertIn("Moved Dentist", self.say("move the dentist in my calendar to Friday at three").text)
        self.assertEqual([x["title"] for x in calendar.between(self.db, monday, monday)], ["Go to the store"])
        self.assertIn("took back", self.say("undo").text)
        self.assertIn("is now called", self.say("rename the store in my calendar to buy food").text)
        self.assertIn("Removed", self.say("remove buy food from my calendar").text)
        self.assertEqual([x["title"] for x in calendar.between(self.db, monday, monday)], ["Dentist"])  # undo put it back
        self.assertIn("Dentist", self.say("what is in my calendar").text)
        self.assertEqual(self.say("delete the party from my calendar", ("calendar", {"do": "remove", "title": "party"}), ("answer", "I can't find it."), ("answer", "I can't find it.")).text, "I can't find it.")

    def test_many_ways_to_add_without_a_model(self):
        tomorrow, friday = date.today() + timedelta(1), date.today() + timedelta((4 - date.today().weekday()) % 7 or 7)
        for words, title, starts in (("add dentist to my calander tommorow at 10", "Dentist", f"{tomorrow}T10:00"),
                                     ("add to my calender choir firday at 18:00", "Choir", f"{friday}T18:00"),
                                     ("add choir friday 6pm", "Choir", f"{friday}T18:00"),
                                     ("add project meeting on friday at 14", "Project meeting", f"{friday}T14:00"),
                                     ("create an event tomorrow at 5 called football", "Football", f"{tomorrow}T17:00"),
                                     ("make a calendar event for friday: math test", "Math test", str(friday)),
                                     ("I have a dentist appointment on friday at 10, add it to my calendar", "Dentist appointment", f"{friday}T10:00"),
                                     ("can you add that i have football on friday at 6", "Football", f"{friday}T18:00"),
                                     ("set a reminder for tomorrow at 9 to take out the trash", "Take out the trash", f"{tomorrow}T09:00"),
                                     ("add dentist tomorrow at 10", "Dentist", f"{tomorrow}T10:00")):
            r = self.say(words)  # no model answer is ready, so asking one would fail
            own = [e for e in calendar.between(self.db, date.today(), date.today() + timedelta(9)) if e["source"] == "own"]
            self.assertEqual([(e["title"], e["starts"]) for e in own], [(title, starts)], f"{words}: {r.text}")
            self.say("undo")
        self.assertEqual(self.say("add something to my calendar").text, "What is it, and when?")
        self.assertEqual(self.say("dentist").text, "Which day?")
        self.assertIn("Dentist", self.say("friday at 10").text)
        for words in ("add milk to the shopping list on friday", "add choir on friday and the dentist on tuesday", "make a plan for friday", "add it to my calendar"):
            self.assertIn("From the model", self.say(words, *[("answer", "I can't. From the model")] * 3).text, words)

    def test_a_model_can_use_the_calendar(self):
        friday = date.today() + timedelta((4 - date.today().weekday()) % 7 or 7)
        self.say("Please help me plan, put the choir in there on Friday", ("calendar", {"do": "add", "title": "Choir", "day": str(friday)}), ("answer", "The choir is in"), ("answer", "The choir is in"))
        self.say("What is a choir?", ("calendar", {"do": "remove", "title": "Choir"}), ("answer", "A place"))  # nobody asked for that
        self.assertEqual(len([e for e in calendar.between(self.db, date.today(), date.today() + timedelta(9)) if e["title"] == "Choir"]), 1)

    def test_a_model_cant_lose_the_time(self):
        """gemma4:12b left out "at 6" on 2026-12-26."""
        friday = date.today() + timedelta((4 - date.today().weekday()) % 7 or 7)
        wrong = str(friday + timedelta(1))
        for asked, given, want in (("I'd like the choir in there on Friday at 6, put it in", {}, f"{friday}T18:00"), ("I'd like the choir in there on Friday at 6, put it in", {"time": "18:00"}, f"{friday}T18:00"),
                                   ("I'd like the choir in there on Friday, put it in", {}, str(friday)), ("I'd like the choir in there on Friday at 6, put it in", {"day": wrong, "time": "18:00"}, f"{friday}T18:00"),
                                   ("I'm home at 4 and eat at 6, put the choir in there on Friday", {}, str(friday))):
            self.say(asked, ("calendar", {"do": "add", "title": "Choir", "day": str(friday), **given}), ("answer", "The choir is in"), ("answer", "The choir is in"))
            self.assertEqual([e["starts"] for e in calendar.between(self.db, friday, friday) if e["title"] == "Choir"], [want], (asked, given))
            self.say("undo")
        for asked, given, want in (("Could you get the choir in there for me, on Friday from two to three", {}, (f"{friday}T14:00", f"{friday}T15:00", None)),
                                   ("I have the choir every Friday at 6, can you get that in for me?", {"time": "18:00"}, (f"{friday}T18:00", None, "FREQ=WEEKLY"))):
            self.say(asked, ("calendar", {"do": "add", "title": "Choir", "day": str(friday), **given}), ("answer", "The choir is in"), ("answer", "The choir is in"))
            self.assertEqual(tuple(self.db.execute("SELECT starts, ends, repeats FROM calendar WHERE title='Choir'").fetchone()), want)
            self.say("undo")
        self.say("Put the choir in there on Friday at 6 and the dentist too", ("calendar", {"do": "add", "title": "Choir", "day": str(friday)}), ("calendar", {"do": "add", "title": "Dentist", "day": str(friday)}), ("answer", "Both are in"), ("answer", "Both are in"))
        self.assertEqual([(e["title"], e["starts"]) for e in calendar.between(self.db, friday, friday) if e["title"] in ("Choir", "Dentist")],
                         [("Dentist", str(friday)), ("Choir", f"{friday}T18:00")])  # the time isn't guessed for the second

    def test_its_own_parts(self):
        self.corvus.app = lambda name, *a: None
        for text, page in (("open the settings", "set"), ("go to the dashboard", "dashboard"), ("show me the models", "models"), ("open the city", "universe"), ("open the calendar", "calendar")):
            self.assertEqual(self.say(text).show, {"page": page}, text)
        self.assertEqual(self.say("turn off the memory").text, "The memory is off")
        self.assertIn("Morning Minute", self.say("list my projects").text)
        self.assertIn("Nothing is running right now", self.say("what are the agents doing").text)

    def test_only_english(self):
        self.assertIn("once more", self.say("Опен Ютуб.", spoken=True).text)
        self.assertEqual(said.last(self.db), [])
        parts = []
        r = self.say("Tell me a joke", ("answer", "Я могу открыть YouTube для вас"), "I can open YouTube for you", part=parts.append)
        self.assertEqual((r.text, parts), ("I can open YouTube for you", []))
        self.assertIn("left it out", self.say("Another one", ("answer", "Jeg kan ikke gjøre det nå"), "Jeg kan ikke det").text)
        for text, good in (("You have a test in Film club on Friday", True), ("Du har følgende fag på skolen", False), ("Yes.", True), ("Sonoramen", True),
                           ("Das ist nicht mein Hund, und ich habe keine Zeit", False), ("The note is called Norsk heldagsprøve og eksamen", True), ("", True)):
            self.assertEqual(english.is_english(text), good, text)

    def test_yes_belongs_to_the_order_before(self):
        self.say("The open liner thing", ("answer", "Do you mean Linear?"))
        self.say("Open that thing", ("answer", "Which?"))
        self.assertEqual(self.corvus._wants("Yes, I mean liner, the music app."), "Open that thing")

    def test_auto(self):
        self.assertIn("Auto", self.say("use auto").text)
        self.assertEqual(catalog.auto(self.db, "hello")["id"], "ollama:qwen3.5:9b")
        self.assertEqual(self.say("How are you?", ("answer", "Fine")).by, "ollama:qwen3.5:9b")
        sonnet = dict(id="claude:sonnet", name="sonnet", logo="claude", where="cloud", ready=True, why_not=None)
        hard = "Analyse my whole project and write a report about the architecture"
        with mock.patch.object(catalog, "everything", lambda db: {"models": [*MODELS, sonnet], "chosen": None, "problems": []}):
            for used, best in ((None, "claude:sonnet"), (79, "claude:sonnet"), (80, "ollama:qwen3.5:9b")):
                with mock.patch.object(route.claude, "usage", lambda: mock.Mock(percent=used)):
                    self.assertEqual(catalog.auto(self.db, hard)["id"], best, used)
                    self.assertEqual(catalog.auto(self.db, "hello")["id"], "ollama:qwen3.5:9b")
            catalog.put(self.db, "local_only", "on")
            self.assertEqual(catalog.auto(self.db, hard)["id"], "ollama:qwen3.5:9b")

    def test_auto_says_why_and_takes_a_local_one_when_claude_is_out(self):
        self.say("use auto")
        sonnet = dict(id="claude:sonnet", name="sonnet", logo="claude", where="cloud", ready=True, why_not=None)
        hard = "Analyse my whole project and write a report about the architecture"
        with mock.patch.object(catalog, "everything", lambda db: {"models": [*MODELS, sonnet], "chosen": None, "problems": []}), \
                mock.patch.object(route.claude, "usage", lambda: mock.Mock(percent=10)):
            self.assertEqual(catalog.pick(self.db, hard)[0]["id"], "claude:sonnet")
            self.assertEqual(catalog.pick(self.db, "what is in it", letters=90000)[0]["id"], "claude:sonnet")
            model, why = catalog.pick(self.db, hard, private=True, letters=90000)
            self.assertEqual(model["where"], "local")
            self.assertIn("private", why)

            def out(model, text):
                self.corvus.no_claude = True
                return route.Reply("Claude is used up. A local model can answer meanwhile", by=model)
            with mock.patch.object(self.corvus, "_cloud", out), mock.patch.object(self.corvus, "_local", lambda m, t: route.Reply("Done", by=m["id"])):
                reply = self.corvus._model(hard)
            self.assertEqual((reply.text, reply.by, reply.why), ("Done", "ollama:qwen3.5:9b", "Claude is used up"))


if __name__ == "__main__":
    unittest.main()
