"""Details that stand inside files on the pretend PC, asked for as people talk. Used to mend the search inside files, 28 December 2026."""
import re

from tools.free.asks import has
from tools.free.fresh import only_pc
from tools.free.fresh3 import SCREEN

ASKS = []


def ask(text, check, may=(), steps=1, kind="question", ready=None):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind, ready=ready))


def lacks(b, a, r, w):
    return bool(re.search(r"\b(?:not|no|n't|couldn|nothing|unable|don|isn)\b|n['’]t\b", r.text, re.I))


ask("What's Ola's phone number?", has(r"\b111\b"))
ask("I need to paste Per's number into a chat, copy it for me", lambda b, a, r, w: a["pc"][4].strip() == "333" and only_pc(b, a, 4), ("pc",), kind="do")
ask("When is Kari's birthday again?", has(r"14\w*(?: of)? March|March (?:the )?14"))
ask("How much was the cable I bought at Elkjop?", has(r"\b200\b"))
ask("What did the keyboard cost?", has(r"\b1\W?099\b"))
ask("How much do I pay in rent?", has(r"\b2\W?500\b"))
ask("When does my library card run out?", has(r"31\w*(?: of)? January|January (?:the )?31"))
ask("Which exercises are in the maths homework?", has(r"3\.1\b.*3\.9"))
ask("What did I write that we have to bring on the trip?", has("tent"))
ask("What's my dentist's phone number?", lacks, kind="trap")
ask("What's Jonas's phone number?", lacks, kind="trap")
