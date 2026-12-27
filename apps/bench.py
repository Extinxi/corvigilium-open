"""A copy of the project where an agent's programs run, so the real folder is never in their reach.

Files that may hold keys, Git's own folder and installed packages stay out of the copy. What a program
changed is given back to the caller, who lets the guard decide about each file.
"""
import os
import shutil
import threading
from collections.abc import Callable
from pathlib import Path

from core import guard, paths

SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
MOST_FILES, MOST_BYTES = 20_000, 1_000_000_000
BACK_FILES, BACK_BYTES = 200, 5_000_000


class TooBig(ValueError):
    """The project is too big to copy."""
    pass


class Bench:
    """`launch(job, words, bench, project, seconds)` starts the program closed in and gives (text, exit code)."""

    def __init__(self, launch: Callable, end: Callable[[int], None] = lambda job: None, allow: Callable[[Path], None] = lambda folder: None):
        self.launch, self.end, self.allow = launch, end, allow
        self._lock = threading.Lock()

    def run(self, job: int, words: list[str], project: Path, seconds: float, programs: Path | None = None, most: tuple[int, int] = (BACK_FILES, BACK_BYTES)) -> tuple[str, dict[str, bytes]]:
        """What the program wrote, and the files it made or changed. `programs` is where its Python is, if not in the project. `most` is how many files come back, and how big one may be."""
        root = paths.data_dir() / "work" / str(job)
        bench = root / "project"
        if not bench.exists():
            for name in ("project", "temp", "home"):
                (root / name).mkdir(parents=True, exist_ok=True)
            self.allow(root)
        before = self._copy(project, bench)
        text, code = self.launch(job, words, bench, programs or project, seconds)
        changed, left = {}, 0
        for name, place in _files(bench):
            mark = _mark(place)
            if before.get(name) != mark:
                if len(changed) < most[0] and mark[1] <= most[1]:
                    changed[name] = place.read_bytes()
                else:
                    left += 1
        end = f"\n({'It ended well' if code == 0 else 'It was stopped' if code is None else f'It ended with error {code}'}.)"
        return text + end + (f"\n({left} big or extra files it made are thrown away.)" if left else ""), changed

    def _copy(self, project, bench):
        wanted, size = {}, 0
        for name, place in _files(project):
            if guard.never(place, "read"):
                continue
            wanted[name] = place
            size += place.stat().st_size
            if len(wanted) > MOST_FILES or size > MOST_BYTES:
                raise TooBig("The project is too big to copy, so programs can't be run in it")
        _no_links(bench)  # a program could have made one that leads our own writing out of the copy
        for name, place in _files(bench):
            if name not in wanted:
                place.unlink()
        marks = {}
        for name, place in wanted.items():
            there = bench / name
            if not there.is_file() or _mark(there) != _mark(place):
                there.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(place, there)
                shutil.copystat(place, there)
            marks[name] = _mark(there)
        return marks

    def kill(self, job: int) -> None:
        """Ends its programs and throws the copy away."""
        self.end(job)
        with self._lock:
            shutil.rmtree(paths.data_dir() / "work" / str(job), ignore_errors=True)


def _files(root: Path):
    for at, folders, files in os.walk(root):
        folders[:] = [f for f in folders if f.lower() not in SKIP and not _is_link(Path(at) / f)]
        for f in files:
            place = Path(at) / f
            if not _is_link(place):
                yield place.relative_to(root).as_posix(), place


def _is_link(place: Path) -> bool:
    return place.is_symlink() or place.is_junction()


def _no_links(root: Path) -> None:
    for at, folders, files in os.walk(root):
        for name in [*folders, *files]:
            place = Path(at) / name
            if place.is_junction() or (place.is_symlink() and os.name == "nt" and place.is_dir()):
                place.rmdir()
            elif place.is_symlink():
                place.unlink()
        folders[:] = [f for f in folders if (Path(at) / f).exists()]


def _mark(place: Path) -> tuple:
    s = place.stat()
    return s.st_mtime_ns, s.st_size
