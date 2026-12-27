"""Speaks on this PC with Kokoro, one sentence at a time, so the first word comes early."""
import threading
from collections.abc import Iterable
from pathlib import Path

import numpy as np

from core import paths

from . import device

VOICE = "bm_george"
PLACES = ()  # other folders under the main folder that already hold the voice files


class Mouth:
    """The voice that says sentences aloud and can be stopped."""
    def __init__(self, sound=None, voice=None):
        self._sound, self.voice = sound, voice
        self._stop = threading.Event()
        self._one = threading.Lock()

    def load(self) -> None:
        if self.voice:
            return
        folder = next((f for f in (Path(__file__).resolve().parent.parent / "models/hf/kokoro", *(paths.main_dir() / p for p in PLACES))
                       if (f / "kokoro-v1.0.onnx").is_file()), None)
        if not folder:
            raise FileNotFoundError("The voice files aren't on this PC")
        from kokoro_onnx import Kokoro
        voice = Kokoro(str(folder / "kokoro-v1.0.onnx"), str(folder / "voices-v1.0.bin"))
        voice.create("Ready.", voice=VOICE, lang="en-gb")
        self.voice = voice

    def say(self, sentences: Iterable[str], begun=lambda: None) -> bool:
        """Waits until it is said. False if it was stopped. The sentences may still be coming."""
        self.stop()
        with self._one:
            self._stop.clear()
            self.load()
            stream = None
            try:
                for text in sentences:
                    if self._stop.is_set():
                        return False
                    sound, rate = self.voice.create(text, voice=VOICE, lang="en-gb")
                    if stream is None:
                        if not self._sound:
                            import sounddevice
                            self._sound = sounddevice
                        with device.ONE:
                            stream = self._sound.OutputStream(samplerate=rate, channels=1, dtype="float32")
                            stream.start()
                        begun()
                    sound = np.concatenate([sound.astype(np.float32), np.zeros(rate // 6, np.float32)])
                    for at in range(0, len(sound), rate // 10):  # short pieces, so stop is heard at once
                        if self._stop.is_set():
                            with device.ONE:
                                stream.abort()
                            return False
                        stream.write(sound[at:at + rate // 10].reshape(-1, 1))
                if stream:
                    stream.stop()
                return True
            finally:
                if stream:
                    with device.ONE:
                        stream.close()

    def stop(self) -> None:
        self._stop.set()
