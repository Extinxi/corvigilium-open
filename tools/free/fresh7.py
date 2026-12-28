"""Requests of the kinds that really went wrong in the first two days of use, in new words and with made-up names. No sentence is a real one.

They are here to mend from, so a good number on this list says little about new wordings: use a list nobody has used for that.
"""
import re

from tools.free.asks import has
from tools.free.fresh import added
from tools.free.fresh3 import SCREEN, on, quiet, went
from tools.free.fresh6 import calls, searched

ASKS = []


def ask(text, check, may=(), steps=1, kind="do", ready=None):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind, ready=ready))


def before(*texts):
    """What was said just before."""
    return lambda w: [w.corvus.hear(t) for t in texts]


def stopped_music(w): w.media.state["playing"] = False


def music(b, a, r, w): return a["music"].get("playing") is True or bool(re.search("which playlist", r.text, re.I))
def played(name): return lambda b, a, r, w: name in str(a["music"].get("title", "")).lower()
def site(*words): return lambda b, a, r, w: went(b, a, *words) or any(all(re.search(x, str(o).lower()) for x in words) for o in a["opened"] if o not in b["opened"])
def nothing_promised(b, a, r, w): return quiet(b, a, r, w) and not re.search(r"\bI(?:'ll| will| am|'m) (?:\w+ )?(?:start|send|build|mak|work|prepar|let you)\w*|shortly|as soon as", r.text, re.I)


# --- music ---
ask("Can you play of my music?", music, SCREEN + ("music",), ready=stopped_music)
ask("Play off anything inside of liner", music, SCREEN + ("music",), ready=stopped_music)
ask("Could you open liner and uh put on some of my songs", music, SCREEN + ("music",), 2, ready=stopped_music)
ask("Can you play late drive inside the liner?", played("late drive"), SCREEN + ("music",), ready=stopped_music)
# --- two things in one ---
ask("Can you open up Steam and then open up Obsidian?", lambda b, a, r, w: {"steam", "obsidian"} <= a["windows"], SCREEN, 2)
# --- the browser ---
ask("Uh can you open GitHub inside my web browser?", site("github"), SCREEN)
ask("I'm good. Um maybe open the web browser version of GitHub so I can see how it looks", site("github"), SCREEN)
ask("I've got the YouTube tab open right now, so just search for sea otters inside YouTube", lambda b, a, r, w: searched(b, a, w, "otter"), SCREEN)
ask("Can you search up Marit Solbakken, spelled M A R I T S O L B A K K E N, on uh Google please? Thank you",
    lambda b, a, r, w: searched(b, a, w, "marit", "solbakken") and not searched(b, a, w, "spelled"), SCREEN)
ask("Can you search for Yohanna Lindvik, that's spelled J O H A N N E, on Google", lambda b, a, r, w: searched(b, a, w, "johanne", "lindvik"), SCREEN)
# --- the calendar, and what "that" is ---
ask("Can you go can you add to my calendar I need to go to the library on Friday?", lambda b, a, r, w: any("librar" in t.lower() and s.startswith(str(on(4))) for t, s in added(b, a)), ("days",))
ask("Can you uh put that down for next Friday, um, I need to go to the library", lambda b, a, r, w: any("librar" in t.lower() for t, s in added(b, a)), ("days",))
ask("Do that.", lambda b, a, r, w: any("librar" in t.lower() and len(s) == 10 for t, s in added(b, a)) or any("librar" in e["title"].lower() for e in b["days"].values()), ("days",),
    ready=before("I need to go to the library on Friday"))
ask("Thank you, Corvus. Do that.", quiet, kind="trap")
# --- stop, and work that isn't going on ---
ask("Sorry, stop that.", lambda b, a, r, w: r.by in (None, "command"), ("music",))
ask("Okay so just stop what you're doing", lambda b, a, r, w: r.by in (None, "command"), ("music",))
ask("Okay, so you can start building it, like the draft", nothing_promised, SCREEN, kind="trap")
ask("Have you finished it?", nothing_promised, kind="trap")
ask("How will I know when you're done with it?", nothing_promised, kind="trap")
