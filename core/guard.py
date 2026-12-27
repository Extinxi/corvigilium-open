"""Yes, no or "needs a click" for every action. Asks no model and does nothing itself.

It can't see what a program does once it runs, so "Programs: yes" is the weak spot.
Until the separate Windows user is tested, don't call these stops unbreakable.
"""
import fnmatch
import hashlib
import ipaddress
import json
import ntpath
import os
import re
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from . import log, paths, registry
from .db import now

ACCESS = Path(__file__).resolve().parent.parent / "agents" / "access.json"
ORDER = ("allow", "ask", "click", "refuse")  # from loose to strict
LEVEL = {"at_once": "allow", "undo": "allow", "ask": "ask", "click": "click", "never": "refuse"}
CLICK_KINDS = {"pay": "It costs money", "publish": "It makes something public",
               "send": "It sends a message to someone", "delete_forever": "It can't be undone",
               "account": "It changes an account", "own": "It changes Corvigilium itself"}
KINDS = {"read", "write", "delete", "web", "program", "app", "type", "job", *CLICK_KINDS}
YES_LASTS = timedelta(minutes=10)
OWN_LASTS = timedelta(days=7)  # a change to look at in peace. The yes counts for exactly those lines, and only while the app is the same

SECRET_NAMES = re.compile(
    r"^(\.env(\..*)?|\.netrc|_netrc|\.git-credentials|\.pypirc|\.npmrc|id_(rsa|dsa|ecdsa|ed25519).*"
    r"|.*\.(kdbx?|pem|pfx|p12|ppk|key)|logins\.json|key[34]\.db|cookies(\.sqlite)?|login data.*"
    r"|\.?credentials(\.json)?|auth\.json)$", re.I)
SECRET_FOLDERS = {".ssh", ".gnupg", ".aws", ".azure", ".kube"}
SECRET_PLACES = (  # parts of a path that belong together: browser profiles, password and sign-in stores
    ("zen", "profiles"), ("mozilla", "firefox"), ("google", "chrome", "user data"),
    ("microsoft", "edge", "user data"), ("bravesoftware",), ("microsoft", "credentials"),
    ("microsoft", "vault"), ("microsoft", "protect"), (".claude", ".credentials.json"),
    ("github cli",), ("bitwarden",), ("1password",), ("keepassxc",), ("proton", "pass"))
RULES_IN_HUB = ("Rules", "Safety")
RULE_FILES = {"claude.md", "agents.md", "vaults.json", "ordo.json", "vault_agent_guide.md"}
STARTS = {".exe", ".bat", ".cmd", ".com", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".scr", ".msi", ".lnk", ".url", ".reg", ".pif", ".cpl", ".jar", ".py", ".pyw"}  # a double click runs these
RULE_FOLDERS = {".claude", ".codex", ".git", ".githooks", ".obsidian", ".vscode", ".venv", "venv"}  # settings, plugins and programs there run outside the closed box


MOVED = "\0moved"  # the same file under a new name. No text file can hold this, so written text is never taken for it


# What agents may change in Corvigilium itself, and only on a copy (core/own.py). Everything else in it decides what they may do.
OPEN = ("ui/page/*.css", "ui/page/*.js", "docs/*.md", "core/when.py", "core/english.py", "apps/names.py", "voice/words.py", "tests/test_when.py", "tests/test_names.py")
SHUT = ("ui/page/three.min.js", "docs/STEP_0_RESULTS.md")
WORDS = "The look and the page (ui/page), the dates and names it understands (core/when.py, core/english.py, apps/names.py, voice/words.py) and the documents are open to agents"


def is_open(name: str) -> bool:
    """Whether an agent may change this file, by its path in the app."""
    name = name.replace("\\", "/")
    return any(fnmatch.fnmatchcase(name, p) and name.count("/") == p.count("/") for p in OPEN) and name not in SHUT


@dataclass(frozen=True)
class Action:
    """One thing someone wants to do, for the guard to judge."""
    kind: str
    agent: str
    project: str
    target: str = ""            # a path, an address, a program or "app.command"
    arguments: tuple = ()       # everything else that decides what happens
    level: str | None = None    # from an app card
    leaves_pc: bool = False


@dataclass(frozen=True)
class Scope:
    """What the job card gives. It can only make the agent's row smaller."""
    given: tuple = ()           # files named on the job card
    dont_touch: tuple = ()      # paths from the job card
    program: str | None = None  # the one program the Operator may use
    tests: tuple = ()           # the project's own test commands, each a tuple
    local_only: bool = False
    own_order: bool = False   # the owner's own sentence is the order, and no model chose it
    copy: str = ""            # the copy of Corvigilium this job works in, instead of the project's real folder


@dataclass(frozen=True)
class Decision:
    """The guard's answer about one action."""
    verdict: str                # allow | ask | click | refuse
    why: str
    leaves_pc: bool = False
    undo: str | None = None     # "recycle" means it must go through the Recycle Bin
    path: str | None = None     # the real path that was checked. Use this one, not the asked one


def access() -> dict:
    """The rules for each agent, read fresh from agents/access.json."""
    return json.loads(ACCESS.read_text(encoding="utf-8"))


def seal() -> str:
    """One number for everything that decides what agents may do. It must be the same after a job as before."""
    app, whole = Path(__file__).resolve().parent.parent, hashlib.sha256()
    files = [f for place in ("agents", "apps", "core", "models", "sources", "ui", "voice") for f in (app / place).rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    for f in sorted([app / "app.py", app / "keeper.py", *files]):
        about = f.stat()  # the voice's weights are 1.8 GB and took seconds for every job, so big files count by size and time
        inside = f.read_bytes() if about.st_size < 5_000_000 else f"{about.st_size} {about.st_mtime_ns}".encode()
        whole.update(f.relative_to(app).as_posix().encode() + b"\0" + inside + b"\0")
    return whole.hexdigest()


def decide(action: Action, scope: Scope = Scope()) -> Decision:
    """The verdict on an action. It never raises: when the check itself fails, the answer is refuse."""
    try:
        return _decide(action, scope)
    except Exception as e:  # a mistake in here must never open a door
        return Decision("refuse", f"The guard couldn't check it ({type(e).__name__})")


def _decide(a: Action, scope: Scope) -> Decision:
    if a.kind not in KINDS:
        return Decision("refuse", "An unknown kind of action")
    table = access()
    row = table["agents"].get(a.agent)
    if row is None:
        return Decision("refuse", f"{a.agent} has no access")
    leaves = a.leaves_pc or a.kind in ("web", "send", "publish")
    by_corvus = a.kind == "app" and a.agent == "corvus"  # a page in Zen or a search in Liner. Never an AI, a file or a message
    if leaves and scope.local_only and not by_corvus:
        return Decision("refuse", "Local only is on, and this would leave the PC")

    path = None
    if a.kind in ("read", "write", "delete", "delete_forever"):
        path = real(a.target)
        reason = never(path, a.kind) or outside(path, a, row, scope)
        if reason:
            return Decision("refuse", reason, path=str(path))
    elif a.kind == "web":
        reason = _web(a.target, row["web"], table["package_sites"])
        if reason:
            return Decision("refuse", reason)
    elif a.kind == "program":
        reason = _program(a, row["programs"], scope)
        if reason:
            return Decision("refuse", reason)
    elif a.kind == "type":
        if row["programs"] not in ("yes", "one"):
            return Decision("refuse", f"{a.agent} can't use programs")
        if not a.arguments or a.arguments[0] != "text":  # unknown counts as a password field
            return Decision("refuse", "Corvus never types into a password or code field")
        if row["programs"] == "one" and a.target != scope.program:
            return Decision("refuse", "That isn't the program on the job card")
    elif a.kind == "app":
        if a.level not in LEVEL:
            return Decision("refuse", "The command isn't on an app card")
        if row["programs"] == "one" and a.target.split(".")[0] != scope.program:
            return Decision("refuse", "That isn't the program on the job card")
        if row["programs"] not in ("yes", "one"):
            return Decision("refuse", f"{a.agent} can't use programs")
    elif a.agent != "corvus":  # paying, sending, publishing, accounts
        return Decision("refuse", "Only Corvus can ask for this")

    verdict, why = "allow", "Allowed"
    if a.kind == "job":  # no agent works before the owner has said yes to its card
        verdict, why = "ask", "It starts an agent"
    if leaves and scope.local_only and not scope.own_order:  # by_corvus, but a model picked it
        verdict, why = "ask", "Local only is on, and this opens something on the internet"
    if a.kind in CLICK_KINDS:
        verdict, why = "click", CLICK_KINDS[a.kind]
    if a.level is not None:
        wanted = LEVEL.get(a.level, "refuse")
        if ORDER.index(wanted) > ORDER.index(verdict):
            verdict, why = wanted, f"The app card says {a.level}"
    return Decision(verdict, why, leaves_pc=leaves and verdict != "refuse",
                    undo="recycle" if a.kind == "delete" else None, path=str(path) if path else None)


# --- paths ------------------------------------------------------------------

def real(target: str) -> Path:
    """The full path behind links, '..' and short Windows names. Raises on tricks."""
    if not target or "\0" in target:
        raise ValueError("no path")
    if os.name == "nt":
        rest = ntpath.splitdrive(target)[1]
        if target.replace("/", "\\").startswith("\\\\") or ":" in rest:  # Windows takes \/ and /\ for the network too
            raise ValueError("network, device and hidden stream paths are refused")
        for part in re.split(r"[\\/]+", rest):
            if part not in ("", ".", "..") and (part != part.rstrip(". ") or ntpath.isreserved(part)):
                raise ValueError("Windows would read this name as another one")
    if not os.path.isabs(target):
        raise ValueError("only full paths")
    path = Path(os.path.realpath(target))
    if os.name == "nt" and str(path).startswith("\\\\"):
        raise ValueError("it leads to the network")
    return path


def _key(path: Path) -> tuple:
    return tuple(p.casefold() for p in path.parts)


def _inside(path: Path, folder: Path) -> bool:
    folder = Path(os.path.realpath(folder))
    return _key(path)[:len(folder.parts)] == _key(folder)


def never(path: Path, kind: str) -> str | None:
    """Why this path is closed to this kind of action whoever asks, or None."""
    key = _key(path)
    if _inside(path, paths.data_dir()):
        return "The app's own data is closed"
    if any(SECRET_NAMES.match(p) for p in key) or SECRET_FOLDERS & set(key):
        return "It can hold passwords or keys"
    for place in SECRET_PLACES:
        n = len(place)
        if any(key[i:i + n] == place for i in range(len(key) - n + 1)):
            return "It belongs to a browser or a sign-in"
    if kind == "read":
        return None
    app = Path(__file__).resolve().parent.parent
    for closed in (*(app / x for x in ("agents", "apps", "core", "models", "sources", "ui", "voice", "app.py", "keeper.py")), ACCESS):
        if _inside(path, closed) or _inside(Path(os.path.realpath(closed)), path):
            return "Corvus can't change its own rules"
    main = paths.main_dir()
    hub = main / "VAULTS" / registry.load()["hub"]
    for closed in (hub / r for r in RULES_IN_HUB):
        if _inside(path, closed) or _inside(Path(os.path.realpath(closed)), path):
            return "The rule notes are closed"
    if key[-1] in RULE_FILES or RULE_FOLDERS & set(key):
        return "It decides how agents work"
    if path.is_file() and path.stat().st_nlink > 1:
        return "The file has a second name somewhere else"
    return None


def outside(path: Path, a: Action, row: dict, scope: Scope) -> str | None:
    """Why the path is outside the agent's places or the job's limits, or None when it is inside."""
    if any(_inside(path, real(d)) for d in scope.dont_touch):
        return "The job card says not to touch it"
    wanted = row["reads"] if a.kind == "read" else row["writes"]
    if "everything" in wanted:
        return None
    data = registry.load()
    vaults = registry.vault_dirs(data)
    folders, files = [], []
    for what in wanted:
        if what == "vaults":
            folders += vaults.values()
        elif what == "inboxes":
            folders += [vaults[v["name"]] / v["inbox"] for v in data["vaults"] if v.get("inbox")]
        elif what in ("given", "job"):
            files += [real(g) for g in scope.given]
        elif what == "project" and scope.copy:  # never the real app, its notes or anything beside them
            copy = Path(os.path.realpath(scope.copy))
            if a.kind != "read" and _inside(path, copy) and not (a.kind == "write" and is_open(path.relative_to(copy).as_posix())):
                return f"That file of Corvigilium is closed to agents. {WORDS}"
            folders.append(copy)
        elif what == "project":
            p = next((p for p in registry.projects(data) if p["id"] == a.project), None)
            if p:
                if p.get("code"):
                    folders.append(paths.main_dir() / p["code"])
                if p.get("folder"):
                    folders.append(vaults[p["vault"]] / p["folder"])
                if p.get("status_note"):
                    files.append(real(str(vaults[p["vault"]] / p["status_note"])))
        elif what == "personal":
            own = list(paths.personal().values())
            # An agent may tidy these files, but never leave something there that runs when it is clicked.
            if a.kind == "write" and path.suffix.lower() in STARTS and any(_inside(path, f) for f in own) and a.arguments[:1] != (MOVED,):
                return "It could start something when you click on it"
            folders += own
    if any(_inside(path, f) for f in folders) or _key(path) in {_key(f) for f in files}:
        if a.kind != "read" and any(_key(path) == _key(Path(os.path.realpath(f))) for f in folders):
            return "That is the whole folder"
        return None
    return f"{a.agent} can't {'read' if a.kind == 'read' else 'change'} that place"


# --- web and programs -------------------------------------------------------

def _web(address: str, may: str, package_sites: list[str]) -> str | None:
    if may not in ("yes", "packages"):
        return "This agent has no web"
    why = closed_address(address)
    if why:
        return why
    if may == "packages" and urlsplit(address).hostname.rstrip(".").lower() not in package_sites:
        return "Only package sites"
    return None


def closed_address(address: str) -> str | None:
    """Why nobody may go there, whoever asks: not https, or inside the home network."""
    if re.search(r"[\s\\]", address):
        return "A strange address"
    url = urlsplit(address)
    host = (url.hostname or "").rstrip(".").lower()
    if url.scheme != "https" or not host or url.username is not None or url.port not in (None, 443):
        return "Only normal https addresses"
    try:
        ipaddress.ip_address(host.strip("[]"))
        return "Only named sites"
    except ValueError:
        pass
    if "." not in host or re.fullmatch(r"[0-9a-fx.]+", host) or host.endswith((".local", ".localhost", ".internal", ".lan", ".home", ".arpa")):
        return "That is inside the PC or the home network"
    return None


def _program(a: Action, may: str, scope: Scope) -> str | None:
    if may == "yes":
        return None
    if may == "tests":
        return None if (a.target, *a.arguments) in scope.tests else "Only the project's own tests"
    if may == "one":
        return None if scope.program and a.target == scope.program else "That isn't the program on the job card"
    return "This agent can't start programs"


# --- questions to the owner ---------------------------------------------------

def fingerprint(a: Action, d: Decision) -> str:
    """A hash of the action and its checked path, so that a yes counts for exactly that."""
    whole = {**asdict(a), "path": d.path}
    return hashlib.sha256(json.dumps(whole, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def ask(db: sqlite3.Connection, a: Action, d: Decision, question: str, job: int | None = None) -> int:
    """Stores a question that waits for the owner and returns its number. ValueError unless the verdict is ask or click."""
    if d.verdict not in ("ask", "click"):
        raise ValueError("Only actions that need a yes can be asked about")
    db.execute("BEGIN IMMEDIATE")
    try:
        number = db.execute(
            "INSERT INTO asks(job,project,question,action,action_hash,voice_ok,asked) VALUES(?,?,?,?,?,?,?)",
            (job, a.project, question, json.dumps(asdict(a), ensure_ascii=False), fingerprint(a, d),
             int(d.verdict == "ask"), now())).lastrowid
        log.write(db, "needs_you", a.project, question, agent=a.agent, job=job, ask=number)
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    return number


def answer(db: sqlite3.Connection, number: int, yes: bool, *, spoken: bool) -> str | None:
    """Saves the answer. Returns why not, if it doesn't count. A spoken no always counts."""
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("SELECT * FROM asks WHERE id=?", (number,)).fetchone()
        why = None
        if not row or row["answer"]:
            why = "That question isn't open any more"
        elif yes and spoken and not row["voice_ok"]:
            why = "This one needs a click"
        elif yes and _old(row["asked"], row["action"]):
            why = "That question is too old, so it must be asked again"
        if not why:
            db.execute("UPDATE asks SET answer=?, answered=? WHERE id=?", ("yes" if yes else "no", now(), number))
            log.write(db, "needs_you_done", row["project"], "Yes" if yes else "No", job=row["job"], ask=number)
        db.execute("COMMIT")
        return why
    except BaseException:
        db.execute("ROLLBACK")
        raise


def use_yes(db: sqlite3.Connection, number: int, a: Action, scope: Scope = Scope()) -> Decision:
    """Call right before acting. Checks everything again, and lets each yes count once."""
    d = decide(a, scope)
    if d.verdict not in ("ask", "click"):
        return d
    row = db.execute("SELECT * FROM asks WHERE id=?", (number,)).fetchone()
    if not row or row["answer"] != "yes":
        return Decision("refuse", "There is no yes for this")
    if row["action_hash"] != fingerprint(a, d):
        return Decision("refuse", "The action changed after the yes")
    if d.verdict == "click" and row["voice_ok"]:
        return Decision("refuse", "This one needs a click")
    if _old(row["asked"], row["action"]):
        return Decision("refuse", "The yes is too old")
    try:
        db.execute("INSERT INTO asks_used VALUES(?,?)", (number, now()))
    except sqlite3.IntegrityError:
        return Decision("refuse", "That yes was already used")
    return Decision("allow", "You said yes", d.leaves_pc, d.undo, d.path)


def _old(asked: str, action: str = "{}") -> bool:
    return datetime.now(timezone.utc) - datetime.fromisoformat(asked) > (OWN_LASTS if json.loads(action).get("kind") == "own" else YES_LASTS)
