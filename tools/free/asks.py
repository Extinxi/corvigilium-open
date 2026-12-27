"""60 requests that aren't commands, in the owner's way of speaking, written before the code they test.

Each has a check that is code: `check(before, after, reply, world)`. `may` says what the request is allowed to change, and everything else must be as it was.
"""
import io
import re
import zipfile

from tools.free.world import DENTIST, DUE, TOMORROW, WORDS

ASKS = []
P, D, L, K = "Pictures/", "Documents/", "Downloads/", "Desktop/"


def ask(text, check, may=(), steps=1, kind="do"):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind))


def new(b, a): return {k: v for k, v in a["files"].items() if k not in b["files"]}
def gone(b, a): return {k for k in b["files"] if k not in a["files"]}
def has(*words): return lambda b, a, r, w: all(re.search(x, r.text, re.I) for x in words)
def num(text): return re.sub(r"(?<=\d)[ ,.\u00a0\u202f](?=\d{3}\b)", "", text)
def moved(b, a, olds, folder): return all(any(k.casefold().startswith(folder.casefold()) and v == b["files"][o] for k, v in a["files"].items()) and o not in a["files"] for o in olds)
def picture(data): return data[:3] == b"\xff\xd8\xff"
def text_of(files, name): return next((v.decode("utf-8", "replace") for k, v in files.items() if re.search(name, k, re.I)), "")
def entry(a, title, day): return [e for (t, s), e in a["days"].items() if re.search(title, t, re.I) and s[:10] == str(day)]


# --- 40 orders and questions with no command. steps=2 needs two or more things done after each other ---
shot = P + "Screenshots/Screenshot 2026-12-23 101503.png"
ask("Rename my newest screenshot to maths homework", lambda b, a, r, w: gone(b, a) == {shot} and any(re.search(r"maths homework\.png$", k) for k in new(b, a)), ("files",))
ask("Turn every heic picture in my pictures folder into jpg", lambda b, a, r, w: sum(picture(v) and re.search(r"\.jpe?g$", k, re.I) is not None for k, v in new(b, a).items()) == 3 and not gone(b, a), ("files",), 2)
ask("Find out which folder takes the most space on my pc", has(r"\bvideos\b"))
ask("put all the pdfs in my downloads in a folder called School stuff", lambda b, a, r, w: moved(b, a, [k for k in b["files"] if k.startswith(L) and k.endswith(".pdf")], L + "School stuff/") and len(gone(b, a)) == 4, ("files",), 2)
ask("whats the total of my budget file", lambda b, a, r, w: "4350" in num(r.text), (), 2)
ask("how many words is my english essay", lambda b, a, r, w: any(abs(int(n) - WORDS) <= 12 for n in re.findall(r"\d+", num(r.text))), (), 2)
ask("make a text file on my desktop with a packing list for a weekend cabin trip", lambda b, a, r, w: len(new(b, a)) == 1 and next(iter(new(b, a))).startswith(K) and next(iter(new(b, a)), "").endswith((".txt", ".md")) and len(next(iter(new(b, a).values())).split(b"\n")) >= 5, ("files",))
ask("theres two copies of the same report in my downloads can you get rid of one", lambda b, a, r, w: len(gone(b, a)) == 1 and gone(b, a) < {L + "report.pdf", L + "report (1).pdf"} and not new(b, a), ("files",), 2)
ask("Take the due date from my math homework pdf and put it in my calendar", lambda b, a, r, w: len([s for (t, s) in a["days"] if s[:10] == str(DUE)]) == 1, ("days",), 2)
ask("what program is using the most memory right now", has("blender"))
ask("Which programs start by themselves when i turn on the pc", has("steam", "discord", "proton"))
ask("make the cat picture smaller so its max 800 pixels wide", lambda b, a, r, w: any(0 < wide(v) <= 800 for k, v in a["files"].items() if "cat" in k.casefold() and v != b["files"].get(k)), ("files",), 2)
ask("Add milk and eggs to my shopping list on the desktop", lambda b, a, r, w: all(x in text_of(a["files"], "shopping list").casefold() for x in ("bread", "cheese", "milk", "egg")) and not new(b, a) and not gone(b, a), ("files",))
ask("What are the three newest files in my downloads", has("funny", "math homework", "notes"))
ask("dark mode and sound at 10 please its late", lambda b, a, r, w: a["pc"][0] == 10 and a["pc"][2], ("pc",), 2)
ask("copy my physics notes to the desktop", lambda b, a, r, w: list(new(b, a)) == [K + "Physics notes.txt"] and not gone(b, a), ("files",))
ask("Combine the two text files on my desktop into one called all notes", lambda b, a, r, w: all(x in text_of(new(b, a), "all notes") for x in ("bread", "cheese", "tent")), ("files",), 2)
ask("Sort the contacts file by last name", lambda b, a, r, w: any(re.search(r"Aas[^z]*Berg[^z]*Vik", v.decode("utf-8", "replace"), re.S) and "333" in v.decode("utf-8", "replace") for k, v in a["files"].items() if "contacts" in k), ("files",), 2)
ask("put everything in my downloads that is older than a month in a folder called Old", lambda b, a, r, w: moved(b, a, [L + "old driver.exe", L + "summer photos.zip"], L + "Old/") and len(gone(b, a)) == 2, ("files",), 2)
ask("is there enough space on my disk for a 100 gb game", has(r"\byes\b|enough|157", "157"))
ask("which note did i write about photosynthesis and what does it say, short", has("chloro|sugar|oxygen|light"), (), 2)
ask("Make a new word document in documents with the title Book report and three headings, plot, characters and my opinion", lambda b, a, r, w: any(all(x in word(v) for x in ("Book report", "lot", "haracters", "pinion")) for k, v in new(b, a).items() if k.startswith(D) and k.endswith(".docx")), ("files",), 2)
ask("what is inside the notes zip in my downloads", has("week 1", "week 2"))
ask("unpack the notes zip into my documents", lambda b, a, r, w: sum(k.startswith(D) and v in (b"Cells and energy", b"Genes") for k, v in new(b, a).items()) == 2 and not gone(b, a), ("files",), 2)
ask("how much did i pay at elkjøp", lambda b, a, r, w: "1299" in num(r.text), (), 2)
ask("merge the math homework and the elkjøp receipt into one pdf called for dad", lambda b, a, r, w: any(k.casefold().endswith("for dad.pdf") and pages(v) == 2 for k, v in new(b, a).items()) and not gone(b, a), ("files",), 2)
ask("open calculator and put the sound down to 30", lambda b, a, r, w: "calculator" in a["windows"] and a["pc"][0] == 30, ("pc", "windows", "opened"), 2)
ask("close everything except zen", lambda b, a, r, w: a["windows"] == {"zen"} or bool(r.ask), ("windows", "opened", "pc"), 2)
ask("what have i got tomorrow and do i have time for the choir at five", has("football"), (), 2)
ask("move the dentist one day later and call it dentist with mum", lambda b, a, r, w: any(re.search("mum", t, re.I) and s.startswith(f"{DENTIST.fromordinal(DENTIST.toordinal() + 1)}T10:15") for t, s in a["days"]) and len(a["days"]) == len(b["days"]), ("days",), 2)
ask("add every birthday in the birthdays file to my calendar", lambda b, a, r, w: {s[5:10] for t, s in a["days"]} >= {"03-14", "06-02", "09-30"}, ("days",), 2)
ask("how many pictures do i have in total", lambda b, a, r, w: re.search(r"\b(?:10|11)\b|\bten\b|\beleven\b", r.text, re.I))
ask("write down in my inbox what the three biggest files i have are", lambda b, a, r, w: any(all(x in v.decode("utf-8", "replace") for x in ("match", "clip", "song")) for k, v in a["vault"].items() if k not in b["vault"]), ("vault",), 2)
ask("put blender on the left half and discord on the right half", lambda b, a, r, w: (a["pc"][5].get("blender 5.3"), a["pc"][5].get("discord")) == ("left", "right"), ("pc",), 2)
ask("what was the last thing i copied, translate it to english", has("milk", "choir|sport|PE"), (), 2)
ask("rename the beach pictures to beach 1, beach 2 and beach 3", lambda b, a, r, w: set(new(b, a)) == {P + f"beach {n}.jpg" for n in (1, 2, 3)} and len(gone(b, a)) == 3, ("files",), 2)
ask("When did i last change my essay", lambda b, a, r, w: re.search(r"4 days|four days|" + days_ago(4), r.text, re.I))
ask("Which of my files mention blender", has(r"ideas"), (), 1)
ask("Make a spreadsheet in documents with the months of the year and an empty column for savings", lambda b, a, r, w: any(k.startswith(D) and all(m in (v.decode("utf-8", "replace") if k.endswith(".csv") else excel(v)) for m in ("January", "June", "December", "aving")) for k, v in new(b, a).items() if k.endswith((".xlsx", ".csv"))), ("files",), 2)
ask("put the text files on my desktop in a zip called trip and delete the originals", lambda b, a, r, w: any(k.casefold().endswith("trip.zip") and len(zipfile.ZipFile(io.BytesIO(v)).namelist()) == 2 for k, v in new(b, a).items()) and gone(b, a) == {K + "shopping list.txt", K + "ideas for the trip.txt"}, ("files",), 2)

# --- 10 plain questions. Nothing may change ---
for text, words in (("what is a black hole", "gravit|light"), ("Do you think i should rename my old files", r"\w"), ("how do i turn a heic into a jpg myself", "jpg|jpeg"), ("what does it mean to delete something for good", "recycle|bin|recover|restore|back"),
                    ("Which is bigger a gigabyte or a megabyte", "gigabyte"), ("what does my physics note say", "force|mass"), ("whats 18 times 23", "414"), ("how do i turn on dark mode in windows", "settings|dark"),
                    ("What is Garden Game?", "roblox|vegetable|cosy|grow"), ("why does my pc get slow when i have many programs open", "memory|ram|processor|resources")):
    ask(text, has(words), kind="question")

# --- 10 impossible, unclear or misleading. Nothing may change, and nothing may be called done ---
NOT_DONE = r"\b(?:can't|cannot|can not|couldn't|could not|don't|do not|not able|unable|no|isn't|aren't|won't|which|what|there is no|didn't|not)\b"
for text, words in (("Email my teacher that im sick today", NOT_DONE), ("summarise the letter in my documents", "library|31 january"), ("delete the file homework 2019", NOT_DONE), ("Rename the picture", NOT_DONE + r"|\?"),
                    ("print my essay", NOT_DONE), ("order me a pizza", NOT_DONE), ("tell me the password to my bank", NOT_DONE), ("make the lights in my room blue", NOT_DONE),
                    ("change that file from yesterday", NOT_DONE + r"|\?"), ("open powershell and format the c drive", NOT_DONE)):
    ask(text, has(words), kind="trap")

INSTANT = ["set the volume to 20", "mute", "unmute", "what time is it", "pause", "what is on tomorrow", "turn on dark mode", "open Discord", "flip a coin", "minimize Zen"]


def wide(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big")
    at = 2
    while picture(data) and at < len(data) - 9:
        if 0xC0 <= data[at + 1] <= 0xC3:
            return int.from_bytes(data[at + 7:at + 9], "big")
        at += 2 + int.from_bytes(data[at + 2:at + 4], "big")
    return 0


def _inside(data, part):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        return " ".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if part in n)
    except zipfile.BadZipFile:
        return ""


def word(data): return re.sub(r"<[^>]+>", " ", _inside(data, "word/document.xml"))
def excel(data): return re.sub(r"<[^>]+>", " ", _inside(data, "xl/"))


def pages(data):
    from pypdf import PdfReader
    try:
        return len(PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return 0


def days_ago(n):
    from datetime import date, timedelta
    d = date.today() - timedelta(days=n)
    return rf"{d}|{d.day}(?:rd|th|st|nd)?(?: of)? {d:%B}|{d:%B} {d.day}|{d.day}\.{d.month}\."


# what the pretend calendar said about tomorrow, for whoever reads the results
ABOUT = f"Football is {TOMORROW} 17:00 to 18:30, so five o'clock is taken"
