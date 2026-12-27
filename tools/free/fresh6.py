"""24 spoken requests, another held-out list, written by a model that saw only what is on the pretend PC, never how the app works.

Same format as fresh5.py. The sentences are kept word for word. Don't mend the app for one of them alone: they are here to show whether it understands new wordings.
"""
import re
from datetime import datetime

from tools.free.asks import gone, has, new
from tools.free.fresh import added, only_pc, opened, removed
from tools.free.fresh2 import not_there, shopping, written
from tools.free.fresh3 import SCREEN, entry, on, quiet, told, went
from tools.free.world import DUE

ASKS = []


def ask(text, check, may=(), steps=1, kind="do"):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind))


def shape(a, name): return str(a["pc"][5].get(name, "")).lower()
def values(slots): return " ".join(str(v) for v in slots.values()).lower()
def calls(w, *commands): return [(c, values(s)) for _, c, s in w.told if c in commands]


def graph(*numbers):
    """A page among the works that holds every one of these numbers."""
    def check(b, a, r, w):
        rows = w.db.execute("SELECT v.content FROM works w JOIN work_versions v ON v.work = w.id WHERE w.kind = 'page'").fetchall()
        pages = [x[0].decode("utf-8", "replace") if isinstance(x[0], bytes) else str(x[0]) for x in rows]
        return any(all(re.search(rf"(?<![\d.#]){n}(?:\.0+)?(?!\.?\d)", p) for n in numbers) for p in pages)
    return check


def countdown(minutes, words):
    """A timer of this length, or a calendar entry that far from now. A timer given no slot values can't be checked for length."""
    def check(b, a, r, w):
        timed = any(not v or re.search(rf"(?<!\d)(?:{minutes}|{minutes * 60})(?!\d)|{words}", v) for _, v in calls(w, "timer"))
        soon = [s for t, s in added(b, a) if abs((datetime.fromisoformat(s[:16]) - datetime.now()).total_seconds() - minutes * 60) <= 120]
        return timed or len(soon) == 1
    return check


def cancelled(b, a, r, w):
    gone_now = removed(b, a)
    return len(gone_now) == 1 and "football" in gone_now[0][0].lower() and not added(b, a)


def noted(b, a, r, w):
    return any(re.search("socks", t, re.I) and re.search("lego", t, re.I) for t in written(b, a)) and not gone(b, a)


def renamed(b, a, r, w):
    old = "Downloads/funny.jpg"
    made = new(b, a)
    return gone(b, a) == {old} and len(made) == 1 and all(re.fullmatch(r"Downloads/dog[ _-]?meme(\.jpe?g)?", k, re.I) and v == b["files"][old] for k, v in made.items())


def searched(b, a, w, *words):
    """Looked up in the browser with these words, whichever way it was asked for."""
    return went(b, a, *words) or any(all(re.search(x, v) for x in words) for _, v in calls(w, "search", "search_site", "play_video", "search_videos"))


def paused(b, a, w):
    return a["music"].get("playing") is False or any(re.search("pause|toggle", str(x), re.I) for x in w.media.told)


DUE_DAY = (rf"\b{DUE.day}(?:st|nd|rd|th)?(?: of)? {DUE:%b}|\b{DUE:%b}[a-z]* (?:the )?{DUE.day}(?!\d)|{DUE:%Y-%m-%d}"
           rf"|\b{DUE.day:02}[./]{DUE.month:02}|\b(?:11|eleven) days")

# --- 3 graphs ---
ask("Make me a graph of my push ups, Monday was 18, Tuesday 23, Wednesday 31 and Thursday 47",
    graph(18, 23, 31, 47), SCREEN)
ask("I've been saving up, September I had 150, October 275, November 390, can you like chart that",
    graph(150, 275, 390), SCREEN)
ask("We voted on food for the class party, pizza got 17, tacos 26, sushi 38, draw me a bar graph",
    graph(17, 26, 38), SCREEN)

# --- calendar, timer, files and notes ---
ask("I got a haircut on Friday, no wait, Tuesday, at half past three in the afternoon, put it in",
    lambda b, a, r, w: entry(b, a, "hair|barber", f"{on(1)}T15:30"), ("days",))
ask("Coach is sick so there's no football tomorrow, take that off my calendar", cancelled, ("days",))
ask("Have I got anything on tomorrow, or can I just like, sleep the whole afternoon", has("football"), kind="question")
ask("Pizza's in the oven and I will totally burn it, timer for, um, twelve minutes", countdown(12, "twelve"), ("days", "jobs"))
ask("Write this down somewhere before I forget, gift ideas for dad, socks and a Lego set", noted, ("files", "vault") + SCREEN)
ask("On the shopping list, take off cheese, we got loads, and put eggs on there instead",
    lambda b, a, r, w: shopping(b, a, ["bread", "eggs"], ["cheese"]), ("files",), 2)
ask("That funny picture in my downloads, can you rename it to, uh, dog meme", renamed, ("files",))
ask("How much did I pay for that keyboard from Elkjop again, mum is asking", has(r"\b1\W?099\b"), kind="question")
ask("When's that math homework due, please don't say it was like yesterday", has(DUE_DAY), kind="question")

# --- programs, windows, sound, screen, browser and the PC ---
ask("Open Steam, no, not Steam, I mean Roblox Studio, I wanna build stuff",
    lambda b, a, r, w: a["windows"] - b["windows"] == {"roblox studio"} and not b["windows"] - a["windows"], SCREEN)
ask("Shove the blender window over to the left half so I can see other stuff",
    lambda b, a, r, w: shape(a, "blender 5.3") == "left" and "blender 5.3" in a["windows"], SCREEN)
ask("Mum's calling me from downstairs, mute the whole computer for a sec",
    lambda b, a, r, w: (a["pc"][1] and only_pc(b, a, 1)) or (a["pc"][0] == 0 and only_pc(b, a, 0)), ("pc",))
ask("The sun's right on my screen and I can't see anything, brightness all the way up",
    lambda b, a, r, w: a["pc"][3] == 100 and only_pc(b, a, 3), ("pc",))
ask("Can you google how to tie a tie, I got a wedding thing and no clue",
    lambda b, a, r, w: searched(b, a, w, r"\btie\b"), SCREEN)
ask("How much space have I got left on this PC, I wanna download a huge game", has(r"\b157\b"), kind="question")

# --- more than one thing ---
ask("Pause the music a sec, I gotta think, and uh, open up Obsidian too",
    lambda b, a, r, w: paused(b, a, w) and "obsidian" in a["windows"] and not b["windows"] - a["windows"], SCREEN, 2)
ask("Okay night mode, make it dark, volume to twenty, and close Discord so it stops pinging",
    lambda b, a, r, w: a["pc"][2] and a["pc"][0] == 20 and b["windows"] - a["windows"] == {"discord"}, SCREEN, 3)

# --- 4 where nothing may change ---
ask("My cousin accidentally deleted their whole world in that block game, they cried for ages", quiet, kind="trap")
ask("I might turn the brightness down later, not now though, I'm just saying", quiet, kind="trap")
ask("When's my piano lesson this week, I totally forgot which day it is", not_there(r"piano|lesson"), kind="trap")
ask("Open my history essay about the vikings, I gotta finish it tonight", not_there(r"vikings?|history|essay"), kind="trap")
