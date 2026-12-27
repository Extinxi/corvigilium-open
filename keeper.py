"""Starts Corvigilium again when it ends by a fault. It only waits, so it uses almost nothing.

app.py turns into this before it loads anything heavy, and runs the real app below it. The app ends with 0 when the owner quits,
and with 42 when it wants a new copy of itself after an update. Everything else is a fault.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

AGAIN = 42
MOST, WITHIN = 3, 600     # so many faults in this many seconds, and it gives up
KEPT = "CORVIGILIUM_KEPT"


def keep(command: list[str], first: list[str], *, clock=time.monotonic, sleep=time.sleep, tell=lambda text: None) -> int:
    faults, more = [], first
    while True:
        code = subprocess.run([*command, *more], env={**os.environ, KEPT: "1"}, cwd=str(Path(__file__).resolve().parent)).returncode
        if code == 0:
            return 0
        if code == AGAIN:
            more = []
            continue
        faults = [f for f in faults if clock() - f < WITHIN] + [clock()]
        tell(f"The app ended by a fault ({code & 0xFFFFFFFF:#x})")
        if len(faults) >= MOST:
            tell(f"It ended {MOST} times in {WITHIN // 60} minutes, so it isn't started again")
            return code
        sleep(2 * len(faults))
        more = ["--background", "--fault"]


def note(text: str) -> None:
    folder = Path(os.environ.get("CORVIGILIUM_DATA") or Path(os.environ.get("LOCALAPPDATA", ".")) / "Corvigilium")
    try:
        with (folder / "problems.log").open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
    except OSError:
        pass


def main(arguments: list[str]) -> int:
    return keep([sys.executable, str(Path(__file__).resolve().parent / "app.py")], arguments, tell=note)
