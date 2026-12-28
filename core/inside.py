"""Which files hold the answer, by the words in them: "Kari's phone number" is a line in contacts.csv, and no file has those three words in a row.

Every word counts by how rare it is among the files, and the lines that fit best come along, so a small model doesn't have to guess a file's name first.
"""
import math
import re
import time
from collections import OrderedDict
from pathlib import Path
from typing import Callable, NamedTuple

ENDINGS = {"pdf", "docx", "pptx", "xlsx", "csv", "txt", "md", "rtf"}
SMALL = set("""the and for you can not its was are but get got had has him his her how now one out put say see she too two use who why yes yet all any did off old our own way let may via
what when where which whose that this these those there then than with from into onto about again have been does will would could should shall must much many more most some please just like
need want know tell find show give copy paste look think remember said say says write wrote written file files folder document documents note notes chat owner corvus mine your their them they""".split())
MOST = 20_000_000
_kept: "OrderedDict[tuple, str]" = OrderedDict()


class Hit(NamedTuple):
    path: Path
    lines: list[str]
    words: set[str]   # which of the words are in it


def fold(text: str) -> str:
    return text.casefold().translate(str.maketrans("øåäöéèüò", "oaaoeeuo")).replace("æ", "ae").replace("’", "'")


def words_of(text: str) -> list[str]:
    """The words that say something, each as it can begin in a file."""
    found = (re.sub(r"'s?$", "", w) for w in re.findall(r"[^\W_]+(?:'s?)?", fold(text)))
    return list(dict.fromkeys(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in found if len(w) > 2 and w not in SMALL))


def _has(word: str, text: str) -> bool:
    return bool(re.search(rf"(?<![^\W_]){re.escape(word)}", text))


def _text(path: Path, read: Callable[[Path], str]) -> str:
    s = path.stat()
    key = (str(path), s.st_mtime_ns, s.st_size)
    if key not in _kept:
        _kept[key] = read(path)[:200_000]
        while len(_kept) > 200:
            _kept.popitem(last=False)
    _kept.move_to_end(key)
    return _kept[key]


def look(text: str, paths, read: Callable[[Path], str], seconds: float = 4, most: int = 4) -> tuple[list[Hit], list[str]]:
    """The files that fit best with their best lines, and the words that no file has. The newest are read first, for at most this long."""
    words, end, dated = words_of(text), time.monotonic() + seconds, []
    if not words:
        return [], []
    for p in paths:
        try:
            s = p.stat()
        except OSError:
            continue
        if p.suffix.casefold().lstrip(".") in ENDINGS and 0 < s.st_size < MOST:
            dated.append((s.st_mtime, p))
    read_, count = [], dict.fromkeys(words, 0)
    for _, p in sorted(dated, key=lambda x: -x[0]):
        if time.monotonic() > end:
            break
        try:
            whole = _text(p, read)
        except (OSError, ValueError):
            continue
        low = fold(f"{p.stem}\n{whole}")
        there = {w for w in words if _has(w, low)}
        for w in there:
            count[w] += 1
        read_.append((p, whole, there))
    weight = {w: math.log(1 + len(read_) / n) for w, n in count.items() if n}
    worth = lambda there: sum(weight[w] for w in there)
    fits = sorted((r for r in read_ if r[2]), key=lambda r: -worth(r[2]))
    hits = [Hit(p, _lines(p, whole, there, weight), there) for p, whole, there in fits[:most] if worth(there) >= 0.6 * worth(fits[0][2])]
    return hits, [w for w in words if not count[w]]


def _lines(path, whole, there, weight, most=3):
    rows = [" ".join(r.split()) for r in whole.splitlines() if r.strip()]
    if len(whole) < 900 and len(rows) <= 25:
        return [r[:240] for r in rows]  # all of a short one, or the line beside the one that fits is missed
    good = sorted(((sum(weight[w] for w in there if _has(w, fold(r))), -n) for n, r in enumerate(rows)), reverse=True)
    picked = {-n for worth, n in good[:most] if worth}
    if picked and path.suffix.casefold() in (".csv", ".xlsx"):
        picked.add(0)  # what the columns are
    return [rows[n][:240] for n in sorted(picked)]
