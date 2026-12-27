"""One task that can be split: is it faster with helpers side by side, and is the answer as good? With the whole Corvus on a pretend PC.

    set CORVIGILIUM_DATA to a temporary folder, then: python -m tools.try_split qwen3.5:9b [--slots 1,2,4] [--seed 1] [--long 3] [--talk]
For each number of slots an Ollama of its own is started on another port, so the one in use is left alone. Run it when nothing else uses the graphics card.
Eight offers of about 700 words each, times --long, lie in Documents, each with a price, a delivery time and a guarantee. 24 facts can be right, and one supplier is cheapest.
--talk also asks a small question while the helpers work, to see how long Corvus lets the owner wait.
"""
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

if not os.environ.get("CORVIGILIUM_DATA"):
    sys.exit("Set CORVIGILIUM_DATA to a temporary folder first")
from core import tools
from models import catalog, ollama
from tools.free import world

PORT = 11512
NAMES = ("Alder", "Birch", "Cedar", "Elm", "Hazel", "Maple", "Oak", "Willow")
FILL = ("Our team has worked with schools and small firms for many years and visits every place before the work begins.", "Questions are answered by phone on weekdays, and by letter within a week.",
        "The desks are made of solid wood with a finish that stands up to daily use.", "Old furniture can be taken away on the same day if this is agreed on before.",
        "We keep spare parts for all our models, so a broken leg or drawer is no reason to buy a new desk.", "The drawings are included, and changes to them are free until the work has started.")


def offers(seed, times=1):
    r, facts, texts = random.Random(seed), {}, {}
    prices = r.sample(range(2100, 9900, 10), 8)
    for name, price in zip(NAMES, prices):
        f = facts[name] = (price, r.randint(11, 79), r.randint(2, 15))
        lines = [r.choice(FILL) for _ in range(36 * times)]
        for at, line in zip(sorted(r.sample(range(4, 36 * times - 2), 3)), r.sample([f"For the twenty desks we ask {f[0]} euros in all.", f"From the order to the delivery it takes {f[1]} days.", f"The guarantee lasts {f[2]} years."], 3)):
            lines[at] = line
        texts[name] = f"Offer from {name}\n\n" + "\n".join(" ".join(lines[i:i + 4]) for i in range(0, len(lines), 4))
    return facts, texts


def score(facts, answer):
    """How many of the 24 facts stand with the right supplier, and whether the cheapest is named as such."""
    places = sorted((m.start(), n) for n in NAMES for m in re.finditer(rf"\b{n}\b", answer))
    near = {n: "" for n in NAMES}
    for i, (at, n) in enumerate(places):
        near[n] += " " + answer[at:places[i + 1][0] if i + 1 < len(places) else len(answer)]
    right = sum(bool(re.search(rf"(?<!\d){v}(?!\d)", near[n].replace(",", "").replace(" ", " "))) for n in NAMES for v in facts[n])
    best = min(facts, key=lambda n: facts[n][0])
    return right, bool(re.search(rf"\b{best}\b[^.\n]{{0,60}}(?:cheapest|lowest)|(?:cheapest|lowest)[^.\n]{{0,60}}\b{best}\b", answer, re.I))


def one(model, seed, helpers, talk, times):
    facts, texts = offers(seed, times)
    w = world.FreeWorld()
    w.setUp()
    try:
        for key, v in (("graphics_gb", "12"), ("memory", "off"), ("local_only", "on"), ("model.chosen", f"ollama:{model}")):
            catalog.put(w.db, key, v)
        folder = w.pc.folders()["documents"] / "Offers"
        folder.mkdir(parents=True)
        for n, t in texts.items():
            (folder / f"{n}.txt").write_text(t, encoding="utf-8")
        real, used = tools.Toolbox.helpers, []

        def counted(box, parts):
            used.append(len(parts))
            if not helpers:
                raise PermissionError("There are no helpers now. Read the files yourself")
            return real(box, parts)
        tools.Toolbox.helpers = counted
        waits = []

        def small_question():
            time.sleep(12)
            s, t = ollama.Session(model, "Answer in one short sentence.", 16384), time.monotonic()
            next(iter(s.send("What is a desk?")), "")
            waits.append(round(time.monotonic() - t, 1))
        side = threading.Thread(target=small_question, daemon=True)
        if talk:
            side.start()
        begun = time.monotonic()
        r = w.corvus.hear("Read the eight offers in the folder Offers in my documents. Tell me the price, the delivery time in days and the guarantee in years for each supplier, and which one is cheapest")
        took = time.monotonic() - begun
        if talk:
            side.join(60)
        tools.Toolbox.helpers = real
        return took, *score(facts, r.text), used, waits, r.text
    finally:
        w.doCleanups()


def main():
    words = sys.argv[1:]
    value = lambda name, standard: words[words.index(name) + 1] if name in words else standard
    model, seed = words[0], int(value("--seed", "1"))
    for name in ollama.loaded():  # the normal Ollama lets go of the card, and loads again when it is asked
        ollama.ask("/api/generate", {"model": name, "keep_alive": 0}, timeout=30)
    time.sleep(3)
    for slots in map(int, value("--slots", "1,2,4").split(",")):
        log = Path(tempfile.gettempdir()) / "corvigilium-split.log"
        env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{PORT}", "OLLAMA_NUM_PARALLEL": str(slots), "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_NOPRUNE": "1"}
        with open(log, "w", encoding="utf-8") as out:
            server = subprocess.Popen([str(Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/ollama.exe"), "serve"], env=env, stdout=out, stderr=out, creationflags=subprocess.CREATE_NO_WINDOW)
        ollama.URL, os.environ["OLLAMA_NUM_PARALLEL"] = f"http://127.0.0.1:{PORT}", str(slots)
        try:
            for _ in range(60):
                try:
                    ollama.ask("/api/version", timeout=2)
                    break
                except (OSError, RuntimeError):
                    time.sleep(0.25)
            ollama.Session(model, "Answer in one short sentence.", 16384).start()
            size = ollama.ask("/api/ps")["models"][0]
            for helpers in ((False, True) if slots == 1 else (True,)):
                took, right, best, used, waits, text = one(model, seed, helpers, "--talk" in words, int(value("--long", "3")))
                print(f"{slots} at once, {'helpers' if helpers else 'alone  '}: {took:5.1f} s, {right} of 24 facts, cheapest {'right' if best else 'WRONG'}, parts {used}, {size['size_vram'] / 2**30:.1f} GB"
                      + (f", a small question waited {waits} s" if waits else ""), flush=True)
                if right < 24:
                    print("    " + " ".join(text.split())[:700], flush=True)
        finally:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
            server.wait(10)


if __name__ == "__main__":
    main()
