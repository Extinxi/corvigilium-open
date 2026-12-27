"""Helps before being asked: what happens in a pretend week, and that nothing is said twice, in a game, in a call or too often."""
import json
import unittest
from datetime import datetime, timedelta
from unittest import mock

from core import helps, tools
from models import catalog
from tests.test_route import RouteWorld

MONDAY = datetime(2027, 1, 4, 0, 0)


class HelpsTest(RouteWorld):
    def setUp(self):
        super().setUp()
        self.told, self.m = [], helps.Moment(MONDAY)
        self.helper = helps.Helper(lambda text, loud: self.told.append((self.m.now, text, loud, self.m)), lambda: self.m, look=lambda *a: {"has": False})

    def test_a_pretend_week(self):
        """Five minutes at a time through seven days, with school dates, promises, watches, games and calls."""
        with mock.patch.object(helps.calendar, "between", self.days), mock.patch.object(helps.tasks, "clock", lambda: self.m.now):
            for day in range(7):
                for n in range(6):  # far more than three things with a time limit, every day
                    helps.offer(self.db, "watch", f"w{day}-{n}", f"Thing {day}-{n} happened", MONDAY + timedelta(days=day, hours=23))
            for step in range(7 * 24 * 12):
                now = MONDAY + timedelta(minutes=5 * step)
                h = now.hour + now.minute / 60
                self.m = helps.Moment(now, still=9999 if h < 7 or 8 <= h < 15 or h >= 23 else (3 if step % 3 else 40), game=19 <= h < 21, call=17 <= h < 18, full=21 <= h < 22)
                self.helper.round(self.db)
        loud = [t for t in self.told if t[2]]
        by_day = {}
        for t in loud:
            by_day[t[0].date()] = by_day.get(t[0].date(), 0) + 1
        self.assertTrue(by_day)
        self.assertLessEqual(max(by_day.values()), 3)
        for now, text, is_loud, m in self.told:
            self.assertFalse(m.game or m.call or m.full or m.away, text)
            self.assertFalse(is_loud and m.busy, text)
        words = [t[1] for t in self.told]
        self.assertEqual(len(words), len(set(words)))
        for day in range(7):
            for n in range(6):
                self.assertLessEqual(sum(f"Thing {day}-{n} " in w for w in words), 1)
        self.assertEqual(sum(w.startswith("Good morning") for w in words), 7)
        self.assertEqual(sum("English essay" in w and w.startswith("English essay") or "Worth a look" in w and "English essay is" in w.split("Worth a look")[1] or w.startswith("While") and "English essay" in w for w in words), 1)

    @staticmethod
    def days(db, first, last):
        e = {"title": "English essay", "starts": "2027-01-07", "source": "note", "project": None, "uid": "e"}
        return [e] if first <= datetime(2027, 1, 7).date() <= last else []

    def test_never_this_twice_turns_the_kind_off(self):
        a, b = (helps.offer(self.db, "tidy", k, k) for k in "ab")
        helps.answer(self.db, a, "never", MONDAY)
        self.assertIsNotNone(helps.offer(self.db, "tidy", "c", "c"))
        self.assertIn("stop suggesting", helps.answer(self.db, b, "never", MONDAY))
        self.assertIsNone(helps.offer(self.db, "tidy", "d", "d"))
        self.assertEqual(helps.waiting(self.db, MONDAY), [])
        helps.turn_on(self.db, "tidy")
        self.assertIsNotNone(helps.offer(self.db, "tidy", "d", "d"))

    def test_not_now_comes_back_once(self):
        a = helps.offer(self.db, "tidy", "a", "Sort it")
        helps._shown(self.db, [{"id": a}], MONDAY)
        helps.answer(self.db, a, "not now", MONDAY)
        self.assertEqual(helps.waiting(self.db, MONDAY + timedelta(hours=2)), [])
        later = MONDAY + timedelta(days=1, hours=1)
        self.assertEqual(len(helps.waiting(self.db, later)), 1)
        helps._shown(self.db, [{"id": a}], later)
        self.assertEqual(helps.waiting(self.db, later + timedelta(days=5)), [])

    def test_watching(self):
        looks = {"seen": {"price": 900.0}}
        look = lambda *a: looks["seen"]
        helps.watch(self.db, "the lamp", "price", "https://shop.example/lamp", "500", look=look)
        helps.round_of_watches(self.db, helps.tasks.clock() + timedelta(minutes=1), look)
        self.assertEqual(helps.waiting(self.db, MONDAY), [])
        looks["seen"] = {"price": 450.0}
        late = helps.tasks.clock() + timedelta(hours=3)
        helps.round_of_watches(self.db, late, look)
        helps.round_of_watches(self.db, late + timedelta(days=1), look)
        self.assertEqual([r["text"] for r in helps.waiting(self.db, late)], ["The lamp: the price is 450"])

    def test_what_happened(self):
        row = lambda kind, seen, until="": {"kind": kind, "seen": json.dumps(seen), "until": until}
        self.assertIn("downloaded", helps.happened(row("download", {"half": ["a.zip.part"], "names": ["a.zip.part"]}), {"half": [], "names": ["a.zip"]}))
        self.assertIsNone(helps.happened(row("download", {"half": ["a.zip.part"], "names": ["a.zip.part"]}), {"half": ["a.zip.part"], "names": ["a.zip.part", "b.tmp"]}))
        self.assertIn("2.1", helps.happened(row("release", {"mark": "2.0"}), {"mark": "2.1"}))
        self.assertIsNone(helps.happened(row("release", {"mark": "2.0"}), {"mark": ""}))
        self.assertIn("there", helps.happened(row("file", {"there": False, "size": 0, "changed": 0}), {"there": True, "size": 1, "changed": 1}))
        for text, n in (("Now kr 1 299,00 only", 1299), ("499,- today", 499), ("$19.99", 19.99), ("NOK 2.499", 2499), ("no price", None)):
            self.assertEqual(helps.price(text), n, text)

    def test_sentences(self):
        read = helps.read_watch
        self.assertEqual((read("tell me when the price on https://shop.no/lamp is under 500 kr") or {}).get("until"), "500")
        self.assertEqual((read("let me know when blender.org/download has a new version") or {}).get("kind"), "release")
        self.assertEqual((read("tell me when https://a.no/x says sold out") or {}).get("until"), "sold out")
        self.assertEqual((read("tell me when job 12 is done") or {}).get("target"), "12")
        self.assertIsNone(read("tell me when the war ended"))

    def test_promises(self):
        for text, title in (("I have to hand in the essay on Friday", "Hand in the essay"), ("ugh, I'll call the dentist tomorrow", "Call the dentist")):
            self.assertEqual((helps.promise(text, MONDAY) or {}).get("title"), title, text)
        for text in ("Do I have to go on Friday?", "I have to say it was good", "remind me that I have to run tomorrow", "I will never do it", "I have to clean my room"):
            self.assertIsNone(helps.promise(text, MONDAY), text)

    def test_a_promise_is_offered_once(self):
        r = self.say("I have to hand in the essay on Friday", ("answer", "Good luck with it."), ("answer", "Good luck with it."))
        self.assertIn("in your calendar for", r.text)
        self.assertIn("In the calendar", self.say("Yes").text)
        r = self.say("I have to hand in the essay on Friday", ("answer", "You can do it."), ("answer", "You can do it."))
        self.assertNotIn("in your calendar for", r.text)

    def test_the_tool_and_local_only(self):
        box = tools.Toolbox(self.corvus, "tell me when it is cheaper", False, 3, "ollama:x")
        catalog.put(self.db, "local_only", "on")
        self.assertIn("Local only", box.use("tell_me_when", {"kind": "price", "what": "the lamp", "target": "https://shop.example/x"}))
        catalog.put(self.db, "local_only", "off")
        with mock.patch.object(helps, "see", lambda *a: {"price": 900.0}):
            self.assertIn("900", box.use("tell_me_when", {"kind": "price", "what": "the lamp", "target": "https://shop.example/x", "until": "500"}))


if __name__ == "__main__":
    unittest.main()
