"""Mouse and keyboard for "take over". The owner always wins: moving the mouse pauses it, Esc twice ends it, and every key is let go.

`Real` uses the real mouse. `Quiet` sends the same clicks as messages to one window, for tests on a hidden desktop.
All places are in pixels of the whole desktop, also with two screens and different scaling, because the app counts in real pixels.
"""
import ctypes
import threading
import time
from ctypes import wintypes

import win32api
import win32con
import win32gui

from .machine import _Input, _Key, _Kinds, _Mouse

user32 = ctypes.WinDLL("user32", use_last_error=True)
KEYS = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20, "backspace": 0x08, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
        "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "ctrl": 0x11, "shift": 0x10, "alt": 0x12, **{f"f{n}": 0x6F + n for n in range(1, 13)}}
# Never pressed: the Windows key, closing Windows' own things, and combinations that open a place to type commands.
NEVER = {("alt", "f4"), ("ctrl", "alt", "delete"), ("ctrl", "shift", "esc"), ("alt", "tab"), ("alt", "esc"), ("ctrl", "esc")}
EXTENDED = {0x2E, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27}


class Paused(Exception):
    """The owner moved the mouse."""


class Ended(Exception):
    """Esc twice, or stop."""


def keys(words: str) -> list[int]:
    """"ctrl+shift+s" as key numbers. ValueError when it isn't allowed or isn't known."""
    parts = [p.strip().casefold() for p in words.replace("-", "+").split("+") if p.strip()]
    if not parts or tuple(parts) in NEVER or any(p in ("win", "windows", "super", "meta", "cmd") for p in parts):
        raise ValueError(f"{words} isn't pressed by Corvus")
    out = [KEYS.get(p) or (ord(p.upper()) if len(p) == 1 and p.isalnum() and p.isascii() else 0) for p in parts]
    if 0 in out or len(out) > 4:
        raise ValueError(f"There is no key called {words}")
    return out


class Guard:
    """Watches for the owner in a thread of its own, so a model that hangs can't hold it up."""

    def __init__(self, cursor=win32api.GetCursorPos, down=lambda k: bool(win32api.GetAsyncKeyState(k) & 0x8000), let_go=lambda: None, clock=time.monotonic):
        self.cursor, self.down, self.let_go, self.clock = cursor, down, let_go, clock
        self.ended, self.paused, self.over = threading.Event(), threading.Event(), threading.Event()
        self.expected, self.moving = cursor(), False
        self.escaped, self.was, self.own_escape = -9.0, False, -9.0
        self.moved = -9.0
        self.on_end = lambda: None

    def start(self):
        threading.Thread(target=self._run, name="hands off", daemon=True).start()
        return self

    def _run(self):
        while not self.over.wait(0.015):
            self.look()

    def look(self):
        now, esc = self.clock(), self.down(0x1B)
        if esc and not self.was and now - self.own_escape > 0.3:
            if now - self.escaped < 0.8:
                self.end()
            self.escaped = now
        self.was = esc
        if not self.moving:
            at = self.cursor()
            if abs(at[0] - self.expected[0]) + abs(at[1] - self.expected[1]) > 6:
                self.expected, self.moved = at, now
                if not self.paused.is_set():
                    self.paused.set()
                    self.let_go()
            elif self.paused.is_set() and now - self.moved > 2.5:  # the mouse has been still, so it goes on from here
                self.paused.clear()

    def end(self):
        if not self.ended.is_set():
            self.ended.set()
            self.let_go()
            self.on_end()

    def close(self):
        self.over.set()
        self.let_go()

    def check(self):
        if self.ended.is_set():
            raise Ended
        if self.paused.is_set():
            raise Paused


class Real:
    """The real mouse and keyboard."""

    def __init__(self):
        self.held: list[tuple[str, int]] = []
        self.lock = threading.Lock()
        self.guard = Guard(let_go=self.let_go)

    def _send(self, *events):
        self.guard.check()
        many = (_Input * len(events))(*events)
        if user32.SendInput(len(events), many, ctypes.sizeof(_Input)) != len(events):
            raise PermissionError("Windows didn't allow it. The program may run as administrator, and Corvus doesn't")

    def _mouse(self, flags, data=0):
        return _Input(0, _Kinds(mouse=_Mouse(0, 0, data & 0xFFFFFFFF, flags, 0, None)))

    def move(self, x, y):
        """A short glide, so it can be seen where it goes and stopped on the way."""
        g = self.guard
        a, b = win32api.GetCursorPos()
        steps = max(1, min(18, int(((x - a) ** 2 + (y - b) ** 2) ** 0.5 / 60)))
        for n in range(1, steps + 1):
            g.check()
            g.moving = True
            try:
                place = (round(a + (x - a) * n / steps), round(b + (y - b) * n / steps))
                win32api.SetCursorPos(place)
                g.expected = win32api.GetCursorPos()
            finally:
                g.moving = False
            time.sleep(0.012)

    def _button(self, down, up, x, y):
        self.move(x, y)
        with self.lock:
            self._send(self._mouse(down))
            self.held.append(("mouse", up))
        time.sleep(0.03)
        self.let_go()

    def click(self, x, y, window=0):
        self._button(win32con.MOUSEEVENTF_LEFTDOWN, win32con.MOUSEEVENTF_LEFTUP, x, y)

    def right(self, x, y, window=0):
        self._button(win32con.MOUSEEVENTF_RIGHTDOWN, win32con.MOUSEEVENTF_RIGHTUP, x, y)

    def double(self, x, y, window=0):
        self.click(x, y)
        time.sleep(0.05)
        self.click(x, y)

    def drag(self, x, y, to_x, to_y, window=0):
        self.move(x, y)
        with self.lock:
            self._send(self._mouse(win32con.MOUSEEVENTF_LEFTDOWN))
            self.held.append(("mouse", win32con.MOUSEEVENTF_LEFTUP))
        try:
            time.sleep(0.12)
            self.move(to_x, to_y)
            time.sleep(0.12)
        finally:
            self.let_go()

    def scroll(self, x, y, notches, window=0):
        self.move(x, y)
        for _ in range(abs(notches)):
            self._send(self._mouse(win32con.MOUSEEVENTF_WHEEL, 120 if notches > 0 else -120))
            time.sleep(0.03)

    def type(self, text, window=0):
        """Letters, never as key names, so nothing in the text can become a shortcut. In small pieces, so stop works in the middle."""
        for i in range(0, len(text), 12):
            events = []
            units = text[i:i + 12].encode("utf-16-le")
            for n in range(0, len(units), 2):
                code = int.from_bytes(units[n:n + 2], "little")
                events += [_Input(1, _Kinds(key=_Key(0, code, 4, 0, None))), _Input(1, _Kinds(key=_Key(0, code, 6, 0, None)))]
            self._send(*events)
            time.sleep(0.02)

    def press(self, words, window=0):
        numbers = keys(words)
        if 0x1B in numbers:
            self.guard.own_escape = self.guard.clock()
        for k in numbers:
            with self.lock:
                self._send(_Input(1, _Kinds(key=_Key(k, 0, 1 if k in EXTENDED else 0, 0, None))))
                self.held.append(("key", k))
        self.let_go()

    def let_go(self):
        """Releases what is held. Never asks the guard, because this is what stop needs."""
        with self.lock:
            held, self.held = self.held, []
        for kind, what in reversed(held):
            one = self._mouse(what) if kind == "mouse" else _Input(1, _Kinds(key=_Key(what, 0, 2 | (1 if what in EXTENDED else 0), 0, None)))
            user32.SendInput(1, ctypes.byref(one), ctypes.sizeof(_Input))


class Quiet:
    """The same calls as messages to the window under the place. Moves nothing, so it works on a hidden desktop."""

    def __init__(self):
        self.guard = Guard(cursor=lambda: (0, 0), down=lambda k: False)

    def _child(self, window, x, y):
        """The innermost visible part of the window at this place."""
        while True:
            inner = win32gui.ChildWindowFromPointEx(window, win32gui.ScreenToClient(window, (x, y)), 1 | 2)
            if not inner or inner == window:
                return window, win32api.MAKELONG(*(v & 0xFFFF for v in win32gui.ScreenToClient(window, (x, y))))
            window = inner

    def _post(self, window, x, y, *messages):
        self.guard.check()
        there, at = self._child(window, x, y)
        for message, held in messages:
            win32gui.PostMessage(there, message, held, at)
            time.sleep(0.02)
        self.last = there

    def click(self, x, y, window):
        self._post(window, x, y, (0x200, 0), (0x201, 1), (0x202, 0))

    def right(self, x, y, window):
        self._post(window, x, y, (0x200, 0), (0x204, 2), (0x205, 0))

    def double(self, x, y, window):
        self._post(window, x, y, (0x201, 1), (0x202, 0), (0x203, 1), (0x202, 0))

    def drag(self, x, y, to_x, to_y, window):
        self.guard.check()
        there, at = self._child(window, x, y)
        win32gui.PostMessage(there, 0x201, 1, at)
        for n in range(1, 9):
            place = win32gui.ScreenToClient(there, (x + (to_x - x) * n // 8, y + (to_y - y) * n // 8))
            win32gui.PostMessage(there, 0x200, 1, win32api.MAKELONG(place[0] & 0xFFFF, place[1] & 0xFFFF))
            time.sleep(0.02)
        win32gui.PostMessage(there, 0x202, 0, win32api.MAKELONG(place[0] & 0xFFFF, place[1] & 0xFFFF))

    def scroll(self, x, y, notches, window):
        self.guard.check()
        there, _ = self._child(window, x, y)
        for _ in range(abs(notches)):
            win32gui.PostMessage(there, 0x20A, ((120 if notches > 0 else -120) & 0xFFFF) << 16, win32api.MAKELONG(x & 0xFFFF, y & 0xFFFF))

    def _focus(self, window):
        class Info(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), *((n, wintypes.HWND) for n in ("active", "focus", "capture", "menu", "move", "caret")), ("place", wintypes.RECT)]
        info = Info(ctypes.sizeof(Info))
        user32.GetGUIThreadInfo(user32.GetWindowThreadProcessId(wintypes.HWND(window), None), ctypes.byref(info))
        return info.focus or getattr(self, "last", window)

    def type(self, text, window):
        for letter in text:
            self.guard.check()
            win32gui.PostMessage(self._focus(window), 0x102, ord(letter), 0)

    def press(self, words, window):
        there, numbers = self._focus(window), keys(words)
        if numbers == keys("ctrl+a"):  # a message can't hold ctrl down, and the field would get the letter a
            win32gui.PostMessage(there, 0xB1, 0, -1)
            return
        for k in numbers:
            win32gui.PostMessage(there, 0x100, k, 1)
        for k in reversed(numbers):
            win32gui.PostMessage(there, 0x101, k, 0xC0000001 - (1 << 32))

    def let_go(self):
        pass
