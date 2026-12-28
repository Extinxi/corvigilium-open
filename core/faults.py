"""When the app ends by a fault in its memory, faults.log says where it was. Only names of files and functions, no words.

Windows tells the writer about every fault, also those another program caused and the app has dealt with (codes that begin with 0x8). So:
- Only the thread with the fault is written down. The others run on meanwhile, and reading them made the writer itself fault: on 2026-12-27
  the app ended by that at 19:28. After such a fault it writes no places at all.
- The dealt-with ones are taken out again, so a real fault isn't pushed out of the file.
"""
import faulthandler
import re
import time
from contextlib import suppress

from . import paths

LARGE = 300_000  # bytes
_file = None
DEALT_WITH = re.compile(r"Windows fatal exception: code 0x8.*?(?=Windows fatal exception: |Fatal Python error|^--- |\Z)", re.S | re.M)  # a real one can begin in the middle of a line


def start() -> None:
    global _file
    with suppress(OSError, RuntimeError):
        _file = (paths.data_dir() / "faults.log").open("a+", encoding="utf-8", errors="replace")
        tidy()
        print(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')}", file=_file, flush=True)
        faulthandler.enable(_file, all_threads=False)


def tidy() -> None:
    """Makes the file small again when it has grown. The app calls it all the time, so it looks at the size only."""
    if not _file or _file.seek(0, 2) <= LARGE:
        return
    _file.seek(0)
    kept, many = DEALT_WITH.subn("", _file.read())
    _file.seek(0)
    _file.truncate()
    _file.write(kept[-LARGE // 3:] + f"\n({many} faults that were dealt with are left out)\n")
    _file.flush()
