""""Watch me do this": Corvus follows one task that the owner does, writes the steps down, and keeps them as a skill.

It notes what was clicked by name, which window it was in, what a field held afterwards, and Enter or a shortcut with Ctrl.
It never notes single keys, and nothing at all in password fields, sign-in pages, password managers or private windows.
"""
import re
import threading
import time

from . import private, screen

MOST, LIMIT = 60, 600   # steps, seconds
BEGIN = re.compile(r"(?:(?:can you |please |now )*)(?:watch (?:me|how i)(?: (?:do|make))?|learn (?:from me|by watching(?: me)?|this from me)|let me show you|i(?:'ll| will) show you)(?: (?:do|how (?:to|i)))?(?:[,:]? (?P<x>.+))?", re.I)
ENDS = re.compile(r"(?:(?:ok|okay|and|so|now)[, ]+)*(?:(?:i'm |i am |that's |that is |all )?(?:done|finished|it|all of it|how (?:i|you) do it)|stop watching|end)(?:[, ]+(?:corvus|now|thanks|thank you))*", re.I)
SHORTCUTS = {ord(c): c.lower() for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}


class Lesson:
    """`eye` is apps/lesson.py, or a pretend one: at() gives what happened since last time."""

    def __init__(self, name, eye, clock=time.monotonic):
        self.name, self.eye, self.clock = name, eye, clock
        self.steps: list[str] = []
        self.window, self.field, self.over = None, None, threading.Event()
        self.skipped, self.end = False, clock() + LIMIT

    def start(self):
        threading.Thread(target=self._run, name="lesson", daemon=True).start()
        return self

    def _run(self):
        while not self.over.wait(0.03) and self.clock() < self.end and len(self.steps) < MOST:
            try:
                self.look()
            except Exception:  # a window that went away
                pass

    def look(self):
        """One glance: {window, program, title, clicked, button, thing, kind, place, field: (id, name, value) or None, keys, ours}"""
        now = self.eye.glance()
        if now["ours"]:  # talking to Corvus isn't a part of the task
            return
        if screen.shut(now["program"], now["title"]) or now["password"]:
            self.window = self.field = None
            self.skipped = True
            return
        if self.field and (not now["field"] or now["field"][0] != self.field[0]):
            self._wrote()
        if now["window"] != self.window:
            self.window = now["window"]
            self._add(f"In {now['program'].removesuffix('.exe')}, window \"{private.mask(now['title'])[:80]}\"")
        if now["field"]:
            begun = self.field[3] if self.field and self.field[0] == now["field"][0] else now["field"][2]
            self.field = (*now["field"], begun)
        if now["clicked"]:
            thing = f"the {now['kind']} \"{now['thing'][:80]}\"" if now["thing"] else f"the place {now['place'][0]}% from the left and {now['place'][1]}% from the top"
            self._add(f"{now['button']} {thing}")
        if now["keys"]:
            self._wrote()
            self._add(f"Press {now['keys']}")

    def _wrote(self):
        field, self.field = self.field, None
        if field and field[2] != field[3] and field[2].strip():
            text = " ".join(field[2].split())
            self._add(f"Write \"{'[left out]' if private.secret(text) else text[:200]}\" in {field[1][:60] or 'the field'}")

    def _add(self, step):
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def finish(self) -> list[str]:
        self.over.set()
        self._wrote()
        while self.steps and self.steps[-1].startswith("In "):  # going back to Corvus
            self.steps.pop()
        return self.steps


def way(steps) -> str:
    """The steps the owner showed, written as an order to a model."""
    return "Do it the way the owner showed, with what is different this time:\n" + "\n".join(f"{n}. {s}" for n, s in enumerate(steps, 1))
