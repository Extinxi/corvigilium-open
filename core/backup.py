"""A backup every day of the memory, the talk, skills, calendar, settings and private topics, and proof that it can be restored.

One zip file, in the folder the owner chooses. Each new one is restored into an empty temporary folder at once and compared.
The vaults and projects have their own backup in Git. What was on the screen, and Corvus' own browser with its sign-ins, are left out.

    python -m core.backup restore BACKUP.zip EMPTY_FOLDER
"""
import hashlib
import json
import sqlite3
import sys
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path

from models import catalog

from . import db as store, memory, paths, topics

KEEP = 14
NAME = "Corvigilium backup"


def folder(db) -> Path:
    """Where the backups go: the folder the owner chose, or else `backups` in the app's data."""
    chosen = catalog.get(db, "backup.folder")
    return Path(chosen) if chosen else paths.data_dir() / "backups"


def choose(db, where: str) -> Path:
    """Sets the backup folder. ValueError if it isn't there, or lies among the vaults or projects, which are in Git."""
    p = Path(where)
    if not p.is_dir():
        raise ValueError("That folder isn't there")
    inside = p.resolve()
    if any(inside.is_relative_to(v.resolve()) for v in (paths.main_dir() / "VAULTS", paths.main_dir() / "PROJECTS") if v.exists()):
        raise ValueError("That folder is in Git, and the backup holds private things. Choose another one")
    catalog.put(db, "backup.folder", str(p))
    return p


def _counts(file: Path) -> dict:
    base = sqlite3.connect(file)
    try:
        if base.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("The database in the backup is damaged")
        names = [r[0] for r in base.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND sql NOT LIKE 'CREATE VIRTUAL%' ORDER BY name")]
        return {n: base.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in names}
    finally:
        base.close()


def make(db: sqlite3.Connection, day: date | None = None) -> Path:
    """Makes the day's backup, tests it, and only then counts it as made."""
    where, day = folder(db), day or date.today()
    where.mkdir(parents=True, exist_ok=True)
    target = where / f"{NAME} {day.isoformat()}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        copy = store.daily_copy(db, Path(tmp), day.isoformat())
        parts = {"corvigilium.db": copy}
        if (paths.data_dir() / "settings.json").exists():
            parts["settings.json"] = paths.data_dir() / "settings.json"
        try:
            if memory.file().exists():
                parts["What Corvus Remembers.md"] = memory.file()
        except (OSError, ValueError, KeyError):
            pass
        for topic, notes in topics.every().items():  # these are in no Git
            parts |= {f"Private - {topic} - {name}": n["path"] for name, n in notes.items()}
        about = {"made": datetime.now().isoformat(timespec="seconds"), "rows": _counts(copy), "sums": {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in parts.items()}}
        part = target.with_suffix(".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for n, p in parts.items():
                z.write(p, n)
            z.writestr("about.json", json.dumps(about, indent=1))
        restore(part, Path(tmp) / "again")
        part.replace(target)
    for old in sorted(where.glob(f"{NAME} ????-??-??.zip"))[:-KEEP]:
        old.unlink()
    catalog.put(db, "backup.last", json.dumps({"at": about["made"], "file": str(target), "size": target.stat().st_size}))
    return target


def restore(file: Path, to: Path) -> dict:
    """Into an empty folder only. Every file is compared with its sum, and the database with its number of rows."""
    to.mkdir(parents=True, exist_ok=True)
    if any(to.iterdir()):
        raise ValueError("Choose an empty folder, so that nothing is written over")
    with zipfile.ZipFile(file) as z:
        about = json.loads(z.read("about.json"))
        for n, total in about["sums"].items():
            if Path(n).name != n:
                raise ValueError("The backup has a file with a path")
            content = z.read(n)
            if hashlib.sha256(content).hexdigest() != total:
                raise ValueError(f"{n} in the backup is damaged")
            (to / n).write_bytes(content)
    if _counts(to / "corvigilium.db") != about["rows"]:
        raise ValueError("The restored database isn't the same")
    return about


def last(db) -> dict:
    """What was noted about the last backup, or {} if none has been made."""
    return json.loads(catalog.get(db, "backup.last") or "{}")


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "restore":
        sys.exit(__doc__)
    done = restore(Path(sys.argv[2]), Path(sys.argv[3]))
    print(f"Restored the backup from {done['made']} into {sys.argv[3]}, and it is the same. To use it, close Corvigilium, take corvigilium.db-wal and corvigilium.db-shm out of {paths.data_dir()} if they are there, and put the files in it. With the old -wal file beside it, the old database would come back")
