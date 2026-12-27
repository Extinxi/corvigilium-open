"""Corrects what the speech program hears, before any model sees it. Uses the table in the note Voice Words."""
import difflib
import re

from core import registry

NOTE = "Memory/Voice Words.md"
NEAR = 0.8
# Corvigilium is sometimes heard as "curriculum", which is also a school word. It is only swapped where it is clearly the name:
# right after an order and with nothing more said about it, or in front of a word for the app.
CURRICULUM = re.compile(r"\b(?P<order>(?:open|close|start|restart|quit|exit|minimi[sz]e|update|switch to|go to) )curriculum(?=\W*$|[.!?,;]|\s+(?:and|then|again|now|please|for me)\b)"
                        r"|\bcurriculum(?=(?:'s|’s)? (?:app|project|program|window|dashboard|repo|logo|universe)\b)", re.I)
SCHOOL = re.compile(r"\b(?:school|subjects?|class(?:es)?|teachers?|tests?|exams?|homework|assignments?|grades?|essays?|lessons?|udir|national|vg\d|school"
                    r"|maths?|english|norwegian|science|history|geography|physics|chemistry|biology)\b", re.I)


def table() -> tuple[dict[str, str], list[str]]:
    """The fixed pairs, and the names Corvus should know: the note's and the projects'."""
    data = registry.load()
    note = registry.vault_dirs(data)[data["hub"]] / NOTE
    text = note.read_text(encoding="utf-8-sig") if note.is_file() else ""
    pairs = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[2].lower() == "fixed" and cells[0] and cells[1]:
            pairs[cells[0]] = cells[1]
    part = re.search(r"^## Names it should know\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    names = [n.strip() for n in re.split(r"[,\n]", part[1])] if part else []
    return pairs, [n for n in dict.fromkeys([*names, *(p["name"] for p in registry.projects(data))]) if n]


def correct(text: str, pairs: dict[str, str], names: list[str]) -> str:
    """What was heard, with known mishearings, spelled-out words and near misses of `names` put right."""
    for heard, meant in pairs.items():
        text = re.sub(rf"(?<!\w){re.escape(heard)}(?!\w)", lambda m: meant, text, flags=re.I)
    text = re.sub(r"\b(?:[A-Za-z]-){2,}[A-Za-z]\b", lambda m: m[0].replace("-", "").capitalize(), text)  # "L-I-N-E-R"
    text = re.sub(r"\b([Oo]pen|[Ss]how|[Cc]lose)(?=[A-Z])", r"\1 ", text)  # "OpenZen"
    if not SCHOOL.search(text):
        text = CURRICULUM.sub(lambda m: (m["order"] or "") + "Corvigilium", text)
    words = text.split()
    known = [n for n in names if len(_bare(n)) >= 5]
    at = 0
    while at < len(words):
        best = None
        for name in known:
            count = len(name.split())
            for n in {count, count + 1}:  # one name is sometimes heard as two words
                if at + n > len(words) or any(re.search(r"[.!?,;:]$", x) for x in words[at:at + n - 1]):
                    continue
                heard, want = _bare("".join(words[at:at + n])), _bare(name)
                if heard[:1] != want[:1] or abs(len(heard) - len(want)) > 2:
                    continue
                near = difflib.SequenceMatcher(None, heard, want).ratio()
                if 0.6 <= near < NEAR and heard[-1] == want[-1] and len(_bones(want)) >= 5 and _bones(heard) == _bones(want):
                    near = NEAR  # "Rivakamen" and "Revoke Men" are Sonoramen: the same consonants in the same order
                if near >= NEAR and (best is None or near > best[0]):
                    best = (near, name, n)
        if best:
            _, name, n = best
            end = re.search(r"(?:'s|’s)?[.!?,;:]*$", words[at + n - 1])[0]
            words[at:at + n] = [name + end]
        at += 1
    return " ".join(words)


def _bare(text: str) -> str:
    return re.sub(r"(?:'s|’s)$|[\W_]", "", text.casefold())


def _bones(word: str) -> str:
    return re.sub(r"(.)\1+", r"\1", re.sub("[aeiouyæøå]", "", word.replace("ck", "k").replace("c", "k").replace("ph", "f")))


FIRST = re.compile(r"(?:\S+\s+){2,}?\S+[,;:]\s+(?=\w)|(?:\S+\s+){6,}?(?=(?:and|or|but|which|that|with|because|for|from|where|when|while|so|as|to|in|on)\s)")


def pieces(text: str) -> list[str]:
    """The sentences, with the first one cut at a natural pause, so the voice can begin before it is finished.

    The cut only depends on what is before it, so it stays the same while the answer is being written.
    """
    whole = sentences(text)
    m = FIRST.match(whole[0]) if whole else None
    return [whole[0][:m.end()].strip(), whole[0][m.end():], *whole[1:]] if m and m.end() < len(whole[0]) else whole


def sentences(text: str) -> list[str]:
    """What should be said, without signs that only look right on a screen."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[*_`#>|]+", "", text)
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p for p in (re.sub(r"^\s*(?:[-•]|\d+\.)\s*", "", x).strip() for x in parts) if re.search(r"\w", p)]
