"""Private topics: notes about one side of life that stay on this PC, such as money, a hobby or a plan for the week.

Each topic is a folder of notes in the hub vault. A note says on top which words it is about (`asks`), so a question with one of them
is answered from the whole note, by a local model. Nothing here goes to Claude, to Git or to a public copy. What is logged goes in the
topic's Log.md, one line a time, so any editor can correct it.
"""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from . import private, registry

ROOM = 14_000   # letters of notes that a model gets
LOG, LATER = "Log.md", "Added later.md"
_OWN = re.compile(r"\b(?:i|i'm|i've|my|me|mine|today|tonight|tomorrow|yesterday|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|this week|next)\b", re.I)
LOGS = re.compile(r"(?:please )?(?:log|track|note down)(?: that)?[:,]? (?:my |i did |i weigh )?(?P<x>.*\d.*)|i (?:now )?(?P<w>weigh) (?P<y>\d+(?:[.,]\d+)? ?\w*)(?: (?:now|today))?", re.I)
ADDS = re.compile(r"(?:please )?(?:add|save|put|keep) (?:(?:this|that|these|those|it)(?: \w+){0,2} )?(?:to|in|into|under|with) (?:my |the )?(?P<t>[\w -]{2,30}?)(?: (?:notes?|information|info|topic))?(?:[:,] ?(?P<x>.+))?", re.I | re.S)
NEW = re.compile(r"(?:please )?(?:make|create|start|add)(?: me)? (?:a |an |another )?(?:new )?private topic(?: (?:called|named|about|for))? (?P<x>[\w][\w &-]{1,29})", re.I)
LIST = re.compile(r"(?:what|which|show|list)(?: me)?(?: are)?(?: my| the)? private topics(?: do i have| are there)?", re.I)
_ENTRY = re.compile(r"^- (\d{4}-\d\d-\d\d) \| (.+?) \| (.+)$", re.M)


def folder() -> Path:
    """Where the topics are: the hub's `private` in vaults.json, or else its folder Private."""
    data = registry.load()
    hub = next(v for v in data["vaults"] if v["name"] == data["hub"])
    return registry.vault_dirs(data)[hub["name"]] / hub.get("private", "Private")


def _split(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n?", text, re.S)
    try:
        top = yaml.safe_load(m[1]) if m else {}
    except yaml.YAMLError:
        top = {}
    return top if isinstance(top, dict) else {}, text[m.end():] if m else text


def every() -> dict[str, dict[str, dict]]:
    """{topic: {file name: {asks, text, path}}}. A note that can't be read is left out."""
    try:
        places = sorted(p for p in folder().iterdir() if p.is_dir() and not p.name.startswith("."))
    except (OSError, StopIteration, KeyError, ValueError):
        return {}
    found = {}
    for place in places:
        notes = {}
        for p in sorted(place.glob("*.md")):
            try:
                top, text = _split(p)
            except OSError:
                continue
            asks = top.get("asks") or []
            notes[p.name] = {"asks": [str(a) for a in (asks if isinstance(asks, list) else [asks])], "text": text.strip(), "path": p}
        found[place.name] = notes
    return found


def _says(words: str, text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(words.casefold())}(?:s|es)?(?!\w)", text.casefold()))


def about(text: str, topics: dict | None = None) -> tuple[str, list[str]] | None:
    """(topic, the notes it is about), or None. A question about oneself or a day, so "the best violin shop in Oslo" is no private matter."""
    if not _OWN.search(text):
        return None
    best = None
    for topic, notes in (every() if topics is None else topics).items():
        hits = {name: sum(len(a) for a in n["asks"] if _says(a, text)) for name, n in notes.items()}
        score = sum(hits.values()) + (len(topic) if _says(topic, text) else 0)
        if score and (not best or score > best[0]):
            best = score, topic, [name for name, points in hits.items() if points] or list(notes)
    return best and best[1:]


def for_model(topic: str, names: list[str], now: datetime | None = None, topics: dict | None = None) -> str:
    """The chosen notes, whole as long as there is room. A log gives its newest lines."""
    now = now or datetime.now()
    notes, left, parts = (topics or every())[topic], ROOM, [f"Today is {now:%A} {now:%Y-%m-%d}, and tomorrow is {now + timedelta(1):%A}. These are the notes that answer the question, written out here, so there is no file to look for. Answer only from them, and say it plainly when they don't have the answer."]
    for name in names:
        text = notes[name]["text"]
        text = text if len(text) <= left else "[...]\n" + text[-left:] if name == LOG else text[:left] + "\n[...]"
        parts.append(f"## the owner's own note \"{name[:-3]}\"\n{text}")
        left -= len(text)
        if left < 200:
            break
    return "\n\n".join(parts)


# --- writing ---

def _top(asks: list[str]) -> str:
    day = f"{date.today():%Y-%m-%d}"
    return f"---\ntype: private\nstatus: active\ncreated: {day}\nupdated: {day}\nsource: written by the app from what the owner says\nprivate: true\nasks: [{', '.join(asks)}]\n---\n"


def _write(path: Path, text: str) -> None:
    text = re.sub(r"(?m)\A(---\n(?:(?!---).*\n)*?updated: ).*$", lambda m: f"{m[1]}{date.today():%Y-%m-%d}", text, count=1)
    fresh = path.with_suffix(".new")
    fresh.write_text(text, encoding="utf-8", newline="\n")
    fresh.replace(path)
    if path.read_text(encoding="utf-8") != text:
        raise OSError("The note wasn't saved")


def new(name: str) -> Path:
    """Makes a topic with a first note. ValueError if it is there."""
    name = " ".join(name.split())
    name = name[0].upper() + name[1:]
    place = folder() / name
    if place.exists():
        raise ValueError(f"The topic {name} is there already")
    place.mkdir(parents=True)
    _write(place / f"{name}.md", _top([name.casefold()]) + f"# {name}\n\nWrite here what Corvus should know. In `asks` at the top stand the words that make Corvus look in this note.\n")
    return place


def named(text: str, topics: dict | None = None) -> str | None:
    """The topic with this name, or with a note by this name or word."""
    topics = every() if topics is None else topics
    plain = re.sub(r"\b(?:notes?|information|info|topic)\b", "", text, flags=re.I).strip().casefold()
    return next((t for t in topics if t.casefold() == plain), None) or next((t for t, notes in topics.items() if any(plain == n[:-3].casefold() or plain in map(str.casefold, v["asks"]) for n, v in notes.items())), None)


def add(topic: str, text: str, source: str) -> Path:
    """Puts a text under today's date in the topic's note for later things."""
    path = folder() / topic / LATER
    old = path.read_text(encoding="utf-8-sig") if path.is_file() else _top([topic.casefold()]) + f"# Added later to {topic}\n"
    _write(path, f"{old.rstrip()}\n\n## {date.today():%Y-%m-%d}, {source}\n\n{private.mask(text.strip())}\n")
    return path


def read_log(words: str) -> tuple[str, str] | None:
    """(what, value) from "running 5 km 28 minutes", "tempo: 92" or "5 km of running"."""
    words = " ".join(words.strip(" .!").split())
    words = re.sub(r"\s*\b(?:today|now|this morning|tonight)$", "", words, flags=re.I)
    m = re.fullmatch(r"(?P<what>[^\d:|]+?)(?: is| was|:|,| at| with)? (?P<v>\d[^|]*)", words) or re.fullmatch(r"(?P<v>\d[^|]*?) (?:on|for|in|of) (?P<what>[^\d|]+)", words)
    return m and (m["what"].strip().casefold(), m["v"].strip())


def log(what: str, value: str, day: date | None = None) -> tuple[Path, str]:
    """Writes one line. Returns the file and what was logged for the same thing before, or "". ValueError when no topic keeps such a thing."""
    topics = every()
    hit = next(((t, n) for t, notes in topics.items() if LOG in notes for n in notes.values() if any(_says(a, what) for a in n["asks"])), None)
    topic = hit[0] if hit else next((t for t, notes in topics.items() if LOG in notes and re.search(rf"\b{re.escape(what)}\b", " ".join(n["text"] for n in notes.values()), re.I)), None)
    if not topic:
        raise ValueError("No private topic keeps that")
    path = topics[topic][LOG]["path"]
    text = path.read_text(encoding="utf-8-sig")
    before = [m for m in _ENTRY.findall(text) if m[1].casefold() == what.casefold()]
    _write(path, f"{text.rstrip()}\n- {day or date.today():%Y-%m-%d} | {what} | {value}\n")
    return path, f"{before[-1][2]} on {before[-1][0]}" if before else ""


def unlog(path: Path, line: str) -> str:
    """Takes the last line back when it is still that one."""
    text = path.read_text(encoding="utf-8-sig").rstrip()
    if not text.endswith(line):
        return "The log was changed after that, so I left it"
    _write(path, text[:-len(line)].rstrip() + "\n")
    return "I took it out of the log"


class Topics:
    """A part of Corvus (core/route.py)."""

    def _topic(self, text):
        """The reply about a private topic, or None. The turn counts as private from here on."""
        from . import files
        from .added import TALK
        from .free import is_question
        from .route import Reply
        if self.waiting:
            return None
        clean = text.strip().rstrip(".!?")
        if m := NEW.fullmatch(clean):
            self._hide()
            try:
                return Reply(f"The private topic {new(m['x']).name} is made. It stays on this PC. Say \"add this to my {m['x']} notes: ...\"", made=True)
            except (ValueError, OSError) as e:
                return Reply(str(e), ok=False)
        topics = every()
        if not topics:
            return None
        if LIST.fullmatch(clean):
            self._hide()
            return Reply("Your private topics: " + "; ".join(f"{t} ({', '.join(n[:-3] for n in notes)})" for t, notes in topics.items()), made=True)
        if m := LOGS.fullmatch(clean):
            got = ("weight", m["y"]) if m["w"] else read_log(m["x"])
            if got:
                try:
                    path, before = log(*got)
                except ValueError:
                    return None  # something else than a private matter
                except OSError as e:
                    self._hide()
                    return Reply(f"It isn't logged. {e}", ok=False)
                self._hide()
                line = path.read_text(encoding="utf-8").rstrip().splitlines()[-1]
                self.undoes = (lambda: unlog(path, line), None, None, self.clock() + 600)
                return Reply(f"Logged: {got[0]}, {got[1]}" + (f". Last time: {before}" if before else ""), made=True)
        if (m := ADDS.fullmatch(text.strip())) and (topic := named(m["t"], topics)):
            words, source = (m["x"] or "").strip(), "said to Corvus"
            kept = [k for k in (files.get(TALK, i) for i in self.file_ids) if k]
            if kept:
                self._hide()
                words, source = "\n\n".join([words, *(self._words_in(k) for k in kept)]).strip(), "from " + ", ".join(k.name for k in kept)
            if not words:
                return Reply(f"What shall I add to {topic}? Write it after a colon, or add a file or picture")
            self._hide()
            try:
                path = add(topic, words, source)
            except OSError as e:
                return Reply(f"It isn't saved. {e}", ok=False)
            return Reply(f"Added to your private notes about {topic}, in \"{path.stem}\"", made=True)
        if self.file_ids or not is_question(text):
            return None
        hit = about(text, topics)
        if not hit:
            return None
        self._hide()
        self.file_text, self.file_local = for_model(*hit, topics=topics), True
        self.notes_only = True  # with the tools it goes and looks for a file called what the note is called
        try:
            reply = self._model(text)
        finally:
            self.file_text, self.file_local, self.notes_only = "", False, False
        reply.source = f"From your private notes: {', '.join(n[:-3] for n in hit[1][:4])}"
        return reply

    def _hide(self):
        """This turn is private: Claude never gets it, also not later."""
        self.private = True
        self.db.execute("UPDATE said SET private=1 WHERE id=?", (self.number,))

    def _words_in(self, kept) -> str:
        from . import files, ocr
        return ocr.page(Path(kept.path).read_bytes()) if kept.kind == "image" else files.read(kept, 60_000).text
