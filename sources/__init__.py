"""One small file for each source of numbers. No source uses a model.

A source is a function `collect(db, day) -> list[Fact]`. An empty list means it answered and there was
nothing. When it can't be read, it raises, and the checkup says so. It never guesses.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    """One thing a source found. `waits` means the owner has to do or know something."""
    text: str
    project: str | None = None
    link: str | None = None     # a note ("vault|path") or an https address
    waits: bool = False         # the owner has to do or know something
    value: float | None = None
    day: str | None = None
