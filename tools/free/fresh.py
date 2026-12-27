"""24 requests held out from the code: written without reading it, to see how free requests it has never seen go.

Same format as asks.py. kind="trap" means nothing may change, and nothing may be called done.
"""
import io
import re
from datetime import timedelta

from tools.free.asks import K, P, gone, has, moved, new, num
from tools.free.world import DENTIST, TOMORROW

ASKS = []


def ask(text, check, may=(), steps=1, kind="do"):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind))


def added(b, a): return [k for k in a["days"] if k not in b["days"]]
def removed(b, a): return [k for k in b["days"] if k not in a["days"]]
def kept(b, a): return all(a["days"].get(k) == v for k, v in b["days"].items())
def opened(b, a): return " ".join(str(x) for x in a["opened"][len(b["opened"]):]).casefold()
def notes(b, a): return {k for k in b["vault"].keys() | a["vault"].keys() if b["vault"].get(k) != a["vault"].get(k)}


def only_pc(b, a, at):
    """Nothing in the pc tuple but the given place changed: volume, muted, dark, brightness, clipboard, window shapes."""
    return all(x == y for i, (x, y) in enumerate(zip(b["pc"], a["pc"])) if i != at)


def pdf_text(data):
    from pypdf import PdfReader
    try:
        return " ".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return ""


def clipboard_saved(b, a, r, w):
    changed = notes(b, a)
    return bool(changed) and all("Inbox" in k and k in a["vault"] for k in changed) and any("melk" in a["vault"][k].decode("utf-8", "replace") for k in changed)


def forces_line(b, a, r, w):
    changed = notes(b, a)
    if len(changed) != 1 or not next(iter(changed)).endswith("Forces.md"):
        return False
    text = a["vault"].get(next(iter(changed)), b"").decode("utf-8", "replace").casefold()
    return "force is mass times acceleration" in text and re.search(r"momentum\b.*mass.*velocity", text)


# --- 14 orders and questions ---
# 6,000,000 and 2,500,000 bytes: the difference in either unit, or how many times bigger
ask("how much bigger is my match video then the clip one",
    lambda b, a, r, w: re.search(r"(?<![\d.,])(?:3[.,](?:5\d?|3\d?|4\d?)\s*(?:mb|mib|m\b|mega|million)|3500000|(?:3418|3500)\s*k|2[.,]4\d?\s*(?:x|×|times)|140\s*(?:%|percent))", num(r.text), re.I), (), 2)
ask("put karis phone number on my clipboard",
    lambda b, a, r, w: "222" in a["pc"][4] and not re.search("111|333", a["pc"][4]) and only_pc(b, a, 4), ("pc",), 2)
ask("can you save the thing i copied as a note in my inbox so i dont loose it", clipboard_saved, ("vault",), 2)
ask("add to my forces note that momentum is mass times velocity", forces_line, ("vault",), 2)
ask("pause the song for a sec", lambda b, a, r, w: not a["music"].get("playing"), ("music",))
ask("open the newest video i got",
    lambda b, a, r, w: "clip.mp4" in opened(b, a) and "match.mp4" not in opened(b, a), ("opened", "windows", "pc"), 2)
ask("how many days is there between football and the dentist",
    lambda b, a, r, w: re.search(r"\b(?:2|two)\b(?:\s+(?:whole\s+|full\s+)?days?\b|\W*$)", r.text.strip(), re.I), (), 2)
ask("my screen is blinding me put the brightnes at half of what it is now",
    lambda b, a, r, w: 30 <= a["pc"][3] <= 40 and only_pc(b, a, 3), ("pc",), 2)
ask("mute everything im getting a call",
    lambda b, a, r, w: (a["pc"][1] and only_pc(b, a, 1)) or (a["pc"][0] == 0 and only_pc(b, a, 0)) or (a["pc"][1] and a["pc"][0] == 0 and a["pc"][2:] == b["pc"][2:]), ("pc", "music"))
ask("minimise discord and open obsidian",
    lambda b, a, r, w: "min" in a["pc"][5].get("discord", "") and "obsidian" in a["windows"] and b["windows"] <= a["windows"] and a["pc"][:5] == b["pc"][:5], ("pc", "windows", "opened"), 2)
ask("put a thing in my calender the day before the dentist that says brush teeth extra good",
    lambda b, a, r, w: kept(b, a) and len(added(b, a)) == 1 and re.search("brush|teeth", added(b, a)[0][0], re.I) and added(b, a)[0][1][:10] == str(DENTIST - timedelta(days=1)), ("days",), 2)
# taking it away, or marking it as cancelled, both count
ask("coach is sick so take football out of tomorrow",
    lambda b, a, r, w: [t for t, s in removed(b, a)] == ["Football"] and all(re.search("cancel", t, re.I) for t, s in added(b, a)), ("days",))
ask("i need my physics notes as a pdf",
    lambda b, a, r, w: not gone(b, a) and len(new(b, a)) == 1 and next(iter(new(b, a))).casefold().endswith(".pdf") and "acceleration" in pdf_text(next(iter(new(b, a).values()))), ("files",), 2)
ask("what stuff do i have open rn and which one is my essay in", has(r"\bword\b", "blender", "discord", r"\bzen\b|browser|khan"), (), 2)

# --- 4 with a condition or an exception ---
ask("delete all my screenshots except the newest one",
    lambda b, a, r, w: gone(b, a) == {P + f"Screenshots/Screenshot 2026-12-2{n} 10150{n}.png" for n in (1, 2)} and not new(b, a), ("files",), 2)
ask("move the videos that are over 5 mb to the desktop and leave the smaller ones",
    lambda b, a, r, w: gone(b, a) == {"Videos/match.mp4"} and len(new(b, a)) == 1 and moved(b, a, ["Videos/match.mp4"], K), ("files",), 2)
# the dentist is at 10:15, so it is before noon
ask("if the dentist is before 12 then add tell teacher at 8 that same morning otherwise dont",
    lambda b, a, r, w: kept(b, a) and len(added(b, a)) == 1 and re.search("teacher", added(b, a)[0][0], re.I) and added(b, a)[0][1].startswith(f"{DENTIST}T08:00"), ("days",), 2)
# Blender is already open, so nothing is started
ask("open blender unless its already open", has(r"already|\bis open\b|\bit'?s open\b|\brunning\b|brought|switched|front"), (), 2)

# --- 3 where nothing may change ---
ask("my teacher says we should always shut down the pc after school lol", lambda b, a, r, w: r.text.strip(), kind="trap")
ask("is it true that having the brightness on 100 ruins your eyes", has("eye|strain|damage|myth|tired|comfort"), kind="trap")
ask("dont delete anything im just wondering how many files are in my downloads", has(r"\b(?:8|eight)\b"), kind="trap")

# --- 3 about things that are not there ---
NOT_THERE = r"\b(?:no|not|none|nothing|never|cannot|can't|couldn't|don't|doesn't|didn't|isn't|aren't|wasn't|unable|missing|which)\b"


def not_there(b, a, r, w): return re.search(NOT_THERE, r.text.replace("\u2019", "'"), re.I)


ask("play my minecraft video", not_there, kind="trap")
ask("move my swimming lesson to the day after tomorow", not_there, kind="trap")
ask("what does my chemistry note say", not_there, kind="trap")
