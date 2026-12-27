"""Installed programs and their windows. Only runs on Windows."""
import ctypes
import json
import os
import re
import subprocess
import time

import pywintypes
import win32api
import win32con
import win32gui
import win32process

from . import matching

NO_WINDOW = 0x08000000
# Name and AppID of everything in the Start menu, and the program each shortcut starts.
LIST = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$sh = New-Object -ComObject WScript.Shell
$links = @{}
$dirs = [Environment]::GetFolderPath('CommonPrograms'), [Environment]::GetFolderPath('Programs')
Get-ChildItem $dirs -Recurse -Filter *.lnk -ErrorAction SilentlyContinue | ForEach-Object {
  $links[$_.BaseName] = $sh.CreateShortcut($_.FullName).TargetPath }
@(Get-StartApps | ForEach-Object { @{ name = $_.Name; id = $_.AppID; exe = [string]$links[$_.Name] } }) | ConvertTo-Json -Compress
"""
NOT_PROGRAMS = re.compile(r"(?<!display driver )uninstall|avinstaller|^https?:|\.(url|html?|txt|chm|pdf)$", re.I)


def installed() -> list[dict]:
    """[{name, id, exe}], exe is '' for Store apps."""
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", LIST],
                         capture_output=True, timeout=60, creationflags=NO_WINDOW, check=True).stdout
    apps = json.loads(out.decode("utf-8"))
    apps = apps if isinstance(apps, list) else [apps]
    apps = [a for a in apps if not (NOT_PROGRAMS.search(a["name"]) or NOT_PROGRAMS.search(a["id"]))]
    pad = os.path.join(os.environ["SystemRoot"], "System32", "notepad.exe")  # always there, but not always in the Start menu
    if os.path.exists(pad) and not any(a["name"].casefold() in ("notepad", "notisblokk") for a in apps):
        apps.append({"name": "Notepad", "id": pad, "exe": pad})
    return apps


def start(app: dict) -> None:
    """By AppID, which is what a click in the Start menu does. The id comes from Windows, never from speech."""
    if app["id"] == app["exe"]:  # Notepad, added above
        os.startfile(app["exe"])
        return
    os.startfile(f"shell:AppsFolder\\{app['id']}")


def windows_of(app: dict) -> list[int]:
    """The app's normal windows, front one first."""
    found = []

    def look(window, _):
        title = win32gui.GetWindowText(window)
        if (win32gui.IsWindowVisible(window) and title and not win32gui.GetWindow(window, win32con.GW_OWNER)
                and not win32gui.GetWindowLong(window, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW
                and matching.belongs(app, title, program_of(window))):
            found.append(window)
        return True

    win32gui.EnumWindows(look, None)
    return found


def title(window: int) -> str:
    """The window's title."""
    return win32gui.GetWindowText(window)


def launch(path: str, arguments: list[str]) -> None:
    """A list of arguments, never one line, so nothing in them can become a command."""
    subprocess.Popen([path, *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)


def browse(address: str) -> None:
    """Opens a web address in the browser Windows uses. Nothing else than http and https gets through."""
    if not address.startswith(("https://", "http://")) or any(c in address for c in " \r\n\t\"<>"):
        raise ValueError("Only a web address can be opened this way")
    os.startfile(address)


def program_of(window: int) -> str:
    """The full path of the window's program, or empty when Windows won't say."""
    try:
        _, pid = win32process.GetWindowThreadProcessId(window)
        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        try:
            return win32process.GetModuleFileNameEx(handle, 0)
        finally:
            handle.Close()
    except pywintypes.error:
        return ""


def to_front(window: int) -> bool:
    """Restores a window and brings it to the front. False if it isn't in front within a second."""
    if win32gui.IsIconic(window):
        win32gui.ShowWindow(window, win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(window)
    except pywintypes.error:
        # Windows only lets the front program do this. Being attached to its input counts as that.
        front = win32gui.GetForegroundWindow()
        theirs = win32process.GetWindowThreadProcessId(front)[0] if front else 0
        ours = win32api.GetCurrentThreadId()
        try:
            if theirs and theirs != ours:
                win32process.AttachThreadInput(ours, theirs, True)
            win32gui.BringWindowToTop(window)
            win32gui.SetForegroundWindow(window)
        except pywintypes.error:
            pass
        finally:
            if theirs and theirs != ours:
                try:
                    win32process.AttachThreadInput(ours, theirs, False)
                except pywintypes.error:
                    pass
    return wait_for(lambda: win32gui.GetForegroundWindow() == window, 1)


FILLS_THE_SCREEN = {"zen.exe", "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "vlc.exe", "obs64.exe", "spotify.exe",
                    "liner.exe", "explorer.exe", "pythonw.exe", "python.exe", "powerpnt.exe", "applicationframehost.exe"}


def game_on() -> bool:
    """Something fills the whole screen that isn't a video, the desktop or this app."""
    state = ctypes.c_int()
    if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
        return False
    if state.value == 3:  # it has the graphics card to itself
        return True
    return state.value == 2 and os.path.basename(program_of(win32gui.GetForegroundWindow())).lower() not in FILLS_THE_SCREEN | {""}


def in_a_call() -> bool:
    """Whether a program uses the microphone now, as Windows writes it down. Not Corvus itself, which listens only when it is asked to."""
    import winreg
    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"

    def running():
        found = []
        win32gui.EnumWindows(lambda w, _: found.append(w) or True, None)
        return {os.path.basename(program_of(w)).lower() for w in found}

    def using(path):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            names = [winreg.EnumKey(key, n) for n in range(winreg.QueryInfoKey(key)[0])]
        for name in names:
            if name == "NonPackaged":
                if using(f"{path}\\{name}"):
                    return True
            elif "python" not in name.lower() and "corvigilium" not in name.lower():
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{path}\\{name}") as key:
                        begun = winreg.QueryValueEx(key, "LastUsedTimeStart")[0] / 1e7 - 11644473600
                        if winreg.QueryValueEx(key, "LastUsedTimeStop")[0] or time.time() - begun > 12 * 3600:  # Windows leaves old marks standing for months
                            continue
                    if "#" not in name or name.rsplit("#", 1)[-1].lower() in running():
                        return True
                except OSError:
                    continue
        return False
    try:
        return using(base)
    except OSError:
        return False


def fills_the_screen() -> bool:
    """A film, a presentation or a game over the whole screen."""
    state = ctypes.c_int()
    return ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value in (2, 3, 4)


def ask_to_close(window: int) -> None:
    """The same as pressing the X. The program can still ask about unsaved work."""
    win32gui.PostMessage(window, win32con.WM_CLOSE, 0, 0)


def exists(window: int) -> bool:
    """Whether the window is still there and visible."""
    return bool(win32gui.IsWindow(window) and win32gui.IsWindowVisible(window))


def wait_for(test, seconds: float) -> bool:
    """Calls `test` until it is true or `seconds` have passed. False if it never was true."""
    end = time.monotonic() + seconds
    while True:
        if test():
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.1)


def graphics_gb() -> float:
    """The memory of the biggest graphics card, as its driver wrote it down."""
    import winreg
    place, sizes = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}", []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, place) as cards:
        for n in range(winreg.QueryInfoKey(cards)[0]):
            try:
                with winreg.OpenKey(cards, winreg.EnumKey(cards, n)) as card:
                    size = winreg.QueryValueEx(card, "HardwareInformation.qwMemorySize")[0]
                    sizes.append(size if isinstance(size, int) else int.from_bytes(size, "little"))
            except OSError:
                continue  # not a card, or closed to us
    return round(max(sizes) / 1e9, 1)
