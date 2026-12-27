"""Runs in the closed box (core/tools.py: run_script) and never in the app: makes one Word, PowerPoint or Excel file from plain Markdown.

It reads content.json: {kind, title, author, school, norwegian, text, values}. Everything a teacher or a reader expects is set here, so a
model only has to write the content. `values` is the name of the same workbook after LibreOffice has worked out its formulas.
"""
import io
import json
import re

INLINE = re.compile(r"(\*\*.+?\*\*|\*[^*\s][^*]*\*|`[^`]+`)")
CHART = re.compile(r"chart: *(bar|column|line|pie) *\| *([^|]+?) *\| *([^|]+?) *\| *([^|]+?) *$", re.I)
NAVY, AMBER, INK = "1F3A5F", "D98E04", "222222"


def table(lines):
    """The cells of a Markdown table's lines, without the divider line."""
    rows = [[c.strip() for c in re.split(r"(?<!\\)\|", x.strip().strip("|"))] for x in lines]
    return [[c.replace("\\|", "|") for c in r] for r in rows if not all(re.fullmatch(r":?-{2,}:?", c) for c in r)]


def blocks(text):
    """(kind, value): h1, h2, h3, p, bullet, number, table, chart, notes, code."""
    out, lines, i = [], text.replace("\r\n", "\n").split("\n"), 0
    while i < len(lines):
        x = lines[i].rstrip()
        i += 1
        if not x.strip():
            continue
        if x.lstrip().startswith("```"):
            body = []
            while i < len(lines) and not lines[i].lstrip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            out.append(("code", "\n".join(body)))
        elif m := re.match(r"(#{1,3}) +(.+)", x):
            out.append((f"h{len(m[1])}", m[2].strip().strip("*")))
        elif m := CHART.match(x.strip()):
            out.append(("chart", m.groups()))
        elif m := re.match(r"\s*(?:notes|speaker notes|notater): *(.*)", x, re.I):
            out.append(("notes", m[1]))
        elif x.lstrip().startswith("|"):
            body = [x]
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                body.append(lines[i])
                i += 1
            out.append(("table", table(body)))
        elif m := re.match(r"\s*[-*•] +(.+)", x):
            out.append(("bullet", m[1]))
        elif m := re.match(r"\s*\d+[.)] +(.+)", x):
            out.append(("number", m[1]))
        else:
            body = [x.strip()]
            while i < len(lines) and lines[i].strip() and not re.match(r"\s*(#{1,3} |[-*•] |\d+[.)] |\||```|chart:|notes:|notater:)", lines[i], re.I):
                body.append(lines[i].strip())
                i += 1
            out.append(("p", " ".join(body)))
    return out


def number(text):
    """The number a cell holds, so 50% is 0.5 and 12,500 is over twelve thousand, or None. A code like 007 is None."""
    t = text.strip().replace("\u00a0", "").replace(" ", "")
    if re.fullmatch(r"-?\d+(?:[.,]\d+)?%", t):
        return float(t[:-1].replace(",", ".")) / 100
    if re.fullmatch(r"-?[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?", t):  # 12,500 is twelve thousand five hundred
        return float(t.replace(",", ""))
    if re.fullmatch(r"-?0\d+", t):  # a code such as 007 is no number
        return None
    return float(t.replace(",", ".")) if re.fullmatch(r"-?\d{1,15}(?:[.,]\d+)?", t) else None


def series(names, values):
    """The names and numbers of a chart line. SystemExit when they don't pair up."""
    names, values = [x.strip() for x in names.split(",")], [number(x) for x in values.split(",")]
    if len(names) != len(values) or None in values:
        raise SystemExit("A chart needs as many numbers as names, with commas between and a point in decimals: chart: bar | Title | A, B | 1, 2.5")
    return names, values


def plain(text):
    """The text without Markdown's stars and backticks."""
    return re.sub(r"\*\*|`|(?<!\w)\*|\*(?!\w)", "", text)


# --- Word ---

def word(c):
    """Writes made.docx from the content."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
    d, parts, no = Document(), blocks(c["text"]), c["norwegian"]
    for s in d.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(2.5)
    for name, size in (("Normal", 12), ("Title", 22), ("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12)):
        st = d.styles[name]
        st.font.name, st.font.size = "Calibri", Pt(size)
        fonts = st.element.get_or_add_rPr().get_or_add_rFonts()
        for a in list(fonts.attrib):
            if "Theme" in a or "theme" in a:
                del fonts.attrib[a]
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            fonts.set(qn(a), "Calibri")
        if name != "Normal":
            st.font.bold, st.font.color.rgb = True, RGBColor.from_string(INK)
            st.paragraph_format.keep_with_next = True
        lang = OxmlElement("w:lang")
        lang.set(qn("w:val"), "nb-NO" if no else "en-GB")
        st.element.get_or_add_rPr().append(lang)
    for line in d.styles["Title"].element.iter(qn("w:pBdr")):
        line.getparent().remove(line)
        break
    d.styles["Normal"].paragraph_format.line_spacing, d.styles["Normal"].paragraph_format.space_after = 1.15, Pt(8)

    def field(p, code, shown="1"):
        for kind, text in (("begin", None), (None, code), ("separate", None), ("text", shown), ("end", None)):
            r = p.add_run(shown if kind == "text" else "")
            if kind in ("begin", "separate", "end"):
                e = OxmlElement("w:fldChar")
                e.set(qn("w:fldCharType"), kind)
                r._r.append(e)
            elif kind is None:
                e = OxmlElement("w:instrText")
                e.set(qn("xml:space"), "preserve")
                e.text = text
                r._r.append(e)

    def runs(p, text):
        for part in INLINE.split(text):
            if part.startswith("**"):
                p.add_run(part[2:-2]).bold = True
            elif part.startswith("*") and len(part) > 2:
                p.add_run(part[1:-1]).italic = True
            elif part.startswith("`") and len(part) > 2:
                p.add_run(part[1:-1]).font.name = "Consolas"
            elif part:
                p.add_run(part)
    foot = d.sections[0].footer.paragraphs[0]
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    foot.add_run("Side " if no else "Page ")
    field(foot, "PAGE")
    foot.add_run(" av " if no else " of ")
    field(foot, "NUMPAGES")
    words, first = len(c["text"].split()), sum(k == "h1" for k, _ in parts)
    if parts and parts[0][0] == "h1" and plain(parts[0][1]).casefold() == c["title"].casefold():
        parts = parts[1:]
    d.add_paragraph(c["title"], style="Title")
    if c["school"] and (words >= 1200 or first >= 4):  # a bigger hand-in: a front page, and the contents on a page of their own
        d.sections[0].different_first_page_header_footer = True
        if c["author"]:
            d.add_paragraph(c["author"])
        d.add_paragraph(c["date"])
        d.add_page_break()
        d.add_paragraph("Innholdsfortegnelse" if no else "Table of contents").runs[0].bold = True
        field(d.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u', "Høyreklikk og velg Oppdater felt" if no else "Right-click and choose Update field")
        d.add_page_break()
    elif c["school"] and c["author"]:
        d.add_paragraph(c["author"])
    for kind, x in parts:
        if kind in ("h1", "h2", "h3"):
            d.add_heading(plain(x), int(kind[1]))
        elif kind in ("bullet", "number"):
            runs(d.add_paragraph(style="List Bullet" if kind == "bullet" else "List Number"), x)
        elif kind == "table":
            wide = max(map(len, x))
            t = d.add_table(rows=0, cols=wide)
            t.style = "Table Grid"
            for n, row in enumerate(x):
                cells = t.add_row().cells
                for i in range(wide):
                    p = cells[i].paragraphs[0]
                    p.paragraph_format.space_after = Pt(2)
                    runs(p, row[i] if i < len(row) else "")
                    for r in p.runs:
                        r.bold = r.bold or n == 0
            head = OxmlElement("w:tblHeader")
            t.rows[0]._tr.get_or_add_trPr().append(head)
            d.add_paragraph()
        elif kind == "chart":
            d.add_picture(drawn(*x), width=Cm(15))
            d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif kind == "code":
            p = d.add_paragraph()
            r = p.add_run(x)
            r.font.name, r.font.size = "Consolas", Pt(10)
        else:
            runs(d.add_paragraph(), x)
    d.core_properties.author, d.core_properties.title, d.core_properties.comments = c["author"], c["title"], ""
    d.save("made.docx")


def drawn(kind, title, names, values):
    """Word has no chart that this library can make, so it is a sharp picture."""
    from PIL import Image, ImageDraw, ImageFont
    names, values = series(names, values)
    im = Image.new("RGB", (1500, 860), "white")
    g = ImageDraw.Draw(im)

    def font(size):
        try:
            return ImageFont.truetype("C:/Windows/Fonts/calibri.ttf", size)
        except OSError:
            return ImageFont.load_default(size)
    g.text((750, 44), title, fill=f"#{INK}", font=font(44), anchor="mm")
    shades = ["#1F3A5F", "#D98E04", "#4F7CAC", "#7A9E7E", "#B5483A", "#8E7DBE", "#5C6B73", "#C9A66B"]
    if kind.lower() == "pie":
        total, at = sum(values) or 1, -90
        for n, v in enumerate(values):
            to = at + 360 * v / total
            g.pieslice((180, 130, 820, 770), at, to, fill=shades[n % 8], outline="white", width=4)
            g.rectangle((920, 180 + n * 58, 950, 210 + n * 58), fill=shades[n % 8])
            g.text((968, 195 + n * 58), f"{names[n]}: {v:g} ({100 * v / total:.0f} %)", fill=f"#{INK}", font=font(32), anchor="lm")
            at = to
    else:
        top, low = max([*values, 0]) or 1, min([*values, 0])
        y = lambda v: 740 - 600 * (v - low) / ((top - low) or 1)
        for n in range(5):
            v = low + (top - low) * n / 4
            g.line((150, y(v), 1440, y(v)), fill="#DDDDDD", width=2)
            g.text((135, y(v)), f"{v:.4g}", fill="#555555", font=font(28), anchor="rm")
        step, dots = 1290 / len(values), []
        for n, v in enumerate(values):
            x = 150 + step * (n + 0.5)
            if kind.lower() == "line":
                dots.append((x, y(v)))
            else:
                g.rectangle((x - step * 0.32, min(y(v), y(0)), x + step * 0.32, max(y(v), y(0))), fill=shades[0])
            g.text((x, min(y(v), y(0)) - 20), f"{v:g}", fill=f"#{INK}", font=font(28), anchor="mm")
            g.text((x, 775), names[n][:max(4, int(step / 15))], fill=f"#{INK}", font=font(28), anchor="mm")
        if dots:
            g.line(dots, fill=shades[0], width=6)
            [g.ellipse((a - 8, b - 8, a + 8, b + 8), fill=shades[0]) for a, b in dots]
    out = io.BytesIO()
    im.save(out, "PNG", dpi=(250, 250))
    out.seek(0)
    return out


# --- PowerPoint ---

def slides(c):
    """Writes made.pptx, moving too much text on to another slide. SystemExit if it gives under two slides."""
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE as X
    from pptx.enum.text import MSO_ANCHOR
    from pptx.util import Emu, Inches, Pt
    p = Presentation()
    p.slide_width, p.slide_height = Inches(13.333), Inches(7.5)
    pages = []
    for kind, x in blocks(c["text"]):
        if kind in ("h1", "h2") or not pages:
            pages.append({"title": plain(x) if kind in ("h1", "h2") else c["title"], "words": [], "things": [], "notes": []})
            if kind in ("h1", "h2"):
                continue
        page = pages[-1]
        if kind == "notes":
            page["notes"].append(x)
        elif kind in ("table", "chart"):
            page["things"].append((kind, x))
        else:
            page["words"].append((kind, x))
    if len(pages) < 2:
        raise SystemExit("Write each slide as a heading: # Title of the slide, then its few words as a list")
    split = []
    for page in pages:  # never smaller than 16 points, so too much text goes on to another slide
        room, left = 6 if not page["things"] else 5, page["words"]
        cost = lambda w: 1 + len(plain(w[1])) // (95 if not page["things"] else 45)
        while True:
            now, used = [], 0
            while left and (not now or used + cost(left[0]) <= room):
                used += cost(left[0])
                now.append(left[0])
                left = left[1:]
            split.append({**page, "words": now})
            if not left:
                break
            page = {"title": page["title"], "words": left, "things": [], "notes": []}
            room = 6

    def write(frame, text, size, bold=False, colour=INK, first=False):
        q = frame.paragraphs[0] if first else frame.add_paragraph()
        for part in INLINE.split(text):
            if part:
                strong = part.startswith("**")
                r = q.add_run()
                r.text = plain(part)
                r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(size), bold or strong, "Calibri", RGBColor.from_string(colour)
        q.space_after = Pt(10)
        return q
    for n, page in enumerate(split):
        start = n == 0 and not page["things"] and len(page["words"]) < 3
        s = p.slides.add_slide(p.slide_layouts[5])
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Inches(0.8), Inches(2.5 if start else 0.5), Inches(11.7), Inches(1.4 if start else 1.1)
        if start:
            s.background.fill.solid()
            s.background.fill.fore_color.rgb = RGBColor.from_string(NAVY)
        t.text_frame.word_wrap, t.text_frame.vertical_anchor = True, MSO_ANCHOR.MIDDLE
        from pptx.enum.text import PP_ALIGN
        write(t.text_frame, page["title"], 40 if start else 32, True, "FFFFFF" if start else NAVY, True).alignment = PP_ALIGN.LEFT
        half = bool(page["things"]) and bool(page["words"])
        if page["words"]:
            box = s.shapes.add_textbox(Inches(0.8), Inches(3.9 if start else 1.8), Inches(5.2 if half else 11.7), Inches(4.8 if not start else 2)).text_frame
            box.word_wrap = True
            for i, (kind, x) in enumerate(page["words"]):
                write(box, ("• " if kind == "bullet" else "") + x, 24 if start else 20 if half else 22, colour="FFFFFF" if start else INK, first=i == 0)
        at, wide = Inches(6.4 if half else 0.8), Inches(6.1 if half else 11.7)
        high = Emu(int(Inches(4.9) / max(1, len(page["things"]))))
        for i, (kind, x) in enumerate(page["things"]):
            top = Emu(int(Inches(1.8) + i * high))
            if kind == "chart":
                names, values = series(x[2], x[3])
                data = CategoryChartData()
                data.categories = names
                data.add_series(x[1], values)
                look = {"bar": X.BAR_CLUSTERED, "column": X.COLUMN_CLUSTERED, "line": X.LINE_MARKERS, "pie": X.PIE}[x[0].lower()]
                ch = s.shapes.add_chart(look, at, top, wide, high, data).chart
                ch.has_title = True
                ch.chart_title.text_frame.text = x[1]
                ch.font.size, ch.font.name, ch.has_legend = Pt(16), "Calibri", x[0].lower() == "pie"
                ch.plots[0].has_data_labels = True
                if x[0].lower() != "pie":
                    ch.plots[0].series[0].format.fill.solid()
                    ch.plots[0].series[0].format.fill.fore_color.rgb = RGBColor.from_string(NAVY)
            else:
                cols = max(map(len, x))
                grid = s.shapes.add_table(len(x), cols, at, top, wide, Inches(0.45 * len(x))).table
                for r, row in enumerate(x):
                    for k in range(cols):
                        cell = grid.cell(r, k)
                        write(cell.text_frame, row[k] if k < len(row) else "", 16, r == 0, "FFFFFF" if r == 0 else INK, True)
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = RGBColor.from_string(NAVY if r == 0 else "F3F5F8" if r % 2 else "FFFFFF")
        if not start:
            write(s.shapes.add_textbox(Inches(12.2), Inches(6.9), Inches(0.8), Inches(0.4)).text_frame, str(n + 1), 14, colour="777777", first=True)
        if page["notes"]:
            s.notes_slide.notes_text_frame.text = plain("\n".join(page["notes"]))
    if c["school"] and c["author"] and split[0]["title"] and len(split[0]["words"]) < 3:
        write(p.slides[0].shapes.add_textbox(Inches(0.8), Inches(6.4), Inches(11), Inches(0.6)).text_frame, c["author"], 20, colour="FFFFFF", first=True)
    p.core_properties.author, p.core_properties.title, p.core_properties.comments = c["author"], c["title"], ""
    p.save("made.pptx")


# --- Excel ---

def sheets(c):
    """Writes made.xlsx, a sheet for each heading. Formulas carry the results from `values`, or 0 without them."""
    import xlsxwriter
    known = {}
    if c.get("values"):
        import openpyxl
        done = openpyxl.load_workbook(c["values"], data_only=True)
        known = {(w.title, cell.coordinate): cell.value for w in done.worksheets for row in w.iter_rows() for cell in row if cell.value is not None}
    book = xlsxwriter.Workbook("made.xlsx")
    book.set_properties({"title": c["title"], "author": c["author"]})
    base = {"font_name": "Calibri", "font_size": 11}
    head, text, sum_ = book.add_format({**base, "bold": True, "bg_color": f"#{NAVY}", "font_color": "white", "border": 1, "border_color": "#BBBBBB"}), book.add_format(base), book.add_format({**base, "bg_color": "#F3F5F8", "num_format": "#,##0.##"})
    percent, day = book.add_format({**base, "num_format": "0.0%"}), book.add_format({**base, "num_format": "yyyy-mm-dd"})
    strong = book.add_format({**base, "bold": True})
    sheet, row, charts, name, count = None, 0, 0, "", 0

    def new(title):
        title = re.sub(r"[\[\]:*?/\\']", " ", plain(title)).strip()[:31] or f"Sheet {count + 1}"
        w = book.add_worksheet(title)
        w.set_landscape()
        w.set_paper(9)
        w.fit_to_pages(1, 0)
        return w, title
    for kind, x in blocks(c["text"]):
        if kind in ("h1", "h2", "h3") and not (kind == "h1" and sheet is None and plain(x).casefold() == c["title"].casefold()):
            sheet, name = new(x)
            row, charts, count = 0, 0, count + 1
            continue
        if kind.startswith("h"):
            continue
        if sheet is None:
            sheet, name = new(c["title"])
            count += 1
        if kind == "table":
            widths = [0] * max(map(len, x))
            for n, cells in enumerate(x):
                for i, v in enumerate(cells):
                    v = v.strip().strip("`")
                    v = plain(v) if not v.startswith("=") else v
                    widths[i] = max(widths[i], 10 if v.startswith("=") else len(v))
                    if n == 0:
                        sheet.write_string(row, i, v, head)
                    elif v.startswith("="):
                        from xlsxwriter.utility import xl_rowcol_to_cell
                        sheet.write_formula(row, i, v.replace(";", ","), sum_, known.get((name, xl_rowcol_to_cell(row, i)), 0))
                    elif re.fullmatch(r"\d{4}-\d\d-\d\d", v):
                        import datetime
                        sheet.write_datetime(row, i, datetime.datetime.fromisoformat(v), day)
                    elif number(v) is not None:
                        sheet.write_number(row, i, number(v), percent if v.endswith("%") else text)
                    else:
                        sheet.write_string(row, i, v, text)
                row += 1
            for i, w in enumerate(widths):
                sheet.set_column(i, i, min(60, max(10, w + 3)))
            if row == len(x):
                sheet.freeze_panes(1, 0)
            side = len(widths) + 1
            row += 1
        elif kind == "chart":
            look, title, names, values = x
            rng = re.compile(r"\$?[A-Z]{1,3}\$?\d+:\$?[A-Z]{1,3}\$?\d+")
            if not (rng.fullmatch(names) and rng.fullmatch(values)):
                raise SystemExit("In Excel a chart takes cells: chart: column | Title | A2:A6 | B2:B6")
            fix = lambda r: f"='{name}'!" + re.sub(r"\$?([A-Z]+)\$?(\d+)", r"$\1$\2", r)
            ch = book.add_chart({"type": look.lower()})
            ch.add_series({"name": title, "categories": fix(names), "values": fix(values), "fill": {"color": f"#{NAVY}"}} if look.lower() not in ("pie", "line") else {"name": title, "categories": fix(names), "values": fix(values)})
            ch.set_title({"name": title})
            if look.lower() != "pie":
                ch.set_legend({"none": True})
            sheet.insert_chart(1 + charts * 16, locals().get("side", 4), ch)
            charts += 1
        elif kind != "notes":
            sheet.write_string(row, 0, plain(x), strong if kind == "p" and len(x) < 40 else text)
            row += 1
    if sheet is None:
        raise SystemExit("Write the cells as a table with | between them, and the first line as headings")
    book.close()
    if not c.get("values"):  # without the zeros this library writes as results, so that LibreOffice works the formulas out
        import openpyxl
        openpyxl.load_workbook("made.xlsx").save("first.xlsx")


def pictures(name):
    """Saves the PDF's first 12 pages as pictures and prints the number of pages and which have no text."""
    import pypdfium2
    d = pypdfium2.PdfDocument(name)
    for n in range(min(len(d), 12)):
        d[n].render(scale=1.1).to_pil().convert("RGB").save(f"page{n + 1:02}.png")
    print("PAGES", len(d))
    print("EMPTY", [n + 1 for n in range(len(d)) if not d[n].get_textpage().get_text_range().strip()])


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        pictures(sys.argv[1])
    else:
        content = json.load(open("content.json", encoding="utf-8"))
        {"word": word, "powerpoint": slides, "excel": sheets}[content["kind"]](content)
