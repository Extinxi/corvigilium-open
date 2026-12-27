"""What an agent can do, as tools. The guard decides every call here, whichever model makes it.

An agent only sees the tools its row in agents/access.json has room for, but the row itself is
checked again for each call. The tools are the same for Claude and for a local model.
"""
import difflib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import uuid
from collections.abc import Callable
from pathlib import Path

from models.claude import Tool

from . import guard, index, jobs, own, paths, private, registry
from .guard import Action, Scope

LONG = 24_000    # characters of a file in one answer
BIG = 2_000_000  # bytes. Larger files aren't notes or code
WRITES = re.compile(r"\b(?:write|edit|text file|a note|a list|a file|fill in|correct|fix|skriv|rett)\b", re.I)
TEXTS = {".txt", ".md", ".csv", ".json", ".html", ".css", ".xml", ".yaml", ".yml", ".ini", ".log"}
DELETES = re.compile(r"\b(?:delete|remove|trash|throw|get rid|recycle|erase|slett|fjern|kast)", re.I)
KEPT = 200_000_000  # bytes. A larger file is only in the Recycle Bin
GONE = "gone"  # instead of a checksum, for a file that went to the Recycle Bin
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv"}


class NeedsYou(RuntimeError):
    """The job must wait for a yes."""


class Finished(RuntimeError):
    """The agent gave its answer."""


class Hands:
    """`run_boxed(words, folder, seconds)` starts a program that can only reach a copy of that folder. Without it nothing is started."""

    def __init__(self, db: sqlite3.Connection, job: dict, scope: Scope = Scope(), *,
                 run_boxed: Callable[[list[str], Path, float], tuple[str, dict]] | None = None, recycle: Callable[[Path], None] | None = None):
        self.db, self.job, self.scope, self.run_boxed, self.recycle = db, job, scope, run_boxed, recycle
        self.agent, self.project = job["agent"], job["project"]
        self.long = 8000 if jobs.is_local(job.get("model", "")) else LONG  # a local model remembers less, and must know where to go on
        self.answer: str | None = None
        self.whole = False
        self.changed: list[str] = []
        self.looked = 0                # how many times it really read, searched, ran or fetched something
        self.asked: str | None = None  # the question that must be answered first

    # --- asking the guard ---

    def allowed(self, kind: str, target: str = "", *arguments: str) -> guard.Decision:
        action = Action(kind, self.agent, self.project, target, arguments)
        d = guard.decide(action, self.scope)
        self.keep_private(kind, d)
        if d.verdict in ("ask", "click"):
            mark = guard.fingerprint(action, d)
            old = self.db.execute("SELECT * FROM asks WHERE job=? AND action_hash=? ORDER BY id DESC LIMIT 1",
                                  (self.job["id"], mark)).fetchone()
            if old and old["answer"] == "no":
                raise PermissionError("The owner said no to this")
            if old and old["answer"] == "yes":
                used = guard.use_yes(self.db, old["id"], action, self.scope)
                if used.verdict == "allow":
                    return used
            if not old or old["answer"]:
                guard.ask(self.db, action, d, f"{self.agent.capitalize()} wants to {kind.replace('_', ' ')} {target}. {d.why}. Yes?", self.job["id"])
            self.asked = f"Wait for the answer about: {kind} {target}"
            raise NeedsYou(self.asked)
        if d.verdict != "allow":
            raise PermissionError(d.why)
        return d

    def keep_private(self, kind, decision):
        """What the owner marked private is never read by Claude, nor by a program whose output Claude reads."""
        if not str(self.job.get("model") or "").startswith("claude:"):
            return
        if kind == "read" and decision.path and private.closed(self.db, decision.path):
            raise PermissionError("The owner marked it private, so Claude can't read it. A local model can")
        if kind == "program" and self.home() and private.holds(self.db, self.home()):
            raise PermissionError("Something in this project is marked private, so no program runs in it for Claude")

    def _place(self, path: str) -> str:
        """A short path counts from the project's own folder, or the main folder for vaults."""
        path = path.strip().strip('"')
        if os.path.isabs(path):
            return path
        first, _, rest = path.replace("\\", "/").partition("/")
        if self.agent == "helper":
            own = {n.casefold(): p for n, p in paths.personal().items()}
            if first.casefold() not in own:
                raise ValueError(f"Begin with one of {', '.join(paths.personal())}")
            return str(own[first.casefold()] / rest)
        base = paths.main_dir() if first in ("VAULTS", "PROJECTS") else self.home() or paths.main_dir()
        return str(base / path)

    def _name(self, path: Path) -> str:
        """A path as the agent can use it again in the next call, whichever folder it asked about."""
        roots = [(f"{n}/", p) for n, p in paths.personal().items()] if self.agent == "helper" else [("", self.home()), ("", paths.main_dir())]
        for before, root in roots:
            root = root and Path(os.path.realpath(root))
            if root and path.is_relative_to(root):
                short = path.relative_to(root).as_posix()
                if before or root != Path(os.path.realpath(paths.main_dir())) or short.split("/")[0] in ("VAULTS", "PROJECTS"):
                    return before + short
        return str(path)

    def home(self) -> Path | None:
        """The folder of the job's project: its code, or else its part of a vault."""
        if self.scope.copy:
            return Path(self.scope.copy)
        data = registry.load()
        p = next((p for p in registry.projects(data) if p["id"] == self.project), None)
        if p and p.get("code"):
            return paths.main_dir() / p["code"]
        if p and p.get("folder"):
            return registry.vault_dirs(data)[p["vault"]] / p["folder"]
        return None

    # --- the tools ---

    def list_files(self, folder: str = "") -> str:
        root = Path(self.allowed("read", self._place(folder or ".")).path)
        if not root.is_dir():
            return "That isn't a folder"
        found = []
        for at, folders, files in os.walk(root):  # doesn't follow links
            folders[:] = sorted(f for f in folders if f not in SKIP)
            here = Path(at)
            for f in sorted(files):
                if len(found) >= 400:
                    return "\n".join(found) + "\n(There is more. Ask for a smaller folder.)"
                found.append(self._name(here / f))
        return "\n".join(found) or "It is empty"

    def search_files(self, words: str, folder: str = "") -> str:
        """Every line with these words, in the text files of a folder. Each file that has a hit is asked about before it is shown."""
        root = Path(self.allowed("read", self._place(folder or ".")).path)
        wanted = words.strip().casefold()
        if not wanted:
            return "Say what to search for"
        if not root.is_dir() and not root.is_file():
            return "There is no such folder. Leave it empty to search everywhere"
        found = []
        for at, folders, files in os.walk(root) if root.is_dir() else [(root.parent, [], [root.name])]:
            folders[:] = sorted(f for f in folders if f not in SKIP)
            for f in sorted(files):
                path = Path(at) / f
                try:
                    hits = [(n, line) for n, line in enumerate(self._text(path).splitlines(), 1) if wanted in line.casefold()]
                except (OSError, ValueError):  # a picture, or too big
                    continue
                if not hits or guard.decide(Action("read", self.agent, self.project, str(path)), self.scope).verdict != "allow":
                    continue
                if str(self.job.get("model") or "").startswith("claude:") and private.closed(self.db, path):
                    continue
                name = self._name(path)
                for n, line in hits[:12]:
                    here = max(0, line.casefold().find(wanted) - 80)  # a packed file can have everything on one line
                    found.append(f"{name}, line {n}: {line[here:here + 220].strip()}")
                if len(found) >= 60:
                    return "\n".join(found[:60]) + "\n(There is more. Use more exact words or a smaller folder.)"
        return "\n".join(found) or "Nothing has those words. Try one shorter word"

    def read_file(self, path: str, from_line: str = "1") -> str:
        d = self.allowed("read", self._place(path))
        text = self._text(Path(d.path))
        lines = text.splitlines()
        start = max(1, int(from_line)) if from_line.strip().isdigit() else 1
        part = "\n".join(lines[start - 1:])
        cut = part[:self.long]
        more = f"\n(Cut off. Go on from line {start + cut.count(chr(10))}.)" if len(part) > self.long else ""
        return (cut or "(Nothing there)") + more

    def write_file(self, path: str, text: str) -> str:
        d = self.allowed("write", self._place(path), text)
        there = Path(d.path)
        if self.agent == "helper" and there.suffix.lower() not in TEXTS:
            return "Nothing was saved. Only text files can be written here. To put a file somewhere else, move it"
        # In a trial a local model replaced a whole style file with the four lines it wanted to add.
        if there.is_file() and jobs.is_local(self.job.get("model", "")):
            before = [x.strip() for x in self._text(there).splitlines() if x.strip()]
            kept = set(x.strip() for x in text.splitlines())
            if len(before) > 15 and sum(x in kept for x in before) < len(before) * 0.6:
                return f"Nothing was saved: that file has {len(before)} lines, and most of them would be lost. Use edit_file to change or add something"
        self._save(there, text)
        return "Saved"

    def edit_file(self, path: str, old: str, new: str) -> str:
        place = self._place(path)
        read = self.allowed("read", place)
        whole = self._text(Path(read.path))
        if not old:
            return "Say which text to change"
        if not whole.count(old):
            first = next((x.strip() for x in old.splitlines() if x.strip()), "")
            lines = whole.splitlines()
            near = difflib.get_close_matches(first, [x.strip() for x in lines], 1, 0.5)
            n = next((i for i, x in enumerate(lines) if near and x.strip() == near[0]), None)
            return "That text isn't in the file, so nothing changed. Copy it exactly" + (
                f". The nearest is from line {n + 1}:\n" + "\n".join(lines[max(0, n - 1):n + 4])[:1500] if n is not None else ". Read the file first")
        if whole.count(old) != 1:
            return f"That text is there {whole.count(old)} times. It must be there exactly once"
        text = whole.replace(old, new)
        d = self.allowed("write", place, text)
        self._save(Path(d.path), text)
        return "Changed"

    def delete_file(self, path: str) -> str:
        d = self.allowed("delete", self._place(path))
        target = Path(d.path)
        if not self.recycle:
            return "The Recycle Bin can't be used here, so nothing is deleted"
        if not target.is_file():
            return "Only single files can be deleted"
        self.bin(target)
        return "It is in the Recycle Bin"

    def bin(self, path: Path) -> None:
        """To the Recycle Bin, with a copy beside the job's other old versions, so "undo" can bring it back by itself."""
        if not self.recycle:
            raise OSError("The Recycle Bin can't be used here, so nothing is deleted")
        kept = paths.data_dir() / "before" / str(self.job["id"])
        kept.mkdir(parents=True, exist_ok=True)
        names = kept / "files.txt"
        known = names.read_text(encoding="utf-8").splitlines() if names.exists() else []
        if str(path) not in known and path.stat().st_size <= KEPT:
            shutil.copyfile(path, kept / f"{len(known) + 1}.old")
            (kept / f"{len(known) + 1}.sum").write_text(GONE)
            with open(names, "a", encoding="utf-8", newline="\n") as f:
                f.write(f"{path}\n")
        elif str(path) in known:  # it was changed first and is gone now
            (kept / f"{known.index(str(path)) + 1}.sum").write_text(GONE)
        self.recycle(path)
        if path.exists():
            raise OSError("Windows didn't let it go to the Recycle Bin")
        self.changed.append(str(path))

    def move_file(self, path: str, to: str) -> str:
        """Moves or renames one file. It never lands on top of another, and keeps its ending."""
        old = Path(self.allowed("delete", self._place(path)).path)
        if not old.is_file():
            return "Only single files can be moved, and there is no such file"
        first, into = (x.strip().strip('"').replace("\\", "/").split("/")[0].casefold() for x in (path, to))
        if self.agent == "helper" and into != first and into in {n.casefold() for n in paths.personal()} and into not in self.job["goal"].casefold():
            return f"Keep it inside {path.replace(chr(92), '/').split('/')[0]}. The order doesn't name {to.replace(chr(92), '/').split('/')[0]}"
        to = self._place(to)
        guard.real(to)  # before anything looks at it: only looking at a network path sends the sign-in to that PC
        new = Path(self.allowed("write", str(Path(to) / old.name) if os.path.isdir(to) else to, guard.MOVED, path).path)
        if new.suffix.lower() != old.suffix.lower():
            return f"It must keep its ending, {old.suffix or 'which is none'}. Give the whole new name"
        if new.exists():
            return "There is a file with that name already, so nothing was moved"
        kept = paths.data_dir() / "before" / str(self.job["id"])
        kept.mkdir(parents=True, exist_ok=True)
        with open(kept / "moves.txt", "a", encoding="utf-8", newline="\n") as f:  # first, so that no move is ever unknown
            f.write(json.dumps([str(old), str(new)]) + "\n")
        new.parent.mkdir(parents=True, exist_ok=True)
        os.rename(old, new)
        self.changed.append(str(new))
        return "Moved"

    def move_files(self, paths: str, to: str) -> str:
        names = [p.strip() for p in re.split(r"[\n|]", paths) if p.strip()][:200]
        if not names:
            return "Say which files"
        told = []
        for name in names:
            try:
                told.append((name, self.move_file(name, f"{to.rstrip('/')}/{name.replace(chr(92), '/').rsplit('/', 1)[-1]}")))
            except (PermissionError, OSError, ValueError) as e:
                told.append((name, str(e)))
        wrong = [f"{n}: {r}" for n, r in told if r != "Moved"]
        return f"Moved {len(told) - len(wrong)} of {len(told)} files" + ("\nNot moved:\n" + "\n".join(wrong[:40]) if wrong else "")

    def search_notes(self, words: str) -> str:
        hits = index.search(self.db, words, 10)
        folders = registry.vault_dirs(registry.load())
        lines = []
        for h in hits:
            path = folders[h["vault"]] / h["path"]
            if guard.decide(Action("read", self.agent, self.project, str(path)), self.scope).verdict == "allow" and not (str(self.job.get("model") or "").startswith("claude:") and private.closed(self.db, path)):
                lines.append(f"{path.relative_to(paths.main_dir()).as_posix()}: {' '.join(h['part'].split())}")
        return "\n".join(lines) or "No notes found"

    def run_program(self, command: str) -> str:
        """No shell reads this, so `;`, `|` and `>` are only letters."""
        words = split(command)
        if not words:
            return "Say what to run"
        self.allowed("program", words[0], *words[1:])
        folder = self.home()
        if not self.run_boxed or not folder:
            return "Programs can't be run safely here, so it wasn't started"
        text, changed = self.run_boxed(words, folder, 300)
        kept, refused = [], []
        if "project" in guard.access()["agents"][self.agent]["writes"]:
            for name, content in changed.items():
                try:
                    d = self.allowed("write", str(folder / name), hashlib.sha256(content).hexdigest())
                    self._store(Path(d.path), content)
                    kept.append(name)
                except (PermissionError, NeedsYou):
                    refused.append(name)
        end = (f"\nFiles it changed: {', '.join(kept[:40])}" if kept else "") + (f"\nChanges that aren't allowed: {', '.join(refused[:40])}" if refused else "")
        return text[-LONG:] + end

    def changes(self) -> str:
        """What this job changed in the files so far, line by line."""
        kept = paths.data_dir() / "before" / str(self.job["id"])
        names, moves = kept / "files.txt", kept / "moves.txt"
        parts = []
        if moves.exists():
            pairs = [map(Path, json.loads(x)) for x in moves.read_text(encoding="utf-8").splitlines()]
            parts.append("Moved:\n" + "\n".join(f"{self._name(a)} -> {self._name(b)}" for a, b in pairs))
        for n, name in enumerate(names.read_text(encoding="utf-8").splitlines() if names.exists() else [], 1):
            old, path = kept / f"{n}.old", Path(name)
            try:
                a, b = ([] if not p.is_file() else self._text(p).splitlines() for p in (old, path))
            except (OSError, ValueError):
                continue
            lines = [x[:300] for x in difflib.unified_diff(a, b, lineterm="", n=2)][2:]
            if lines:
                parts.append(f"{self._name(path)}{'' if a else ' (new)'}:\n" + "\n".join(lines))
        return "\n\n".join(parts)

    def proof(self) -> str:
        """What there is to show for the job, looked at on the disk now. Empty when there is nothing, whatever the agent says."""
        if not {"project", "vaults", "personal"} & set(guard.access()["agents"][self.agent]["writes"]):
            return f"It looked at {self.looked} thing{'s' * (self.looked != 1)}" if self.looked else ""
        kept, seen = paths.data_dir() / "before" / str(self.job["id"]), []
        names, moves = kept / "files.txt", kept / "moves.txt"
        for n, name in enumerate(names.read_text(encoding="utf-8").splitlines() if names.exists() else [], 1):
            old, path = kept / f"{n}.old", Path(name)
            before, after = (p.read_bytes() if p.is_file() else None for p in (old, path))
            if before != after:
                seen.append(f"{self._name(path)} is {'gone' if after is None else 'changed' if before is not None else 'there'}")
        for line in moves.read_text(encoding="utf-8").splitlines() if moves.exists() else []:
            old, new = map(Path, json.loads(line))
            if new.is_file() and not old.exists():
                seen.append(f"{self._name(new)} is there")
        return "; ".join(seen[:50])

    def finish(self, answer: str, done: str = "yes") -> str:
        self.answer, self.whole = answer.strip() or "No answer was given", done.strip().lower() in ("yes", "true", "done")
        raise Finished(self.answer)

    def tools(self) -> list[Tool]:
        row = guard.access()["agents"][self.agent]
        path = "Path from the project's folder, or one that starts with VAULTS/ or PROJECTS/"
        if self.agent == "helper":
            path = f"Path that begins with {', '.join(paths.personal())}"
        made = []
        if set(row["reads"]) - {"job"}:
            made += [Tool("list_files", "Lists the files in a folder.", {"folder": path + ". Empty is the project's folder"}, self.list_files, ()),
                     Tool("read_file", "Reads a text file.", {"path": path, "from_line": "The first line to read"}, self.read_file, ("path",)),
                     Tool("search_files", "Finds every line with these words in the files. The quickest way to find where something is.",
                          {"words": "One word or a piece of code, such as a name or a text on the screen", "folder": path + ". A folder or one file. Empty is everything"},
                          self.search_files, ("words",))]
        if {"vaults", "everything"} & set(row["reads"]):
            made.append(Tool("search_notes", "Searches the owner's notes. They are mostly in English.", {"words": "One to four words"}, self.search_notes))
        if {"project", "vaults", "personal"} & set(row["writes"]):
            made += [Tool("write_file", "Makes a file, or replaces all of it.", {"path": path, "text": "The whole content"}, self.write_file),
                     Tool("edit_file", "Changes one piece of text in a file.",
                          {"path": path, "old": "Text that is there exactly once", "new": "What it should be"}, self.edit_file),
                     Tool("delete_file", "Puts one file in the Recycle Bin.", {"path": path}, self.delete_file)]
        if self.agent == "helper":
            # Only what the order says. With write_file in reach, a local model "sorted" by making empty files with the right names.
            goal = self.job.get("goal", "")
            made = [t for t in made if (t.name != "delete_file" or DELETES.search(goal)) and (t.name not in ("write_file", "edit_file") or WRITES.search(goal))]
            made.append(Tool("move_files", "Moves several files into one folder. The folder is made if it isn't there. The way to sort.",
                             {"paths": "The files' paths, one on each line", "to": "The folder's path"}, self.move_files))
            made.append(Tool("move_file", "Moves or renames one file. Folders that aren't there are made.", {"path": path, "to": "The new path, with the file's name"}, self.move_file))
        if row["programs"] in ("yes", "tests") and self.run_boxed:
            made.append(Tool("run_program", "Runs one program in the project's folder and gives back what it wrote. It has no internet and no shell, and works in a copy: what it changes is saved, what it deletes isn't deleted.",
                             {"command": "The program and its arguments"}, self.run_program))
        made.append(Tool("finish", "Ends the job. Always end with this.",
                         {"answer": "What you did or found, the proof, and what is left. Short and plain",
                          "done": "yes, or no if something the card asks for is missing"}, self.finish))
        return made

    # --- files ---

    def _text(self, path: Path) -> str:
        if not path.is_file():
            raise FileNotFoundError("There is no such file")
        if path.stat().st_size > BIG:
            raise ValueError("The file is too big to read")
        content = path.read_bytes()
        if b"\0" in content[:8000]:
            raise ValueError("It isn't a text file")
        with open(path, encoding="utf-8", newline="") as f:
            return f.read().replace("\r\n", "\n")

    def _save(self, path: Path, text: str) -> None:
        """Keeps the file's own line ends."""
        lines = "\r\n" if path.is_file() and b"\r\n" in path.read_bytes() else "\n"
        self._store(path, text.replace("\r\n", "\n").replace("\n", lines).encode("utf-8"))

    def _store(self, path: Path, content: bytes) -> None:
        """Keeps the version from before the job, and never leaves half a file."""
        old = path.read_bytes() if path.is_file() else None
        kept = paths.data_dir() / "before" / str(self.job["id"])
        kept.mkdir(parents=True, exist_ok=True)
        names = kept / "files.txt"
        known = names.read_text(encoding="utf-8").splitlines() if names.exists() else []
        if str(path) not in known:
            known.append(str(path))
            if old is not None:
                (kept / f"{len(known)}.old").write_bytes(old)
            with open(names, "a", encoding="utf-8", newline="\n") as f:
                f.write(f"{path}\n")
        path.parent.mkdir(parents=True, exist_ok=True)
        (kept / f"{known.index(str(path)) + 1}.sum").write_text(hashlib.sha256(content).hexdigest())
        _swap(path, content)
        if str(path) not in self.changed:
            self.changed.append(str(path))


def split(command: str) -> list[str]:
    """Words, with "quotes" around the ones that hold spaces. A backslash is only a backslash, as in Windows paths."""
    words, word, inside, begun = [], "", False, False
    for c in command.strip():
        if c == '"':
            inside, begun = not inside, True
        elif c.isspace() and not inside:
            if begun or word:
                words.append(word)
            word, begun = "", False
        else:
            word += c
    if inside:
        raise ValueError("A quote is missing")
    return words + [word] if begun or word else words


def _swap(path: Path, content: bytes) -> None:
    part = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.part")
    try:
        part.write_bytes(content)
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def can_undo(number: int) -> bool:
    """Whether the changes of job `number` can still be taken back."""
    if own.place(number).is_dir():
        return own.went_in(number)
    return (paths.data_dir() / "before" / str(number) / "files.txt").exists() or (paths.data_dir() / "before" / str(number) / "moves.txt").exists()


def undo(db: sqlite3.Connection, number: int, recycle: Callable[[Path], None]) -> dict:
    """Puts back every file a job wrote, and files it made go to the Recycle Bin.

    A file that was changed again after the job is left alone and named in `left`.
    """
    if number > 0 and jobs.get(db, number)["state"] in jobs.OPEN:  # below zero is something done in the talk
        raise ValueError("Stop the job first")
    if own.place(number).is_dir():
        own.undo(number)
        return {"back": ["Corvigilium"], "left": []}
    kept = paths.data_dir() / "before" / str(number)
    names = kept / "files.txt"
    result = {"back": [], "left": []}
    moves = kept / "moves.txt"
    if moves.exists():
        for line in reversed(moves.read_text(encoding="utf-8").splitlines()):
            old, new = map(Path, json.loads(line))
            if new.is_file() and not old.exists():
                old.parent.mkdir(parents=True, exist_ok=True)
                os.rename(new, old)
                result["back"].append(str(old))
            elif not old.exists():  # when the old one is there, the move never happened
                result["left"].append(str(new))
        moves.rename(kept / "moves undone.txt")
    if not names.exists():
        return result
    for n, name in enumerate(names.read_text(encoding="utf-8").splitlines(), 1):
        path, old = Path(name), kept / f"{n}.old"
        if not path.exists() and old.exists() and (kept / f"{n}.sum").read_text() == GONE:
            path.parent.mkdir(parents=True, exist_ok=True)
            _swap(path, old.read_bytes())
            result["back"].append(name)
            continue
        same = path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == (kept / f"{n}.sum").read_text()
        if not same:
            result["left"].append(name)
            continue
        if old.exists():
            _swap(path, old.read_bytes())
        else:
            recycle(path)
        result["back"].append(name)
    names.rename(kept / "undone.txt")
    return result
