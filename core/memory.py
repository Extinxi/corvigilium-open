"""What Corvus knows about the owner: facts in the app's own data, each with where it came from, since when, and whether it still holds.

A new fact ends the one it replaces but keeps it as history. The most important ones stand in a note in the vault, which every
model reads and the owner may edit: a line that is changed, added or deleted there counts here too.
It grows by itself unless that is turned off. Only the owner's own sentences are learned from, never what a model, a note
or a web page says. A local model learns when it has been quiet for a while, and Claude has a tool for it.
"""
import json
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from models import catalog

from . import private, registry, said
from .db import now

NOTE = "Memory/What Corvus Remembers.md"
SHOWN = 120      # lines in the note. The store itself has no limit
LONGEST = 300    # letters in one fact
KINDS = (("promise", r"\b(?:promised|has to|have to|must|owes?|needs? to|will)\b"), ("plan", r"\b(?:plans?|wants? to|going to|is building|tomorrow|next (?:week|month|year)|trip|goal)\b"),
         ("preference", r"\b(?:likes?|loves?|hates?|prefers?|favou?rites?|dislikes?|enjoys?|can't stand|wants?|always|never)\b"),
         ("person", r"\b(?:mother|mom|mum|father|dad|brother|sister|friend|girlfriend|boyfriend|teacher|cousin|uncle|aunt|grand\w+|boss|neighbou?r|dog|cat)\b"),
         ("project", r"\b(?:project|game|app|website|channel|corvigilium|zen|roblox)\b"))
FACTS = {"type": "object", "properties": {"facts": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {"text": {"type": "string"}, "replaces": {"type": "integer"}}, "required": ["text", "replaces"]}}}, "required": ["facts"]}
LEARN = """You read what the owner said to an assistant and pick out only what will still be useful in a month: lasting facts about the owner, their preferences, people, plans and how they want things done.
Reply with JSON: {"facts": [{"text": "...", "replaces": 0}]}. Each text is one short sentence in English that begins with "The owner". Most talk holds none, then the list is empty.
"replaces" is the number of a known fact that is no longer true because of the new one, or 0.
Never include orders to the assistant, questions, passing moods, passwords, codes or numbers of cards and accounts, or something that is already known."""
SMALL = {"i", "my", "me", "mine", "the", "that", "a", "an", "and", "or", "of", "to", "in", "on", "at", "for", "with", "owner", "owners", "s", "is", "are", "am", "was", "be", "has", "have", "it", "its", "about", "this", "what", "you", "said"}
# "My favourite colour is green": what is said about, how, and what is said about it.
SPLIT = re.compile(r"^(?P<about>.+?)\s+(?P<verb>is|are|was|will be|has|goes|lives|works|starts|costs|studies|uses|weighs|earns|er)\s+(?P<value>.+)$", re.I)
ONE = re.compile(r"\b(?:(?:favou?rite|best) [\w ]+|name|address|birthday|age|e-?mail|phone|school|class|job|work|size|height|weight|deadline|goal|teacher|boss|model|editor|bedtime|colou?r|username|nickname)$", re.I)  # there is only one of these
VALUES = {"day": r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|\b\d{4}-\d\d-\d\d\b|\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b|\btomorrow\b",
          "time": r"\b\d\d?[:.]\d\d\b|\b\d\d? ?(?:am|pm)\b|\bat \d\d?\b", "number": r"\b\d+(?:[.,]\d+)?\b"}
NOT = re.compile(r"\b(?:does not|doesn't|do not|don't|no longer|not|never|stopped|any ?more|isn't|is not)\b", re.I)


def file() -> Path:
    """The note in the hub vault that shows the most important facts."""
    data = registry.load()
    return registry.vault_dirs(data)[data["hub"]] / NOTE


def _same(text):
    """Without small differences, so "I like tea" and "The owner likes tea" are one."""
    text = re.sub(r"\bmy\b", "owners", re.sub(r"\bi am\b|\bi'm\b", "owner is", text.casefold().replace("’", "'")))
    text = re.sub(r"\bi (?:have|'ve)\b", "owner has", text).replace("owner's", "owners")
    text = re.sub(r"\bi (go|do)\b", r"owner \1es", text)
    text = re.sub(r"\bi (\w+?)(?=\b)", lambda m: f"owner {m[1]}" if m[1].endswith(("s", "ed")) or m[1] in ("will", "can", "must", "don't") else f"owner {m[1]}s", text)
    return " ".join(re.findall(r"\w+", text))


def words(text) -> set[str]:
    """The ones that say what it is about, with the same ending."""
    return {re.sub(r"(?<=\w{3})(?:ies|es|s)$", "", w) for w in re.findall(r"\w+", text.casefold())} - SMALL


def _rows(db, everything=False):
    return [dict(r) for r in db.execute(f"SELECT * FROM facts {'' if everything else 'WHERE until IS NULL'} ORDER BY since, id")]


def current(db: sqlite3.Connection) -> list[dict]:
    """What holds now, oldest first."""
    _from_note(db)
    return _rows(db)


def lines(db) -> list[str]:
    """The facts that hold now as lines of text, with private ones marked."""
    return [r["text"] + (" (private)" if r["private"] else "") for r in current(db)]


def as_text(db, most: int = 3000, *, private_too: bool = True) -> str:
    """The newest, as many as there is room for. Nothing private when it is for Claude."""
    kept, size = [], 0
    for r in reversed(current(db)):
        if r["private"] and not private_too:
            continue
        size += len(r["text"]) + 3
        if size > most:
            break
        kept.append(r["text"])
    return "What the owner has told you before:\n" + "\n".join(f"- {x}" for x in reversed(kept)) if kept else ""


def at(db, day: date) -> list[dict]:
    """What held at the end of that day."""
    end = datetime.combine(day + timedelta(1), datetime.min.time()).astimezone(timezone.utc).isoformat(timespec="milliseconds")
    return [r for r in _rows(db, everything=True) if r["since"] < end and (r["until"] is None or r["until"] >= end)]


def about(db, what: str, *, old: bool = False) -> list[dict]:
    """The facts with all of these words in them, or else the ones with the most."""
    _from_note(db)
    wanted, rows = words(what), _rows(db, everything=old)
    scored = [(len(wanted & words(r["text"])), r) for r in rows]
    best = max((n for n, _ in scored), default=0)
    return [r for n, r in scored if n == best] if wanted and best and best * 2 > len(wanted) else []


def used_in(db, answer: str) -> list[dict]:
    """The facts an answer seems to rest on, for "why do you think that?"."""
    told = words(answer)
    return [r for r in _rows(db) if len(words(r["text"])) > 1 and len(words(r["text"]) & told) * 5 >= len(words(r["text"])) * 3]


# --- changing it ---

def _replaces(old: str, new: str) -> bool:
    """Whether the new sentence says something else about the very same thing."""
    a, b = _same(old), _same(new)
    if a == b:
        return False
    if bool(NOT.search(old)) != bool(NOT.search(new)):
        return words(NOT.sub(" ", old)) == words(NOT.sub(" ", new))
    clean = lambda t: re.sub(r"\b(?:now|actually|currently|from now on)\b\s*", "", t, flags=re.I).strip(" .!")
    x, y = (SPLIT.match(re.sub(r"\b(?:I am|I'm)\b", "I is", re.sub(r"\bI (live|work|start|weigh|use|earn)\b", r"I \1s", clean(t)))) for t in (old, new))
    if not x or not y or _same(x["about"]) != _same(y["about"]) or x["verb"].casefold() != y["verb"].casefold():
        return False
    kinds = [{k for k, p in VALUES.items() if re.search(p, m["value"], re.I)} for m in (x, y)]
    rest = [words(re.sub("|".join(VALUES.values()), " ", m["value"], flags=re.I)) for m in (x, y)]
    return bool(ONE.search(x["about"])) or x["verb"].casefold() in ("lives", "weighs", "costs", "earns") or bool(kinds[0] & kinds[1]) and rest[0] == rest[1]


def add(db, facts: list[str], *, source: str = "", secretly: bool = False, instead_of: list[int | None] = ()) -> list[str]:
    """Keeps the new ones and gives them back. What they replace ends today but stays as history."""
    known, new = {_same(r["text"]): r for r in current(db)}, []
    for n, fact in enumerate(facts):
        fact = " ".join(str(fact).split()).lstrip("-# ")[:LONGEST]
        if len(fact) <= 7 or private.secret(fact) or _same(fact) in known:
            continue
        kind = next((k for k, p in KINDS if re.search(p, fact, re.I)), "fact")
        old = [r for r in known.values() if _replaces(r["text"], fact) or n < len(instead_of) and r["id"] == instead_of[n]]
        moment = now()
        number = db.execute("INSERT INTO facts(text, kind, source, private, since) VALUES(?,?,?,?,?)", (fact, kind, source, int(secretly), moment)).lastrowid
        for r in old:
            end(db, r["id"], number)
            known.pop(_same(r["text"]), None)
        known[_same(fact)] = dict(db.execute("SELECT * FROM facts WHERE id=?", (number,)).fetchone())
        new.append(fact)
    if new:
        _to_note(db)
    return new


def end(db, number: int, replaced_by: int | None = None) -> None:
    """It no longer holds."""
    db.execute("UPDATE facts SET until=?, replaced_by=? WHERE id=? AND until IS NULL", (now(), replaced_by, number))


def wrong(db, number: int) -> None:
    """Ends a fact that wasn't right and writes the note again. The fact stays as history."""
    _from_note(db)  # first what the owner changed there by hand
    end(db, number)
    _to_note(db)


# --- the note in the vault ---

def refresh(db) -> None:
    """Writes the note again from the stored facts, without reading changes made in the note first."""
    _to_note(db)


LINE = re.compile(r"^- (.+?)(?: \((\d{4}-\d\d-\d\d)\))?\s*$")


def _from_note(db) -> None:
    """The owner's own changes in the note count. A note that can't be read changes nothing."""
    try:
        text = file().read_text(encoding="utf-8-sig")
    except (OSError, KeyError, ValueError):
        return
    seen = [(m[1], m[2]) for m in map(LINE.match, text.splitlines()) if m]
    shown = {int(k): v for k, v in json.loads(catalog.get(db, "memory.shown", "{}")).items()}
    there = {_same(t) for t, _ in seen}
    if there == set(shown.values()):
        return
    rows = {_same(r["text"]): r for r in _rows(db)}
    gone = [n for n, same in shown.items() if same not in there and same in rows]
    fresh = [(t, day) for t, day in seen if _same(t) not in rows and not private.secret(t) and len(t) > 3]
    added = []
    for t, day in fresh:
        kind = next((k for k, p in KINDS if re.search(p, t, re.I)), "fact")
        added.append(db.execute("INSERT INTO facts(text, kind, source, since) VALUES(?,?,?,?)", (t[:LONGEST], kind, "note", f"{day}T00:00:00.000+00:00" if day and not gone else now())).lastrowid)
    for n in gone:
        end(db, n, added[0] if len(gone) == len(added) == 1 else None)
    _mark(db, [r for r in _rows(db) if _same(r["text"]) in there])


def _mark(db, rows):
    catalog.put(db, "memory.shown", json.dumps({str(r["id"]): _same(r["text"]) for r in rows}))


def _to_note(db) -> None:
    """The newest of what the owner said outright first, then what was learned. Nothing private, because Claude can read the vault."""
    open_ = [r for r in _rows(db) if not r["private"]]
    best = sorted(open_, key=lambda r: (not r["source"].startswith("told"), r["kind"] == "fact", [-ord(c) for c in r["since"]]))[:SHOWN]
    best = sorted(best, key=lambda r: (r["since"], r["id"]))
    note, day = file(), f"{date.today():%Y-%m-%d}"
    text = note.read_text(encoding="utf-8-sig") if note.is_file() else (
        f"---\ntype: note\nstatus: active\ncreated: {day}\nupdated: {day}\nsource: written by the app Corvigilium from what the owner says to Corvus\n---\n"
        "# What Corvus Remembers\n\nAll models in the app read this. Change or delete any line, one fact a line.\n\n")
    rows = re.sub(r"^updated: .*$", f"updated: {day}", text, count=1, flags=re.M).splitlines()
    first = next((n for n, x in enumerate(rows) if LINE.match(x)), None)
    if first is None:
        while rows and not rows[-1].strip():
            rows.pop()
        rows, first = [*rows, ""], len(rows) + 1
    kept = [x for x in rows[first:] if not LINE.match(x)]
    rows = [*rows[:first], *(f"- {r['text']} ({r['since'][:10]})" for r in best), *kept]
    note.parent.mkdir(parents=True, exist_ok=True)
    fresh = note.with_suffix(".new")
    fresh.write_text("\n".join(rows).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    fresh.replace(note)
    _mark(db, best)


# --- forgetting for good ---

def traces(db, what: str, facts: list[dict] = ()) -> list[int]:
    """The messages in the talk that say it: the ones a fact came from, and all that hold its words."""
    found = {int(f["source"].rpartition(":")[2]) for f in facts if re.fullmatch(r"\w+:\d+", f["source"])}
    for wanted in [words(what), *(words(f["text"]) for f in facts)]:
        if wanted:
            found |= {r["id"] for r in said.search(db, " ".join(wanted), 200, all_words=True)}
    return sorted(found)


def forget(db, what: str, facts: list[dict], since: int | None = None) -> dict:
    """Removes the facts with their history, and every message that says it. `since` is the message that asked for it."""
    wanted = [w for w in [words(what), *(words(f["text"]) for f in facts)] if w]
    messages = set(traces(db, what, facts))
    if since:
        messages |= {r["id"] for r in db.execute("SELECT id, text FROM said WHERE id>=?", (since,)) if any(w <= words(r["text"]) for w in wanted)}
    numbers = {f["id"] for f in facts}
    while True:  # the older facts that these replaced
        more = {r["id"] for r in db.execute("SELECT id, replaced_by FROM facts") if r["replaced_by"] in numbers} - numbers
        if not more:
            break
        numbers |= more
    ways = [r["id"] for r in db.execute("SELECT id, name, request FROM skills") if any(w <= words(f"{r['name']} {r['request']}") for w in wanted)]
    deeds = [r["id"] for r in db.execute("SELECT id, what, why FROM deeds") if any(w <= words(f"{r['what']} {r['why']}") for w in wanted)]
    db.execute("BEGIN IMMEDIATE")
    try:
        db.executemany("UPDATE facts SET replaced_by=NULL WHERE replaced_by=?", [(n,) for n in numbers])
        for table, ids in (("facts", numbers), ("said", messages), ("skills", ways), ("deeds", deeds)):
            db.executemany(f"DELETE FROM {table} WHERE id=?", [(n,) for n in ids])
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    if numbers:
        _to_note(db)
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # or the old pages stay in the file beside the database
    return {"facts": len(numbers), "messages": len(messages), "ids": sorted(messages), "ways": len(ways)}


# --- who adds to it ---

def grows(db: sqlite3.Connection, model: str | None = None) -> bool:
    """On from the start, for every model, until the owner turns it off."""
    if catalog.get(db, "memory.grows") == "off":
        return False
    return model is None or model not in quiet(db)


def quiet(db) -> list[str]:
    """The models that only read it."""
    return json.loads(catalog.get(db, "memory.quiet", "[]"))


def set_model(db, model: str, on: bool) -> None:
    """Sets whether a model may add to the memory; with `on` False it only reads it."""
    catalog.put(db, "memory.quiet", json.dumps(sorted(set(quiet(db)) - {model} | (set() if on else {model}))))


def waiting(db) -> tuple[int, list[dict]]:
    """What the owner said to local models that may add, since the last time: (the newest row, the messages)."""
    seen = int(catalog.get(db, "memory.seen", "0"))
    rows = [r for r in said.last(db, 60) if r["id"] > seen]
    told = [a for a, b in zip(rows, rows[1:]) if a["who"] == "you" and b["who"] == "corvus" and (b["model"] or "").startswith("ollama:")
            and grows(db, b["model"]) and len(a["text"].split()) > 3]
    return (rows[-1]["id"] if rows else seen), told


def learn(db, session) -> list[str]:
    """`session` makes a session for the local model that is loaded, from its instructions."""
    newest, told = waiting(db)
    if not grows(db) or not told:
        catalog.put(db, "memory.seen", str(newest))
        return []
    told, known = told[-12:], current(db)[-40:]
    s = session(LEARN)
    s.start()
    listed = "\n".join(f"{n}. {r['text']}" for n, r in enumerate(known, 1)) or "nothing"
    raw = "".join(s.send(f"Already known:\n{listed}\n\nThe owner said:\n" + "\n".join(f"- {t['text'][:500]}" for t in told), FACTS, max_tokens=300, timeout=40))
    catalog.put(db, "memory.seen", str(newest))
    try:
        facts = [f if isinstance(f, dict) else {"text": f} for f in json.loads(raw)["facts"]][:4]
    except (ValueError, KeyError, TypeError):
        return []
    new = []
    for f in facts:
        text = f.get("text")
        if not isinstance(text, str) or not text.startswith("The owner"):
            continue
        near = max(told, key=lambda t: len(words(t["text"]) & words(text)))
        if not words(near["text"]) & words(text):  # nothing the owner said is about this, so it is made up
            continue
        n = f.get("replaces") or 0
        old = known[n - 1] if isinstance(n, int) and 0 < n <= len(known) and words(known[n - 1]["text"]) & words(text) else None
        new += add(db, [text], source=f"heard:{near['id']}", secretly=bool(near["private"]), instead_of=[old["id"]] if old else [])
    return new
