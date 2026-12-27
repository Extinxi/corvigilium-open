import subprocess
import sys
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from core import calendar, checkup, engine, log
from tests.test_registry_index import World


class EngineTest(World):
    def setUp(self):
        super().setUp()
        self.asked = []

        def source(name, fails):
            def collect(db, day):
                self.asked.append(name)
                if fails:
                    raise RuntimeError("no internet")
                return []
            return name, collect
        p = mock.patch.object(checkup, "SOURCES", {"good": source("good", False), "bad": source("bad", True)})
        p.start()
        self.addCleanup(p.stop)
        self.reminded = []
        self.engine = engine.Engine(self.reminded.append, lambda: self.time)

    def tearDown(self):
        self.engine.stop()  # Windows can't delete the folder while the lock is open
        super().tearDown()

    def test_only_one_copy(self):
        with self.assertRaises(engine.AlreadyOpen):
            engine.Engine()
        again = subprocess.run([sys.executable, "-c", "from core import engine; engine.Engine()"],
                               capture_output=True, text=True, cwd=Path(__file__).resolve().parent.parent)
        self.assertIn("already open", again.stderr)
        self.engine.stop()
        engine.Engine().stop()

    def test_runs_by_itself(self):
        self.add("Hub", folder=".")
        self.note("Hub", "A.md", "x")
        soon = datetime.now(calendar.ZoneInfo(calendar.ZONE)).replace(tzinfo=None) + timedelta(minutes=5)
        calendar.add(self.db, "Call", soon.isoformat(timespec="minutes"), remind_minutes=10)
        with mock.patch.object(engine, "LOOK", 0.05):
            self.engine.start()
            end = time.monotonic() + 10
            while self.engine.copied is None and time.monotonic() < end:
                time.sleep(0.02)
            self.note("Hub", "A.md", "changed")
            while not log.last_id(self.db) and time.monotonic() < end:
                time.sleep(0.02)
            self.engine.stop()
        self.assertEqual((self.engine.problems, [e["title"] for e in self.reminded]), ({}, ["Call"]))
        self.assertEqual((log.last_id(self.db), sorted(self.asked)), (1, ["bad", "good"]))
        self.assertEqual(self.engine.fresh, 3)  # notes, checkup, notes: each tells the window to look again

    def test_failed_source_is_asked_again_and_problems_do_not_stop_it(self):
        watcher = mock.Mock()
        watcher.round.side_effect = OSError("disk")
        for self.time in (0, 60, 1801):
            self.engine.round(self.db, watcher)
        self.assertEqual(sorted(self.asked), ["bad", "bad", "good"])
        self.assertIn("disk", self.engine.problems["search"])
        self.assertEqual((Path(self.dir.name) / "data/problems.log").read_text().count("Traceback"), 1)


if __name__ == "__main__":
    unittest.main()
