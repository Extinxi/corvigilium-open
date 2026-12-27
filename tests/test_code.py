"""The code workspace: it stays inside the project, writes over nothing by accident, and its Git does only what was ticked."""
import json
import re
import subprocess
import time
import unittest
from pathlib import Path
from unittest import mock

from core import code, hands, jobs
from tests.test_agents import LOCAL, AgentWorld
from tests.test_guard import link, unlink
from ui.code_bridge import CodeBridge

P = "p-0001"


class CodeWorld(AgentWorld):
    def setUp(self):
        super().setUp()
        self.far = self.main / "far.git"
        self.run_git("init", "-q", "--bare", str(self.far), at=self.main)
        for words in (["init", "-q", "-b", "main"], ["config", "user.name", "Test"], ["config", "user.email", "test@example.com"], ["config", "core.autocrlf", "false"], ["config", "commit.gpgsign", "false"],
                      ["remote", "add", "origin", str(self.far)], ["add", "-A"], ["commit", "-q", "-m", "First"]):
            self.run_git(*words)

    def run_git(self, *words, at=None):
        return subprocess.run(["git", *words], cwd=at or self.game, capture_output=True, text=True, check=True, creationflags=code.QUIET).stdout

    def put(self, name, text):
        (self.game / name).parent.mkdir(parents=True, exist_ok=True)
        (self.game / name).write_bytes(text.encode())


class FilesTest(CodeWorld):
    def test_it_stays_inside_and_away_from_secrets(self):
        self.put(".env", "KEY=1")
        self.put("sub/id_rsa", "x")
        link(self.game / "way", self.main / "PROJECTS/Other")
        self.addCleanup(unlink, self.game / "way")
        for bad in ("../Other/a.py", "way/a.py", ".env", "sub/id_rsa", ".git/config", "", ".", "C:/Windows/win.ini", "a.py:x", "//server/x"):
            with self.assertRaises((ValueError, PermissionError), msg=bad):
                code.read(P, bad)
            with self.assertRaises((ValueError, PermissionError), msg=bad):
                code.save(P, bad, "x", None)
        for bad in ("at:..", "at:../Game", "at:", "p-9999"):
            with self.assertRaises(ValueError, msg=bad):
                code.root(bad)
        self.assertNotIn("KEY", json.dumps(code.search(P, "KEY=")))
        self.assertFalse([f for f in code.files(P) if f.startswith(("way/", ".git/"))])

    def test_saving_keeps_line_ends_and_never_writes_over_a_newer_file(self):
        self.put("b.txt", "x\r\ny\r\n")
        f = code.read(P, "b.txt")
        mark = code.save(P, "b.txt", "x\nz\n", f["mark"])["mark"]
        self.assertEqual((self.game / "b.txt").read_bytes(), b"x\r\nz\r\n")
        self.put("b.txt", "someone else")
        for old in (mark, None):
            with self.assertRaises(ValueError):
                code.save(P, "b.txt", "mine", old)
        self.assertEqual((self.game / "b.txt").read_text(), "someone else")
        self.put("c.bin", "a\0b")
        self.put("d.txt", "x")
        (self.game / "d.txt").write_bytes(b"\xe6\xf8")
        for name in ("c.bin", "d.txt"):
            with self.assertRaises(ValueError):
                code.read(P, name)
        with self.assertRaises(ValueError):
            code.rename(P, "a.py", "b.txt")

    def test_search_and_problems(self):
        self.put("x.py", "def f(:\n")
        self.put("x.json", '{"a": 1,\n}')
        self.put("ok.yaml", "a: 1\n")
        self.put("two.md", "a\n<<<<<<< mine\nb\n")
        self.assertEqual({(p["path"], p["line"]) for p in code.problems(P)}, {("x.py", 1), ("x.json", 1), ("two.md", 2)})
        self.assertEqual([(f["path"], f["line"]) for f in code.search(P, "TWO")["found"]], [("a.py", 2)])
        self.assertEqual(code.search(P, "TWO", True)["count"], 0)


class GitTest(CodeWorld):
    def test_only_what_was_ticked_goes_in_and_push_reaches_the_other_side(self):
        self.put("a.py", "one\n2\n")
        self.put("new æ.txt", "n")
        self.put("*.py", "star") if Path("/").anchor == "/" else None
        s = code.status(P)
        self.assertEqual({f["path"]: f["state"] for f in s["files"] if f["path"] != "*.py"}, {"a.py": "changed", "new æ.txt": "new"})
        with self.assertRaises(ValueError):
            code.commit(P, "", ["a.py"])
        with self.assertRaises(ValueError):
            code.commit(P, "x", ["b.py"])
        n = code.commit(P, "Two is 2", ["a.py"])
        self.assertEqual(code.commit_files(P, n), ["a.py"])
        self.assertIn("new æ.txt", [f["path"] for f in code.status(P)["files"]])
        self.assertEqual((code.before(P, "a.py", f"{n}^"), code.before(P, "a.py", n), code.before(P, "new æ.txt")), ("one\ntwo\n", "one\n2\n", ""))
        code.push(P)
        self.assertEqual(self.run_git("log", "--format=%s", "main", at=self.far).split("\n")[0], "Two is 2")
        with self.assertRaises(ValueError):
            code.undo_commit(P)  # it is on the other side now
        code.commit(P, "Second", ["new æ.txt"])
        self.assertEqual((code.status(P)["ahead"], code.undo_commit(P), code.status(P)["ahead"]), (1, "Second", 0))
        self.assertTrue((self.game / "new æ.txt").is_file())

    def test_putting_back_goes_through_the_bin(self):
        self.put("a.py", "spoiled")
        self.put("extra.txt", "x")

        def recycle(path):
            self.bin.append(path.read_text())
            path.unlink()
        code.put_back(P, "a.py", recycle)
        code.put_back(P, "extra.txt", recycle)
        self.assertEqual(((self.game / "a.py").read_text(), self.bin, code.status(P)["files"]), ("one\ntwo\n", ["spoiled", "x"], []))
        with self.assertRaises(ValueError):
            code.put_back(P, "a.py", recycle)

    def test_branches_and_names_that_are_orders(self):
        code.switch(P, "try/it", True)
        self.assertEqual((code.status(P)["branch"], sorted(code.status(P)["branches"])), ("try/it", ["main", "try/it"]))
        for bad in ("-f", "a..b", "a b", "--orphan", ""):
            with self.assertRaises(ValueError):
                code.switch(P, bad)
        for bad in ("--output=x", "HEAD", "main", "abc1234 --x"):
            with self.assertRaises(ValueError):
                code.commit_files(P, bad)
        for bad in ("--help", "a/b/c", "x/..", "https://example.com/a/b", "a"):
            with self.assertRaises(ValueError):
                code.clone(bad)

    def test_what_git_says_never_shows_an_address(self):
        self.assertEqual(code._plain("hint: x\nfatal: could not read https://name:token@example.com/x.git now"), "could not read the address now")


class CompareTest(CodeWorld):
    def test_a_new_file_isnt_compared_with_nothing(self):
        """"Take it all back" once made such a file empty."""
        self.put("a.py", "one\n2\n")
        self.put("fresh.txt", "n")
        self.assertFalse(code.changes(P, "a.py")["new"])
        self.assertTrue(code.changes(P, "fresh.txt")["new"])
        with mock.patch.object(code, "has_git", lambda p: False):
            for f in (lambda: code.changes(P, "a.py"), lambda: code.github(P), lambda: code.open_new(P, "issue", "t", "x")):
                with self.assertRaises(ValueError):
                    f()


class AgentFlowTest(CodeWorld):
    def test_a_plan_sees_the_right_part_of_a_long_file(self):
        (code.root(P) / "long.py").write_text("\n".join(f"value_{n} = {n}" for n in range(3000)) + "\nZEPPELIN = 14\n", encoding="utf-8")
        text = code._for_plan(P, "Let the zeppelin wait longer")
        self.assertTrue(text.startswith("=== long.py ==="))
        self.assertIn("ZEPPELIN = 14", text)
        self.assertLess(len(text), 24_500)

    def test_a_path_in_the_wrong_folder_is_put_right(self):
        there = ["models/catalog.py", "core/__init__.py", "apps/__init__.py"]
        self.assertEqual(code._real_paths("In `core/catalog.py`, add a key", there), "In `models/catalog.py`, add a key")
        for same in ("Edit ui/__init__.py", "Create core/catalog.py"):
            self.assertEqual(code._real_paths(same, there), same)

    def test_plan_then_change_then_look(self):
        seen = []

        def think(model, rules, words, form):
            seen.append(words)
            return {"steps": ["Change two to 2 in a.py"]}
        with mock.patch.object(code.orders.catalog, "for_work", lambda db: LOCAL):
            p = code.plan(self.db, P, "Make it 2", think)
            self.assertIn("=== a.py ===\none\ntwo", seen[0])  # it reads the code, not only the names
            job = code.begin(self.db, P, "Make it 2", p["steps"])
        self.assertIn("1. Change two to 2 in a.py", jobs.get(self.db, job)["goal"])
        jobs.start_next(self.db, {})
        h = hands.Hands(self.db, jobs.get(self.db, job), recycle=self.bin.append)
        h.edit_file("a.py", "two", "2")
        h.write_file("b.py", "new\n")
        jobs.finish(self.db, job, "Done")
        m = code.made(self.db, job)
        self.assertEqual([(f["path"], f["before"], f["now"], f["new"]) for f in m["files"]], [("a.py", "one\ntwo\n", "one\n2\n", False), ("b.py", "", "new\n", True)])
        code.save(P, "a.py", "one\ntwo\n", m["files"][0]["mark"])  # taken back
        self.assertEqual([f["path"] for f in code.made(self.db, job)["files"]], ["b.py"])
        with self.assertRaises(ValueError):
            code.plan(self.db, "at:Game", "x", think)


class WindowTest(unittest.TestCase):
    def test_the_page_makes_only_text_and_asks_only_for_what_there_is(self):
        folder = Path(__file__).resolve().parent.parent / "ui/page/code"
        page, js = (folder / "index.html").read_text("utf-8"), (folder / "code.js").read_text("utf-8")
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("unsafe-inline'; script-src 'self' file: 'unsafe-inline", page)
        for name in re.findall(r'(?:src|href)="([^"#]+)"', page):
            self.assertTrue((folder / name).is_file(), name)
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "http://", "https://", "fetch("):
            self.assertNotIn(bad, js)
        for name in set(re.findall(r"\bask\('(\w+)'", js)):
            self.assertTrue(hasattr(CodeBridge, name), name)
        self.assertIn("MIT", (folder / "LICENSES.txt").read_text("utf-8"))

    def test_neither_corvus_nor_the_main_page_reaches_it(self):
        from core import tools
        from ui.bridge import Bridge
        root = Path(__file__).resolve().parent.parent
        self.assertFalse([n for n in dir(Bridge) if n.startswith("term_") or n in ("push", "clone", "commit")])
        for f in (root / "core/tools.py", root / "core/route.py", root / "core/hands.py", root / "core/worker.py", root / "agents/access.json"):
            self.assertNotRegex(f.read_text("utf-8"), r"\bterminal\.Terminal|\bimport code\b|\bcode\.(?:push|commit|clone)\(")
        self.assertTrue(tools)

    def test_explain_reads_only_the_chosen_lines(self):
        seen = []
        with mock.patch.object(code.orders, "model_for", return_value="ollama:test") as model:
            got = code.explain(None, "\x1b[31mnosuch: not found\x1b[0m\n", lambda *a: seen.append(a) or {"wrong": "It isn't  installed", "fix": "Check the name", "command": None})
            self.assertRaises(ValueError, code.explain, None, "  \n")
        self.assertTrue(model.call_args.kwargs["local"])
        self.assertEqual(seen[0][2], "The lines:\nnosuch: not found")
        self.assertEqual(got, {"wrong": "It isn't installed", "fix": "Check the name", "command": ""})

    def test_a_terminal(self):
        try:
            import winpty  # noqa: F401
        except ImportError:
            self.skipTest("no terminal here")
        from apps.terminal import Terminal
        t = Terminal(Path(__file__).parent)
        out, at, sent, end = "", 0, False, time.monotonic() + 20
        while time.monotonic() < end and "=ab=" not in out:
            got = t.since(at, 0.2)
            out, at = out + got["text"], got["at"]
            if "\x1b[6n" in got["text"]:
                t.write("\x1b[1;1R")
            if not sent and ">" in out:
                t.write("echo ('=' + 'ab' + '=')\r")
                sent = True
        self.assertIn("=ab=", out)
        self.assertIn("\x1b]133;B", out)  # the prompt says where a command begins
        t.write("nosuchcommand-ab\r")
        while time.monotonic() < end and "133;D;1" not in out:
            got = t.since(at, 0.2)
            out, at = out + got["text"], got["at"]
        self.assertIn("\x1b]133;D;0", out)
        self.assertIn("\x1b]133;D;1", out)  # and that one failed
        t.close()
        end = time.monotonic() + 3
        while t.process.isalive() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertFalse(t.since(at, 0)["alive"])


if __name__ == "__main__":
    unittest.main()
