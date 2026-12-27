"""Tasks on a schedule and goals in rounds: read from a sentence, done once when due, checked by someone else, and never with the mouse."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

from core import route, tasks, tools
from tests.test_route import RouteWorld

NOW = datetime(2026, 12, 25, 14, 0)  # a Friday


class ReadTest(unittest.TestCase):
    def test_times(self):
        for text, task, due, repeats in (
                ("every friday at 16 sort my downloads", "sort my downloads", "2026-12-25T16:00", "FREQ=WEEKLY"),
                ("sort my downloads every friday at 13", "sort my downloads", "2027-01-01T13:00", "FREQ=WEEKLY"),
                ("every morning tell me what is in my calendar", "tell me what is in my calendar", "2026-12-26T08:00", "FREQ=DAILY"),
                ("every weekday at 7:30 open spotify", "open spotify", "2026-12-28T07:30", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"),
                ("Can you check my disk space every 2 hours", "check my disk space", "2026-12-25T16:00", "FREQ=HOURLY;INTERVAL=2"),
                ("turn off the internet at 22:00", "turn off the internet", "2026-12-25T22:00", None),
                ("in 20 minutes mute the pc", "mute the pc", "2026-12-25T14:20", None),
                ("turn on dark mode tomorrow at 18", "turn on dark mode", "2026-12-26T18:00", None)):
            got = tasks.read(text, NOW)
            self.assertIsNotNone(got, text)
            self.assertEqual((got["text"], got["due"].isoformat(timespec="minutes"), got["repeats"]), (task, due, repeats), text)

    def test_what_belongs_in_the_calendar(self):
        for text in ("football every tuesday at 5", "call mom every sunday at 5", "clean my room every friday at 4", "dentist on friday at two", "check the oven at 6",
                     "remind me to buy milk tomorrow at 9", "read every day at 20", "every minute check my disk", "what is on friday", "make dinner at 18", "move the dentist in my calendar to Friday at three", "sort my downloads"):
            self.assertIsNone(tasks.read(text, NOW), text)

    def test_goals(self):
        m = tasks.GOAL.fullmatch("keep working on my downloads until every file is in a folder")
        self.assertEqual((m["x"], m["until"]), ("my downloads", "every file is in a folder"))
        self.assertEqual(tasks.GOAL.fullmatch("sort my downloads and keep going until every file is in a folder")["y"], "sort my downloads")
        self.assertIsNone(tasks.GOAL.fullmatch("how long until christmas"))


class RunTest(RouteWorld):
    def setUp(self):
        super().setUp()
        self.told, self.busy = [], False
        self.runner = tasks.Runner(self.corvus, self.told.append, lambda: self.busy)
        self.did = []
        patch = mock.patch.object(route.Corvus, "by_itself", lambda c, text: self.did.append(text) or self.answer(c))
        patch.start()
        self.addCleanup(patch.stop)
        self.answer = lambda c: route.Reply("Sorted", made=True)

    def go(self):
        self.runner.round(self.db)
        if self.runner.thread:
            self.runner.thread.join(10)

    def row(self, number):
        return dict(self.db.execute("SELECT * FROM tasks WHERE id=?", (number,)).fetchone())

    def test_once_and_again(self):
        once = tasks.add(self.db, "sort my downloads", due=tasks.clock() - timedelta(minutes=1))
        self.go()
        self.go()
        self.assertEqual((self.did, self.told, self.row(once)["state"]), (["sort my downloads"], ["Sorted"], "done"))
        again = tasks.add(self.db, "check my disk", due=tasks.clock() - timedelta(minutes=1), repeats="FREQ=DAILY")
        self.go()
        self.go()
        self.assertEqual((len(self.did), self.row(again)["state"]), (2, "waiting"))
        self.assertGreater(self.row(again)["due"], tasks.clock().isoformat())

    def test_not_in_a_game_and_not_much_too_late(self):
        tasks.add(self.db, "sort my downloads", due=tasks.clock())
        self.busy = True
        self.go()
        self.assertEqual(self.did, [])
        old = tasks.add(self.db, "mute the pc", due=tasks.clock() - timedelta(days=2))
        self.busy = False
        self.go()
        self.assertNotIn("mute the pc", self.did)
        self.assertIn("the PC was off", self.told[0])
        self.assertEqual(self.row(old)["state"], "done")

    def test_a_goal_goes_on_until_the_check_agrees(self):
        tasks.add(self.db, "sort my downloads", until="no loose files")
        looks = iter([(False, "2 loose files"), (False, "1 loose file"), (True, "")])
        with mock.patch.object(tasks, "check", lambda *a: next(looks)):
            self.go()
        self.assertEqual(len(self.did), 3)
        self.assertIn("1 loose file", self.did[2])
        self.assertIn("after 3 rounds", self.told[0])

    def test_a_goal_that_stands_still_ends_honestly(self):
        number = tasks.add(self.db, "sort my downloads", until="no loose files")
        with mock.patch.object(tasks, "check", lambda *a: (False, "a locked file")):
            self.go()
        self.assertEqual((len(self.did), self.row(number)["state"]), (2, "failed"))
        self.assertIn("didn't reach", self.told[0])

    def test_what_needs_a_yes_waits(self):
        self.answer = lambda c: route.Reply("Shall I delete it for good", choices=["Yes, do it", "No"])
        tasks.add(self.db, "empty my downloads", due=tasks.clock())
        self.go()
        self.assertIn("needs your answer", self.told[0])
        self.assertIsNone(self.corvus.waiting)

    def test_alone_there_is_no_mouse_and_no_new_task(self):
        self.corvus.alone = 5
        box = tools.Toolbox(self.corvus, "take over and draw", False, 5, "ollama:x")
        self.assertIn("Refused", box.use("take_over", {"task": "draw"}))
        self.assertIn("Refused", box.use("later", {"do": "plan", "task": "x", "when": "every day at 8"}))

    def test_in_the_talk(self):
        r = self.say("every friday at 16 sort my downloads")
        self.assertIn("Every Friday at 16:00 I will sort my downloads", r.text)
        self.assertIn("sort my downloads", self.say("what have you scheduled").text)
        self.assertIn("cancelled", self.say("cancel the schedule").text)
        self.assertEqual(tasks.open_ones(self.db), [])
        self.say("keep working on my downloads until every file is in a folder")
        self.assertEqual(tasks.open_ones(self.db)[0]["until"], "every file is in a folder")
        self.assertIn("cancelled", self.say("stop the goal").text)

    def test_the_tool(self):
        box = tools.Toolbox(self.corvus, "plan it", False, 5, "ollama:x")
        self.assertIn("Tomorrow", box.use("later", {"do": "plan", "task": "write a summary of my notes", "when": "tomorrow at 8"}).replace("tomorrow", "Tomorrow"))
        self.assertIn("didn't work", box.use("later", {"do": "plan", "task": "x", "when": "sometime"}))
        box.outside = True
        self.assertIn("Refused", box.use("later", {"do": "plan", "task": "x", "when": "tomorrow at 8"}))

    def test_cut_off_by_a_restart(self):
        number = tasks.add(self.db, "sort my downloads")
        self.db.execute("UPDATE tasks SET state='running'")
        tasks.after_restart(self.db)
        self.assertEqual(self.row(number)["state"], "failed")


if __name__ == "__main__":
    unittest.main()
