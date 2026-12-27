"""Ten pretend programs for tools/try_screen.py. Each runs on a hidden desktop, some with named controls and some only drawn. All names are invented."""
import sys
from pathlib import Path

import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
from System.Drawing import Bitmap, Color, Font, FontStyle, Graphics, Pen, Point, Size, SolidBrush, SystemIcons
from System.Drawing.Drawing2D import SmoothingMode
from System.Drawing.Text import TextRenderingHint
from System.Windows.Forms import (Application, Button, ColumnHeader, Form, FormStartPosition, Label, ListView, ListViewItem,
                                  PictureBox, ScrollBars, TextBox, View)


def rgb(r, g, b):
    return Color.FromArgb(r, g, b)


WHITE, BLACK, DARK, GREY, LINE = rgb(255, 255, 255), rgb(20, 20, 20), rgb(70, 70, 70), rgb(130, 130, 130), rgb(210, 210, 210)
BLUE, ORANGE, RED = rgb(50, 110, 200), rgb(240, 140, 20), rgb(220, 40, 40)


def words(g, text, x, y, size=12.0, colour=BLACK, face="Segoe UI", bold=False):
    g.DrawString(text, Font(face, size, FontStyle.Bold if bold else FontStyle.Regular), SolidBrush(colour), float(x), float(y))


def add(form, kind, text, x, y, wide, high, size=11.0, bold=False, back=None):
    c = kind()
    c.Text, c.Location, c.Size = text, Point(x, y), Size(wide, high)
    c.Font = Font("Segoe UI", size, FontStyle.Bold if bold else FontStyle.Regular)
    if back:
        c.BackColor = back
    form.Controls.Add(c)
    return c


def drawn(form, paint, wide=980, high=660):
    """A picture the program draws itself, so nothing in it has a name."""
    bitmap = Bitmap(wide, high)
    g = Graphics.FromImage(bitmap)
    g.SmoothingMode, g.TextRenderingHint = SmoothingMode.AntiAlias, TextRenderingHint.ClearTypeGridFit
    g.Clear(WHITE)
    paint(g)
    g.Dispose()
    p = PictureBox()
    p.Location, p.Size, p.Image = Point(0, 0), Size(wide, high), bitmap
    form.Controls.Add(p)


def error(f):
    f.Text, f.Size = "Photo Importer - Error", Size(640, 330)
    icon = PictureBox()
    icon.Location, icon.Size, icon.Image = Point(30, 40), Size(40, 40), SystemIcons.Error.ToBitmap()
    f.Controls.Add(icon)
    add(f, Label, "Could not save the album", 90, 36, 500, 34, 14.0, True)
    add(f, Label, "There is not enough space on drive D: (error 0x80070070).", 90, 84, 510, 28)
    add(f, Label, "Needed: 1.2 GB. Free right now: 340 MB.", 90, 118, 500, 28)
    add(f, Button, "Retry", 330, 220, 110, 36)
    add(f, Button, "Cancel", 460, 220, 110, 36)


def sheet(f):
    f.Text = "Household costs - Sheets"

    def paint(g):
        words(g, "Household costs 2026", 30, 20, 18.0, bold=True)
        rows = [("Item", "Month", "Amount", "Paid"), ("Rent", "June", "950", "yes"), ("Electricity", "June", "86", "yes"), ("Internet", "June", "45", "no"),
                ("Water", "June", "32", "yes"), ("Insurance", "June", "61", "no"), ("Phone", "June", "27", "yes")]
        left, top, wide, high = 60, 100, 180, 44
        for i, letter in enumerate("ABCD"):
            g.FillRectangle(SolidBrush(rgb(232, 232, 232)), left + i * wide, top - 32, wide, 32)
            words(g, letter, left + i * wide + 80, top - 28, 11.0, DARK)
        for j, row in enumerate(rows):
            g.FillRectangle(SolidBrush(rgb(232, 232, 232)), left - 40, top + j * high, 40, high)
            words(g, str(j + 1), left - 28, top + j * high + 10, 11.0, DARK)
            for i, cell in enumerate(row):
                g.DrawRectangle(Pen(LINE), left + i * wide, top + j * high, wide, high)
                words(g, cell, left + i * wide + 12, top + j * high + 9, 13.0, bold=j == 0)
        g.DrawRectangle(Pen(rgb(20, 120, 60), 4.0), left + 2 * wide, top + 3 * high, wide, high)  # C4 is marked
        g.FillRectangle(SolidBrush(rgb(20, 120, 60)), left + 3 * wide - 5, top + 4 * high - 5, 10, 10)
    drawn(f, paint)


def mail(f):
    f.Text = "Field trip on Thursday - Mail"
    add(f, Label, "Field trip on Thursday", 30, 20, 800, 36, 16.0, True)
    add(f, Label, "From: Mara Lindqvist <mara.lindqvist@example.org>", 30, 68, 800, 26)
    add(f, Label, "To: Tobias Reyes", 30, 96, 800, 26)
    add(f, Button, "Reply", 30, 132, 100, 34)
    add(f, Button, "Forward", 140, 132, 110, 34)
    box = add(f, TextBox, "", 30, 184, 900, 420, 12.0)
    box.Multiline, box.ReadOnly, box.BackColor, box.TabStop, box.ScrollBars = True, True, WHITE, False, getattr(ScrollBars, "None")
    box.Text = "\r\n".join(("Hi Tobias,", "", "The bus to the science museum leaves at 07:45 from the north gate on Thursday.",
                            "Please bring a packed lunch and 120 kr for the planetarium.", "We are back at school around 15:30.", "", "Best,", "Mara"))
    box.Select(0, 0)


def chat(f):
    f.Text = "Weekend plans - Chat"

    def paint(g):
        g.FillRectangle(SolidBrush(rgb(45, 55, 80)), 0, 0, 980, 56)
        words(g, "Weekend plans  (Jonas, Priya, you)", 20, 13, 15.0, WHITE, bold=True)
        said = [("Jonas", "Picnic on Saturday at Elm Park, around noon?", False), ("Priya", "Yes! I can bring the speaker and a blanket.", False),
                ("You", "I'll make sandwiches.", True), ("Jonas", "Great, I'll take paper plates and apple juice.", False),
                ("Priya", "See you by the fountain then.", False)]
        for i, (who, text, mine) in enumerate(said):
            x, y = 360 if mine else 30, 80 + i * 106
            g.FillRectangle(SolidBrush(rgb(205, 232, 200) if mine else rgb(238, 238, 240)), x, y, 580, 88)
            words(g, who, x + 16, y + 10, 11.0, BLUE, bold=True)
            words(g, text, x + 16, y + 42, 13.0)
    drawn(f, paint)


def code(f):
    f.Text = "totals.py - Code Editor"

    def paint(g):
        g.Clear(rgb(30, 30, 34))
        lines = ["def cart_total(prices, shipping):", "    total = 0", "    for price in prices:", "        total += price", "",
                 "    total += shipping", "    return round(totl, 2)", "", "", "print(cart_total([4.5, 12.0], 3.9))"]
        for i, text in enumerate(lines):
            y = 30 + i * 40
            if i == 6:
                g.FillRectangle(SolidBrush(rgb(120, 30, 34)), 0, y - 4, 980, 36)
                g.FillEllipse(SolidBrush(RED), 10, y + 7, 14, 14)
            words(g, str(i + 1), 34, y, 14.0, GREY, "Consolas")
            words(g, text, 90, y, 14.0, rgb(230, 230, 230), "Consolas")
        g.DrawLine(Pen(GREY), 0, 450, 980, 450)
        words(g, "PROBLEMS  1", 24, 466, 11.0, rgb(230, 230, 230))
        words(g, "NameError: a name is used that was never defined", 24, 500, 12.0, rgb(240, 130, 130), "Consolas")
    drawn(f, paint)


def settings(f):
    f.Text = "Settings"
    add(f, Label, "Connections and display", 40, 24, 500, 40, 17.0, True)
    for i, (name, on) in enumerate((("Wi-Fi", True), ("Bluetooth", False), ("Location", True), ("Notifications", False), ("Night light", True))):
        add(f, Label, name, 40, 100 + i * 80, 300, 32, 13.0)
        bitmap = Bitmap(80, 36)
        g = Graphics.FromImage(bitmap)
        g.SmoothingMode = SmoothingMode.AntiAlias
        back = SolidBrush(BLUE if on else rgb(170, 170, 170))
        for x in (0, 44):
            g.FillEllipse(back, x, 0, 36, 36)
        g.FillRectangle(back, 18, 0, 44, 36)
        g.FillEllipse(SolidBrush(WHITE), 47 if on else 3, 3, 30, 30)
        g.Dispose()
        p = PictureBox()
        p.Location, p.Size, p.Image = Point(620, 98 + i * 80), Size(80, 36), bitmap
        f.Controls.Add(p)


def shop(f):
    f.Text = "Your basket - Nordlys Outdoor"
    add(f, Label, "Your basket", 40, 20, 500, 40, 18.0, True)
    for i, (name, price) in enumerate((("Trail backpack 30 L", "89.00"), ("Steel water bottle", "18.50"), ("Wool hiking socks, 3 pairs", "24.90"), ("Head torch", "49.00"))):
        add(f, Label, name, 40, 100 + i * 52, 500, 30, 12.0)
        add(f, Label, "EUR " + price, 700, 100 + i * 52, 160, 30, 12.0)
    for i, (name, price, big) in enumerate((("Subtotal", "181.40", False), ("Shipping", "6.00", False), ("Total", "187.40", True))):
        add(f, Label, name, 40, 340 + i * 48, 300, 34, 15.0 if big else 12.0, big)
        add(f, Label, "EUR " + price, 700, 340 + i * 48, 180, 34, 15.0 if big else 12.0, big)
    add(f, Button, "Continue", 700, 520, 180, 42)


def week(f):
    f.Text = "Week 24 - Calendar"

    def paint(g):
        words(g, "Week 24, 8 to 12 June", 30, 16, 17.0, bold=True)
        for i, day in enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")):
            x = 70 + i * 180
            words(g, f"{day} {8 + i}", x + 14, 70, 12.0, bold=True)
            g.DrawLine(Pen(LINE), x, 65, x, 640)
        for i, hour in enumerate(range(9, 19)):
            words(g, f"{hour:02}:00", 8, 110 + i * 52, 9.0, GREY)
            g.DrawLine(Pen(LINE), 60, 110 + i * 52, 970, 110 + i * 52)
        for day, top, high, name, at, colour in ((0, 114, 60, "Team review", "09:00", rgb(190, 215, 250)), (1, 322, 78, "Swim lesson", "13:00", rgb(195, 235, 200)),
                                                 (2, 476, 70, "Choir practice", "16:00", rgb(250, 215, 170)), (4, 218, 60, "Yoga", "11:00", rgb(230, 205, 245))):
            x = 74 + day * 180
            g.FillRectangle(SolidBrush(colour), x, top, 170, high)
            words(g, name, x + 8, top + 6, 12.0, bold=True)
            words(g, at, x + 8, top + 32, 11.0, DARK)
    drawn(f, paint)


def chart(f):
    f.Text = "Bikes sold - Report"

    def paint(g):
        words(g, "Bikes sold per month", 30, 20, 17.0, bold=True)
        for y in range(140, 561, 105):
            g.DrawLine(Pen(LINE), 80, y, 940, y)
        g.DrawLine(Pen(BLACK, 2.0), 80, 560, 940, 560)
        for i, (month, high) in enumerate((("January", 120), ("February", 170), ("March", 260), ("April", 430), ("May", 310), ("June", 220))):
            x = 110 + i * 140
            g.FillRectangle(SolidBrush(ORANGE if month == "April" else BLUE), x, 560 - high, 80, high)
            words(g, month, x + 6, 572, 12.0)
    drawn(f, paint)


def files(f):
    f.Text = "Holiday - Files"
    add(f, Label, "Documents > Holiday", 20, 14, 500, 30, 12.0, True)
    view = add(f, ListView, "", 20, 56, 930, 540, 11.0)
    view.View, view.FullRowSelect = View.Details, True
    for name, wide in (("Name", 420), ("Date modified", 260), ("Size", 200)):
        column = ColumnHeader()
        column.Text, column.Width = name, wide
        view.Columns.Add(column)
    for row in (("beach_photos.zip", "12 August 2026", "640 MB"), ("budget_2026.xlsx", "3 November 2026", "48 KB"), ("holiday_video.mp4", "14 August 2026", "1.8 GB"),
                ("packing_list.txt", "2 July 2026", "3 KB"), ("tickets.pdf", "28 June 2026", "210 KB")):
        item = ListViewItem(row[0])
        item.SubItems.Add(row[1])
        item.SubItems.Add(row[2])
        view.Items.Add(item)


# name -> (the program's name, words that must be read in it, colours that must be in its picture)
WORLDS = {
    "error": (error, "photoimporter.exe", ("not enough space", "340 MB", "1.2 GB"), ()),
    "sheet": (sheet, "sheets.exe", ("Electricity", "Insurance", "86"), (rgb(20, 120, 60),)),
    "mail": (mail, "mail.exe", ("Mara Lindqvist", "07:45", "north gate"), ()),
    "chat": (chat, "chat.exe", ("speaker", "Priya", "Elm Park"), ()),
    "code": (code, "codeeditor.exe", ("totl", "total", "NameError"), (rgb(120, 30, 34),)),
    "settings": (settings, "settings.exe", ("Bluetooth", "Night light"), (BLUE, rgb(170, 170, 170))),
    "shop": (shop, "zen.exe", ("187.40", "Shipping", "Trail backpack"), ()),
    "week": (week, "calendar.exe", ("Choir practice", "Thursday", "Swim lesson"), (rgb(250, 215, 170),)),
    "chart": (chart, "report.exe", ("April", "June"), (ORANGE, BLUE)),
    "files": (files, "files.exe", ("holiday_video.mp4", "1.8 GB", "budget_2026.xlsx"), ()),
}


def run(name, ready):
    """Shows one of them, and writes its window's number to `ready` once it stands there."""
    f = Form()
    f.Size, f.StartPosition, f.Location, f.BackColor = Size(1000, 700), FormStartPosition.Manual, Point(40, 40), WHITE
    f.Font = Font("Segoe UI", 11.0)
    WORLDS[name][0](f)

    def shown(*a):
        f.ActiveControl = None
        Path(ready).write_text(str(f.Handle.ToInt64()), encoding="utf-8")
    f.Shown += shown
    Application.Run(f)


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
