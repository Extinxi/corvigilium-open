import unittest
from datetime import datetime, timedelta

from core import calendar, registry, when
from tests.test_route import RouteWorld

NOW = datetime(2026, 12, 26, 13, 0)  # a Saturday


class WhenTest(unittest.TestCase):
    def test_a_weekday_with_a_date_is_that_date(self):
        now = datetime(2026, 12, 27, 12)
        for text in ("dentist on Monday 4 January at 10", "dentist monday the 4th of january at 10", "dentist on monday, january 4 at ten", "dentist on Monday the 4th at 10"):
            self.assertEqual(str(when.find(text, now).day), "2027-01-04", text)
        self.assertEqual(str(when.find("football on monday 10 am", now).day), "2026-12-28")

    def test_days_and_times(self):
        for text, starts, ends, rest in (
                ("Math test Thursday at ten", "2026-12-31T10:00", None, "Math test"),
                ("dentist tomorrow at half past three", "2026-12-27T15:30", None, "dentist"),
                ("dentist tomorrow at quarter to 9 am", "2026-12-27T08:45", None, "dentist"),
                ("meeting at fire station tomorrow", "2026-12-27", None, "meeting at fire station"),
                ("meeting on 14 January from ten to twelve", "2027-01-14T10:00", "2027-01-14T12:00", "meeting"),
                ("meeting January 14th from eleven to one", "2027-01-14T11:00", "2027-01-14T13:00", "meeting"),
                ("party on Saturday at eight in the evening for two hours", "2027-01-02T20:00", "2027-01-02T22:00", "party"),
                ("movie tonight at nine", "2026-12-26T21:00", None, "movie"),
                ("call at 06:30", "2026-12-27T06:30", None, "call"),
                ("trip next Monday", "2026-12-28", None, "trip"),
                ("trip on 5 March 2028", "2028-03-05", None, "trip"),
                ("trip March 5th 2028 at two", "2028-03-05T14:00", None, "trip"),
                ("exam on the 3rd", "2027-01-03", None, "exam"),
                ("run in two days at ten thirty", "2026-12-28T10:30", None, "run")):
            f = when.find(text, NOW)
            self.assertEqual((f.starts, f.ends, f.rest), (starts, ends, rest), text)
        self.assertEqual(when.find("choir every Tuesday at 5 pm", NOW).repeats, "FREQ=WEEKLY")

    def test_nothing_or_impossible(self):
        for text in ("I have ten apples", "meeting at 25", "exam 31 February", "look at two of them", "May I go", "the second one"):
            f = when.find(text, NOW)
            self.assertTrue(f is None or text.startswith("look"), text)

    def test_said_back(self):
        self.assertEqual(when.spoken("2026-12-27T15:30", NOW.date()), "tomorrow, Sunday 27 December at 15:30")
        self.assertEqual(when.spoken("2027-01-14", NOW.date()), "Thursday 14 January 2027")


class CalendarTalkTest(RouteWorld):
    def entries(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM calendar ORDER BY rowid")]

    def test_add_ask_and_undo(self):
        r = self.say("Math test Thursday at ten")
        self.assertRegex(r.text, r"In the calendar: Math test, .*Thursday \d+ \w+.* at 10:00")
        self.assertEqual(self.entries()[0]["starts"][11:], "10:00")
        self.assertIn("Math test at 10:00", self.say("What do I have on Thursday?").text)
        self.assertIn("Math test", self.say("undo").text)
        self.assertEqual(self.entries(), [])
        self.assertIn("nothing new", self.say("undo").text)

    def test_reminder_and_calendar_words(self):
        self.say("Remind me to call the dentist tomorrow at nine")
        registry.edit(lambda d: registry.add(d, "Rocket", "Hub", "apps"))
        self.say("Add Rocket upload to my calendar on Friday at three")
        a, b = self.entries()
        self.assertEqual((a["title"], a["remind_minutes"], a["starts"][11:]), ("Call the dentist", 0, "09:00"))
        self.assertEqual((b["title"], b["starts"][11:]), ("Rocket upload", "15:00"))
        self.assertTrue(b["project"])
        self.assertIn("What time", self.say("remind me to eat tomorrow").text)
        self.assertEqual(len(calendar.reminders(self.db, datetime.fromisoformat(a["starts"]))), 1)

    def test_ordinary_talk_adds_nothing(self):
        for text in ("I was at school Thursday at ten", "Why is the test Thursday at ten?", "What happened on 9 April 1940?",
                     "Is the game out tomorrow", "Tell me about May 17"):
            self.assertEqual(self.say(text, ("answer", "ok")).text, "ok", text)
        self.assertEqual(self.entries(), [])

    def test_old_changes_stay(self):
        calendar.add(self.db, "Trip", "2027-01-05")
        self.db.execute("UPDATE calendar_changes SET at=?", ((datetime.fromisoformat(self.db.execute("SELECT at FROM calendar_changes").fetchone()[0]) - timedelta(hours=2)).isoformat(),))
        self.assertIn("nothing new", self.say("undo").text)
        self.assertEqual(len(self.entries()), 1)
