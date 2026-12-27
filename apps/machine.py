"""The PC itself: sound, windows, folders, files, screenshots, typing, lock and sleep. Only runs on Windows.

Nothing here decides anything. apps/pc.py asks for these, after the guard.
"""
import ctypes
import os
import shutil
import subprocess
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

import psutil
import win32api
import win32clipboard
import win32con
import win32gui
import win32process
from win32com.shell import shell, shellcon

from .windows import NO_WINDOW, program_of

user32 = ctypes.WinDLL("user32", use_last_error=True)
FOLDERS = {"desktop": shellcon.CSIDL_DESKTOPDIRECTORY, "documents": shellcon.CSIDL_PERSONAL, "pictures": shellcon.CSIDL_MYPICTURES,
           "music": shellcon.CSIDL_MYMUSIC, "videos": shellcon.CSIDL_MYVIDEO, "home": shellcon.CSIDL_PROFILE}
PRIVATE = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")  # how password managers mark what they copy


# --- sound ------------------------------------------------------------------

def _speakers():
    import comtypes
    from pycaw.pycaw import AudioUtilities
    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    except OSError:
        pass  # this thread has been set up already, in its own way
    return AudioUtilities.GetSpeakers().EndpointVolume


def volume() -> tuple[int, bool]:
    """The speakers' volume in percent, and whether they are muted."""
    s = _speakers()
    return round(s.GetMasterVolumeLevelScalar() * 100), bool(s.GetMute())


def set_volume(percent: int) -> None:
    """Sets the volume in percent, kept within 0 to 100."""
    _speakers().SetMasterVolumeLevelScalar(max(0, min(100, percent)) / 100, None)


def mute(on: bool) -> None:
    """Mutes or unmutes the speakers."""
    _speakers().SetMute(int(on), None)


def app_sound(files: set[str], level: int | None = None, quiet: bool | None = None) -> tuple[int, bool] | None:
    """The sound of the programs with these file names. None when none of them has any."""
    from pycaw.pycaw import AudioUtilities
    _speakers()  # sets this thread up
    mine = [s.SimpleAudioVolume for s in AudioUtilities.GetAllSessions() if s.Process and s.Process.name().lower() in files]
    for v in mine:
        if level is not None:
            v.SetMasterVolume(level / 100, None)
        if quiet is not None:
            v.SetMute(int(quiet), None)
    return (round(mine[0].GetMasterVolume() * 100), bool(mine[0].GetMute())) if mine else None


# --- the screen's light and the look of Windows ------------------------------

class _Monitor(ctypes.Structure):
    _fields_ = [("handle", wintypes.HANDLE), ("name", wintypes.WCHAR * 128)]


def _monitors(work):
    """Calls work(handle) for each screen that listens to the PC (DDC/CI). Returns what they gave."""
    dxva = ctypes.WinDLL("dxva2")
    out = []
    for screen, _, _ in win32api.EnumDisplayMonitors():
        count = wintypes.DWORD()
        if not dxva.GetNumberOfPhysicalMonitorsFromHMONITOR(wintypes.HANDLE(int(screen)), ctypes.byref(count)) or not count.value:
            continue
        found = (_Monitor * count.value)()
        if not dxva.GetPhysicalMonitorsFromHMONITOR(wintypes.HANDLE(int(screen)), count, found):
            continue
        try:
            out += [work(dxva, wintypes.HANDLE(f.handle)) for f in found]
        finally:
            dxva.DestroyPhysicalMonitors(count, found)
    return [x for x in out if x is not None]


def _light(dxva, handle):
    low, now, high = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
    if dxva.GetMonitorBrightness(handle, ctypes.byref(low), ctypes.byref(now), ctypes.byref(high)) and high.value > low.value:
        return low.value, now.value, high.value
    return None


def brightness() -> int | None:
    """The first monitor's brightness in percent, or None when none can be read."""
    seen = _monitors(_light)
    return round(100 * (seen[0][1] - seen[0][0]) / (seen[0][2] - seen[0][0])) if seen else None


def set_brightness(percent: int) -> None:
    """Sets the brightness in percent on every monitor that allows it."""
    def work(dxva, handle):
        now = _light(dxva, handle)
        if now:
            dxva.SetMonitorBrightness(handle, wintypes.DWORD(round(now[0] + (now[2] - now[0]) * percent / 100)))
    _monitors(work)


def dark(on: bool) -> bool:
    """Turns Windows' dark mode on or off. Always returns True."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", 0, winreg.KEY_SET_VALUE) as key:
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(not on))
    user32.SendMessageTimeoutW(0xFFFF, win32con.WM_SETTINGCHANGE, 0, "ImmersiveColorSet", 2, 500, None)
    return True


def online() -> bool:
    """Whether Windows says there is a connection to the internet."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    return bool(win32com.client.Dispatch("{DCB00C01-570F-4A9B-8D69-199FDBA5723B}").IsConnectedToInternet)


# --- windows ----------------------------------------------------------------

def windows() -> list[int]:
    """Normal windows that aren't ours, the front one first. One that always lies on top, such as a music program's small sign, comes after the others unless it is in use."""
    found, ours = [], os.getpid()

    def look(w, _):
        if (win32gui.IsWindowVisible(w) and win32gui.GetWindowText(w) and not win32gui.GetWindow(w, win32con.GW_OWNER)
                and not win32gui.GetWindowLong(w, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW
                and win32process.GetWindowThreadProcessId(w)[1] != ours and not _hidden(w)
                and win32gui.GetClassName(w) not in ("Progman", "WorkerW", "Shell_TrayWnd")):
            found.append(w)
        return True
    win32gui.EnumWindows(look, None)
    front = win32gui.GetForegroundWindow()
    return sorted(found, key=lambda w: w != front and bool(win32gui.GetWindowLong(w, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST))


def _hidden(window) -> bool:
    """Store apps that sleep keep a window that nobody can see."""
    cloaked = ctypes.c_int()
    ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(wintypes.HWND(window), 14, ctypes.byref(cloaked), 4)
    return bool(cloaked.value)


def program(window: int) -> str:
    """The file name of the window's program in lower case, such as zen.exe, or empty if unknown."""
    return os.path.basename(program_of(window)).lower()


def state(window: int) -> str:
    """"minimized", "maximized" or "normal"."""
    return {win32con.SW_SHOWMINIMIZED: "minimized", win32con.SW_SHOWMAXIMIZED: "maximized"}.get(win32gui.GetWindowPlacement(window)[1], "normal")


def arrange(window: int, how: str) -> None:
    """Sets a window's state, or puts it on a half or the next screen. ValueError for "next screen" with only one."""
    if how in ("minimized", "maximized", "normal"):
        win32gui.ShowWindow(window, {"minimized": win32con.SW_MINIMIZE, "maximized": win32con.SW_MAXIMIZE, "normal": win32con.SW_RESTORE}[how])
        return
    screens = [win32api.GetMonitorInfo(m[0])["Work"] for m in win32api.EnumDisplayMonitors()]
    now = win32api.GetMonitorInfo(win32api.MonitorFromWindow(window, win32con.MONITOR_DEFAULTTONEAREST))["Work"]
    was = state(window)
    if was != "normal":
        win32gui.ShowWindow(window, win32con.SW_RESTORE)
    left, top, right, bottom = now
    if how == "next screen":
        if len(screens) < 2:
            raise ValueError("There is only one screen")
        x, y, x2, y2 = win32gui.GetWindowRect(window)
        to = screens[(screens.index(now) + 1) % len(screens)]
        wide, high = min(x2 - x, to[2] - to[0]), min(y2 - y, to[3] - to[1])
        place = (to[0] + max(0, min(x - left, to[2] - to[0] - wide)), to[1] + max(0, min(y - top, to[3] - to[1] - high)), wide, high)
    else:
        half = (right - left) // 2
        place = (left if how == "left" else left + half, top, half, bottom - top)
    win32gui.SetWindowPos(window, 0, *place, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    if how == "next screen" and was == "maximized":
        win32gui.ShowWindow(window, win32con.SW_MAXIMIZE)


def place(window: int) -> list:
    """Where it is and how, so that `put` can bring it back, also from another day."""
    return [state(window), *win32gui.GetWindowPlacement(window)[4]]


def put(window: int, where: list) -> None:
    """Puts a window back as `where` from place() says, without giving it the focus."""
    how, *rect = where
    flags, _, low, high, _ = win32gui.GetWindowPlacement(window)
    show = {"minimized": win32con.SW_SHOWMINNOACTIVE, "maximized": win32con.SW_SHOWMAXIMIZED}.get(how, win32con.SW_SHOWNOACTIVATE)
    win32gui.SetWindowPlacement(window, (flags, show, low, high, tuple(rect)))  # Windows moves it back onto a screen that is there


_still_set = -9.0


def still(on: bool | None = None) -> bool:
    """Do Not Disturb: reads it, or sets it and reads it again. Windows has no public way, so this uses the object that its own
    Settings page uses. If it is gone after an update, the answer is only False."""
    global _still_set
    ole, there = ctypes.WinDLL("ole32"), ctypes.c_void_p()

    def number(text):
        n = (ctypes.c_ubyte * 16)()
        ole.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(n))
        return n
    import pythoncom
    pythoncom.CoInitialize()
    if ole.CoCreateInstance(number("{f53321fa-34f8-4b7f-b9a3-361877cb94cf}"), None, 4, number("{6bff4732-81ec-4ffb-ae67-b6c1bc29631f}"), ctypes.byref(there)) or not there:
        return False
    calls = ctypes.cast(ctypes.cast(there, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    get = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(calls[3])
    put_ = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_wchar_p)(calls[4])
    try:
        if on is not None:
            time.sleep(max(0, _still_set + 2 - time.monotonic()))  # two changes within a second end in the wrong order
            _still_set = time.monotonic()
            put_(there, f"Microsoft.QuietHoursProfile.{'PriorityOnly' if on else 'Unrestricted'}")
        words = ctypes.c_void_p()
        if get(there, ctypes.byref(words)) or not words:
            return False
        now = ctypes.wstring_at(words)
        ole.CoTaskMemFree(words)
        return not now.endswith("Unrestricted")
    finally:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(calls[2])(there)


def screen_of(window: int) -> tuple:
    """(left, top, right, bottom) of the screen nearest to the window."""
    return win32api.GetMonitorInfo(win32api.MonitorFromWindow(window, win32con.MONITOR_DEFAULTTONEAREST))["Monitor"]


def middle(window: int) -> float:
    """Where its middle is on the screen, from 0 at the left to 1."""
    x, _, x2, _ = win32gui.GetWindowRect(window)
    left, _, right, _ = screen_of(window)
    return ((x + x2) / 2 - left) / (right - left)


# --- the PC -----------------------------------------------------------------

def lock() -> bool:
    """Locks the PC. False if Windows refused."""
    return bool(user32.LockWorkStation())


def sleep() -> None:
    """Puts the PC to sleep."""
    ctypes.WinDLL("powrprof").SetSuspendState(0, 0, 0)


def screen_off() -> None:
    """Turns the screens off until the mouse or a key is used."""
    user32.SendNotifyMessageW(0xFFFF, win32con.WM_SYSCOMMAND, 0xF170, 2)


def shut_down(restart: bool) -> None:
    """Without force, so a program with unsaved work can stop it."""
    subprocess.Popen(["shutdown.exe", "/r" if restart else "/s", "/t", "0"], creationflags=NO_WINDOW)


def health() -> dict:
    """Disk, memory, processor, battery, hours since start, and the three programs that use the most memory."""
    disk, memory = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\"), psutil.virtual_memory()
    use: dict[str, int] = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        if p.info["memory_info"]:
            use[p.info["name"]] = use.get(p.info["name"], 0) + p.info["memory_info"].rss
    battery = psutil.sensors_battery()
    return {"free_gb": disk.free / 1e9, "disk_gb": disk.total / 1e9, "memory": memory.percent, "cpu": psutil.cpu_percent(0.5),
            "most": sorted(use, key=use.get, reverse=True)[:3], "hours": (time.time() - psutil.boot_time()) / 3600,
            "battery": round(battery.percent) if battery else None}


# --- folders and files ------------------------------------------------------

def folders() -> dict[str, Path]:
    """Where Windows keeps them, also when OneDrive has moved them."""
    found = {name: Path(shell.SHGetFolderPath(0, number, None, 0)) for name, number in FOLDERS.items()}
    try:
        found["downloads"] = Path(shell.SHGetKnownFolderPath("{374DE290-123F-4565-9164-39C4925E467B}", 0, 0))
    except Exception:
        found["downloads"] = found["home"] / "Downloads"
    return found


def open_path(path: Path) -> None:
    """Opens a file or folder as a double click would, so a program file is run."""
    os.startfile(str(path))


def open_address(address: str) -> None:
    """Only for the fixed addresses in apps/pc.py: ms-settings pages and the Recycle Bin."""
    os.startfile(address)


def show_in_folder(path: Path) -> None:
    """Opens Explorer with the file selected."""
    subprocess.Popen(f'explorer.exe /select,"{path}"')  # a Windows file name can't hold a quote, and there is no shell


def search(words: list[str], under: Path) -> list[Path]:
    """By name in Windows' own index, newest first. `words` hold only letters and digits."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    base = win32com.client.Dispatch("ADODB.Connection")
    base.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
    try:
        where = " AND ".join(f"System.FileName LIKE '%{w}%'" for w in words)
        place = str(under).replace("\\", "/").replace("'", "''")
        rows = win32com.client.Dispatch("ADODB.Recordset")
        rows.Open(f"SELECT TOP 40 System.ItemUrl FROM SystemIndex WHERE SCOPE='file:{place}' AND {where} ORDER BY System.DateModified DESC", base)
        found = []
        while not rows.EOF:
            url = rows.Fields.Item(0).Value or ""  # the real path; ItemPathDisplay says Documents where the folder is Dokumenter
            if url.startswith("file:"):
                found.append(Path(url[5:].lstrip("/")))
            rows.MoveNext()
        return found
    finally:
        base.Close()


# --- the screen -------------------------------------------------------------

def picture() -> bytes:
    """Everything on all screens, as PNG. It is only kept if the caller saves it."""
    import clr
    clr.AddReference("System.Drawing")
    clr.AddReference("System.Windows.Forms")
    from System.Drawing import Bitmap, Graphics
    from System.Drawing.Imaging import ImageFormat
    from System.Windows.Forms import SystemInformation
    all_ = SystemInformation.VirtualScreen
    image = Bitmap(all_.Width, all_.Height)
    pen = Graphics.FromImage(image)
    number, name = tempfile.mkstemp(suffix=".png")
    os.close(number)
    try:
        pen.CopyFromScreen(all_.Left, all_.Top, 0, 0, image.Size)
        image.Save(name, ImageFormat.Png)
        return Path(name).read_bytes()
    finally:
        pen.Dispose()
        image.Dispose()
        os.unlink(name)


# --- typing and the clipboard -----------------------------------------------

def writable() -> bool:
    """The place where the cursor is takes text and isn't a password field. Unknown counts as no."""
    from .buttons import focus_takes_text
    return focus_takes_text()


class _Key(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_void_p)]


class _Mouse(ctypes.Structure):  # only here because the largest kind decides the size
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_void_p)]


class _Kinds(ctypes.Union):
    _fields_ = [("key", _Key), ("mouse", _Mouse)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("it", _Kinds)]


def write(text: str) -> bool:
    """Letters, never as key names, so nothing in the text can become a shortcut."""
    units = text.encode("utf-16-le")
    events = []
    for i in range(0, len(units), 2):
        code = int.from_bytes(units[i:i + 2], "little")
        events += [_Input(1, _Kinds(key=_Key(0, code, 4, 0, None))), _Input(1, _Kinds(key=_Key(0, code, 6, 0, None)))]
    return user32.SendInput(len(events), (_Input * len(events))(*events), ctypes.sizeof(_Input)) == len(events)


def shortcut(*keys: int) -> None:
    """Presses these virtual keys together and lets them go."""
    for k in keys:
        win32api.keybd_event(k, 0, 0, 0)
    for k in reversed(keys):
        win32api.keybd_event(k, 0, win32con.KEYEVENTF_KEYUP, 0)


def clipboard() -> str | None:
    """"" when it is empty, and None when it isn't text or a password manager put it there."""
    win32clipboard.OpenClipboard()
    try:
        if not win32clipboard.CountClipboardFormats():
            return ""
        if any(win32clipboard.IsClipboardFormatAvailable(win32clipboard.RegisterClipboardFormat(p)) for p in PRIVATE):
            return None
        if not win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return None
        return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()


def copy(text: str) -> None:
    """Puts text on the clipboard, in place of what was there."""
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


def empty_bin() -> None:
    """Empties the Recycle Bin without asking. It can't be undone."""
    shell.SHEmptyRecycleBin(0, None, shellcon.SHERB_NOCONFIRMATION | shellcon.SHERB_NOPROGRESSUI | shellcon.SHERB_NOSOUND)


# --- what Task Manager and Settings show --------------------------------------

def processes() -> list[tuple[str, int]]:
    """(file name, MB in use) for each program, all its parts together, the biggest first."""
    seen: dict[str, int] = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        if p.info["name"] and p.info["memory_info"]:
            seen[p.info["name"]] = seen.get(p.info["name"], 0) + p.info["memory_info"].rss
    return sorted(((n, round(b / 1048576)) for n, b in seen.items()), key=lambda x: -x[1])


def with_windows(command: str | None = None, on: bool | None = None) -> bool:
    """Whether Corvigilium starts with Windows, as this user's own entry. Turned off in Windows' Settings counts as off."""
    import winreg
    run, off = r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
    if on is not None:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, run) as key:
            if on:
                winreg.SetValueEx(key, "Corvigilium", 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, "Corvigilium")
                except OSError:
                    pass
        if on:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, off, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, "Corvigilium")
            except OSError:
                pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run) as key:
            winreg.QueryValueEx(key, "Corvigilium")
    except OSError:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, off) as key:
            return not winreg.QueryValueEx(key, "Corvigilium")[0][0] & 1
    except OSError:
        return True


def startup() -> list[str]:
    """What starts with Windows, less what is turned off in Task Manager."""
    import winreg
    run, off = r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
    names = []

    def values(root, path):
        try:
            with winreg.OpenKey(root, path) as key:
                return [winreg.EnumValue(key, n)[:2] for n in range(winreg.QueryInfoKey(key)[1])]
        except OSError:
            return []
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        stopped = {n for part in ("Run", "Run32", "StartupFolder") for n, v in values(root, f"{off}\\{part}") if isinstance(v, bytes) and v and v[0] & 1}
        names += [n for n, _ in values(root, run) if n not in stopped]
        folder = shell.SHGetFolderPath(0, shellcon.CSIDL_STARTUP if root == winreg.HKEY_CURRENT_USER else shellcon.CSIDL_COMMON_STARTUP, None, 0)
        names += [f.stem for f in Path(folder).glob("*") if f.suffix.lower() != ".ini" and f.name not in stopped]
    return list(dict.fromkeys(names))


def disks() -> list[tuple[str, int, int]]:
    """(drive, GB free, GB in all)."""
    out = []
    for d in psutil.disk_partitions():
        try:
            u = psutil.disk_usage(d.mountpoint)
            out.append((d.mountpoint.rstrip("\\"), round(u.free / 1e9), round(u.total / 1e9)))
        except OSError:
            continue
    return out


def memory() -> tuple[float, float]:
    """The memory in use and in all, in GB."""
    m = psutil.virtual_memory()
    return round((m.total - m.available) / 1073741824, 1), round(m.total / 1073741824, 1)
