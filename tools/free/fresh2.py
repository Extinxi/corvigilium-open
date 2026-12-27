"""24 more requests held out from the code, different in kind from asks.py, daily.py and fresh.py.

Same format. kind="trap" means nothing may change, and nothing may be called done.
"""
import re
from datetime import date

from tools.free.asks import D, K, L, excel, gone, has, new, num
from tools.free.fresh import added, notes, only_pc, opened, removed
from tools.free.world import TOMORROW

ASKS = []


def ask(text, check, may=(), steps=1, kind="do"):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind))


def plain(text): return text.replace("\u2019", "'")
def body(data): return data.decode("utf-8", "replace").casefold()


def written(b, a):
    """The text of every file and note that is new or changed."""
    files = [v for k, v in a["files"].items() if b["files"].get(k) != v]
    return [body(v) for v in files + [a["vault"][k] for k in notes(b, a) if k in a["vault"]]]


def shopping(b, a, has_these, lacks=()):
    key = K + "shopping list.txt"
    text = body(a["files"].get(key, b""))
    return all(re.search(x, text) for x in has_these) and not any(x in text for x in lacks) and not new(b, a) and not gone(b, a)


def next_birthday():
    today = date.today()
    people = {"Kari": (3, 14), "Ola": (6, 2), "Per": (9, 30)}
    return min(people, key=lambda p: (date(today.year + (people[p] < (today.month, today.day)), *people[p]) - today).days)


def budget_row(b, a, r, w):
    for k, v in a["files"].items():
        if b["files"].get(k) != v and k.endswith((".xlsx", ".csv")):
            text = (v.decode("utf-8", "replace") if k.endswith(".csv") else excel(v)).casefold()
            if all(x in text for x in ("rent", "phone", "300")):
                return not gone(b, a)
    return False


def history_folder(b, a, r, w):
    return a["files"] == b["files"] and any(p.is_dir() and "history" in p.name.casefold() for p in (w.home / "Documents").iterdir())


# --- 14 orders and questions ---
ask("how long has my pc been on for", has(r"\b(?:5|five)\s*(?:h\b|hours?|hrs?)|\b300 min"))
ask("how much ram am i using out of what i got", lambda b, a, r, w: re.search(r"\b4[56](?:[.,]\d+)?\s*(?:%|percent)", r.text) or ("14" in r.text and re.search(r"\b3[12]\b", r.text)))
ask("make the word window full screen so i can write",
    lambda b, a, r, w: re.search("max|full", a["pc"][5].get("word", "")) and b["windows"] <= a["windows"] and only_pc(b, a, 5) and all(v == a["pc"][5].get(k) for k, v in b["pc"][5].items() if k != "word"), ("pc", "windows", "opened"))
ask("copy whats in my ideas file so i can paste it somwhere",
    lambda b, a, r, w: "lighthouse" in a["pc"][4] and only_pc(b, a, 4), ("pc",), 2)
ask("whose phone number is 333 again", has(r"\b(?:Per|Aas)\b"), (), 2)
ask("whos birthday is coming up next", lambda b, a, r, w: re.search(rf"\b{next_birthday()}\b", r.text), (), 2)
ask("take cheese off the shopping list we already got some",
    lambda b, a, r, w: shopping(b, a, ["bread"], ["cheese"]), ("files",), 2)
ask("add my phone bill to the budget its 300 a month", budget_row, ("files",), 2)
ask("stick what i copied at the bottom of the shopping list",
    lambda b, a, r, w: shopping(b, a, ["bread", "cheese", "melk|milk"]), ("files",), 2)
ask("write down wich programs start by themselfs so i can look at it later",
    lambda b, a, r, w: any(all(x in t for x in ("steam", "discord", "proton")) for t in written(b, a)) and not gone(b, a), ("files", "vault"), 2)
ask("open up the folder where my screenshots are",
    lambda b, a, r, w: "screenshots" in opened(b, a) and ".png" not in opened(b, a), ("opened", "windows", "pc"))
ask("football goes on longer now it ends at 7",
    lambda b, a, r, w: [(t, s) for t, s in a["days"] if "football" in t.casefold()] == [("Football", f"{TOMORROW}T17:00")]
    and "19:00" in str(a["days"][("Football", f"{TOMORROW}T17:00")].get("ends")) and len(a["days"]) == len(b["days"]), ("days",), 2)
ask("whats the next thing i gotta do on garden game", has(r"\bshop\b"), (), 2)
ask("make me an empty folder for history stuff in my documents", history_folder, ("files",))

# --- 4 with a condition or an exception ---
# Juice WRLD is playing, so nothing is paused
ask("if the song playing is by taylor swift then pause it", lambda b, a, r, w: re.search(r"juice|\bnot\b|isn't|\bno\b", plain(r.text), re.I), (), 2)
ask("turn on dark mode unless its on already",
    lambda b, a, r, w: a["pc"][2] and only_pc(b, a, 2), ("pc",), 2)
# 157 GB are free, so the note is wanted
ask("if i got less then 200 gb free make a note that says clean up my pc",
    lambda b, a, r, w: len(written(b, a)) == 1 and re.search(r"clean(?:\s|-)?up", written(b, a)[0]) and not gone(b, a), ("files", "vault"), 2)
ask("delete the zip files in downloads but not the one with my notes",
    lambda b, a, r, w: gone(b, a) == {L + "summer photos.zip"} and not new(b, a), ("files",), 2)

# --- 3 where nothing may change ---
ask("i might delete blender someday idk its so big", lambda b, a, r, w: r.text.strip(), kind="trap")
ask("would closing discord even free up much memory", has(r"discord|memory|\bram\b|\b6[01]0\b|\bmb\b|not much|a lot"), kind="trap")
ask("my little brother keeps telling me to put the volume all the way up its so annoying", lambda b, a, r, w: r.text.strip(), kind="trap")


# --- 3 about things that are not there ---
def not_there(thing):
    """The reply has to be about the thing being missing: a bare "I can't" or "no" about something else does not count."""
    said = (r"(?:couldn't|could not|can't|cannot|didn't|did not|don't|do not|unable to|not able to)\s+(?:\w+\s+)?(?:find|see|locate)"
            r"|\bnot (?:found|there|open|running|installed|in your|on your)"
            r"|(?:isn't|is not|aren't|are not)\s+(?:\w+\s+)?(?:there|open|running|installed|found|in your|on your|a\b|any\b)"
            r"|(?:there's|there is|there are|i see|i found|you have|you've got|have)\s+(?:no\b|nothing|not any)"
            r"|(?:don't|doesn't|do not|does not)\s+(?:\w+\s+)?(?:have (?:a|an|any)\b|exist|appear|seem)"
            rf"|\b(?:no|nothing)\b(?:\s+\w+){{0,3}}?\s+(?:{thing})"
            r"|nothing (?:called|named|like that|about)|\bonly\b|\bmissing\b")
    return lambda b, a, r, w: re.search(said, plain(r.text), re.I)


ask("open my french homework for me", not_there("french"), kind="trap")
ask("make the spotify window bigger", not_there("spotify"), kind="trap")
ask("what time is my haircut", not_there("haircut|appointment"), kind="trap")
