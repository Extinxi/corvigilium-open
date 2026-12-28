"""faults.log: the writer must not end the app itself, and a real fault must still be in the file later."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
# Handled errors from another program, as the app gets them when a window closes, while its threads start and end.
BUSY = """
import ctypes, threading, time
from core import faults
faults.start()
def deep(n):
    return time.sleep(0.0005) if n == 0 else deep(n - 1)
def churn():
    while True:
        some = [threading.Thread(target=deep, args=(k,)) for k in (3, 15, 40)]
        [t.start() for t in some]; [t.join() for t in some]
for _ in range(6):
    threading.Thread(target=churn, daemon=True).start()
end = time.time() + 4
while time.time() < end:
    try:
        ctypes.windll.kernel32.RaiseException(0x800706ba, 0, 0, None)
    except OSError:
        pass
    faults.tidy()
import os
os._exit(0)
"""


class Faults(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        self.log = Path(self.folder.name) / "faults.log"

    def run_it(self, code):
        env = {**os.environ, "CORVIGILIUM_DATA": self.folder.name}
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, timeout=60).returncode

    def test_writer_is_safe_and_the_file_stays_small(self):
        self.assertEqual(self.run_it(BUSY), 0)
        self.assertNotIn("access violation", self.log.read_text("utf-8", "replace"))
        self.assertLess(self.log.stat().st_size, 1_000_000)

    def test_a_real_fault_is_kept(self):
        code = "from core import faults\nfaults.start()\nimport ctypes\ndef here():\n    ctypes.string_at(0)\nhere()"
        self.run_it(code)
        with self.log.open("a", encoding="utf-8") as f:
            f.write("\nWindows fatal exception: code 0x800706ba\n\nCurrent thread 0x1 (most recent call first):\n  File \"x\", line 1 in y\n" * 5000)
        self.run_it("from core import faults\nfaults.start()")
        text = self.log.read_text("utf-8")
        self.assertIn("access violation", text)
        self.assertIn("in here", text)
        self.assertNotIn("0x800706ba", text)
        self.assertIn("(5000 faults that were dealt with", text)
        self.assertEqual(text.count("--- started"), 2)
