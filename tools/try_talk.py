"""How long the owner waits after letting go of the key: a computer voice at its real speed, the real hearing and the real local model, on a pretend PC. Plays no sound.

    set CORVIGILIUM_DATA to a temporary folder, then: python -m tools.try_talk [qwen3.5:9b]
"""
import os
import statistics
import sys
import time

import numpy as np

if not os.environ.get("CORVIGILIUM_DATA"):
    sys.exit("Set CORVIGILIUM_DATA to a temporary folder first")
from core import ahead, understand
from models import catalog
from tests.test_voice import FakeSound
from tools.free import world
from voice import ears, mouth, talk

SAY = ("I have to concentrate for a while, so please make sure nobody can hear anything.", "It is getting late and my eyes hurt, so make the screen a little darker please.",
       "Somebody is calling me right now, so stop the music for a moment.")
LETS_GO = 0.45  # seconds from the last word until the key is up


def main():
    heard, voice = ears.Ears(), mouth.Mouth()
    heard.load(), voice.load()
    sounds = []
    for text in SAY:
        sound, rate = voice.voice.create(text, voice="af_heart", lang="en-gb")
        sound = np.interp(np.linspace(0, len(sound) - 1, int(len(sound) * ears.RATE / rate)), np.arange(len(sound)), sound)
        sounds.append(np.concatenate([np.trim_zeros(np.where(np.abs(sound) < 0.004, 0, sound)), np.zeros(int(ears.RATE * LETS_GO))]).astype(np.float32))
    took = {False: [], True: []}
    for n in range(2):
        for sound in sounds:
            for early in (False, True):
                w = world.FreeWorld()
                w.setUp()
                catalog.put(w.db, "model.chosen", "ollama:" + next((a for a in sys.argv[1:] if not a.startswith("-")), "qwen3.5:9b"))
                w.corvus.meaning = understand.plan
                w.corvus.ahead = ahead.Ahead(w.corvus) if early else None
                fake, done = FakeSound(), []
                t = talk.Talk(lambda text, part: done.append(w.corvus.hear(text)) or done[-1], e=ears.Ears(fake, heard.model), ahead=early and w.corvus.ahead.begin or None)
                t.state, t.speak = "ready", lambda *a: None
                t.press()
                for part in np.array_split(sound, len(sound) // 800):
                    for s in list(fake.open):
                        s.callback(part.reshape(-1, 1), len(part), None, None)
                    time.sleep(0.05)
                up = time.perf_counter()
                got = t.release()
                took[early].append(time.perf_counter() - up)
                if not n:
                    print(f"{'early' if early else 'after'}  {took[early][-1]:.2f} s  {got and got[0]} -> {got and got[1].text}", flush=True)
                w.doCleanups()
    for early, name in ((False, "understood after letting go"), (True, "begun while talking")):
        print(f"{name}: middle {statistics.median(took[early]):.2f} s, all {' '.join(f'{x:.2f}' for x in took[early])}", flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
