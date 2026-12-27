"""Makes a vault from nothing: a folder of plain notes that Obsidian can open, with a short explanation of how it is sorted.

The first start makes one when there is none, and "make me an Obsidian vault called Garden" makes another. The names of the folders are only
a beginning. Whoever owns the vault can rename, add and take away, and writes the new way in "How this vault works", which Corvus reads.
Nothing that is there already is changed.
"""
import json
import re
from datetime import date
from pathlib import Path

from . import paths, registry

MAKES = re.compile(r"(?:please )?(?:can you |could you )?(?:make|create|set up|start|build)(?: me| us| yourself)? (?:a |an |another |my |your |your own |its own |our )?(?:own )?(?:new )?(?:obsidian )?vaults?(?: (?:called|named|with the name|for|about) (?P<x>[\w][\w &'-]{0,38}?))?(?: for me)?(?: in obsidian)?(?: please)?", re.I)
PROJECT = re.compile(r"(?:please )?(?:can you |could you )?(?:add|make|create|start)(?: me)? (?:a |another |my )?(?:new )?project(?: called| named|:) (?P<x>[\w\"'][^/\\\\:*?<>|]{0,58}?)(?: (?:in|under|to) (?P<y>[\w][\w &'-]{1,38}))?(?: please)?", re.I)
FOLDERS = {
    "Inbox": "What has no place yet. Corvus puts new notes here and suggests where they belong",
    "Notes": "What you want to know again. One subject in each note, with a name that says what it is",
    "Projects": "One note for each project: what it is, where it stands and what comes next",
    "Memory": "What Corvus knows about you, one line for each fact. You can change or remove a line",
    "Private": "A folder for each topic that must stay on this PC. A local model answers from it, and it is never sent anywhere",
    "Templates": "The beginnings of new notes. The search leaves them out",
}
HOW = """# How this vault works

This is a normal folder with plain text files. Open it in Obsidian with "Open folder as vault", or use any editor.

## Where things go
{rows}

## Five questions for each new thing
1. Would I miss it in a month? If not, don't keep it.
2. Is there a note about it already? Then add to that one.
3. What is it about? One subject in each note.
4. Where does it live? One place for each fact, and links from everywhere else: `[[Name of the note]]`.
5. Is it only for me? Then put `private: true` at its top, or keep it in Private.

## The lines at the top of a note
`type` says what it is, `created` when, and `source` where it came from. They make it possible to trust a note later.

## Make it yours
These folders are only a beginning. Rename them, add your own and take away what you don't use. Write here how you want it.
The inbox and the private folder are named in `vaults.json` beside this vault, so change them there too.
"""
WELCOME = """# {name}

Start here. [[How this vault works]] says where things go.

## What you can say to Corvus
- "Save this as a note: ..."
- "What did I write about ...?"
- "Add a project called ... in Work"
- "Make a private topic called ..."
"""
TEMPLATE = "---\ntype: note\ncreated: {{date}}\nsource: \n---\n# {{title}}\n\n"
EYE = "M2 12 C6 5 18 5 22 12 C18 19 6 19 2 12 Z M12 9 A3 3 0 1 0 12 15 A3 3 0 1 0 12 9"
SHAPES = {"home": EYE, "work": "M4 13 H11 V20 H4 Z M13 13 H20 V20 H13 Z M8.5 4 H15.5 V11 H8.5 Z", "personal": "M5 19 C5 9 11 5 20 4 C19 13 15 19 5 19 Z M5 19 L13 11"}


def _name(text: str) -> str:
    name = " ".join(text.split()).strip(" .-'")
    if not re.fullmatch(r"[\w][\w &'-]{0,38}", name) or re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)", name, re.I):
        raise ValueError("Give it a short name with letters and numbers")
    return name[0].upper() + name[1:]


def _put(path: Path, text: str) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def fill(folder: Path, name: str) -> None:
    """The folders and the first notes of one vault."""
    if folder.exists() and any(folder.iterdir()):
        raise ValueError(f"There is a folder called {folder.name} already, with something in it")
    for part in FOLDERS:
        (folder / part).mkdir(parents=True, exist_ok=True)
    top = f"---\ntype: guide\ncreated: {date.today()}\nsource: made by Corvigilium\n---\n"
    _put(folder / "Home.md", top + WELCOME.format(name=name))
    _put(folder / "How this vault works.md", top + HOW.format(rows="\n".join(f"- **{k}**: {v}." for k, v in FOLDERS.items())))
    _put(folder / "Templates/Note.md", TEMPLATE)
    _put(folder / ".obsidian/app.json", json.dumps({"newFileLocation": "folder", "newFileFolderPath": "Inbox", "alwaysUpdateLinks": True}, indent=2) + "\n")
    _put(folder / ".obsidian/templates.json", json.dumps({"folder": "Templates"}) + "\n")


def add(name: str) -> Path:
    """One more vault, beside the others and in the list."""
    name = _name(name)
    data = registry.load()
    folder = registry.file().parent / name
    if name.casefold() in {v["name"].casefold() for v in data["vaults"]}:
        raise ValueError(f"There is a vault called {name} already")
    fill(folder, name)
    registry.edit(lambda d: d["vaults"].append({"name": name, "folder": name, "home": "Home", "inbox": "Inbox", "private": "Private"}))
    return folder


def first(main: Path, name: str = "My notes") -> Path:
    """The main folder for someone who has none: one vault, a list with two empty subjects, and a place for code."""
    top = main / "VAULTS"
    if (top / "vaults.json").exists():
        raise ValueError(f"There is a list of vaults in {top} already")
    fill(top / name, name)
    (main / "PROJECTS").mkdir(exist_ok=True)
    for shape, lines in SHAPES.items():
        _put(top / name / f"Templates/symbols/{shape}.svg", f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="{lines}"/></svg>\n')
    symbol = (name + "/Templates/symbols/{}.svg").format
    data = {"about": "The one list of vaults, subjects, groups and projects. Change the names as you like.", "hub": name,
            "vaults": [{"name": name, "folder": name, "home": "Home", "inbox": "Inbox", "private": "Private", "symbol": symbol("home")}],
            "buildings": [{"id": i, "name": n, "about": a, "floors": 8, "sides": 2, "symbol": symbol(s)} for i, n, a, s in (
                ("corvus", "Corvigilium", "The app itself and its notes", "home"), ("work", "Work", "Put your own kind of project here", "work"), ("personal", "Personal", "And another kind here", "personal"))],
            "groups": [], "projects": [], "lastProjectId": 0}
    registry.add(data, "Corvus", name, "corvus", folder=".", symbol=symbol("home"))
    registry.check(data)
    _put(top / "vaults.json", json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return top / name


def when_missing() -> Path | None:
    """Before the app opens. Makes the first vault in Documents when no main folder is known, and says where it is."""
    try:
        paths.main_dir()
        return None
    except FileNotFoundError:
        pass
    main = paths.documents() / "Corvigilium"
    made = None if (main / "VAULTS/vaults.json").exists() else first(main)
    (paths.data_dir() / "settings.json").write_text(json.dumps({"main": str(main)}, indent=2), encoding="utf-8")
    return made


def project(name: str, building: dict) -> dict:
    """A new project in the list, with a note of its own in the hub."""
    data = registry.load()
    name = _name(name.strip("\"'"))
    if name.casefold() in {p["name"].casefold() for p in registry.projects(data)}:
        raise ValueError(f"There is a project called {name} already")
    hub = next(v for v in data["vaults"] if v["name"] == data["hub"])
    place = f"{hub.get('projects', 'Projects')}/{name}.md"
    note = registry.file().parent / hub["folder"] / place
    if note.exists():
        raise ValueError(f"There is a note called {name} already, in {hub.get('projects', 'Projects')}")
    made = {}
    registry.edit(lambda d: made.update(registry.add(d, name, d["hub"], building["id"], status_note=place)))
    _put(note, f"---\ntype: project\nstatus: active\ncreated: {date.today()}\nupdated: {date.today()}\nsource: made by Corvus\n---\n# {name}\n\n## Next steps\n")
    return made


class Starter:
    """A part of Corvus (core/route.py)."""

    def _new_project(self, text):
        """The reply when a new project was asked for by name, or None."""
        from .route import Reply
        m = PROJECT.fullmatch(text.strip().rstrip(".!?"))
        if not m or m["x"].split()[0].casefold() in ("to", "for", "note", "notes", "plan", "folder", "file", "with", "that", "about", "and"):
            return None
        data, wanted = registry.load(), m["y"]
        places = [b for b in data["buildings"] if b["id"] != "corvus"]
        there = next((b for b in registry.levels(data, wanted) if b in places), None) if wanted else places[0] if len(places) == 1 else None
        if not there:
            names = ", ".join(b["name"] for b in places)
            return Reply(f"Which subject does it belong to: {names}? Say: add a project called {m['x']} in {places[0]['name'] if places else 'Work'}")
        try:
            p = project(m["x"], there)
        except (ValueError, OSError) as e:
            return Reply(f"I couldn't add it. {e}", ok=False)
        return Reply(f"The project {p['name']} is added under {there['name']}, with a note of its own: {p['status_note']}", made=True)

    def _vault(self, text):
        """The reply when a new vault was asked for, or None."""
        from .route import Reply
        m = MAKES.fullmatch(text.strip().rstrip(".!?"))
        if not m:
            return None
        if not m["x"]:
            return Reply("What shall the vault be called? Say: make a vault called, and then the name")
        try:
            folder = add(m["x"])
        except (ValueError, OSError) as e:
            return Reply(f"I couldn't make it. {e}", ok=False)
        return Reply(f"The vault {folder.name} is made, with folders for {', '.join(list(FOLDERS)[:-1])} and a note that says how it is sorted. It is in {folder}. In Obsidian, choose \"Open folder as vault\" to see it", made=True)
