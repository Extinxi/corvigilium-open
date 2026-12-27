"""What was said, word for word, and searchable. Only on this PC, never in the log, and without passwords, codes and card numbers."""
import re
import sqlite3

from . import private
from .db import now


def save(db: sqlite3.Connection, who: str, text: str, model: str | None = None, *, secretly: bool = False) -> int:
    """`secretly`: marked private, so Claude never gets it."""
    return db.execute("INSERT INTO said(at,who,text,model,private) VALUES(?,?,?,?,?)", (now(), who, private.mask(text), model, int(secretly))).lastrowid


def last(db: sqlite3.Connection, count: int = 20) -> list[dict]:
    """The newest `count` messages, oldest first."""
    rows = db.execute("SELECT * FROM (SELECT * FROM said ORDER BY id DESC LIMIT ?) ORDER BY id", (count,))
    return [dict(r) for r in rows]


def rate(db: sqlite3.Connection, number: int, thumb: int | None, why: str | None = None) -> None:
    """1 is thumbs up, -1 is thumbs down, None takes it back. Only answers can be rated."""
    db.execute("UPDATE said SET rating=?, why=? WHERE id=? AND who='corvus'", (thumb, why, number))


def search(db: sqlite3.Connection, words: str, limit: int = 10, *, all_words: bool = False, since: str = "", until: str = "", private_too: bool = True) -> list[dict]:
    """Messages with these words, the best first. The owner's own come before answers that only repeat them."""
    parts = [f'"{w}"*' if len(w) > 2 else f'"{w}"' for w in dict.fromkeys(re.findall(r"\w+", words))]
    if not parts:
        return []
    more = "".join((" AND said.at >= :since" if since else "", " AND said.at < :until" if until else "", "" if private_too else " AND NOT said.private"))
    rows = db.execute("SELECT said.* FROM talk JOIN said ON said.id = talk.rowid WHERE talk MATCH :words" + more +
                      " ORDER BY bm25(talk) * (CASE said.who WHEN 'you' THEN 1.3 ELSE 1 END) LIMIT :limit",
                      {"words": (" AND " if all_words else " OR ").join(parts), "since": since, "until": until, "limit": limit}).fetchall()
    return [dict(r) for r in rows]
