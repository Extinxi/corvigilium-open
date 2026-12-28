"""Small things said in the middle of a talk that need no model: "make yourself full screen", "open my CV on GitHub", "play that song in Liner".

Each of them went wrong in a real talk, because a model or another command took the sentence for something else.
"""
import difflib
import re
from datetime import date, timedelta

from . import calendar

_SELF = r"(?:yourself|corvus|corvigilium|your (?:own )?(?:window|tab|app|page|screen)|this (?:tab|window|app|page) yourself)"
_WHOLE = r"(?:full[- ]?screen|(?:the |my |up )*(?:whole|full|entire) (?:screen|monitor)|as big as (?:possible|you can)|maximi[sz]ed?)"
FULL = re.compile(rf"\b(?:make|making|put|set|get|turn|have|let)\b.{{0,30}}\b{_SELF}\b.{{0,60}}\b{_WHOLE}|\bmaximi[sz]e {_SELF}\b|(?:please )?(?:can you |could you )?go (?:in |in to |into )?full[- ]?screen(?: please)?\W*$", re.I)
NORMAL = re.compile(rf"\b(?:make|put|set|get)\b.{{0,30}}\b{_SELF}\b.{{0,30}}\b(?:smaller|normal(?: size)?|small)\b|(?:please )?(?:can you |could you )?(?:exit|leave|stop|close) (?:the )?full[- ]?screen(?: please)?\W*$", re.I)
NOT_NOW = re.compile(r"^\W*(?:how|why|when|what if|did|does|is|was|don'?t|do not|never)\b|\b(?:button|feature|setting|option|shortcut|code|every time|always|when(?:ever)? (?:i|you)|if (?:i|you)|don'?t|video|game|youtube|zen|liner)\b", re.I)
_LINER = r"(?:in|inside|on|from|with)(?: of)?(?: the)? (?:liner|linear)(?: app)?"
IN_LINER = re.compile(rf"^(?:(?:no|now|but|and|okay|ok|i mean|i said)[, ]+)*(?P<x>\w.{{1,80}}?) {_LINER}$", re.I)
OPEN_PLAY = re.compile(r"(?:please )?(?:(?:can|could|will) you )?(?:please )?(?:open|start|go (?:in)?to)(?: up)?(?: the| my)? (?:liner|linear),? (?:and )?(?:then )?(?:play|put on) (?P<x>.+)", re.I)
JUST_PLAY = re.compile(r"(?:please )?(?:(?:can|could|will) you )?(?:please )?(?:play|put on) (?P<x>.+)", re.I)
NOT_A_SONG = re.compile(r"\b(?:youtube|video|movie|film|clip|game|spotify|netflix|twitch|next|previous|again|louder|it|that|this|something|(?:some |my )?(?:music|songs?|playlists?))\b", re.I)
VERB = re.compile(r"^(?:can|could|would|will|please|what|which|who|why|how|when|where|is|are|do|does|did|open|close|play|put|pause|stop|start|skip|add|remove|show|find|search|look|turn|make|go|i|it|there|nothing|something|that|this)\b", re.I)
ANSWERS = re.compile(r"^(?:yes|yeah|yep|yup|no|nope)[, ]*(?:it is|it was|it isn'?t|i am|i did|i have|they are|that'?s right)?[.!,]+\s+(?=(?:can|could|will|would) you\b|(?:please |just )?(?:open|play|show|find|search|close|put|start|make|add|remove)\b)", re.I)
ON_WEB = re.compile(r"\b(?:on|in|inside|from|at|to|with)(?: of)?(?: my| the| a)? (?:git ?hub|web ?browser|browser|zen|internet|web|web ?site)\b|\b(?:git ?hub|web ?site|web ?page)\b", re.I)
OPENS = re.compile(r"\b(?:open|show|see|go (?:in)?to|bring up|pull up|visit)\b", re.I)
WEB_ONE = re.compile(r"\b(?:web|browser|web ?browser|online|internet) (?:version|one|page)\b|\b(?:the|its) web ?(?:site|page)\b", re.I)  # "open the web version", just after the project itself
TERMINAL = re.compile(r"(?:(?:please|ok|okay|hey|corvus|now)[, ]+)*(?:(?:can|could|will|would) you )?(?:please )?(?:open|show|start|launch|bring up|pull up|run)(?: me)?(?: up)? (?:the |my |our |your |a |an )?(?:own |built[- ]?in |in[- ]?house |new )?(?:power ?shell|terminal|command line)(?: (?:window|replica|version))?(?: (?:in|inside|in side|within)(?: of)? (?:corvus|corvigilium|yourself|the app|here|you))?(?: (?:for me|please|now))*", re.I)
MORE = re.compile(r"\b(?:issues?|pull requests?|commits?|branch|branches|folder|file|code|in vs|and (?:then )?(?!open|show|see)\w+ (?:it|the|my))\b", re.I)


_DOING = r"(?:what(?:ever)?|everything|anything) (?:you(?:'re| are|r)?|your) (?:doing|saying)"
_STOP = rf"(?:stop(?: (?:it|that|this|there|here|now|right (?:now|there)|talking|speaking|answering|please|corvus|for (?:a )?(?:now|moment|second|sec)|{_DOING}|doing (?:that|this|it)))*|that'?s enough)"
STOPS = re.compile(rf"(?:(?:sorry|no|okay|ok|hey|wait|oh|well|so|and|but|please|just|now|corvus|actually|alright|can you|could you|would you|you can|i said)[, .!]+)*"
                   rf"{_STOP}(?:[, .!]+(?:{_STOP}|please|thanks|thank you|corvus|now|sorry|okay|ok))*", re.I)


def stops(text: str, busy: bool = False) -> bool:
    """"Sorry, stop that", "just stop what you're doing": the whole sentence only asks to stop. "Stop the music" is an order about something else.

    While an answer is being made, one part of the sentence is enough: "that's not what I meant, stop"."""
    if busy:
        return any(stops(p) for p in (text, *re.split(r"[,.!?;]", text)) if p.strip())
    clean = " ".join(re.sub(r"\b(?:um+|uh+|er+m?)\b[, ]*", "", text.replace("’", "'"), flags=re.I).split()).strip(" .!?,")
    return bool(STOPS.fullmatch(clean))


AGREES = re.compile(r"(?:(?:yes|yeah|yep|ok|okay|sure|great|good|perfect|thanks|thank you|corvus|please|so|and|just|then|can you|could you|you can)[, .!]+)*"
                    r"(?:do (?:that|it|this)|go ahead(?: and do (?:that|it))?|(?:put|add|write|stick|get) (?:that|it|this)(?: (?:in|down|there|on|to|into|in there|(?:in|on|to|into) (?:my |the )?calendar))?)(?:[, .!]+(?:please|thanks|thank you|corvus|then|now|for me))*", re.I)


def agrees(text: str) -> bool:
    """"Do that", "yeah, put that in": it only points back at what was just said."""
    return bool(AGREES.fullmatch(" ".join(re.sub(r"\b(?:um+|uh+|er+m?)\b[, ]*", "", text, flags=re.I).split()).strip(" .!?,")))


LETTERS = re.compile(r"(?:[,.]? *(?:(?:and |so )?(?:that'?s |it'?s |it is |which is |is )?(?:spelled|spelt|spells|written)(?: out)?(?: like| as)?(?: this| that)?)[,: ]*)?(?<![\w'])(?P<x>(?:[^\W\d_](?:\. ?|, ?|-| )){2,}[^\W\d_])(?![\w'])\.?", re.I)


def spelled(text: str) -> str:
    """"Yohanna Lindvik, spelled J O H A N N E" is Johanne Lindvik. The letters decide how the words nearest before them are written."""
    m = LETTERS.search(text)
    if not m:
        return text
    word, said = "".join(re.findall(r"[^\W\d_]", m["x"])), bool(re.search(r"\b(?:spelled|spelt|spells|written)\b", m[0], re.I))
    if len(word) < (3 if said else 5):
        return text
    front, words = text[:m.start()].rstrip(" ,."), []
    words = list(re.finditer(r"[^\W\d_]+", front))[-6:]
    like = lambda a, b: difflib.SequenceMatcher(None, a.casefold(), b.casefold()).ratio()
    near = [(like("".join(w[0] for w in words[a:b]), word), words[a:b]) for b in range(1, len(words) + 1) for a in range(max(0, b - 3), b)]
    best, over = max(near, key=lambda n: n[0], default=(0, []))
    if best < 0.6 and not said and not re.search(r"\b(?:called|named)$", front, re.I):
        return text  # "a U S B C cable"
    if best < 0.6:  # nothing it could be another way to write, so the letters are the word
        return f"{text[:m.start()].rstrip(' ,') if said else text[:m.start()].rstrip()} {word.capitalize()}{text[m.end():]}".strip()
    parts, rest = [], word
    for n, w in enumerate(over):  # the letters are shared out over as many words as were heard
        left = "".join(x[0] for x in over[n + 1:])
        cut = max(range(1, len(rest) - len(over) + n + 2), key=lambda c: like(rest[:c], w[0]) * c + like(rest[c:], left) * (len(rest) - c) + (rest[c].casefold() == left[0].casefold())) if left else len(rest)
        parts.append(rest[:cut].capitalize())
        rest = rest[cut:]
    return front[:over[0].start()] + " ".join(parts) + front[over[-1].end():] + text[m.end():]


def heard(text: str, waiting: bool = False) -> str:
    """The sentence as it was meant, where the speech program writes one thing in one way each time."""
    text = spelled(re.sub(r"\bC\.? V\b\.?", "CV", text))
    text = re.sub(r"\b((?:use|ask|with|try|to) )cloud(?= (?:for (?:this|that|it)|to (?:do|open|answer)|instead|please)\b|\W*$)", r"\1Claude", text, flags=re.I)
    return text if waiting else ANSWERS.sub("", text)


TAKES_OUT = re.compile(r"\b(?:remove|take (?:away|out|off)|delete|get rid of|cut|drop)\b", re.I)
WHAT_OUT = re.compile(r"\b(?:remove|take (?:away|out|off)|delete|get rid of|cut|drop|don'?t have|don'?t do|not doing|no longer (?:do|have)|stopped(?: with| doing)?|(?:why )?does it say|every) (?P<x>(?:(?!\b(?:from|because|since|so|and|remove|take|delete|in|on|then)\b)[\w' ])+)", re.I)
PARTS = re.compile(r",? (?:and )?then |,? and |, | \+ | & ", re.I)


def without(title: str, words: set[str]) -> str:
    """The title when the parts that these words are about are gone: "Easy walk, then swim" without walk is "Swim"."""
    left = [p.strip() for p in PARTS.split(title) if p.strip() and not calendar.telling(p) & words]
    return (left[0][:1].upper() + left[0][1:] + "".join(f", then {p}" for p in left[1:])) if left else ""


class Plainly:
    """Mixed into core/route.py's Corvus."""

    def _at_once(self, text):
        """The answer when the sentence is one of these, otherwise None."""
        if (self.waiting or {}).keys() - {"out", "until"}:
            return None  # another question is open, and this is its answer
        self.picked, self.asked = False, text  # these are the owner's own words, not a model's
        clean = " ".join(re.sub(r"\b(?:um+|uh+|er+m?)\b[, ]*", "", text, flags=re.I).split()).strip(" .!?")
        return self._own_window(clean) or self._terminal(clean) or self._to_liner(clean) or self._on_the_web(clean) or self._out_of_calendar(clean)

    def _own_window(self, clean):
        from .route import Reply
        last = re.split(r"[.!?]\s+", clean)[-1] if NOT_NOW.search(clean) else clean  # "What is he talking about? Make yourself full screen"
        for words, what, said in ((FULL, "full", "I fill the screen now"), (NORMAL, "normal", "I am back to my normal size")):
            if words.search(last) and not NOT_NOW.search(last):
                return Reply(said, show={"window": what}, made=True)
        return None

    def _terminal(self, clean):
        """The PowerShell in the code window. "Windows PowerShell" is still the program. It is only opened: Corvus never writes in it."""
        from .route import Reply
        return Reply("PowerShell is open", show={"page": "terminal"}, made=True) if TERMINAL.fullmatch(clean) else None

    def _to_liner(self, clean):
        """"Goodbye by Someone inside of Liner": a song and a place, with the word "play" lost on the way."""
        m = OPEN_PLAY.fullmatch(clean)
        latest, at = self.__dict__.get("last_app", ("", 0))
        if not m and latest == "liner" and 0 <= self.clock() - at < 180:  # "open Liner", and then "play that song"
            m = JUST_PLAY.fullmatch(clean)
        if m and "liner" in self._apps() and not NOT_A_SONG.search(m["x"]):
            return self._play_there(m["x"])
        m = IN_LINER.match(clean)
        if not m or VERB.match(m["x"]) or "liner" not in self._apps():
            return None
        return self._play_there(m["x"])

    def _apps(self):
        return {a["id"] for a in self.cards["apps"]}

    def _play_there(self, words):
        song, _, artist = re.sub(rf" {_LINER}$", "", words, flags=re.I).partition(" by ")
        return self._app_command("liner", "play_playlist", {"name": song.strip(), **({"artist": artist.strip()} if artist else {})})

    def _on_the_web(self, clean):
        """A project of the owner's own, on GitHub or as the website it is. The address is in the project list, so nobody has to guess it."""
        place, at = self.__dict__.get("last_web", ("", 0))
        if place and 0 <= self.clock() - at < 180 and OPENS.search(clean) and WEB_ONE.search(clean) and not self._named(clean):
            return self._web_page(place, clean)
        if not OPENS.search(clean) or not ON_WEB.search(clean) or MORE.search(clean) or re.match(r"(?:how|why|when|did|don'?t|do not|never)\b", clean, re.I) or len(clean) > 160:
            return None
        found = [p for p in self._named(clean) if p.get("github")]
        named = [p for p in found if not re.search(rf"\b(?:in|inside|with|into)(?: my| the)? {re.escape(p['name'])}\b", clean, re.I)]  # "in Zen" is where, not what
        if len(named) != 1:
            return None
        self.last_web = (named[0]["github"], self.clock())
        return self._web_page(named[0]["github"], clean)

    def _web_page(self, place, clean):
        site = place.split("/")[-1].casefold()
        page = site if site.endswith(".github.io") and not re.search(r"\bgit ?hub\b", clean, re.I) else f"github.com/{place}"
        return self._app_command("zen", "open_site", {"site": page})

    def _out_of_calendar(self, clean):
        """"I don't have a morning walk, remove that part": shows what would change in the calendar, and does it after a yes.

        One plain entry by its own name is left to the usual command. This is for a part of an entry, and for private ones.
        """
        from .route import NO, YES, Reply
        plain, waiting = " ".join(re.findall(r"\w+", clean.casefold())), self.waiting or {}
        if "out" in waiting:
            self.waiting = None
            if plain in NO:
                return Reply("Okay, nothing is changed")
            if plain not in YES or self.clock() > waiting["until"]:
                return None
            for uid, _, new in waiting["out"]:
                calendar.change(self.db, uid, title=new) if new else calendar.remove(self.db, uid)
            self.private = True
            return Reply(f"Done. {len(waiting['out'])} changed in the calendar", made=True, show={"page": "calendar"})
        if not TAKES_OUT.search(clean) or not calendar.ABOUT_DAYS.search(clean) or re.match(r"(?:how|why|when|did|don'?t|do not|never)\b", clean, re.I) and len(clean) < 60:
            return None
        said = set().union(*(calendar.telling(m["x"]) for m in WHAT_OUT.finditer(clean)))
        today, found = date.today(), {}
        for e in calendar.between(self.db, today - timedelta(1), today + timedelta(400)):
            own = calendar.telling(e["title"])
            hits = {w for w in own if any(w == s or w[0] == s[0] and difflib.SequenceMatcher(None, w, s).ratio() > 0.65 for s in said)}  # "jug" is heard for "jog"
            if e.get("source") == "own" and hits:
                found.setdefault(e["uid"], (e["uid"], e["title"], without(e["title"], hits), calendar.is_private(e)))
        if not found or not any(private or new for _, _, new, private in found.values()):
            return None
        self.private = self.private or any(p for *_, p in found.values())
        rows = [(uid, old, new) for uid, old, new, _ in found.values()]
        shown = list(dict.fromkeys(f"- {old}: {f'becomes {new}' if new else 'goes away'}" for _, old, new in rows))
        self.waiting = {"out": rows, "until": self.clock() + 300}
        return Reply("In the calendar, every time it comes up:\n" + "\n".join(shown[:12]) + ("\n…" if len(shown) > 12 else "") + "\nShall I do that?", choices=["Yes, do it", "No"], whole=True, made=True)
