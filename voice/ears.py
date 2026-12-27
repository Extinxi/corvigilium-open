"""Hears speech on this PC, with Parakeet on the processor. Sound stays in memory and is thrown away.

Nothing here goes online. The model is fetched once with tools/get_parakeet.py. It knows only English.
"""
import logging
import os
import re
import threading
import warnings
from pathlib import Path

import numpy as np

from . import device

ROOT = Path(__file__).resolve().parent.parent
RATE = 16_000
MODEL = "nemo-parakeet-tdt-0.6b-v2"  # English only
LONGEST = 60  # seconds
QUIET = 0.01


class Ears:
    """The microphone and the speech model: records between open() and close(), and turns the sound into text."""
    def __init__(self, sound=None, model=None):
        self._sound, self.model = sound, model
        self._lock, self._one = threading.Lock(), threading.Lock()
        self._stream, self._parts, self._size = None, [], 0

    def load(self) -> None:
        if self.model:
            return
        os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
        os.environ["HF_HUB_OFFLINE"] = "1"
        warnings.filterwarnings("ignore", module="onnx_asr")
        logging.getLogger("onnx_asr").setLevel(logging.ERROR)
        import onnx_asr
        try:
            model = onnx_asr.load_model(MODEL, quantization="int8", providers=["CPUExecutionProvider"])
        except Exception:  # v2 isn't fetched yet. v3 guesses the language and can write English in Russian letters
            model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", quantization="int8", providers=["CPUExecutionProvider"])
        model.recognize(np.zeros(RATE, np.float32), sample_rate=RATE)  # the first time is slower
        self.model = model

    def sound(self):
        if not self._sound:
            import sounddevice
            self._sound = sounddevice
        return self._sound

    def open(self) -> None:
        """The microphone is only open between this and `close`."""
        with self._lock:
            if self._stream:
                return
            self._parts, self._size = [], 0
            with device.ONE:
                stream = self.sound().InputStream(samplerate=RATE, channels=1, dtype="float32", callback=self._more)
                try:
                    stream.start()
                except BaseException:
                    stream.close()
                    raise
            self._stream = stream

    def _more(self, data, *_):
        if self._size < LONGEST * RATE:
            self._parts.append(data[:, 0].copy())
            self._size += len(data)

    def so_far(self) -> np.ndarray:
        """What was said since the microphone opened, while it is still open."""
        parts = list(self._parts)
        return np.concatenate(parts) if parts else np.zeros(0, np.float32)

    def close(self) -> np.ndarray:
        with self._lock:
            stream, self._stream = self._stream, None
            if stream:
                with device.ONE:
                    stream.stop()
                    stream.close()
            sound = np.concatenate(self._parts) if self._parts else np.zeros(0, np.float32)
            self._parts, self._size = [], 0
            return sound

    def understand(self, sound: np.ndarray) -> str:
        """Empty when nobody spoke."""
        if len(sound) < RATE * 0.3 or np.abs(sound).max() < QUIET:
            return ""
        self.load()
        with self._one:
            return str(self.model.recognize(sound, sample_rate=RATE)).strip()


def paused(sound: np.ndarray, seconds: float = 0.2) -> bool:
    """Whether the end is much quieter than the talk before it."""
    end = sound[-int(RATE * seconds):]
    return len(sound) > RATE // 2 and float(np.sqrt(np.mean(end ** 2))) < max(float(np.sqrt(np.mean(sound ** 2))) * 0.15, QUIET / 4)


class Pieces:
    """Cuts a long stream of sound into sentences, for listening for the name.

    With `done` (voice/turn.py) a short pause ends the sentence only when it sounds finished, and time to think is given
    otherwise. Without it, 0.7 seconds of silence ends it."""
    BLOCK = RATE // 20  # 50 ms

    def __init__(self, done=None, early=None):
        self.done, self.early = done, early  # early is told of a pause of 0.2 seconds, before anybody knows whether it is the end
        self.floor, self.kept, self.before, self.quiet, self.rest = 0.004, [], [], 0, np.zeros(0, np.float32)

    def _over(self) -> bool:
        if not self.done:
            return self.quiet >= 14
        if self.quiet in (7, 20):  # after 0.35 and 1 second
            try:
                return self.done(np.concatenate(self.kept)) > 0.5
            except Exception:  # then the old way
                self.done = None
                return self.quiet >= 14
        return self.quiet >= 50

    def add(self, sound: np.ndarray) -> list[np.ndarray]:
        self.rest = np.concatenate([self.rest, sound])
        done = []
        while len(self.rest) >= self.BLOCK:
            block, self.rest = self.rest[:self.BLOCK], self.rest[self.BLOCK:]
            loud = float(np.sqrt(np.mean(block ** 2)))
            speaks = loud > max(self.floor * 3, QUIET / 2)
            if not speaks:
                self.floor = 0.95 * self.floor + 0.05 * loud
            if self.kept:
                self.kept.append(block)
                self.quiet = 0 if speaks else self.quiet + 1
                if self.early and self.quiet == 4 and len(self.kept) > 20:
                    self.early(np.concatenate(self.kept))
                if self._over() or len(self.kept) > (30 if self.done else 15) * 20:
                    done.append(np.concatenate(self.kept))
                    self.kept, self.before, self.quiet = [], [], 0
            elif speaks:
                self.kept = [*self.before, block]
            else:
                self.before = [*self.before[-5:], block]  # so the first sound isn't cut off
        return done


# How the speech program wrote the name in tests with three computer voices: Corvus, Kavas, Kova's, COVIDS, Cov is, Cove is.
NAME = re.compile(r"^\W*(?:(?:hey|hei|hi|ok|okay)\W+)?(?:[ck][oa]r?v+h?[aeiu]+'?d?'?s|[ck]o(?:re|r)? ?v[aeiu]+s|cove? is|corpus"
                  r"|[ck]or?vig+[ie]l+i?um)\b[\s,.:!?-]*", re.I)


def called(text: str) -> str | None:
    """What was said after the name. None if it wasn't for Corvus. Corvigilium counts as the name too."""
    m = NAME.match(text)
    return text[m.end():].strip() if m else None
