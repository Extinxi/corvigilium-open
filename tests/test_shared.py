import io
import unittest
from unittest import mock

from apps import run
from core import calendar, checkup, engine, jobs, shared
from models import catalog
from tests.test_apps import FakePC
from tests.test_registry_index import World
from tests.test_route import RouteWorld
from ui.bridge import Bridge

ICS = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:a\r\nDTSTART;VALUE=DATE:20270110\r\nSUMMARY:Trip\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"


class SharedTest(World):
    def setUp(self):
        super().setUp()
        self.gives = ICS

        def answer(opener, request, timeout):
            if isinstance(self.gives, Exception):
                raise self.gives
            return io.BytesIO(self.gives)
        p = mock.patch("urllib.request.OpenerDirector.open", answer)
        p.start()
        self.addCleanup(p.stop)

    def titles(self):
        return [r[0] for r in self.db.execute("SELECT title FROM calendar")]

    def test_add_lose_the_net_and_remove(self):
        self.assertEqual(shared.add(self.db, "School", "webcal://plan.example.com/a.ics"), 1)
        self.gives = OSError("no net")
        shared.refresh(self.db)
        self.assertEqual((self.titles(), shared.links(self.db)[0]["problem"]), (["Trip"], "It couldn't be reached or read"))
        with self.assertRaises(PermissionError):
            calendar.remove(self.db, self.db.execute("SELECT uid FROM calendar").fetchone()[0])
        shared.remove(self.db, "School")
        self.assertEqual((self.titles(), shared.links(self.db)), ([], []))

    def test_wrong_links(self):
        for link in ("http://plan.example.com/a.ics", "https://192.168.1.1/a.ics", "https://router.local/a", "file:///c:/x.ics"):
            with self.assertRaises(ValueError, msg=link):
                shared.add(self.db, "", link)
        with self.assertRaises(ValueError):  # a good address that sends us home
            shared._SameRules().redirect_request(None, None, 302, "", {}, "https://10.0.0.1/")
        self.gives = b"<html>"
        with self.assertRaises(ValueError):
            shared.add(self.db, "", "https://plan.example.com/a.ics")
        self.assertEqual(shared.links(self.db), [])

    def test_the_window_never_sees_the_link(self):
        ui = Bridge(run.Programs(FakePC()))
        ui.share_add("", "https://plan.example.com/secret.ics")
        self.assertEqual(ui.shared_calendars()["data"], [{"name": "plan.example.com", "problem": None}])
        place = self.main / "out.ics"
        ui._pick_file = lambda save: str(place)
        calendar.add(self.db, "Mine", "2027-01-05T10:00")
        ui.calendar_save()
        ui._close()
        self.assertIn(b"SUMMARY:Mine", place.read_bytes())
        self.assertNotIn(b"Trip", place.read_bytes())


class LocalOnlyTest(RouteWorld):
    def test_nothing_is_sent(self):
        catalog.put(self.db, "claude.signed_in", "yes")
        self.assertIn("is on", self.say("local only").text)
        with mock.patch("models.claude.Session", side_effect=AssertionError("sent")):
            self.assertIn("I send nothing", self.say("What is this?", claude=True).text)
        with mock.patch.object(self.corvus.control, "run", return_value=run.Result(True, "Searched")) as did:  # the owner's own search in Zen
            self.assertEqual(self.say("search for cats").text, "Searched")
            self.assertEqual(did.call_count, 1)
            self.assertIn("Local only is on", self.say("I'm so bored today, open something nice", ("open", {"name": "youtube.com"})).text)  # picked by a model
            self.assertEqual(did.call_count, 1)
        with mock.patch.object(checkup, "SOURCES", {"github": ("GitHub", lambda *a: self.fail("asked"))}):
            self.assertEqual(checkup.run(self.db)["not_checked"], [{"source": "GitHub", "why": "Local only is on"}])
        self.assertIn("is off", self.say("local only off").text)
        self.assertFalse(shared.local_only(self.db))


class GameTest(World):
    def tearDown(self):
        self.engine.stop()  # Windows can't delete the folder while the lock is open
        super().tearDown()

    def test_game_gets_the_card_and_claude_waits(self):
        on = [False]
        e = engine.Engine(game=lambda: on[0])
        self.engine = e
        self.add("Hub", folder=".")
        with mock.patch.object(catalog, "let_go", return_value=True) as off, mock.patch.object(catalog, "wake") as wake:
            for state in (False, True, True, False):
                on[0] = state
                e._game(self.db)
        self.assertEqual((off.call_count, wake.call_count), (1, 1))

        catalog.put(self.db, "model.chosen", catalog.AUTO)  # "auto" is a choice and not a model, so the one it uses is let go
        for pick, asked in ({"return_value": {"id": "ollama:small:4b"}}, 1), ({"side_effect": catalog.NotAvailable("none")}, 0):
            e.playing, on[0] = False, True
            with mock.patch.object(catalog, "auto", **pick), mock.patch.object(catalog.ollama, "loaded", return_value=["small:4b"]), mock.patch.object(catalog.ollama, "ask") as ask:
                e._game(self.db)
            self.assertEqual((ask.call_count, e.again), (asked, bool(asked)))

        number = jobs.add(self.db, "p-0001", "builder", "claude:opus", "goal", "done", approved_by="owner", max_steps=5, max_minutes=5)
        self.db.execute("UPDATE jobs SET state='running' WHERE id=?", (number,))
        catalog.put(self.db, "local_only", "on")
        catalog.put(self.db, "claude.signed_in", "yes")
        e._jobs(self.db)
        self.assertEqual((jobs.get(self.db, number)["state"], jobs.get(self.db, number)["tries"]), ("paused", 0))


if __name__ == "__main__":
    unittest.main()
