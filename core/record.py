"""What Corvus did: written by the program when it happens, with why, by which model, and a way to undo it.

"What did you do today?" is answered from here and from the jobs, never by a model. A thing marked private is kept without its words.
"""
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone

from . import calendar, db as store, hands

ASKED = re.compile(r"(?:so )?(?:what (?:did|have) you (?:do|done|been doing|been up to|get done|gotten done)|what all did you do|(?:show|list|tell)(?: me)? (?:everything |all |what )?(?:that )?you(?:'ve| have)? (?:did|done))(?: (?P<x>today|yesterday|this morning|last night|tonight|on (?:mon|tues|wednes|thurs|fri|satur|sun)day|this week))", re.I)
KEEP = 90   # days


def last_change(db) -> int:
    """The number of the newest calendar change, to see later whether something changed."""
    return db.execute("SELECT coalesce(max(id),0) FROM calendar_changes").fetchone()[0]


def write(db: sqlite3.Connection, what: str, *, why: str = "", model: str = "", files: int = 0, day: int = 0, secretly: bool = False) -> int:
    """`files` is the number that core/hands.py keeps the old files under, and `day` the change in the calendar."""
    if secretly:
        what, why = "Something you marked as private", ""
    return db.execute("INSERT INTO deeds(at, what, why, model, files, day) VALUES(?,?,?,?,?,?)", (store.now(), what[:500], why[:300], model, files or None, day or None)).lastrowid


def _open(db, r) -> bool:
    if r["undone"]:
        return False
    if r["files"]:
        return hands.can_undo(r["files"])
    if r["day"]:
        row = db.execute("SELECT undone, uid, id FROM calendar_changes WHERE id=?", (r["day"],)).fetchone()
        return bool(row and not row["undone"] and not db.execute("SELECT 1 FROM calendar_changes WHERE uid=? AND id>? AND undone=0", (row["uid"], row["id"])).fetchone())
    return False


def on(db: sqlite3.Connection, first: date, last: date) -> list[dict]:
    """[{at, what, why, model, undo, number, kind}], the oldest first, in the time on the wall."""
    utc = lambda d: datetime.combine(d, datetime.min.time()).astimezone(timezone.utc).isoformat(timespec="milliseconds")
    since, until = utc(first), utc(last + timedelta(days=1))
    local = lambda at: datetime.fromisoformat(at).astimezone().strftime("%Y-%m-%d %H:%M")
    out = [{"at": local(r["at"]), "what": r["what"], "why": r["why"], "model": r["model"], "undo": _open(db, r), "undone": bool(r["undone"]), "number": r["id"], "kind": "deed"}
           for r in db.execute("SELECT * FROM deeds WHERE at>=? AND at<?", (since, until))]
    for r in db.execute("SELECT id, agent, model, goal, state, answer, ended FROM jobs WHERE ended>=? AND ended<?", (since, until)):
        out.append({"at": local(r["ended"]), "what": f"Job {r['id']}, {r['agent']}, {r['state']}: {(r['answer'] or r['goal'])[:200]}", "why": r["goal"][:200], "model": r["model"], "undo": hands.can_undo(r["id"]), "undone": False, "number": r["id"], "kind": "job"})
    left = db.execute("SELECT text, count(*) AS n, min(at) AS at FROM events WHERE left_pc=1 AND at>=? AND at<? GROUP BY text", (since, until)).fetchall()
    out += [{"at": local(r["at"]), "what": f"{r['text']}{f' ({r['n']} times)' if r['n'] > 1 else ''}", "why": "", "model": "", "undo": False, "undone": False, "number": 0, "kind": "left the PC"} for r in left]
    return sorted(out, key=lambda r: r["at"])


def undo(db, number: int, recycle) -> str:
    """Takes back one thing Corvus did and says what happened. ValueError if it can't be undone any more."""
    r = db.execute("SELECT * FROM deeds WHERE id=?", (number,)).fetchone()
    if not r or not _open(db, r):
        raise ValueError("That can't be undone any more")
    if r["files"]:
        got = hands.undo(db, r["files"], recycle)
        db.execute("UPDATE deeds SET undone=1 WHERE files=?", (r["files"],))  # what was done in the same request goes back together
        return f"I put back {len(got['back'])} file{'s' * (len(got['back']) != 1)}" + (f". {len(got['left'])} were changed after that, so I left them" if got["left"] else "")
    title = calendar.undo_one(db, r["day"])
    db.execute("UPDATE deeds SET undone=1 WHERE id=?", (number,))
    return f"I took back the change to {title}"


def days(words: str, today: date) -> tuple[date, date]:
    """The first and last day meant by words such as "yesterday", "this week" or "on friday"."""
    x = words.casefold()
    if x in ("yesterday", "last night"):
        return today - timedelta(1), today - timedelta(1)
    if x == "this week":
        return today - timedelta(today.weekday()), today
    if x.startswith("on "):
        names = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        back = (today.weekday() - names.index(x[3:])) % 7
        return today - timedelta(back), today - timedelta(back)
    return today, today


def spoken(db, words: str, today: date) -> str:
    """What was done on the days meant, as a sentence that lists at most the last 12 things."""
    first, last = days(words, today)
    all_ = on(db, first, last)
    if not all_:
        return f"Nothing {words}, by my record"
    many = first != last
    lines = [f"{r['at'][0 if many else 11:]} {r['what'].rstrip('.')}{' (undone)' if r['undone'] else ''}" for r in all_]
    return f"{len(all_)} thing{'s' * (len(all_) != 1)} {words}: " + "; ".join(lines[-12:]) + (f". And {len(lines) - 12} before that, they are in the list" if len(lines) > 12 else "")


def tidy(db) -> None:
    """Deletes records older than KEEP days."""
    db.execute("DELETE FROM deeds WHERE at<?", ((datetime.now(timezone.utc) - timedelta(days=KEEP)).isoformat(),))


# --- a stop in the middle of something ---

def begun(db: sqlite3.Connection) -> str:
    """Called at the start. When the last copy didn't end by itself, this says what it was in the middle of. "" when all is well."""
    row = db.execute("SELECT value FROM settings WHERE key='app.open'").fetchone()
    db.execute("INSERT INTO settings VALUES('app.open',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (store.now(),))
    if not row or not row[0]:
        return ""
    last = db.execute("SELECT * FROM said ORDER BY id DESC LIMIT 1").fetchone()
    text = "I stopped in the middle of something and started again."
    if last and last["who"] == "you" and last["at"] >= (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat():
        did = [r["what"] for r in db.execute("SELECT what FROM deeds WHERE at>=? ORDER BY id", (last["at"],))]
        asked = "what you marked as private" if last["private"] else f"\"{last['text'][:150]}\""
        text = f"I stopped in the middle of {asked}, and started again. " + (f"This was done before that: {'; '.join(did[:4])}. The rest isn't." if did else "Nothing of it was finished.") + " Say it once more, and I do it."
    open_jobs = db.execute("SELECT count(*) FROM jobs WHERE state IN ('running','paused','waiting')").fetchone()[0]
    return text + (f" {open_jobs} job{'s' * (open_jobs != 1)} go{'es' * (open_jobs == 1)} on from the last finished step." if open_jobs else "")


def ended(db) -> None:
    """Notes that the app closed properly, so the next start doesn't say it was broken off."""
    db.execute("UPDATE settings SET value='' WHERE key='app.open'")
