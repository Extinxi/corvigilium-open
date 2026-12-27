"""What is never kept, and what never goes to Claude."""
import json
import os
import re

from models import catalog

WORD = r"passwords?|passord|passcode|passphrase|pin(?: ?code)?|2fa|one.time code|recovery (?:code|key|phrase)|api.?key|access token|token|secret key|cvv|cvc|security code|kode"
SECRET = re.compile(r"password|passord|passcode|pin ?code|2fa|one.time code|recovery (?:code|key|phrase)|api.?key|token|secret key|cvv|cvc|card number|account number|passport number|kortnummer|kontonummer|fødselsnummer|personnummer|social security", re.I)
GIVEN = re.compile(rf"(\b(?:{WORD})\b(?:\s+(?:for|to|on|of|til)\s+(?:[\w.@-]+\s+){{0,3}}?[\w.@-]+)?\s*(?:is|are|was|er|=|:)\s*)(?!(?:not|wrong|right|on|in|at|too|very|the|a|my|for|correct|lost|gone|old|new|safe|weak|strong|saved|missing|changed|empty|invalid)(?=[\s.,;:!?]|$))(\S+)", re.I)
CODE = re.compile(r"(\bcodes?\b(?:\s+(?:for|to|of)\s+(?:\w+\s+){1,3}?)?\s*(?:is|are|was|:|=)?\s*)\d(?: ?\d){3,7}\b", re.I)
KEYS = re.compile(r"\b(?:sk|pk|ghp|gho|github_pat|xox[abp]|AKIA|AIza|glpat|hf)[-_]?[\w-]{16,}|\beyJ[\w-]{10,}\.[\w-]+\.[\w-]+")
LONG = re.compile(r"(?<![\w.-])\d(?:[ .-]?\d){10,18}(?![\w-])")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[\dA-Z]{4}){2,7}(?: ?[\dA-Z]{1,3})?\b")
DATES = re.compile(r"\d{4}-\d\d-\d\d|\d\d?[./]\d\d?[./]\d{4}")
OUT = "[left out]"
# Words that mark what is said as private.
MARK = re.compile(r"\b(?:keep (?:this|it|that) (?:private|between us|to yourself)|(?:this|that|it)(?:'s| is) private|(?:just |only )?between (?:us|you and me)|private(?:ly)?[:,]|remember privately|privately remember"
                  r"|(?:don't|do not|never) (?:tell|send|show) (?:this |that |it )?(?:to )?claude)", re.I)


def _is_number(text: str) -> bool:
    """A card (its last digit adds up), a Norwegian birth or account number (11 digits), but not two dates or a time."""
    digits = [int(d) for d in re.sub(r"\D", "", text)]
    if len(digits) == 11:
        return True
    twice = [d * 2 - 9 * (d > 4) if n % 2 else d for n, d in enumerate(reversed(digits))]
    return 13 <= len(digits) <= 19 and sum(twice) % 10 == 0


def mask(text: str) -> str:
    """The text without passwords, codes, keys, and card, account and ID numbers."""
    dates = [m.span() for m in DATES.finditer(text)]
    text = LONG.sub(lambda m: OUT if _is_number(m[0]) and not any(a < m.end() and m.start() < b for a, b in dates) else m[0], text)
    return IBAN.sub(OUT, KEYS.sub(OUT, CODE.sub(rf"\1{OUT}", GIVEN.sub(rf"\1{OUT}", text))))


def secret(text: str) -> bool:
    """Too close to a password or a number like that to be kept as a fact."""
    return bool(SECRET.search(text)) or mask(text) != text or bool(re.search(r"\b\d{6,}\b", DATES.sub("", text)))


# --- notes, files and folders that Claude never gets ---

def places(db) -> list[str]:
    """The files and folders the owner has marked as private."""
    return json.loads(catalog.get(db, "private.paths", "[]"))


def mark(db, path, on: bool = True) -> None:
    """Marks a file or folder as private, or takes the mark away with `on` False."""
    path = os.path.normcase(os.path.realpath(path))
    catalog.put(db, "private.paths", json.dumps(sorted({*places(db), path} if on else {*places(db)} - {path})))


def closed(db, path) -> bool:
    """Marked by the owner, inside a marked folder, or a note with `private: true` at its top."""
    real = os.path.normcase(os.path.realpath(path))
    if any(real == p or real.startswith(p.rstrip("\\/") + os.sep) for p in places(db)):
        return True
    if real.endswith(".md"):
        try:
            with open(real, encoding="utf-8-sig", errors="replace") as f:
                return bool(re.match(r"---\r?\n(?:(?!---).*\n)*?private: *[\"']?(?:true|yes)\b", f.read(4000), re.I))
        except OSError:
            return False
    return False


def holds(db, folder) -> bool:
    """Whether this folder is marked, lies in something marked, or has something marked inside it, a note with `private: true` too."""
    real = os.path.normcase(os.path.realpath(folder)).rstrip("\\/") + os.sep
    if closed(db, folder) or any(p.startswith(real) for p in places(db)):
        return True
    for at, folders, files in os.walk(folder):
        folders[:] = [f for f in folders if f not in (".git", ".venv", "venv", "node_modules", "__pycache__")]
        if any(f.lower().endswith(".md") and closed(db, os.path.join(at, f)) for f in files):
            return True
    return False
