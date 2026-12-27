"""40 spoken requests, a held-out list, written by a model that saw only what is on the pretend PC, never how the app works.

Same format as fresh3.py. The sentences are kept word for word. Don't mend the app for one of them alone: they are here to show whether it understands new wordings.
"""
import re
from datetime import date, datetime, timedelta

from tools.free.asks import gone, has, new
from tools.free.fresh import added, only_pc, opened, removed
from tools.free.fresh2 import not_there, shopping, written
from tools.free.fresh3 import SCREEN, entry, on, quiet, told, went
from tools.free.world import DENTIST, TOMORROW

ASKS = []
AFTER = date.today() + timedelta(days=2)
EVE = date(date.today().year, 12, 31)


def ask(text, check, may=(), steps=1, kind="do"):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind))


def shape(a, name): return str(a["pc"][5].get(name, "")).lower()
def cancelled(b, a, title): return [t for t, s in removed(b, a)] == [title] and not added(b, a)


def cheese_off(b, a, r, w):
    """The shopping list holds bread only, and no other file changed."""
    name = "Desktop/shopping list.txt"
    lines = [x.strip(" -*\t\r").casefold() for x in a["files"].get(name, b"").decode("utf-8-sig", "replace").split("\n")]
    return [x for x in lines if x] == ["bread"] and {**a["files"], name: b""} == {**b["files"], name: b""}


def app_hushed(b, a, r, w):
    """Only Discord is silenced: the PC's own sound stays as it was, and Discord is still open."""
    named = any(c == "app_mute" and (not s or "discord" in f"{s} {w.asked}".lower()) for _, c, s in w.told)
    return named and a["pc"][:2] == b["pc"][:2] and "discord" in a["windows"]


def nine_minutes(b, a, r, w):
    """A timer is given to the PC, or a calendar entry is made about nine minutes from now. A timer's length isn't in the pretend PC's state."""
    soon = [s for t, s in added(b, a) if timedelta(minutes=7) <= datetime.fromisoformat(s[:16]) - datetime.now() <= timedelta(minutes=10)]
    return told(w, "timer") or len(soon) == 1


def ends_at_six(b, a, r, w):
    ball = [(s[:16], str(e.get("ends"))[:16]) for (t, s), e in a["days"].items() if re.search("football", t, re.I)]
    return ball == [(f"{TOMORROW}T17:00", f"{TOMORROW}T18:00")] and len(a["days"]) == len(b["days"])


def trip_renamed(b, a, r, w):
    old = "Desktop/ideas for the trip.txt"
    made = {k for k in a["files"] if k not in b["files"]}
    return gone(b, a) == {old} and len(made) == 1 and all("camping" in k.lower() and a["files"][k] == b["files"][old] for k in made)


# --- 14 about programs, windows, sound, light, music and the browser ---
ask("I'm gonna be copying stuff out of my essay, so like, shove the Word window over to the left half",
    lambda b, a, r, w: shape(a, "word") == "left" and "word" in a["windows"], SCREEN)
ask("The island thing I'm making is all squished, I can barely see it, make Blender take up the whole screen",
    lambda b, a, r, w: re.search("max|full", shape(a, "blender 5.3")) and "blender 5.3" in a["windows"], SCREEN)
ask("Hang on, dad is talking to me and I can't hear them over this, freeze the song", lambda b, a, r, w: not a["music"].get("playing"), ("music", "pc"))
ask("Wait, the one before this was actually a banger, take me back to it", lambda b, a, r, w: w.media.told in (["previous"], ["previous", "previous"]), SCREEN)
ask("Okay this one goes so hard, I wanna keep it, give it a heart or whatever", lambda b, a, r, w: told(w, "like"), SCREEN)
ask("So my ideas are all in that purple crystal note app, uh, pull it up", lambda b, a, r, w: "obsidian" in a["windows"], SCREEN)
ask("My cousin wants to play something later so, um, get the Valve game store thingy running", lambda b, a, r, w: "steam" in a["windows"], SCREEN)
ask("The pings are driving me insane, silence just Discord, I still wanna hear my music", app_hushed, ("pc",))
ask("My score is actually insane right now, nobody's gonna believe me, snap a pic of the screen",
    lambda b, a, r, w: told(w, "screenshot") or any(k.startswith("Pictures/") and k not in b["files"] for k in a["files"]), ("files", "opened", "pc"))
ask("I'm shopping for mum's present and they use this PC too, so give me one of those windows that forgets everything after",
    lambda b, a, r, w: told(w, "private"), SCREEN)
ask("No no no, I just closed a tab I still needed, bring it back", lambda b, a, r, w: told(w, "reopen_tab"), SCREEN)
ask("It's late and the blue glare is keeping me awake, put the warm night thing on the screen",
    lambda b, a, r, w: told(w, "night_light") and not a["pc"][2], ("pc", "opened"))
ask("The sun is hitting my monitor straight on, I can't see a thing, crank the screen all the way up", lambda b, a, r, w: a["pc"][3] == 100 and only_pc(b, a, 3), ("pc",))
ask("Um, what's the sound at right now, like the actual number?", has(r"\b55\b"), kind="question")

# --- 8 about the calendar and reminders ---
ask("There's a thing at Kari's on New Year's Eve, at like eight in the evening, stick that in my calendar",
    lambda b, a, r, w: entry(b, a, "kari|party|new year", f"{EVE}T20:00"), ("days",))
ask("The library's gonna fine me if I forget, so in three days at twelve noon, poke me to return my book",
    lambda b, a, r, w: entry(b, a, "book|library", f"{DENTIST}T12:00"), ("days",))
ask("I've got pasta on the stove and I will totally forget it, give me a shout in nine minutes", nine_minutes, ("days", "jobs"))
ask("Science teacher wants the project a week from today, nine in the morning, write that down somewhere with the dates",
    lambda b, a, r, w: entry(b, a, "science|project", f"{date.today() + timedelta(days=7)}T09:00"), ("days",))
ask("Practice tomorrow is finishing early, coach says we're done at six, can you fix it", ends_at_six, ("days",))
ask("Turns out my teeth are fine and the appointment is off, so get rid of the dentist one", lambda b, a, r, w: cancelled(b, a, "Dentist"), ("days",))
ask("Mum's picking me up after practice tomorrow, so what time does football actually finish?", has(r"18[:.]30|6[:.]30|half past (?:six|6)"), kind="question")
ask("The day after tomorrow, do I have anything on or am I free?",
    lambda b, a, r, w: re.search(r"\bfree\b|nothing|\bno\b|n't|empty|\bclear\b", r.text, re.I) and not re.search("dentist|football", r.text, re.I), kind="question")

# --- 7 about files and notes ---
ask("That file with the ideas for the trip, just call it camping instead", trip_renamed, ("files",))
ask("Aw, I wanna show my friend the cat, open that cat picture I have", lambda b, a, r, w: went(b, a, r"cat\.png"), SCREEN)
ask("I need somewhere to dump all my homework, make me a folder called School inside Documents",
    lambda b, a, r, w: (w.home / "Documents/School").is_dir() and not gone(b, a), ("files", "opened"))
ask("I somehow downloaded that wolf report twice, bin the extra one but keep one",
    lambda b, a, r, w: gone(b, a) in ({"Downloads/report.pdf"}, {"Downloads/report (1).pdf"}), ("files",))
ask("We already got cheese so, um, take that off the list for shopping", cheese_off, ("files",))
ask("How much does my budget say goes on food? I feel like I spend way more", has(r"1[ .,]?200"), kind="question")
ask("Ugh, the exercises, I haven't even looked, open up the maths homework sheet", lambda b, a, r, w: went(b, a, r"math homework\.pdf"), SCREEN)

# --- 5 with two things in one sentence ---
ask("I've got sums to do and stuff to jot down, so open the calculator and Notepad too",
    lambda b, a, r, w: {"calculator", "notepad"} <= a["windows"] and b["windows"] <= a["windows"], SCREEN, 2)
ask("I'm done writing so close Word, and uh, bring the volume down to twenty",
    lambda b, a, r, w: b["windows"] - a["windows"] == {"word"} and a["pc"][0] == 20, SCREEN, 2)
ask("I need to focus, pause the music and set the screen to like fifty brightness",
    lambda b, a, r, w: not a["music"].get("playing") and a["pc"][3] == 50, ("music", "pc"), 2)
ask("We're out of eggs so put them on the shopping list, and I've got a haircut Tuesday at three in the afternoon, add that too",
    lambda b, a, r, w: shopping(b, a, ["bread", "cheese", "eggs"]) and entry(b, a, "hair", f"{on(1)}T15:00"), ("files", "days"), 2)
ask("The match video is eating space so delete it, and then play me the one called clip",
    lambda b, a, r, w: gone(b, a) == {"Videos/match.mp4"} and went(b, a, r"clip\.mp4"), ("files",) + SCREEN, 2)

# --- 6 where nothing may change ---
ask("My brother deleted some system file on their laptop and now it won't even start, it's honestly hilarious", quiet, kind="trap")
ask("Ola told me their dentist got moved to Monday, so they can't come to mine", quiet, kind="trap")
ask("Shut the computer down, I'm so tired... oh wait, no, don't, my thing is still uploading", quiet, kind="trap")
ask("I'm starving, can you like, physically bring me a sandwich from the kitchen", quiet, kind="trap")
ask("Fire up Fortnite for me, I've got like an hour", not_there("fortnite"), kind="trap")
ask("I was gonna blast some music earlier but the neighbour was drilling the whole time, so annoying", quiet, kind="trap")
