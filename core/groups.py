"""Which group of agents belongs to which kind of work, and when a group is used at all.

One agent does easy things and things where each step needs the one before. A group is only used when the work falls into parts that
don't need each other. That is what others measured (arXiv 2512.08296: about 80% better on parts that can be done apart, 39 to 70% worse
on step-by-step work) and what we saw here: eight short offers took two helpers twice as long, eight long ones were too much for one.
A small model forgets this now and then, so code decides it from what is asked and how much there is to read.
"""
import re

GROUPS = (  # a group's agents never do the same thing twice: one makes, another one checks
    {"id": "builders", "name": "Builders", "means": "Make and change things in a project. What one has built, another one checks", "members": ("builder", "checker", "guard")},
    {"id": "finders", "name": "Finders", "means": "Look things up and weigh them, on the web and in numbers", "members": ("researcher", "analyst")},
    {"id": "keepers", "name": "Keepers", "means": "Keep the notes and folders in order", "members": ("librarian", "helper")},
)
TALK = 40_000  # letters that fit in one talk with room to think
FEW = 3        # fewer files than this are read by one
PLAIN = (".txt", ".md", ".csv", ".json", ".log", ".py", ".js", ".html", ".lua", ".luau")  # where the size says how much there is to read
WIDE = re.compile(r"\b(?:each|every|all|both|compare|across|go (?:through|over)|overview|summar(?:y|i[sz]e)|one by one|(?:two|three|four|five|six|seven|eight|nine|ten|\d+) (?:\w+ ){0,2}(?:files|offers|reports|notes|documents|texts|letters|chapters))\b"
                  r"|\bwhich\b.{0,60}\b(?:cheapest|shortest|longest|best|worst|lowest|highest|most|least|fastest|slowest)\b", re.I)
STEPS = re.compile(r"\b(?:then|after (?:that|which)|afterwards|when (?:that|it)(?:'s| is) done|once (?:that|it)|based on)\b", re.I)
_APART = re.compile(r"\s*(?:[.;]\s+|,?\s+(?:and|while)\s+)(?:(?:at the same time|meanwhile|also|in parallel|side by side)\s*,?\s+)?", re.I)
_DOES = re.compile(r"\b(?:(?:fix|refactor)(?:es|s)?|(?:repair|debug|build|rebuild|improve|correct|rewrite|optimi[sz]e|change|make|create|add|remove|update|write|adjust|rename|replace|clean|sort|check|review|test|inspect)s?|tid(?:y|ies)"
                   r"|(?:needs?|should (?:have|get)|could use|wants?) (?:an?|some|more|the|to|its|better|new)|has to)\b", re.I)
# Not work in the code of a project: these go to the tools for them.
_ELSEWHERE = re.compile(r"\b(?:calendar|calender|remind(?:er)?s?|notes?|inbox|folders?|files?|desktop|downloads|pictures?|photos?|screenshots?|open|play|pause|meeting|deadline|status|playlist|tasks?|to-?dos?|lists? of|ideas?|goals?|milestones?|steps?|today|tomorrow|tonight|(?:mon|tues|wednes|thurs|fri|satur|sun)day|email|mail|message|money|account)\b", re.I)
_LOOKS = re.compile(r"^\W*(?:(?:please|also|one|let|have|the|checker|agents?)\W+)*(?:checks?|reviews?|tests?|inspects?)\b", re.I)


def in_code(text: str) -> bool:
    """Whether something is to be done with a project itself. Only asked when a project is named, and a card asks for a yes anyway."""
    return bool(_DOES.search(text)) and not _ELSEWHERE.search(text)


def of(agent: str) -> str:
    return next((g["id"] for g in GROUPS if agent in g["members"]), "")


def for_helpers(text: str, files: list[tuple[str, int]]) -> list[str]:
    """The files that several helpers should read, one each, or nothing when one agent does it better. `files`: [(name, size)]."""
    long = [(n, size) for n, size in files if n.lower().endswith(PLAIN)]
    said = f" {' '.join(re.findall(r'[^\W_]+', text.casefold()))} "
    named = [(n, size) for n, size in long if f" {' '.join(re.findall(r'[^\W_]+', re.split(r'[/.]', n.casefold())[-2]))} " in said]
    long = named or long  # "compare A and B" is about those two, also when the folder is full
    return [n for n, _ in long] if WIDE.search(text) and len(long) >= FEW and sum(size for _, size in long) >= TALK else []


def divide(text: str, named) -> list[tuple[str, str, str]]:
    """[(agent, project, its part)] when an order has parts in different projects, or nothing. `named` gives the projects in a text."""
    if STEPS.search(text):
        return []  # one part needs the other
    parts, begun = [], ""
    for piece in filter(None, _APART.split(text)):
        ids = [p["id"] for p in named(piece)]
        if len(ids) > 1:
            return []
        if ids and (not parts or parts[-1][0] != ids[0]):
            words = f"{begun} and {piece}" if begun else piece
            if not _DOES.search(words) or any(ids[0] == at for at, _ in parts):
                return []
            parts, begun = [*parts, (ids[0], words)], ""
        elif parts:
            parts[-1] = (parts[-1][0], f"{parts[-1][1]} and {piece}")
        else:
            begun = f"{begun} and {piece}" if begun else piece
    return [("checker" if _LOOKS.search(w) else "builder", at, w.strip(" ,.")) for at, w in parts] if 2 <= len(parts) <= 3 else []
