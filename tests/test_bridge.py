import json
import re
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from apps import run
from core import guard, jobs, log, registry, route
from models import catalog
from tests.test_apps import FakePC
from tests.test_registry_index import World
from tests.test_route import MODELS, FakeSession
from ui.bridge import Bridge


class BridgeTest(World):
    def setUp(self):
        super().setUp()
        self.add("Hub", folder=".")
        self.add("Empty")
        self.note("Hub", "A.md", "[[B]] text")
        self.note("Hub", "B.md", "")
        self.sync()
        self.ui = Bridge(run.Programs(FakePC()))

    def tearDown(self):
        self.ui._close()
        super().tearDown()

    def get(self, r):
        json.dumps(r)  # the window only gets plain data
        self.assertTrue(r["ok"], r)
        return r["data"]

    def test_present_state_then_only_news(self):
        log.write(self.db, "handoff", "p-0001", "old letter", to_project="p-0002")
        b = self.get(self.ui.begin())
        self.assertEqual([(h["name"], h["lit"], h["needs"], h["failed"]) for h in b["homes"]],
                         [("Hub", True, 0, False), ("Empty", False, 0, False)])
        self.assertEqual(self.get(self.ui.newer(b["last"]))["events"], [])
        log.write(self.db, "job_failed", "p-0002", "x")
        a = guard.Action("send", "corvus", "p-0002", "x")
        n = guard.ask(self.db, a, guard.decide(a), "Send it?")
        self.assertEqual([e["type"] for e in self.get(self.ui.newer(b["last"]))["events"]], ["job_failed", "needs_you"])
        home = self.get(self.ui.homes())[1]
        self.assertEqual((home["lit"], home["needs"], home["failed"]), (True, 1, True))
        self.get(self.ui.answer(n, True))
        self.assertEqual(self.ui.answer(n, True), {"ok": False, "say": "That question isn't open any more"})
        self.assertEqual(self.get(self.ui.homes())[1]["needs"], 0)

    def test_the_window_has_three_buttons_and_no_more(self):
        got = []
        self.ui._window = got.append
        self.assertTrue(all(self.ui.window_do(x)["ok"] for x in ("min", "max", "close")))
        self.assertFalse(self.ui.window_do("quit")["ok"])
        self.assertEqual(got, ["min", "max", "close"])

    def test_one_apartment_and_its_notes(self):
        p = self.get(self.ui.project("p-0001"))
        self.assertEqual(([n["title"] for n in p["notes"]], p["links"]), (["A", "B"], [["Hub", "A.md", "Hub", "B.md"]]))
        self.assertEqual(self.get(self.ui.note("Hub", "A.md"))["linked"], [("Hub", "B.md")])
        for vault, path in (("Hub", "../../../data/x.md"), ("Hub", "A.txt"), ("No", "A.md"), ("Hub", ".env/x.md"), ("Hub", "gone.md")):
            self.assertFalse(self.ui.note(vault, path)["ok"], path)

    def test_calendar(self):
        uid = self.get(self.ui.day_add("Choir", "2027-02-01T10:00", None, {"source": "ics", "remind_minutes": 5}))
        self.assertEqual([e["title"] for e in self.get(self.ui.days("2027-02-01", "2027-02-01"))], ["Choir"])
        self.get(self.ui.day_remove(uid))
        self.assertEqual(self.get(self.ui.day_undo()), "Choir")
        self.assertEqual(self.ui.day_add("", "2027-02-01"), {"ok": False, "say": "It needs a title"})

    def test_stop_while_answering(self):
        started, go = threading.Event(), threading.Event()
        self.ui._corvus.meaning = None  # stopping while it plans is in test_understand.py

        def slow():
            started.set()
            go.wait(5)
            return ("notes", {"do": "write in inbox", "text": "no"})
        FakeSession.script = [slow]
        jobs.add(self.db, "p-0001", "builder", "ollama:x", "g", "d", approved_by="owner", max_steps=1, max_minutes=1)
        jobs.start_next(self.db, {})
        with mock.patch.object(route.ollama, "Session", FakeSession), \
                mock.patch.object(catalog, "everything", lambda db: {"models": MODELS, "chosen": None, "problems": []}):
            catalog.choose(self.db, "ollama:qwen3.5:9b")
            got = []
            t = threading.Thread(target=lambda: got.append(self.ui.hear("Do something hard")))
            t.start()
            self.assertTrue(started.wait(5))
            self.assertIn("still answering", self.ui.hear("And this")["say"])
            self.assertEqual(self.get(self.ui.stop()), [1])
            go.set()
            t.join(5)
        self.assertEqual(self.get(got[0])["text"], "Stopped")

    def test_no_technical_messages(self):
        with mock.patch.object(registry, "load", side_effect=OSError("[Errno 13] C:\\x")):
            self.assertEqual(self.ui.homes(), {"ok": False, "say": "That didn't work"})

    def test_today(self):
        self.assertEqual(self.get(self.ui.today())["day"], date.today().isoformat())



    def test_the_look_and_what_was_said_by_voice(self):
        self.get(self.ui.set_look("plain"))
        self.assertEqual(self.ui._setting("look"), "plain")
        self.assertFalse(self.ui.set_look("../x")["ok"])
        self.assertIsNone(self.get(self.ui.newer(0))["spoken"])
        self.assertFalse(self.get(self.ui.newer(0))["update"])
        with mock.patch("core.version.here", lambda: "new"):
            self.assertTrue(self.get(self.ui.newer(0))["update"])
        self.ui._spoken("today")
        now = self.get(self.ui.newer(0))["spoken"]
        self.assertEqual((now["n"], now["heard"], now["reply"]["show"]), (1, "today", {"page": "today"}))


class PageTest(unittest.TestCase):
    """The page may only show words in ways that can't run code, and only its own files."""

    def test_words_are_harmless_and_nothing_comes_from_outside(self):
        folder = Path(__file__).resolve().parent.parent / "ui/page"
        page, app = (folder / "index.html").read_text("utf-8"), (folder / "app.js").read_text("utf-8")
        self.assertIn("default-src 'none'", page)
        for name in re.findall(r'(?:src|href)="([^"#]+)"', page):
            self.assertTrue((folder / name).is_file(), name)
        self.assertEqual(app.count("innerHTML"), 1)  # only in `put`
        for bad in ("outerHTML", "insertAdjacentHTML", "document.write", "eval(", "http://", "https://", "fetch("):
            self.assertNotIn(bad, app)
        calls = set(re.findall(r"\bask\('(\w+)'", app + (folder / "boot.js").read_text("utf-8")))
        for name in calls:
            self.assertTrue(hasattr(Bridge, name), name)

if __name__ == "__main__":
    unittest.main()
