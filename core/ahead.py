"""Begins to understand while the owner still talks, so that less is left to wait for afterwards. The idea is from Freefall and Skydive: docs/WHY.md.

At a short pause in the talk the local model already makes its plan (core/understand.py), which takes it over a second. It only thinks: nothing is done before the whole
sentence has been heard, and a plan is only used when it was made for exactly the words that were heard in the end. Reading what is open beforehand was tried
too, when the key goes down, and gained only 0.07 seconds."""
import copy
import re
import threading

from models import catalog, ollama

from . import db as store
from . import free, tools, understand

_same = lambda text: re.findall(r"\w+", text.casefold())


def fits(corvus, text: str) -> bool:
    """Whether a sentence is one that gets a plan."""
    return not (free.no_plan(text) or corvus.file_text or len(text.split()) <= corvus.long)


class Ahead:
    """One plan at a time. A newer sentence ends the one before."""

    def __init__(self, corvus, connect=store.connect):
        self.corvus, self.connect, self._lock = corvus, connect, threading.Lock()
        self._words, self._got, self._session, self._ready = None, None, None, threading.Event()

    def begin(self, text: str) -> None:
        """`text` is what has been heard so far."""
        if _same(text) == self._words or not fits(self.corvus, text):
            return
        self.drop()
        with self._lock:
            self._words, self._got, self._ready = _same(text), None, threading.Event()
            threading.Thread(target=self._think, args=(text, self._ready), name="understands ahead", daemon=True).start()

    def drop(self) -> None:
        with self._lock:
            session, self._session, self._words = self._session, None, None
        if session:
            session.stop()

    def _think(self, text, ready):
        base = None
        try:
            base = self.connect()
            twin = copy.copy(self.corvus)  # the same PC and programs, with a connection of its own to look with
            twin.db = base
            model = catalog.current(base)
            if model["where"] != "local" or not free.can(model["name"]):
                return
            hands = tools.Toolbox(twin, text, False, 0, model["id"]).hands
            files = [hands._name(f) for f in understand.near(text)]
            got = understand.plan(model["name"], text, understand.around(twin, text, files), free.CONTEXT, files, lambda s: self._mine(s, ready))
            with self._lock:
                if self._ready is ready:
                    self._got = (model["name"], files, got) if got else None
        except Exception:  # then it is simply understood afterwards, as before
            pass
        finally:
            ready.set()
            if base:
                base.close()

    def _mine(self, session, ready):
        with self._lock:
            if self._ready is ready and self._words is not None:
                self._session = session
            else:
                session.stop()

    def take(self, text: str, model: str, stopped=lambda: False):
        """(files, plan) when it was made for these words, or None. Waits for one that is nearly done."""
        with self._lock:
            mine, ready = self._words == _same(text) and bool(text), self._ready
        if not mine:
            self.drop()
            return None
        while not ready.wait(0.05):
            if stopped():
                self.drop()
                return None
        with self._lock:
            got, self._got, self._words, self._session = self._got, None, None, None
        return got[1:] if got and got[0] == model else None
