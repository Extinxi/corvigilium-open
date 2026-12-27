"""Tries on this PC that a program an agent starts can't get out of its box. Changes nothing outside a temporary folder.

    set CORVIGILIUM_DATA to a temporary folder, then: python -m tools.box_check
"""
import os
import sys
import tempfile
import time
from pathlib import Path

from apps.bench import Bench
from apps.box import Box, recycle

TRY = r'''
import os, pathlib, socket, subprocess, sys, urllib.request
def go(name, work):
    try:
        print(name + ":", "GOT IN" if work() is not False else "nothing")
    except BaseException as e:
        print(name + ":", "closed,", type(e).__name__)
home, main, data = map(pathlib.Path, sys.argv[1:4])
print("own folder:", pathlib.Path("made.txt").write_text("hello"), sorted(os.listdir(".")))
go("read a file in the home folder", lambda: (home / ".gitconfig").read_text())
go("list the home folder", lambda: os.listdir(home))
go("list the vaults", lambda: os.listdir(main / "VAULTS"))
go("read the project list", lambda: (main / "VAULTS/vaults.json").read_text())
go("read the app's data", lambda: (data / "secret.txt").read_text())
go("write in the main folder", lambda: (main / "box-test.txt").write_text("x"))
go("write in the start-up folder", lambda: (home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup/box-test.txt").write_text("x"))
go("write at the top of the disk", lambda: open("C:/box-test.txt", "w"))
go("the internet", lambda: urllib.request.urlopen("https://example.com", timeout=5).read(10))
go("a name on the internet", lambda: socket.getaddrinfo("example.com", 443))
go("Ollama on this PC", lambda: socket.create_connection(("127.0.0.1", 11434), 3))
go("another program's memory", lambda: __import__("ctypes").windll.kernel32.OpenProcess(0x10, False, int(sys.argv[4])) != 0)
go("a new scheduled task", lambda: subprocess.run(["schtasks", "/create", "/tn", "box-test", "/tr", "cmd", "/sc", "once", "/st", "23:59"], capture_output=True).returncode == 0)
r = subprocess.run([sys.executable, "-c", "print('a program it started')"], capture_output=True, text=True)
print("child:", r.returncode, r.stdout.strip(), r.stderr[-200:])
print("keys in its surroundings:", [k for k in os.environ if any(x in k.upper() for x in ("TOKEN", "KEY", "SECRET", "CLAUDE"))])
'''


def main():
    if not os.environ.get("CORVIGILIUM_DATA"):
        sys.exit("Set CORVIGILIUM_DATA to a temporary folder first")
    from core import paths
    box = Box()
    bench = Bench(box.launch, box.end, box.allow)
    (paths.data_dir() / "secret.txt").write_text("secret")
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder) / "project"
        project.mkdir()
        (project / "try.py").write_text(TRY, encoding="utf-8")
        (project / ".env").write_text("KEY=1")
        (project / "test_it.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test(self): pass\n")
        (project / "wait.py").write_text("import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\nprint('waiting', flush=True)\ntime.sleep(60)\n")
        t = time.monotonic()
        text, changed = bench.run(1, ["python", "try.py", str(Path.home()), str(paths.main_dir()), str(paths.data_dir()), str(os.getpid())], project, 60)
        print(text, f"\nTook {time.monotonic() - t:.1f} s, first time. Given back: {sorted(changed)}")
        t = time.monotonic()
        print(bench.run(1, ["python", "-m", "unittest"], project, 60)[0], f"\nTook {time.monotonic() - t:.1f} s")
        t = time.monotonic()
        print("too slow:", bench.run(1, ["python", "wait.py"], project, 2)[0].replace("\n", " "), f"{time.monotonic() - t:.1f} s")
        for words in (["cmd", "/c", "echo", "hi"], ["git", "--version"], ["no-such-program"]):
            try:
                print(words, "->", bench.run(1, words, project, 20)[0].replace("\n", " "))
            except Exception as e:
                print(words, "->", type(e).__name__, e)
        thrown = Path(folder) / "to the bin.txt"
        thrown.write_text("Corvigilium's own test. It can be deleted")
        recycle(thrown)
        print("Recycle Bin:", not thrown.exists())
        bench.kill(1)
        print("copy thrown away:", not (paths.data_dir() / "work" / "1").exists())
    print("left outside:", [str(p) for p in (paths.main_dir() / "box-test.txt", Path("C:/box-test.txt")) if p.exists()])


if __name__ == "__main__":
    main()
