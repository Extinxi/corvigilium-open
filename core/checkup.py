"""The daily checkup. Asks every source, saves what each said, and never hides one that failed."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date

from sources import github, posts, planner, projects

from . import registry, shared, truth

SOURCES = {"planner": ("Calendar and school", planner.collect), "projects": ("Projects", projects.collect),
           "backup": ("Backup", projects.backup), "github": ("GitHub", github.collect),
           "posts": ("Morning Minute", posts.collect)}


ONLINE = {"github"}  # the ones that ask something outside the PC


def run(db: sqlite3.Connection, day: date | None = None, only: list[str] | None = None) -> dict:
    """Asks the sources again and saves the answers. A failed one keeps no old numbers."""
    day = day or date.today()
    names = only or list(SOURCES)
    with_db = [n for n in names if n == "planner"]  # the database belongs to this thread
    answers = {n: _ask(n, db, day) for n in with_db}
    if shared.local_only(db):
        answers |= {n: ("failed", {"why": "Local only is on"}) for n in names if n in ONLINE}
    rest = [n for n in names if n not in answers]
    if rest:
        with ThreadPoolExecutor(len(rest)) as pool:
            answers |= dict(zip(rest, pool.map(lambda n: _ask(n, None, day), rest)))
    for name, (result, detail) in answers.items():
        db.execute("INSERT INTO checks VALUES(?,?,?,?) ON CONFLICT(day,source) DO UPDATE SET result=excluded.result,"
                   " detail=excluded.detail", (day.isoformat(), name, result, json.dumps(detail, ensure_ascii=False)))
    return read(db, day)


def _ask(name, db, day):
    try:
        facts = SOURCES[name][1](db, day)
    except Exception as e:  # one broken source must not stop the others
        return "failed", {"why": str(e) if isinstance(e, RuntimeError) else type(e).__name__}
    return ("ok" if facts else "empty"), {"facts": [asdict(f) for f in facts]}


def read(db: sqlite3.Connection, day: date | None = None) -> dict:
    """What Today shows. `not_checked` names each source without an answer for this day."""
    day = day or date.today()
    rows = {r["source"]: r for r in db.execute("SELECT * FROM checks WHERE day=?", (day.isoformat(),))}
    data = registry.load()
    names = {p["id"]: p["name"] for p in registry.projects(data)}
    over = {p["id"] for p in registry.projects(data) if p["state"] == "finished"}  # its facts aren't things to do
    silent = registry.paused(data)  # left out here and not when it is saved, so an unpause brings it back at once
    waits, news, not_checked = [], [], []
    for source, (title, _) in SOURCES.items():
        row = rows.get(source)
        detail = json.loads(row["detail"]) if row else {}
        if title in {names[p] for p in silent}:
            continue
        if not row or row["result"] == "failed":
            not_checked.append({"source": title, "why": detail.get("why", "Not asked yet")})
            continue
        for f in detail["facts"]:
            if f["project"] not in silent | over:
                (waits if f["waits"] else news).append({**f, "source": title, "name": names.get(f["project"])})
    asks = [{**dict(r), "own": bool(r["own"])} for r in db.execute("SELECT id, project, question, voice_ok, asked, action LIKE '{\"kind\": \"own\"%' AS own FROM asks WHERE answer IS NULL ORDER BY id") if r["project"] not in silent]
    ended = [{**dict(r), "says": truth.STATES[r["state"]] + (", only a part" if r["state"] == "partly" else "")} for r in db.execute("SELECT id, project, agent, goal, state, answer FROM jobs WHERE substr(ended,1,10) >= ?"
                                         " ORDER BY ended DESC LIMIT 20", (date.fromordinal(day.toordinal() - 1).isoformat(),)) if r["project"] not in silent]
    return {"day": day.isoformat(), "asks": asks, "waits": waits, "news": news, "jobs": ended, "not_checked": not_checked}


def as_text(today: dict) -> str:
    """Plain text without a model, also what Corvus reads aloud."""
    lines = [f"Question: {a['question']}" for a in today["asks"]] + [f["text"] for f in today["waits"]]
    parts = ["Waits for you: " + "; ".join(lines) if lines else "Nothing waits for you"]
    if today["news"]:
        more = len(today["news"]) - 8
        parts.append("; ".join(f["text"] for f in today["news"][:8]) + (f"; and {more} more" if more > 0 else ""))
    if today["jobs"]:
        parts.append("Jobs: " + "; ".join(f"{j['goal']} ({j['says']})" for j in today["jobs"]))
    if today["not_checked"]:
        parts.append("Not checked: " + ", ".join(f"{n['source']} ({n['why']})" for n in today["not_checked"]))
    return ". ".join(parts) + "."
