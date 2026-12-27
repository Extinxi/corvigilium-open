"""What Corvus draws over the screen: a thin frame round the program it uses, the step it is on, and a circle or an arrow.

One window that can't be clicked, takes no focus and isn't in the taskbar. Black is see-through."""
import ctypes
import threading

import win32api
import win32con
import win32gui

INK, SHADE, CLEAR = 0xF2EEEC, 0x0C0A0A, 0x000000  # 0xBBGGRR


class Overlay:
    """The see-through window for the frame, words, circles and arrows, run on a thread of its own."""
    def __init__(self):
        self.window, self.frame, self.words, self.marks = 0, None, "", []
        self.ready = threading.Event()
        threading.Thread(target=self._run, name="overlay", daemon=True).start()
        self.ready.wait(3)

    def _run(self):
        try:
            kind = win32gui.WNDCLASS()
            kind.lpszClassName = f"CorvusOverlay{id(self)}"
            kind.lpfnWndProc = {win32con.WM_PAINT: self._paint, win32con.WM_CLOSE: lambda w, *a: win32gui.DestroyWindow(w) or 0, win32con.WM_DESTROY: lambda *a: win32gui.PostQuitMessage(0) or 0}
            kind.hbrBackground = win32gui.GetStockObject(win32con.BLACK_BRUSH)
            win32gui.RegisterClass(kind)
            self.at = [win32api.GetSystemMetrics(n) for n in (76, 77, 78, 79)]  # all screens together
            style = win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW | 0x08000000
            self.window = win32gui.CreateWindowEx(style, kind.lpszClassName, "", win32con.WS_POPUP, *self.at, 0, 0, 0, None)
            win32gui.SetLayeredWindowAttributes(self.window, CLEAR, 0, win32con.LWA_COLORKEY)
            ctypes.windll.user32.SetWindowDisplayAffinity(self.window, 0x11)  # not in pictures of the screen, so the model never sees it
        finally:
            self.ready.set()
        if self.window:
            win32gui.PumpMessages()

    def show(self, frame=None, words="", marks=()):
        """`frame` is (left, top, right, bottom). `marks` are ("circle", x, y, words) and ("arrow", x, y, to_x, to_y, words)."""
        self.frame, self.words, self.marks = frame, words, list(marks)
        if self.window:
            win32gui.ShowWindow(self.window, win32con.SW_SHOWNOACTIVATE)
            win32gui.InvalidateRect(self.window, None, True)

    def hide(self):
        if self.window:
            win32gui.ShowWindow(self.window, win32con.SW_HIDE)

    def close(self):
        if self.window:
            win32gui.PostMessage(self.window, win32con.WM_CLOSE, 0, 0)
            self.window = 0

    def _paint(self, window, message, w, l):
        dc, paint = win32gui.BeginPaint(window)
        try:
            here = lambda x, y: (int(x) - self.at[0], int(y) - self.at[1])
            win32gui.SelectObject(dc, win32gui.GetStockObject(win32con.NULL_BRUSH))
            first = win32gui.GetCurrentObject(dc, win32con.OBJ_PEN)
            for colour, more in ((SHADE, 4), (INK, 0)):  # a dark edge under the white line, or it can't be seen on a light window
                thin, wide = win32gui.CreatePen(win32con.PS_SOLID, 2 + more, colour), win32gui.CreatePen(win32con.PS_SOLID, 4 + more, colour)
                win32gui.SelectObject(dc, thin)
                if self.frame:
                    (a, b), (c, d) = here(*self.frame[:2]), here(*self.frame[2:])
                    win32gui.Rectangle(dc, a + 1, b + 1, c, d)
                win32gui.SelectObject(dc, wide)
                for mark in self.marks:
                    if mark[0] == "circle":
                        x, y = here(*mark[1:3])
                        win32gui.Arc(dc, x - 26, y - 26, x + 26, y + 26, x, y - 26, x, y - 26)
                        continue
                    (x, y), (p, q) = here(*mark[1:3]), here(*mark[3:5])
                    long = max(1.0, ((p - x) ** 2 + (q - y) ** 2) ** 0.5)
                    u, v = (p - x) / long, (q - y) / long
                    for line in ((x, y, p, q), (p, q, p - 18 * u + 10 * v, q - 18 * v - 10 * u), (p, q, p - 18 * u - 10 * v, q - 18 * v + 10 * u)):
                        win32gui.MoveToEx(dc, int(line[0]), int(line[1]))
                        win32gui.LineTo(dc, int(line[2]), int(line[3]))
                win32gui.SelectObject(dc, first)
                win32gui.DeleteObject(thin)
                win32gui.DeleteObject(wide)
            if self.frame and self.words:
                a, d = here(self.frame[0], self.frame[3])
                self._label(dc, a + 12, d - 40, self.words)
            for mark in self.marks:
                x, y = here(*mark[1:3])
                self._label(dc, *((x + 34, y - 14, mark[3]) if mark[0] == "circle" else (x + 8, y + 8, mark[5])))
        finally:
            win32gui.EndPaint(window, paint)
        return 0

    def _label(self, dc, x, y, words):
        if not words:
            return
        words = f"  {words[:110]}  "
        shape = win32gui.LOGFONT()
        shape.lfHeight, shape.lfFaceName = -16, "Segoe UI"
        font = win32gui.CreateFontIndirect(shape)
        before = win32gui.SelectObject(dc, font)
        win32gui.SetTextColor(dc, INK)
        win32gui.SetBkColor(dc, SHADE)
        wide, high = win32gui.GetTextExtentPoint32(dc, words)
        place = (x, y, x + wide, y + high + 8)
        brush = win32gui.CreateSolidBrush(SHADE)
        win32gui.FillRect(dc, place, brush)
        win32gui.DrawText(dc, words, -1, place, win32con.DT_SINGLELINE | win32con.DT_VCENTER | win32con.DT_NOPREFIX)
        win32gui.SelectObject(dc, before)
        win32gui.DeleteObject(font)
        win32gui.DeleteObject(brush)
