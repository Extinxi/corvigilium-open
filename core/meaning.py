"""Search by meaning: texts cut into pieces, a vector for each from Ollama, and the nearest ones to a question.

The vectors have their own file, meaning.db, because it can always be made again from the texts.
Ollama works on the processor here, so the graphics card is left to the other models.
Only a large first reading may ask for the card, with `update(..., gpu=True)`.
"""
import hashlib
import http.client
import json
import re
import sqlite3
from contextlib import closing

import numpy as np

from models import ollama

from . import paths

MODEL = "embeddinggemma-2"
SIZE = 1200  # characters in one piece
BATCH = 16
# What each model was trained to see before a question and before a text.
PREFIXES = {
    "embeddinggemma-2": ("task: search result | query: ", "title: {title} | text: "),
    "qwen3-embedding": ("Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:", "{title}\n"),
}
# Everything that means "no vectors this time": not running, model missing, too slow, a broken answer.
NO_ANSWER = (ollama.NotRunning, OSError, ValueError, KeyError, http.client.HTTPException)


def cut(text: str, size: int = SIZE) -> list[str]:
    """Pieces of at most `size` characters, split at headings and empty lines where possible. A piece from further down keeps its heading."""
    pieces, now, heading = [], "", ""
    for block in re.split(r"\n\s*\n|\n(?=#{1,6} )", text.replace("\r\n", "\n")):
        block = block.strip()
        if not block:
            continue
        titled = re.match(r"#{1,6} [^\n]*", block)
        if titled and len(now) > size // 2:
            pieces.append(now)
            now = ""
        for part in _fit(block, size):
            if now and len(now) + len(part) + 2 > size:
                pieces.append(now)
                now = heading if heading and not titled and len(heading) + len(part) + 2 <= size else ""
            now = f"{now}\n\n{part}" if now else part
        if titled:
            heading = titled[0]
    return [*pieces, now] if now else pieces


def _fit(block: str, size: int, at: tuple = ("\n", ". ", " ")) -> list[str]:
    if len(block) <= size:
        return [block]
    if not at:
        return [block[i:i + size] for i in range(0, len(block), size)]
    done, now = [], ""
    for part in re.split(f"(?<={re.escape(at[0])})", block):
        for small in _fit(part, size, at[1:]):
            if now and len(now) + len(small) > size:
                done.append(now.strip())
                now = ""
            now += small
    return [p for p in (*done, now.strip()) if p]


def _vectors(texts: list[str], model: str, timeout: float, gpu: bool = False) -> np.ndarray:
    """One vector of length 1 for each text, from Ollama. On the processor unless `gpu`, where Ollama itself chooses."""
    answer = ollama.ask("/api/embed", {"model": model, "input": texts, "keep_alive": "1m",
                                       "options": {"num_ctx": 2048, **({} if gpu else {"num_gpu": 0})}}, timeout=timeout)
    found = np.asarray(answer["embeddings"], dtype=np.float32)
    if found.ndim != 2 or len(found) != len(texts):
        raise ValueError("Ollama gave the wrong number of vectors")
    return found / np.maximum(np.linalg.norm(found, axis=1, keepdims=True), 1e-12)


def _open() -> sqlite3.Connection:
    """A connection for one call, so any thread may call."""
    db = sqlite3.connect(paths.data_dir() / "meaning.db", timeout=10, isolation_level=None)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA secure_delete=ON")  # forgotten text must not stay in the file
    db.execute("CREATE TABLE IF NOT EXISTS sources (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,"
               " ref TEXT NOT NULL, model TEXT NOT NULL, sum TEXT NOT NULL, UNIQUE (kind, ref))")
    db.execute("CREATE TABLE IF NOT EXISTS pieces (id INTEGER PRIMARY KEY, source INTEGER NOT NULL"
               " REFERENCES sources(id) ON DELETE CASCADE, text TEXT NOT NULL, vector BLOB NOT NULL)")
    db.execute("CREATE INDEX IF NOT EXISTS pieces_source ON pieces(source)")
    return db


def update(kind: str, ref: str, text: str, title: str = "", *, model: str = MODEL, gpu: bool = False) -> bool:
    """Reads a text if it is new or changed. False: it couldn't be read now, so nothing is stored and the next call tries again.

    `title` is read together with each piece. Without one, the last part of `ref` is used.
    """
    title = title or ref.replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".md")
    pieces = cut(text)
    if not pieces:
        forget(kind, ref)
        return True
    checksum = hashlib.sha256(json.dumps([SIZE, title, text]).encode()).hexdigest()
    with closing(_open()) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sources WHERE kind=? AND ref=? AND model=? AND sum=?", (kind, ref, model, checksum)).fetchone():
            db.execute("COMMIT")
            return True
        # The old pieces go first: what was taken out of a text must not be found again. The empty row holds the place,
        # and if `forget` removes it while the model is reading, what was read is thrown away.
        db.execute("DELETE FROM sources WHERE kind=? AND ref=?", (kind, ref))
        number = db.execute("INSERT INTO sources(kind, ref, model, sum) VALUES(?,?,?,'')", (kind, ref, model)).lastrowid
        db.execute("COMMIT")
        before = PREFIXES.get(model.split(":")[0], ("", "{title}\n"))[1].replace("{title}", title)
        try:
            vectors = np.concatenate([_vectors([before + p for p in pieces[i:i + BATCH]], model, 300, gpu)
                                      for i in range(0, len(pieces), BATCH)])
        except NO_ANSWER:
            return False
        db.execute("BEGIN IMMEDIATE")
        if db.execute("UPDATE sources SET sum=? WHERE id=? AND sum=''", (checksum, number)).rowcount:
            db.executemany("INSERT INTO pieces(source, text, vector) VALUES(?,?,?)",
                           [(number, p, v.tobytes()) for p, v in zip(pieces, vectors)])
        db.execute("COMMIT")
    return True


def forget(kind: str, ref: str) -> None:
    """Removes a source's pieces and vectors. Needs no model."""
    with closing(_open()) as db:
        db.execute("DELETE FROM sources WHERE kind=? AND ref=?", (kind, ref))
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def search(words: str, k: int = 5, kinds: list[str] | None = None, *, model: str = MODEL) -> list[tuple[str, str, str, float]]:
    """The k sources nearest in meaning, each with its nearest piece: [(kind, ref, piece, score)]. Empty when the model can't answer."""
    if not words.strip() or k < 1:
        return []
    try:
        with closing(_open()) as db:
            only = f" AND s.kind IN ({','.join('?' * len(kinds))})" if kinds is not None else ""
            rows = db.execute("SELECT p.id, p.source, p.vector FROM pieces p JOIN sources s ON s.id = p.source"
                              f" WHERE s.model = ?{only}", (model, *(kinds or []))).fetchall()
            if not rows:
                return []
            asked = _vectors([PREFIXES.get(model.split(":")[0], ("", ""))[0] + words], model, 60)[0]
            stored = np.frombuffer(b"".join(r[2] for r in rows), dtype=np.float32).reshape(len(rows), -1)
            scores = stored @ asked
            found, seen = [], set()
            for i in np.argsort(-scores, kind="stable"):
                piece, source = rows[i][0], rows[i][1]
                if source in seen:
                    continue
                seen.add(source)
                hit = db.execute("SELECT s.kind, s.ref, p.text FROM pieces p JOIN sources s ON s.id = p.source WHERE p.id=?",
                                 (piece,)).fetchone()
                if hit:  # it may have been forgotten meanwhile
                    found.append((*hit, float(scores[i])))
                if len(found) == k:
                    break
            return found
    except (*NO_ANSWER, sqlite3.Error):
        return []


def join(word_hits: list, meaning_hits: list, k: int | None = None, c: int = 60) -> list[tuple[str, str, str, float]]:
    """Merges two ranked lists of (kind, ref, piece, score) by reciprocal rank fusion: 1 / (c + place) from each list.

    A source in both lists keeps the piece from the meaning list. The new score only says the order.
    """
    scores, pieces = {}, {}
    for hits in (meaning_hits, word_hits):
        place = 0
        seen = set()
        for kind, ref, piece, _ in hits:
            if (kind, ref) in seen:
                continue
            seen.add((kind, ref))
            place += 1
            scores[kind, ref] = scores.get((kind, ref), 0.0) + 1 / (c + place)
            pieces.setdefault((kind, ref), piece)
    best = sorted(scores, key=scores.get, reverse=True)[:k]
    return [(kind, ref, pieces[kind, ref], scores[kind, ref]) for kind, ref in best]
