"""Numbers from games, videos and other projects, from the files the owner exports: how many visits, views or followers, day by day.

Roblox and TikTok let the owner download them as CSV or Excel, and neither says which columns there are. So the program looks for them:
the column with dates, and every column with numbers. No model reads the numbers, and nothing is fetched from an account.
"""
import csv
import io
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from . import files, paths, registry

ADDS = re.compile(r"(?:please )?(?:add|save|put|read|import) (?:these|this|the|those|my)(?: \w+){0,2}? ?(?:numbers|figures|stats|statistics|analytics|export)(?: file)? (?:to|for|into|under|of) (?P<x>.+)", re.I)
ASKED = re.compile(r"(?:how are|show(?: me)?|what are|give me) (?:the |my |our )?(?:latest |newest )?(?:numbers|figures|stats|statistics|analytics)(?: (?:for|of|on|from) (?P<x>.+?))?(?: doing| going| now| today)?", re.I)
WAYS = ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y", "%b %d", "%B %d", "%d %b", "%d %B")
STALE = 14     # days. Older numbers aren't mentioned in the morning
MOST = 12      # different measures from one file


def _file() -> Path:
    return paths.data_dir() / "figures.json"


def load() -> dict:
    """{project: {measure: {day: number}}}"""
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _days(cells: list[str], today: date) -> list[date | None] | None:
    """The column as days, or None when it isn't one. 03/04/2026 is read the way that fits the whole column."""
    full = [c for c in cells if c]
    if not full:
        return None
    slashes = [re.match(r"(\d\d?)/(\d\d?)/(\d{4})", c) for c in full]
    if all(slashes):
        first = any(int(m[1]) > 12 for m in slashes)
        if not first and not any(int(m[2]) > 12 for m in slashes):  # both ways fit: days of an export follow each other
            both = [[date(int(m[3]), int(m[b]), int(m[a])) for m in slashes] for a, b in ((1, 2), (2, 1))]
            first = abs((max(both[0]) - min(both[0])).days) < abs((max(both[1]) - min(both[1])).days)
        try:
            read = [date(int(m[3]), int(m[2 if first else 1]), int(m[1 if first else 2])) for m in slashes]
        except ValueError:
            return None
        spare = iter(read)
        return [next(spare) if c else None for c in cells]
    out = []
    for c in cells:
        found = None
        if c:
            try:
                found = datetime.fromisoformat(c.replace("Z", "+00:00")).date()
            except ValueError:
                for way in WAYS:
                    try:
                        found = datetime.strptime(f"{c} 2024" if "%Y" not in way else c, f"{way} %Y" if "%Y" not in way else way).date()
                    except ValueError:
                        continue
                    if "%Y" not in way:  # a day without a year is the last one that has been
                        year = today.year if (found.month, found.day) <= (today.month, today.day) else today.year - 1
                        try:
                            found = found.replace(year=year)
                        except ValueError:
                            found = None
                    break
        out.append(found)
    return out if sum(d is not None for d in out) >= 0.8 * len(full) else None


def _number(cell: str) -> float | None:
    clean = re.sub(r"[\s\u00a0\u202f%$€]|R\$|kr", "", cell)
    if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", clean):
        clean = clean.replace(",", "")
    try:
        return float(clean.replace(",", ".")) if re.fullmatch(r"-?\d+(?:[.,]\d+)?", clean) else None
    except ValueError:
        return None


def tables(text: str) -> list[list[list[str]]]:
    """The tables in a CSV text, or in the text of an Excel file, one for each sheet."""
    out = []
    for part in re.split(r"(?m)^--- Sheet .* ---$", text):
        lines = [x for x in part.strip("\ufeff\n").splitlines() if x.strip()]
        if len(lines) < 2:
            continue
        if all(re.match(r"[A-Z]{1,3}\d+: ", x) for x in lines[:3]):  # an Excel sheet as core/files.py reads it: "A2: 2026-12-01 | B2: 14"
            rows = [{m[1]: m[2] for c in x.split(" | ") if (m := re.match(r"([A-Z]{1,3})\d+: (.*)", c))} for x in lines]
            names = sorted({c for r in rows for c in r}, key=lambda c: (len(c), c))
            out.append([[r.get(c, "") for c in names] for r in rows])
            continue
        mark = max(",;\t|", key=lambda c: min(sum(x.count(c) > 0 for x in lines), 50) * 100 + lines[0].count(c))
        out.append([[c.strip().strip("\ufeff") for c in row] for row in csv.reader(io.StringIO("\n".join(lines)), delimiter=mark)])
    return out


def read(text: str, today: date | None = None) -> dict[str, dict[str, float]]:
    """{measure: {day: number}} from an exported file. ValueError says in plain words what is missing."""
    today, got = today or date.today(), {}
    for rows in tables(text):
        wide = max(map(len, rows))
        start = next((n for n, r in enumerate(rows[:12]) if len([c for c in r if c]) >= 2 and all(_number(c) is None for c in r if c)), None)
        if start is None:
            continue
        head, body = [*rows[start], *[""] * (wide - len(rows[start]))], [[*r, *[""] * (wide - len(r))] for r in rows[start + 1:]]
        if not body:
            continue
        columns = [[r[n] for r in body] for n in range(wide)]
        when = next(((n, d) for n in range(wide) if not all(_number(c) is not None for c in columns[n] if c) and (d := _days(columns[n], today))), None)
        if not when:
            continue
        at, days = when
        numbers = [n for n in range(wide) if n != at and any(columns[n]) and all(_number(c) is not None for c in columns[n] if c and c not in "-–")]
        words = [n for n in range(wide) if n != at and n not in numbers and head[n] and 1 < len({c for c in columns[n] if c}) <= MOST]
        kind = words[0] if len(words) == 1 and len(set(d for d in days if d)) < len(body) else None  # "Date, Metric, Value"
        for n in numbers:
            for r, d in zip(body, days):
                v = _number(r[n])
                if d is None or v is None or d > today:
                    continue
                name = " ".join((f"{r[kind]}" if head[n].casefold() in ("value", "values", "count", "") else f"{head[n]} {r[kind]}") .split()) if kind is not None else head[n]
                if name in got or len(got) < MOST:
                    got.setdefault(name or "Number", {})[d.isoformat()] = v
    if not got:
        raise ValueError("I found no column with dates beside columns with numbers in it")
    return got


def add(project: str, text: str, today: date | None = None) -> dict:
    """Puts the numbers from a file with those from before. A day that is there already gets the new number."""
    new, every = read(text, today), load()
    mine = every.setdefault(project, {})
    for name, days in new.items():
        old = next((k for k in mine if k.casefold() == name.casefold()), name)
        mine[old] = dict(sorted({**mine.get(old, {}), **days}.items()))
    fresh = _file().with_suffix(".new")
    fresh.write_text(json.dumps(every, ensure_ascii=False), encoding="utf-8")
    fresh.replace(_file())
    return new


def _say(n: float) -> str:
    return f"{n:,.0f}" if n == int(n) or abs(n) >= 100 else f"{n:.2f}".rstrip("0").rstrip(".")


def line(days: dict[str, float]) -> str:
    """The newest number, and the last seven days against the seven before when every day is there."""
    last = max(days)
    end = date.fromisoformat(last)
    weeks = [[days.get((end - timedelta(k + 7 * w)).isoformat()) for k in range(7)] for w in range(2)]
    text = f"{_say(days[last])} on {end.day} {end:%B}"
    if None not in weeks[0] + weeks[1] and sum(weeks[1]):
        change = round(100 * (sum(weeks[0]) / sum(weeks[1]) - 1))
        text += f", and the last seven days were {abs(change)}% {'up' if change > 0 else 'down'} on the seven before" if change else ", the last seven days like the seven before"
    return text


def spoken(project: str, name: str, most: int = 8) -> str:
    """The numbers of one project in words, or "" when there are none."""
    mine = load().get(project)
    return f"{name}: " + "; ".join(f"{k} {line(d)}" for k, d in list(mine.items())[:most]) + "." if mine else ""


def morning(today: date) -> str:
    """One line for the morning overview: fresh numbers of projects that aren't paused."""
    silent, data, out = registry.paused(), load(), []
    for p in registry.projects(registry.load()):
        mine = {k: d for k, d in data.get(p["id"], {}).items() if (today - date.fromisoformat(max(d))).days <= STALE}
        if mine and p["id"] not in silent:
            out.append(f"{p['name']}: " + "; ".join(f"{k} {line(d)}" for k, d in list(mine.items())[:2]))
    return "Numbers: " + ". ".join(out) + "." if out else ""


class Figures:
    """A part of Corvus (core/route.py)."""

    def _figures(self, text):
        """The reply about exported numbers, or None."""
        from .added import TALK
        from .route import Reply
        clean = text.strip().rstrip(".!?")
        kept = [k for k in (files.get(TALK, i) for i in self.file_ids) if k and k.kind in ("text", "excel")]
        adds, asked = ADDS.fullmatch(clean), ASKED.fullmatch(clean)
        if adds and kept or asked and load():
            m = adds if adds and kept else asked
            known = {p["name"].casefold(): p for p in registry.projects(registry.load())}
            p = known.get((m["x"] or "").strip().casefold()) or next((v for k, v in known.items() if m["x"] and k in m["x"].casefold()), None)
            if m["x"] and not p:
                return Reply("Which project are the numbers from? Say its name as it stands in the list") if adds else None
            if m is asked:
                got = [s for q in ([p] if p else known.values()) if (s := spoken(q["id"], q["name"]))]
                return Reply("\n".join(got) or f"I have no numbers for {p['name']} yet. Add the exported file and say: add these numbers to {p['name']}", made=True)
            try:
                for k in kept:
                    got = add(p["id"], files.read(k, 5_000_000).text)
            except (ValueError, OSError) as e:
                return Reply(f"I couldn't use that file. {e}", ok=False)
            hushed = f" {p['name']} is paused, so I only say them when you ask." if p["id"] in registry.paused() else ""
            return Reply(f"Added {', '.join(got)}, {len({d for v in got.values() for d in v})} days. {spoken(p['id'], p['name'], 4)}{hushed}", made=True)
        return None
