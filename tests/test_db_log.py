import sqlite3
import tempfile
import unittest
from pathlib import Path

from core import db, log


class LogTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = db.connect(Path(self.dir.name) / "t.db")

    def tearDown(self):
        self.db.close()
        self.dir.cleanup()

    def job(self, project, agent, state="running", key=None):
        self.db.execute(
            "INSERT INTO jobs(project,agent,model,goal,done_when,max_steps,max_minutes,state,created,schedule_key)"
            " VALUES(?,?,'m','g','d',1,1,?,'t',?)", (project, agent, state, key))

    def test_log_cannot_be_changed(self):
        log.write(self.db, "file_changed", "p-0001", "x")
        for sql in ("UPDATE events SET text='y'", "DELETE FROM events"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(sql)
        self.assertEqual(log.newer_than(self.db, 0)[0]["text"], "x")

    def test_newer_than(self):
        first = log.write(self.db, "file_changed", "p-0001", "a")
        log.write(self.db, "handoff", "p-0001", "b", to_project="p-0002")
        self.assertEqual([e["text"] for e in log.newer_than(self.db, first)], ["b"])

    def test_handoff_needs_a_target(self):
        with self.assertRaises(sqlite3.IntegrityError):
            log.write(self.db, "handoff", "p-0001", "b")

    def test_one_writer_per_project(self):
        self.job("p-0001", "builder")
        self.job("p-0001", "checker")
        self.job("p-0002", "builder")
        with self.assertRaises(sqlite3.IntegrityError):
            self.job("p-0001", "librarian")

    def test_same_schedule_only_once(self):
        self.job("p-0001", "builder", "waiting", "checkup-1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.job("p-0002", "builder", "waiting", "checkup-1")

    def test_reopen_and_copy(self):
        log.write(self.db, "file_changed", "p-0001", "kept")
        again = db.connect(Path(self.dir.name) / "t.db")
        self.assertEqual(log.last_id(again), 1)
        again.close()
        copy = db.daily_copy(self.db, Path(self.dir.name) / "copies", "2026-12-26")
        other = db.connect(copy)
        self.assertEqual(log.newer_than(other, 0)[0]["text"], "kept")
        other.close()


if __name__ == "__main__":
    unittest.main()
