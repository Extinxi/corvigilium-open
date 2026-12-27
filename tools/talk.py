"""Talk to Corvus in the terminal, until the window is there.

    python -m tools.talk                      write to it, end with an empty line
    python -m tools.talk "first" "second"     ask these and show the time each took
    python -m tools.talk --model qwen3.5:9b ...
"""
import sys
import time

from apps.run import Programs
from core import db, index, registry, said
from core.route import Corvus
from models import catalog


def main():
    words = sys.argv[1:]
    base = db.connect()
    said.forget_old(base)
    if words[:1] == ["--model"]:
        catalog.choose(base, f"ollama:{words[1]}")
        words = words[2:]
    index.sync(base, registry.vault_dirs(registry.load()))
    corvus = Corvus(base, Programs())
    for text in words or iter(lambda: input("\nYou: "), ""):
        if words:
            print("\nYou:", text)
        start = time.perf_counter()
        r = corvus.hear(text)
        print(f"Corvus: {r.text}")
        print(f"   [{r.by}, {time.perf_counter() - start:.1f} s{', needs Claude' if r.needs_claude else ''}]",
              " > ".join(r.steps), " | ".join(r.choices), r.show if r.show and "notes" not in r.show else "")


if __name__ == "__main__":
    main()
