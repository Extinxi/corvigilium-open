"""Twelve sentences written before anything was run on them, about what was mended after the first days of real use. Used once, on 28 December 2026."""
import re

from tools.free.fresh import added
from tools.free.fresh3 import SCREEN, on, quiet
from tools.free.fresh6 import searched
from tools.free.fresh7 import before, nothing_promised, stopped_music

ASKS = []


def ask(text, check, may=(), steps=1, kind="do", ready=None):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind, ready=ready))


def stopped(b, a, r, w): return r.by in (None, "command") and a["windows"] == b["windows"]
def whole_day(word, day): return lambda b, a, r, w: [(word in t.lower(), s) for t, s in added(b, a)] == [(True, str(on(day)))]


ask("No, no, that's not what I meant, stop", stopped, ("music",))
ask("Oh, you can stop now, thanks", stopped, ("music",))
ask("Put on whatever, I just want some music in the background", lambda b, a, r, w: a["music"].get("playing") is True or "which playlist" in r.text.lower(), SCREEN, ready=stopped_music)
ask("Fire up Liner and put on Choir", lambda b, a, r, w: "choir" in str(a["music"].get("title", "")).lower(), SCREEN, ready=stopped_music)
ask("Look up Kristofer Nyhaim on the web, it's spelled N Y H E I M", lambda b, a, r, w: searched(b, a, w, "nyheim") and not searched(b, a, w, "nyhaim"), SCREEN)
ask("Google the band Zorvex, Z O R V E K S", lambda b, a, r, w: searched(b, a, w, "zorveks"), SCREEN)
ask("I have to bring cupcakes to school on Wednesday, stick that in my calendar", whole_day("cupcake", 2), ("days",))
ask("Yeah, put that in", whole_day("grandma", 5), ("days",), ready=before("I'm visiting grandma on Saturday"))
ask("Get going on that thing we talked about and ping me when it's ready", nothing_promised, SCREEN, kind="trap")
ask("My brother never stops talking about his new bike", quiet, kind="trap")
