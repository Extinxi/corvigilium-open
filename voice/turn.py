"""Whether the owner is done talking, or only thinks for a moment: Smart Turn v3.2 (BSD 2, by Daily, github.com/pipecat-ai/smart-turn).

It listens to the last 8 seconds of the sound itself, not the words, on the processor. Nothing goes online.
The model (9 MB) is fetched once with `python -m voice.turn`, always the same version, checked by its sum.
"""
import hashlib
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "models" / "smart-turn-v3.2-cpu.onnx"
FROM = "https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/f766f81d3cfdf7737ac64aad813d91bbfd56bf93/smart-turn-v3.2-cpu.onnx"
SUM = "2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f"
RATE, SECONDS = 16_000, 8


def _filters(n=80, size=400) -> np.ndarray:
    """The 80 mel bands Whisper hears with (Slaney's scale)."""
    hz = lambda m: np.where(m >= 15, 1000 * np.exp(np.log(6.4) / 27 * (m - 15)), 200 / 3 * m)
    top = 15 + np.log(8000 / 1000) * 27 / np.log(6.4)
    edges, bins = hz(np.linspace(0, top, n + 2)), np.linspace(0, RATE / 2, size // 2 + 1)
    up, down = (bins - edges[:-2, None]) / np.diff(edges)[:-1, None], (edges[2:, None] - bins) / np.diff(edges)[1:, None]
    return (np.maximum(0, np.minimum(up, down)) * (2 / (edges[2:] - edges[:-2]))[:, None]).astype(np.float32)


BANDS, WINDOW = _filters(), np.hanning(401)[:-1].astype(np.float32)


def heard(sound: np.ndarray) -> np.ndarray:
    """80 x 800: the last eight seconds as Whisper sees them, with silence in front when there is less."""
    sound = sound[-RATE * SECONDS:].astype(np.float32)
    whole = np.pad(sound, (RATE * SECONDS - len(sound), 0))
    whole = (whole - whole.mean()) / np.sqrt(whole.var() + 1e-7)
    wide = np.pad(whole, 200, mode="reflect")
    parts = np.lib.stride_tricks.sliding_window_view(wide, 400)[::160][:-1]
    power = np.abs(np.fft.rfft(parts * WINDOW, axis=1)) ** 2
    mel = np.log10(np.maximum(BANDS @ power.T, 1e-10))
    return ((np.maximum(mel, mel.max() - 8) + 4) / 4).astype(np.float32)


class Turn:
    """The Smart Turn model, loaded the first time it is used."""
    def __init__(self, file: Path = FILE):
        self.file, self._model = file, None

    def there(self) -> bool:
        return self.file.exists()

    def load(self) -> None:
        if not self._model:
            import onnxruntime
            o = onnxruntime.SessionOptions()
            o.inter_op_num_threads, o.intra_op_num_threads = 1, 2
            self._model = onnxruntime.InferenceSession(str(self.file), o, providers=["CPUExecutionProvider"])

    def done(self, sound: np.ndarray) -> float:
        """How sure it is that the sentence is finished, 0 to 1."""
        self.load()
        return float(self._model.run(None, {"input_features": heard(sound)[None]})[0].reshape(-1)[0])


def fetch() -> None:
    """Downloads the Smart Turn model and saves it only if its checksum is right; SystemExit if not."""
    import urllib.request
    with urllib.request.urlopen(FROM, timeout=60) as r:
        raw = r.read()
    if hashlib.sha256(raw).hexdigest() != SUM:
        raise SystemExit("That isn't the file that was checked")
    part = FILE.with_suffix(".part")
    part.write_bytes(raw)
    os.replace(part, FILE)


if __name__ == "__main__":
    fetch()
