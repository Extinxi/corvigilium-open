"""Agents may improve Corvigilium itself, but only on a copy, and nothing goes in before the owner has clicked yes to the change.

The order: a copy of the last saved version, the builder works in it, someone else checks it, the app's own tests run
in the closed box, and then the owner sees every changed line. Any code in the app can do what the app can, so the list
of files that are open is short, and lines that reach out of their file are refused before anybody is asked.
"""
import ast
import difflib
import hashlib
import io
import json
import re
import shutil
import sqlite3
import subprocess
import tarfile
from collections import Counter
from pathlib import Path

from . import guard, jobs, paths, registry

APP = Path(__file__).resolve().parent.parent
ELSEWHERE = re.compile(r"\b(?:guard|permissions?|safety|security|rules?|access|passwords?|sign-?in|commands?|agents?|models?|database|memory)\b", re.I)
TESTS = [("test_added", "test_code", "test_works", "test_team", "test_apps", "test_better", "test_bridge", "test_browser", "test_calendar", "test_control", "test_db_log", "test_engine", "test_faults", "test_inside", "test_files", "test_guard"),
         ("test_connect", "test_crew", "test_free", "test_groups", "test_safety", "test_everyday", "test_first", "test_always", "test_turn", "test_helps", "test_jobs", "test_manner", "test_meaning", "test_memory", "test_models", "test_names", "test_paused", "test_pc", "test_private_topics", "test_recall", "test_registry_index"),
         ("test_research", "test_plainly", "test_reviewed", "test_route", "test_screen", "test_shared", "test_starter", "test_takeover", "test_tasks", "test_truth", "test_ahead", "test_charts", "test_understand", "test_versions", "test_voice", "test_watchme", "test_when", "test_work")]  # the other two need folders the box can't reach
# In the box, the folders Python makes for tests would be closed to the box itself.
START = "import os,sys,unittest;m=os.mkdir;os.mkdir=lambda p,mode=511,**k:m(p,**k);unittest.main(module=None,argv=sys.argv)"
_IMPORTS = {"re", "datetime", "math", "string", "collections", "itertools", "unicodedata", "dataclasses", "zoneinfo", "typing", "unittest"}
_NEVER_NAMES = {"eval", "exec", "open", "getattr", "setattr", "delattr", "globals", "locals", "vars", "guard", "system", "popen", "asks", "breakpoint", "input", "sys", "os", "modules", "startfile", "loader", "subprocess", "builtins", "importlib", "ctypes", "socket"}  # and compile, when it isn't re.compile
_NEVER_JS = re.compile(r"pywebview|\bask\s*\(|\bpy_?\s*\(|\beval\b|\bFunction\b|\bfetch\b|XMLHttpRequest|WebSocket|EventSource|sendBeacon|\bimport\b|\brequire\b|https?:|//\w+\.\w|\bdocument\.write|innerHTML|outerHTML|insertAdjacent"
                       r"|\batob\b|\bconstructor\b|__proto__|\bprototype\b|\\x[0-9a-f]{2}|\\u[0-9a-f]|fromCharCode|data-yes|\.click\s*\(|dispatchEvent|\bset(?:Timeout|Interval)\s*\(\s*['\"`]|\b(?:window|globalThis|self|top|parent)\s*\[|<script|\bsrc\s*=", re.I)
_NEVER_CSS = re.compile(r"@import|url\s*\(\s*['\"]?\s*(?!data:image/svg|#)|expression\s*\(|\[data-yes", re.I)


def place(job: int) -> Path:
    """Beside the app's data and not in it, because that is closed to every agent."""
    data = paths.data_dir()
    return data.parent / f"{data.name}Copies" / str(int(job))


def root_job(job: dict) -> int:
    """The builder's job, also for the one that checks it."""
    m = re.fullmatch(r"check of (\d+)", job.get("schedule_key") or "")
    return int(m[1]) if m else job["id"]


def is_own(project: str) -> bool:
    """Whether this project is Corvigilium itself, the app that is running."""
    p = next((p for p in registry.projects(registry.load()) if p["id"] == project), {})
    return bool(p.get("code")) and (paths.main_dir() / p["code"]).resolve() == APP


def _git(*words: str) -> bytes:
    r = subprocess.run(["git", *words], cwd=APP, capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise OSError(f"Git couldn't do it: {r.stderr.decode(errors='replace')[:200]}")
    return r.stdout


def prepare(job: int) -> Path:
    """The last saved version, without Git's own folder. Made once for each job."""
    folder = place(job)
    if not (folder / "app").is_dir():
        for old in folder.parent.glob("*"):
            if old.name.isdigit() and int(old.name) < job - 20:  # only copies this file made
                shutil.rmtree(old, ignore_errors=True)
        shutil.rmtree(folder, ignore_errors=True)
        (folder / "new").mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(_git("archive", "HEAD"))) as t:
            t.extractall(folder / "new", filter="data")
        shutil.copytree(folder / "new", folder / "before")
        (folder / "new").rename(folder / "app")
    return folder / "app"


def _text(f: Path) -> str:
    return f.read_bytes().decode("utf-8").replace("\r\n", "\n") if f.is_file() else ""


def changes(job: int) -> dict[str, tuple[str, str]]:
    """Path in the app -> (before, after), for everything that differs. Compared by content, whatever the agent says."""
    new, old, found = place(job) / "app", place(job) / "before", {}
    names = {f.relative_to(r).as_posix() for r in (new, old) for f in r.rglob("*") if f.is_file() and "__pycache__" not in f.parts}
    for name in sorted(names):
        a, b = (r / name for r in (old, new))
        if not (a.is_file() and b.is_file() and a.read_bytes().replace(b"\r\n", b"\n") == b.read_bytes().replace(b"\r\n", b"\n")):
            if not guard.is_open(name) or not b.is_file():
                raise PermissionError(f"{name} is closed to agents")
            found[name] = (_text(a), _text(b))
    return found


def diff(found: dict) -> str:
    """The changed lines of every file as one text. `found` maps a file name to its text before and after."""
    return "\n\n".join("\n".join([name, *list(difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=2))[2:]]) for name, (a, b) in found.items())


def _names(code: str) -> tuple[set[str], set[str]]:
    """(what it imports, the names it uses)."""
    imports, used = set(), set()
    for n in ast.walk(ast.parse(code)):
        if isinstance(n, ast.Name):
            used.add(n.id)
        elif isinstance(n, ast.Attribute):
            used.add(n.attr if n.attr != "compile" else "re.compile")
        elif isinstance(n, ast.Import):
            imports |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            imports.add("." * n.level + (n.module or ""))
            used |= {a.name for a in n.names}
    return imports, used


def reaches_out(found: dict) -> str | None:
    """Why a change can't be offered: a new line that starts programs, uses the internet, opens files or presses the app's own buttons."""
    for name, (before, after) in found.items():
        if name.endswith(".py"):
            try:
                (was, knew), (now, uses) = _names(before), _names(after)
            except SyntaxError as e:
                return f"{name} has a mistake in line {e.lineno}, so it can't run"
            bad = sorted(now - was - _IMPORTS | {n for n in uses - knew if n in _NEVER_NAMES or n == "compile" or n.startswith("__")})
            if bad:
                return f"{name} now uses {', '.join(bad)}, which agents may not add"
        elif name.endswith((".js", ".css")):
            # With the text after it, so an old call can't be turned into another one. One change in reach of such a call is refused too.
            rule = _NEVER_JS if name.endswith(".js") else _NEVER_CSS
            more = Counter(after[m.start():m.end() + 40] for m in rule.finditer(after)) - Counter(before[m.start():m.end() + 40] for m in rule.finditer(before))
            if more:
                return f"{name} has a new “{' '.join(next(iter(more)).split())[:60]}”, which agents may not add"
    return None


def _tests(job: int, run_boxed) -> str | None:
    """What went wrong, or None. The tests are the ones from before the change, so nobody can make them easier."""
    trial = place(job) / "trial"
    shutil.rmtree(trial, ignore_errors=True)
    shutil.copytree(place(job) / "app", trial, ignore=shutil.ignore_patterns("__pycache__"))
    for f in (place(job) / "before" / "tests").glob("*"):
        if f.is_file():
            shutil.copyfile(f, trial / "tests" / f.name)
    try:
        for group in TESTS:
            text, _ = run_boxed(job, ["python", "-c", START, *(f"tests.{t}" for t in group)], trial, 240)
            if "(It ended well.)" not in text[-200:]:
                failed = re.findall(r"^(?:FAIL|ERROR): (\S+)", text, re.M)
                return f"The app's own tests fail with it: {', '.join(failed[:4]) or text[-200:].strip()}"
    finally:
        shutil.rmtree(trial, ignore_errors=True)
    return None


def _script(job: int, name: str) -> str | None:
    node = shutil.which("node")
    if not node:
        return "Node isn't installed, so the page's code can't be checked"
    r = subprocess.run([node, "--check", str(place(job) / "app" / name)], capture_output=True, text=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # reads it, doesn't run it
    return f"{name} has a mistake, so it can't run: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ''}" if r.returncode else None


def _action(job: int, project: str, found: dict) -> guard.Action:
    return guard.Action("own", "corvus", project, str(job), (*found, hashlib.sha256(json.dumps(found, sort_keys=True).encode()).hexdigest()))


def propose(db: sqlite3.Connection, job: int, run_boxed) -> str:
    """After the builder and the checker. Returns what Corvus says in the talk."""
    row = jobs.get(db, job)
    try:
        found = changes(job)
        why = "nothing was changed" if not found else reaches_out(found) or next(filter(None, (_script(job, n) for n in found if n.endswith(".js"))), None)
        if not why:
            why = _tests(job, run_boxed) if run_boxed else "the closed box isn't there, so the tests can't run"
    except (OSError, ValueError, RuntimeError) as e:
        why = str(e)
    if why:
        return f"The change to Corvigilium isn't offered to you: {why}. The real app is untouched"
    action = _action(job, row["project"], found)
    lines = sum(x[:1] in "+-" for x in diff(found).splitlines() if x)
    guard.ask(db, action, guard.decide(action), f"Shall this change go into Corvigilium: {' '.join(row['goal'].split())[:200]}\n{lines} lines in {', '.join(found)}. The app's own tests pass with it. Look at the change first.", None)
    return "The change to Corvigilium is ready on a copy, and the app's own tests pass with it. Look at it on the dashboard, and click yes or no"


def shown(db: sqlite3.Connection, number: int) -> dict:
    """For the window: every changed line, and what the checker said."""
    a = json.loads(db.execute("SELECT action FROM asks WHERE id=?", (number,)).fetchone()[0])
    if a["kind"] != "own":
        raise ValueError("That question isn't about a change")
    check = db.execute("SELECT answer FROM jobs WHERE schedule_key=?", (f"check of {int(a['target'])}",)).fetchone()
    return {"diff": diff(changes(int(a["target"]))), "checked": check and check["answer"]}


def apply(db: sqlite3.Connection, number: int) -> str:
    """After a click on yes. What goes in is exactly what was shown, or nothing."""
    a = json.loads(db.execute("SELECT action FROM asks WHERE id=?", (number,)).fetchone()[0])
    job = int(a["target"])
    if db.execute("SELECT 1 FROM jobs WHERE state='running'").fetchone():
        raise ValueError("Another agent is working. Wait until it is done, because the app has to restart after this")
    found = changes(job)
    if reaches_out(found):
        raise PermissionError("The change isn't what was shown")
    for name, (before, _) in found.items():
        if _text(APP / name) != before:
            raise ValueError(f"{name} was changed by someone else in the meantime, so nothing was done. Order it again")
    d = guard.use_yes(db, number, _action(job, a["project"], found))
    if d.verdict != "allow":
        raise PermissionError(d.why)
    real = {name: (APP / name).read_bytes() if (APP / name).is_file() else None for name in found}
    try:
        for name, (_, after) in found.items():
            data = after.encode("utf-8")
            (APP / name).write_bytes(data.replace(b"\n", b"\r\n") if b"\r\n" in (real[name] or b"") else data)
        goal = " ".join(jobs.get(db, job)["goal"].split())[:80]
        _git("add", "--", *found)
        _git("commit", "-q", "-m", f"By an agent, approved by the owner: {goal}", "-m", f"Job {job}", "--", *found)
    except BaseException:
        for name, data in real.items():
            (APP / name).write_bytes(data) if data is not None else (APP / name).unlink(missing_ok=True)
        raise
    return "It's in, and saved as its own version. Press “Restart to update” to use it. Say “undo the job” if you don't like it"


def undo(job: int) -> str:
    """Takes the job's own version back with a new one, so nothing is lost."""
    log = _git("log", "-n", "200", "--format=%H%x00%B%x01").decode("utf-8", errors="replace")
    mine = next((x.split("\0")[0].strip() for x in log.split("\x01") if re.search(rf"^Job {int(job)}\s*$", x, re.M) and "By an agent, approved by the owner:" in x), None)
    if not mine:
        raise ValueError("That job never went into the app")
    try:
        _git("revert", "--no-edit", mine)
    except OSError:
        _git("revert", "--abort")
        raise ValueError("The same lines were changed after that, so I left them") from None
    return "I took the change out of Corvigilium again. Press “Restart to update”"


def went_in(job: int) -> bool:
    """Whether the change of job `job` is named in one of the last 200 commits."""
    try:
        return bool(re.search(rf"^Job {int(job)}\s*$", _git("log", "-n", "200", "--format=%B").decode("utf-8", errors="replace"), re.M))
    except OSError:
        return False
