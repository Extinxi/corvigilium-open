"""What is in the window in front: its words, what is marked, what the pointer is on. Only reads, and only runs on Windows.

Nothing here moves, clicks or takes the focus, and no picture is saved.
"""
import ctypes
from ctypes import wintypes

import win32api
import win32clipboard
import win32con
import win32gui
import win32ui

from . import machine

MOST = 9000       # letters from one window
PARTS = 6000      # a page with more parts than this is read as a picture instead


class _Input(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]


def front() -> int:
    """The window the owner is in. When that is Corvus itself, the one behind it."""
    now = win32gui.GetForegroundWindow()
    there = [w for w in machine.windows() if not win32gui.IsIconic(w)]
    return now if now in there else there[0] if there else 0


def in_ours() -> bool:
    """Whether Corvus itself, or the desktop, is in front."""
    return win32gui.GetForegroundWindow() not in machine.windows()


def about(window: int) -> tuple[str, str]:
    """The window's program and title."""
    return machine.program(window), win32gui.GetWindowText(window)


def signs() -> dict:
    """Small things that tell that something happened. Costs next to nothing, so it can be asked often. No key is read, only when the last one was."""
    last = _Input(ctypes.sizeof(_Input))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last))
    window = win32gui.GetForegroundWindow()
    return {"window": window, "title": win32gui.GetWindowText(window) if window else "", "copied": win32clipboard.GetClipboardSequenceNumber(),
            "clicked": bool(win32api.GetAsyncKeyState(win32con.VK_LBUTTON)), "still": ((win32api.GetTickCount() - last.time) & 0xFFFFFFFF) / 1000}


def on_screen(window: int) -> bytes:
    """The window as it stands on the screen, with the menus and lists that are open over it. Corvus' own drawing isn't in it."""
    return picture(window, seen=True)


def picture(window: int, small: bool = False, seen: bool = False) -> bytes:
    """The window as a BMP, also when something lies over it. `small` is 64x36, only good for seeing that something changed."""
    left, top, right, bottom = win32gui.GetWindowRect(window)
    wide, high = right - left, bottom - top
    if wide < 8 or high < 8 or win32gui.IsIconic(window):
        return b""
    screen = win32gui.GetDC(0)
    source = win32ui.CreateDCFromHandle(screen)
    whole, bitmap = source.CreateCompatibleDC(), win32ui.CreateBitmap()
    tiny = little = None
    try:
        bitmap.CreateCompatibleBitmap(source, wide, high)
        whole.SelectObject(bitmap)
        if seen:
            whole.BitBlt((0, 0), (wide, high), source, (left, top), win32con.SRCCOPY | 0x40000000)  # CAPTUREBLT: also see-through windows
        elif not ctypes.windll.user32.PrintWindow(wintypes.HWND(window), wintypes.HDC(whole.GetSafeHdc()), 2):  # 2: also what the graphics card draws
            return b""
        if small:
            tiny, little = source.CreateCompatibleDC(), win32ui.CreateBitmap()
            little.CreateCompatibleBitmap(source, 64, 36)
            tiny.SelectObject(little)
            win32gui.SetStretchBltMode(tiny.GetSafeHdc(), win32con.HALFTONE)
            tiny.StretchBlt((0, 0), (64, 36), whole, (0, 0), (wide, high), win32con.SRCCOPY)
            return little.GetBitmapBits(True)
        bits = bitmap.GetBitmapBits(True)
        head = b"BM" + (54 + len(bits)).to_bytes(4, "little") + bytes(4) + (54).to_bytes(4, "little")
        return head + (40).to_bytes(4, "little") + wide.to_bytes(4, "little") + (-high).to_bytes(4, "little", signed=True) + (1).to_bytes(2, "little") + (32).to_bytes(2, "little") + bytes(24) + bits
    finally:
        for context, image in ((whole, bitmap), (tiny, little)):
            if context:
                context.DeleteDC()
                win32gui.DeleteObject(image.GetHandle())
        source.DeleteDC()
        win32gui.ReleaseDC(0, screen)


def png(window: int) -> bytes:
    """The same picture in a form that a model can take."""
    from core.takeover import to_png
    raw = picture(window)
    return to_png(raw) if raw else b""


def rect(window: int) -> tuple[int, int, int, int]:
    """The window's (left, top, right, bottom) on the screen."""
    return win32gui.GetWindowRect(window)


def owns(window: int, x: int, y: int) -> bool:
    """Whether a click there would land in this window, or in something it opened, such as a menu."""
    there = win32gui.GetAncestor(win32gui.WindowFromPoint((x, y)), win32con.GA_ROOTOWNER)
    return there == win32gui.GetAncestor(window, win32con.GA_ROOTOWNER)


def named_at(x: int, y: int) -> str:
    """The name of the control at this point on the screen, or empty."""
    from System.Windows import Point

    from . import buttons as b
    try:
        return " ".join((b.AutomationElement.FromPoint(Point(x, y)).Current.Name or "").split())[:120]
    except Exception:
        return ""


def focused(window: int) -> str:
    """The name of what has the keyboard, when it is in this window."""
    from . import buttons as b
    try:
        if front() != window:
            return ""
        return " ".join((b.AutomationElement.FocusedElement.Current.Name or "").split())[:120]
    except Exception:
        return ""


def asks_for_password(window: int) -> bool:
    """A password field is in it now. Not being able to tell counts as yes."""
    from . import buttons as b
    try:
        root = b.AutomationElement.FromHandle(b.IntPtr(window))
        found = root.FindAll(b.TreeScope.Descendants, b.PropertyCondition(b.AutomationElement.IsPasswordProperty, True))
        return any(not found[i].Current.IsOffscreen for i in range(found.Count))
    except Exception:
        return True


def words(window: int) -> str:
    """The text that can be seen in it, by name from the program itself. "" when it gives none."""
    from System.Windows.Automation import AutomationElementMode, CacheRequest

    from . import buttons as b
    root = b.AutomationElement.FromHandle(b.IntPtr(window))
    lines, size = [], 0

    def add(text):
        nonlocal size
        for line in str(text or "").replace("\r", "\n").split("\n"):
            line = " ".join(line.split())
            if line and size < MOST and line not in lines[-4:]:
                lines.append(line)
                size += len(line)
    for d in _documents(b, root):
        for piece in _texts(d, "GetVisibleRanges"):
            add(piece)
    if size < 400:  # most pages give their text part by part
        ask = CacheRequest()
        for p in (b.AutomationElement.NameProperty, b.AutomationElement.IsOffscreenProperty, b.ValuePattern.ValueProperty):
            ask.Add(p)
        ask.AutomationElementMode = getattr(AutomationElementMode, "None")
        using = ask.Activate()
        try:
            found = root.FindAll(b.TreeScope.Descendants, b.Condition.TrueCondition)
            if found.Count > PARTS:
                return ""
            for i in range(found.Count):
                part = found[i].Cached
                if size >= MOST:
                    break
                if not part.IsOffscreen:
                    add(part.Name)
                    value = found[i].GetCachedPropertyValue(b.ValuePattern.ValueProperty)
                    if value and isinstance(value, str) and value != part.Name:
                        add(value[:400])
        finally:
            using.Dispose()
    return "\n".join(lines)


def marked(window: int) -> str:
    """What is marked in it, without touching the clipboard. "" when nothing is, or the program doesn't tell."""
    from . import buttons as b
    try:
        for d in _documents(b, b.AutomationElement.FromHandle(b.IntPtr(window)), fields=True):
            got = " ".join(_texts(d, "GetSelection")).strip()
            if got:
                return got[:4000]
    except Exception:  # it went away
        pass
    return ""


def pointer(window: int) -> str:
    """The thing under the pointer, such as: button "Save"."""
    from System.Windows import Point

    from . import buttons as b
    try:
        x, y = win32api.GetCursorPos()
        if win32gui.GetAncestor(win32gui.WindowFromPoint((x, y)), win32con.GA_ROOT) != window:
            return ""
        now = b.AutomationElement.FromPoint(Point(x, y)).Current
        name = " ".join((now.Name or "").split())[:120]
        return f'{now.LocalizedControlType} "{name}"' if name and not now.IsPassword else ""
    except Exception:
        return ""


def address(window: int) -> str:
    """The address of the page in a browser's front tab, or "" when it isn't a browser."""
    try:
        from . import buttons as b
        from System.Windows.Automation import ValuePattern
        for d in _documents(b, b.AutomationElement.FromHandle(b.IntPtr(window))):
            found = d.GetCurrentPattern(ValuePattern.Pattern).Current.Value
            if found.startswith("https://"):
                return found
    except Exception:  # it has no page, or closed meanwhile
        pass
    return ""


def _documents(b, root, fields=False):
    kinds = [b.PropertyCondition(b.AutomationElement.ControlTypeProperty, k) for k in (b.ControlType.Document, b.ControlType.Edit)]
    found = root.FindAll(b.TreeScope.Descendants, b.OrCondition(*kinds) if fields else kinds[0])
    seen = [found[i] for i in range(min(found.Count, 40))]
    return [d for d in seen if not d.Current.IsOffscreen and not d.Current.IsPassword][:6]


def _texts(element, which):
    from System.Windows.Automation import TextPattern
    try:
        return [r.GetText(MOST) for r in getattr(element.GetCurrentPattern(TextPattern.Pattern), which)()]
    except Exception:  # it has no text of that kind
        return []


