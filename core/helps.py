"""Helps before the owner asks: a morning overview, "tell me when …", promises, and suggestions that wait for a good moment.

The program collects and decides, from what stands in the record. No model decides when to interrupt.
Everything is collected quietly and shown when the owner comes back. Only something with a time limit may interrupt, never in a game,
a call, a full screen or while they type, and at most three times a day. Nothing is said twice.
What the owner has asked for by name, such as a reminder in the calendar or a timer, is not a suggestion and isn't counted here.
"""
import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from models import catalog

from . import calendar, clash, db as store, figures, paths, registry, tasks, when

MOST = 3                              # interruptions a day, from Settings: helps.most
AWAY = 300                            # seconds without mouse or keys: away
TYPING = 8                            # seconds since the last key or click: busy
SOON = timedelta(hours=3)             # what has a time limit may interrupt from this long before
KINDS = {"deadline": "Deadlines", "promise": "Things you said you would do", "watch": "What you asked me to watch", "done": "Finished work", "tidy": "Tidying", "better": "The weekly list of what to do better", "clash": "Notes that contradict each other"}
EVERY = {"page": 30, "price": 60, "release": 180, "file": 1, "folder": 1, "download": 1, "job": 1}  # minutes between two looks
SAME_KIND = {"never": 2}


@dataclass
class Moment:
    """How the owner is right now, as the program sees it."""
    now: datetime
    still: float = 0.0        # seconds since the last key or click
    game: bool = False
    call: bool = False
    full: bool = False        # a video or a presentation over the whole screen

    @property
    def away(self): return self.still >= AWAY

    @property
    def busy(self): return self.game or self.call or self.full or self.still < TYPING


def on(db, part) -> bool:
    """Whether this help is turned on. All are on from the start except the evening one."""
    return (catalog.get(db, f"helps.{part}") or ("off" if part == "evening" else "on")) == "on"


def most(db) -> int:
    """How many interruptions a day are allowed, from 0 to 10."""
    return max(0, min(10, int(catalog.get(db, "helps.most") or MOST)))


# --- suggestions ---

def offer(db, kind: str, key: str, text: str, due: datetime | None = None) -> int | None:
    """Collects one thing. The same `key` is never collected twice, and a kind that was turned off isn't collected at all."""
    if kind in off(db):
        return None
    got = db.execute("INSERT OR IGNORE INTO offers(kind, key, text, due, made) VALUES(?,?,?,?,?)", (kind, key[:200], text, due and due.isoformat(timespec="minutes"), store.now()))
    return got.lastrowid if got.rowcount else None


def off(db) -> set[str]:
    """The kinds of suggestion the owner has said never to often enough that they are off."""
    return {r[0] for r in db.execute("SELECT kind FROM offers WHERE answer='never' GROUP BY kind HAVING count(*)>=?", (SAME_KIND["never"],))}


def answer(db, number: int, word: str, now: datetime) -> str:
    """good, not now (again tomorrow, once), or never."""
    row = db.execute("SELECT * FROM offers WHERE id=?", (number,)).fetchone()
    if not row or word not in ("good", "not now", "never"):
        raise ValueError("There is no such suggestion")
    db.execute("UPDATE offers SET answer=?, again=? WHERE id=?", (word, (now + timedelta(days=1)).isoformat(timespec="minutes") if word == "not now" and not row["again"] else None, number))
    if word == "never" and row["kind"] in off(db):
        return f"I stop suggesting that kind: {KINDS[row['kind']].lower()}. You can turn it on again in Settings"
    return {"good": "Good to know", "not now": "Okay. I bring it up once more tomorrow" if not row["again"] else "Okay, I leave it", "never": "Okay, not that one again"}[word]


def turn_on(db, kind: str) -> None:
    """Turns a kind of suggestion on again by taking back its nevers."""
    db.execute("UPDATE offers SET answer='not now' WHERE kind=? AND answer='never'", (kind,))


def waiting(db, now: datetime) -> list[dict]:
    """What hasn't been shown, or is to be shown once more. Things whose time has passed fall out."""
    rows = db.execute("SELECT * FROM offers WHERE (shown IS NULL OR answer='not now' AND again IS NOT NULL AND again<=? AND shown<again) AND kind NOT IN (SELECT kind FROM offers WHERE answer='never' GROUP BY kind HAVING count(*)>=2)"
                      " ORDER BY due IS NULL, due, id", (now.isoformat(timespec="minutes"),)).fetchall()
    return [dict(r) for r in rows if not r["due"] or datetime.fromisoformat(r["due"]) > now]


def _shown(db, rows, now, interrupted=False):
    for r in rows:
        db.execute("UPDATE offers SET shown=?, interrupted=max(interrupted,?) WHERE id=?", (now.isoformat(timespec="minutes"), int(interrupted), r["id"]))


def interruptions(db, now: datetime) -> int:
    """How many times the owner has been interrupted on the date of `now`."""
    return db.execute("SELECT count(*) FROM offers WHERE interrupted=1 AND shown LIKE ?", (f"{now.date().isoformat()}%",)).fetchone()[0]


# --- collecting ---

def collect(db: sqlite3.Connection, now: datetime) -> None:
    """From the record only: the school's dates, promises, finished work."""
    silent = registry.paused()
    for e in calendar.between(db, now.date(), now.date() + timedelta(3)):
        if e.get("source") == "note" and e.get("project") not in silent:
            due = datetime.fromisoformat(e["starts"]) if len(e["starts"]) > 10 else datetime.combine(datetime.fromisoformat(e["starts"]).date(), datetime.min.time()) + timedelta(hours=8)
            offer(db, "deadline", f"deadline {e.get('uid') or e['title']} {e['starts']}", f"{e['title']} is {when.spoken(e['starts'], now.date())}", due)
    for f in db.execute("SELECT id, text, since FROM facts WHERE kind='promise' AND until IS NULL").fetchall():
        said_at = datetime.fromisoformat(f["since"]).replace(tzinfo=None) if len(f["since"]) > 10 else datetime.fromisoformat(f["since"])
        found = when.find(f["text"], said_at)
        if found and found.day >= now.date() and found.day - now.date() <= timedelta(1):
            due = datetime.combine(found.day, found.at) if found.at else datetime.combine(found.day, datetime.min.time()) + timedelta(hours=20)
            offer(db, "promise", f"promise {f['id']}", f"You said: {f['text']}", due)


# --- "tell me when …" ---

def watch(db, what: str, kind: str, target: str, until: str = "", *, look=None) -> int:
    """Begins with one look, so that only a change counts, and a wrong address is told at once."""
    first = (look or see)(kind, target, until, db)
    return db.execute("INSERT INTO watches(what, kind, target, until, state, seen, next, made) VALUES(?,?,?,?,'on',?,?,?)",
                      (what, kind, target, until, json.dumps(first), tasks.clock().isoformat(timespec="minutes"), store.now())).lastrowid


def price(text: str) -> float | None:
    """The first price on a page."""
    n = r"(?<![\d.,])(\d{1,3}(?:[ .,\u00a0]\d{3})+(?:[.,]\d\d)?|\d+(?:[.,]\d\d)?)(?!\d)"
    m = re.search(rf"(?:kr\.?|nok|€|\$|£)\s*{n}|{n}\s*(?:kr\b|nok\b|,-|€|\$|£)", text, re.I)
    if not m:
        return None
    n = re.sub(r"[ \u00a0]", "", m[1] or m[2])
    n = re.sub(r"[.,](?=\d{3}(?:\D|$))", "", n).replace(",", ".").strip(".")
    try:
        return float(n)
    except ValueError:
        return None


def see(kind: str, target: str, until: str, db) -> dict:
    """What it is like now. Only the program looks."""
    if kind in ("page", "price", "release"):
        from . import web
        text = web.read(target, db)
        if kind == "price":
            return {"price": price(text)}
        if kind == "release":
            return {"mark": next(iter(re.findall(r"\bv?\d+\.\d+(?:\.\d+)*(?:-[\w.]+)?\b", text)), "")}
        return {"has": until.casefold() in text.casefold()} if until else {"mark": hashlib.sha256(re.sub(r"\d+", "", text).encode()).hexdigest()[:16]}
    if kind == "job":
        row = db.execute("SELECT state FROM jobs WHERE id=?", (int(target),)).fetchone()
        return {"state": row["state"] if row else "gone"}
    p = Path(target)
    if kind == "file":
        return {"there": p.is_file(), "size": p.stat().st_size if p.is_file() else 0, "changed": int(p.stat().st_mtime) if p.is_file() else 0}
    names = sorted(f.name for f in p.iterdir()) if p.is_dir() else []
    if kind == "download":
        return {"half": [n for n in names if n.lower().endswith((".part", ".crdownload", ".download", ".tmp"))], "names": names[-4000:]}
    return {"names": names[-4000:]}


def happened(row: dict, now: dict) -> str | None:
    """What came of it, in words, or None."""
    before, kind = json.loads(row["seen"]), row["kind"]
    if kind == "price":
        if now["price"] is None:
            return None
        limit = re.search(r"\d[\d .]*", row["until"])
        if limit:
            return f"the price is {now['price']:g}" if now["price"] <= float(re.sub(r"[ .]", "", limit[0])) else None
        return f"the price went from {before['price']:g} to {now['price']:g}" if before.get("price") is not None and now["price"] != before["price"] else None
    if kind == "release":
        return f"there is a new version, {now['mark']}" if now["mark"] and now["mark"] != before.get("mark") else None
    if kind == "page":
        if row["until"]:
            return f"the page says \"{row['until']}\"" if now["has"] and not before.get("has") else None
        return "the page changed" if now["mark"] != before["mark"] else None
    if kind == "job":
        return f"it is {now['state']}" if now["state"] in ("done", "partly", "failed", "stopped", "gone") else None
    if kind == "file":
        if now["there"] != before["there"]:
            return "the file is there" if now["there"] else "the file is gone"
        return "the file changed" if now["there"] and (now["size"], now["changed"]) != (before["size"], before["changed"]) else None
    new = [n for n in now["names"] if n not in before["names"] and not n.lower().endswith((".part", ".crdownload", ".download", ".tmp"))]
    if kind == "download":
        return f"{new[0]} is downloaded" if new and len(now["half"]) < max(1, len(before["half"])) else None
    return f"new in the folder: {', '.join(new[:5])}" if new else None


def round_of_watches(db, now: datetime, look=see, local_only=False) -> None:
    """Looks at up to three watches that are due and offers what happened. `local_only` skips those on the web."""
    for row in db.execute("SELECT * FROM watches WHERE state='on' AND next<=? ORDER BY next LIMIT 3", (now.isoformat(timespec="minutes"),)).fetchall():
        row = dict(row)
        if local_only and row["kind"] in ("page", "price", "release"):
            continue
        try:
            seen = look(row["kind"], row["target"], row["until"], db)
            came = happened(row, seen)
            db.execute("UPDATE watches SET fails=0 WHERE id=?", (row["id"],))
        except (OSError, ValueError, PermissionError) as e:
            db.execute("UPDATE watches SET fails=fails+1 WHERE id=?", (row["id"],))
            seen, came = None, None
            if row["fails"] + 1 >= 8:
                came = f"I can't look any more ({str(e)[:100]})"
        if came:  # once, and then it is over
            db.execute("UPDATE watches SET state='done', told=? WHERE id=?", (store.now(), row["id"]))
            offer(db, "watch", f"watch {row['id']}", f"{row['what'][:1].upper()}{row['what'][1:]}: {came}", now + timedelta(hours=12))
        else:
            wait = EVERY[row["kind"]] * (1 + min(row["fails"], 4))
            db.execute("UPDATE watches SET next=? WHERE id=?", ((now + timedelta(minutes=wait)).isoformat(timespec="minutes"), row["id"]))


ASKED = re.compile(r"(?:tell|let|notify|warn|message) me (?:know )?(?:when|if|once|as soon as) (?P<x>.+)", re.I)


def read_watch(text: str) -> dict | None:
    """{kind, target, until, what} for what can be read without a model. None: the model works out the fields."""
    m = ASKED.fullmatch(text.strip(" .!?"))
    if not m:
        return None
    x = m["x"]
    address = re.search(r"https?://\S+|\b[\w-]+(?:\.[\w-]+)+/\S*|\b[\w-]+\.(?:com|no|org|net|io|dev|gg)\b", x)
    if not address and re.search(r"\b(?:the|my|this|that|a)? ?downloads? (?:is|are|has|have|finish\w*|gets?|completes?)\b|\b(?:has|is|'s) (?:finished )?download(?:ed|ing)\b|finish\w* downloading", x, re.I):
        folder = paths.personal().get("Downloads")
        return folder and {"kind": "download", "target": str(folder), "until": "", "what": "Your download"}
    if m2 := re.search(r"\bjob (?:number )?(\d+)", x):
        return {"kind": "job", "target": m2[1], "until": "", "what": f"Job {m2[1]}"}
    if address:
        where = address[0].rstrip(".,")
        where = where if where.startswith("http") else f"https://{where}"
        host = urlsplit(where).hostname
        under = re.search(r"(?:under|below|less than|cheaper than|down to|at most)\s*(?:kr\.?|nok|€|\$|£)?\s*(\d[\d .]*)", x, re.I)
        if under or re.search(r"\b(?:price|cost|cheaper)\b", x, re.I):
            return {"kind": "price", "target": where, "until": under[1].strip() if under else "", "what": f"The price on {host}"}
        if re.search(r"\b(?:new version|release|update)\b", x, re.I):
            return {"kind": "release", "target": where, "until": "", "what": f"A new version on {host}"}
        says = re.search(r"(?:says?|shows?|contains?|has) [\"“']?(.+?)[\"”']?$", x.replace(address[0], "").strip(), re.I)
        return {"kind": "page", "target": where, "until": says[1] if says else "", "what": host}
    return None


# --- the moment ---

def morning(db, now: datetime, since: datetime | None) -> str:
    """Today, what is due, what Corvus finished, and at most three things worth doing. Written by the program from the record."""
    lines = [f"Good morning. It is {now:%A} {now.day} {now:%B}."]
    today = [e for e in calendar.between(db, now.date(), now.date()) if e.get("project") not in registry.paused()]
    lines.append("Today: " + ("; ".join(f"{e['title']}{' at ' + e['starts'][11:16] if len(e['starts']) > 10 else ''}" for e in today[:8]) or "nothing in the calendar") + ".")
    ahead = [e for e in calendar.between(db, now.date() + timedelta(1), now.date() + timedelta(7)) if e.get("source") == "note" and e.get("project") not in registry.paused()]
    if ahead:
        lines.append("Coming deadlines: " + "; ".join(f"{e['title']} {when.spoken(e['starts'][:10], now.date())}" for e in ahead[:5]) + ".")
    if numbers := figures.morning(now.date()):
        lines.append(numbers)
    if did := finished(db, since):
        lines.append("Finished while you were away: " + "; ".join(did[:5]) + ".")
    worth = waiting(db, now)[:3]
    if worth:
        lines.append("Worth a look: " + " ".join(f"{n}) {o['text'].rstrip('.')}." for n, o in enumerate(worth, 1)))
        _shown(db, worth, now)
    return "\n".join(lines)


def evening(db, now: datetime) -> str:
    """The evening summary: what was finished today and what is still open."""
    start = datetime.combine(now.date(), datetime.min.time())
    did, left = finished(db, start), waiting(db, now)
    return ("Today I finished: " + ("; ".join(did[:8]) or "nothing on my own") + ".\nStill open: "
            + ("; ".join([o["text"] for o in left[:5]] + [f"{r['text']} ({tasks.spoken(r)})" for r in tasks.open_ones(db)[:3]]) or "nothing I know of") + ".")


def finished(db, since: datetime | None) -> list[str]:
    """Jobs and tasks that ended since `since`, a local time; None means the last 16 hours."""
    from zoneinfo import ZoneInfo
    at = (since or tasks.clock() - timedelta(hours=16)).replace(tzinfo=ZoneInfo(calendar.ZONE)).astimezone(ZoneInfo("UTC")).isoformat()
    silent = registry.paused()
    jobs = [f"{r['goal'][:80]} ({r['agent']}, {r['state']})" for r in db.execute("SELECT goal, agent, state, project FROM jobs JOIN job_runs ON job=id WHERE state IN ('done','partly','failed') AND ended>=? ORDER BY ended", (at,)) if r["project"] not in silent]
    return jobs + [f"{r['text'][:80]} ({'didn’t work' if r['state'] == 'failed' else 'done'})" for r in db.execute("SELECT text, state FROM tasks WHERE last>=? AND last IS NOT NULL ORDER BY last", (at,))]


class Helper:
    """`say(text, loud)` puts it in the talk; loud also gives a box by the clock. `moment()` tells how the owner is now."""

    def __init__(self, say, moment, look=see):
        self.say, self.moment, self.look = say, moment, look
        self.was_away, self.collected = True, None
        self.deep = False                    # the window turns on what takes a model, such as looking for contradictions

    def round(self, db, local_only=False) -> None:
        m = self.moment()
        now = m.now
        round_of_watches(db, now, self.look, local_only)
        if not self.collected or now - self.collected >= timedelta(minutes=10):
            self.collected = now
            collect(db, now)
        if m.away or m.game or m.call or m.full:
            self.was_away = True
            if self.deep and m.away and not (m.game or m.call or m.full):
                clash.weekly(store.connect, now, offer, stopped=lambda: not self.moment().away)
            return
        back, day = self.was_away, now.date().isoformat()
        last = catalog.get(db, "helps.seen")
        if back and now.hour >= 5 and on(db, "morning") and catalog.get(db, "helps.morning.day") != day:
            catalog.put(db, "helps.morning.day", day)  # first, so that it can't come twice
            self.say(morning(db, now, datetime.fromisoformat(last) if last else None), False)
        elif back:
            rows = waiting(db, now)[:5]
            if rows:
                _shown(db, rows, now)
                self.say("While you were away: " + " ".join(f"{r['text'].rstrip('.')}." for r in rows), False)
        self.was_away = False
        catalog.put(db, "helps.seen", now.isoformat(timespec="minutes"))
        if now.hour >= 20 and on(db, "evening") and catalog.get(db, "helps.evening.day") != day:
            catalog.put(db, "helps.evening.day", day)
            self.say(evening(db, now), False)
        if m.busy or interruptions(db, now) >= most(db):
            return
        urgent = [r for r in waiting(db, now) if r["due"] and (r["kind"] == "watch" or datetime.fromisoformat(r["due"]) - now <= SOON)]
        if urgent:
            _shown(db, urgent[:1], now, interrupted=True)
            self.say(urgent[0]["text"], True)


# --- promises in the talk ---

PROMISE = re.compile(r"\b(?:i(?:'ll| will| have to| need to| must| should| promised(?: \w+)? to| gotta|'ve got to| ?am going to|'m going to)) (?P<x>(?!be\b|have\b|say\b|see\b|think\b|ask\b|tell you\b|let you\b|not\b|never\b|go now\b|sleep\b)\w+.+)", re.I)


def promise(text: str, now: datetime) -> dict | None:
    """Something the owner says they will do, with a day. {title, starts}. Not in a question or an order to Corvus."""
    m = PROMISE.search(text)
    if not m or "?" in text or re.search(r"\bremind me|\bcan you|\bcould you|\bif i\b|\bcalendar\b", text, re.I):
        return None
    found = when.find(re.split(r"[.!;]", m["x"])[0], now)
    if not found or not found.rest or len(found.rest.split()) > 12 or found.day < now.date() or not when.DAY.search(m["x"]):
        return None
    title = re.sub(r"^(?:to )", "", found.rest).strip(" ,")
    return {"title": title[:1].upper() + title[1:], "starts": found.starts}
