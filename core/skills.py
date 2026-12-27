"""Ways that worked, kept as data in the app's own database: the request, the steps and what the program saw happen.

A skill gives no permission. It is only shown to the model as a suggestion, and the guard decides about every step every time.
"""
import json
import re
import sqlite3

from .db import now

SMALL = set("a an the my me i it its is are to of in on at for and or with from into out all please can you this that them they so now up down as be do put make get".split())
PROVEN, OFF = 2, 2   # uses that worked with different words, and failures in a row


def _words(text):
    return {re.sub(r"(?:ing|ed|es|s)$", "", w) for w in re.findall(r"[^\W_]+", text.casefold()) if w not in SMALL and len(w) > 1}


def _near(a, b):
    return len(a & b) / max(1, len(a | b))


def _steps(box):
    return [(name, given) for name, given, worked, _ in box.calls if worked]


def learn(db: sqlite3.Connection, text: str, box, model: str) -> int | None:
    """After a request that was done and checked. Only when it took a script or more than one step, because the rest is quick anyway."""
    steps = _steps(box)
    if box.failed() or not any(n == "run_script" for n, _ in steps) and len(steps) < 2:
        return None
    kinds = [n for n, _ in steps]
    for row in db.execute("SELECT * FROM skills WHERE state<>'off'").fetchall():
        if _near(_words(row["request"]), _words(text)) >= 0.5 and set(k for k, _ in json.loads(row["steps"])) == set(kinds):
            new = _words(text) != _words(row["request"])  # the same request once more proves less than another one
            wins = row["wins"] + new
            db.execute("UPDATE skills SET wins=?, uses=uses+1, fails=0, used=?, state=? WHERE id=?", (wins, now(), "proven" if wins >= PROVEN else row["state"], row["id"]))
            return row["id"]
    text = " ".join(text.split())
    return db.execute("INSERT INTO skills(name, request, steps, checked, model, state, wins, uses, fails, made, used) VALUES(?,?,?,?,?,'new',0,0,0,?,?)",
                      (text[:60], text, json.dumps(steps, ensure_ascii=False)[:12000], "; ".join(box.done)[:500], model, now(), now())).lastrowid


def teach(db: sqlite3.Connection, name: str, steps: list[str]) -> int:
    """What the owner showed once (core/watchme.py). The newest way to do the same thing takes the old one's place."""
    name = " ".join(name.split())
    for r in db.execute("SELECT * FROM skills WHERE checked='shown by the owner'").fetchall():
        if _words(r["request"]) == _words(name):
            delete(db, r["id"])
    return db.execute("INSERT INTO skills(name, request, steps, checked, model, state, wins, uses, fails, made, used) VALUES(?,?,?,'shown by the owner','owner','new',0,0,0,?,?)",
                      (name[:60], name, json.dumps([["take_over", {"steps": steps}]], ensure_ascii=False)[:12000], now(), now())).lastrowid


def shown(db: sqlite3.Connection, text: str) -> list[str]:
    """The steps the owner showed for this. Every word of the task's name must be in the request, so asking for it is asking for that."""
    mine = _words(text)
    fits = [r for r in db.execute("SELECT * FROM skills WHERE checked='shown by the owner' AND state<>'off' ORDER BY used DESC") if _words(r["request"]) and _words(r["request"]) <= mine]
    return json.loads(max(fits, key=lambda r: len(_words(r["request"])))["steps"])[0][1]["steps"] if fits else []


def _best(db, text, least):
    mine = _words(text)
    rows = [(_near(_words(r["request"]), mine) + (0.05 if r["state"] == "proven" else 0), r) for r in db.execute("SELECT * FROM skills WHERE state<>'off'")]
    return [r for score, r in sorted(rows, key=lambda x: -x[0]) if score >= least]


# Everyday jobs that a tool does whole. A small model doesn't always see that the tool fits another way of saying it.
READY = (
    (re.compile(r"\b(?:quiz|test|question|examine) me\b.*\b(?:about|on|from|in)\b|\bask me (?:some |a few |\w+ )?questions?\b|\b(?:test|check|see)\b.{0,30}\b(?:i know|i remember)\b|\bpractis?ce?\b.*\bquestions?\b|\bquestions?\b.*\bpracti[sc]e\b|\bflash ?cards?\b|\bpracti[sc]e .+ (?:for|before)\b", re.I),
     "study with do=quiz asks from the notes, one question at a time, and remembers what was wrong. Don't write the questions yourself."),
    (re.compile(r"\bpracti[sc]e\b.*\b(?:one (?:question|thing|card) at a time|with me)\b", re.I), "study with do=quiz asks from the notes, one question at a time, and remembers what was wrong. Don't write the questions yourself."),
    (re.compile(r"\b(?:where (?:was i|did i (?:stop|leave))|what (?:was i|did i|i did|have i done|i was) .{0,30}(?:last|up to|on)|i (?:last )?had for|get back (?:in)?to|pick up where)\b", re.I),
     "way_of_working with do=where was I opens what a project was last about and says what is next. Give the project in name."),
    (re.compile(r"\b(?:study|studying|reading|revision|revise|prepare|plan)\b.*\b(?:test|exam|prøve|eksamen)\b|\b(?:test|exam|prøve|eksamen)\b.*\b(?:study|studying|reading|revision|revise|prepare|plan)", re.I),
     "study with do=plan before test puts the study days in the calendar. Give the topic in about and the day of the test in day."),
    (re.compile(r"\b(?:duplicates?|doubles?|twice|copies of the same|same (?:file|thing|picture|photo)s?|two copies|extra (?:ones|copies))\b", re.I),
     "look with what=duplicate files compares the content and says which one to keep. Delete only the others."),
    (re.compile(r"\b(?:windows|screen|setup|layout|way of working|pc|everything)\b.*\b(?:call|name|under|as)\b|\b(?:save|store|keep|remember)\b.*\b(?:setup|layout|windows are|way of working)\b", re.I),
     "way_of_working with do=save keeps the open programs, their places, sound and Do Not Disturb under any name the owner gives."),
    (re.compile(r"\b(?:set ?up|prepare|ready|arrange)\b.*\b(?:screen|pc|computer|desktop|everything)\b.*\bfor\b|\b(?:screen|pc|computer|desktop|everything)\b.*\b(?:set ?up|ready|prepared)\b.*\b(?:for|to|so)\b", re.I),
     "way_of_working with do=start sets up programs, windows, sound and Do Not Disturb in one go. Use it alone, not single settings."),
    (re.compile(r"\b(?:answer|reply|respond|write back)\b.{0,25}\b(?:mail|e-?mail|message|letter|him|her|them)\b", re.I),
     "Write the whole reply as text in your answer, from what is in front or in the notes. The owner copies and sends it. Don't look for a mail program."),
    (re.compile(r"\b(?:pc|computer|machine|laptop|windows|everything|programs?|apps?|memory|ram|cpu|processor|graphics card)\b.*\b(?:slow(?:ed|er|ly|ing)?|lag(?:s|gy|ging|ged)?|sluggish|freez(?:e|es|ing)|frozen|hang(?:s|ing)|eating|hogging)\b|\b(?:slow(?:ed|er|ly|ing)?|lag(?:s|gy|ging|ged)?|sluggish|freez(?:e|es|ing)|frozen|hang(?:s|ing)|eating|hogging)\b.*\b(?:pc|computer|machine|laptop|windows|everything|programs?|apps?|memory|ram|cpu|processor|graphics card)\b|\b(?:why is|what makes) (?:it|this) (?:so )?(?:slow|laggy|lagging|sluggish)\b", re.I), "look with what=programs and memory shows what uses the PC. Name the biggest program and what would help."),
    (re.compile(r"\b(?:room|space|full|storage)\b.*\b(?:drive|disk|disc|pc|computer)\b|\b(?:drive|disk|disc|pc|computer)\b.*\b(?:room|space|full|storage)\b", re.I), "look with what=folder sizes shows what takes the space."),
)


def ready_tool(text: str) -> tuple[str, str]:
    """The tool that does it whole, and how, when one fits."""
    hint = next((hint for pattern, hint in READY if pattern.search(text)), "")
    name = hint.split(" ", 1)[0]
    return (name, hint) if name in ("study", "way_of_working", "look") else ("", "")


def ready(text: str) -> str:
    """A hint to a model about a tool that does the whole request, or empty."""
    fits = [hint for pattern, hint in READY if pattern.search(text)]
    return f"(A tool may do this whole: {' '.join(fits[:2])} Only if that is what the owner means.)" if fits else ""


def suggest(db: sqlite3.Connection, text: str, most: int = 1) -> str:
    """A note to a model about a way shown or used before, or empty. It gives no permission."""
    if shown(db, text):
        return "(the owner has shown how to do this. Open the program first if it isn't open, and then use take_over, which knows the way.)"
    out = []
    for r in [r for r in _best(db, text, 0.3) if r["checked"] != "shown by the owner"][:most]:
        steps = "\n".join(f"{n}({json.dumps(g, ensure_ascii=False)[:1800]})" for n, g in json.loads(r["steps"]))
        out.append(f"(A way that worked before, for “{r['request']}”. Use it if it fits, with today's names and paths:\n{steps})")
    return "\n".join(out)


def failed(db: sqlite3.Connection, text: str) -> None:
    """The request that a skill was suggested for didn't work. Twice in a row turns the skill off."""
    for r in _best(db, text, 0.3)[:1]:
        fails = r["fails"] + 1
        db.execute("UPDATE skills SET fails=?, state=? WHERE id=?", (fails, "off" if fails >= OFF else r["state"], r["id"]))


def listed(db: sqlite3.Connection) -> list[dict]:
    """All skills, those turned off last and otherwise the last used first."""
    return [dict(r) for r in db.execute("SELECT id, name, request, checked, state, uses, wins, made, used FROM skills ORDER BY state='off', used DESC")]


def switch(db: sqlite3.Connection, number: int, on: bool) -> None:
    """Turns a skill off, or on again as a new one with no fails."""
    db.execute("UPDATE skills SET state=?, fails=0 WHERE id=?", ("new" if on else "off", int(number)))


def delete(db: sqlite3.Connection, number: int) -> None:
    """Removes a skill for good."""
    db.execute("DELETE FROM skills WHERE id=?", (int(number),))
