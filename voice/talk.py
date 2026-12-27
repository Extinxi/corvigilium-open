"""Hold to talk, let go to be answered. Also listens for the name, but only after the owner has turned that on.

`answer(text, part)` gives a Reply, and calls `part` with the text so far while it is being written. The states are for the screen: off, ready, listening, thinking, speaking.
"""
import queue
import re
import threading
import time
from collections.abc import Callable

import numpy as np

from core.english import is_english

from . import device, ears, mouth, turn, words

ENOUGH = re.compile(r"\b(?:stop|wait|quiet|enough|be quiet|shut up|hold on)\b", re.I)
SHORTEST = 0.3  # seconds. A quick tap isn't talk
LOOKS = 0.35     # seconds between two looks at what has been said so far. Hearing a sentence takes about 0.1


class Talk:
    """Talking by voice: holding the key, listening for the name, interruptions and the spoken answer."""
    def __init__(self, answer: Callable, stop: Callable = lambda: None, e: ears.Ears | None = None, m: mouth.Mouth | None = None,
                 ahead: Callable | None = None):
        self.answer, self.stop_answer = answer, stop
        self.ahead = ahead                    # is told what has been heard so far at each short pause (core/ahead.py)
        self.so_far = ""                      # the words so far, for the screen
        self.ears, self.mouth = e or ears.Ears(), m or mouth.Mouth()
        self.turn = turn.Turn()
        self.mic, self._shown = lambda on: None, False  # told each time the microphone opens or closes
        self.state, self.problem = "off", ""
        self.name_on = False
        self._lock = threading.Lock()
        self._held = 0.0
        self._name = None
        self.saying = ""                      # what the voice says now, so that it doesn't take its own words for the owner's
        self.open_until = 0.0                 # after an interruption the next sentence needs no name
        self.first_word: float | None = None  # seconds from letting go until the voice began, last time

    @property
    def hears(self) -> bool:
        """The microphone is open, for one sentence or for the name."""
        return self.state == "listening" or self._name is not None

    def _sign(self) -> None:
        if self.hears != self._shown:
            self._shown = self.hears
            self.mic(self._shown)

    def load(self) -> None:
        """Takes about three seconds, so it is done in the background when the app starts."""
        try:
            self.ears.load()
            self.state = "ready"
            self.mouth.load()
        except Exception as e:
            self.problem = f"{type(e).__name__}: {e}"

    # --- holding ---

    def press(self) -> None:
        with self._lock:
            if self.state == "listening":
                return
            self.mouth.stop()  # it never listens to itself
            self.stop_answer() if self.state == "thinking" else None
            self._name_pause()
            try:
                self.ears.open()
            except Exception:  # it goes on listening for its name, although this time the microphone couldn't be opened
                threading.Thread(target=self._name_go, daemon=True).start()
                raise
            self._held, self.state = time.monotonic(), "listening"
            self.so_far = ""
        if self.ahead:
            threading.Thread(target=self._follow, args=(self._held,), name="follows the talk", daemon=True).start()
        self._sign()

    def _meant(self, heard: str) -> str:
        """What was heard, with the names right and without "Corvus" in front."""
        return words.correct(ears.called(heard) or heard, *words.table())

    def _follow(self, turn: float) -> None:
        """While the key is held: the words so far for the screen, and at each short pause a start on understanding them. Nothing is done yet."""
        mine = lambda: self.state == "listening" and self._held == turn
        heard, next_look, thought = 0, 0.0, 0
        try:
            while mine():
                time.sleep(0.07)
                begun, sound = time.monotonic(), self.ears.so_far()
                pause = ears.paused(sound) and len(sound) - thought > ears.RATE * 0.5
                if len(sound) < ears.RATE * SHORTEST or not pause and (begun < next_look or len(sound) - heard < ears.RATE * 0.2):
                    continue
                heard, text = len(sound), self._meant(self.ears.understand(sound))
                if not mine():
                    return
                self.so_far = text
                if pause:
                    thought = len(sound)
                    if text:
                        self.ahead(text)
                now = time.monotonic()
                next_look = now + max(LOOKS, 3 * (now - begun))  # at most a quarter of the time, however long the talk gets
        except Exception as e:  # letting go works as always
            self.problem = f"{type(e).__name__}: {e}"

    def _early(self, sound: np.ndarray) -> None:
        """A short pause after its name was said. It may go on, so this is only a start."""
        text = ears.called(self.ears.understand(sound))
        if text:
            self.ahead(words.correct(text, *words.table()))

    def drop(self) -> None:
        """Lets go without an answer, for example when the key was part of a shortcut."""
        with self._lock:
            if self.state == "listening":
                self.ears.close()
                self.state = "ready"
        self._name_go()
        self._sign()

    def release(self):
        """The reply, or None if nobody spoke."""
        with self._lock:
            if self.state != "listening":
                return None
            sound, let_go = self.ears.close(), time.monotonic()
            self.state = "thinking"
        self._sign()
        try:
            if let_go - self._held < SHORTEST:
                return None
            return self._answer(self.ears.understand(sound), let_go)
        finally:
            with self._lock:
                if self.state == "thinking":
                    self.state = "ready"
            self._name_go()
            self._sign()

    def _answer(self, heard, let_go):
        heard = self._meant(heard) if heard else ""
        if not heard:
            return None
        ready: queue.Queue = queue.Queue()
        given, spoken = 0, []

        def part(text: str):
            """Each sentence is spoken as soon as it is finished, while the model writes the next one."""
            nonlocal given
            whole = words.pieces(text)[:-1]
            if whole and not given and is_english(whole[0]):
                self._say(iter(ready.get, None), let_go)
            if given or whole and is_english(whole[0]):
                for sentence in whole[given:]:
                    ready.put(sentence)
                    spoken.append(sentence)
                given = max(given, len(whole))
        try:
            reply = self.answer(heard, part)
            if given:
                whole = words.pieces(reply.text)
                for sentence in whole[given:] if whole[:given] == spoken else whole:  # the answer became another one after the check
                    ready.put(sentence)
            else:
                self.speak(reply.text, let_go)
            return heard, reply
        finally:
            ready.put(None)

    def speak(self, text: str, since: float | None = None) -> None:
        """In the background. The voice only knows English, so anything else is only shown."""
        said = words.pieces(text)
        if said and is_english(text):
            self._say(said, since)

    def _say(self, said, since=None):
        if self.state == "listening":
            return

        def begun():
            if self.state == "listening":  # the owner began to talk while the first sentence was being made
                return self.mouth.stop()
            self.state = "speaking"
            self.first_word = time.monotonic() - since if since else None

        def kept():
            for sentence in said:
                self.saying = f"{self.saying[-300:]} {sentence}"
                yield sentence

        def work():
            self.saying = ""
            try:
                self.mouth.say(kept(), begun)
            except Exception as e:
                self.problem = f"{type(e).__name__}: {e}"
            finally:
                with self._lock:
                    if self.state == "speaking":
                        self.state = "ready"
        threading.Thread(target=work, name="voice", daemon=True).start()

    def quiet(self) -> None:
        self.mouth.stop()

    # --- the name ---

    def listen_for_name(self, on: bool) -> None:
        self.name_on = on
        self._name_go() if on else self._name_pause()
        self._sign()

    def _name_pause(self):
        running, self._name = self._name, None
        if running:
            running.set()

    def _name_go(self):
        with self._lock:
            if not self.name_on or self._name or self.state == "listening":
                return
            self._name = threading.Event()
            threading.Thread(target=self._for_name, args=(self._name,), name="name", daemon=True).start()

    def _own(self, heard):
        """Whether these are the voice's own words, heard back from the speakers."""
        mine, got = set(re.findall(r"\w+", self.saying.casefold())), re.findall(r"\w+", heard.casefold())
        return bool(got) and sum(w in mine for w in got) / len(got) >= 0.7

    def interrupts(self, heard: str) -> bool:
        """The name or "stop", said while the voice speaks, when the voice doesn't say that word itself."""
        said = self.saying[-300:]
        named = lambda t: any(ears.called(" ".join(t.split()[n:])) is not None for n in range(len(t.split())))
        return bool(named(heard) and not named(said) or {m.casefold() for m in ENOUGH.findall(heard)} - {m.casefold() for m in ENOUGH.findall(said)})

    def _for_name(self, end: threading.Event):
        """Every sentence is turned into text here on the PC. Without the name in front it is forgotten at once."""
        heard: queue.Queue = queue.Queue(maxsize=200)

        def more(data, *_):
            if self.state in ("ready", "speaking"):  # not while it thinks. While it speaks, only to be interrupted
                try:
                    heard.put_nowait(data[:, 0].copy())
                except queue.Full:
                    pass
        done = self.turn.done if self.turn.there() else None
        cut = lambda: ears.Pieces(done, self._early if self.ahead else None)
        pieces, near, looked = cut(), np.zeros(0, np.float32), 0.0
        try:
            with device.opened(lambda: self.ears.sound().InputStream(samplerate=ears.RATE, channels=1, dtype="float32", callback=more)):
                while not end.is_set():
                    try:
                        sound = heard.get(timeout=0.3)
                    except queue.Empty:
                        continue
                    if self.state == "speaking":
                        near = np.concatenate([near, sound])[-int(ears.RATE * 2.2):]
                        if time.monotonic() - looked > 0.5 and len(near) > ears.RATE * 0.6:
                            looked = time.monotonic()
                            if self.interrupts(self.ears.understand(near)):
                                self.mouth.stop()
                                self.open_until, near, pieces = time.monotonic() + 7, np.zeros(0, np.float32), cut()
                        continue
                    near = near[:0]
                    for piece in pieces.add(sound):
                        heard_ = self.ears.understand(piece)
                        text = ears.called(heard_)
                        if text is None and heard_ and time.monotonic() < self.open_until and not self._own(heard_):
                            text = heard_
                        if text is not None:
                            self.open_until = 0.0
                        if text is None or end.is_set():
                            continue
                        self.state = "thinking"
                        try:
                            if text:
                                self._answer(text, time.monotonic())
                            else:
                                self.speak("Yes?")
                        except Exception as e:
                            self.problem = f"{type(e).__name__}: {e}"
                        finally:
                            with self._lock:
                                if self.state == "thinking":
                                    self.state = "ready"
        except Exception as e:
            self.problem = f"{type(e).__name__}: {e}"
        finally:
            if self._name is end:
                self._name = None
            self._sign()


def hold_key(talk: Talk, done: Callable, end: threading.Event, key: int = 0xA3, down: Callable[[int], bool] | None = None) -> None:
    """Right Ctrl, held alone. Another key or a mouse button at the same time makes it an ordinary shortcut, and nothing is heard.

    Nothing is recorded about keys. While Right Ctrl is held, it only asks whether any other key is down.
    """
    if down is None:
        import ctypes
        user32 = ctypes.WinDLL("user32")

        def down(k):
            return bool(user32.GetAsyncKeyState(k) & 0x8000)
    others = [k for k in (1, 2, 4, 5, 6, *range(8, 255)) if k not in (key, 0x11, 0x10, 0x12) and not 0xE8 <= k <= 0xFF]
    while not end.wait(0.03):
        if not down(key):
            continue
        begun, open_, spoiled = time.monotonic(), False, False
        while down(key) and not end.is_set():
            if any(down(k) for k in others):
                spoiled = True
                if open_:
                    talk.drop()
                    open_ = False
            elif not open_ and not spoiled and time.monotonic() - begun > 0.2:
                try:
                    talk.press()
                    open_ = True
                except Exception as e:
                    talk.problem, spoiled = f"{type(e).__name__}: {e}", True
            end.wait(0.02)
        if open_:
            threading.Thread(target=lambda: done(talk.release()), daemon=True).start()
