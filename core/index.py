"""Search over all vaults. Reads notes, never changes them."""
import os
import re
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

WIKI = re.compile(r"\[\[([^\[\]\n]+?)\]\]")
OBSIDIAN = re.compile(r"obsidian://open\?[^\s)>\"\]]+")
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)


def files(root: Path) -> dict[str, tuple[Path, int, int]]:
    """Every .md file under a vault: path inside it -> (file, changed, size)."""
    found, todo = {}, [(root, "")]
    while todo:
        folder, inside = todo.pop()
        with os.scandir(folder) as entries:
            for e in entries:
                if e.name.startswith(".") or e.is_symlink() or e.is_junction():
                    continue
                if e.is_dir():
                    todo.append((Path(e.path), f"{inside}{e.name}/"))
                elif e.name.lower().endswith(".md"):
                    s = e.stat()
                    found[inside + e.name] = (Path(e.path), s.st_mtime_ns, s.st_size)
    return found


def sync(db: sqlite3.Connection, vaults: dict[str, Path]) -> list[tuple[str, str, str]]:
    """Brings the search up to date. Returns (vault, path, new | changed | gone)."""
    changes = []
    for vault, root in vaults.items():
        try:
            now = files(root)
        except OSError:
            continue  # the vault can't be read right now, so keep what we have
        had = {r["path"]: r for r in db.execute("SELECT * FROM note_files WHERE vault=?", (vault,))}
        changes += [(vault, p, "gone", None) for p in had if p not in now]
        for p, (path, mtime, size) in now.items():
            old = had.get(p)
            if old and (old["mtime"], old["size"]) == (mtime, size):
                continue
            try:
                text = path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue  # locked while being saved; the next round takes it
            changes.append((vault, p, "changed" if old else "new", (text, mtime, size)))
    if changes:
        db.execute("BEGIN IMMEDIATE")
        try:
            for vault, path, kind, content in changes:
                _store(db, vault, path, content)
            if any(kind != "changed" for _, _, kind, _ in changes):
                _resolve(db, None)  # a new or removed note can change where old links lead
            else:
                _resolve(db, {(v, p) for v, p, _, _ in changes})
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
    return [(v, p, k) for v, p, k, _ in changes]


def _store(db, vault, path, content):
    row = db.execute("SELECT id FROM note_files WHERE vault=? AND path=?", (vault, path)).fetchone()
    if row:
        db.execute("DELETE FROM notes WHERE rowid=?", (row["id"],))
        db.execute("DELETE FROM note_files WHERE id=?", (row["id"],))
    db.execute("DELETE FROM raw_links WHERE vault=? AND path=?", (vault, path))
    if content is None:
        return
    text, mtime, size = content
    rowid = db.execute("INSERT INTO note_files(vault,path,mtime,size) VALUES(?,?,?,?)",
                       (vault, path, mtime, size)).lastrowid
    title = path.rsplit("/", 1)[-1][:-3]
    db.execute("INSERT INTO notes(rowid,vault,path,title,body) VALUES(?,?,?,?,?)",
               (rowid, vault, path, title, text))
    db.executemany("INSERT INTO raw_links VALUES(?,?,?,?)",
                   [(vault, path, v, t) for v, t in links_in(text)])


def links_in(text: str) -> set[tuple[str, str]]:
    """Links as (vault or '', target)."""
    text = CODE.sub(" ", text)
    found = set()
    for m in WIKI.finditer(text):
        target = re.split(r"[|#^]", m[1].replace("\\|", "|"))[0].strip()
        if target:
            found.add(("", target))
    for m in OBSIDIAN.finditer(text):
        q = parse_qs(urlsplit(m[0]).query)
        if q.get("file"):
            target = unquote(q["file"][0]).split("#")[0].strip()
            if target:
                found.add((q.get("vault", [""])[0], target))
    return found


def _resolve(db, only):
    by_path, by_name = {}, {}
    for r in db.execute("SELECT vault, path FROM note_files ORDER BY length(path) DESC, path DESC"):
        key = r["path"][:-3].lower()
        by_path[r["vault"], key] = r["path"]
        by_name[r["vault"], key.rsplit("/", 1)[-1]] = r["path"]  # the shortest path wins
    vaults = list(dict.fromkeys(v for v, _ in by_path))

    def find(vault, target):
        key = target.lower().removesuffix(".md").strip("/")
        if (vault, key) in by_path:
            return by_path[vault, key]
        hit = by_name.get((vault, key.rsplit("/", 1)[-1]))
        if hit and ("/" not in key or hit[:-3].lower().endswith("/" + key)):
            return hit
        return None

    if only is None:
        db.execute("DELETE FROM links")
        rows = db.execute("SELECT * FROM raw_links").fetchall()
    else:
        rows = []
        for vault, path in only:
            db.execute("DELETE FROM links WHERE vault=? AND path=?", (vault, path))
            rows += db.execute("SELECT * FROM raw_links WHERE vault=? AND path=?", (vault, path)).fetchall()
    for r in rows:
        own = r["want_vault"] or r["vault"]
        for vault in [own] if r["want_vault"] else [own, *(v for v in vaults if v != own)]:
            hit = find(vault, r["target"])
            if hit:
                if (vault, hit) != (r["vault"], r["path"]):
                    db.execute("INSERT OR IGNORE INTO links VALUES(?,?,?,?)", (r["vault"], r["path"], vault, hit))
                break


def search(db: sqlite3.Connection, words: str, limit: int = 20, vault: str | None = None) -> list[dict]:
    """All words first. If no note has them all, notes with some of them."""
    parts = [f'"{w}"' for w in re.findall(r"\w+", words)]
    if not parts:
        return []
    parts[-1] += "*"
    sql = ("SELECT vault, path, title, snippet(notes,3,'','',' … ',16) AS part FROM notes"
           " WHERE notes MATCH ?" + (" AND vault = ?" if vault else "") +
           " ORDER BY bm25(notes,0,0,8,1) LIMIT ?")
    for joined in dict.fromkeys((" AND ".join(parts), " OR ".join(parts))):
        rows = db.execute(sql, (joined, *([vault] if vault else []), limit)).fetchall()
        if rows:
            return [dict(r) for r in rows]
    return []


# Words that say nothing about the subject, in English and Norwegian.
SMALL = set("""a an and any are as at be been but by can could did do does for from had has have hello hey hi how i if in is it its
me my mine many much no not of on or our please should so tell than that the their them there these they this to up us was we were what when
where which who whom whose why will with would yes you your about
alle at av bare da de deg den denne der det dette din dine ditt du eller en er et ett for fra ha har hei her hva hvem hvilke hvilken
hvor hvordan hvorfor i ikke ja jeg kan litt meg mange med men min mine mitt mye må nei når og om oss på seg si sin skal som så til
var ved vi vil være heter""".split())


def for_question(db: sqlite3.Connection, question: str, limit: int = 4, vaults: list[str] | None = None) -> list[dict]:
    """Notes that may answer a whole question, each with the part around the words.

    A vault with more than half of all notes is a library. It comes last, unless the question names it.
    """
    words = [w for w in re.findall(r"\w+", question.casefold()) if w not in SMALL and len(w) > 1]
    if not words:
        return []
    # The start of a word is enough: "project" finds "projects".
    wanted = " OR ".join(f'"{w}"*' if len(w) > 3 else f'"{w}"' for w in dict.fromkeys(words))
    counts = db.execute("SELECT vault, count(*) AS n FROM note_files GROUP BY vault").fetchall()
    total = sum(c["n"] for c in counts)
    library = next((c["vault"] for c in counts if c["n"] * 2 > total and len(counts) > 1
                    and c["vault"].casefold() not in question.casefold()), "")
    inside = f" AND vault IN ({','.join('?' * len(vaults))})" if vaults else ""
    rows = db.execute("SELECT vault, path, title, body, snippet(notes,3,'','',' … ',48) AS part FROM notes"
                      f" WHERE notes MATCH ? AND path NOT LIKE '%Templates%'{inside}"
                      " ORDER BY vault = ?, bm25(notes,0,0,10,1) LIMIT ?", (wanted, *(vaults or []), library, limit)).fetchall()
    return [{**{k: r[k] for k in ("vault", "path", "title", "part")}, "start": beginning(r["body"])} for r in rows]


def beginning(text: str, length: int = 350) -> str:
    """The first real words of a note, without its settings, headings and link lines."""
    text = re.sub(r"\A---\r?\n.*?\n---[^\n]*\n?", "", text, flags=re.S)
    lines = [x.strip() for x in text.splitlines()]
    kept = [x for x in lines if x and not x.startswith(("#", "```", "![[", "|", "<!--")) and re.sub(r"\[\[.*?\]\]|\[.*?\]\(.*?\)|[\W\d_]|Up|Hub|Links|Related", "", x)]
    return " ".join(kept)[:length]


def linked(db: sqlite3.Connection, vault: str, path: str) -> list[tuple[str, str]]:
    """Notes this one links to, and notes that link here."""
    rows = db.execute("SELECT to_vault, to_path FROM links WHERE vault=? AND path=?"
                      " UNION SELECT vault, path FROM links WHERE to_vault=? AND to_path=?",
                      (vault, path, vault, path))
    return [tuple(r) for r in rows]
