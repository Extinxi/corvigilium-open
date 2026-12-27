"""The project list: `projects`, `groups` and `buildings` in VAULTS/vaults.json.

It holds the one name, the one place and the one symbol of each thing. The app, the notes and the universe read them here.

This never moves or renames a folder, and never removes a project.
Paths: `code` starts at the main folder. `folder` and `status_note` start at the vault's folder.
"""
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from . import paths

STATES = ("active", "waiting", "finished", "missing")
KEEP_VERSIONS = 10
STILL_SECONDS = 120


class RegistryError(ValueError):
    """Something about the project list is wrong or couldn't be saved."""
    pass


def file() -> Path:
    """The path of vaults.json."""
    return paths.main_dir() / "VAULTS" / "vaults.json"


def load() -> dict:
    """vaults.json as it is now."""
    return json.loads(file().read_text(encoding="utf-8"))


def projects(data: dict) -> list[dict]:
    """The projects in `data`, which comes from load()."""
    return data.get("projects", [])


def paused(data: dict | None = None) -> set[str]:
    """Projects that say nothing by themselves until the owner unpauses them. In the list the word is "waiting"."""
    return {p["id"] for p in projects(data or load()) if p["state"] == "waiting"}


def word(state: str) -> str:
    """The word to show for a project's state: "waiting" is shown as "paused"."""
    return "paused" if state == "waiting" else state


def pause(project_id: str, on: bool) -> str:
    """What came of it, in one sentence. Nothing is thrown away, so everything is back after an unpause."""
    data = load()
    p = next((p for p in projects(data) if p["id"] == project_id), None)
    if not p:
        raise RegistryError("I don't know that project")
    if p.get("folder") == "." and p["vault"] == data["hub"]:
        return f"{p['name']} can't be paused, because that is me"
    if (p["state"] == "waiting") == on:
        return f"{p['name']} is paused already" if on else f"{p['name']} isn't paused"
    if p["state"] not in ("active", "waiting"):
        return f"{p['name']} is {p['state']}, so there is nothing to pause"

    def change(d):
        next(x for x in projects(d) if x["id"] == project_id)["state"] = "waiting" if on else "active"
    edit(change)
    return f"{p['name']} is paused. I say nothing about it until you unpause it" if on else f"{p['name']} isn't paused any more, so you hear about it again"


def vault_dirs(data: dict) -> dict[str, Path]:
    """Each vault's name and folder."""
    return {v["name"]: file().parent / v["folder"] for v in data["vaults"]}


# --- places and symbols -----------------------------------------------------

def group_of(data: dict, p: dict) -> dict | None:
    """The group it was put in, or else the one for its state, such as Earlier for finished."""
    groups = data.get("groups", [])
    return next((g for g in groups if g["id"] == p.get("group")), None) or next(
        (g for g in groups if g["building"] == p["home"]["building"] and p["state"] in g.get("states", ())), None)


def place(data: dict, p: dict) -> list[str]:
    """The names on the way to it: the subject first, then the groups."""
    by_id, g, names = {g["id"]: g for g in data.get("groups", [])}, group_of(data, p), []
    while g:
        names.insert(0, g["name"])
        g = by_id.get(g.get("parent"))
    return [b["name"] for b in data["buildings"] if b["id"] == p["home"]["building"]] + names


def levels(data: dict, name: str) -> list[dict]:
    """Subjects and groups with this name, or with a word that should also find them, such as School for School."""
    plain = name.strip().casefold()
    return [t for t in (*data.get("buildings", []), *data.get("groups", [])) if plain in {n.casefold() for n in (t["name"], *t.get("also", []))}]


def symbols(data: dict) -> dict[str, dict]:
    """Each symbol file as lines to draw. Only the lines are taken, so nothing else in a file reaches the window."""
    found = {}
    for thing in (*data["vaults"], *data.get("buildings", []), *data.get("groups", []), *projects(data)):
        name = thing.get("symbol")
        path = file().parent / name if name else None
        if not name or name in found or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        box = re.search(r'viewBox="([-\d. ]+)"', text)
        lines = re.findall(r'<path\b[^>]*?\sd="([-MmLlHhVvCcSsQqTtAaZze\d., ]+)"', text)
        box = [float(n) for n in box[1].split()] if box else []
        if lines and len(box) == 4:
            found[name] = {"box": box, "paths": lines, "solid": bool(re.search(r'<svg\b[^>]*fill="currentColor"', text))}
    return found


# --- checking ---------------------------------------------------------------

def check(data: dict) -> None:
    """Raises RegistryError with every problem found, so nothing wrong is saved."""
    wrong = []
    buildings = {b["id"]: b for b in data.get("buildings", [])}
    vaults = {v["name"] for v in data["vaults"]}
    ids, homes, last = set(), {}, data.get("lastProjectId", 0)
    groups = {g.get("id"): g for g in data.get("groups", [])}
    if len(groups) < len(data.get("groups", [])):
        wrong.append("Two groups have the same id")
    for g in groups.values():
        seen, up = set(), g
        while up and up.get("id") not in seen:
            seen.add(up.get("id"))
            up = groups.get(up.get("parent"), {"id": None, "building": None}) if up.get("parent") else None
        if not g.get("name") or g.get("building") not in buildings:
            wrong.append(f"The group {g.get('id')} has no name or no real subject")
        elif up or any(groups.get(i, {}).get("building") != g["building"] for i in seen):
            wrong.append(f"The group {g['id']} is inside itself, or in a group that doesn't fit")
    for thing in (*data["vaults"], *buildings.values(), *groups.values(), *projects(data)):
        s = thing.get("symbol")
        if s and (not s.endswith(".svg") or ".." in s.split("/") or "\\" in s or ":" in s or s.startswith("/")):
            wrong.append(f"{thing.get('name')} has a symbol that isn't a file in the vaults: {s}")
    for p in projects(data):
        pid = p.get("id", "?")
        if pid in ids:
            wrong.append(f"{pid} is used twice")
        ids.add(pid)
        if not (pid[:2] == "p-" and pid[2:].isdigit() and int(pid[2:]) <= last):
            wrong.append(f"{pid} was not given out by the list")
        if not p.get("name"):
            wrong.append(f"{pid} has no name")
        if p.get("state") not in STATES:
            wrong.append(f"{pid} has an unknown state: {p.get('state')}")
        if p.get("vault") not in vaults:
            wrong.append(f"{pid} has an unknown vault: {p.get('vault')}")
        for key in ("folder", "status_note", "code"):
            value = p.get(key)
            if value and (".." in value.split("/") or "\\" in value or ":" in value or value.startswith("/")):
                wrong.append(f"{pid} has a path that leaves its place: {value}")
        home = p.get("home") or {}
        if p.get("group") and groups.get(p["group"], {}).get("building") != home.get("building"):
            wrong.append(f"{pid} is in a group that doesn't fit: {p['group']}")
        building = buildings.get(home.get("building"))
        if not building:
            wrong.append(f"{pid} has no real building")
            continue
        if not _fits(home, building):
            wrong.append(f"{pid} has a home that doesn't exist in {building['id']}")
            continue
        place = _place(home)
        if place in homes:
            wrong.append(f"{pid} and {homes[place]} have the same home")
        homes[place] = pid
    if wrong:
        raise RegistryError("; ".join(wrong))


def _fits(home: dict, building: dict) -> bool:
    tower, floor, side = home.get("tower"), home.get("floor"), home.get("side")
    if type(tower) is not int or tower < 0:
        return False
    if floor == "top":
        return True
    return (type(floor) is int and 1 <= floor <= building["floors"]
            and type(side) is int and 0 <= side < building["sides"])


def _place(home: dict) -> tuple:
    if home["floor"] == "top":  # a penthouse fills the whole floor
        return home["building"], home["tower"], "top"
    return home["building"], home["tower"], home["side"], home["floor"]


# --- changing ---------------------------------------------------------------

def edit(change) -> dict:
    """Reads the file again, runs change(data), checks the result and swaps it in.

    the owner or another agent may write at the same time. If the file changed while
    we worked, their version is read and our change is done again on top of it.
    """
    with _lock():
        for _ in range(5):
            before = file().read_bytes()
            data = json.loads(before.decode("utf-8-sig"))
            was = json.dumps(data, sort_keys=True)
            change(data)
            check(data)
            if json.dumps(data, sort_keys=True) == was:
                return data
            data["updated"] = date.today().isoformat()
            text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
            if b"\r\n" in before:
                text = text.replace("\n", "\r\n")
            part = file().with_name("vaults.json.part")
            part.write_bytes(text.encode("utf-8"))
            if file().read_bytes() != before:
                continue
            _keep_version(before)
            _swap(part, file())
            return data
    raise RegistryError("The project list kept changing, so nothing was saved")


def _keep_version(content: bytes) -> None:
    folder = paths.data_dir() / "project-list-versions"
    folder.mkdir(exist_ok=True)
    (folder / f"vaults-{datetime.now():%Y%m%d-%H%M%S-%f}.json").write_bytes(content)
    for old in sorted(folder.glob("vaults-*.json"))[:-KEEP_VERSIONS]:
        old.unlink()


def _swap(part: Path, target: Path) -> None:
    for attempt in range(10):
        try:
            os.replace(part, target)
            return
        except PermissionError:  # Windows: somebody is reading it right now
            if attempt == 9:
                raise
            time.sleep(0.1)


@contextmanager
def _lock():
    lock = paths.data_dir() / "project-list.lock"
    deadline = time.monotonic() + 10
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            break
        except (FileExistsError, PermissionError):
            try:
                if time.time() - lock.stat().st_mtime > 60:  # left behind by a crash
                    lock.unlink()
                    continue
            except OSError:
                pass
            if time.monotonic() > deadline:
                raise RegistryError("The project list is busy")
            time.sleep(0.05)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def free_home(data: dict, building_id: str) -> dict:
    """The first free place in the building, going to a new tower when full. RegistryError for an unknown building."""
    building = next((b for b in data.get("buildings", []) if b["id"] == building_id), None)
    if not building:
        raise RegistryError(f"There is no building called {building_id}")
    taken = {_place(p["home"]) for p in projects(data)}
    tower = 0
    while True:
        for floor in range(1, building["floors"] + 1):
            for side in range(building["sides"]):
                home = {"building": building_id, "tower": tower, "side": side, "floor": floor}
                if _place(home) not in taken:
                    return home
        tower += 1


def add(data: dict, name: str, vault: str, building: str, *, state="active", draft=False,
        status_note=None, folder=None, code=None, github=None, home=None, rooms=None, group=None, symbol=None) -> dict:
    """For use inside edit(). Gives a new id, which is never used again."""
    number = data.get("lastProjectId", 0) + 1
    project = {
        "id": f"p-{number:04d}", "name": name, "state": state, "draft": draft, "vault": vault,
        "status_note": status_note, "folder": folder, "code": code, "github": github,
        "numbers": [], "agents": [], "home": home or free_home(data, building),
    }
    for key, value in (("rooms", rooms), ("group", group), ("symbol", symbol)):
        if value:
            project[key] = value
    data["lastProjectId"] = number
    data.setdefault("projects", []).append(project)
    return project


# --- finding ----------------------------------------------------------------

def project_of_note(data: dict, vault: str, path: str) -> str | None:
    """The project a note belongs to: its own status note, or the closest folder."""
    best, length = None, -1
    for p in projects(data):
        if p["vault"] != vault:
            continue
        if p.get("status_note") == path:
            return p["id"]
        folder = p.get("folder")
        if folder is None:
            continue
        inside = folder == "." or path.startswith(folder + "/")
        size = 0 if folder == "." else len(folder)
        if inside and size > length:
            best, length = p["id"], size
    return best


class Finder:
    """Sees new, renamed and missing folders in PROJECTS. Off until the owner has seen the first list."""

    def __init__(self, db: sqlite3.Connection, clock=time.monotonic):
        self.db, self.clock = db, clock
        self.seen: dict[str, tuple] = {}  # folder -> (how it looks, since when)

    def look(self) -> list[tuple[str, str]]:
        """Returns what happened, as (new | renamed | missing | back, project id)."""
        root = paths.main_dir() / "PROJECTS"
        if not root.is_dir():
            return []  # an unplugged disk must not mark everything as missing
        folders = {}
        with os.scandir(root) as entries:
            for e in entries:
                if e.name[0] not in "._" and e.is_dir(follow_symlinks=False):
                    folders[f"PROJECTS/{e.name}"] = Path(e.path)
        data = load()
        listed = {_top(p["code"]): p for p in projects(data) if _top(p.get("code"))}
        known = dict(self.db.execute("SELECT project, file_id FROM folder_ids").fetchall())
        file_ids = {f: _file_id(path) for f, path in folders.items()}
        gone = {known[p["id"]]: p for f, p in listed.items() if f not in folders and p["id"] in known}

        renamed, new = [], []
        for f in folders:
            if f in listed:
                continue
            if file_ids[f] in gone:
                renamed.append((gone[file_ids[f]]["id"], _top(gone[file_ids[f]]["code"]), f))
            elif self._still(f, folders[f]):
                new.append(f)
        moved = {pid for pid, _, _ in renamed}
        missing = [p["id"] for f, p in listed.items()
                   if f not in folders and p["state"] != "missing" and p["id"] not in moved]
        back = [p["id"] for f, p in listed.items() if f in folders and p["state"] == "missing"]

        happened = []
        if renamed or new or missing or back:
            def change(d):
                happened.clear()
                by_id = {p["id"]: p for p in projects(d)}
                for pid, old, f in renamed:
                    p = by_id[pid]
                    p["code"] = f + p["code"][len(old):]
                    if p["state"] == "missing":
                        p["state"] = p.pop("before_missing", "active")
                    happened.append(("renamed", pid))
                for pid in missing:
                    by_id[pid]["before_missing"] = by_id[pid]["state"]
                    by_id[pid]["state"] = "missing"
                    happened.append(("missing", pid))
                for pid in back:
                    by_id[pid]["state"] = by_id[pid].pop("before_missing", "active")
                    happened.append(("back", pid))
                have = {_top(p["code"]) for p in projects(d) if p.get("code")}
                for f in new:
                    if f not in have:
                        p = add(d, f.split("/")[1], d["hub"], "apps", draft=True, code=f)
                        happened.append(("new", p["id"]))
            data = edit(change)
        for p in projects(data):
            f = _top(p.get("code"))
            if f in file_ids and known.get(p["id"]) != file_ids[f]:
                self.db.execute("INSERT OR REPLACE INTO folder_ids VALUES(?,?)", (p["id"], file_ids[f]))
        return happened

    def _still(self, name: str, folder: Path) -> bool:
        look = []
        for path in [folder, *(p for p in _children(folder) if p.is_dir())]:
            for child in [path, *_children(path)]:
                try:
                    s = child.stat()
                    look.append((str(child), s.st_mtime_ns, s.st_size))
                except OSError:
                    pass
        look = tuple(sorted(look))
        old = self.seen.get(name)
        if not old or old[0] != look:
            self.seen[name] = (look, self.clock())
            return False
        return self.clock() - old[1] >= STILL_SECONDS


def _children(folder: Path) -> list[Path]:
    try:
        return list(folder.iterdir())
    except OSError:
        return []


def _top(code: str | None) -> str | None:
    """PROJECTS/Skyjump/tools -> PROJECTS/Skyjump"""
    parts = (code or "").split("/")
    return "/".join(parts[:2]) if len(parts) > 1 and parts[0] == "PROJECTS" else None


def _file_id(folder: Path) -> str:
    s = folder.stat()
    return f"{s.st_dev}:{s.st_ino}"
