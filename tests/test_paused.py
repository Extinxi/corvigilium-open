"""A paused project says nothing by itself, and everything comes back when it is unpaused."""
import json
from datetime import date, datetime, timedelta
from unittest import mock

from core import calendar, checkup, engine, guard, jobs, orders, registry
from sources import github
from tests.test_route import FakeSession, RouteWorld

DAY = date.today()


class PausedTest(RouteWorld):
    def setUp(self):
        super().setUp()
        (self.main / "VAULTS/Morning/Published/Posts").mkdir(parents=True)

        def change(d):
            d["vaults"].append({"name": "Morning Minute", "folder": "Morning"})
            d["projects"][0].update(vault="Morning Minute", folder=".")
        registry.edit(change)
        self.note("Morning", "Published/Posts/P.md", f"---\ntype: post\npost_date: {DAY}\n---\n")
        self.other = self.add("Kit")
        p = mock.patch.object(github, "collect", lambda *a: [])
        p.start()
        self.addCleanup(p.stop)

    def shown(self):
        return json.dumps(checkup.read(self.db, DAY))

    def test_by_words_both_ways(self):
        checkup.run(self.db, DAY)
        self.assertIn("three Shorts", self.shown())
        self.assertEqual(self.say("Pause Morning Minute.").text, "Morning Minute is paused. I say nothing about it until you unpause it")
        self.assertNotIn("Morning", self.shown())
        self.assertNotIn("Shorts", self.say("today").text)
        self.assertEqual(self.say("pause Morning Minute").text, "Morning Minute is paused already")
        checkup.run(self.db, DAY)
        self.assertNotIn("Shorts", self.shown())
        self.assertIn("isn't paused any more", self.say("Can you unpause Morning Minute?").text)
        self.assertIn("three Shorts", self.shown())  # at once, without a new checkup
        for off, on in (("put Morning Minute on pause", "resume Morning Minute"), ("set Morning Minute to paused", "take Morning Minute off pause")):
            self.say(off)
            self.assertEqual(registry.paused(), {"p-0001"}, off)
            self.say(on)
            self.assertEqual(registry.paused(), set(), on)
        self.assertEqual(FakeSession.sent, [])

    def test_music_is_still_music(self):
        with mock.patch.object(self.corvus, "_card", lambda m: mock.Mock(text=f"{m.app}.{m.command}", by="command", ask=None, choices=[], steps=[])):
            self.assertEqual([self.say(x).text for x in ("pause", "pause the music", "resume the music", "continue", "pause the video")],
                             ["liner.pause", "liner.pause", "liner.resume", "liner.resume", "pc.video_pause"])
        self.assertEqual(registry.paused(), set())

    def test_a_failed_source_is_silent_too(self):
        with mock.patch.dict(checkup.SOURCES, {"posts": ("Morning Minute", mock.Mock(side_effect=RuntimeError("gone")))}):
            checkup.run(self.db, DAY)
            self.assertIn("gone", self.shown())
            registry.pause("p-0001", True)
            self.assertNotIn("Morning", self.shown())

    def test_questions_jobs_and_models(self):
        ask = orders.order(self.db, "builder", "p-0001", "Make a Short")
        calendar.add(self.db, "Morning Minute day", f"{DAY + timedelta(1)}T10:00", project="p-0001")
        self.assertIn("Morning Minute day", self.corvus._message("x", False))
        registry.pause("p-0001", True)
        today = checkup.read(self.db, DAY)
        self.assertEqual(today["asks"], [])
        self.assertNotIn("Morning Minute day", self.corvus._message("x", False))
        self.assertIn("Morning Minute (paused)", self.corvus.instructions())
        self.assertEqual(self.say("yes", ("answer", "Good"), spoken=True).text, "Good")  # not a yes to something that isn't shown
        with self.assertRaisesRegex(ValueError, "paused"):
            orders.order(self.db, "builder", "p-0001", "More")
        registry.pause("p-0001", False)
        self.assertEqual([a["id"] for a in checkup.read(self.db, DAY)["asks"]], [ask])
        self.assertIsNone(guard.answer(self.db, ask, True, spoken=False))

    def test_reminders_and_running_work_wait(self):
        now = datetime.now(calendar.ZoneInfo(calendar.ZONE)).replace(tzinfo=None)
        soon = (now + timedelta(minutes=5)).isoformat(timespec="minutes")
        calendar.add(self.db, "Upload", soon, remind_minutes=10, project="p-0001")
        calendar.add(self.db, "Call", soon, remind_minutes=10)
        job = jobs.add(self.db, "p-0001", "builder", "ollama:x", "Cut", "cut", approved_by="owner", max_steps=5, max_minutes=5)
        jobs.start_next(self.db, {})
        registry.pause("p-0001", True)
        self.assertEqual([e["title"] for e in calendar.reminders(self.db)], ["Call"])
        e = engine.Engine()
        self.addCleanup(e.stop)
        e.workers[job] = mock.Mock()
        e.workers[job].thread.is_alive.return_value = True
        e._jobs(self.db)
        self.assertEqual(jobs.get(self.db, job)["state"], "paused")
        e.workers[job].stop.assert_called()
        registry.pause("p-0001", False)
        self.assertEqual([e["title"] for e in calendar.reminders(self.db)], ["Upload"])  # its time isn't over yet
        self.assertEqual([j["id"] for j in jobs.start_next(self.db, {}, resting=registry.paused())], [job])

    def test_what_cant_be_paused(self):
        registry.edit(lambda d: d["projects"][1].update(state="finished"))
        self.assertEqual(self.say("pause Kit").text, "Kit is finished, so there is nothing to pause")
        registry.edit(lambda d: d["projects"][1].update(state="active", folder=".", vault="Hub"))
        self.assertIn("can't be paused", self.say("pause Kit").text)  # the hub is Corvigilium itself
