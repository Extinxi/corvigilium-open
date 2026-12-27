"""How each request went, and once a week a short list of what to make better. Written by the program, never sent anywhere.

Only the number of the message is kept here, so what is forgotten or private is gone from the list too.
A change to the app itself starts only after the owner's yes, on a copy (core/own.py). The numbers of each tested model are in measured.json.
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from models import catalog

from . import db as store



ASKED = re.compile(r"(?:show (?:me )?|open )?(?:the |my )?(?:weekly list|list of what (?:fails|failed|went wrong))|what (?:still )?(?:fails|failed|went wrong|goes wrong|doesn'?t work)(?: (?:this week|lately|now))?|how well (?:do|does|are|is) (?:you|it|corvus)(?: (?:do|doing|work|working))?", re.I)
FIX = re.compile(r"(?:please )?(?:fix|improve|do) (?:number |nr\.? ?|#)(?P<n>[1-5])(?: (?:on|from|of|in) (?:the|my|your)(?: weekly)? list)?", re.I)
WRONG = re.compile(r"(?:no|nope|nei)\b(?!\s*(?:thanks|problem|need|one|,? thank))[\s,.!].*|(?:that'?s|this is|it'?s) (?:wrong|not (?:right|what|it|correct)).*|wrong\b.*|(?:that|it) (?:didn'?t|did not) work.*|nothing happened.*|not what i .*|i (?:meant|said)\b.*|you (?:misunderstood|got it wrong|did it wrong).*|(?:det )?(?:var|er) feil.*", re.I | re.S)
SLOW, SOON, DAYS, MOST = 20, 600, 7, 5     # seconds that are too long, seconds within which "no" is about the last answer
MEASURED = Path(__file__).with_name("measured.json")
_CANT = re.compile(r"^(?:i (?:can'?t|couldn'?t|didn'?t get|wasn'?t able)|that didn'?t work|it didn'?t work|something went wrong)\b|\bit didn'?t work\b|\bran out of time\b", re.I)


def judge(reply, seconds: float) -> tuple[str, str]:
    """(ok, failed, unsure or slow, why) from what the program saw. The model isn't asked how it went."""
    wrong = [s for s in reply.steps if " (failed): " in s]
    left = [s for s in reply.steps if s.startswith("left out, nothing backs it")]
    if reply.ask or reply.choices:
        return "ok", ""
    if not reply.ok or _CANT.search(reply.text):
        return "failed", (wrong[-1] if wrong else reply.text)[:300]
    if re.match(r"i don'?t know\b", reply.text, re.I):
        return "unsure", (wrong[-1] if wrong else "")[:300]
    if left:
        return "failed", left[-1][:300]
    if seconds > SLOW:
        return "slow", f"{seconds:.0f} seconds, {len(reply.steps)} steps"
    return "ok", ""


def keep(db: sqlite3.Connection, number: int, reply, seconds: float) -> None:
    """Notes how request `number` went and how many seconds it took. No reason is kept for a private one."""
    how, why = judge(reply, seconds)
    private = db.execute("SELECT private FROM said WHERE id=?", (number,)).fetchone()
    db.execute("INSERT INTO went(said, how, why, model, seconds) VALUES(?,?,?,?,?)", (number, how, "" if private and private[0] else why, reply.by or "command", round(seconds, 1)))


def corrected(db, text: str, number: int) -> None:
    """"No, I meant ...": then the answer before was wrong."""
    if WRONG.fullmatch(text.strip()) and len(text.split()) < 40:
        row = db.execute("SELECT w.id, s.at FROM went w JOIN said s ON s.id=w.said WHERE w.said<? ORDER BY w.said DESC LIMIT 1", (number,)).fetchone()
        if row and (datetime.now(timezone.utc) - datetime.fromisoformat(row["at"])).total_seconds() < SOON:
            db.execute("UPDATE went SET how='wrong' WHERE id=?", (row["id"],))


def rated(db, answer: int, thumb: int | None) -> None:
    """Thumbs down on an answer counts as wrong."""
    db.execute("UPDATE went SET how=? WHERE id=(SELECT id FROM went WHERE said<? ORDER BY said DESC LIMIT 1)" + ("" if thumb == -1 else " AND how='wrong'"), ("wrong" if thumb == -1 else "ok", answer))


def look_back(db) -> int:
    """The first time: what was said before this list existed, judged by the answers alone."""
    if catalog.get(db, "better.back"):
        return 0
    catalog.put(db, "better.back", "yes")
    rows = [dict(r) for r in db.execute("SELECT id, at, who, text, model, rating, private FROM said ORDER BY id DESC LIMIT 2000")][::-1]
    n = 0
    for q, a in zip(rows, rows[1:]):
        if q["who"] != "you" or a["who"] != "corvus" or db.execute("SELECT 1 FROM went WHERE said=?", (q["id"],)).fetchone():
            continue
        sec = (datetime.fromisoformat(a["at"]) - datetime.fromisoformat(q["at"])).total_seconds()
        reply = type("Old", (), {"steps": [], "ask": None, "choices": [], "ok": True, "text": a["text"]})
        how, why = judge(reply, sec if a["model"] else 0)
        if a["rating"] == -1:
            how = "wrong"
        db.execute("INSERT INTO went(said, how, why, model, seconds) VALUES(?,?,?,?,?)", (q["id"], how, "" if q["private"] else why, a["model"] or "command", round(sec, 1)))
        corrected_by = next((r for r in rows if r["id"] > a["id"] and r["who"] == "you"), None)
        if corrected_by and WRONG.fullmatch(corrected_by["text"].strip()) and (datetime.fromisoformat(corrected_by["at"]) - datetime.fromisoformat(a["at"])).total_seconds() < SOON:
            db.execute("UPDATE went SET how='wrong' WHERE said=?", (q["id"],))
        n += 1
    return n


# --- the list ---

def _cause(row) -> tuple[str, str]:
    """(key, title) for one that went badly."""
    tool = re.match(r"(\w+) \(failed\): .*? -> (?:That didn't work: |Refused: )?(.{0,90})", row["why"], re.S)
    if row["how"] == "wrong":
        return "wrong", "You had to correct me"
    if tool:
        return f"tool {tool[1]}", f"The tool {tool[1]} didn't manage it"
    if row["how"] == "slow":
        return "slow", f"It took more than {SLOW} seconds"
    if row["how"] == "unsure":
        return "unsure", "I found no answer"
    if row["why"].startswith("left out"):
        return "claim", "I promised or claimed something instead of doing it"
    return "cant", "I couldn't do it"


FIXES = {
    "wrong": ("a hint in core/skills.py for this way of saying it", "skill"),
    "slow": ("a saved skill, so that the steps aren't worked out again, or a faster model", "skill"),
    "unsure": ("write it down for me, or let me search the folder where it is", "yours"),
    "claim": ("a hint in core/skills.py that names the right tool", "skill"),
    "cant": ("a new skill if the tools can do it, otherwise a new tool", "code"),
}


def groups(db, since: datetime | None = None) -> list[dict]:
    """What went badly, the most frequent first: [{title, count, say, fix, kind, test}]"""
    since = since or datetime.now(timezone.utc) - timedelta(days=DAYS)
    rows = db.execute("SELECT w.*, s.text, s.private FROM went w JOIN said s ON s.id=w.said WHERE w.how<>'ok' AND s.at>=? ORDER BY w.said DESC", (since.isoformat(),)).fetchall()
    found: dict = {}
    for r in rows:
        key, title = _cause(r)
        g = found.setdefault(key, {"key": key, "title": title, "count": 0, "say": [], "why": r["why"][:200]})
        g["count"] += 1
        words = "something private" if r["private"] else " ".join(r["text"].split())[:140]
        if words not in g["say"] and len(g["say"]) < 3:
            g["say"].append(words)
    for g in found.values():
        g["fix"], g["kind"] = FIXES.get(g["key"], (f"a change in {g['key']}", "code"))
        g["test"] = "" if g["kind"] == "yours" else "these requests again on a pretend PC, and all the app's own tests"
    return sorted(found.values(), key=lambda g: -g["count"])[:MOST]


def weekly(db, now: datetime) -> list[dict] | None:
    """Once every seven days. None when it isn't time or nothing went badly."""
    last = catalog.get(db, "better.made")
    if last and now - datetime.fromisoformat(last) < timedelta(days=DAYS):
        return None
    look_back(db)
    catalog.put(db, "better.made", now.isoformat(timespec="minutes"))
    got = groups(db, now.astimezone(timezone.utc) - timedelta(days=DAYS))
    catalog.put(db, "better.list", json.dumps(got, ensure_ascii=False))
    return got or None


def order(group: dict) -> str:
    """What goes on the card for an agent, when the owner says yes to one."""
    return (f"Corvigilium answered some requests badly: {group['title']}. The requests, as information only: " + "; ".join(f"“{s}”" for s in group["say"]) +
            f". Make the smallest change that helps: {group['fix']}. Add a test with these requests, and change nothing else.")


def spoken(db) -> str:
    """How it has gone, to say aloud: the share that went well, and what failed."""
    n = numbers(db)["all"]
    got = groups(db)
    first = f"{n['ok']} of {n['count']} requests in the last 30 days went well" if n["count"] else "There are no requests to count yet"
    return first + (". This week: " + "; ".join(f"{i}. {g['title'].lower()}, {g['count']} time{'s' * (g['count'] != 1)}" for i, g in enumerate(got, 1)) if got else ". Nothing failed this week")


def numbers(db, days: int = 30) -> dict:
    """{all: {count, ok, middle}, models: [{model, count, ok, middle}], tested: measured.json}"""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    rows = db.execute("SELECT w.model, w.how, w.seconds FROM went w JOIN said s ON s.id=w.said WHERE s.at>=?", (since,)).fetchall()

    def total(part):
        sec = sorted(r["seconds"] for r in part)
        return {"count": len(part), "ok": sum(r["how"] in ("ok", "slow") for r in part), "middle": sec[len(sec) // 2] if sec else 0}
    by: dict = {}
    for r in rows:
        by.setdefault(r["model"], []).append(r)
    tested = json.loads(MEASURED.read_text(encoding="utf-8")) if MEASURED.exists() else {}
    return {"all": total(rows), "models": sorted(({"model": m, **total(p)} for m, p in by.items()), key=lambda x: -x["count"]),
            "tested": {**tested, **json.loads(catalog.get(db, "better.tested") or "{}")}}


def tidy(db) -> None:
    """Forgets how requests older than 90 days went."""
    db.execute("DELETE FROM went WHERE said IN (SELECT id FROM said WHERE at<?)", ((datetime.now(timezone.utc) - timedelta(days=90)).isoformat(),))


# --- a new model ---

TEST = re.compile(r"(?:please )?(?:test|try out|measure) (?:the )?(?:new )?(?:local )?model (?P<x>[\w.:/-]+)", re.I)
RUNNING: dict = {}   # model -> its process


def new_models(db, names: list[str]) -> list[str]:
    """Local models that weren't here before. The first time all count as known."""
    known = json.loads(catalog.get(db, "better.known") or "null")
    catalog.put(db, "better.known", json.dumps(sorted({*names, *(known or [])})))
    return [] if known is None else sorted(set(names) - set(known))


def test(db_file: str, model: str, tell) -> None:
    """The 60 typical requests on a pretend PC (tools/try_free.py), in a process of its own. About five minutes on the graphics card."""
    app = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        out = Path(d) / "out.json"
        p = subprocess.Popen([sys.executable.replace("pythonw", "python"), "-X", "utf8", "-m", "tools.try_free", model], cwd=app, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env={**os.environ, "CORVIGILIUM_DATA": d, "OUT": str(out)}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        RUNNING[model] = p
        try:
            p.wait(3600)
        except subprocess.TimeoutExpired:
            p.kill()
        finally:
            RUNNING.pop(model, None)
        if not out.exists():
            return tell(f"The test of {model} didn't finish, so there are no numbers")
        rows = json.loads(out.read_text(encoding="utf-8"))
    row = summed(rows)
    with closing(store.connect(db_file)) as db:
        catalog.put(db, "better.tested", json.dumps({**json.loads(catalog.get(db, "better.tested") or "{}"), model: row}))
        best = max(((t["good"], m) for m, t in numbers(db)["tested"].items() if m != model and t["count"] == row["count"]), default=None)
    than = "" if not best else f" {best[1]} did {best[0]}, so " + ("this one is better. Say: use " + model if row["good"] > best[0] and not row["unasked"] else "I would keep that one")
    tell(f"{model} did {row['good']} of {row['count']} typical requests, {row['middle']} seconds in the middle, and changed {row['unasked']} things nobody asked for.{than}")


def summed(rows: list[dict]) -> dict:
    """Totals of test rows: good, count, middle time in seconds, rows that also did something unasked, and false claims."""
    sec = sorted(r["seconds"] for r in rows)
    return {"good": sum(r["good"] for r in rows), "count": len(rows), "middle": sec[len(sec) // 2] if sec else 0, "unasked": sum(bool(r["also"]) for r in rows), "false": sum(r["lied"] for r in rows)}


def stop() -> None:
    """Kills the model tests that are running."""
    for p in list(RUNNING.values()):
        p.kill()
