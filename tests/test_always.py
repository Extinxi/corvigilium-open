"""Always there: it comes back after a forced stop in the middle of work and says so, what it did can be undone, and a backup can be restored."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import keeper
from core import backup, calendar, db, memory, record, tools
from tests.test_route import RouteWorld

HOME = Path(__file__).resolve().parent.parent
APP = """
import os, sys, time
sys.path.insert(0, sys.argv[1])
from core import db, record, said
base = db.connect()
words = record.begun(base)
if "--fault" in sys.argv:
    open(sys.argv[2], "w", encoding="utf-8").write(words)
    record.ended(base); sys.exit(0)
said.save(base, "you", "sort my pictures by year")
record.write(base, "Moved 12 pictures to 2025", why="sort my pictures by year", model="ollama:x")
open(sys.argv[2] + ".pid", "w").write(str(os.getpid()))
time.sleep(60)
"""


class KeeperTest(unittest.TestCase):
    def test_a_forced_stop_in_the_middle(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            app, out, notes = Path(d) / "a.py", Path(d) / "out.txt", []
            app.write_text(APP, encoding="utf-8")

            def kill():
                until = time.monotonic() + 30
                while time.monotonic() < until and not Path(f"{out}.pid").exists():
                    time.sleep(0.05)
                time.sleep(0.2)
                subprocess.run(["taskkill", "/F", "/PID", Path(f"{out}.pid").read_text()], capture_output=True) if os.name == "nt" else os.kill(int(Path(f"{out}.pid").read_text()), 9)
            import threading
            threading.Thread(target=kill, daemon=True).start()
            with mock.patch.dict(os.environ, {"CORVIGILIUM_DATA": d}):
                code = keeper.keep([sys.executable, "-X", "utf8", str(app), str(HOME), str(out)], [], sleep=lambda s: None, tell=notes.append)
            self.assertEqual(code, 0)
            self.assertIn("sort my pictures by year", out.read_text(encoding="utf-8"))
            self.assertIn("Moved 12 pictures", out.read_text(encoding="utf-8"))
            self.assertIn("The rest isn't", out.read_text(encoding="utf-8"))
            self.assertEqual(len(notes), 1)

    def test_it_gives_up_and_a_quit_is_a_quit(self):
        run = lambda code: keeper.keep([sys.executable, "-c", f"import sys; sys.exit({code})"], [], sleep=lambda s: None, tell=notes.append)
        notes = []
        self.assertEqual(run(3), 3)
        self.assertEqual(len(notes), 4)  # three faults, and that it stops
        self.assertEqual(run(0), 0)

    def test_a_restart_after_an_update(self):
        with tempfile.TemporaryDirectory() as d:
            seen = Path(d) / "n"
            code = f"import sys, pathlib; p = pathlib.Path(r'{seen}'); again = p.exists(); p.write_text('x'); sys.exit(0 if again else 42)"
            self.assertEqual(keeper.keep([sys.executable, "-c", code], [], sleep=lambda s: self.fail("waited")), 0)


class AlwaysTest(RouteWorld):
    def test_a_clean_end_says_nothing(self):
        self.assertEqual(record.begun(self.db), "")
        record.ended(self.db)
        self.assertEqual(record.begun(self.db), "")
        self.assertIn("stopped", record.begun(self.db))

    def test_what_did_you_do_today(self):
        docs = Path(self.dir.name).resolve() / "me/Documents"
        docs.mkdir(parents=True)
        (docs / "list.txt").write_text("milk\n")
        with mock.patch.object(tools.paths, "personal", lambda: {"Documents": docs}):
            self.say("put bread on my list file", ("change_files", {"do": "add lines", "files": ["Documents/list.txt"], "text": "bread"}), ("answer", "Bread is on the list."))
            self.say("add football on Friday at 17")
            self.say("add chess on Saturday at 12")
            for words in ("What did you do today?", "show me everything you did today", "what have you done today"):
                r = self.say(words)
                self.assertIn("list.txt", r.text, words)
                self.assertIn("ootball", r.text)
                self.assertEqual(r.show, {"page": "record"})
            rows = {r["what"].split()[0] + str(n): r for n, r in enumerate(record.on(self.db, date.today(), date.today()))}
            mine = [r for r in rows.values() if r["undo"]]
            self.assertEqual(len(mine), 3)
            file = next(r for r in mine if "list.txt" in r["what"])
            self.assertEqual((file["why"], file["model"]), ("put bread on my list file", "ollama:qwen3.5:9b"))
            self.assertIn("put back 1", record.undo(self.db, file["number"], self.corvus.recycle))
            self.assertEqual((docs / "list.txt").read_text(), "milk\n")
            ball = next(r for r in mine if "ootball" in r["what"])
            self.assertIn("ootball", record.undo(self.db, ball["number"], None))  # not the newest one, and only that one
            titles = [e["title"] for e in calendar.between(self.db, date.today(), date.today() + timedelta(8))]
            self.assertEqual([t for t in titles if "ootball" in t or "hess" in t], ["Chess"])
            with self.assertRaises(ValueError):
                record.undo(self.db, ball["number"], None)

    def test_forgetting_and_private(self):
        record.write(self.db, "Wrote about zebras", why="write about zebras")
        record.write(self.db, "Wrote my diary", why="diary", secretly=True)
        memory.forget(self.db, "zebras", [])
        self.assertEqual([r["what"] for r in self.db.execute("SELECT what FROM deeds")], ["Something you marked as private"])

    def test_a_backup_can_be_restored(self):
        memory.add(self.db, ["The owner likes otters"], source="test")
        self.db.execute("INSERT INTO seen(first,last,program,title,text) VALUES('a','b','c','secret screen','x')")
        made = backup.make(self.db)
        to = Path(self.dir.name) / "empty"
        backup.restore(made, to)
        with mock.patch.dict(os.environ, {"CORVIGILIUM_DATA": str(to)}):
            again = db.connect()
            self.assertIn("The owner likes otters", [r["text"] for r in memory.current(again)])
            self.assertEqual(again.execute("SELECT count(*) FROM seen").fetchone()[0], 0)
            again.close()
        with self.assertRaises(ValueError):
            backup.restore(made, to)  # it isn't empty now
        bad = Path(self.dir.name) / "bad.zip"
        with zipfile.ZipFile(made) as a, zipfile.ZipFile(bad, "w") as b:
            for n in a.namelist():
                b.writestr(n, a.read(n)[:-9] if n.endswith(".db") else a.read(n))
        with self.assertRaises(ValueError):
            backup.restore(bad, Path(self.dir.name) / "other")
        self.assertIn("file", backup.last(self.db))
        with self.assertRaises(ValueError):
            backup.choose(self.db, str(self.main / "VAULTS"))


if __name__ == "__main__":
    unittest.main()
