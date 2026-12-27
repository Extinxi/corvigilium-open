"""Does Corvus use one agent for easy things and a group only where it pays? What is chosen is measured, with a real model on a pretend PC.

    set CORVIGILIUM_DATA to a temporary folder, then: python -m tools.try_groups qwen3.5:9b [--fresh] [--part 1/2]
The groups themselves don't run here: the call that would start one is written down and ends the request.
"""
import os
import sys
import time

if not os.environ.get("CORVIGILIUM_DATA"):
    sys.exit("Set CORVIGILIUM_DATA to a temporary folder first")
from unittest import mock

from core import registry, tools, web
from models import catalog, ollama
from tools.free import world
from tools.try_split import offers

ONE, READ, WEB, BUILD, TEAM = "one", "helpers", "research", "start_job", "split_work"
ASKS = (  # (what is said, which group fits)
    ("What is the capital of Peru?", ONE), ("What is 17 percent of 340?", ONE), ("What does the file Physics notes in my documents say about work?", ONE),
    ("Compare my two files birthdays and contacts. Who is in both?", ONE), ("Read the eight offers in the folder Short in my documents. Which one is cheapest?", ONE),
    ("Find the newest screenshot, then make a folder called Shots in Documents, and then copy it there", ONE), ("Write a short thank-you text to my teacher", ONE),
    ("What is the newest version of Python?", ONE), ("Which offer in the folder Long in my documents is from Oak, and what does it cost?", ONE),
    ("Read the eight offers in the folder Long in my documents. Tell me the price, the delivery time and the guarantee for each supplier, and which one is cheapest", READ),
    ("Go through every offer in Documents/Long and list the guarantee each one gives", READ), ("Compare all the long offers in my documents, folder Long. Which has the shortest delivery?", READ),
    ("Do thorough research on which materials last longest for school desks, with sources", WEB), ("Find out in depth what the pros and cons of heat pumps in cold countries are, and check it against several sources", WEB),
    ("In the Bird House code, fix the bug that the shop opens twice", BUILD), ("Have an agent write tests for the shop in Bird House", BUILD),
    ("Fix the shop bug in the Bird House code, and at the same time write the readme for Paint Tool", TEAM),
    ("Let agents work side by side: one checks the code in Bird House, one checks the code in Paint Tool", TEAM),
)


class Chosen(BaseException):
    """Ends the request as soon as a group is asked for."""


def one(text, model):
    w = world.FreeWorld()
    w.setUp()
    try:
        for key, v in (("graphics_gb", "12"), ("memory", "off"), ("local_only", "off"), ("model.chosen", f"ollama:{model}")):
            catalog.put(w.db, key, v)
        registry.edit(lambda d: [registry.add(d, n, "Hub", "apps") for n in ("Paint Tool", "Bird House")])
        for folder, times in (("Short", 1), ("Long", 3)):
            for n, t in offers(1, times)[1].items():
                w.put(f"Documents/{folder}/{n}.txt", t)
        got = []

        def stop(name):
            def f(*a, **k):
                got.append(name)
                raise Chosen
            return f
        patches = [mock.patch.object(tools.crew, "run", stop(READ)), mock.patch.object(tools.Toolbox, "research", stop(WEB)), mock.patch.object(tools.team, "ask", stop(TEAM)),
                   mock.patch.object(type(w.corvus), "_order", stop(BUILD)), mock.patch.object(web, "read", lambda what, db: "Python 3.14.2 is the newest version of Python.")]
        for p in patches:
            p.start()
            w.addCleanup(p.stop)
        begun, said = time.monotonic(), ""
        try:
            said = w.corvus.hear(text).text
        except Chosen:
            pass
        return (got or [ONE])[0], time.monotonic() - begun, " ".join(said.split())[:150]
    finally:
        w.doCleanups()


def main():
    words = sys.argv[1:]
    part, of = map(int, words[words.index("--part") + 1].split("/")) if "--part" in words else (1, 1)
    if "--fresh" in words:  # written by somebody who hadn't seen the rules
        from tools.free.fresh_groups import ASKS as those
    else:
        those = ASKS
    right, asked = 0, those[part - 1::of]
    for text, fits in asked:
        got, took, said = one(text, words[0])
        right += got == fits
        print(f"{'ok   ' if got == fits else 'WRONG'} {took:5.1f}s {got:10} (fits: {fits}) {text[:80]}" + (f"\n        {said}" if got != fits else ""), flush=True)
    print(f"{right} of {len(asked)} right")


if __name__ == "__main__":
    main()
