"""Calendars other people share, such as a school timetable. Read only, over https, a few times a day."""
import json
import sqlite3
import urllib.request
from urllib.parse import urlsplit

from models import catalog

from . import calendar, guard

KEY = "calendar.links"
TOO_BIG = 5_000_000


class _SameRules(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, address):
        _check(address)  # a good address may not lead into the home network
        return super().redirect_request(request, file, code, message, headers, address)


def links(db: sqlite3.Connection) -> list[dict]:
    """[{name, link, problem}]. The link can be a secret of its own, so it only lives in the app's data."""
    return json.loads(catalog.get(db, KEY, "[]"))


def add(db: sqlite3.Connection, name: str, link: str) -> int:
    """Reads it at once, so a wrong link is seen while it is typed. Returns the number of entries."""
    link = link.strip().replace("webcal://", "https://", 1)
    name = " ".join(name.split()) or urlsplit(link).hostname or "Calendar"
    have = links(db)
    if any(x["name"] == name or x["link"] == link for x in have):
        raise ValueError("That calendar is there already")
    if local_only(db):
        raise ValueError("Local only is on, so nothing can be fetched")
    count = calendar.read_shared(db, name, fetch(link))
    catalog.put(db, KEY, json.dumps([*have, {"name": name, "link": link, "problem": None}]))
    return count


def remove(db: sqlite3.Connection, name: str) -> None:
    """Removes a shared calendar and its entries."""
    catalog.put(db, KEY, json.dumps([x for x in links(db) if x["name"] != name]))
    db.execute("DELETE FROM calendar WHERE source='ics' AND source_ref=?", (name,))


def refresh(db: sqlite3.Connection) -> None:
    """A calendar that can't be reached keeps what it gave last time, and says so."""
    problems = {}
    for x in links(db):
        try:
            calendar.read_shared(db, x["name"], fetch(x["link"]))
            problems[x["name"]] = None
        except Exception as e:
            problems[x["name"]] = str(e) if isinstance(e, ValueError) and "https" in str(e) else "It couldn't be reached or read"
    have = links(db)  # the owner may have changed the list meanwhile
    for name in problems.keys() - {x["name"] for x in have}:
        db.execute("DELETE FROM calendar WHERE source='ics' AND source_ref=?", (name,))
    if have:
        catalog.put(db, KEY, json.dumps([{**x, "problem": problems.get(x["name"])} for x in have]))


def fetch(link: str) -> bytes:
    """Downloads a shared calendar. ValueError if the link is refused, too big or not a calendar."""
    _check(link)
    request = urllib.request.Request(link, headers={"User-Agent": "calendar", "Accept": "text/calendar"})
    with urllib.request.build_opener(_SameRules).open(request, timeout=20) as r:
        content = r.read(TOO_BIG + 1)
    if len(content) > TOO_BIG:
        raise ValueError("That calendar is too big")
    if not content.lstrip(b"\xef\xbb\xbf\r\n ").startswith(b"BEGIN:VCALENDAR"):
        raise ValueError("That link doesn't lead to a calendar")
    return content


def _check(link):
    why = guard.closed_address(link)
    if why:
        raise ValueError(f"{why}, please")


def local_only(db: sqlite3.Connection) -> bool:
    """Whether Local only is on."""
    return catalog.get(db, "local_only") == "on"
