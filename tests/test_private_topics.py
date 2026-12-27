"""Private topics stay on the PC and are answered from whole notes. Numbers are read from exports, and contradictions need two true quotes."""
import json
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from core import calendar, clash, figures, files, helps, index, memory, recall, registry, said, tools, topics
from core.route import Reply
from models import catalog
from tests.test_route import RouteWorld

PLAN = "---\ntype: private\nprivate: true\nasks: [violin, practice]\n---\n# Practice\n\n## Monday\n- Scales: 20 minutes\n"
LOG = "---\ntype: private\nprivate: true\nasks: [tempo, violin]\n---\n# Log\n\n- 2026-12-01 | tempo | 80\n"


class TopicsTest(RouteWorld):
    def setUp(self):
        super().setUp()
        self.note("Hub", "Private/Music/Practice.md", PLAN)
        self.log = self.note("Hub", "Private/Music/Log.md", LOG)

    def private(self, text):
        return [r["private"] for r in self.db.execute("SELECT private FROM said WHERE text=?", (text,))]

    def ask(self, text, **more):
        seen = []
        with mock.patch.object(self.corvus, "_model", lambda t: seen.append((self.corvus.file_text, self.corvus.private, self.corvus.file_local)) or Reply("Scales", by="ollama:x")):
            return self.corvus.hear(text, **more), seen

    def test_a_question_gets_the_whole_note_and_is_private(self):
        reply, seen = self.ask("What do I practice today?")
        self.assertIn("Scales: 20 minutes", seen[0][0])
        self.assertIn(f"Today is {datetime.now():%A}", seen[0][0])
        self.assertEqual(seen[0][1:], (True, True))
        self.assertIn("your private notes: Practice", reply.source)
        self.assertEqual(self.private("What do I practice today?"), [1])
        self.assertEqual((self.corvus.file_text, self.corvus.file_local), ("", False))

    def test_other_questions_are_left_alone(self):
        for text in ("Who built the first violin?", "What is the weather today?", "Practice makes perfect"):
            self.assertIsNone(topics.about(text) if "?" in text else None, text)

    def test_claude_never_gets_it(self):
        catalog.put(self.db, "claude.signed_in", "yes")
        catalog.put(self.db, "model.chosen", "claude:opus")
        with mock.patch.object(self.corvus, "_claude_session", side_effect=AssertionError("sent to Claude")), mock.patch.object(self.corvus, "_local", lambda m, t: Reply("Scales", by=m["id"])):
            self.assertTrue(self.corvus.hear("What do I practice on Monday?").by.startswith("ollama:"))
            self.corvus.hear("What do I practice on Monday?", claude=True)

    def test_claude_sees_no_private_entries(self):
        calendar.add(self.db, "Violin lesson", f"{date.today()}", repeats="FREQ=DAILY", details="Private topic Music")
        calendar.add(self.db, "Dentist", f"{date.today() + timedelta(3)}")
        self.assertIn("Violin lesson (every day); ", self.corvus._coming_up())
        self.assertNotIn("Violin", self.corvus._coming_up(claude=True))
        self.assertIn("Dentist", self.corvus._coming_up(claude=True))
        for by, there in (("ollama:x", True), ("claude:x", False)):
            self.assertEqual("Violin" in tools.Toolbox(self.corvus, "what is on", True, 1, by).calendar("show"), there)
        r = self.corvus.hear("what do I have today?")
        self.assertIn("Violin lesson", r.text)
        self.assertEqual(self.db.execute("SELECT private FROM said WHERE id=?", (r.number,)).fetchone()[0], 1)

    def test_log_and_undo(self):
        r = self.corvus.hear("log tempo 92")
        self.assertEqual(r.text, "Logged: tempo, 92. Last time: 80 on 2026-12-01")
        self.assertTrue(self.log.read_text(encoding="utf-8").endswith(f"- {date.today()} | tempo | 92\n"))
        self.assertEqual(self.private("log tempo 92"), [1])
        self.corvus.hear("undo")
        self.assertNotIn("92", self.log.read_text(encoding="utf-8"))
        self.assertIn("| tempo | 80", self.log.read_text(encoding="utf-8"))

    def test_what_a_log_line_can_look_like(self):
        for said_, want in (("long jump 4 m 3 tries", ("long jump", "4 m 3 tries")), ("height: 41.5 cm today", ("height", "41.5 cm")), ("4 m on long jump", ("long jump", "4 m")), ("scales at 92", ("scales", "92"))):
            self.assertEqual(topics.read_log(said_), want)
        self.assertIsNone(topics.LOGS.fullmatch("log in to Steam"))
        self.assertIsNone(topics.LOGS.fullmatch("log out"))
        with self.assertRaises(ValueError):
            topics.log("visits", "4")

    def test_add_words_and_files(self):
        self.assertIn("Added to your private notes about Music", self.corvus.hear("add this to my music notes: new strings in March").text)
        i = self.corvus.add_file("songs.txt", b"Song A and Song B")["id"]
        self.corvus.hear("add this to my music notes", files=[i])
        later = (topics.folder() / "Music" / topics.LATER).read_text(encoding="utf-8")
        self.assertIn("new strings in March", later)
        self.assertIn("Song A and Song B", later)
        self.assertEqual(later.count("private: true"), 1)
        self.assertIn("What shall I add", self.corvus.hear("add this to my music notes").text)

    def test_a_new_topic(self):
        self.assertIn("Money", self.corvus.hear("make a private topic called money").text)
        self.assertIn("private: true", (topics.folder() / "Money/Money.md").read_text(encoding="utf-8"))
        self.assertIn("there already", self.corvus.hear("make a private topic called money").text)
        self.assertIn("Music (Log, Practice)", self.corvus.hear("show my private topics").text)

    def test_the_search_for_claude_leaves_it_out(self):
        index.sync(self.db, registry.vault_dirs(registry.load()))
        self.assertTrue(any(h["kind"] == "note" for h in recall.find(self.db, "violin practice scales")))
        self.assertFalse(any(h["kind"] == "note" for h in recall.find(self.db, "violin practice scales", for_claude=True)))

    def test_the_backup_has_them(self):
        from core import backup
        import zipfile
        with zipfile.ZipFile(backup.make(self.db)) as z:
            self.assertIn("Private - Music - Practice.md", z.namelist())


class FiguresTest(RouteWorld):
    def test_exports_of_several_kinds(self):
        day = date(2026, 12, 27)
        self.assertEqual(figures.read("Date,Video Views,Likes\nDecember 25,\"1,204\",3\nDecember 26,1300,4\n", day), {"Video Views": {"2026-12-25": 1204, "2026-12-26": 1300}, "Likes": {"2026-12-25": 3, "2026-12-26": 4}})
        self.assertEqual(figures.read("Timestamp;Breakdown;Value\n2026-12-25T00:00:00Z;Visits;5\n2026-12-25T00:00:00Z;Sessions;6\n2026-12-26T00:00:00Z;Visits;7\n", day), {"Visits": {"2026-12-25": 5, "2026-12-26": 7}, "Sessions": {"2026-12-25": 6}})
        self.assertEqual(list(figures.read("Date,Visits\n01/12/2026,1\n02/12/2026,2\n03/12/2026,3\n", day)["Visits"]), ["2026-12-01", "2026-12-02", "2026-12-03"])
        self.assertEqual(list(figures.read("Date,Visits\n12/01/2026,1\n12/02/2026,2\n12/03/2026,3\n", day)["Visits"]), ["2026-12-01", "2026-12-02", "2026-12-03"])
        self.assertEqual(figures.read("--- Sheet Views ---\nA1: Date | B1: Views\nA2: 2026-12-25 | B2: 14\nA3: 2026-12-26\n", day), {"Views": {"2026-12-25": 14}})
        with self.assertRaises(ValueError):
            figures.read("Name,Age\nAnn,4\nBo,5\n", day)

    def test_added_asked_and_in_the_morning(self):
        game, now = self.add("Moon Game"), datetime.now()
        rows = "\n".join(f"{now.date() - timedelta(d)},{100 if d < 7 else 50}" for d in range(14))
        i = self.corvus.add_file("export.csv", f"Date,Visits\n{rows}\n".encode())["id"]
        r = self.corvus.hear("add these numbers to Moon Game", files=[i])
        self.assertIn("14 days", r.text)
        self.assertIn("100% up", r.text)
        self.assertIn("Visits 100", self.corvus.hear("how are the numbers for Moon Game?").text)
        self.assertIn("Numbers: Moon Game: Visits 100", helps.morning(self.db, now, None))
        registry.pause(game["id"], True)
        self.assertNotIn("Numbers", helps.morning(self.db, now, None))
        registry.pause(game["id"], False)
        self.assertNotIn("Numbers", helps.morning(self.db, now + timedelta(days=30), None))


class FakeMeaning:
    cut = staticmethod(lambda text: [text])
    hits = []

    @classmethod
    def search(cls, words, k, kinds):
        return cls.hits


class ClashTest(RouteWorld):
    A, B = "The shop opens at nine every day", "The shop opens at ten every day"

    def look(self, *answers):
        answers = list(answers)
        with mock.patch.object(catalog, "for_work", lambda d: {"name": "m"}):
            return clash.look(self.db, meaning=FakeMeaning, think=lambda *a: answers.pop(0) if answers else {"about": "", "from_a": "", "from_b": "", "contradict": False})

    def test_two_true_quotes_both_ways(self):
        memory.add(self.db, [self.A])
        memory.add(self.db, [self.B])
        rows = [r["text"] for r in memory.current(self.db)]
        one = {"thing_in_1": "x", "thing_in_2": "x", "one_and_the_same": True}
        yes = {"about": "opening time", "from_a": rows[0], "from_b": rows[1], "contradict": True}
        back = {**yes, "from_a": rows[1], "from_b": rows[0]}
        self.assertEqual(len(self.look(yes, back, one)), 1)
        self.assertEqual(self.look({**yes, "from_b": "The shop never opens at all"}, back), [])
        self.assertEqual(self.look(yes, {**back, "contradict": False}), [])
        self.assertEqual(self.look(yes, back, {**one, "one_and_the_same": False}), [])
        self.assertEqual([r["text"] for r in memory.current(self.db)], rows)

    def test_history_and_private_are_left_out(self):
        memory.add(self.db, ["The owner keeps the boat key in the blue drawer"])
        for path, top in (("History/Old.md", ""), ("Plan.md", "status: done"), ("Secret.md", "private: true"), ("Now.md", "status: active")):
            self.note("Hub", path, f"---\n{top or 'type: note'}\n---\nThe boat key is in the red drawer")
        index.sync(self.db, registry.vault_dirs(registry.load()))
        with mock.patch.object(FakeMeaning, "hits", [("note", f"Hub/{p}", "The boat key is in the red drawer", 0.9) for p in ("History/Old.md", "Plan.md", "Secret.md", "Now.md")]):
            self.assertEqual({b["where"] for _, b in clash.pairs(self.db, FakeMeaning)}, {"Hub/Now.md"})

    def test_once_a_week(self):
        from core import db
        now, told = datetime(2026, 12, 27, 12), []
        run = lambda base, stopped: [{"about": "x"}]
        go = lambda at, **m: clash.weekly(db.connect, at, lambda base, *a: told.append(a), run=run, **m)
        self.assertTrue(go(now))
        with clash.BUSY:
            pass
        self.assertFalse(go(now + timedelta(days=6)))
        self.assertTrue(go(now + timedelta(days=7)))
        with clash.BUSY:
            pass
        self.assertEqual(len(told), 2)
        self.assertIn("1 thing in your notes", told[0][2])
        self.assertIn("nothing that contradicts", clash.listed(self.db))


class DeviceTest(unittest.TestCase):
    def test_one_at_a_time_at_the_sound_device(self):
        import threading
        import time
        from voice import device
        inside, most = [], []

        class Stream:
            def busy(self):
                inside.append(1)
                most.append(len(inside))
                time.sleep(0.002)
                inside.pop()
            start = stop = close = busy

        def use():
            for _ in range(5):
                with device.opened(Stream):
                    pass
        threads = [threading.Thread(target=use) for _ in range(4)]
        [t.start() for t in threads]
        [t.join(20) for t in threads]
        self.assertEqual((max(most), len(most)), (1, 60))


if __name__ == "__main__":
    unittest.main()
