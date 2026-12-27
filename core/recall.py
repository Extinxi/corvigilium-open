"""One search over everything Corvus may look in: facts, the talk word for word, notes, and documents in chosen folders.

Words and meaning are searched side by side and joined by place in each list. The original words come first: a fact that a
small model picked out is only shown beside them. Every hit says where it is from and when, so an answer can too.
"""
import re
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import documents, index, memory, private, registry, said

DEPTH = 20
NEAR, WHOLE = 0.705, 1300   # see near(), and letters of a passage that a model gets
try:
    from . import meaning
except ImportError:  # numpy or the module isn't there, so only words are searched
    meaning = None


def _utc(day: date) -> str:
    return datetime.combine(day, datetime.min.time()).astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _day(at: str) -> str:
    return f"{datetime.fromisoformat(at).astimezone():%Y-%m-%d}"


# Corvus's own answers are no source: a wrong one came back as a fact the next time. Only for what was said before.
TALK = re.compile(r"\b(?:(?:you|corvus) (?:said|say|told|tell|answer\w*|suggest\w*|recommend\w*|wrote|meant|mention\w*|explain\w*|think|thought)|(?:did|have|had) (?:you|corvus|we)|we (?:talk\w*|discuss\w*|agree\w*|decid\w*|said|spoke|chat\w*|plan\w*)|our (?:talk|chat|conversation)s?"
                  r"|your (?:answers?|ideas?|suggestions?|advice|tips?)|last time|earlier|before|yesterday)\b", re.I)


def find(db, question: str, limit: int = 8, *, first: date | None = None, last: date | None = None, for_claude: bool = False, before: int | None = None) -> list[dict]:
    """[{kind, ref, title, part, at}], the best first. `before`: the message that asks, which must not find itself."""
    since, until = _utc(first) if first else "", _utc(last + timedelta(1)) if last else ""
    keep = {}
    answers = bool(first or last or TALK.search(question))

    def put(kind, ref, title, part, at=""):
        keep.setdefault((kind, ref), {"kind": kind, "ref": ref, "title": title, "part": " ".join(str(part).split())[:500], "at": at})
        return kind, ref

    content = " ".join(w for w in re.findall(r"\w+", question) if w.casefold() not in index.SMALL) or question
    lists, words = [], 99
    talk = [r for r in said.search(db, content, DEPTH * 2, since=since, until=until, private_too=not for_claude) if not before or r["id"] < before]
    lists.append([put("talk", str(r["id"]), "The owner said" if r["who"] == "you" else "Corvus answered", r["text"], _day(r["at"])) for r in talk if r["who"] == "you" or answers and len(r["text"].split()) > 3][:DEPTH])
    facts = memory.about(db, content, old=bool(first or last)) if not (first or last) else [r for r in memory._rows(db, everything=True)
        if memory.words(content) & memory.words(r["text"]) and (not until or r["since"] < until) and (not since or not r["until"] or r["until"] >= since)]
    lists.append([put("fact", str(r["id"]), "Remembered" if not r["until"] else f"No longer true since {_day(r['until'])}", r["text"], _day(r["since"])) for r in facts[:DEPTH] if not (for_claude and r["private"])])
    if not (first or last):  # notes and files have no day on which something in them was said
        folders = registry.vault_dirs(registry.load())
        lists.append([put("note", f"{h['vault']}/{h['path']}", h["title"], h["part"]) for h in index.for_question(db, question, DEPTH)
                      if h["vault"] in folders and not (for_claude and private.closed(db, folders[h["vault"]] / h["path"]))])
        lists.append([put("file", h["path"], h["title"], h["part"], f"{datetime.fromtimestamp(h['mtime'] / 1e9):%Y-%m-%d}") for h in documents.search(db, question, DEPTH)
                      if not (for_claude and private.closed(db, Path(h["path"])))])
        words = len(lists)  # meaning counts double: alone it put the right note first in 21 of 30 real questions, words in 11
        near = _by_meaning(db, question, put, folders, for_claude, before)
        lists += [[key for key, _, _ in near]] if near else []
        for key, piece, score in near:
            keep[key] |= {"near": score, "full": " ".join(piece.split())[:WHOLE]}
    scores = {}
    for n, hits in enumerate(lists):
        for place, key in enumerate(dict.fromkeys(hits), 1):
            scores[key] = scores.get(key, 0) + (2 if n >= words else 1) / (60 + place)
    return [keep[k] for k in sorted(scores, key=scores.get, reverse=True)[:limit]]


def read_on(db, seconds: float, **how) -> bool:
    """Reads new and changed texts for the search by meaning, for at most this long: our talk first, then the owner's own notes and
    files, and a library vault last. True when there is more to read. `how` goes on to the model, such as gpu=True."""
    if not meaning:
        return False
    end = time.monotonic() + seconds
    with closing(meaning._open()) as own:
        own.execute("CREATE TABLE IF NOT EXISTS read (kind TEXT NOT NULL, ref TEXT NOT NULL, mark TEXT NOT NULL, PRIMARY KEY (kind, ref))")
        had = {(k, r): m for k, r, m in own.execute("SELECT kind, ref, mark FROM read")}
        size = {r[0]: r[1] for r in db.execute("SELECT vault, count(*) FROM note_files GROUP BY vault")}
        want = {("talk", str(r["id"])): "1" for r in db.execute("SELECT id, text FROM said ORDER BY id DESC") if len(r["text"].split()) > 3}
        want |= {("note", f"{r['vault']}/{r['path']}"): f"{r['mtime']} {r['size']}" for r in sorted(db.execute("SELECT * FROM note_files WHERE path NOT LIKE '%Templates%'").fetchall(), key=lambda r: size[r["vault"]])}
        want |= {("file", r["path"]): f"{r['mtime']} {r['size']}" for r in db.execute("SELECT * FROM doc_files")}
        for kind, ref in had.keys() - want.keys():
            meaning.forget(kind, ref)
            own.execute("DELETE FROM read WHERE kind=? AND ref=?", (kind, ref))
        for (kind, ref), mark in want.items():
            if had.get((kind, ref)) == mark:
                continue
            if time.monotonic() > end:
                return True
            if not meaning.update(kind, ref, _whole(db, kind, ref), **how):
                return False  # Ollama or the model isn't there. Words are searched meanwhile
            own.execute("INSERT OR REPLACE INTO read VALUES(?,?,?)", (kind, ref, mark))
    return False


def _whole(db, kind, ref):
    if kind == "talk":
        row = db.execute("SELECT text AS body FROM said WHERE id=?", (ref,)).fetchone()
    elif kind == "file":
        return documents.text(db, ref)
    else:
        vault, _, path = ref.partition("/")
        row = db.execute("SELECT body FROM notes JOIN note_files ON note_files.id=notes.rowid WHERE note_files.vault=? AND note_files.path=?", (vault, path)).fetchone()
    return row["body"] if row else ""


def gone(kind: str, refs) -> None:
    """Forgotten things leave this search at once."""
    if meaning and (meaning.paths.data_dir() / "meaning.db").is_file():
        for ref in refs:
            meaning.forget(kind, str(ref))


def _by_meaning(db, question, put, folders, for_claude, before):
    if not meaning:
        return []
    out = []
    for kind, ref, part, score in meaning.search(question, DEPTH):
        if kind == "note":
            vault, _, path = ref.partition("/")
            if vault in folders and not (for_claude and private.closed(db, folders[vault] / path)):
                out.append((put(kind, ref, path.rsplit("/", 1)[-1][:-3], part), part, score))
        elif kind == "file" and not (for_claude and private.closed(db, Path(ref))):
            out.append((put(kind, ref, Path(ref).name, part), part, score))
        elif kind == "talk":
            r = db.execute("SELECT * FROM said WHERE id=?", (ref,)).fetchone()
            if r and (r["who"] == "you" or TALK.search(question)) and not (for_claude and r["private"]) and (not before or r["id"] < before):
                out.append((put(kind, ref, "The owner said" if r["who"] == "you" else "Corvus answered", r["text"], _day(r["at"])), r["text"], score))
    return out


def near(hits: list[dict]) -> bool:
    """Whether a note or file is about the question itself. Measured: the right notes for 30 real questions in two
    languages lay at 0.71 to 0.86, ten questions that no note answers at 0.62 to 0.70, and general questions at 0.56 to 0.73."""
    return any(h.get("near", 0) >= NEAR for h in hits if h["kind"] in ("note", "file"))


def as_text(hits: list[dict]) -> str:
    """For a model: each with the name to read it by."""
    name = lambda h: f"talk:{h['ref']}" if h["kind"] == "talk" else "fact" if h["kind"] == "fact" else h["ref"]
    return "\n".join(f"- {name(h)}{' (' + h['at'] + ')' if h['at'] else ''} {h['title'] + ': ' if h['kind'] in ('talk', 'fact') else ''}{h.get('full') or h['part']}" for h in hits)


def around(db, number: int, for_claude: bool = False) -> str:
    """The messages just before and after one, word for word."""
    rows = db.execute("SELECT * FROM (SELECT * FROM said WHERE id<=? ORDER BY id DESC LIMIT 6) UNION SELECT * FROM (SELECT * FROM said WHERE id>? ORDER BY id LIMIT 5) ORDER BY id", (number, number)).fetchall()
    return "\n".join(f"{_day(r['at'])} {'The owner' if r['who'] == 'you' else 'Corvus'}: {r['text'][:1500]}" for r in rows if not (for_claude and r["private"]))
