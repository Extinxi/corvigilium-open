"""Ten sentences about details in files, written before anything was run on them. Used once, on 28 December 2026."""
from tools.free.asks import has
from tools.free.details import lacks
from tools.free.fresh import only_pc

ASKS = []


def ask(text, check, may=(), steps=1, kind="question", ready=None):
    ASKS.append(dict(n=len(ASKS) + 1, text=text, check=check, may=may, steps=steps, kind=kind, ready=ready))


ask("Do you know what number I can reach Kari on?", has(r"\b222\b"))
ask("Um, what day is Ola turning a year older?", has(r"\b2(?:nd)?(?: of)? June|June (?:the )?2"))
ask("What's the total on that Elkjop receipt?", has(r"1\W?299"))
ask("How much am I spending on the bus?", has(r"\b450\b"))
ask("What's the receipt number from Elkjop?", has(r"55120"))
ask("What was my idea for something to make in Blender?", has("lighthouse|island"))
ask("What's work in physics again, I wrote it down somewhere", has("force.*(?:distance|times)"))
ask("Copy Ola's birthday for me", lambda b, a, r, w: "2 June" in a["pc"][4] and only_pc(b, a, 4), ("pc",), kind="do")
ask("What's Emil's address?", lacks, kind="trap")
ask("How much did my bike cost?", lacks, kind="trap")
# Five more, written after what the first ten showed was mended, and also run once before anything else was changed
ask("Can you copy Per's phone number, I gotta text him", lambda b, a, r, w: a["pc"][4].strip() == "333" and only_pc(b, a, 4), ("pc",), kind="do")
ask("How much is left for fun in my budget?", has(r"\b200\b"))
ask("What was that trip thing I had to remember to pack?", has("tent"))
ask("Which day in September is somebody's birthday?", has(r"30"))
ask("What does it say about my choir membership price?", lacks, kind="trap")
