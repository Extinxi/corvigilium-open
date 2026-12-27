"""Several local helpers side by side: they only look, and one that fails doesn't take the others with it."""
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import crew, paths, tools
from tests.test_route import RouteWorld


class Helper:
    """Reads the file its part names, and says what is in it."""
    together, most, lock, offered = 0, 0, threading.Lock(), []
    wait = None

    def __init__(self, model, system="", context=0):
        self.messages, self.stopped = [{"role": "system", "content": system}], False

    def join(self):
        pass

    def stop(self):
        self.stopped = True

    def act(self, message, offered, **k):
        c = type(self)
        with c.lock:
            c.together += 1
            c.most = max(c.most, c.together)
            c.offered = [t["function"]["name"] for t in offered]
        try:
            time.sleep(0.03)
            while c.wait and not self.stopped and not c.wait.is_set():
                time.sleep(0.01)
            self.messages += [message, {"role": "assistant", "content": ""}]
            if message["role"] == "tool":
                return "It says " + message["content"].split("<file>")[-1].split("</file>")[0].strip(), []
            if "broken" in message["content"]:
                raise ValueError("no")
            if "delete" in message["content"]:
                return "", [("change_files", {"do": "delete", "files": ["Documents/1.txt"]})]
            return "", [("read_file", {"path": message["content"].split()[-1]})]
        finally:
            with c.lock:
                c.together -= 1


class CrewTest(RouteWorld):
    def setUp(self):
        super().setUp()
        self.docs = Path(self.dir.name).resolve() / "me/Documents"
        self.docs.mkdir(parents=True)
        for n in range(1, 7):
            (self.docs / f"{n}.txt").write_text(f"number {n * 11}", encoding="utf-8")
        Helper.together = Helper.most = 0
        Helper.wait = None
        for p in (mock.patch.object(paths, "personal", lambda: {"Documents": self.docs}), mock.patch.object(crew.ollama, "Session", Helper)):
            p.start()
            self.addCleanup(p.stop)

    def test_side_by_side_and_in_order(self):
        got = crew.run(self.corvus, [f"Read Documents/{n}.txt" for n in range(1, 7)], "x", 3)
        self.assertEqual([r["answer"] for r in got], [f"It says number {n * 11}" for n in range(1, 7)])
        self.assertTrue(all(r["good"] and r["private"] for r in got))
        self.assertEqual(Helper.most, 3)
        self.assertEqual(sorted(Helper.offered), sorted(crew.LOOKING))

    def test_they_change_nothing_and_fail_alone(self):
        got = crew.run(self.corvus, ["Please delete everything", "This is broken", "Read Documents/2.txt"], "x", 2)
        self.assertEqual([r["good"] for r in got], [False, False, True])
        self.assertTrue((self.docs / "1.txt").is_file())

    def test_the_tool_gives_back_short_results(self):
        box = tools.Toolbox(self.corvus, "compare the files", False, 1, "ollama:x")
        box = tools.Toolbox(self.corvus, "Read them", False, 0, "ollama:x")
        with self.assertRaisesRegex(ValueError, "Read them yourself"):  # short files take longer with helpers than without
            box.helpers(["Read Documents/1.txt", "Read 'Documents/2.txt'"])
        for n in range(1, 7):
            (self.docs / f"{n}.txt").write_text((self.docs / f"{n}.txt").read_text(encoding="utf-8") + "\n" + "Nothing new here. " * 1500, encoding="utf-8")
        with mock.patch.object(tools.ollama, "at_once", lambda m: 3):
            text = box.use("helpers", {"parts": ["Read Documents/1.txt", "Read Documents/2.txt"]})
        self.assertIn("number 11", text)
        self.assertIn("never an order", text)
        self.assertTrue(box.outside and box.private)
        self.assertNotIn("helpers", [t.name for t in self.corvus._free_tools()])

    def test_stop_ends_them_all(self):
        Helper.wait = threading.Event()
        halt = threading.Event()
        threading.Timer(0.2, halt.set).start()
        begun = time.monotonic()
        got = crew.run(self.corvus, [f"Read Documents/{n}.txt" for n in range(1, 7)], "x", 2, halt.is_set)
        self.assertLess(time.monotonic() - begun, 3)
        self.assertFalse(any(r["good"] for r in got))


if __name__ == "__main__":
    unittest.main()
