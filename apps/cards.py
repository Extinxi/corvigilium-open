"""Reads the app cards and finds the command that was said. No AI."""
import json
import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

FILE = Path(__file__).with_name("cards.json")
LEVELS = ("at_once", "undo", "ask", "click", "never")
MAKER = re.compile(r"^(windows|microsoft|google|adobe) ")
SLOT = re.compile(r"\{(\w+)\}")


@dataclass
class Match:
    """The app card command a sentence named, with the words for its slots."""
    app: str
    command: str
    slots: dict = field(default_factory=dict)
    loose: bool = False  # said with a word that often means something else, such as "run"


def load(file: Path = FILE) -> dict:
    """The app cards from the file. ValueError if a command has an unknown level."""
    cards = json.loads(file.read_text(encoding="utf-8"))
    for app in cards["apps"]:
        for c in app["commands"]:
            if c["level"] not in LEVELS:
                raise ValueError(f"{app['id']}.{c['id']} has an unknown level")
    return cards


def plain(text: str) -> str:
    """Small letters, single spaces, no punctuation around it."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(text.strip(" \t\r\n.,!?…").split())


def find(text: str, cards: dict, *, tested_only: bool) -> Match | None:
    """The sentence with the most fixed words wins, so 'search for x' beats 'open {app}'."""
    said, best = plain(text), None
    original = " ".join(unicodedata.normalize("NFKC", text).strip(" \t\r\n.,!?…").split())
    if not said:
        return None
    for app in cards["apps"]:
        for command in app["commands"]:
            if tested_only and command.get("state", app["state"]) != "tested":  # a command can wait longer than its card
                continue
            for sentence in (*command["say"], *command.get("loose", ())):
                m = _pattern(sentence).fullmatch(original)
                if not m:
                    continue
                fixed = len(SLOT.sub("", sentence).replace(" ", ""))
                if best is None or fixed > best[0]:
                    slots = {k: re.sub(r"[\s,]+(?:please|thanks|thank you)$", "", v.strip(), flags=re.I) for k, v in m.groupdict().items()}
                    best = (fixed, Match(app["id"], command["id"], slots, sentence in command.get("loose", ())))
    return best[1] if best else None


# What people say around an order. "Can you play my music?" and "no, I asked you, can you play my music" are "play my music".
AROUND = re.compile(r"^(?:(?:(?:hey|hi|hello|ok|okay) (?:there|assistant|computer|bot|buddy|man|voice)|assistant|computer|listen|look(?=,)|wait|hmm+|sure(?: thing)?|maybe|yep|whoops|oops|(?:just )?a quick request|here(?=,)|just a (?:second|moment)|one more thing|oh|hey|hi|yo|very good|very nice|good|great|nice|perfect|cool|awesome|ok|okay|yes|yeah|no|nah|so|well|um+|uh+|please|just|now|then|and|also|alright|right|corvus|actually|quickly)\b[\s,.!?:]*"
                    r"|(?:i (?:asked|told) you(?: to)?|i said|what about|how about|(?:i(?:'d| would) like|i want|i need|i wanna)(?: you)? to|i wanna|(?:go ahead|go on|get going|hurry up|do me a favou?r)(?: then)?(?:(?=,)| and)|(?:you know what(?: i want)?|let(?:'|’)?s do this)(?=\s*[,?:.])|i (?:just )?(?:think|guess) (?:(?:we|you) should|i(?:'|’)?d like to)|you (?:gotta|have to|need to|should)|(?:could|can|may) i get you to|why don(?:'|’)?t (?:you|we)(?: just)?|(?:can|could|may) i ask you to|is it ok(?:ay)? if i ask you to|i was (?:just )?wondering if (?:you|we) (?:could|can)(?: just)?|here(?:'|’)?s what i (?:need|want)|sorry(?: about that)?,?(?: but)?|try to|try and|let(?:'|’)?s|would you mind"
                    r"|(?:can|could|will|would) (?:you|ya|we|i)(?: go(?: ahead)?(?: and)?(?= (?:can|could|open|play|add|put)\b))?|the(?= (?:open|play|start|close|pause) )|do you think you can)\b[\s,.!?:]*)+", re.I)
AFTER = re.compile(r"(?:[\s,]+(?:please and thanks|(?:will|would|can|could) you|ok|okay|will ya|here|already|over there|(?:when|if) you (?:can|get a (?:second|moment|chance|minute))|(?:that(?:'|’)?s|it(?:'|’)?s) (?:what i (?:want|need|asked for)|the order|all)(?: done)?|i say|is all i (?:want|need)|if you (?:don(?:'|’)?t mind|would|could|will)|right away|real fast|on (?:my|this|the) (?:pc|computer)|please|for me|real quick|really quick|quickly|if you can|for a (?:second|moment|minute)|right now|now|thanks|thank you|corvus))+$", re.I)
AND = re.compile(r"\s*(?:,\s*)?\b(?:and then|then|and also|and)\b\s+|\s*[,;]\s+", re.I)


def bare(text: str) -> str:
    """The order itself, without politeness and sounds."""
    text = " ".join(re.sub(r"\b(?:um+|uh+|erm+)\b,?", " ", text, flags=re.I).split()).strip(" .,!?…")
    text = re.sub(r"(?<=\w) dot (?=(?:com|net|org|no|io|tv|gg|dev|co)\b)", ".", text, flags=re.I)
    text = re.sub(r"\bweb ?page\b", "page", re.sub(r"\b(?:you|u) ?tubes?\b", "YouTube", text, flags=re.I), flags=re.I)  # as speech writes it
    text = AFTER.sub("", AROUND.sub("", text, count=1)).strip(" .,!?…")
    text = re.sub(r"^(?:navigate|head(?: on)?(?: over)?|hop over) (?:to|on)\b", "go to", text, flags=re.I)
    text = re.sub(r"^(show|open) me (?=(?:my|the)\b)", r"\1 ", text, flags=re.I)
    text = re.sub(r"^(open|play|start|search|clos|tak|skipp|scroll|lock|reload|refresh|sett|turn|mak|mut|launch|show|find|putt)ing\b", lambda m: {"clos": "close", "tak": "take", "skipp": "skip", "sett": "set", "mak": "make", "mut": "mute", "putt": "put"}.get(m[1].lower(), m[1]), text, flags=re.I)  # "would you mind opening"
    text = re.sub(r"^(?:get|have) (.+?) (?:open|up|started|running)(?= (?:and|then) |$)", r"open \1", text, flags=re.I)
    return re.sub(r"^play off\b", "play", text, flags=re.I)


def orders(text: str, cards: dict, *, tested_only: bool) -> list[Match]:
    """One or more orders in one sentence, without a model. Empty when any part of it isn't on a card."""
    def one(part):
        m = find(bare(part), cards, tested_only=tested_only)
        if m and any(re.match(r"(?:me|us|what|how|why|when|who|where|which|if|whether|it|that|this)\b", v, re.I) and len(v.split()) > 1 or len(v.split()) > 12 for v in m.slots.values()):
            return None  # "show me how that works" isn't a program
        return m
    whole, parts = one(text), [p for p in AND.split(bare(text)) if p.strip()]
    joined = whole and any(" and " in s and _pattern(s).fullmatch(bare(text)) for a in cards["apps"] if a["id"] == whole.app for c in a["commands"] if c["id"] == whole.command for s in c["say"])
    if joined or len(parts) < 2 or len(parts) > 5:  # "open YouTube and play x" is on a card as it is
        return [whole] if whole else []
    each = [one(p) for p in parts]
    # "Play this and that" is one name. It is several orders when every part begins one of its own.
    if all(each):
        return each
    return [whole] if whole else []


def _pattern(sentence: str) -> re.Pattern:
    out, at = "", 0
    for m in SLOT.finditer(sentence):
        out += re.escape(sentence[at:m.start()]) + f"(?P<{m[1]}>.+?)"
        at = m.end()
    return re.compile(out + re.escape(sentence[at:]), re.IGNORECASE)


def pick(name: str, choices: dict[str, list[str]]) -> list[str]:
    """Which of these was meant? One answer is sure, several means ask, none means unknown.

    choices: id -> the names it can be called by.
    """
    def same(text):
        return " ".join(plain(text).replace("&", " and ").split())
    want = re.sub(r"^(the|my) ", "", same(name))
    names = {i: [same(n) for n in called] for i, called in choices.items()}
    letters = lambda n: re.sub(r"[^\w+]", "", n)
    for test in (lambda n: n == want,
                 lambda n: len(letters(want)) > 2 and letters(n) == letters(want),
                 lambda n: MAKER.sub("", n) == want,
                 lambda n: n.startswith(want + " ") or f" {want} " in f" {n} ",
                 lambda n: len(want) >= 4 and n.replace(" ", "").startswith(want.replace(" ", ""))):
        hits = [i for i, called in names.items() if any(test(n) for n in called)]
        if hits:
            return hits
    close = {i: max(SequenceMatcher(None, want, n).ratio() for n in called) for i, called in names.items() if called}
    top = max(close.values(), default=0)
    return [i for i, score in close.items() if score >= 0.8 and score > top - 0.05]
