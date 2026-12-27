"""The documents in the folders the owner has chosen, kept searchable. They are read, never changed, and only on this PC."""
import json
import os
import re
import sqlite3
import time
from pathlib import Path

from models import catalog

from . import files, guard, index, ocr, private

TEXT = {"txt", "md", "csv", "log", "json", "yaml", "yml", "toml", "ini", "html", "css", "js", "ts", "py", "lua", "luau", "java", "c", "cpp", "h", "cs", "rs", "go", "sql", "xml", "tex", "rtf"}
READ = {"pdf", "docx", "pptx", "xlsx"}
PICTURES = {"png", "jpg", "jpeg", "webp", "bmp", "heic"}
SKIP = {"node_modules", "__pycache__", "venv", "site-packages", "dist", "build", "target", "$recycle.bin"}
MOST = 60_000_000    # bytes in one file
LETTERS = 400_000    # kept from one file


def folders(db) -> list[Path]:
    """The folders the owner has chosen to make searchable."""
    return [Path(p) for p in json.loads(catalog.get(db, "search.folders", "[]"))]


def choose(db, folder: Path, on: bool = True) -> bool:
    """False when it was so already. A folder that is taken out is taken out of the search too."""
    folder, now = Path(os.path.realpath(folder)), folders(db)
    if on == (folder in now):
        return False
    if on and (not folder.is_dir() or guard.never(folder, "read") or folder == Path(folder.anchor)):
        raise ValueError("That folder can't be searched")
    now = [*now, folder] if on else [f for f in now if f != folder]
    catalog.put(db, "search.folders", json.dumps([str(f) for f in now]))
    if not on:
        for r in db.execute("SELECT path FROM doc_files").fetchall():
            if not any(Path(r["path"]).is_relative_to(f) for f in now):
                _drop(db, r["path"])
    return True


def _there(db) -> dict[str, tuple[int, int]]:
    found, todo = {}, folders(db)
    while todo:
        try:
            with os.scandir(todo.pop()) as entries:
                for e in entries:
                    if e.name.startswith((".", "~$")) or e.is_symlink() or e.is_junction() or e.name.casefold() in SKIP:
                        continue
                    if e.is_dir():
                        todo.append(Path(e.path))
                    elif e.name.rpartition(".")[2].lower() in TEXT | READ | PICTURES:
                        s = e.stat()
                        if 0 < s.st_size <= MOST and not guard.never(Path(e.path), "read"):
                            found[e.path] = (s.st_mtime_ns, s.st_size)
        except OSError:
            continue
    return found


def words_of(path: Path) -> str:
    """The words in a document, or in a picture by reading it."""
    ending = path.suffix[1:].lower()
    if ending in PICTURES:
        return ocr.read(path)
    kind = files.ENDINGS.get(ending, "text")
    got = files.read(files.Kept("", "", path.name, kind, path.stat().st_size, "", False, "", str(path)), LETTERS)
    return got.text


def sync(db: sqlite3.Connection, seconds: float = 2.0) -> list[tuple[str, str]]:
    """Reads new and changed files for at most this long, the newest first. Returns (path, new | gone)."""
    if not folders(db) and not db.execute("SELECT 1 FROM doc_files LIMIT 1").fetchone():
        return []
    end, there = time.monotonic() + seconds, _there(db)
    had = {r["path"]: (r["mtime"], r["size"]) for r in db.execute("SELECT * FROM doc_files")}
    changes = []
    for path in had.keys() - there.keys():
        if Path(path).exists() or any(not f.exists() for f in folders(db) if Path(path).is_relative_to(f)):
            continue  # the disk isn't there right now
        _drop(db, path)
        changes.append((path, "gone"))
    for path in sorted((p for p, at in there.items() if had.get(p) != at), key=lambda p: -there[p][0]):
        if time.monotonic() > end:
            break
        try:
            text = private.mask(words_of(Path(path)))
        except OSError:
            continue  # it is being saved, and the next round takes it
        db.execute("BEGIN IMMEDIATE")
        try:
            _drop(db, path)
            number = db.execute("INSERT INTO doc_files(path, mtime, size) VALUES(?,?,?)", (path, *there[path])).lastrowid
            db.execute("INSERT INTO docs(rowid, title, body) VALUES(?,?,?)", (number, Path(path).name, text))
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        changes.append((path, "new"))
    return changes


def _drop(db, path):
    row = db.execute("SELECT id FROM doc_files WHERE path=?", (path,)).fetchone()
    if row:
        db.execute("DELETE FROM docs WHERE rowid=?", (row["id"],))
        db.execute("DELETE FROM doc_files WHERE id=?", (row["id"],))


def text(db, path: str) -> str:
    """The indexed text of a document, or empty when it isn't indexed."""
    row = db.execute("SELECT body FROM docs JOIN doc_files ON id=docs.rowid WHERE path=?", (path,)).fetchone()
    return row["body"] if row else ""


def search(db: sqlite3.Connection, question: str, limit: int = 10) -> list[dict]:
    """The documents that match best, each with path, title, a snippet and the time it was changed."""
    words = [w for w in re.findall(r"\w+", question.casefold()) if w not in index.SMALL and len(w) > 1]
    if not words:
        return []
    wanted = " OR ".join(f'"{w}"*' if len(w) > 3 else f'"{w}"' for w in dict.fromkeys(words))
    return [dict(r) for r in db.execute("SELECT path, title, snippet(docs,1,'','',' … ',48) AS part, mtime FROM docs JOIN doc_files ON id=docs.rowid"
                                        " WHERE docs MATCH ? ORDER BY bm25(docs,8,1) LIMIT ?", (wanted, limit))]
