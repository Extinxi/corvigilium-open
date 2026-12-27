"""Opens the one database file and creates it the first time."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from . import paths

VERSION = 13
SKILLS = """CREATE TABLE skills (id INTEGER PRIMARY KEY, name TEXT NOT NULL, request TEXT NOT NULL, steps TEXT NOT NULL, checked TEXT NOT NULL DEFAULT '', model TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'new' CHECK (state IN ('new','proven','off')), wins INTEGER NOT NULL DEFAULT 0, uses INTEGER NOT NULL DEFAULT 0, fails INTEGER NOT NULL DEFAULT 0, made TEXT NOT NULL, used TEXT NOT NULL)"""
CHANGES = {2: ("ALTER TABLE job_runs ADD COLUMN beat TEXT", "ALTER TABLE job_runs ADD COLUMN proof TEXT"),
           3: (SKILLS,), 4: ("ALTER TABLE said ADD COLUMN private INTEGER NOT NULL DEFAULT 0", "-- Version 4"), 5: ("-- Version 5",), 6: ("-- Version 6",), 7: ("-- Version 7",), 8: ("-- Version 8",), 9: ("-- Version 9",), 10: ("-- Version 10",), 11: ("-- Version 11",), 12: ("-- Version 12",), 13: ("-- Version 13",)}  # version -> how the one before it becomes it


def now() -> str:
    """The time now in UTC, as ISO text with milliseconds."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def connect(file: Path | str | None = None, *, shared: bool = False) -> sqlite3.Connection:
    """`shared` lets another thread use it, but never two at the same time."""
    file = file or paths.data_dir() / "corvigilium.db"
    db = sqlite3.connect(file, timeout=10, isolation_level=None, check_same_thread=not shared)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute("PRAGMA secure_delete=ON")  # what is forgotten must not stay in the file
    before = db.execute("PRAGMA user_version").fetchone()[0]
    if 0 < before < VERSION:  # a copy first, because the log can't be made again
        daily_copy(db, Path(file).parent / "copies", f"before-version-{VERSION}")
    # Two starts at once must not both create the tables.
    db.execute("BEGIN IMMEDIATE")
    have = db.execute("PRAGMA user_version").fetchone()[0]
    if have > VERSION:
        db.execute("ROLLBACK")
        raise RuntimeError("This database was made by a newer version of the app")
    if have == 0:
        for statement in _statements(_schema()):
            db.execute(statement)
    for step in range(have + 1, VERSION + 1) if have else ():
        for statement in CHANGES[step]:
            for one in _statements(_schema().partition(statement)[2].partition("\n")[2].partition("\n-- Version ")[0]) if statement.startswith("--") else (statement,):
                db.execute(one)
    if have != VERSION:
        db.execute(f"PRAGMA user_version={VERSION}")
    db.execute("COMMIT")
    return db


def _schema() -> str:
    return Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")


def _statements(script: str):
    part = ""
    for line in script.splitlines(keepends=True):
        part += line
        if sqlite3.complete_statement(part):
            yield part
            part = ""


def daily_copy(db: sqlite3.Connection, folder: Path, day: str, keep: int = 14) -> Path:
    """The log can't be made again, so the whole file is copied once a day."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"corvigilium-{day}.db"
    if not target.exists():
        part = target.with_suffix(".part")
        part.unlink(missing_ok=True)
        copy = sqlite3.connect(part)
        try:
            db.backup(copy)
            if copy.execute("SELECT 1 FROM sqlite_master WHERE name='seen'").fetchone():  # what was on the screen is kept for a day, so not in copies either
                copy.execute("DELETE FROM seen")
                copy.commit()
                copy.execute("VACUUM")
        finally:
            copy.close()
        part.replace(target)
        for old in sorted(folder.glob("corvigilium-*.db"))[:-keep]:
            old.unlink()
    return target
