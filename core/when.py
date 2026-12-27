"""Finds a day and a time in a sentence, such as "Math test Thursday at ten". No AI."""
import difflib
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

DAYS = {n: i for i, names in enumerate((("monday",), ("tuesday",), ("wednesday",), ("thursday",),
                                        ("friday",), ("saturday",), ("sunday",))) for n in names}
MONTHS = {n: i for i, names in enumerate((("january", "jan"), ("february", "feb"), ("march", "mar"),
                                          ("april", "apr"), ("may",), ("june", "jun"), ("july", "jul"),
                                          ("august", "aug"), ("september", "sep"), ("october", "oct"),
                                          ("november", "nov"), ("december", "dec")), 1) for n in names}
NUMBERS = {n: i for i, names in enumerate((("one",), ("two",), ("three",), ("four",), ("five",), ("six",),
                                           ("seven",), ("eight",), ("nine",), ("ten",), ("eleven",),
                                           ("twelve",)), 1) for n in names}
MINUTES = {"fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45, "forty five": 45, "fifty": 50}


def _any(words):
    return "|".join(sorted(words, key=len, reverse=True))


HOUR = rf"(?:\d{{1,2}}|{_any(NUMBERS)})"
CLOCK = (rf"(?:(?P<half>half past|quarter past|quarter to) (?P<h1>{HOUR})"
         rf"|(?P<h2>{HOUR})(?:[:.](?P<m2>[0-5]\d)| (?P<w2>{_any(MINUTES)}))?)(?: o'?clock)? ?(?P<half_day>a\.?m\b\.?|p\.?m\b\.?)?")
AT = re.compile(rf"\bat {CLOCK}(?!\w)", re.I)
FROM = re.compile(rf"\bfrom {CLOCK} (?:to|until|till) {re.sub(r'P<(\w+)>', r'P<e_\1>', CLOCK)}(?!\w)", re.I)
BARE = re.compile(r"\b(?P<h2>[01]?\d|2[0-3])(?=:[0-5]\d| ?[ap]\.?m\b)(?::(?P<m2>[0-5]\d))?(?: ?(?P<half_day>a\.?m\b\.?|p\.?m\b\.?))?(?!\w)", re.I)
FOR = re.compile(rf"\bfor (?:(?P<half>half an hour)|(?P<n>an|{HOUR}) (?P<unit>hours?|minutes?))\b", re.I)
PART = re.compile(r"\b(?P<late>(?:in the |on the )?(?:afternoon|evening)|tonight)\b|\b(?:in the )?morning\b", re.I)
DAY = re.compile(
    rf"\b(?:(?P<after>(?:the )?day after tomorrow)|(?P<tomorrow>tomorrow)|(?P<today>today|tonight)"
    rf"|(?:on )?(?:(?:{_any(DAYS)}),? )?(?:the )?(?P<d1>\d{{1,2}})(?:st|nd|rd|th|\.)? (?:of )?(?P<mo1>{_any(MONTHS)})(?: (?P<y1>\d{{4}}))?"  # "Monday 4 January" is that date
    rf"|(?:on )?(?:(?:{_any(DAYS)}),? )?(?P<mo2>{_any(MONTHS)}) (?:the )?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?(?!:)(?: (?P<y2>\d{{4}}))?"
    rf"|(?:(?:on )?(?:{_any(DAYS)}),? (?:the )?(?=\d+[snrt])|on (?:the )?|the (?=\d+[snrt]))(?P<d3>\d{{1,2}})(?:st|nd|rd|th|\.)"
    rf"|(?P<every>every |each )?(?P<next>next )?(?:on |this )?(?P<weekday>{_any(DAYS)})s?"
    rf"|(?P<daily>every day)"
    rf"|in (?P<days>\d{{1,2}}|{_any(NUMBERS)}) (?P<step>days?|weeks?))(?!\w)", re.I)


MEANT = ("calendar", "tomorrow", "today", *(d for d in DAYS if d.endswith("day",)))


def spelled(text: str) -> str:
    """Days and "calendar" as they were meant: "add it to my calander tommorow". Every other word is left alone."""
    def fix(m):
        word = m[0].lower()
        if word in ("tmr", "tmrw", "tmrow"):
            return "tomorrow"
        if len(word) < 5 or word.removesuffix("s") in MEANT:
            return m[0]
        swapped = [w for w in MEANT if w[0] == word[0] and sorted(w) == sorted(word)]  # "firday"
        close = swapped or [w for w in difflib.get_close_matches(word, MEANT, 1, 0.85) if w[0] == word[0]]
        return close[0] if close else m[0]
    return re.sub(r"[^\W\d_]+", fix, text)


@dataclass
class Found:
    """A day found in a sentence, and perhaps a time, an end and a repeat rule."""
    day: date
    at: time | None = None
    until: datetime | None = None
    repeats: str | None = None
    rest: str = ""              # the sentence without the day and the time

    @property
    def starts(self) -> str:
        return datetime.combine(self.day, self.at).isoformat(timespec="minutes") if self.at else self.day.isoformat()

    @property
    def ends(self) -> str | None:
        return self.until.isoformat(timespec="minutes") if self.until else None


TENS = {"fifteen": 15, "twenty": 20, "twenty-five": 25, "twenty five": 25, "thirty": 30, "forty": 40, "forty-five": 45, "forty five": 45, "fifty": 50, "sixty": 60, "ninety": 90}
IN = re.compile(rf"\bin (?:(?P<half>half an hour)|(?P<n>an|a|\d{{1,3}}|{_any(TENS)}|{HOUR}) (?P<unit>hours?|minutes?))(?P<more> and a half)?\b(?! before| after)", re.I)


def _soon(text: str, now: datetime) -> Found | None:
    """"in 20 minutes" is a day and a time by itself."""
    m = IN.search(text)
    if not m or AT.search(text) or DAY.search(text):
        return None
    n = 1 if m["n"] and m["n"].lower() in ("an", "a") else int(m["n"]) if m["n"] and m["n"].isdigit() else {**NUMBERS, **TENS}.get((m["n"] or "").lower(), 0)
    minutes = 30 if m["half"] else (n + (.5 if m["more"] else 0)) * (1 if m["unit"].lower().startswith("min") else 60)
    if not minutes:
        return None
    then = (now + timedelta(minutes=minutes)).replace(second=0, microsecond=0)
    return Found(then.date(), then.time(), None, None, _cut(text, m).strip(" ,."))


def find(text: str, now: datetime) -> Found | None:
    """None when no day and no time is named, or when it can't be a real day or time."""
    rest, late, repeats, until = " ".join(text.split()), False, None, None
    if soon := _soon(rest, now):
        return soon
    m = FROM.search(rest)
    end = None
    if m:
        g = m.groupdict()
        at, end = _clock(g), _clock({k[2:]: v for k, v in g.items() if k.startswith("e_")})
        if not at or not end:
            return None
        rest = _cut(rest, m)
    else:
        m = AT.search(rest) or BARE.search(rest)
        at = _clock(m.groupdict()) if m else None
        if m and not at:
            return None
        rest = _cut(rest, m) if m else rest
    clock = m.groupdict() if m else {}
    length = FOR.search(rest) if at else None
    if length:
        rest = _cut(rest, length)
    d = DAY.search(rest)
    if not d and not at:
        return None
    try:
        day, repeats = _day(d.groupdict(), now, at) if d else (None, None)
    except ValueError:
        return None
    part = PART.search(text)
    late = bool(part and part["late"])
    if d:
        rest = _cut(rest, d)
    part = PART.search(rest)
    if part and at:
        rest = _cut(rest, part)
    if at:
        named = clock.get("half_day") or clock.get("m2") and len(clock.get("h2") or "") == 2 and (clock["h2"][0] == "0")
        morning = re.search(r"\b(morning|morgenen)\b", text, re.I)
        # "At three" means the afternoon, and "at ten" the morning, unless something else was said.
        if not named and not morning and (at.hour < 7 and at.hour > 0 or late and at.hour < 12):
            at = at.replace(hour=at.hour + 12)
        if day is None:
            day = now.date() if at > now.time() else now.date() + timedelta(1)
        start = datetime.combine(day, at)
        if end:
            until = datetime.combine(day, end)
            if until <= start and end.hour < 12:
                until += timedelta(hours=12)
            if until <= start:
                return None
        elif length:
            until = start + _length(length)
    return Found(day, at, until, repeats, rest.strip(" ,.-"))


def _cut(text, m):
    return " ".join((text[:m.start()] + " " + text[m.end():]).split())


def _number(word):
    return int(word) if word.isdigit() else NUMBERS.get(word.lower(), 1)


def _clock(g):
    word = g.get("h1") or g.get("h2")
    hour, minute = _number(word), 0
    before = (g.get("half") or "").lower()
    if before in ("half past", "quarter past"):
        minute = 30 if before.startswith("half") else 15
    elif before:  # "quarter to ten"
        minute = 45
        hour = hour - 1 if hour > 1 else 12
    elif g.get("m2"):
        minute = int(g["m2"])
    elif g.get("w2"):
        minute = MINUTES[g["w2"].lower()]
    half = (g.get("half_day") or "").lower().replace(".", "")
    if half and hour > 12 or hour > 23:
        return None
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    return time(hour, minute)


def _length(m):
    if m["half"]:
        return timedelta(minutes=30)
    n = _number(m["n"])
    return timedelta(minutes=n) if m["unit"].lower().startswith("min") else timedelta(hours=n)


def _day(g, now, at):
    today = now.date()
    if g["after"]:
        return today + timedelta(2), None
    if g["tomorrow"]:
        return today + timedelta(1), None
    if g["today"]:
        return today, None
    if g["daily"]:
        return today, "FREQ=DAILY"
    if g["weekday"]:
        wanted = DAYS[g["weekday"].lower()]
        ahead = (wanted - today.weekday()) % 7 or 7
        if g["next"]:  # "next Thursday" is the one in next week
            ahead = 7 - today.weekday() + wanted
        return today + timedelta(ahead), "FREQ=WEEKLY" if g["every"] else None
    if g["days"]:
        return today + timedelta(_number(g["days"]) * (7 if g["step"].lower().startswith("week") else 1)), None
    number, month, year = (g["d1"] or g["d2"] or g["d3"]), (g["mo1"] or g["mo2"]), (g["y1"] or g["y2"])
    if month:
        day = date(int(year or today.year), MONTHS[month.lower()], int(number))
        return (day if year or day >= today else day.replace(year=today.year + 1)), None
    day = today.replace(day=int(number))
    if day < today:
        day = (today.replace(day=1) + timedelta(32)).replace(day=int(number))
    return day, None


def spoken(starts: str, today: date) -> str:
    """The day, date and time as Corvus says them back."""
    day = date.fromisoformat(starts[:10])
    name = {0: "today, ", 1: "tomorrow, "}.get((day - today).days, "")
    return (f"{name}{day:%A} {day.day} {day:%B}" + (f" {day.year}" if day.year != today.year else "")
            + (f" at {starts[11:16]}" if len(starts) > 10 else ""))
