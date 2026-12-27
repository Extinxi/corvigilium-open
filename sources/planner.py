"""Today, and the tests and deadlines that are coming."""
from datetime import date, timedelta

from core import calendar

from . import Fact

AHEAD = 14


def collect(db, day: date) -> list[Fact]:
    """Today's calendar entries, and the coming tests, hand-ins and entries of our own."""
    facts = []
    for e in calendar.between(db, day, day + timedelta(AHEAD)):
        when = date.fromisoformat(e["starts"][:10])
        if e["source"] == "note" and e.get("status") in ("done", "delivered", "graded"):
            continue
        if when > day and e["source"] not in ("note", "own"):
            continue
        left = (when - day).days
        time = e["starts"][11:]
        word = {0: "Today", 1: "Tomorrow"}.get(left, f"{when:%A} {when.day} {when:%B}")
        kind = {"test": "test: ", "assignment": "hand-in: "}.get(e.get("kind"), "")
        facts.append(Fact(f"{word}{' ' + time if time else ''}, {kind}{e['title']}", e.get("project"),
                          f"School|{e['source_ref']}" if e["source"] == "note" else None,
                          waits=e["source"] == "note", value=left, day=when.isoformat()))
    return facts
