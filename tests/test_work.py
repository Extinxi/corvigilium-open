"""From an order in normal speech to a job card, and from a finished job back to the talk."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from core import guard, hands, jobs, orders, registry, route
from core.guard import Scope
from models import catalog, ollama
from tests.test_agents import AgentWorld
from tests.test_route import FakeSession, RouteWorld

LONG = ("Okay, perfect. Um so inside Zen, inside the the view where the clock is, uh the different folders as planet is when you click on one of the planets let's say making things "
        "the arrow back in the top left corner next to the text is very small. Uh fix it, fix other errors alike, fix it for every one")


class WorkTest(RouteWorld):
    def setUp(self):
        super().setUp()
        (self.main / "PROJECTS/Zen").mkdir(parents=True)
        registry.edit(lambda d: registry.add(d, "Zen", "Hub", "apps", code="PROJECTS/Zen"))

    def card(self, text, *script):
        r = self.say(text, *script)
        if not r.ask:
            return r.text
        a = json.loads(self.db.execute("SELECT action FROM asks WHERE id=?", (r.ask,)).fetchone()[0])
        self.db.execute("UPDATE asks SET answer='no' WHERE id=?", (r.ask,))
        return a["target"], a["project"], a["arguments"][0], a["arguments"][2]

    def test_orders_in_normal_speech_become_a_card(self):
        zen = "p-0002"
        for text, agent in ((LONG, "builder"), ("fix the arrow in Zen", "builder"), ("Can you go into Zen and fix the arrow", "builder"),
                            ("I want you to use a local model to fix the arrow in Zen", "builder"), ("uh, repair the clock inside Zen please", "builder"),
                            ("check the code in Zen for errors", "checker"), ("review Zen", "checker")):
            got = self.card(text)
            self.assertEqual(got[:2], (agent, zen), text)
            self.assertEqual(got[3].split(":")[0], "ollama")
        self.assertEqual(FakeSession.sent, [])  # no model is needed to understand these

    def test_a_card_waits_and_a_spoken_yes_starts_it(self):
        self.say("fix the arrow in Zen")
        self.assertIn("waits for your yes", self.say("Are you doing it?").text)
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)
        self.assertIn("in the queue as job", self.say("yes").text)
        self.assertEqual(self.db.execute("SELECT agent, goal FROM jobs").fetchone()[1], "fix the arrow in Zen")
        self.assertIn("The builder", self.say("are you working on it?").text)

    def test_fix_it_takes_the_sentence_before_along(self):
        self.say("In Zen the arrow next to the text is much too small and too low", ("answer", "That sounds annoying."))
        agent, project, goal, _ = self.card("fix it with a local model")
        self.assertEqual((agent, project), ("builder", "p-0002"))
        self.assertIn("much too small", goal)

    def test_it_asks_for_the_project_once(self):
        self.assertEqual(self.say("fix the broken button").text, "Which project is it in?")
        self.assertEqual(self.card("Zen")[:3], ("builder", "p-0002", "fix the broken button"))

    def test_a_promise_starts_nothing_so_it_becomes_a_card(self):
        self.assertEqual(self.card("Make the clock in Zen bigger", ("answer", "I will make the clock bigger."), ("answer", "I will."))[:2], ("builder", "p-0002"))
        self.assertEqual(self.card("Change the arrow in Zen", ("start_job", {"agent": "builder", "project": "Zen", "goal": "Change the arrow in Zen"}))[:2], ("builder", "p-0002"))
        self.assertEqual(self.card("Change the colour of the clock in Zen", ("start_job", {"agent": "builder", "project": "Zen", "goal": "Change the clock's colour in Zen"}))[:2], ("builder", "p-0002"))

    def test_its_own_program_is_closed(self):
        self.say("I want Zen to be darker", ("answer", "Good idea."))
        self.assertEqual(self.card("add a new command to yourself"), route.CLOSED)

    def test_questions_and_talk_are_not_orders(self):
        for text in ("How do I fix the arrow in Zen?", "What is Zen?", "Why did you build Zen?", "I fixed the arrow in Zen yesterday"):
            self.assertEqual(self.card(text, ("answer", "Like this.")), "Like this.", text)

    def test_the_model_that_is_named(self):
        self.assertEqual(self.card("use qwen to fix the arrow in Zen")[3], "ollama:qwen3.5:9b")
        catalog.choose(self.db, "ollama:deepseek-chat:9b")  # it only chats, so another one does the work
        self.assertNotIn("uncensored", self.card("fix the arrow in Zen")[3])

    def test_the_helper_only_when_it_is_named(self):
        self.assertEqual(self.card("ask the helper to sort my downloads")[0], "helper")

    def test_other_commands_stay_what_they_were(self):
        self.assertEqual(self.say("Corvus, open Zen").text, "Zen is open")
        self.assertIn("In the calendar", self.say("add fix the bike to my calendar on Friday").text)


class HelperTest(AgentWorld):
    def setUp(self):
        super().setUp()
        self.own = self.main / "own"
        for f in ("Downloads", "Desktop"):
            (self.own / f).mkdir(parents=True)
        (self.own / "Downloads/a.pdf").write_bytes(b"1")
        (self.own / "Downloads/setup.exe").write_bytes(b"2")
        # the test's own folders are inside its main folder, which is never so on a real PC
        found = {f.name: Path(os.path.realpath(f)) for f in self.own.iterdir()}
        p = mock.patch.object(guard.paths, "personal", lambda: found)
        p.start()
        self.addCleanup(p.stop)

    def helper(self, goal="Sort my downloads"):
        return hands.Hands(self.db, jobs.get(self.db, self.job("helper", goal)), recycle=self.bin.append)

    def test_moves_files_and_puts_them_back(self):
        h = self.helper("Sort my downloads, and put the papers on my desktop")
        self.assertEqual(h.move_file("Downloads/a.pdf", "Downloads/Papers/a.pdf"), "Moved")
        self.assertEqual(h.move_file("Downloads/setup.exe", "Downloads/Programs/setup.exe"), "Moved")  # a program may be moved
        self.assertEqual(h.move_file("Downloads/Papers/a.pdf", "Desktop/a.pdf"), "Moved")
        number = h.job["id"]
        jobs.finish(self.db, number, "Done", whole=True, proof="a.py is changed")
        self.assertEqual(hands.undo(self.db, number, self.bin.append)["left"], [])
        self.assertEqual((self.own / "Downloads/a.pdf").read_bytes(), b"1")
        self.assertTrue((self.own / "Downloads/setup.exe").is_file())
        self.assertFalse(hands.can_undo(number))

    def test_never_on_top_of_another_and_never_a_new_ending(self):
        self.assertIn("Keep it inside Downloads", self.helper().move_file("Downloads/a.pdf", "Desktop/a.pdf"))
        self.db.execute("UPDATE jobs SET state='done'")
        h = self.helper("Move a.pdf to the desktop")
        (self.own / "Desktop/a.pdf").write_bytes(b"other")
        self.assertIn("already", h.move_file("Downloads/a.pdf", "Desktop"))
        self.assertIn("ending", h.move_file("Downloads/a.pdf", "Downloads/a.exe"))
        self.assertEqual((self.own / "Desktop/a.pdf").read_bytes(), b"other")

    def test_many_at_once_and_no_stand_ins(self):
        h = self.helper()
        self.assertEqual(h.move_files("Downloads/a.pdf\nDownloads/none.txt", "Downloads/Papers"),
                         "Moved 1 of 2 files\nNot moved:\nDownloads/none.txt: Only single files can be moved, and there is no such file")
        self.assertIn("Nothing was saved", h.write_file("Downloads/b.pdf", "b"))

    def test_only_those_folders_and_nothing_that_starts(self):
        h = self.helper()
        for path in ("Desktop/run.bat", "Desktop/x.lnk", "Desktop/x.ps1"):
            with self.assertRaises(PermissionError):
                h.write_file(path, "x")
        with self.assertRaises(ValueError):
            h.read_file("PROJECTS/Game/a.py")
        for path in (str(self.main / "PROJECTS/Game/a.py"), "Downloads/../../PROJECTS/Game/a.py"):
            with self.assertRaises(PermissionError):
                h.read_file(path)
        with self.assertRaises(PermissionError):
            h.move_file("Downloads/a.pdf", str(self.main / "PROJECTS/Game/a.pdf"))
        self.assertEqual(guard.decide(guard.Action("write", "builder", "p-0001", str(self.own / "Desktop/x.txt")), Scope()).verdict, "refuse")

    def test_deletes_only_when_the_order_says_so(self):
        self.helper_tools = self.helper().tools()
        self.assertNotIn("delete_file", [t.name for t in self.helper_tools])
        self.assertNotIn("write_file", [t.name for t in self.helper_tools])
        self.db.execute("UPDATE jobs SET state='done'")
        self.assertIn("delete_file", [t.name for t in self.helper("Delete old files in my downloads").tools()])


class SearchTest(AgentWorld):
    def test_finds_lines_but_never_in_closed_files(self):
        (self.game / ".env").write_text("two=secret", encoding="utf-8")
        h = hands.Hands(self.db, jobs.get(self.db, self.job()))
        self.assertEqual(h.search_files("TWO"), "a.py, line 2: two")
        self.assertEqual(h.search_files("two", "a.py"), "a.py, line 2: two")
        self.assertIn("nearest is from line 1", h.edit_file("a.py", "onee", "x"))


class KeepTest(AgentWorld):
    def test_a_local_model_cant_replace_a_long_file_by_a_few_lines(self):
        text = "\n".join(f"line {n}" for n in range(40))
        (self.game / "long.css").write_text(text, encoding="utf-8")
        h = hands.Hands(self.db, jobs.get(self.db, self.job()))
        self.assertIn("Nothing was saved", h.write_file("long.css", "a {}"))
        self.assertEqual((self.game / "long.css").read_text(encoding="utf-8"), text)
        self.assertEqual(h.write_file("long.css", text + "\na {}"), "Saved")
        self.assertEqual(h.write_file("new.css", "a {}"), "Saved")


class NativeTest(AgentWorld):
    """A model that calls tools by itself."""

    def test_calls_from_card_to_answer(self):
        class Native:
            native, script, heard = True, [("", [("edit_file", {"path": "a.py", "old": "one", "new": "1"})]), ("Done now", []),
                                           ("", [("finish", {"answer": "Changed a.py", "done": "yes"})])], []

            def __init__(self, *a):
                self.messages = [{"role": "system", "content": ""}]

            def start(self): pass
            def stop(self): pass

            def act(self, message, tools):
                self.heard.append(message)
                if "Not finished yet" in message["content"]:
                    return "", [("finish", {"answer": "Changed a.py", "done": "yes"})]
                return self.script.pop(0)

        with mock.patch.object(ollama, "Session", Native):
            job = self.work(self.job())
        self.assertEqual((job["state"], job["answer"]), ("done", "Changed a.py"))
        self.assertEqual((self.game / "a.py").read_text(), "1\ntwo\n")
        self.assertEqual([m["role"] for m in Native.heard], ["user", "tool", "user", "tool"])
        self.assertIn("-one\n+1", Native.heard[3]["content"])  # its own change next to the order
        self.assertIn("The goal is still: Fix it", Native.heard[1]["content"])

    def test_the_result_is_told(self):
        ask = orders.order(self.db, "checker", "p-0001", "Look")
        guard.answer(self.db, ask, True, spoken=False)
        n = orders.accept(self.db, ask)
        jobs.start_next(self.db, {})
        self.assertIsNone(orders.report(self.db, n))
        jobs.finish(self.db, n, "All right", whole=True, proof="It looked at 2 things")
        self.assertEqual(orders.report(self.db, n), "The checker is done in Game: All right")


if __name__ == "__main__":
    unittest.main()
