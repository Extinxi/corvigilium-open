"""Ways of working: "I'm doing homework" opens what belongs to it, puts the windows in place and sets sound and Do Not Disturb.

The owner makes one by setting the screen up and saying "save this as homework". "Put it back" gives what was there before.
And "Where was I?": what a project was last about, taken from the record, its own note and its files, never from a model.
"""
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from apps import cards
from models import catalog
from sources import notes, projects

from . import paths, registry, screen

KEY, BEFORE = "ways", "ways.before"
# Used until the owner saves their own under the same name.
READY = {"homework": {"apps": [("Zen", "left"), ("Obsidian", "right")], "notes": ["School/Home.md"], "sound": 25, "still": True},
         "roblox": {"apps": [("Roblox Studio", "maximized")], "notes": [], "sound": None, "still": False},
         "movie": {"apps": [("Zen", "maximized")], "notes": [], "sound": 60, "still": True}}
ALSO = {"homework": ("school", "school work", "schoolwork", "studying", "study"), "roblox": ("roblox studio", "game making", "making games"), "movie": ("movies", "a movie", "film", "a film", "watching a movie")}
MODE = re.compile(r"(?:(?:i'?m|i am) (?:doing|starting|going to (?:do|start|watch)|about to (?:do|start|watch)|watching|working on|making)|(?:let'?s|time to|i want to|i'll) (?:do|start|watch)|(?:start|switch to|go to|turn on|open|use|set up)(?: my| the)?|(?:it'?s )?time for|get (?:everything|the pc|it all|things) ready for)?\s*(?:my |some |a |the )?(?P<x>[\w -]{3,30}?)(?P<tail> (?:time|mode|setup|set-up|set up|way|layout))?(?: now| please)?", re.I)
SAVE = re.compile(r"(?:save (?:this|these windows)|(?:save|keep|remember|store) (?:these windows|(?:this|the|my) (?:setup|layout|set-up|way)|how it is now|how the windows are|everything as it is))(?: (?:setup|layout|way))? (?:as|for|under)(?: my| the| a)? (?P<x>[\w -]{2,30}?)(?: (?:time|mode|setup|layout|way))?", re.I)
BACK = re.compile(r"(?:put (?:it|everything|the windows|things) back(?: (?:how|the way|as) it was| again)?|(?:go )?back to (?:how|the way) it was|end (?:the )?(?P<x>[\w ]{3,30}?) (?:time|mode)|(?:i'?m|i am) (?:done|finished) with (?:my |the )?(?P<y>[\w ]{3,30}))", re.I)
WHERE = re.compile(r"(?:so )?(?:where (?:was i|were we|did i (?:stop|leave off)|did we (?:stop|leave off))|what was i (?:doing|working on)|(?:help me )?(?:pick up|continue|carry on) where (?:i|we) (?:left off|stopped))(?: (?:with|on|in|at)(?: the| my)? (?P<x>.+?))?(?: (?:last time|yesterday|before))?", re.I)
SAFE = {".md", ".txt", ".pdf", ".docx", ".pptx", ".xlsx", ".odt", ".png", ".jpg", ".jpeg", ".webp", ".blend", ".rbxl", ".rbxlx", ".psd", ".ai", ".canvas"}  # opening code could run it
OVER = {"node_modules", "__pycache__", "venv", "build", "dist", "data", "out"}


def saved(db) -> dict:
    """The ways of working the owner has saved, by name."""
    return json.loads(catalog.get(db, KEY) or "{}")


def name_of(db, words: str) -> str | None:
    """The way that is meant. Only a name that is there, so other sentences go on as before."""
    x = re.sub(r"^(?:my|the|a|some) ", "", cards.plain(words))
    x = re.sub(r" (?:time|mode|setup|set up|layout|way)$", "", x)
    for name in [*saved(db), *READY]:
        if x == cards.plain(name) or x in ALSO.get(name, ()):
            return name
    return None


def nearest(db, words: str) -> str:
    """The way that fits "watching a film tonight", or the words as they are. For a sentence that was understood to ask for one."""
    told = f" {cards.plain(words)} "
    return name_of(db, words) or next((n for n in [*saved(db), *READY] if any(f" {cards.plain(w)} " in told for w in (n, *ALSO.get(n, ())))), words)


def asked(db, text: str) -> tuple[str, str] | None:
    """(start, save or back, name) for what can be read without a model."""
    text = text.strip(" .!?")
    if m := SAVE.fullmatch(text):
        return "save", m["x"].strip()
    if m := BACK.fullmatch(text):
        before = json.loads(catalog.get(db, BEFORE) or "null")
        named = m["x"] or m["y"]
        return ("back", "") if before and (not named or name_of(db, named) == before["name"]) else None
    m = MODE.fullmatch(text)
    if m and (m["tail"] or m.start("x") > 0):  # a bare "homework" isn't an order
        bare = re.match(r"(?:start|open|use|turn on|switch to|go to)\b", text, re.I) and not m["tail"]
        name = None if bare else name_of(db, m["x"])  # "open Roblox" is the program
        return ("start", name) if name else None
    return None


def _apps(programs, all_cards, pc) -> list[tuple[dict, int]]:
    """The open windows, front one first, each with its installed program."""
    if not programs.apps:
        programs.refresh()
    mine = {}
    for a in programs.apps:
        for w in programs.system.windows_of(a):
            mine.setdefault(w, a)
    return [(mine[w], w) for w in pc.windows() if w in mine and pc.state(w) != "minimized"]


def save(db, name: str, programs, all_cards, pc, page=lambda window: "") -> str:
    """How it is now: programs, places, the pages and notes in front, sound and Do Not Disturb."""
    name = re.sub(r"^(?:my|the|a) ", "", cards.plain(name))
    name = next((n for n in READY if name in ALSO[n]), name)
    if not name:
        raise ValueError("Give it a name")
    apps, pages, notes_ = [], [], []
    vaults = registry.vault_dirs(registry.load())
    for a, w in _apps(programs, all_cards, pc):
        apps.append({"app": a["name"], "place": pc.place(w)})
        title = programs.system.title(w)
        if a["name"].casefold() == "obsidian":
            parts = title.split(" - ")
            if len(parts) >= 3 and parts[-2] in vaults and (hit := next(iter(vaults[parts[-2]].rglob(f"{' - '.join(parts[:-2])}.md")), None)):
                notes_.append(f"{parts[-2]}/{hit.relative_to(vaults[parts[-2]]).as_posix()}")
        elif not screen.shut("", title) and (address := page(w)).startswith("https://"):
            pages.append(address)
    if not apps:
        raise ValueError("No program is open that I can save")
    level, quiet = pc.volume()
    all_ = saved(db)
    was = all_.get(name)
    all_[name] = {"apps": apps, "pages": pages, "notes": notes_, "sound": level, "still": pc.still()}
    catalog.put(db, KEY, json.dumps(all_, ensure_ascii=False))
    catalog.put(db, KEY + ".last", json.dumps({"name": name, "was": was}, ensure_ascii=False))
    more = [f"{len(pages)} page{'s' * (len(pages) != 1)}"] * bool(pages) + [f"{len(notes_)} note{'s' * (len(notes_) != 1)}"] * bool(notes_)
    return f"Saved as {name}: {', '.join(a['app'] for a in apps)}{', ' + ' and '.join(more) if more else ''}, sound {level}, Do Not Disturb {'on' if all_[name]['still'] else 'off'}. Say \"{name} time\" to get it back"


def unsave(db) -> str:
    """Takes back the last save of a way and says what happened."""
    last = json.loads(catalog.get(db, KEY + ".last") or "null")
    if not last:
        return "There is nothing to undo"
    all_ = saved(db)
    all_.pop(last["name"], None)
    if last["was"]:
        all_[last["name"]] = last["was"]
    catalog.put(db, KEY, json.dumps(all_, ensure_ascii=False))
    catalog.put(db, KEY + ".last", "")
    return f"{last['name']} is as it was before" if last["was"] else f"{last['name']} isn't saved any more"


def start(db, name: str, programs, all_cards, pc, open_page) -> str:
    """Sets up the PC for a way of working, noting how it was so it can be put back. Returns what was done."""
    own = saved(db).get(name)
    way = own or READY[name]
    before = json.loads(catalog.get(db, BEFORE) or "null")
    level, _ = pc.volume()
    there = {w: pc.place(w) for w in pc.windows()}
    if not before:  # from one way straight to another, "put it back" still gives what was there at first
        before = {"sound": level, "still": pc.still(), "opened": [], "windows": [[w, programs.system.title(w), p] for w, p in there.items()]}
    before["name"] = name
    catalog.put(db, BEFORE, json.dumps(before, ensure_ascii=False))
    wanted = [(a["app"], a["place"]) if own else a for a in way["apps"]]
    apps, missing = [], []
    for app, place in wanted:
        found = programs.named(app, all_cards)
        if len(found) != 1:
            missing.append(app)
            continue
        apps.append((found[0], place))
        if not programs.system.windows_of(found[0]):
            programs.system.start(found[0])
            before["opened"].append(found[0]["name"])
    end = time.monotonic() + 20  # they start side by side, so the wait is for the slowest one only
    done = []
    for app, place in reversed(apps):  # the first one last, so it ends in front
        programs.system.wait_for(lambda: programs.system.windows_of(app), max(0.1, end - time.monotonic()))
        windows = programs.system.windows_of(app)
        if not windows:
            missing.append(app["name"])
            continue
        pc.arrange(windows[0], place) if isinstance(place, str) else pc.put(windows[0], place)
        programs.system.to_front(windows[0])
        done.append(app["name"])
    catalog.put(db, BEFORE, json.dumps(before, ensure_ascii=False))
    opened = [p for p in way.get("pages", []) if open_page(p)]
    vaults = registry.vault_dirs(registry.load())
    for n in way["notes"]:
        vault, _, path = n.partition("/")
        if vault in vaults and (vaults[vault] / path).is_file():
            open_note(pc, vault, path)
            opened.append(Path(path).stem)
    if way["sound"] is not None:
        pc.set_volume(way["sound"])
    still = pc.still(way["still"])
    text = f"Ready for {name}: {', '.join(reversed(done)) or 'no program opened'}" + (f", {len(opened)} page{'s' * (len(opened) != 1)} or note{'s' * (len(opened) != 1)}" if opened else "")
    text += (f", sound {way['sound']}" if way["sound"] is not None else "") + (", Do Not Disturb on" if still else "")
    if missing:
        text += f". I couldn't open {', '.join(dict.fromkeys(missing))}"
    if way["still"] and not still:
        text += ". Windows didn't let me turn on Do Not Disturb"
    return text + ". Say \"put it back\" to undo it" + ("" if own else f". To change it, set it up as you like and say \"save this as {name}\"")


def back(db, programs, all_cards, pc) -> str:
    """Puts back how it was before the way: closes what it opened and restores windows and sound. Returns what was done."""
    before = json.loads(catalog.get(db, BEFORE) or "null")
    if not before:
        return "There is nothing to put back"
    catalog.put(db, BEFORE, "")
    left = []
    for name in before["opened"]:
        r = programs.run("close", name, all_cards)
        if not r.ok and "don't see an open window" not in r.say:
            left.append(name)
    for w, title, place in before["windows"]:
        if programs.system.exists(w):
            pc.put(w, place)
    pc.set_volume(before["sound"])
    pc.still(before["still"])
    return "It is back as it was" + (f". Still open: {', '.join(left)}, maybe because of unsaved work" if left else "") + (". Pages I opened are still in the browser" if saved(db).get(before["name"], {}).get("pages") else "")


def open_note(pc, vault: str, path: str) -> None:
    """Opens a note in Obsidian."""
    pc.open_address(f"obsidian://open?vault={quote(vault)}&file={quote(path)}")


# --- Where was I? ---

def _changed(folder: Path, most: int = 3) -> list[Path]:
    """The files that changed last, without what programs write by themselves."""
    found, end = [], time.monotonic() + 2
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in OVER and not d.startswith((".", "_"))]
        for n in names:
            if not n.startswith((".", "~")) and not n.endswith((".log", ".pyc", ".tmp", ".lock")):
                try:
                    found.append((os.stat(os.path.join(root, n)).st_mtime, Path(root) / n))
                except OSError:
                    continue
        if time.monotonic() > end:
            break
    return [p for _, p in sorted(found, reverse=True)[:most]]


def last_project(db) -> dict | None:
    """The one that was worked on last, by its files and its jobs. Paused ones stay silent."""
    data, silent = registry.load(), registry.paused()
    best = []
    for p in registry.projects(data):
        if p["id"] in silent or p["id"] == "p-0001" or p["state"] != "active":
            continue
        files = _changed(paths.main_dir() / p["code"], 1) if p.get("code") else []
        note = registry.vault_dirs(data)[p["vault"]] / p["status_note"] if p.get("status_note") else None
        files += [note] if note and note.is_file() else []
        if files:
            best.append((max(f.stat().st_mtime for f in files), p))
    return max(best, key=lambda x: x[0])[1] if best else None


def where(db, project: dict, pc, open_page=None, show: bool = True) -> str:
    """What was last changed, what is next, and the note, its papers and its page opened again."""
    data = registry.load()
    note = registry.vault_dirs(data)[project["vault"]] / project["status_note"] if project.get("status_note") else None
    folder = paths.main_dir() / project["code"] if project.get("code") else note and note.parent
    files = _changed(folder) if folder and folder.is_dir() else []
    lines, opened = [], []
    if files:
        when_ = datetime.fromtimestamp(files[0].stat().st_mtime)
        lines.append(f"{project['name']}: last changed {when_:%A} {when_.day} {when_:%B} at {when_:%H:%M}, {', '.join(f.name for f in files)}")
    job = db.execute("SELECT goal, state, next_step FROM jobs WHERE project=? ORDER BY id DESC LIMIT 1", (project["id"],)).fetchone()
    if job:
        lines.append(f"The last job: {job['goal'][:120]} ({job['state']})")
    steps = notes.section(notes.read(note), *projects.NEXT) if note and note.is_file() else []
    after = job and job["next_step"] if job and job["state"] in ("paused", "partly", "needs_you") else None
    lines.append(f"Next: {notes.short(steps[0] if steps else after)}" if steps or after else "Its note has no next step")
    if show:
        if note and note.is_file():
            open_note(pc, project["vault"], project["status_note"])
            opened.append(note.stem)
        for f in files:
            if f.suffix.lower() in SAFE and f != note and len(opened) < 3:
                pc.open_path(f)
                opened.append(f.name)
        if folder and not any(f.suffix.lower() in SAFE for f in files):
            pc.open_path(folder)
            opened.append(f"the folder {folder.name}")
    if opened:
        lines.append(f"I opened {', '.join(opened)}")
    return (". ".join(x.rstrip(". ") for x in lines) if lines else f"I find nothing about {project['name']}") + "."
