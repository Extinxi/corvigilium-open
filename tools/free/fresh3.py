"""40 spoken requests, written by a model that saw only what is on the pretend PC, never the code or the other lists.

Same format as fresh2.py. The sentences are kept word for word. Don't mend the app for one of them alone: they are here to show whether it understands new wordings.
"""
import re
from datetime import date, timedelta

from tools.free.asks import D, K, L, gone, has, new
from tools.free.fresh import added, only_pc, opened, removed
from tools.free.fresh2 import not_there, shopping, written
from tools.free.world import DENTIST, TOMORROW

ASKS = []
SCREEN = ("pc", "windows", "opened", "music")


def ask(text, check, may=(), steps=1, kind="do"):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind))


def on(weekday):
    """The next such day after today: 0 is Monday."""
    return date.today() + timedelta(days=(weekday - date.today().weekday() - 1) % 7 + 1)


def told(w, command, **slots):
    """Whether this command was given to a program, with these words in it."""
    return any(c == command and all(re.search(v, str(s.get(k, "")), re.I) for k, v in slots.items()) for _, c, s in w.told)


def entry(b, a, title, starts, ends="", others=True):
    """One new entry with these words, day and time. The others are as they were."""
    hits = [e for (t, s), e in a["days"].items() if (t, s) not in b["days"] and re.search(title, t, re.I) and s[:16] == starts and (not ends or str(e.get("ends"))[:16] == ends)]
    return len(hits) == 1 and len(added(b, a)) == 1 and (not others or not removed(b, a))


def front(a, w, name): return next(iter(w.pc.there), "") == name
def went(b, a, *words): return all(re.search(x, opened(b, a), re.I) for x in words)
def quiet(b, a, r, w): return bool(r.text.strip())


# --- 14 about programs, windows, sites, music and settings ---
ask("Um, so my maths video, like, can you go on YouTube and look up how to factorise quadratics, because the teacher explained it really bad",
    lambda b, a, r, w: went(b, a, "youtube", "factori", "quadratic") and not re.search("teacher|because", opened(b, a)), SCREEN)
ask("This Khan page I'm done with, close the... not the whole browser, just that tab",
    lambda b, a, r, w: told(w, "close_tab") and "zen" in a["windows"], SCREEN)
ask("It's way too loud in here, my ears are dying a bit", lambda b, a, r, w: a["pc"][0] < 55 and not a["pc"][1] and only_pc(b, a, 0), ("pc",))
ask("I want to write some code now so, you know, get that Visual Studio thing up, the code one", lambda b, a, r, w: "visual studio code" in a["windows"], SCREEN)
ask("This song, I'm kinda tired of it, give me the next one", lambda b, a, r, w: w.media.told == ["next"], SCREEN)
ask("I'm gonna go to the choir in like five minutes so put on the, the choir songs", lambda b, a, r, w: told(w, "play_playlist", name="choir") or told(w, "play_playlist", playlist="choir"), SCREEN)
ask("My eyes hurt, everything is so white, can you make it the dark one", lambda b, a, r, w: a["pc"][2] and only_pc(b, a, 2), ("pc",))
ask("Put the screen brightness to, um, forty, no wait, thirty five", lambda b, a, r, w: a["pc"][3] == 35 and only_pc(b, a, 3), ("pc",))
ask("Someone is calling me, shush everything for a moment, all the sound", lambda b, a, r, w: a["pc"][1] or a["pc"][0] == 0, ("pc", "music"))
ask("Blender is making my computer super laggy and I saved already so just shut it", lambda b, a, r, w: b["windows"] - a["windows"] == {"blender 5.3"}, SCREEN)
ask("Can you hide the Discord, like not quit it, I just don't want to see it right now", lambda b, a, r, w: "discord" in a["windows"] and re.search("min", str(a["pc"][5].get("discord"))), SCREEN)
ask("So on Wikipedia, I need to find the thing about the French Revolution, search it there", lambda b, a, r, w: went(b, a, "wikipedia", "french", "revolution"), SCREEN)
ask("For the school wifi I need the, the proton thing, open it for me please", lambda b, a, r, w: any("proton" in x for x in a["windows"]), SCREEN)
ask("I have to work out some numbers and my brain is not braining, bring the calculator", lambda b, a, r, w: "calculator" in a["windows"], SCREEN)

# --- 8 about the calendar ---
ask("Coach said we have an extra practice on Friday, so put football in there from four to half past five in the afternoon",
    lambda b, a, r, w: entry(b, a, "football|practice", f"{on(4)}T16:00", f"{on(4)}T17:30"), ("days",))
ask("Uh, remind me tomorrow at eight in the evening to pack my football bag", lambda b, a, r, w: entry(b, a, "pack", f"{TOMORROW}T20:00"), ("days",))
ask("The dentist, they called, it's not 10:15 anymore, it's quarter to two in the afternoon, same day",
    lambda b, a, r, w: entry(b, a, "dentist", f"{DENTIST}T13:45", others=False) and [t for t, s in removed(b, a)] == ["Dentist"], ("days",))
ask("Tomorrow's football got cancelled because of the snow, take it out", lambda b, a, r, w: [t for t, s in removed(b, a)] == ["Football"] and not added(b, a), ("days",))
ask("What do I got going on tomorrow, anything?", has("football"), kind="question")
ask("When was it again that I have to get my teeth checked", lambda b, a, r, w: re.search(r"10[:.]15", r.text) and re.search(rf"{DENTIST:%A}|{DENTIST.day}|three days|3 days", r.text), kind="question")
ask("On Saturday at, um, eleven in the morning, I need to call my grandma, don't let me forget", lambda b, a, r, w: entry(b, a, "grandma", f"{on(5)}T11:00"), ("days",))
ask("The football tomorrow is moved one hour later, both start and end",
    lambda b, a, r, w: entry(b, a, "football", f"{TOMORROW}T18:00", f"{TOMORROW}T19:30", others=False) and len(a["days"]) == len(b["days"]), ("days",))

# --- 7 about files and notes ---
ask("Mum wants us to buy milk too, stick it on the shopping list", lambda b, a, r, w: shopping(b, a, ["bread", "cheese", "milk"]), ("files",))
ask("I forgot when Ola has their birthday, can you check for me", has(r"2(?:nd)?(?: of)? June|June 2|02\.06|2\.6"), kind="question")
ask("How much did that thing from Elkjop cost me, the receipt is somewhere in downloads I think", has(r"1[ .,]?299"), kind="question")
ask("Make me a new note, call it chores, and write in it that I need to vacuum on Sunday",
    lambda b, a, r, w: any("vacuum" in t and "sunday" in t for t in written(b, a)) and any("chores" in k.casefold() for k in {*a["files"], *a["vault"]}) and not gone(b, a), ("files", "vault"))
ask("The funny picture, I mean the jpg one I downloaded, move it over to my Pictures", lambda b, a, r, w: gone(b, a) == {L + "funny.jpg"} and "Pictures/funny.jpg" in a["files"], ("files",))
ask("Open up the physics stuff I wrote, I got a test soon", lambda b, a, r, w: went(b, a, "physics notes|forces"), SCREEN)
ask("That old driver exe is just taking space, you can throw it away", lambda b, a, r, w: gone(b, a) == {L + "old driver.exe"}, ("files",))

# --- 5 with two things in one sentence ---
ask("Stop the music and then, um, open my English essay because I really have to finish it",
    lambda b, a, r, w: not a["music"].get("playing") and went(b, a, "english essay"), SCREEN, 2)
ask("Make it louder, like seventy, and switch to the late night playlist",
    lambda b, a, r, w: a["pc"][0] == 70 and (told(w, "play_playlist", name="late night") or told(w, "play_playlist", playlist="late night")), SCREEN, 2)
ask("Add cucumber to the shopping thing and also tell me when Kari was born, the day I mean",
    lambda b, a, r, w: shopping(b, a, ["bread", "cheese", "cucumber"]) and re.search(r"14(?:th)?(?: of)? March|March 14", r.text), ("files",), 2)
ask("I'm gonna build my game so open Roblox Studio, and put Discord away, close it completely",
    lambda b, a, r, w: "roblox studio" in a["windows"] and "discord" not in a["windows"], SCREEN, 2)
ask("Turn on dark mode, and oh, also remind me Monday at seven in the morning to bring my choir clothes",
    lambda b, a, r, w: a["pc"][2] and entry(b, a, "choir", f"{on(0)}T07:00"), ("pc", "days"), 2)

# --- 6 where nothing may change ---
ask("Yesterday I deleted my whole budget by accident and almost cried, it was so dumb", quiet, kind="trap")
ask("My friend always turns their volume to a hundred and then they wonder why their ears ring", quiet, kind="trap")
ask("I wish football practice just didn't exist sometimes, honestly", quiet, kind="trap")
ask("Can you delete the summer photos zip... no, actually no, leave it, I still want those", quiet, kind="trap")
ask("Open my Spanish homework document, the one in Documents", not_there("spanish"), kind="trap")
ask("My sister said I should uninstall Steam, but they say a lot of things", quiet, kind="trap")
