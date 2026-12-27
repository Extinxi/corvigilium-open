"""The only code that writes to the live log.

Never put spoken sentences here: the log can't be deleted from. They go in `said`.
"""
import sqlite3

from .db import now


def write(db: sqlite3.Connection, type: str, project: str, text: str, *,
          to_project: str | None = None, agent: str | None = None, job: int | None = None,
          ask: int | None = None, link: str | None = None, left_pc: bool = False) -> int:
    """Adds a line to the live log and returns its id. It can't be deleted later, so never put spoken words in it."""
    return db.execute(
        "INSERT INTO events(at,type,project,to_project,agent,job,ask,text,link,left_pc)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (now(), type, project, to_project, agent, job, ask, text, link, int(left_pc)),
    ).lastrowid


def newer_than(db: sqlite3.Connection, last_id: int, limit: int = 500) -> list[dict]:
    """The events after id `last_id`, oldest first, at most `limit`."""
    rows = db.execute("SELECT * FROM events WHERE id > ? ORDER BY id LIMIT ?", (last_id, limit))
    return [dict(r) for r in rows]


def last_id(db: sqlite3.Connection) -> int:
    """The id of the newest event, or 0 when there is none."""
    return db.execute("SELECT coalesce(max(id),0) FROM events").fetchone()[0]


def last_used(db: sqlite3.Connection) -> dict[str, str]:
    """Project id -> time of its newest event."""
    return dict(db.execute("SELECT project, max(at) FROM events GROUP BY project").fetchall())
