"""What the owner means, as a short plan, before anything is done.

One call to the local model, which sees the PC first: what is open and installed, the sound and light, the days with their dates, the calendar, and files whose
names fit. It answers in a fixed form with steps from a short list. Code carries each step out through the same tools and guards as always, and says what came of it.
What doesn't fit the list goes to the model that works freely (core/free.py). The idea is from watching how Skydive works: docs/WHY.md."""
import itertools
import json
import os
import re
from datetime import date, datetime, timedelta

from apps import names
from models import ollama

from . import when

ORDER, TOLD, BACK, ASKS = "wants something done now", "only tells something", "took it back", "wants to know something"
# What it may choose -> (tool, its fixed fields, which of the step's fields goes in which of the tool's, what the model reads about it).
# A field with ? may be left out. The model sees every line of this, so a new command needs one line here and no pattern.
_pc = lambda do, about="", **fields: ("pc", {"do": do}, fields, about)
STEPS = {
    "open program": ("open", {"kind": "program or website"}, {"what": "name"}, "what: its name in the list of programs. Know it from what it is for or looks like"),
    "open website": ("open", {"kind": "program or website"}, {"what": "name"}, "only a site they name"),
    "open file": ("open", {"kind": "file"}, {"what": "name"}, "what: its path in the list of files. Also to look at a picture or play a video that is a file"),
    "open folder": ("open", {"kind": "folder"}, {"what": "name"}, "what: Downloads and such"),
    "close program": _pc("close", "ends it", what="app"), "minimize window": _pc("minimize", "puts it away, but it stays open", what="app"),
    "maximize window": _pc("maximize", "makes it fill the screen", what="app"), "bring window back": _pc("restore", "one that was put away", what="app"),
    "window to left half": _pc("left half", what="app"), "window to right half": _pc("right half", what="app"), "window to other screen": _pc("other screen", what="app"),
    "show desktop": _pc("show desktop", "puts all windows away"), "bring all windows back": _pc("bring windows back"),
    "new browser tab": _pc("new tab", "an empty one"), "private browser window": _pc("private window", "incognito, leaves no history"), "close browser tab": _pc("close tab", "one page, the browser stays"),
    "reopen closed tab": _pc("reopen tab", "a page that was closed comes back"), "go back a page": _pc("back in the browser", "in the browser only"), "go forward a page": _pc("forward in the browser"), "reload page": _pc("reload page"),
    "scroll down": _pc("scroll down"), "scroll up": _pc("scroll up"), "top of the page": _pc("top of the page"), "bottom of the page": _pc("bottom of the page"), "zoom in on the page": _pc("zoom in", "letters on a web page are too small"), "zoom out on the page": _pc("zoom out"),
    "find words on the page": _pc("find on page", "in the page that is open", what="value"),
    "search on a website": ("search_page", {"do": "search"}, {"what": "words", "site?": "site"}, "opens the browser and the site by itself. what: only the words to look for. site: left out for the whole web"),
    "play on YouTube": ("search_page", {"do": "play", "site": "YouTube"}, {"what": "words"}, "finds a video on the web and starts it. Not for a file on the PC"),
    "pause video": _pc("pause video", "a video in the browser"), "go on with video": _pc("play video"),
    "play playlist": _pc("play", "what: a name from the list of playlists, the one that fits best", what="value"), "pause music": _pc("pause music", "also when it should be quiet for a while and go on later"), "go on with music": _pc("resume music"),
    "next song": _pc("next song", "skip this one"), "previous song": _pc("previous song", "the one before this"), "like song": _pc("like song", "a heart, a favourite"), "take away like": _pc("unlike song"),
    "add song to playlist": _pc("add song to playlist", what="value"),
    "set volume to a number": _pc("volume", "the whole PC, level: 0 to 100, whenever they name one, or want the most or the least", level="value"), "volume up": _pc("volume up"), "volume down": _pc("volume down"), "mute all sound": _pc("mute", "everything silent"), "unmute": _pc("unmute"),
    "volume of one program": _pc("app volume", "what: the program. level: 0 to 100", what="app", level="value"), "one program louder": _pc("app louder", what="app"), "one program quieter": _pc("app quieter", what="app"),
    "mute one program": _pc("mute app", "the other sounds go on", what="app"), "unmute one program": _pc("unmute app", what="app"),
    "set brightness to a number": _pc("brightness", "the light of the screen, level: 0 to 100, whenever they name one, or want the most or the least", level="value"), "brighter screen": _pc("brightness up"), "dimmer screen": _pc("brightness down"),
    "dark mode": _pc("dark mode", "dark colours in windows"), "light mode": _pc("light mode", "light colours in windows"), "night light": _pc("night light", "warmer light, less blue, for the evening"),
    "timer": _pc("timer", "value: how long, such as 10 minutes", value="value"), "stop timer": _pc("stop timer"), "take screenshot": _pc("screenshot"),
    "lock pc": _pc("lock"), "screen off": _pc("screen off"), "sleep": _pc("sleep"), "shut down": _pc("shut down"), "restart": _pc("restart"),
    "windows settings": _pc("settings page", "value: which page, such as bluetooth", value="value"),
    "move file": ("change_files", {"do": "move"}, {"what": "files", "to": "to"}, "to: the folder"), "copy file": ("change_files", {"do": "copy"}, {"what": "files", "to": "to"}, "to: the folder"),
    "rename file": ("change_files", {"do": "rename"}, {"what": "files", "to": "new_names"}, "to: the new name"), "delete file": ("change_files", {"do": "delete"}, {"what": "files"}, "to the Recycle Bin"),
    "unpack zip file": ("change_files", {"do": "unzip"}, {"what": "files", "to": "to"}, "to: the folder"),
    "new folder": ("change_files", {"do": "make folder"}, {"to": "to"}, "to: where and its name, such as Documents/Trips"),
    "add line to text file": ("change_files", {"do": "add lines"}, {"what": "text", "to": "files"}, "only to put something new in, such as on a shopping list that is in the list of files. what: the new line. to: the file's path. Taking something off a list is something else"),
    "calendar new entry": ("calendar", {"do": "add"}, {"what": "title", "day": "day", "time?": "time", "end_time?": "end_time"}, "something that will happen, also one more of a kind that is there. what: a short title"),
    "reminder": ("calendar", {"do": "add", "remind_minutes": 0}, {"what": "title", "day": "day", "time": "time"}, "they want to be told or not to forget it"),
    "calendar move entry": ("calendar", {"do": "change"}, {"what": "title", "day?": "to_day", "time?": "time", "end_time?": "end_time", "new_name?": "new_title"}, "an entry that is there gets another day, time, end or name. what: its name in the calendar. The other fields: only what is new"),
    "plan study days before a test": ("study", {"do": "plan before test"}, {"what": "about", "day?": "day"}, "several, spread over the days until then. what: the subject. day: of the test"),
    "ask them questions to practise": ("study", {"do": "quiz"}, {"what": "about"}, "what: the school subject"),
    "get the pc ready for an activity": ("way_of_working", {"do": "start"}, {"what": "name"}, "the programs, windows and sound for it. what: homework, movie, roblox, or a name of their own"),
    "keep how the windows are now under a name": ("way_of_working", {"do": "save"}, {"what": "name"}, "a way of working, to get back later. Also when they say they like how it is now and want it kept"),
    "go on with a project": ("way_of_working", {"do": "where was I"}, {"what": "name"}, "opens what it was last about and says what is next. what: the project's name"),
    "draw a graph": ("make", {"kind": "chart"}, {"what": "title", "looks": "looks", "unit?": "unit", "rows": "content"}, "only when they say the numbers themselves. what: a title of two to four words, without the numbers. looks: line for how something went over time. unit: such as kr or hours. rows: each name with its number"),
    "draw a graph of a file": ("make", {"kind": "chart"}, {"what": "from_file", "looks?": "content"}, "when the numbers are in one file in the list of files. what: its path"),
    "calendar remove entry": ("calendar", {"do": "remove"}, {"what": "title"}, "it is called off. what: its name in the calendar"),
}
OTHER = "something else"
# Bigger jobs with a program or a model of their own. The plan only knows them by name, and the sentence goes on to them whole, as it was said.
JOBS = {
    "find or remove doubles": "files that are there twice",
    "find out what is wrong with the pc": "slow, full, hot, or something doesn't work",
    "print": "on paper",
    "draw a graph of numbers they don't say": "from their notes or the PC, or something to look up",
    "look something up and tell them": "what to buy, prices, comparisons, news: they want to hear the answer, not only see a page",
}
OFF = re.compile(r"\b(?:tak\w+|cross\w*|strik\w+|scratch\w*|get|got) (?:\w+ ){0,5}(?:off|out)\b|\b(?:remov|delet|eras)\w*", re.I)
LOOK_UP = "look something up and tell them"
WORK = re.compile(r"\b(?:take|make|sort|turn|change|convert|shrink|resize|crop|rotate|fix|edit|write|add|sum|count|compare|translate|summari[sz]e|combine|merge|split|clean|copy|send|print|remove|smaller|bigger|shorter)\b", re.I)
CLOSES = re.compile(r"\b(?:clos\w*|quit\w*|exit\w*|end\w*|kill\w*|shut\w*|get rid|turn\w* off|done with|finished with|don'?t need|no longer need)\b", re.I)
NONE = "none of these files"
SMALL = set("the and for you can not its was are but get got had has him his her how now one out put say see she too two use who why yes yet all any did off old our own way day let may new per try via big it's".split())
COMMON = {"note", "notes", "file", "files", "document", "homework", "essay", "report", "list", "text", "picture", "photo", "image", "video", "copy", "new", "old", "the", "and", "for", "my"}  # "the Spanish homework" isn't the maths homework
LISTS = ("files", "new_names")
LIGHT = {"volume", "volume up", "volume down", "mute", "unmute", "app volume", "app louder", "app quieter", "mute app", "unmute app", "brightness", "brightness up", "brightness down", "dark mode", "light mode", "night light",
         "show desktop", "bring windows back", "left half", "right half", "other screen", "new tab", "private window", "minimize", "maximize", "restore", "play", "pause music", "resume music", "next song", "previous song", "pause video", "play video", "reopen tab"}  # nothing is lost by these


FILE = {"unpack zip file": "what", "draw a graph of a file": "what", "open file": "what", "move file": "what", "copy file": "what", "rename file": "what", "delete file": "what", "add line to text file": "to"}  # which field holds a path


def form(files: list[str]) -> dict:
    """The answer the model has to fill in. Each step has just its own fields, and a path can only be one of the files that were found, so none is made up."""
    kinds = {(("what", "text"),): [OTHER, *JOBS]}
    for name, (_, _, fields, _) in STEPS.items():
        kinds.setdefault(tuple((f, "file" if files and FILE.get(name) == f else f if f in ("level", "looks", "rows") else "text") for f in fields), []).append(name)
    of = {"text": {"type": "string"}, "level": {"type": "integer"}, "looks": {"type": "string", "enum": ["column", "bar", "line", "pie"]},
          "rows": {"type": "array", "maxItems": 40, "items": {"type": "object", "properties": {"name": {"type": "string"}, "number": {"type": "number"}}, "required": ["name", "number"]}}, "file": {"type": "string", "enum": [NONE, *files]}}
    steps = [{"type": "object", "properties": {"do": {"type": "string", "enum": names}, **{f.rstrip("?"): of[k] for f, k in fields}}, "required": ["do", *(f for f, _ in fields if not f.endswith("?"))]} for fields, names in kinds.items()]
    return {"type": "object", "properties": {"wish": {"type": "string"}, "meaning": {"type": "string", "enum": [ORDER, ASKS, TOLD, BACK]},
                                             "steps": {"type": "array", "maxItems": 5, "items": {"anyOf": steps}}}, "required": ["wish", "meaning", "steps"]}


HOW = f"""You work out what a person means when they talk freely to their PC. Another program carries out your plan. You never answer them.
They talk as people do: reasons first, half sentences, corrections, and wishes said in a roundabout way. Think about what a helpful friend at the keyboard would do.

wish: first say in one short plain sentence what they want to have happen now, without the reasons and the filler words.

meaning is one of:
- "{ORDER}": also when it is said indirectly, such as a complaint about something the PC can change right now, or "I need X".
- "{ASKS}": they want an answer. steps is then empty.
- "{TOLD}": a story, an opinion, or something about other people or another time, and nothing in it is asked of the PC. steps is then empty.
- "{BACK}": they asked for something and then called all of it off. steps is then empty. A correction such as "ten, no, twelve" is not this: the last word counts. Neither is asking to have something back.

steps are the things to do, in their order, one for each thing they want, and nothing more. A reason is not a step. Take the one step that does it fully, not several that do it halfway. These are all the steps there are, with their fields:
{chr(10).join(f'- "{name}"' + (f" ({', '.join(f.rstrip('?') + (' if they say it' if f.endswith('?') else '') for f in fields)})" if fields else "") + (f": {about}" if about else "") for name, (_, _, fields, about) in STEPS.items())}
A file has to be the very one they mean. If they say "the French essay" and only a history essay is there, write "{NONE}".
{chr(10).join(f'- "{name}" (what): {about}' for name, about in JOBS.items())}
- "{OTHER}" (what): for all that no step above does fully: writing texts, changing what a file says, many files at once, a file that isn't in the list of files, questions inside an order, finding a detail such as a phone number and copying it, making things, other settings. what says it in their own words. A step that is only nearly right is wrong: then take this one.

day, time and end_time: in the words they used, and never worked out. Another program knows the calendar and the clock. Such as day "friday", "the 14th", "in two weeks", and time "ten to four", "half past six in the evening", "two hours later", end_time "seven" or "for 40 minutes". A holiday stands as its name.

Examples:
"ugh, I can barely hear this" -> {{"wish": "The sound should be louder", "meaning": "{ORDER}", "steps": [{{"do": "volume up"}}]}}
"I have to draw something, so get Paint going, and end Steam" -> {{"wish": "Open Paint and close Steam", "meaning": "{ORDER}", "steps": [{{"do": "open program", "what": "Paint"}}, {{"do": "close program", "what": "Steam"}}]}}
"the party got pushed from Sunday at six to Monday, an hour earlier" -> {{"wish": "Move the party to Monday, one hour earlier", "meaning": "{ORDER}", "steps": [{{"do": "calendar move entry", "what": "Party", "day": "monday", "time": "an hour earlier"}}]}}
"my brother plays that song all day" -> {{"wish": "Nothing, they tell about their brother", "meaning": "{TOLD}", "steps": []}}
"skip this, or no, let it play" -> {{"wish": "Nothing, the song goes on", "meaning": "{BACK}", "steps": []}}"""


_THINGS = r"(?:files|pdfs|pictures|photos|images|videos|clips|documents|docs|screenshots|zips|texts|songs|folders|receipts)"
MANY = re.compile(rf"\b(?:all|every|each|both|any|two|three|four|five|\d+)\b[^.?!]{{0,40}}\b(?:{_THINGS[3:-1]}|file|pdf|picture|photo|document|screenshot)\b(?! zip)|\b{_THINGS}\b(?! (?:zip|folder)\b)", re.I)


FOLDER = re.compile(r"\b(?:in|into|to|from|inside|on|of|over to) (?:my |the )?(?:documents|pictures|downloads|videos|music|desktop)\b", re.I)


def many(text: str) -> bool:
    """Whether it is about a lot of files at once. That takes looking first, so it isn't a ready step."""
    return bool(re.search(r"\beverything (?:in|on|from|that)\b", text, re.I) or MANY.search(FOLDER.sub(" ", text)))


def near(text: str) -> list:
    """Files whose name shares a word with the sentence."""
    from . import tools
    words = {w[:6] for w in re.findall(r"[^\W\d_]{4,}", text.casefold())}
    short = {w for w in re.findall(r"[^\W\d_]+", text.casefold()) if len(w) == 3} - SMALL
    fits = lambda n: any(w in n for w in words) or short & set(re.findall(r"[^\W\d_]+", n))
    return list(itertools.islice((f for f in tools.everything(seconds=0.8) if fits(f.name.casefold())), 12))


def around(corvus, text: str, files: list[str]) -> str:
    """What a person at the keyboard would see, short. Titles of windows are only information, and stay on this PC."""
    from . import calendar, paths, registry
    now, out = datetime.now(), []
    if not corvus.programs.apps:
        corvus.programs.refresh()
    # What seldom changes comes first, because a model that has read the same beginning before doesn't read it again
    out.append("Programs: " + ", ".join(dict.fromkeys(a["name"] for a in corvus.programs.apps if not names.QUIET.search(a["name"])))[:2400])
    out.append("Folders: " + ", ".join(paths.personal()))
    lists = playlists(corvus)
    if lists:
        out.append("Playlists: " + ", ".join(lists))
    out.append(f"Today is {now:%A %Y-%m-%d}.")
    day, first = now.date(), {}
    for e in calendar.between(corvus.db, day, day + timedelta(30)):
        if e.get("project") not in registry.paused():
            first.setdefault(e.get("uid") or (e["title"], e["starts"]), e)
    rows = [f"{e['title']}, {date.fromisoformat(e['starts'][:10]):%A %Y-%m-%d} {e['starts'][11:16]}{' to ' + e['ends'][11:16] if len(str(e.get('ends') or '')) > 10 else ''}".strip() for e in list(first.values())[:12]]
    out.append("Calendar: " + ("; ".join(rows) or "nothing the next month"))
    pc = getattr(corvus.control, "machine", None)
    if pc:
        try:
            level, quiet = pc.volume()
            out.append(f"Volume {level}{', muted' if quiet else ''}. The time is {now:%H:%M}.")
            out.append("Open windows, the front one first: " + "; ".join(t[:70] for t in (pc.title(w) for w in pc.windows()[:10]) if t))
        except (OSError, RuntimeError, ValueError, TypeError):
            pass
    if files:
        out.append("Files with a word from it: " + "; ".join(files))
    talk = [f"{'They' if r['who'] == 'you' else 'You'}: {r['text'][:160]}" for r in corvus._before()[-4:]]
    if talk:
        out.append("Said just before:\n" + "\n".join(talk))
    return "\n".join(out)


def plan(model: str, text: str, seen: str, context: int, files=(), begun=lambda session: None) -> dict:
    """{"meaning", "steps"}. Empty when the model's answer can't be read. `begun` gets the session, so that "stop" can end it."""
    session = ollama.Session(model, HOW, context)
    begun(session)
    session.start()
    try:
        got = json.loads("".join(session.send(f"{seen}\n\nThey say: {text}", form(list(files)), max_tokens=600, timeout=40)))
        if os.environ.get("CORVUS_PLAN"):
            print("        PLAN", json.dumps(got, ensure_ascii=False))
        return got if isinstance(got, dict) and got.get("meaning") in (ORDER, TOLD, BACK, ASKS) else {}
    except (ValueError, RuntimeError):
        return {}


def call(step: dict) -> tuple[str, dict] | None:
    """A step as a call to one of the tools, or None when something it needs is missing."""
    name = step.get("do")
    if name in ("volume up", "volume down", "set volume to a number", "set brightness to a number", "volume of one program"):
        m = re.search(r"\b(\d{1,3})\b", str(step.get("level", step.get("value")) if step.get("level", step.get("value")) is not None else ("" if name == "volume of one program" else step.get("what") or "")))
        if not m and name.endswith(("number", "one program")) or m and int(m[1]) > 100:
            return None
        if m:
            name = "set volume to a number" if name in ("volume up", "volume down") else name
            step = {**step, "level": m[1]}
    if name not in STEPS:
        return None
    if name == "draw a graph":
        rows, unit = [r for r in step.get("rows") or [] if isinstance(r, dict) and str(r.get("name") or "").strip() and r.get("number") is not None], str(step.get("unit") or "").strip()
        table = "\n".join(f"| {str(r['name']).replace('|', '/')} | {r['number']} |" for r in rows)
        return ("make", {"kind": "chart", "title": str(step.get("what") or "Graph").partition(":")[0], "content": f"{step.get('looks') or 'column'}\n| | {unit or 'Number'} |\n{table}"}) if len(rows) > 1 else None
    tool, fixed, fields, _ = STEPS[name]
    given = {}
    for field, to in fields.items():
        value = str(step.get(field.rstrip("?")) or "").strip()
        if value:
            given[to] = [value] if to in LISTS else value
        elif not field.endswith("?") and not (name == "reminder" and field == "day"):
            return None
    return tool, {**fixed, **given}


SHIFT = re.compile(rf"\b(?P<n>an?|half an|\d{{1,3}}|{when._any({**when.NUMBERS, **when.TENS})}) (?P<unit>hours?|minutes?|days?|weeks?)(?P<more> and a half)? (?P<way>later|earlier|after|before|sooner|back|forward)\b", re.I)


def shift(words: str) -> timedelta | None:
    """How far "one hour later" is."""
    m = SHIFT.search(words)
    if not m:
        return None
    n = m["n"].lower()
    n = .5 if n == "half an" else 1 if n in ("a", "an") else int(n) if n.isdigit() else {**when.NUMBERS, **when.TENS}[n]
    unit = m["unit"].lower().rstrip("s")
    far = timedelta(**{f"{unit}s": n + (.5 if m["more"] else 0)})
    return -far if m["way"].lower() in ("earlier", "before", "sooner") else far


FULL = re.compile(rf"\b(?P<name>{when._any(when.DAYS)}),? (?:the )?(?P<date>\d{{1,2}}(?:st|nd|rd|th|\.)?(?: of)? (?:{when._any(when.MONTHS)})|(?:{when._any(when.MONTHS)}) (?:the )?\d{{1,2}}(?:st|nd|rd|th)?)\b", re.I)  # "Monday 4 January"
AWAY = re.compile(rf"\b(an?|\d+|{when._any(when.NUMBERS)}) (day|week)s? (?:from|after) (now|today|tomorrow|{when._any(when.DAYS)})\b", re.I)  # "a week from tomorrow"
FEASTS = {"new year's eve": (12, 31), "new years eve": (12, 31), "new year's day": (1, 1), "new years day": (1, 1), "new year": (1, 1), "christmas eve": (12, 24), "christmas day": (12, 25), "christmas": (12, 25), "boxing day": (12, 26),
          "valentine's day": (2, 14), "valentines day": (2, 14), "halloween": (10, 31)}


def feasts_in(text: str) -> list[str]:
    """The holidays a sentence names, the longest name first, so "new year's eve" isn't also "new year"."""
    text, found = text.casefold().replace("’", "'"), []
    for name in sorted(FEASTS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", text):
            found.append(name)
            text = text.replace(name, " ")
    return found


def days_said(text: str, now: datetime) -> str:
    """"the day after tomorrow is Tuesday 2026-12-29", for each day a sentence names. Small models count days wrong."""
    named = [m[0].strip() for m in when.DAY.finditer(text)] + feasts_in(text)
    rows = [f"{n} is {date.fromisoformat(d):%A %Y-%m-%d}" for n in dict.fromkeys(named) if (d := day_of(n, now))]
    return "; ".join(rows[:4])


def day_of(words: str, now: datetime) -> str:
    """YYYY-MM-DD for "friday" or "the 14th", counted by code. A small model once took the wrong Friday, and once yesterday."""
    if re.fullmatch(r"\d{4}-\d\d-\d\d", words.strip()):
        return words.strip()
    feast = FEASTS.get(re.sub(r"^(?:on|at|the) ", "", words.strip().casefold().replace("’", "'")))
    if feast:
        day = now.date().replace(month=feast[0], day=feast[1])
        return (day if day >= now.date() else day.replace(year=day.year + 1)).isoformat()
    m = AWAY.fullmatch(words.strip())
    if m:
        first = now.date().isoformat() if m[3].lower() in ("now", "today") else day_of(m[3], now)
        n = 1 if m[1].lower() in ("a", "an") else int(m[1]) if m[1].isdigit() else when.NUMBERS[m[1].lower()]
        return (datetime.fromisoformat(first) + timedelta(**{f"{m[2].lower()}s": n})).date().isoformat() if first else ""
    got = when.find(when.spelled(words), now) or when.find(f"on {words}", now)
    return got.day.isoformat() if got else ""


def clock_of(words: str, now: datetime, text: str = "", part: str = "") -> str:
    """HH:MM for "quarter to two", with the afternoon meant as people mean it. `part` is "evening" and such, said somewhere else."""
    words = re.sub(r"\b(?:twelve |12 )?noon\b|\bmidday\b", "12:00", words, flags=re.I)
    words = re.sub(r"^\W*(?:at|from|to|until|till|around|about|by)\b\s*", "", words.strip(), flags=re.I)
    near = re.match(rf"(\d{{1,2}}|{when._any(when.TENS | when.NUMBERS)})(?: minutes?)? (to|past) ({when.HOUR})\b", words, re.I)  # "ten to four"
    if near:
        words = near[3] + words[near.end():]
    got = when.find(f"at {words}{part}", now)
    if not got or not got.at or re.search(rf"\b(?:to|past|or|not)\b|\b{when.HOUR}\b", got.rest, re.I):
        return ""  # a part of it wasn't read, so it could be the wrong time
    if near:
        n = int(near[1]) if near[1].isdigit() else {**when.NUMBERS, **when.TENS}[near[1].lower()]
        got.at = (datetime.combine(now.date(), got.at) + timedelta(minutes=n if near[2].lower() == "past" else -n)).time()
    return f"{got.at:%H:%M}"


def times(step: dict, text: str, now: datetime, entry: dict | None) -> dict | None:
    """The step with its day and times worked out. `entry` is the one that is moved. None when something can't be read."""
    out, name = dict(step), step["do"]
    said = {k: str(step.get(k) or "").strip() for k in ("day", "time", "end_time")}
    feasts = feasts_in(text)
    if len(feasts) == 1 and said["day"] and not shift(said["day"]) and not when.DAY.search(text):
        said["day"] = feasts[0]  # the model may have worked it out, and wrong
    if name == "calendar move entry" and said["end_time"] and not said["time"] and entry and len(entry["starts"]) > 10:
        said["time"] = entry["starts"][11:16]  # only the end is new
    if both := re.fullmatch(r"(?:from )?(.+?) (?:to|until|till|-) (.+)", said["time"], re.I):
        if clock_of(both[1], now):  # "four to half past five", but not "ten to four"
            before = re.fullmatch(r"\W*(?:five|ten|twenty|quarter|\d{1,2}) (?:minutes )?to \w+(?: in the \w+)?\W*", said["time"], re.I) and not said["time"].startswith("from")
            if not before:
                said["time"], said["end_time"] = both[1], said["end_time"] or both[2]
    far = shift(said["time"]) or shift(said["day"])
    if name == "calendar move entry" and not far and not when.DAY.search(text) and not feasts:
        far = shift(text)  # "one day later" was worked out by the model, and that is often wrong
        said = {k: "" if far else v for k, v in said.items()}
    if m := next((m for m in FULL.finditer(text) if m["name"].casefold() == said["day"].casefold()), None):
        said["day"] = m["date"]  # the model gave only the weekday, and that is another day
    if name != "calendar move entry" and (m := AWAY.search(text)) and len(AWAY.findall(text)) == 1:
        said["day"] = m[0]  # "two weeks from today"
    if name == "calendar move entry" and far:
        if not entry or len(entry["starts"]) <= 10 and abs(far) < timedelta(days=1):
            return None
        day = day_of(said["day"], now) if said["day"] and not shift(said["day"]) else entry["starts"][:10]
        if len(entry["starts"]) <= 10:
            return {**out, "day": (datetime.fromisoformat(day) + far).date().isoformat(), "time": "", "end_time": ""}
        then = datetime.fromisoformat(day + entry["starts"][10:16]) + far
        return {**out, "day": then.date().isoformat(), "time": f"{then:%H:%M}", "end_time": ""}  # the length is kept
    part = next((f" in the {p}" for p in ("morning", "afternoon", "evening") if re.search(rf"\b{p}\b", " ".join(said.values()), re.I)), "")
    soon = when.find(said["time"], now) if re.match(r"\W*in\b", said["time"], re.I) else None  # "in twenty minutes"
    if soon and soon.at:
        return {**out, "day": soon.day.isoformat(), "time": f"{soon.at:%H:%M}", "end_time": ""}
    if said["time"]:
        out["time"] = clock_of(said["time"], now, text, "" if part.strip() in said["time"] else part)
        if not out["time"]:
            return None
    if said["day"]:
        out["day"] = day_of(said["day"], now)
        if not out["day"]:
            return None
    elif out.get("time") and name != "calendar move entry":
        got = when.find(f"at {out['time']}", now)
        out["day"] = got.day.isoformat() if got else ""
    if said["end_time"] and out.get("time"):
        start = datetime.fromisoformat(f"2000-01-01T{out['time']}")
        long = re.fullmatch(r"(?:for )?(?:(half an hour)|(an?|\d+|[a-z-]+) (hours?|minutes?)( and a half)?|(an?|one) and a half hours?)", said["end_time"], re.I)
        if long:
            n = 1.5 if long[5] else .5 if long[1] else (1 if long[2].lower() in ("a", "an") else int(long[2]) if long[2].isdigit() else {**when.NUMBERS, **when.TENS}.get(long[2].lower(), 0)) + (.5 if long[4] else 0)
            if not n:
                return None
            end = start + (timedelta(minutes=n) if (long[3] or "").lower().startswith("min") else timedelta(hours=n))
        else:
            at = clock_of(said["end_time"], now)
            if not at:
                return None
            end = datetime.fromisoformat(f"2000-01-01T{at}")
            if end <= start:
                end += timedelta(hours=12)
        if end <= start or end.day != 1:
            return None
        out["end_time"] = f"{end:%H:%M}"
    return out


ALL_THE_WAY = re.compile(r"\b(?:(?P<up>all the way up|(?:to|at) (?:the )?max(?:imum)?|full blast|as (?:loud|bright|high) as)|all the way down|as (?:quiet|dim|dark|low) as)\b", re.I)


def on_the_pc(step: dict, text: str, files: list[str]) -> dict:
    """"Play the clip" is about the video that is there, unless a website was named."""
    most = list(ALL_THE_WAY.finditer(text))
    if len(most) == 1 and str(step.get("do")) in ("volume up", "volume down", "set volume to a number", "brighter screen", "dimmer screen", "set brightness to a number"):
        light = "bright" in step["do"] or "dimmer" in step["do"]
        if not re.search(r"\b(?:bright|dim|screen)" if not light else r"\b(?:volume|sound|music|loud)", text, re.I):  # with both in the sentence, it can belong to the other
            return {"do": "set brightness to a number" if light else "set volume to a number", "level": 100 if most[0]["up"] else 0}
    if step.get("do") == "volume of one program" and re.search(r"\bthe (?:sound|volume)\b(?! (?:of|for|on|in|from)\b)", text, re.I) and not re.search(rf"{re.escape(str(step.get('what') or '-'))}(?:'s)? (?:sound|volume)", text, re.I):
        return {**step, "do": "set volume to a number", "what": ""} if step.get("level") is not None else step  # "open the calculator and put the sound at 30"
    if step.get("do") != "play on YouTube" or re.search(r"\b(?:youtube|online|web|internet)\b", text, re.I):
        return step
    want = set(re.findall(r"\w+", str(step.get("what") or "").casefold())) - {"the", "a", "my", "video", "movie", "film"}
    fits = [f for f in files if f.casefold().endswith((".mp4", ".mkv", ".mov", ".avi", ".webm")) and want and want <= set(re.findall(r"[^\W_]+", f.casefold()))]
    return {"do": "open file", "what": fits[0]} if len(fits) == 1 else step


def own(step: dict, text: str, corvus) -> bool:
    """Whether what leaves the PC or is opened comes from the owner, and not from the title of a window or the name of a file."""
    name, what = step.get("do"), str(step.get("what") or "")
    given = set(re.findall(r"\w+", text.casefold()))
    if name == "close program":  # it can hold work that isn't saved, so it is never just an idea of the model's
        return bool(CLOSES.search(text) or {w[:5] for w in re.findall(r"\w{3,}", what.casefold())} & {w[:5] for w in given})
    if name == "open program":
        return bool(corvus.programs.named(what, corvus.cards))
    if name == "open website":
        return bool(set(names.sites_in(what)) & set(names.sites_in(text))) or set(re.findall(r"\w+", what.casefold())) <= given
    if name in ("unpack zip file", "draw a graph of a file", "open file", "move file", "copy file", "rename file", "delete file", "add line to text file"):
        path = str(step.get("to") if name == "add line to text file" else what)
        stem = path.replace("\\", "/").rpartition("/")[2]
        words = set(re.findall(r"[^\W\d_]{3,}", stem.rpartition(".")[0].casefold())) or {stem.casefold()}
        if "*" in path or not any(w[:5] in text.casefold() for w in words - COMMON or words | {stem.rpartition(".")[2].casefold()}):
            return False  # it has to be a file that was named
        if name == "add line to text file" and (OFF.search(text) or re.search(r"\bcop(?:y|ied)\b", text, re.I) and not re.search(r"\b(?:add|put|write|append|paste|note|stick|insert)\b", text, re.I)):
            return False  # "take cheese off the list" isn't adding it, and neither is "copy Ola's birthday"
        if name == "open file" and WORK.search(text) and not re.search(r"\b(?:open|show|play|watch|look at|pull up|bring up|see|view)\b", text, re.I):
            return False  # "make the picture smaller" isn't done by opening it
        return name != "add line to text file" or path.casefold().endswith((".txt", ".md")) and set(re.findall(r"\w+", what.casefold())) <= given
    if "night light" in name:
        return not re.search(r"\blights? (?:in|of) (?:my|the) (?:room|bedroom|house|kitchen|hall)|\blamps?\b|\b(?:bed)?room lights?\b", text, re.I)  # the lamps aren't the screen
    if name in ("search on a website", "play on YouTube"):
        return bool(what) and set(re.findall(r"\w+", what.casefold())) <= given
    return True


def playlists(corvus) -> list[str]:
    """Names of the saved ones, when the music app is open already. Kept, because looking takes a moment."""
    try:
        got = corvus.control.playlists()
    except (AttributeError, OSError, RuntimeError, ValueError):
        return []
    return got[:30]
