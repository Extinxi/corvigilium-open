"""Reading the settings on top of a note."""
import re
from pathlib import Path

import yaml


def head(text: str, *, as_text: bool = False) -> dict:
    """`as_text` keeps every value as written, so the name +1 doesn't become the number 1."""
    m = re.match(r"\ufeff?---\r?\n(.*?)\r?\n---", text, re.S)
    try:
        data = yaml.load(m[1], yaml.BaseLoader if as_text else yaml.SafeLoader) if m else {}
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def section(text: str, *names: str) -> list[str]:
    """The points under a heading, as plain text."""
    m = re.search(rf"^##+ (?:{'|'.join(map(re.escape, names))})[ \t]*\r?\n(.*?)(?=^##? |\Z)", text, re.S | re.M | re.I)
    points = re.findall(r"^[-*] +(?:\[ \] +)?(.+)$|^\d+\. +(.+)$", m[1], re.M) if m else []
    return [plain(a or b) for a, b in points]


def plain(text: str) -> str:
    """The text on one line, without link syntax, stars and backticks."""
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return " ".join(re.sub(r"[*`]", "", text).split())


def read(path: Path) -> str:
    """A note's text. Bytes that aren't UTF-8 are replaced, not an error."""
    return path.read_text(encoding="utf-8-sig", errors="replace")


def short(text: str, length: int = 160) -> str:
    """The first sentence, or as many whole words as fit."""
    first = re.split(r"(?<=[.!?]) (?=[A-ZÆØÅ])", text)[0]
    return first if len(first) <= length else first[:length].rsplit(" ", 1)[0].rstrip(",;:") + " …"
