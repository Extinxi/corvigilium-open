"""Does what an app card says and checks that it happened. Answers in one plain sentence."""
import re
import time
from dataclasses import dataclass, field

from . import cards, matching, names


@dataclass
class Result:
    """How a card command went, and what may have to happen next."""
    ok: bool
    say: str
    choices: list[str] = field(default_factory=list)  # filled when Corvus has to ask which one
    waits: str | None = None   # the part of the command that the next sentence gives
    later: int | None = None   # it can be done in this many seconds
    undo: tuple | None = None  # (command, slots) that takes it back
    confirm: tuple | None = None  # (command, slots, question) that needs a yes first
    look: tuple | None = None  # (picture, question) for a local model that can see
    use: tuple | None = None   # (window, app, task) for the steps in core/route.py
    by_mouse: bool = False     # it has no name to press, but it can be looked for and clicked
    left_pc: bool = False      # words were sent to the internet


class Programs:
    """Open, show and close any installed program."""

    def __init__(self, system=None):
        if system is None:
            from . import windows as system
        self.system = system
        self.apps: list[dict] = []
        self.asked = 0.0
        self.short: dict[str, str] = {}

    def refresh(self) -> None:
        self.apps = self.system.installed()
        self.asked = time.monotonic()
        # "Blender 5.3" is also "blender", unless something else has that name.
        full = {cards.plain(a["name"]) for a in self.apps}
        short = [names.VERSION.sub("", cards.plain(a["name"])) for a in self.apps]
        self.short = {cards.plain(a["name"]): s for a, s in zip(self.apps, short) if s and s != cards.plain(a["name"]) and not any(n != cards.plain(a["name"]) and (n == s or n.startswith(s + " ")) and not names.QUIET.search(n) for n in full)}

    def heard_as(self, app: dict, all_cards: dict) -> list[str]:
        more = [n for c in all_cards["apps"]
                if cards.plain(c["name"]) == cards.plain(app["name"]) for n in c.get("heard_as", [])]
        name = cards.plain(app["name"])
        return [app["name"], *more, *([self.short[name]] if name in self.short else []), *names.PROGRAMS.get(name, ())]

    def run(self, command: str, name: str, all_cards: dict) -> Result:
        if command not in ("open", "show", "close"):
            return Result(False, "I can't do that yet")
        if not self.apps:
            self.refresh()
        found = self._find(name, all_cards)
        if not found and time.monotonic() - self.asked > 120:  # it may have been installed since we looked. Asking Windows takes seconds
            self.refresh()
            found = self._find(name, all_cards)
        if not found:
            return Result(False, f"I can't find a program called {name}")
        if len(found) > 1:
            names = sorted({a["name"] for a in found})
            return Result(False, "Which one: " + ", ".join(names[:5]) + "?", names)
        return getattr(self, "_" + command)(found[0])

    def named(self, name: str, all_cards: dict) -> list[dict]:
        """The installed programs with that name."""
        if not self.apps:
            self.refresh()
        return self._find(name, all_cards)

    def _find(self, name, all_cards):
        by_id = {a["id"]: a for a in self.apps}
        called = {i: self.heard_as(a, all_cards) for i, a in by_id.items()}
        hits = [i for i, a in by_id.items() if cards.plain(a["name"]) == cards.plain(name)]
        tries = [name, re.sub(r"^(?:(?:up|me|the|my|a|an|some|that|this)\s+)+", "", name, flags=re.I)]
        tries.append(re.sub(r"\s+(?:app|application|program|game|launcher|software|window|up)$", "", tries[1], flags=re.I))
        for words in dict.fromkeys(tries):
            # An installer or a manual only counts when its whole name was said.
            hits = hits or cards.pick(words, {i: n for i, n in called.items() if not names.QUIET.search(by_id[i]["name"])})
        apps, seen = [], set()
        for a in (by_id[i] for i in hits):
            key = (a["name"].casefold(), a["exe"].casefold())
            if key not in seen:  # the same program can be in the Start menu twice
                seen.add(key)
                apps.append(a)
        return apps

    def _open(self, app):
        there = self.system.windows_of(app)
        if there:
            self.system.to_front(there[0])
            return Result(True, f"{app['name']} was already open")
        self.system.start(app)
        if self.system.wait_for(lambda: self.system.windows_of(app), 15):
            return Result(True, f"{app['name']} is open")
        return Result(False, f"I started {app['name']}, but I don't see its window")

    def _show(self, app):
        there = self.system.windows_of(app)
        if not there:  # "go to Discord" is meant as open it
            return self._open(app)
        if self.system.to_front(there[0]):
            return Result(True, f"Here is {app['name']}")
        return Result(False, f"Windows wouldn't let me bring {app['name']} to the front")

    def _close(self, app):
        there = self.system.windows_of(app)
        if not there:
            return Result(False, f"I don't see an open window of {app['name']}")
        if matching.is_terminal(app):
            return Result(False, f"Something may be running in {app['name']}, so please close it yourself")
        for window in there:
            self.system.ask_to_close(window)
        if self.system.wait_for(lambda: not any(self.system.exists(w) for w in there), 5):
            return Result(True, f"{app['name']} is closed")
        return Result(False, f"{app['name']} is still open. It may be asking you about unsaved work")
