"""Graphs. A model only gives the numbers, as a small table, and this draws them. So the bars are as long as they should be, and it takes no time.

`read` makes sense of what the model wrote, `unknown` finds numbers that nobody gave, and `page` is the graph as a page for core/works.py."""
import csv
import html
import json
import math
import re

from . import when

KINDS = ("column", "bar", "line", "pie")
ONE = "#f2f2f0"
MANY = ("#338ced", "#e76624", "#00a888", "#d28e05")  # tells four lines apart on black, also for the colour blind (measured)
WIDE, HIGH = 760, 430
_n = r"-?\d[\d   ,.]*"


TIME = re.compile(r"\d|\b(?:week|day|month|year|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|mon|tue|wed|thu|fri|sat|sun|today|yesterday|morning|evening|first|second|third|last|now)", re.I)


def number(text: str) -> float | None:
    """1200, 1 200, 1,200.50, 12,5 kr or 30 %."""
    m = re.search(_n, text)
    if not m:
        return None
    t = re.sub(r"[\s  ]", "", m[0]).rstrip(".,")
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", t):
        t = t.replace(",", "")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", t) and t.count(".") + t.count(",") > 1:
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def read(text: str) -> dict:
    """{"kind", "unit", "names", "series": [(name, [numbers])]}. ValueError says what is wrong, for the model to mend."""
    if m := re.search(r"chart: *(\w+) *\| *[^|\n]+ *\| *([^|\n]+?) *\| *([^|\n]+)", text, re.I):  # the way it is written in a document
        kind, names, values = m[1].lower(), [n.strip() for n in m[2].split(",")], [number(v) for v in re.split(r",(?! ?\d{3}\b)|;", m[3])]
        rows = [[n, v] for n, v in zip(names, values, strict=False)]
        heads = ["", ""]
        if len(names) != len(values):
            raise ValueError("A chart needs as many numbers as names")
    else:
        lines = [[c.strip() for c in line.strip().strip("|").split("|")] for line in text.splitlines() if "|" in line and not re.fullmatch(r"[\s|:-]+", line)]
        if len(lines) < 2:
            raise ValueError("Give the kind (column, bar, line or pie) on the first line, then a | table | with a heading row, the names first and the numbers after")
        first = [number(c) for c in lines[0][1:]]
        heads = ["", *[""] * len(first)] if first and None not in first else lines.pop(0)
        rows = [[line[0], *(number(c) for c in line[1:len(heads)])] for line in lines]
        kind = next((k for k in KINDS if re.search(rf"\b{k}", text.partition("|")[0], re.I)), "")
    unit = m[1] if (m := re.search(r"\b(kr|nok|eur|usd|hours?|minutes?|kg|km|gb|mb|ms|points?|°c)\b|(%)", text, re.I)) and m[1] else "%" if m else ""
    if not rows or any(len(r) != len(heads) or None in r for r in rows):
        raise ValueError("Every row needs a name and a number under each heading. Leave out what has no number")
    if len(rows) > 60 or len(heads) > 5:
        raise ValueError("At most 60 names and 4 kinds of numbers in one graph. Take the most important, or make two")
    kind = kind if kind in KINDS else "line" if len(rows) > 12 else "column"
    if kind == "line" and sum(bool(TIME.search(str(r[0]))) for r in rows) < len(rows) / 2:
        kind = "column"  # food, games and clothes don't follow each other
    if kind == "pie" and (len(heads) > 2 or len(rows) > 6 or any(r[1] < 0 for r in rows)):
        kind = "bar"  # more parts than that can't be told apart
    return {"kind": kind, "unit": unit, "names": [r[0] for r in rows], "series": [(re.sub(rf"[\s,]*\(?{re.escape(unit)}\)?$", "", heads[i] or "", flags=re.I) if unit else heads[i] or "", [r[i] for r in rows]) for i in range(1, len(heads))]}


def table(text: str) -> str:
    """The table in a file, as `read` wants it. CSV with comma, semicolon or tab, or the cells of a spreadsheet as core/files.py writes them."""
    lines = [line for line in text.splitlines() if line.strip()]
    cells = [dict((m[1], m[2].strip()) for part in re.split(r" \| (?=[A-Z]{1,2}\d+:)", line) if (m := re.match(r"([A-Z]{1,2})\d+: ?(.*)", part))) for line in lines]
    if sum(map(bool, cells)) > 1:
        cells = [c for c in cells if c]
        columns = sorted({k for c in cells for k in c}, key=lambda k: (len(k), k))
        rows = [[re.sub(r"^=.* -> ", "", c.get(k, "")) for k in columns] for c in cells]
    elif any(line.lstrip().startswith("|") for line in lines):
        rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines if line.lstrip().startswith("|") and not re.fullmatch(r"[\s|:-]+", line)]
    else:
        mark = max(";\t,", key=lambda m: sum(line.count(m) for line in lines[:5]) * (2 if m != "," else 1))
        rows = [[c.strip() for c in row] for row in csv.reader(lines, delimiter=mark)]
    wide = len(rows[0]) if rows else 0
    rows = [r for r in rows if len(r) == wide and wide > 1]
    keep = [0, *[i for i in range(1, wide) if len(rows) > 1 and all(re.fullmatch(rf"{_n}\s?\S{{0,3}}", r[i]) for r in rows[1:])]]
    if len(keep) < 2 or len(rows) < 3:
        raise ValueError("There is no plain table with names and numbers in that file. Read it, and use the numbers that stand in it")
    return "\n".join("| " + " | ".join(r[i].replace("|", "/") or "-" for i in keep) + " |" for r in rows)


def unknown(chart: dict, *given: str) -> list[str]:
    """Numbers in the graph that nobody said and nothing showed."""
    there = {number(m[0]) for text in given for m in re.finditer(r"-?\d+(?:[   ,.]\d{3})*(?:[.,]\d+)?", text)}
    there |= {float(m[0]) for text in given for m in re.finditer(r"\d+(?:\.\d+)?", text)}
    words = {**when.NUMBERS, **when.TENS}
    there |= {float(words[w]) for text in given for w in re.findall(r"[a-z-]+", text.casefold()) if w in words}
    return [_say(v) for _, values in chart["series"] for v in values if v not in there and -v not in there]


def _say(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".").replace(",", " ")


def _ticks(low: float, high: float) -> list[float]:
    """Four or five round numbers from under the lowest to over the highest."""
    span = (high - low) or abs(high) or 1
    step = 10 ** math.floor(math.log10(span / 4))
    step *= next(m for m in (1, 2, 2.5, 5, 10) if span / (step * m) <= 5)
    first = math.floor(low / step)
    out = [first * step]
    while out[-1] < high - 1e-9:
        out.append(round((first + len(out)) * step, 10))
    return out


def _wide(text: str) -> float:
    return len(text) * 7.2


def _short(text: str, room: float) -> str:
    most = max(3, int(room / 7.2))
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def page(title: str, chart: dict) -> str:
    """The whole page: the graph, what each colour is, the number under the pointer, and all numbers as a table."""
    names, series, unit = chart["names"], chart["series"], chart["unit"]
    e = html.escape
    if len(series) == 1 and (not series[0][0] or series[0][0].casefold() in ("number", "amount", "value")):
        series = [("", series[0][1])]  # the title says it
    colour = [ONE] if len(series) == 1 else MANY
    tail = f" {unit}" if unit and unit != "%" else unit
    tip = lambda i: json.dumps([names[i], *[f"{s + ': ' if s else ''}{_say(v[i])}{tail}" for s, v in series]], ensure_ascii=False)
    hit = lambda i, x, y, w, h: f'<rect class="hit" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" tabindex="0" role="img" aria-label="{e(", ".join(json.loads(tip(i))))}" data-tip="{e(tip(i))}"/>'
    out, high = [], HIGH
    values = [v for _, vs in series for v in vs]
    if chart["kind"] == "pie":
        whole, at, r, x0, y0 = sum(values) or 1, -math.pi / 2, 150, 200, 200
        high = 400
        for i, v in enumerate(values):
            to = at + 2 * math.pi * min(v / whole, 0.9999)
            p = lambda a, far: f"{x0 + far * math.cos(a):.1f} {y0 + far * math.sin(a):.1f}"
            shade = ONE if i == 0 else f"rgb({(g := round(242 - 180 * i / max(1, len(values) - 1)))},{g},{g})"
            large = int(to - at > math.pi)
            out.append(f'<path class="mark" fill="{shade}" stroke="#0a0a0c" stroke-width="2" d="M{p(at, r)}A{r} {r} 0 {large} 1 {p(to, r)}L{p(to, 84)}A84 84 0 {large} 0 {p(at, 84)}Z" data-tip="{e(tip(i))}" tabindex="0"/>')
            y = 200 + (i - (len(values) - 1) / 2) * 38
            out.append(f'<rect x="420" y="{y - 6:.1f}" width="12" height="12" rx="3" fill="{shade}"/><text x="444" y="{y + 5:.1f}">{e(_short(names[i], 170))}</text><text class="v" x="740" y="{y + 5:.1f}" text-anchor="end">{_say(v)}{e(tail)} · {v / whole:.0%}</text>')
            at = to
    elif chart["kind"] == "bar":
        left = min(230, max(_wide(n) for n in names) + 18)
        each = 34 if len(series) == 1 else 16 * len(series) + 20
        high, low, top = each * len(names) + 24, min(0, *values), max(0, *values)
        across = lambda v: left + (v - low) / ((top - low) or 1) * (WIDE - left - 90)
        for i, n in enumerate(names):
            y = 12 + i * each
            out.append(f'<text x="{left - 12:.1f}" y="{y + each / 2 + 5:.1f}" text-anchor="end">{e(_short(n, left - 14))}</text>')
            thick = 18 if len(series) == 1 else 14
            for k, (_, vs) in enumerate(series):
                a, b, by = across(0), across(vs[i]), y + (each - (thick + 2) * len(series) + 2) / 2 + k * (thick + 2)
                out.append(_bar(min(a, b), by, abs(b - a), thick, "right" if vs[i] >= 0 else "left", colour[k]))
                out.append(f'<text class="v" x="{max(a, b) + 8:.1f}" y="{by + thick / 2 + 5:.1f}">{_say(vs[i])}{e(tail)}</text>')
            out.append(hit(i, 0, y, WIDE, each))
    else:
        line = chart["kind"] == "line"
        spread = max(values) - min(values)
        low, top = (min(values), max(values)) if line and min(values) > 0 and spread < min(values) else (min(0, *values), max(0, *values))
        ticks = _ticks(low, top)
        left, foot, room = max(_wide(_say(t)) for t in ticks) + 20, HIGH - 44, WIDE - 24
        up = lambda v: foot - (v - ticks[0]) / ((ticks[-1] - ticks[0]) or 1) * (foot - 24)
        slot = (room - left) / len(names)
        for t in ticks:
            out.append(f'<line class="grid" x1="{left:.1f}" x2="{room}" y1="{up(t):.1f}" y2="{up(t):.1f}"/><text class="dim" x="{left - 10:.1f}" y="{up(t) + 5:.1f}" text-anchor="end">{_say(t)}</text>')
        middle = lambda i: left + slot * (i + 0.5)
        skip = max(1, math.ceil(min(90, max(_wide(n) for n in names) + 10) / slot)) if line or len(names) > 14 else 1
        for i, n in enumerate(names):
            if i % skip == 0:
                out.append(f'<text class="dim" x="{middle(i):.1f}" y="{foot + 24}" text-anchor="middle">{e(_short(n, slot * skip - 4))}</text>')
        if line:
            for k, (_, vs) in enumerate(series):
                dots = " ".join(f"{middle(i):.1f},{up(v):.1f}" for i, v in enumerate(vs))
                out.append(f'<polyline class="line" pathLength="1" points="{dots}" stroke="{colour[k]}"/><circle cx="{middle(len(vs) - 1):.1f}" cy="{up(vs[-1]):.1f}" r="4.5" fill="{colour[k]}" stroke="#0a0a0c" stroke-width="2"/>')
                if len(series) == 1:
                    out.append(f'<text class="v" x="{middle(len(vs) - 1):.1f}" y="{up(vs[-1]) - 12:.1f}" text-anchor="{"end" if len(vs) > 1 else "middle"}">{_say(vs[-1])}{e(tail)}</text>')
        else:
            thick = min(44 if len(series) == 1 else 24, (slot * 0.7 - 2 * (len(series) - 1)) / len(series))
            for i in range(len(names)):
                x = middle(i) - (thick * len(series) + 2 * (len(series) - 1)) / 2
                for k, (_, vs) in enumerate(series):
                    a, b, said = up(max(0, ticks[0])), up(vs[i]), f"{_say(vs[i])}{tail}"
                    out.append(_bar(x + k * (thick + 2), min(a, b), thick, abs(b - a), "up" if vs[i] >= 0 else "down", colour[k]))
                    said = said if _wide(said) < slot else _say(vs[i])
                    if len(series) == 1 and _wide(said) < slot:
                        out.append(f'<text class="v" x="{middle(i):.1f}" y="{b - 8 if vs[i] >= 0 else b + 18:.1f}" text-anchor="middle">{e(said)}</text>')
        out += [hit(i, left + slot * i, 0, slot, foot) for i in range(len(names))]
    legend = "" if len(series) == 1 else '<p class="legend">' + "".join(f'<span><i style="background:{colour[k]}"></i>{e(s or f"Row {k + 1}")}</span>' for k, (s, _) in enumerate(series)) + "</p>"
    rows = "".join(f"<tr><th>{e(n)}</th>" + "".join(f"<td>{_say(v[i])}{e(tail)}</td>" for _, v in series) + "</tr>" for i, n in enumerate(names))
    head = "" if not any(s for s, _ in series) else "<tr><th></th>" + "".join(f"<th>{e(s)}</th>" for s, _ in series) + "</tr>"
    return f"""<title>{e(title)}</title><style>{STYLE}</style><h1>{e(title)}</h1>{legend}
<svg viewBox="0 0 {WIDE} {high}" role="group" aria-label="{e(title)}">{"".join(out)}</svg><p id="tip" hidden></p>
<details><summary>All the numbers</summary><table>{head}{rows}</table></details><script>{SCRIPT}</script>"""


def _bar(x, y, w, h, to, fill) -> str:
    """Round where it ends, square where it begins."""
    r = min(4, w / 2, h / 2)
    a, b, c, d = {"up": (r, r, 0, 0), "down": (0, 0, r, r), "right": (0, r, r, 0), "left": (r, 0, 0, r)}[to]
    return (f'<path class="mark" fill="{fill}" d="M{x + a:.1f} {y:.1f}H{x + w - b:.1f}q{b:.1f} 0 {b:.1f} {b:.1f}V{y + h - c:.1f}q0 {c:.1f} {-c:.1f} {c:.1f}H{x + d:.1f}q{-d:.1f} 0 {-d:.1f} {-d:.1f}V{y + a:.1f}q0 {-a:.1f} {a:.1f} {-a:.1f}Z"/>')


STYLE = """:root{color-scheme:dark}body{margin:0;padding:22px 24px;background:#0a0a0c;color:#f2f2f0;font:14px/1.45 "Instrument Sans","Segoe UI",sans-serif}h1{font-size:18px;font-weight:500;margin:0 0 14px}
svg{display:block;width:100%;max-height:70vh;overflow:visible}text{fill:#f2f2f0;font-size:13px}.dim{fill:#a3a7b1}.v{font-weight:500}.grid{stroke:#ffffff1f}.line{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}.hit{fill:#fff;fill-opacity:0;outline:0}.hit:hover,.hit:focus{fill-opacity:.06}path[data-tip]{outline:0}path[data-tip]:hover,path[data-tip]:focus{opacity:.8}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin:0 0 12px}.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:8px;vertical-align:-1px}#tip{position:fixed;margin:0;padding:8px 12px;border:1px solid #ffffff24;border-radius:10px;background:#141417;pointer-events:none;white-space:pre-line;z-index:2}
details{margin-top:16px;color:#c9ccd3}summary{cursor:pointer;padding:8px 0}table{border-collapse:collapse}th,td{padding:5px 18px 5px 0;text-align:left;font-weight:400}td{text-align:right;font-variant-numeric:tabular-nums}
@media (prefers-reduced-motion:no-preference){.mark{animation:in .5s ease-out both}.line{stroke-dasharray:1;animation:draw .9s ease-out both}@keyframes in{from{opacity:0}}@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}}"""
SCRIPT = """const t=document.getElementById('tip');for(const m of document.querySelectorAll('[data-tip]')){const s=(x,y)=>{t.textContent=JSON.parse(m.dataset.tip).join('\\n');t.hidden=false;t.style.left=Math.max(8,Math.min(x+14,innerWidth-t.offsetWidth-8))+'px';t.style.top=Math.max(8,y-t.offsetHeight-12)+'px'};
m.onpointermove=e=>s(e.clientX,e.clientY);m.onfocus=()=>{const b=m.getBoundingClientRect();s(b.x+b.width/2,b.y+40)};m.onpointerleave=m.onblur=()=>t.hidden=true}"""
