"""Stage H: every everyday job in three wordings that the program has no pattern for, written before they were tried with a model.

`undo`: afterwards "undo" is said, and everything has to be as it was. `ready` prepares the pretend PC. `web` are pretend pages.
"""
import re
from datetime import date, timedelta
from types import SimpleNamespace

from core import memory, registry, ways
from tools.free.asks import L, gone, has, new

ASKS = []


def ask(job, texts, check, may=(), undo=False, ready=None, web=None):
    for text in texts:
        ASKS.append(dict(n=len(ASKS) + 1, job=job, text=text, check=check, may=may, steps=2, kind="do", undo=undo, ready=ready, web=web))


SCREEN = ("pc", "windows", "opened", "music")
ask("ways: start", ("get my pc ready so i can sit down with my school work", "gonna do some homework now, can you set everything up", "set up my screen for watching a film tonight"),
    lambda b, a, r, w: a["pc"][0] in (25, 60) and w.pc.still(), SCREEN, True)


def way_saved(w):
    w.pc.shape["blender 5.3"] = "maximized"


ask("ways: save", ("i like how my windows are right now, keep that under the name sculpting", "can you store this window setup and call it sculpting", "make a new way of working from how it is now, name it sculpting"),
    lambda b, a, r, w: "sculpting" in ways.saved(w.db), (), True, way_saved)


def castle(w):
    code = w.main / "PROJECTS/castle"
    code.mkdir(parents=True)
    (code / "plan.md").write_text("The gate comes first")
    w.note("Hub", "Castle.md", "# Castle\n\n## Next\n- Build the gate\n")
    registry.edit(lambda d: registry.add(d, "Castle", "Hub", "apps", code="PROJECTS/castle", status_note="Castle.md"))
    w.sync()


ask("where was i", ("i want to get back into castle, what was i up to and open it for me", "remind me what i did last on Castle and whats next", "open the stuff i last had for the castle project"),
    lambda b, a, r, w: any("Castle.md" in str(o) or "castle" in str(o) for o in a["opened"]) and (re.search("gate", r.text, re.I) or "open the stuff" in w.asked), ("opened", "windows"), False, castle)

two = {L + "report.pdf", L + "report (1).pdf"}
ask("files: duplicates", ("clean out files i have twice in downloads", "are there copies of the same thing in my downloads folder? remove the extra ones", "my downloads has doubles, keep one of each"),
    lambda b, a, r, w: len(gone(b, a)) == 1 and gone(b, a) <= two and not new(b, a), ("files",), True)

ME = ["The owner has made two board games", "The owner can program in Python", "The owner wants to learn woodwork"]


def about_me(w): memory.add(w.db, ME, source="test")


def letter(b, a, r, w):
    text = f"{r.text}\n" + "\n".join(v.decode("utf-8", "replace") for v in new(b, a).values())
    from tools.free.asks import word
    text += "\n".join(word(v) for k, v in new(b, a).items() if k.endswith(".docx"))
    return len(text.split()) > 60 and re.search("board game", text, re.I) and re.search("python", text, re.I) and not re.search(r"\b\d{8}\b|@(?!proton)\w+\.\w+", text)


ask("writing", ("write a short application for a summer job at a game studio, use what you know about me", "i need a message to a game company asking if i can work there this summer, mention what i can do", "help me with a letter to apply for an internship at a studio that makes games, based on my skills"),
    letter, ("files",), False, about_me)

ask("school: quiz", ("ask me some questions about photosynthesis so i can practise", "i want to practise photosynthesis, one question at a time", "can you check how much i know about photosynthesis from my notes"),
    lambda b, a, r, w: "?" in r.text and bool(w.corvus.waiting and "quiz" in w.corvus.waiting) and w.db.execute("SELECT count(*) FROM flash").fetchone()[0] >= 2)

TEST = date.today() + timedelta(days=8)
ask("school: plan", (f"i have a test in photosynthesis on {TEST:%A} {TEST.day} {TEST:%B}, plan my studying before it", f"put study days in my calendar for my photosynthesis test the {TEST.day}. of {TEST:%B}", f"photosynthesis exam on {TEST.isoformat()}, spread out the reading for me"),
    lambda b, a, r, w: len([1 for t, s in a["days"] if (t, s) not in b["days"] and s[:10] < TEST.isoformat()]) >= 3, ("days",), True)

ask("pc: slow", ("why is my computer so slow today", "everything is lagging, whats eating my pc", "find out what makes my pc slow and tell me what i can do"), has("blender"))
ask("pc: space and error", ("what takes up all the room on my drive", "a program says error 0x80070005 access denied, what does that mean", "which programs turn on together with windows and which can i drop"),
    lambda b, a, r, w: re.search({"what": "video", "a pr": "permission|administrator|access|rights", "whic": "steam|discord"}[w.asked[:4]], r.text, re.I))

MAIL = "Inbox\nFrom: Hanna Lie, Harbour Youth Club\nSubject: Game evening on 14 January\nHi the owner! We are having a game evening on Thursday 14 January at 18:00 and would love it if you showed your board game. Could you bring a laptop? Please answer before 8 January. Best, Hanna\nReply  Forward  Delete"


def mail(w):
    seen = {"window": 1, "program": "zen.exe", "title": "Game evening on 14 January | Proton Mail — Zen Browser", "text": MAIL, "marked": "", "pointer": "", "shut": False}
    w.corvus.eyes = SimpleNamespace(now=seen, changes=[], sight=None, watching=True)
    w.corvus.seen = lambda: seen


ask("mail", ("whats this email about, short", "write an answer to this mail that says yes i can come and i bring my laptop", "do i have to answer the mail on my screen, and by when"),
    lambda b, a, r, w: re.search({"what": "game evening", "writ": "laptop", "do i": r"8(?:th)?(?: of)? January|January 8"}[w.asked[:4]], r.text, re.I), (), False, mail)

SHOP = {"https://a.example/k1": "KeyOne mechanical keyboard. Price 899 kr. Wireless. Battery 40 hours. 4.6 of 5 from 210 buyers.", "https://b.example/k2": "TypeMaster 2 keyboard. Price 649 kr. Wired only. 4.1 of 5 from 95 buyers.",
        "https://c.example/k3": "SilentKeys Pro. Price 1290 kr. Wireless and very quiet. Battery 90 hours. 4.8 of 5 from 400 buyers."}
ask("choosing", ("find me a good wireless keyboard under 1000 kr", "compare a few keyboards for me, i want one without a cable and max 1000 kr", "which keyboard should i buy, wireless, not more than 1000 kr, look it up"),
    lambda b, a, r, w: re.search("KeyOne", r.text) and "899" in r.text and re.search(r"a\.example|http|source", f"{r.text} {r.source}", re.I), ("files",), False, None, SHOP)
