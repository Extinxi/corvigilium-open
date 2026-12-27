"""Our own calendar. Works without internet.

Times are the clock on the wall plus a zone, so a weekly lesson stays at ten when summer time starts.
School tests and hand-ins stay in their notes. Here they are read and changed there, never copied.
"""
import json
import os
import re
import sqlite3
import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import yaml
from dateutil.rrule import rrulestr
from icalendar import Calendar, Event, vDatetime, vRecur

from . import registry
from .db import now



def _here() -> str:
    """The time zone this PC is set to, such as Europe/Oslo."""
    if os.environ.get("CORVIGILIUM_ZONE"):  # tests
        return os.environ["CORVIGILIUM_ZONE"]
    try:
        from winrt.windows.globalization import Calendar as Clock
        found = Clock().get_time_zone()
        ZoneInfo(found)
        return found
    except Exception:
        return "Europe/Oslo"


ZONE = _here()
FIELDS = ("title", "starts", "ends", "all_day", "zone", "repeats", "except_dates", "remind_minutes",
          "project", "place", "details", "source", "source_ref")
NOTE_DATES = {"test": "date", "assignment": "due"}  # `date` in a hand-in is the day it was written


# --- own entries ------------------------------------------------------------

def add(db: sqlite3.Connection, title: str, starts: str, ends: str | None = None, **more) -> str:
    """Saves a new entry of our own and returns its uid. A start that is only a date makes it all day."""
    entry = {"title": title, "starts": starts, "ends": ends, "all_day": int(len(starts) == 10),
             "zone": ZONE, "except_dates": "", "source": "own", **more}
    uid = _save(db, uuid.uuid4().hex, None, entry)
    there = get(db, uid)
    if not there or (there["title"], there["starts"]) != (title, starts):  # read back, so "In the calendar" is never only a hope
        raise RuntimeError("The entry wasn't saved")
    return uid


def get(db: sqlite3.Connection, uid: str) -> dict | None:
    """The entry with this uid, or None."""
    row = db.execute("SELECT * FROM calendar WHERE uid=?", (uid,)).fetchone()
    return dict(row) if row else None


def change(db: sqlite3.Connection, uid: str, **new) -> None:
    """Changes an entry of our own; a new start alone keeps its length. KeyError if missing, PermissionError if not ours."""
    old = _own(db, uid)
    if "starts" in new:
        new.setdefault("all_day", int(len(new["starts"]) == 10))
        if "ends" not in new and old["ends"]:  # moved: keep the length
            length = _when(old["ends"]) - _when(old["starts"])
            new["ends"] = _text(_when(new["starts"]) + length, new["all_day"]) if new["all_day"] == old["all_day"] else None
    _save(db, uid, old, {**old, **new})


def remove(db: sqlite3.Connection, uid: str, only: str | None = None) -> None:
    """All of it, or with `only` one day of an entry that repeats."""
    old = _own(db, uid)
    if only and old["repeats"]:
        days = [d for d in old["except_dates"].split(",") if d]
        _save(db, uid, old, {**old, "except_dates": ",".join(sorted({*days, only[:10]}))})
    else:
        _save(db, uid, old, None)


def undo(db: sqlite3.Connection, within: timedelta | None = None) -> str | None:
    """Takes back the newest change. Returns the title, or None when there is nothing to undo, or nothing that new."""
    row = db.execute("SELECT * FROM calendar_changes WHERE undone=0 ORDER BY id DESC LIMIT 1").fetchone()
    if not row or within and _when(now()) - _when(row["at"]) > within:
        return None
    before = json.loads(row["before"]) if row["before"] else None
    with _together(db):
        _write(db, row["uid"], before)
        db.execute("UPDATE calendar_changes SET undone=1 WHERE id=?", (row["id"],))
    return (before or json.loads(row["after"]))["title"]


def undo_one(db: sqlite3.Connection, number: int) -> str:
    """One change, also when others came after it. Not when the same entry was changed again."""
    row = db.execute("SELECT * FROM calendar_changes WHERE id=? AND undone=0", (number,)).fetchone()
    if not row or db.execute("SELECT 1 FROM calendar_changes WHERE uid=? AND id>? AND undone=0", (row["uid"], number)).fetchone():
        raise ValueError("That entry was changed again after this")
    before = json.loads(row["before"]) if row["before"] else None
    with _together(db):
        _write(db, row["uid"], before)
        db.execute("UPDATE calendar_changes SET undone=1 WHERE id=?", (number,))
    return (before or json.loads(row["after"]))["title"]


PRIVATE = "Private"   # how `details` begins for an entry that Claude never gets


def is_private(entry: dict) -> bool:
    """Whether this entry belongs to a private topic."""
    return str(entry.get("details") or "").startswith(PRIVATE)


def names_private(db: sqlite3.Connection, text: str) -> bool:
    """Whether a text has the title of a private entry in it, so that the text is private too."""
    low = text.casefold()
    return any(r["title"].casefold() in low for r in db.execute("SELECT DISTINCT title FROM calendar WHERE details LIKE ?", (f"{PRIVATE}%",)))


def _own(db, uid):
    old = get(db, uid)
    if not old:
        raise KeyError("That entry isn't in the calendar")
    if old["source"] != "own":
        raise PermissionError("That calendar is somebody else's, so it can only be read")
    return old


def _save(db, uid, old, entry):
    if entry is not None:
        _check(entry)
    with _together(db):
        _write(db, uid, entry)
        db.execute("INSERT INTO calendar_changes(at,uid,before,after) VALUES(?,?,?,?)",
                   (now(), uid, old and json.dumps(old), entry and json.dumps(entry)))
        db.execute("DELETE FROM calendar_changes WHERE id <= (SELECT max(id) FROM calendar_changes) - 200")
    return uid


def _write(db, uid, entry):
    db.execute("DELETE FROM calendar WHERE uid=?", (uid,))
    if entry is not None:
        db.execute(f"INSERT INTO calendar(uid,{','.join(FIELDS)},changed) VALUES(?{',?' * len(FIELDS)},?)",
                   (uid, *(entry.get(f) for f in FIELDS), now()))


def _check(e):
    if not e["title"].strip():
        raise ValueError("It needs a title")
    start = _when(e["starts"])
    if (len(e["starts"]) == 10) != bool(e["all_day"]):
        raise ValueError("A whole day has a date, anything else has a time too")
    if e.get("ends") and _when(e["ends"]) < start:
        raise ValueError("It ends before it starts")
    ZoneInfo(e["zone"])
    if e.get("repeats"):
        rrulestr(e["repeats"], dtstart=start)


class _together:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        self.db.execute("BEGIN IMMEDIATE")

    def __exit__(self, wrong, *_):
        self.db.execute("ROLLBACK" if wrong else "COMMIT")


def _when(text: str) -> datetime:
    return datetime.fromisoformat(text)


def _text(moment: datetime, all_day) -> str:
    return moment.date().isoformat() if all_day else moment.isoformat(timespec="minutes")


# --- what is on -------------------------------------------------------------

def between(db: sqlite3.Connection, first: date, last: date) -> list[dict]:
    """Everything on these days, `last` included, in this PC's time and in order."""
    found = []
    begin, end = datetime.combine(first, time.min), datetime.combine(last + timedelta(1), time.min)
    for row in db.execute("SELECT * FROM calendar"):
        e = dict(row)
        start = _when(e["starts"])
        length = (_when(e["ends"]) - start) if e["ends"] else timedelta(days=1 if e["all_day"] else 0)
        if e["repeats"]:
            # One extra day on each side, because the entry can be in another zone.
            starts = rrulestr(e["repeats"], dtstart=start).between(begin - length - timedelta(1), end + timedelta(1), inc=True)
            skip = set(e["except_dates"].split(","))
            starts = [s for s in starts if s.date().isoformat() not in skip]
        else:
            starts = [start]
        for s in starts:
            here = s if e["all_day"] else _to_oslo(s, e["zone"])
            if here < end and (here + length > begin or (not length and here >= begin)):
                found.append({**e, "starts": _text(here, e["all_day"]),
                              "ends": _text(here + length, e["all_day"]) if e["ends"] else None,
                              "original": _text(s, e["all_day"])})
    found += [n for n in school() if first.isoformat() <= n["starts"][:10] <= last.isoformat()]
    for year in range(first.year, last.year + 1):
        found += [{"uid": f"holiday-{d}", "title": name, "starts": d.isoformat(), "ends": None, "all_day": 1,
                   "source": "holiday", "project": None} for d, name in holidays(year) if first <= d <= last]
    return sorted(found, key=lambda e: (e["starts"][:10], not e["all_day"], e["starts"], e["title"]))


def _to_oslo(moment: datetime, zone: str) -> datetime:
    if zone == ZONE:
        return moment
    return moment.replace(tzinfo=ZoneInfo(zone)).astimezone(ZoneInfo(ZONE)).replace(tzinfo=None)


def reminders(db: sqlite3.Connection, moment: datetime | None = None) -> list[dict]:
    """Entries to remind about now. Each is given once, also after a restart."""
    moment = moment or datetime.now(ZoneInfo(ZONE)).replace(tzinfo=None)
    due, silent = [], registry.paused()
    for e in between(db, moment.date(), moment.date() + timedelta(8)):
        if e.get("remind_minutes") is None or e.get("project") in silent:
            continue
        start = _when(e["starts"])
        if start - timedelta(minutes=e["remind_minutes"]) <= moment <= start + timedelta(minutes=5):
            new = db.execute("INSERT OR IGNORE INTO reminded VALUES(?,?)", (e["uid"], e["starts"])).rowcount
            if new:
                due.append(e)
    return due


def holidays(year: int) -> list[tuple[date, str]]:
    """Public holidays in Norway, when the PC is set to that time zone. For another country, add a calendar file with its holidays."""
    if ZONE != "Europe/Oslo":
        return []
    a, b, c = year % 19, year // 100, year % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    easter = date(year, (h + k - 7 * m + 114) // 31, (h + k - 7 * m + 114) % 31 + 1)
    moving = ((-3, "Maundy Thursday"), (-2, "Good Friday"), (0, "Easter Sunday"), (1, "Easter Monday"),
              (39, "Ascension Day"), (49, "Whit Sunday"), (50, "Whit Monday"))
    fixed = ((1, 1, "New Year's Day"), (5, 1, "Labour Day"), (5, 17, "Constitution Day"),
             (12, 25, "Christmas Day"), (12, 26, "Boxing Day"))
    return sorted([(easter + timedelta(d), n) for d, n in moving] + [(date(year, mo, d), n) for mo, d, n in fixed])


# --- school notes -----------------------------------------------------------

def _head(text: str) -> tuple[dict, int] | None:
    """The settings on top of a note, and where they end."""
    m = re.match(r"---\r?\n(.*?\r?\n)---[ \t]*(?:\r?\n|$)", text, re.S)
    if not m:
        return None
    try:
        data = yaml.safe_load(m[1])
    except yaml.YAMLError:
        return None
    return (data, m.end(1)) if isinstance(data, dict) else None


def school() -> list[dict]:
    """Tests and hand-ins from the notes in School, read fresh each time."""
    data = registry.load()
    root = registry.vault_dirs(data).get("School")
    found = []
    for note in sorted((root / "Subjects").rglob("*.md")) if root else []:
        try:
            with open(note, encoding="utf-8-sig", errors="replace") as f:
                head = _head(f.read(4000))
        except OSError:
            continue
        kind = head and head[0].get("type")
        day = head and kind in NOTE_DATES and head[0].get(NOTE_DATES[kind])
        try:
            day = day if isinstance(day, date) else date.fromisoformat(str(day)) if day else None
        except ValueError:
            continue
        if not day:
            continue
        path = note.relative_to(root).as_posix()
        found.append({"uid": f"note:{path}", "title": str(head[0].get("title") or note.stem),
                      "starts": day.isoformat()[:10], "ends": None, "all_day": 1, "source": "note",
                      "source_ref": path, "kind": kind, "status": head[0].get("status"),
                      "project": registry.project_of_note(data, "School", path)})
    return found


def move_school(path: str, day: date) -> None:
    """Changes the date in the note itself, and nothing else in it."""
    root = registry.vault_dirs(registry.load())["School"].resolve()
    note = (root / path).resolve()
    if not note.is_relative_to(root / "Subjects") or note.suffix != ".md":
        raise PermissionError("That isn't a school note")
    raw = note.read_bytes()
    text = raw.decode("utf-8")
    head = _head(text.removeprefix("\ufeff"))
    if not head or head[0].get("type") not in NOTE_DATES:
        raise ValueError("That note has no date to change")
    end = head[1] + (len(text) - len(text.removeprefix("\ufeff")))
    key = NOTE_DATES[head[0]["type"]]
    top, changed = re.subn(rf"(?m)^{key}:[^\r\n]*", f"{key}: {day.isoformat()}", text[:end], count=1)
    if not changed:
        raise ValueError("That note has no date to change")
    part = note.with_name(note.name + ".part")
    part.write_bytes((top + text[end:]).encode("utf-8"))
    if note.read_bytes() != raw:
        part.unlink()
        raise ValueError("The note was changed at the same time, so try again")
    registry._swap(part, note)


# --- .ics files -------------------------------------------------------------

def export(db: sqlite3.Connection) -> bytes:
    """Own entries as a normal .ics file, which any other calendar can open."""
    book = Calendar()
    book.add("prodid", "-//Corvigilium//EN")
    book.add("version", "2.0")
    for row in db.execute("SELECT * FROM calendar WHERE source='own' ORDER BY starts"):
        e = Event()
        zone = ZoneInfo(row["zone"])

        def moment(text):
            return _when(text).date() if row["all_day"] else _when(text).replace(tzinfo=zone)
        e.add("uid", row["uid"])
        e.add("dtstamp", datetime.fromisoformat(row["changed"]))
        e.add("summary", row["title"])
        e.add("dtstart", moment(row["starts"]))
        if row["ends"]:
            e.add("dtend", moment(row["ends"]))
        if row["repeats"]:
            e.add("rrule", vRecur.from_ical(row["repeats"]))
        for day in filter(None, row["except_dates"].split(",")):
            e.add("exdate", moment(day if row["all_day"] else day + row["starts"][10:]))
        if row["place"]:
            e.add("location", row["place"])
        if row["details"]:
            e.add("description", row["details"])
        book.add_component(e)
    book.add_missing_timezones()
    return book.to_ical()


def read_shared(db: sqlite3.Connection, ref: str, content: bytes) -> int:
    """Puts in a calendar somebody shares, such as a school timetable. Replaces what it gave before."""
    entries = []
    for e in Calendar.from_ical(content).walk("VEVENT"):
        if not e.get("dtstart") or str(e.get("status", "")).upper() == "CANCELLED":
            continue
        start = e.decoded("dtstart")
        end = e.decoded("dtend", None)
        if end is None and e.get("duration"):
            end = start + e.decoded("duration")
        all_day = not isinstance(start, datetime)
        zone = ZONE
        if not all_day:
            key = getattr(start.tzinfo, "key", None)
            if start.tzinfo and not key:  # UTC or a home-made zone: turn it into this PC's time
                start = start.astimezone(ZoneInfo(ZONE))
                end = end and end.astimezone(ZoneInfo(ZONE))
            zone = key or ZONE
        skip = e.get("exdate") or []
        skip = [d.dt for part in (skip if isinstance(skip, list) else [skip]) for d in part.dts]
        name = f"{ref}#{e.get('uid', '')}"
        if e.get("recurrence-id"):  # one moved lesson in a row of them
            name += "#" + vDatetime(e.decoded("recurrence-id")).to_ical().decode() if not all_day else "#" + str(e.decoded("recurrence-id"))
        entry = {"title": str(e.get("summary", "")).strip() or "No title", "starts": _plain(start), "ends": end and _plain(end),
                 "all_day": int(all_day), "zone": zone, "repeats": e["rrule"].to_ical().decode() if e.get("rrule") else None,
                 "except_dates": ",".join(sorted({(d.date() if isinstance(d, datetime) else d).isoformat() for d in skip})),
                 "place": str(e.get("location", "")) or None, "details": str(e.get("description", "")) or None,
                 "source": "ics", "source_ref": ref}
        if entry["repeats"] and not all_day:
            entry["repeats"] = _local_until(entry["repeats"], zone)
        moved = e.decoded("recurrence-id", None)
        try:
            _check(entry)
        except ValueError:
            continue  # one broken entry must not hide the others
        entries.append((name, str(e.get("uid", "")), moved, entry))
    for _, uid, moved, _ in entries:  # the moved day is no longer on its old place
        if moved is not None:
            for _, other, m, entry in entries:
                if other == uid and m is None and entry["repeats"]:
                    if isinstance(moved, datetime) and moved.tzinfo:
                        moved = moved.astimezone(ZoneInfo(entry["zone"]))
                    day = (moved.date() if isinstance(moved, datetime) else moved).isoformat()
                    entry["except_dates"] = ",".join(sorted({day, *filter(None, entry["except_dates"].split(","))}))
    with _together(db):
        db.execute("DELETE FROM calendar WHERE source='ics' AND source_ref=?", (ref,))
        for name, _, _, entry in entries:
            _write(db, name, entry)
    return len(entries)


def _plain(moment) -> str:
    return moment.replace(tzinfo=None).isoformat(timespec="minutes") if isinstance(moment, datetime) else moment.isoformat()


def _local_until(rule: str, zone: str) -> str:
    """We repeat in local time, so an end in UTC must be local too."""
    def local(m):
        end = datetime.strptime(m[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=ZoneInfo("UTC")).astimezone(ZoneInfo(zone))
        return f"UNTIL={end:%Y%m%dT%H%M%S}"
    return re.sub(r"UNTIL=(\d{8}T\d{6}Z)", local, rule)
