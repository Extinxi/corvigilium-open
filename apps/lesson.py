"""What the owner does, for "watch me": what is clicked and what a field holds. Letters that are typed are never read as keys."""
import win32api
import win32con
import win32gui

from . import sight


class Eye:
    """Looks for clicks, Enter and Ctrl shortcuts, one glance at a time."""
    def __init__(self):
        self.down, self.last = {}, {}

    def _pressed(self, key):
        now, before = bool(win32api.GetAsyncKeyState(key) & 0x8000), self.down.get(key, False)
        self.down[key] = now
        return now and not before

    def glance(self):
        window = win32gui.GetForegroundWindow()
        program, title = sight.about(window) if window else ("", "")
        got = {"window": window, "program": program, "title": title, "ours": sight.in_ours(), "password": False, "clicked": False, "button": "", "thing": "", "kind": "", "place": (0, 0), "field": None, "keys": ""}
        if got["ours"]:
            return got
        got["field"], got["password"] = self._field()
        if got["password"]:
            return got
        left, right = self._pressed(win32con.VK_LBUTTON), self._pressed(win32con.VK_RBUTTON)
        if left or right:
            x, y = win32api.GetCursorPos()
            a, b, c, d = win32gui.GetWindowRect(window)
            got |= {"clicked": True, "button": "Right-click" if right else "Click", "place": (round(100 * (x - a) / max(1, c - a)), round(100 * (y - b) / max(1, d - b)))}
            got["thing"], got["kind"] = self._thing(x, y)
        if self._pressed(win32con.VK_RETURN):
            got["keys"] = "enter"
        elif win32api.GetAsyncKeyState(win32con.VK_CONTROL) & 0x8000 and not win32api.GetAsyncKeyState(win32con.VK_MENU) & 0x8000:  # only together with Ctrl, never a letter by itself. AltGr is Ctrl and Alt
            key = next((k for k in range(0x41, 0x5B) if self._pressed(k)), None)
            got["keys"] = f"ctrl+{chr(key).lower()}" if key else ""
        return got

    def _thing(self, x, y):
        from System.Windows import Point

        from . import buttons as b
        try:
            it = b.AutomationElement.FromPoint(Point(x, y)).Current
            return " ".join((it.Name or "").split())[:120], it.LocalizedControlType or "thing"
        except Exception:
            return "", ""

    def _field(self):
        """(which, name, what it holds) of the field with the cursor, and whether it is for a password."""
        from . import buttons as b
        try:
            it = b.AutomationElement.FocusedElement
            now = it.Current
            if now.IsPassword:
                return None, True
            if now.ControlType.Id != b.ControlType.Edit.Id:
                return None, False
            return (".".join(map(str, it.GetRuntimeId())), now.Name or "", b.Thing(it).value[:2000]), False
        except Exception:
            return None, False
