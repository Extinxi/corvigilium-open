"""What Corvus makes that can be looked at beside the talk: Word, PowerPoint and Excel files, and small pages (apps, charts, diagrams).

Every version is kept, so an older one can come back. Documents are made in the closed box (core/office_script.py), opened in LibreOffice to
check them, and only then saved. A page is shown in a frame without access to the app, to files or to the internet. That has no switch: a frame
in this window can't be given the internet safely, so a page that needs it is saved and opened in the browser.
"""
import json
import os
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import files, paths
from .db import now

KINDS = {"word": ".docx", "powerpoint": ".pptx", "excel": ".xlsx", "page": ".html"}
OFFICE = Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "LibreOffice/program/soffice.exe"
WRONG = re.compile(r"#(?:DIV/0!|NAME\?|REF!|VALUE!|N/A|NUM!|NULL!)|\bErr:\d{3}\b")
NORSK = re.compile(r"\b(?:og|ikke|jeg|det|som|på|med|til|av|en|er)\b", re.I)
SCHOOL = re.compile(r"\b(?:school|essay|assignment|homework|hand[- ]?in|teacher|class|lesson|exam|lekse|skole|oppgave|innlevering)\b", re.I)
MOST = 400_000
CLOSED = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:\">"
          "<script>try{Object.defineProperty(window,'chrome',{value:undefined})}catch(e){}</script>")


def author() -> str:
    """The name on school work stands in the owner's own school notes, never in the code."""
    note = paths.main_dir() / "VAULTS/School/Style/Assignment Format.md"
    try:
        m = re.search(r"student's name is \*\*(.+?)\*\*", note.read_text(encoding="utf-8"))
    except OSError:
        m = None
    return m[1] if m else ""


def office(folder: Path, name: str, to: str) -> Path:
    """LibreOffice without a window, with a profile of its own, so that an open LibreOffice isn't touched."""
    if not OFFICE.is_file():
        raise OSError("LibreOffice isn't on this PC, so the file can't be opened to check it")
    out = folder / "out"
    out.mkdir(exist_ok=True)
    profile = (paths.data_dir() / "office").resolve().as_uri()
    subprocess.run([str(OFFICE), "--headless", "--norestore", f"-env:UserInstallation={profile}", "--convert-to", to, "--outdir", str(out), str(folder / name)],
                   capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    made = out / f"{Path(name).stem}.{to}"
    if not made.is_file():
        raise ValueError("The file was made, but it can't be opened, so it isn't saved")
    return made


def build(kind: str, title: str, text: str, folder: Path, box, *, school: bool, pdf: bool = False) -> tuple[bytes, list[bytes], str]:
    """(the file, a picture of each page, what the check found). `box(words)` runs the script in the closed box and gives (text, changed files)."""
    ending = KINDS[kind]
    norwegian = len(NORSK.findall(text)) > max(6, len(text.split()) // 12)
    given = {"kind": kind, "title": title, "author": author() if school else "", "school": school, "norwegian": norwegian, "text": text, "date": date.today().strftime("%d.%m.%Y"), "values": ""}

    def script(*words):
        (folder / "content.json").write_text(json.dumps(given), encoding="utf-8")
        said, changed = box(["python", "office_script.py", *words])
        if "(It ended well.)" not in said[-200:]:
            why = [x for x in re.sub(r"\n\(It ended .*?\)", "", said).strip().splitlines() if x.strip()]
            raise ValueError(f"The file couldn't be made: {why[-1][:400] if why else 'no reason given'}")
        for name, data in changed.items():
            (folder / name).write_bytes(data)
        return said, changed
    shutil.copyfile(Path(__file__).with_name("office_script.py"), folder / "office_script.py")
    script()
    if kind == "excel":
        worked = office(folder, "first.xlsx", "xlsx")
        shutil.copyfile(worked, folder / "values.xlsx")
        given["values"] = "values.xlsx"
        script()
        got = files.read(files.Kept("", "", "made.xlsx", "excel", 0, "", False, "", str(folder / "made.xlsx")), 200_000)
        bad = sorted(set(WRONG.findall(got.text)))
        if bad:
            raise ValueError(f"A formula gives an error ({', '.join(bad)}), so the file isn't saved. Correct the formula")
    shutil.copyfile(office(folder, f"made{ending}", "pdf"), folder / "made.pdf")
    said, _ = script("made.pdf")
    pages = int(re.search(r"PAGES (\d+)", said)[1])
    empty = json.loads(re.search(r"EMPTY (\[.*?\])", said)[1])
    found = f"opened to check it: {pages} {'slide' if kind == 'powerpoint' else 'page'}{'s' * (pages != 1)}" + (f", and number {', '.join(map(str, empty))} has no text" if empty else "")
    return (folder / ("made.pdf" if pdf else f"made{ending}")).read_bytes(), [p.read_bytes() for p in sorted(folder.glob("page[0-9][0-9].png"))], found


def page(content: str) -> str:
    """The closed rule comes first in the page, before anything a model wrote can run."""
    content = re.sub(r"^\s*```(?:html|svg)?\s*\n|\n```\s*$", "", content.strip())
    if content.startswith("<svg"):
        content = f"<body style='margin:0;display:grid;place-items:center;min-height:100vh;background:#fff'>{content}</body>"
    return f"<!doctype html><meta charset=\"utf-8\">{CLOSED}{content}"


# --- kept ---

def keep(db, kind: str, name: str, content: str, *, work: int | None = None, place: str = "", pictures=(), by: str = "") -> dict:
    """Saves a new version with its page pictures, and a new work when `work` is None. Returns it as get() does."""
    if len(content) > MOST:
        raise ValueError("That is too long")
    if work is None:
        work = db.execute("INSERT INTO works(kind, name, place, made) VALUES(?,?,?,?)", (kind, name, place, now())).lastrowid
    elif place:
        db.execute("UPDATE works SET place=? WHERE id=?", (place, work))
    n = (db.execute("SELECT max(n) FROM work_versions WHERE work=?", (work,)).fetchone()[0] or 0) + 1
    db.execute("INSERT INTO work_versions(work, n, content, made, by) VALUES(?,?,?,?,?)", (work, n, content, now(), by))
    there = _pictures(work, n)
    shutil.rmtree(there, ignore_errors=True)
    if pictures:
        there.mkdir(parents=True)
        for i, p in enumerate(pictures, 1):
            (there / f"{i:02}.png").write_bytes(p)
    return get(db, work)


def _pictures(work: int, n: int) -> Path:
    return paths.data_dir() / "works" / str(int(work)) / str(int(n))


def get(db, work: int, n: int | None = None) -> dict:
    """A work with its content at version `n`, the newest if None. ValueError if it or the version isn't there."""
    row = db.execute("SELECT * FROM works WHERE id=?", (work,)).fetchone()
    if not row:
        raise ValueError("I haven't made that")
    versions = [dict(r) for r in db.execute("SELECT n, made, by FROM work_versions WHERE work=? ORDER BY n", (work,))]
    n = n or versions[-1]["n"]
    got = db.execute("SELECT content FROM work_versions WHERE work=? AND n=?", (work, n)).fetchone()
    if not got:
        raise ValueError("That version isn't there")
    return {**dict(row), "n": n, "content": got["content"], "versions": versions}


ASKED = re.compile(r"(?:please )?(?:show|open|list)(?: me)? (?:everything |all |what |the things )?(?:that )?(?:you(?:'ve| have)? made|my artifacts|the artifacts|artifacts)", re.I)


def last(db) -> str:
    """The newest thing, so that "make the title red" is about it."""
    r = db.execute("SELECT w.id, w.name, w.kind FROM works w JOIN work_versions v ON v.work=w.id WHERE v.made>? ORDER BY v.made DESC LIMIT 1", ((datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),)).fetchone()
    return f" The last thing you made: number {r['id']}, {r['name']} ({r['kind']}). When the owner asks for a change to it, use the tool make with change={r['id']}, first without content to read it." if r else ""


def listing(db) -> list[dict]:
    """The 60 newest works, each with how many versions it has."""
    return [dict(r) for r in db.execute("SELECT w.*, (SELECT count(*) FROM work_versions v WHERE v.work=w.id) AS versions FROM works w ORDER BY id DESC LIMIT 60")]


def shown(db, work: int, n: int | None = None) -> dict:
    """What the window shows."""
    import base64
    w = get(db, work, n)
    w["pictures"] = [f"data:image/png;base64,{base64.b64encode(p.read_bytes()).decode()}" for p in sorted(_pictures(work, w["n"]).glob("*.png"))]
    if w["kind"] == "page":
        w["page"] = page(w["content"])
    return w
