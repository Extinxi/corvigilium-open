"""Agents may improve the app on a copy. Everything around it stays closed, and only a click puts a change in."""
import subprocess
from pathlib import Path
from unittest import mock

from core import guard, hands, jobs, orders, own, registry
from tests.test_agents import AgentWorld

FILES = {"ui/page/app.js": "const a = 1;\nconst b = 2;\n", "ui/page/style.css": "a { color: red }\n", "core/when.py": "import re\n\ndef day(x):\n    return x\n",
         "core/guard.py": "RULE = 1\n", "app.py": "x = 1\n", "tests/test_when.py": "ok = 1\n"}


class OwnTest(AgentWorld):
    def setUp(self):
        super().setUp()
        self.app = self.main / "PROJECTS/Me"
        for name, text in FILES.items():
            (self.app / name).parent.mkdir(parents=True, exist_ok=True)
            (self.app / name).write_bytes(text.encode())
        for w in (["init", "-q"], ["config", "user.email", "a@b.c"], ["config", "user.name", "T"], ["config", "core.autocrlf", "false"], ["add", "."], ["commit", "-qm", "first"]):
            subprocess.run(["git", *w], cwd=self.app, check=True, capture_output=True)
        registry.edit(lambda d: registry.add(d, "Me", "Hub", "apps", code="PROJECTS/Me"))
        self.me = next(p["id"] for p in registry.projects(registry.load()) if p["name"] == "Me")
        p = mock.patch.object(own, "APP", self.app.resolve())
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: own.shutil.rmtree(own.place(1).parent, ignore_errors=True))
        self.n = self.order()
        self.copy = own.prepare(self.n)
        self.hands = hands.Hands(self.db, jobs.get(self.db, self.n), orders.scope_of(jobs.get(self.db, self.n)))
        self.ran = []

    def order(self):
        return jobs.add(self.db, self.me, "builder", "local:x", "Make it blue", "It is blue", approved_by="owner", max_steps=20, max_minutes=5)

    def boxed(self, job, words, folder, seconds):
        self.ran.append((words, {f.relative_to(folder).as_posix(): f.read_text() for f in folder.rglob("*") if f.is_file()}))
        return "OK\n(It ended well.)", {}

    def end(self):
        self.db.execute("UPDATE jobs SET state='done', answer='Blue now' WHERE id=?", (self.n,))

    def offer(self, run=None):
        self.end()
        with mock.patch.object(own, "_script", lambda *a: None):
            text = own.propose(self.db, self.n, run or self.boxed)
        row = self.db.execute("SELECT id, voice_ok FROM asks WHERE action LIKE '{\"kind\": \"own\"%' ORDER BY id DESC").fetchone()
        return text, row

    def test_works_on_the_copy_and_only_open_files(self):
        self.assertEqual(self.hands.write_file("ui/page/style.css", "a { color: blue }\n"), "Saved")
        self.assertEqual((self.app / "ui/page/style.css").read_text(), FILES["ui/page/style.css"])
        for closed in ("core/guard.py", "app.py", "core/new.py", "ui/page/deep/x.js", "ui/bridge.py", "ui/page/three.min.js", "apps/cards.json", "agents/access.json", "requirements.txt", "tests/test_guard.py"):
            with self.subTest(closed):
                with self.assertRaises(PermissionError):
                    self.hands.write_file(closed, "x")
        with self.assertRaises(PermissionError):
            self.hands.write_file(str(self.app / "ui/page/style.css"), "x")
        self.assertEqual((self.app / "ui/page/style.css").read_text(), FILES["ui/page/style.css"])

    def test_goes_in_after_a_click_and_out_again(self):
        self.hands.write_file("ui/page/style.css", "a { color: blue }\n")
        text, ask = self.offer()
        self.assertIn("ready", text)
        self.assertEqual(ask["voice_ok"], 0)
        self.assertIn("+a { color: blue }", own.shown(self.db, ask["id"])["diff"])
        with self.assertRaises(PermissionError):
            own.apply(self.db, ask["id"])  # nobody has said yes
        guard.answer(self.db, ask["id"], True, spoken=False)
        self.assertIn("It's in", own.apply(self.db, ask["id"]))
        self.assertEqual((self.app / "ui/page/style.css").read_text(), "a { color: blue }\n")
        self.assertTrue(hands.can_undo(self.n))
        hands.undo(self.db, self.n, self.bin.append)
        self.assertEqual((self.app / "ui/page/style.css").read_text(), FILES["ui/page/style.css"])

    def test_what_goes_in_is_what_was_shown(self):
        self.hands.write_file("ui/page/style.css", "a { color: blue }\n")
        _, ask = self.offer()
        guard.answer(self.db, ask["id"], True, spoken=False)
        (self.copy / "ui/page/style.css").write_text("a { color: green }\n")
        with self.assertRaises(PermissionError):
            own.apply(self.db, ask["id"])
        (self.copy / "ui/page/style.css").write_text("a { color: blue }\n")
        (self.app / "ui/page/style.css").write_text("mine\n")
        with self.assertRaises(ValueError):
            own.apply(self.db, ask["id"])
        self.assertEqual((self.app / "ui/page/style.css").read_text(), "mine\n")

    def test_lines_that_reach_out_are_refused(self):
        good = FILES["core/when.py"]
        for line in ("import subprocess", "from os import system", "x = eval('1')", "y = open('a')", "z = day.__globals__", "getattr(re, 'a')", "import pathlib", "compile('1', '', 'eval')", "import re as r, os", "from . import guard", "def ("):
            with self.subTest(line):
                self.assertTrue(own.reaches_out({"core/when.py": (good, good + line + "\n")}))
        self.assertIsNone(own.reaches_out({"core/when.py": (good, good + "DAYS = re.compile('mon')\n")}))
        js = FILES["ui/page/app.js"]
        for line in ("pywebview.api.answer(1, true)", "ask('answer', 1, true)", "fetch('//a.b')", "window['py' + 'webview']", "el.click()", "el.innerHTML = x", "import('x')", "setTimeout('x', 1)"):
            with self.subTest(line):
                self.assertTrue(own.reaches_out({"ui/page/app.js": (js, js + line + "\n")}))
        self.assertIsNone(own.reaches_out({"ui/page/app.js": (js, js + "const c = a + b;\n")}))
        self.assertTrue(own.reaches_out({"ui/page/style.css": ("", "a { background: url(https://a.b/c.png) }")}))
        self.assertIsNone(own.reaches_out({"ui/page/style.css": ("", "a { color: blue }")}))

    def test_a_long_line_may_be_changed_but_not_given_more(self):
        old = "const go = () => ask('state').then(answer => { show(answer); draw(answer); paint(answer); }); " * 5
        self.assertIsNone(own.reaches_out({"ui/page/app.js": (old, old.replace("paint(answer)", "wipe(answer)", 1))}))
        self.assertTrue(own.reaches_out({"ui/page/app.js": (old, old + "ask('answer', 1, true)")}))
        self.assertTrue(own.reaches_out({"ui/page/app.js": (old, old.replace("ask('state')", "ask('answer', 1, true)", 1))}))

    def test_not_offered_when_the_tests_fail_and_they_are_the_old_ones(self):
        self.hands.write_file("tests/test_when.py", "ok = 'easier'\n")
        self.hands.write_file("ui/page/style.css", "a { color: blue }\n")
        text, ask = self.offer(lambda *a: (self.boxed(*a), ("FAIL: test_x\n(It ended with an error.)", {}))[1])
        self.assertIn("test_x", text)
        self.assertIsNone(ask)
        self.assertEqual(self.ran[0][1]["tests/test_when.py"], FILES["tests/test_when.py"])

    def test_a_closed_file_changed_some_other_way_stops_it(self):
        (self.copy / "core/guard.py").write_text("RULE = 0\n")
        text, ask = self.offer()
        self.assertIn("core/guard.py is closed", text)
        self.assertIsNone(ask)

    def test_the_checker_reads_the_same_copy(self):
        self.end()
        c = orders.check_after(self.db, self.n)
        self.assertEqual(orders.scope_of(jobs.get(self.db, c)).copy, str(self.copy))

    def test_every_agent_test_is_in_the_box_list(self):
        here = {p.stem for p in Path(__file__).parent.glob("test_*.py")}
        self.assertEqual(here - {t for g in own.TESTS for t in g}, {"test_agents", "test_checkup", "test_own"})
