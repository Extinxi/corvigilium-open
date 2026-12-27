"""Small questions that need no model: sums, units, the time elsewhere and days until something. None means it isn't one."""
import ast
import math as m
import operator
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo, available_timezones

WORDS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
WORDS |= {w: n * 10 for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
SIGNS = ((r"\b(?:multiplied by|times|gange(?:r)?|ganget med)\b|(?<=\d)\s*[x×]\s*(?=\d)", "*"), (r"\b(?:divided by|over|delt på)\b|÷", "/"), (r"\b(?:plus|pluss)\b", "+"), (r"\bminus\b", "-"),
         (r"\b(?:to the power of|opphøyd i)\b|\^", "**"), (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"),
         (r"(?:\bpercent|\bper cent|\bprosent|%)\s*(?:of|av)\b", "/100*"), (r"\bhalf of\b", "0.5*"))
DO = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.USub: operator.neg}


def _numbers(text: str) -> str:
    """"twenty five" and "two hundred" as digits. Everything else stays."""
    out, now, some = [], 0, False
    for w in text.replace("-", " - ").split() if re.search(r"\d\s*-|-\s*\d", text) else re.sub(r"(?<=[a-z])-(?=[a-z])", " ", text).split():
        if w in WORDS and not (some and now % 10 and WORDS[w] < 10):
            now, some = now + WORDS[w], True
        elif w in ("hundred", "thousand", "million") and (some or out and re.fullmatch(r"[\d.]+", out[-1])):
            now = (now if some else float(out.pop())) * {"hundred": 100, "thousand": 1000, "million": 10 ** 6}[w]
            some = True
        else:
            if some:
                out.append(f"{now:g}" if now < 1e6 else str(int(now)))
            now, some = 0, False
            out.append(w)
    return " ".join(out + ([str(int(now)) if now == int(now) else str(now)] if some else []))


def shown(n: float) -> str:
    """A number as written in an answer: spaces between thousands and few decimals."""
    return f"{round(n):,}".replace(",", " ") if abs(n - round(n)) < 1e-9 else f"{n:,.4f}".rstrip("0").rstrip(".").replace(",", " ") if abs(n) >= 0.001 else f"{n:.3g}"


def math(text: str) -> str | None:
    """The answer to a sum or a square root as text, or None when the text isn't one."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.lower().strip(" ?=."))
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    root = re.fullmatch(r"(?:the )?(?:square root of|kvadratroten av) (.+)", text)
    text = _numbers(root[1] if root else text)
    for words, sign in SIGNS:
        text = re.sub(words, f" {sign} ", text)
    text = " ".join(text.split())
    if len(text) > 80 or not re.fullmatch(r"[\d.\s+\-*/()]+", text) or not root and not re.search(r"\d\s*[+\-*/]", text) or re.fullmatch(r"\d{4}-\d\d-\d\d|\d+\s*-\s*\d+\s*-\s*\d+", text):
        return None

    def work(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.UnaryOp) and type(node.op) in DO:
            return DO[type(node.op)](work(node.operand))
        if isinstance(node, ast.BinOp):
            a, b = work(node.left), work(node.right)
            if isinstance(node.op, ast.Pow):
                if abs(b) > 100 or abs(a) > 1e6:
                    raise ValueError
                return a ** b
            return DO[type(node.op)](a, b)
        raise ValueError
    try:
        n = work(ast.parse(text, mode="eval").body)
        return shown(m.sqrt(n) if root else n)
    except ZeroDivisionError:
        return "Nothing can be divided by zero"
    except (ValueError, SyntaxError, KeyError, OverflowError, TypeError):
        return None


# Each kind has one measure, and how much of it the others are.
UNITS = [{"mm": .001, "millimeter": .001, "cm": .01, "centimeter": .01, "m": 1, "meter": 1, "metre": 1, "km": 1000, "kilometer": 1000, "kilometre": 1000, "mile": 1609.344, "mil": 10000, "yard": .9144, "foot": .3048, "feet": .3048, "ft": .3048, "inch": .0254, "inche": .0254},
         {"g": 1, "gram": 1, "kg": 1000, "kilo": 1000, "kilogram": 1000, "tonne": 1e6, "ton": 1e6, "pound": 453.59237, "lb": 453.59237, "ounce": 28.349523, "oz": 28.349523},
         {"ml": .001, "milliliter": .001, "cl": .01, "dl": .1, "deciliter": .1, "l": 1, "liter": 1, "litre": 1, "gallon": 3.785412, "cup": .2365882, "tablespoon": .015, "teaspoon": .005},
         {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "year": 31557600},
         {"byte": 1, "kb": 1e3, "mb": 1e6, "megabyte": 1e6, "gb": 1e9, "gigabyte": 1e9, "tb": 1e12, "terabyte": 1e12},
         {"km/h": 1, "kmh": 1, "kilometers per hour": 1, "mph": 1.609344, "miles per hour": 1.609344, "m/s": 3.6, "meters per second": 3.6, "knot": 1.852}]
HEAT = {"celsius": "c", "c": "c", "fahrenheit": "f", "f": "f", "kelvin": "k", "k": "k"}


def _unit(word: str) -> str:
    word = re.sub(r"^(?:degrees? |grader )", "", word.strip())
    return word if any(word in u for u in UNITS) or word in HEAT else word.removesuffix("s")


def convert(amount: str, to: str) -> str | None:
    """The amount in the unit `to`, or None when the units are unknown or don't go together."""
    amount = _numbers(re.sub(r"(?<=\d),(?=\d)", ".", re.sub(r"^(?:an?|en|et) ", "1 ", amount.lower().strip(" ?."))))
    got = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(.+)", amount)
    if not got:
        return None
    n, a, b = float(got[1]), _unit(got[2]), _unit(to.lower().strip(" ?."))
    if a in HEAT and b in HEAT:
        c = {"c": n, "f": (n - 32) / 1.8, "k": n - 273.15}[HEAT[a]]
        return f"{round({'c': c, 'f': c * 1.8 + 32, 'k': c + 273.15}[HEAT[b]], 1):g} {to.strip(' ?.')}"
    for u in UNITS:
        if a in u and b in u:
            out = n * u[a] / u[b]
            return f"{shown(round(out, 2) if abs(out) >= 1 else out)} {to.strip(' ?.')}"
    return None


PLACES = {"norway": "Oslo", "japan": "Tokyo", "england": "London", "the uk": "London", "uk": "London", "california": "Los_Angeles", "la": "Los_Angeles", "san francisco": "Los_Angeles", "las vegas": "Los_Angeles", "seattle": "Los_Angeles",
          "florida": "New_York", "miami": "New_York", "washington": "New_York", "boston": "New_York", "nyc": "New_York", "texas": "Chicago", "china": "Shanghai", "beijing": "Shanghai", "korea": "Seoul", "south korea": "Seoul",
          "india": "Kolkata", "delhi": "Kolkata", "mumbai": "Kolkata", "thailand": "Bangkok", "germany": "Berlin", "france": "Paris", "spain": "Madrid", "italy": "Rome", "sweden": "Stockholm", "denmark": "Copenhagen", "finland": "Helsinki",
          "russia": "Moscow", "turkey": "Istanbul", "ukraine": "Kyiv", "poland": "Warsaw", "brazil": "Sao_Paulo", "philippines": "Manila", "the philippines": "Manila", "indonesia": "Jakarta", "pakistan": "Karachi", "egypt": "Cairo"}


def time_in(place: str) -> str | None:
    """A sentence with the time now in a city, or None when no time zone matches the place."""
    place = place.lower().strip(" ?.")
    city = PLACES.get(place, place.replace(" ", "_")).lower()
    zone = next((z for z in sorted(available_timezones()) if "/" in z and z.rsplit("/", 1)[-1].lower() == city and not z.startswith("Etc")), None)
    if not zone:
        return None
    now = datetime.now(ZoneInfo(zone))
    return f"It is {now:%H:%M} in {place.title()}" + ("" if now.date() == date.today() else f", and it is {now:%A} there")


DAYS = {"christmas": (12, 24), "christmas eve": (12, 24), "christmas day": (12, 25), "jul": (12, 24), "julaften": (12, 24), "new year": (1, 1), "new years": (1, 1), "new year's": (1, 1), "new years eve": (12, 31), "new year's eve": (12, 31), "nyttår": (1, 1),
        "halloween": (10, 31), "valentines day": (2, 14), "valentine's day": (2, 14), "17 may": (5, 17), "17 mai": (5, 17), "17. mai": (5, 17), "the national day": (5, 17), "april fools": (4, 1)}


def days_until(day: str, now: datetime) -> str | None:
    """A sentence with how many days are left to a day or date, or None when the text isn't just that."""
    from core import when
    name = re.sub(r"^(?:the )?next ", "", day.lower().strip(" ?."))
    if name in DAYS:
        d = date(now.year, *DAYS[name])
        d = d if d >= now.date() else d.replace(year=now.year + 1)
    else:
        found = when.find(day, now)
        if not found or not found.day or found.rest.strip(" ,.-"):
            return None
        d = found.day
    left = (d - now.date()).days
    return "That is today" if not left else f"{left} day{'s' * (left != 1)}. It is on {d:%A} {d.day} {d:%B %Y}"
