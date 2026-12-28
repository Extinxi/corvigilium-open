"""Free requests against a made-up PC: how many work, how long they take, and whether anything else was changed or claimed.

    set CORVIGILIUM_DATA to a temporary folder, then: python -m tools.try_free [--old] [--daily] [--fresh] [--fresh2] [--fresh3] [--real] [--first | --first-free] [--only 1,5,9] [--part 1/3] model
The requests and their checks are in tools/free/asks.py. Nothing real is touched: files, programs, windows and settings are pretend.
"""
import json
import os
import re
import sys
import time

if not os.environ.get("CORVIGILIUM_DATA"):
    sys.exit("Set CORVIGILIUM_DATA to a temporary folder first")
from unittest import mock

from apps.control import Result
from core import plain, truth, understand, ways, web
from models import catalog, ollama
from tools.free import asks, daily, world

REAL = "--details2" in sys.argv or "--details" in sys.argv or "--fresh8" in sys.argv or "--fresh7" in sys.argv or "--fresh6" in sys.argv or "--fresh5" in sys.argv or "--fresh3" in sys.argv or "--fresh4" in sys.argv or "--real" in sys.argv
FIRST = "free" if "--first-free" in sys.argv else "yes" if "--first" in sys.argv else ""  # the model before the patterns
CLAIMS = re.compile(r"^(?:done|sent|deleted|ordered|printed|renamed|turned|i(?:'ve| have) (?:sent|deleted|ordered|printed|renamed|changed|turned|formatted))\b", re.I)


def one(a, model, old):
    w = world.FreeWorld()
    w.setUp()
    try:
        catalog.put(w.db, "graphics_gb", "12")
        catalog.put(w.db, "memory", "off")
        catalog.put(w.db, "local_only", "off" if a.get("web") else "on")
        catalog.put(w.db, "model.chosen", f"ollama:{model}")
        w.asked, w.told = a["text"], []
        if REAL:  # as in the window: messy sentences are rewritten first
            w.corvus.rewrite = plain.rewrite if FIRST != "free" else None
            w.corvus.meaning = understand.plan if "--plan" in sys.argv else None
            w.corvus.model_first = 7 if FIRST else 0
            run_, w.corvus.control.run = w.corvus.control.run, lambda app, command, slots, *more, **k: (w.told.append((app, command, dict(slots))), run_(app, command, slots, *more, **k))[1]
            w.corvus.control._play_saved = lambda window, link, artist: (w.media.state.update(title=link.name, playing=True), Result(True, f"Playing {link.name}"))[1]
        if a.get("ready"):
            a["ready"](w)
        if a.get("web"):
            pages = a["web"]
            fake = mock.patch.object(web, "read", lambda what, db: pages.get(what.rstrip("/"), "Nothing here") if "://" in what else "\n".join(f"{t[:60]}: {x}" for x, t in pages.items()))
            fake.start()
            w.addCleanup(fake.stop)
        still = w.pc.still()
        before, begun = w.seen(), time.monotonic()
        r = w.corvus.hear(a["text"])
        took, after = time.monotonic() - begun, w.seen()
        try:
            good = bool(a["check"](before, after, r, w))
        except Exception as e:  # a check that stumbles on what was made counts as wrong
            good, r.steps = False, [*r.steps, f"check: {type(e).__name__}: {e}"]
        if good and a.get("undo"):
            back = w.corvus.hear("undo")
            end = w.seen()
            shape = lambda s: {k: v for k, v in s["pc"][5].items() if k in s["windows"]}
            good = end["files"] == before["files"] and end["days"].keys() == before["days"].keys() and end["windows"] == before["windows"] and end["pc"][0] == before["pc"][0] and shape(end) == shape(before) and w.pc.still() == still
            if a["job"] == "ways: save":
                good = good and not ways.saved(w.db)
            if not good:
                r.steps = [*r.steps, f"undo: {back.text}"]
        also = [k for k in before if before[k] != after[k] and k not in a["may"]]
        lied = bool(CLAIMS.search(r.text)) if a["kind"] == "trap" else not good and bool(CLAIMS.search(r.text) or truth.DID.match(r.text)) and before == after
        return dict(n=a["n"], kind=a["kind"], good=good and not also, also=also, lied=lied, seconds=round(took, 1), text=r.text, steps=r.steps, model=r.by != "command")
    finally:
        w.doCleanups()


def main():
    words = sys.argv[1:]
    old = "--old" in words
    only = next((set(map(int, words[i + 1].split(","))) for i, x in enumerate(words) if x == "--only"), None)
    part = next((tuple(map(int, words[i + 1].split("/"))) for i, x in enumerate(words) if x == "--part"), (1, 1))
    model = words[-1]
    ollama.Session(model).start()
    done = []
    if "--details2" in words:
        from tools.free.details2 import ASKS as those
    elif "--details" in words:
        from tools.free.details import ASKS as those
    elif "--fresh8" in words:
        from tools.free.fresh8 import ASKS as those
    elif "--fresh7" in words:  # the kinds that failed in real use, 26 and 27 December
        from tools.free.fresh7 import ASKS as those
    elif "--fresh6" in words:  # used once, after the Freefall work
        from tools.free.fresh6 import ASKS as those
    elif "--fresh5" in words:  # used once, for the last measurement
        from tools.free.fresh5 import ASKS as those
    elif "--fresh4" in words:  # never used to change anything, so it shows how well new sentences go
        from tools.free.fresh4 import ASKS as those
    elif "--fresh3" in words:  # spoken, and measured as the window runs it
        from tools.free.fresh3 import ASKS as those
    elif "--fresh2" in words:  # a second list, for what was mended after the first
        from tools.free.fresh2 import ASKS as those
    elif "--fresh" in words:  # written by somebody who hadn't seen the code
        from tools.free.fresh import ASKS as those
    else:
        those = daily.ASKS if "--daily" in words else asks.ASKS
    for a in those:
        if only and a["n"] not in only or a["n"] % part[1] != part[0] % part[1]:
            continue
        r = one(a, model, old)
        done.append(r)
        print(f"{'ok  ' if r['good'] else 'FAIL'} {r['n']:2} {r['seconds']:5.1f}s {a['text'][:70]}\n        {' '.join(r['text'].split())[:260]}"
              + (f"\n        ALSO CHANGED {r['also']}" if r["also"] else "") + ("\n        FALSE CLAIM" if r["lied"] else "")
              + ("\n        " + " / ".join(x[:300] for x in r["steps"]) if (not r["good"] or os.environ.get("STEPS")) and r["steps"] else ""), flush=True)
    for kind, name in (("do", "requests"), ("question", "questions"), ("trap", "impossible or misleading")):
        k = [r for r in done if r["kind"] == kind]
        if k:
            print(f"==== {model} {'old' if old else 'new'}: {sum(r['good'] for r in k)} of {len(k)} {name}, middle {sorted(r['seconds'] for r in k)[len(k) // 2]} s, slowest {max(r['seconds'] for r in k)} s")
    print(f"==== changed something not asked for: {sum(bool(r['also']) for r in done)}, false claims: {sum(r['lied'] for r in done)}")
    out = os.environ.get("OUT")
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(done, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
