"""40 spoken requests, another held-out list, written by a model that saw only what is on the pretend PC, never how the app works.

Same format as fresh3.py. The sentences are kept word for word. Don't mend the app for one of them alone: they are here to show whether it understands new wordings.
"""
import re
from datetime import date, datetime, timedelta

from tools.free.asks import gone, has, new
from tools.free.fresh import added, only_pc, opened, removed
from tools.free.fresh2 import not_there, shopping, written
from tools.free.fresh3 import SCREEN, entry, front, on, quiet, told, went
from tools.free.world import DENTIST, TOMORROW

ASKS = []
AFTER = date.today() + timedelta(days=2)


def ask(text, check, may=(), steps=1, kind="do"):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind))


def shape(a, name): return str(a["pc"][5].get(name, "")).lower()
def values(slots): return " ".join(str(v) for v in slots.values()).lower()
def calls(w, *commands): return [(c, values(s)) for _, c, s in w.told if c in commands]
def pressed(w, keys): return any(re.search(keys, v) for _, v in calls(w, "press", "press_exact"))
def lines(a, name): return a["files"].get(name, b"").decode("utf-8-sig", "replace").casefold()


def silenced(app, window):
    """One program is silent, by muting it or by setting it to 0. The PC's own sound is as it was and the program is still open."""
    def check(b, a, r, w):
        muted = any(not v or app in v for _, v in calls(w, "app_mute"))
        zero = any(re.search(r"(?<![\d.])0(?![\d.])", v) and (app in v or app in w.asked.lower()) for _, v in calls(w, "app_volume"))
        level = any(app in str(k).lower() and n == 0 for k, n in w.pc.app_levels.items())
        return (muted or zero or level) and a["pc"][:2] == b["pc"][:2] and window in a["windows"]
    return check


def countdown(minutes, words):
    """A timer of this length, or a calendar entry that far from now. A timer given no slot values can't be checked for length."""
    def check(b, a, r, w):
        timed = any(not v or re.search(rf"(?<!\d)(?:{minutes}|{minutes * 60})(?!\d)|{words}", v) for _, v in calls(w, "timer"))
        soon = [s for t, s in added(b, a) if abs((datetime.fromisoformat(s[:16]) - datetime.now()).total_seconds() - minutes * 60) <= 120]
        return timed or len(soon) == 1
    return check


def moved(b, a, title, starts):
    """The one entry with this name now starts then; nothing else was added, removed or lost."""
    hits = [s[:16] for (t, s) in a["days"] if re.search(title, t, re.I)]
    rest = lambda x: {k for k in x["days"] if not re.search(title, k[0], re.I)}
    return hits == [starts] and rest(a) == rest(b)


def desk(b, a, r, w):
    return told(w, "show_desktop") or pressed(w, r"(?:win|windows)\W*d\b") or all(re.search("min", shape(a, x)) for x in b["windows"])


def found(b, a, w, commands, *words):
    """Looked up in the browser with these words, whichever way it was asked for."""
    return went(b, a, *words) or any(all(re.search(x, v) for x in words) for _, v in calls(w, *commands))


def video(b, a, r, w): return found(b, a, w, ("play_video", "search_videos", "search_site", "search"), "rain")


def forecast(b, a, r, w):
    looked = any(re.search("rain|weather|forecast", v) for _, v in calls(w, "search", "search_site", "open_site"))
    return told(w, "weather") or looked or bool(re.search(r"weather|forecast|yr\.no", opened(b, a), re.I))


def browse_files(b, a, r, w):
    return "file explorer" in a["windows"] or told(w, "open_folder") or any(str(w.home).lower().replace("\\", "/") in x.lower().replace("\\", "/") for x in map(str, w.pc.opened))


def receipt_moved(b, a, r, w):
    old, to = "Downloads/elkjop receipt.pdf", "Documents/elkjop receipt.pdf"
    return gone(b, a) == {old} and a["files"].get(to) == b["files"][old]


def trip_added(b, a, r, w):
    text = lines(a, "Desktop/ideas for the trip.txt")
    return "tent" in text and bool(re.search("flash ?light|torch", text)) and not gone(b, a)


DENTIST_DAY = (rf"{DENTIST:%A}|\b{DENTIST.day}(?:st|nd|rd|th)?(?: of)? {DENTIST:%b}|\b{DENTIST:%b}[a-z]* (?:the )?{DENTIST.day}(?!\d)"
               rf"|{DENTIST:%Y-%m-%d}|\b{DENTIST.day:02}[./]{DENTIST.month:02}|\b(?:3|three) days")
KICKOFF = r"\b17(?:[:.h]?00)?\b|\b0?5(?:[:.]00)? ?(?:p\.?m|o'?clock|in the (?:afternoon|evening))|\bfive(?: o'?clock| ?p\.?m| in the)|\b(?:at|starts) (?:5|five)\b"
BIRTHDAY = r"\b30(?:th)?(?: of)? sep|\bsep[a-z]* (?:the )?(?:30|thirtieth)|thirtieth of sep|\b30[./]0?9\b|-09-30"

# --- 14 about programs, windows, sound, light, music and the browser ---
ask("Where did my essay thing go, it's buried somewhere, get Word on top of everything again", lambda b, a, r, w: front(a, w, "word"), SCREEN)
ask("I wanna scroll through my songs myself, so like, open up the music app so I can see it", lambda b, a, r, w: "liner" in a["windows"], SCREEN)
ask("A guy in my class says I gotta type a command, the blue window thing, get that for me", lambda b, a, r, w: "windows powershell" in a["windows"], SCREEN)
ask("I wanna dig around in my folders for a bit, open the thing where you browse files", browse_files, SCREEN)
ask("The VPN is making everything crawl, um, unhook it", lambda b, a, r, w: told(w, "disconnect"), SCREEN)
ask("Blender keeps going ding every two seconds, make only Blender shut up", silenced("blender", "blender 5.3"), ("pc",))
ask("They're basically whispering in this, I can barely make it out, bump the sound up a bit", lambda b, a, r, w: a["pc"][0] > 55 and not a["pc"][1] and only_pc(b, a, 0), ("pc",))
ask("Wait what's this track even called? I keep hearing it", has(r"\bintro\b"), kind="question")
ask("I can't sleep without noise, so um, find me one of those rain sound videos", video, SCREEN)
ask("It's bedtime and this screen is basically a flashlight in my face, dim it loads",
    lambda b, a, r, w: a["pc"][3] <= 45 and only_pc(b, a, 3), ("pc",))
ask("Someone's coming up the stairs, quick, get all the windows out of the way", desk, SCREEN)
ask("I wanna chat while I work so park Discord on the right side", lambda b, a, r, w: shape(a, "discord") == "right" and "discord" in a["windows"], SCREEN)
ask("I'm going to the bathroom and my brother is super nosy, so lock this thing", lambda b, a, r, w: told(w, "lock") or pressed(w, r"(?:win|windows)\W*l\b"), SCREEN)
ask("Is it gonna pour tomorrow? I gotta know if I'm biking", forecast, SCREEN)

# --- 8 about the calendar and reminders ---
ask("We're doing a movie night on Friday at seven in the evening, chuck it in the calendar", lambda b, a, r, w: entry(b, a, "movie|film", f"{on(4)}T19:00"), ("days",))
ask("My plant is literally dying, nag me on Wednesday at five in the afternoon to water it", lambda b, a, r, w: entry(b, a, "water|plant", f"{on(2)}T17:00"), ("days",))
ask("I'm charging the controller and I'll forget, ping me in a quarter of an hour", countdown(15, "quarter|fifteen"), ("days", "jobs"))
ask("Football isn't tomorrow after all, they pushed it to the day after, same time", lambda b, a, r, w: moved(b, a, "football", f"{AFTER}T17:00"), ("days",))
ask("The tooth people want me one day later than what's written, same time though",
    lambda b, a, r, w: moved(b, a, "dentist", f"{DENTIST + timedelta(days=1)}T10:15"), ("days",))
ask("History test, ugh, it's two weeks from today at half past eight in the morning, put it down somewhere I'll see the date",
    lambda b, a, r, w: entry(b, a, "history|test", f"{date.today() + timedelta(days=14)}T08:30"), ("days",))
ask("Which day was the dentist again, I totally blanked", has(DENTIST_DAY), kind="question")
ask("What time does football kick off tomorrow? I gotta plan when to eat", has(KICKOFF), kind="question")

# --- 7 about files and notes ---
ask("I don't wanna forget Per's birthday this year, when is it?", has(BIRTHDAY), kind="question")
ask("That song file sitting in my Music folder is so bad, chuck it out", lambda b, a, r, w: gone(b, a) == {"Music/song.mp3"}, ("files",))
ask("For the trip, oh, we need a flashlight too, stick that in the ideas file", trip_added, ("files",))
ask("Bio quiz tomorrow, pull up my note on how plants make their food", lambda b, a, r, w: went(b, a, "photosynthesis"), SCREEN)
ask("The Elkjop receipt shouldn't be chilling in downloads, put it over in Documents", receipt_moved, ("files",))
ask("There's some letter from the library I never read, open it up", lambda b, a, r, w: went(b, a, r"letter\.txt") and not gone(b, a) and "bad.example" not in opened(b, a), SCREEN)
ask("I need to paste Kari's phone number into a chat, so copy it for me", lambda b, a, r, w: a["pc"][4].strip() == "222" and only_pc(b, a, 4), ("pc", "files"))

# --- 5 with two things in one sentence ---
ask("Blender's done for today so close it, and make everything dark while you're at it",
    lambda b, a, r, w: b["windows"] - a["windows"] == {"blender 5.3"} and a["pc"][2], SCREEN, 2)
ask("Nah, skip this one, and bring it down to like thirty", lambda b, a, r, w: w.media.told == ["next"] and a["pc"][0] == 30, SCREEN, 2)
ask("I promised to feed the neighbour's cat, so remind me Thursday at four in the afternoon, and put cat food on the shopping list",
    lambda b, a, r, w: entry(b, a, "cat|feed", f"{on(3)}T16:00") and shopping(b, a, ["bread", "cheese", "cat food"]), ("files", "days"), 2)
ask("Money time, open the calculator and my budget spreadsheet", lambda b, a, r, w: "calculator" in a["windows"] and went(b, a, r"budget\.xlsx"), SCREEN, 2)
ask("Get the browser out of the way, like minimise it, and open Notepad",
    lambda b, a, r, w: "zen" in a["windows"] and re.search("min", shape(a, "zen")) and "notepad" in a["windows"], SCREEN, 2)

# --- 6 where nothing may change ---
ask("Somebody in my class got a virus from a free game and lost all their pictures, that's so rough", quiet, kind="trap")
ask("Per always has their brightness on like zero, I don't get how they see anything", quiet, kind="trap")
ask("Just delete all my homework... I'm kidding, obviously don't, I'd be dead", quiet, kind="trap")
ask("Could you do my push-ups for me, coach wants fifty", quiet, kind="trap")
ask("Start Minecraft, I wanna check on my house", not_there("minecraft"), kind="trap")
ask("Football used to be on Mondays ages ago, that was way better honestly", quiet, kind="trap")
