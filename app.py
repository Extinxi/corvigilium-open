"""Opens Corvigilium. Closing the window hides it, and Quit is in the menu by the clock.

    python app.py [--background] [--plain]
    python app.py --after NUMBER          waits until that copy of the app has ended first
    python app.py --check REPORT.json    opens it hidden with the data in CORVIGILIUM_DATA, tries it and ends

It must never open a port, load anything from the internet, or run twice. The parts about the
window and coming back are from an earlier app by the same author.
"""
import json
import os
import sys

if __name__ == "__main__" and "--check" not in sys.argv and not os.environ.get("CORVIGILIUM_KEPT"):
    import keeper  # this copy only waits, and starts the app again if it ends by a fault
    sys.exit(keeper.main(sys.argv[1:]))

import ctypes
import hashlib
import json
import subprocess
import threading
import time
from contextlib import suppress
from pathlib import Path

from core import better, db, engine, paths, record, starter
from ui.bridge import Bridge

TITLE = "Corvigilium"
NAME = "Corvigilium.App"  # the same as on the shortcut, see tools/shortcut.py
START = f'"{Path(sys.prefix) / "Scripts" / "pythonw.exe"}" "{Path(__file__).resolve()}" --background'
PAGES = {"dots": Path(__file__).resolve().parent / "ui/page/index.html", "plain": Path(__file__).resolve().parent / "ui/index.html"}


class ComeBack:
    """A named event of Windows: a second start sets it, and the open copy shows its window."""

    def __init__(self):
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel32.CreateEventW.restype = ctypes.c_void_p
        self.kernel32.WaitForSingleObject.restype = ctypes.c_uint32
        name = hashlib.sha256(os.path.normcase(paths.data_dir()).encode()).hexdigest()[:16]
        self.handle = ctypes.c_void_p(self.kernel32.CreateEventW(None, False, False, f"Local\\CorvigiliumComeBack-{name}"))

    def set(self):
        ctypes.WinDLL("user32").AllowSetForegroundWindow(ctypes.c_uint32(0xFFFFFFFF))
        self.kernel32.SetEvent(self.handle)

    def on(self, action):
        def wait():
            while self.kernel32.WaitForSingleObject(self.handle, 0xFFFFFFFF) == 0:
                with suppress(Exception):
                    action()
        threading.Thread(target=wait, daemon=True).start()


class Small:
    """A small window over any program, for asking about what is in front. Ctrl+Alt+C shows and hides it."""
    KEYS = 0x1 | 0x2 | 0x4000, 0x43  # Alt, Ctrl, not again while held; C

    def __init__(self, bridge):
        import webview
        self.window = webview.create_window("Corvus", (PAGES["dots"].parent / "small.html").as_uri(), js_api=bridge, width=560, height=300, hidden=True,
                                            frameless=True, easy_drag=False, on_top=True, text_select=True, background_color="#0a0a0c")
        self.bridge, self.ended = bridge, False
        self.there, self.thread, self.problem = False, 0, ""
        self.window.events.closing += self._hide_instead

    def show(self, on=True):
        def work():
            from System.Drawing import Point
            from System.Windows.Forms import Cursor, Screen as Screens
            form = self.window.native
            if not on:
                form.Hide()
                return
            area = Screens.FromPoint(Cursor.Position).WorkingArea
            form.ShowInTaskbar = False
            form.Location = Point(area.Left + (area.Width - form.Width) // 2, area.Bottom - form.Height - 60)
            form.Show()
            form.Activate()
            threading.Thread(target=lambda: self.window.evaluate_js("opened()"), daemon=True).start()
        self.there = on
        self._post(work)

    def _post(self, work):
        from System import Func, Type

        def safely():
            with suppress(Exception):
                work()
        with suppress(Exception):
            self.window.native.BeginInvoke(Func[Type](safely))

    def listen(self):
        """Windows tells when the shortcut is pressed. No other key is seen."""
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        self.thread = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        if not user32.RegisterHotKey(None, 1, *self.KEYS):
            self.problem = "Another program uses Ctrl+Alt+C, so the small window can't be opened with it"
            self.bridge._notify(self.problem)
            return
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == 0x312:
                self.show(not self.there)
        user32.UnregisterHotKey(None, 1)

    def _hide_instead(self):
        """Alt+F4 hides it. Closed for good, the shortcut would do nothing until the next start."""
        if self.ended:
            return True
        self.show(False)
        return False

    def end(self):
        self.ended = True
        if self.thread:
            ctypes.WinDLL("user32").PostThreadMessageW(self.thread, 0x12, 0, 0)
        with suppress(Exception):
            self.window.destroy()


class CodeWindow:
    """The code workspace. The window, its page and the terminal are only made when it is opened, and gone when it is closed."""

    def __init__(self, bridge, hidden=False):
        self.bridge, self.hidden, self.window, self.lock = bridge, hidden, None, threading.Lock()

    def open(self, terminal=False):
        import webview
        with self.lock:
            if not self.window:
                self.window = webview.create_window("Corvigilium code", (PAGES["dots"].parent / "code/index.html").as_uri() + "#terminal" * terminal, js_api=self.bridge, width=1320, height=860, hidden=self.hidden,
                                                    min_size=(760, 480), text_select=True, background_color="#070708")
                self.window.events.closing += self.closing
                self.window.events.closed += self.closed
                self.window.events.shown += self.dress
                return
        self._post(self.front)
        if terminal:
            with suppress(Exception):
                self.window.evaluate_js("openTerminal()")

    def front(self):
        from System.Windows.Forms import FormWindowState
        form = self.window.native
        form.Show()
        if form.WindowState == FormWindowState.Minimized:
            form.WindowState = FormWindowState.Normal
        form.Activate()

    def dress(self):
        def work():
            from System.Drawing import Icon

            from ui.tray import ICON
            form = self.window.native
            form.Icon = Icon(str(ICON))
            for attribute, value in ((20, 1), (35, 0x080707), (36, 0xF2EEEC), (34, 0x282323)):
                colour = ctypes.c_int(value)
                ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(ctypes.c_void_p(form.Handle.ToInt64()), attribute, ctypes.byref(colour), 4)
        self._post(work)

    def _post(self, work):
        from System import Func, Type

        def safely():
            with suppress(Exception):
                work()
        with suppress(Exception):
            self.window.native.BeginInvoke(Func[Type](safely))

    def closing(self):
        """With something unsaved it is only hidden, and is there again when it is opened."""
        if self.bridge.unsaved_files:
            self._post(lambda: self.window.native.Hide())
            return False

    def closed(self):
        self.window = None
        self.bridge.end()

    def end(self):
        self.bridge.unsaved_files = 0
        with suppress(Exception):
            self.window.destroy()


class Screen:
    """The window and the icon. A form may only be used on its own thread, so work is queued there."""

    def __init__(self):
        self.window = self.form = self.tray = self.small = self.code_window = None
        self.quitting, self.code = False, 0

    def attach(self):
        from System.Windows.Forms import CloseReason

        from ui.tray import Tray
        self.form = self.window.native

        def closing(sender, args):
            # Only Quit and Windows itself end the app. The X, and "close Corvigilium", hide it.
            # A program that asks the window to close is called TaskManagerClosing too, so that one hides as well.
            if args.CloseReason != CloseReason.WindowsShutDown and not self.quitting and self.tray:
                args.Cancel = True
                self.form.Hide()
            else:
                self.remove_icon()

        self.form.FormClosing += closing
        with suppress(Exception):
            self.dress()
        with suppress(Exception):
            self.form.webview.CoreWebView2InitializationCompleted += lambda sender, args: self.bare()
        with suppress(Exception):
            self.name_window()
        with suppress(Exception):  # without an icon the app works, but then closing really closes
            self.tray = Tray(self.show, self.quit_safely)

    def dress(self):
        """Our own icon, and a title bar as dark as the page instead of Windows' accent colour."""
        from System.Drawing import Icon

        from ui.tray import ICON
        self.form.Icon = Icon(str(ICON))
        for attribute, value in ((20, 1), (35, 0x060505), (36, 0x958D8D), (34, 0x282323)):  # dark, bar, text, edge (0xBBGGRR)
            colour = ctypes.c_int(value)
            ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(ctypes.c_void_p(self.form.Handle.ToInt64()), attribute, ctypes.byref(colour), 4)

    def bare(self):
        """No title bar. The top of the page moves the window instead, and the page has the three buttons.

        The edge that resizes and snaps stays. If the page can't move the window here, the title bar stays too."""
        with suppress(Exception):
            self.form.webview.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
            user32, handle = ctypes.WinDLL("user32"), ctypes.c_void_p(self.form.Handle.ToInt64())
            style = user32.GetWindowLongW(handle, -16)
            user32.SetWindowLongW(handle, -16, style & ~0x00C00000 | 0x00040000)  # without WS_CAPTION, with WS_THICKFRAME
            user32.SetWindowPos(handle, None, 0, 0, 0, 0, 0x37)  # draw the frame again: not moved, sized, raised or activated
            self.keep_size()

    def keep_size(self):
        """Windows Forms still counts with the title bar, and makes the window taller each time it comes back. This puts the size right."""
        from System.Windows.Forms import FormWindowState
        now = {"state": self.form.WindowState, "size": self.form.Size, "fixing": False}

        def put_back():
            self.form.Size = now["size"]
            now["fixing"] = False

        def changed(sender, args):
            state, was = self.form.WindowState, now["state"]
            now["state"] = state
            if state != FormWindowState.Normal or now["fixing"]:
                return
            if was != FormWindowState.Normal:
                now["fixing"] = True
                self.post(put_back)
            else:
                now["size"] = self.form.Size

        self.form.Resize += changed

    def do(self, what):
        def work():
            from System.Windows.Forms import FormWindowState
            if what == "close":
                self.form.Close()  # hides it, see closing() above
            elif what == "min":
                self.form.WindowState = FormWindowState.Minimized
            else:
                big = self.form.WindowState == FormWindowState.Maximized if what == "max" else what == "normal"
                self.form.WindowState = FormWindowState.Normal if big else FormWindowState.Maximized
        self.post(work)

    def name_window(self):
        """What the taskbar shows and starts when the app is pinned. Without it, Windows falls back to Python."""
        from win32com.propsys import propsys, pscon

        from ui.tray import ICON
        store = propsys.SHGetPropertyStoreForWindow(self.form.Handle.ToInt64(), propsys.IID_IPropertyStore)
        python = Path(sys.prefix) / "Scripts" / "pythonw.exe"
        for key, value in ((pscon.PKEY_AppUserModel_RelaunchCommand, f'"{python}" "{Path(__file__).resolve()}"'),
                           (pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, TITLE),
                           (pscon.PKEY_AppUserModel_RelaunchIconResource, f"{ICON},0"), (pscon.PKEY_AppUserModel_ID, NAME)):
            store.SetValue(key, propsys.PROPVARIANTType(value))
        store.Commit()

    def show(self):
        def work():
            from System.Windows.Forms import FormWindowState
            self.form.Show()
            if self.form.WindowState == FormWindowState.Minimized:
                ctypes.WinDLL("user32").ShowWindow(ctypes.c_void_p(self.form.Handle.ToInt64()), 9)
            self.form.Activate()
        self.post(work)

    def quit_safely(self):
        """From the sign by the clock. With unsaved files the code window comes up instead, as with Quit on the page."""
        if self.code_window and self.code_window.bridge.unsaved_files:
            return self.code_window.open()
        self.quit()

    def quit(self):
        self.quitting = True
        if self.small:  # the app only ends when both windows are gone
            self.small.end()
        if self.code_window and self.code_window.window:
            self.code_window.end()
        self.post(lambda: self.form.Close())

    def remind(self, entry):
        self.post(lambda: self.tray and self.tray.notify(entry["title"], entry["starts"][11:]))

    def remove_icon(self):
        tray, self.tray = self.tray, None
        if tray:
            with suppress(Exception):
                tray.remove()

    def post(self, work):
        from System import Func, Type

        def safely():
            with suppress(Exception):  # an error here would become a .NET error window
                work()
        with suppress(Exception):
            self.form.BeginInvoke(Func[Type](safely))


def wait_for(process):
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    handle = kernel32.OpenProcess(0x00100000, False, process)  # only the right to wait
    if handle:
        kernel32.WaitForSingleObject(ctypes.c_void_p(handle), 40_000)
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def trace():
    """When the program ends by a fault in its memory, this writes where each thread was. Only names of files and functions, no words."""
    import faulthandler
    place = paths.data_dir() / "faults.log"
    with suppress(OSError, RuntimeError):
        if place.exists() and place.stat().st_size > 300_000:
            place.write_bytes(place.read_bytes()[-100_000:])
        trace.file = place.open("a", encoding="utf-8")
        print(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')}", file=trace.file, flush=True)
        faulthandler.enable(trace.file, all_threads=True)


def main(arguments):
    checking = arguments[:1] == ["--check"]
    if arguments[:1] == ["--after"]:
        wait_for(int(arguments[1]))
    if checking and not os.environ.get("CORVIGILIUM_DATA"):
        sys.exit("Set CORVIGILIUM_DATA to a temporary folder first")
    hidden = checking or "--background" in arguments
    come_back = ComeBack()
    with suppress(OSError, AttributeError):  # its own place in the taskbar, not Python's
        ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(NAME))
    with suppress(OSError, AttributeError):  # a little before other programs, so it stays quick while the PC is busy
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass(ctypes.c_void_p(kernel32.GetCurrentProcess()), 0x8000)
    made = starter.when_missing()
    screen = Screen()
    tools = {}
    with suppress(Exception):  # without a closed box the agents work, but start no programs
        from apps.bench import Bench
        from apps.box import Box, recycle
        tools["recycle"] = recycle
        box = Box()
        bench = Bench(box.launch, box.end, box.allow)
        tools |= {"run_boxed": bench.run, "kill": bench.kill}
    with suppress(ImportError):
        from apps.windows import game_on
        tools["game"] = game_on
    with suppress(Exception):  # without it, Corvus doesn't see the window in front
        from apps import sight
        tools["sight"] = sight
    try:
        running = engine.Engine(screen.remind, **tools)
    except engine.AlreadyOpen:
        if not hidden:
            come_back.set()
        return 0
    trace()
    import webview

    from apps.run import Programs
    bridge = Bridge(Programs(), running, tools.get("recycle"))
    look = "plain" if "--plain" in arguments or bridge._setting("look") == "plain" else "dots"
    with suppress(Exception):  # without it, the list of models just doesn't say which are slow
        from apps.windows import graphics_gb
        from models import catalog
        base = db.connect()
        catalog.put(base, "graphics_gb", str(graphics_gb()))
        base.close()
    screen.window = webview.create_window(TITLE, PAGES[look].as_uri(), js_api=bridge, width=1120, height=760,
                                          min_size=(760, 520), text_select=True, hidden=hidden, background_color="#050506")

    with suppress(Exception):  # without it, the large window does the same
        screen.small = Small(bridge)
        bridge._small = screen.small.show
        bridge._bring = lambda show: (screen.show(), threading.Thread(target=lambda: screen.window.evaluate_js(f"APP.reply({json.dumps({'text': '', 'show': show})})"), daemon=True).start())

    from ui.code_bridge import CodeBridge
    screen.code_window = CodeWindow(CodeBridge(tools.get("recycle"), bridge._engine_problem), hidden=checking)
    bridge._code = screen.code_window

    def pick_file(save):
        got = screen.window.create_file_dialog(webview.FileDialog.SAVE, save_filename="Corvigilium.ics", file_types=("Calendar (*.ics)",))
        return (got if isinstance(got, str) else got[0]) if got else None
    bridge._pick_file = pick_file

    def pick_folder():
        got = screen.window.create_file_dialog(webview.FileDialog.FOLDER)
        return (got if isinstance(got, str) else got[0]) if got else None
    bridge._pick_folder = pick_folder
    bridge._starts = START

    def restart():
        if os.environ.get("CORVIGILIUM_KEPT"):  # keeper.py starts the new one
            screen.code = 42
        else:
            subprocess.Popen([str(Path(sys.prefix) / "Scripts" / "pythonw.exe"), str(Path(__file__).resolve()), "--after", str(os.getpid())],
                             cwd=str(Path(__file__).resolve().parent), close_fds=True)
        screen.quit()
    bridge._restart, bridge._quit, bridge._window = restart, screen.quit, screen.do
    bridge._notify = lambda text: screen.post(lambda: screen.tray and screen.tray.notify("Corvus", text))

    def look_for_open_door():
        from models import ollama
        try:
            if ollama.open_to_others():
                bridge._engine_problem("Ollama", PermissionError("other devices can reach it"))
                bridge._notify("Other devices on your network can use Ollama on this PC. Remove OLLAMA_HOST from Windows' environment variables, or turn off “Expose Ollama to the network” in its settings")
        except Exception as e:
            bridge._engine_problem("Ollama's door", e)
    door = threading.Timer(60, look_for_open_door)  # when Ollama has had time to start
    door.daemon = True
    door.start()

    def answer(text, part):
        r = bridge._spoken(text, part)
        if not r["ok"]:
            raise RuntimeError(r["say"])
        return r["data"]

    ended = threading.Event()
    with suppress(ImportError):
        from voice.talk import Talk, hold_key
        from core.ahead import Ahead
        bridge._corvus.ahead = Ahead(bridge._corvus)
        bridge._voice = Talk(answer, bridge._corvus.stop, ahead=bridge._corvus.ahead.begin)
        bridge._voice.mic = lambda on: screen.post(lambda: screen.tray and screen.tray.hears(on))

    def programs():  # so the first "open" doesn't wait for the list
        with suppress(Exception):
            bridge._programs.refresh()
    threading.Thread(target=programs, name="programs", daemon=True).start()

    def voices():
        voice = bridge._voice
        voice.load()
        if voice.state == "ready" and not checking:
            if bridge._setting("voice.name") == "on":
                voice.listen_for_name(True)
            hold_key(voice, lambda got: None, ended)

    def ready():
        screen.attach()
        running.start()
        if bridge._voice:
            threading.Thread(target=voices, name="voices", daemon=True).start()
        come_back.on(screen.show)
        if screen.small and not checking:
            threading.Thread(target=screen.small.listen, name="shortcut", daemon=True).start()
        if checking:
            running.voice = bridge._voice
            threading.Thread(target=check, args=(screen, running, Path(arguments[1])), daemon=True).start()
        elif hidden and not screen.tray:
            screen.show()

    def first():
        """What it was in the middle of when it last ended by a fault, and starting with Windows, which is on until it is turned off."""
        with suppress(Exception):
            base = db.connect()
            if made:
                bridge._tell_quietly(f"Hi, I'm Corvus. I made an empty vault for your notes in {made}. The note \"How this vault works\" says how it is sorted, and you can change it as you like")
            words = record.begun(base)
            if words:
                bridge._tell_quietly(words, "--fault" in arguments)
            from apps import machine
            from models import catalog
            if not checking and not os.environ.get("CORVIGILIUM_DATA") and catalog.get(base, "start.windows") is None:
                catalog.put(base, "start.windows", "on")
                machine.with_windows(START, True)
                bridge._tell_quietly("From now on I start together with Windows, only as the sign by the clock. You can turn that off in Settings")
            base.close()
    threading.Thread(target=first, name="first", daemon=True).start()

    screen.window.events.before_show += ready
    try:
        # No local server, and nothing of what the page shows is kept on disk.
        webview.start(gui="edgechromium", http_server=False, private_mode=True, debug=False)
    finally:
        ended.set()
        if bridge._voice:
            bridge._voice.listen_for_name(False)
            bridge._voice.drop()
            bridge._voice.quiet()
        running.stop()
        with suppress(Exception):
            base = db.connect()
            record.ended(base)
            better.stop()  # a model test must not go on alone
            base.close()
        bridge._close()
    return screen.code


def check(screen, running, report):
    """Does the page load, reach the parts underneath, and keep every door closed?"""
    found = {}
    try:
        end = time.monotonic() + 60
        while time.monotonic() < end and not screen.window.evaluate_js("window.isReady === true"):
            time.sleep(0.2)
        found["page"] = screen.window.evaluate_js("document.title + ' | ' + (window.isReady === true)")
        found["homes"] = screen.window.evaluate_js("typeof HUB === 'object' ? HUB.homes.filter(h => h.project).length : document.querySelectorAll('#projects button').length")
        found["page_errors"] = screen.window.evaluate_js("JSON.stringify(window.problems)")
        found["not_loaded_from_here"] = screen.window.evaluate_js(
            "JSON.stringify(performance.getEntriesByType('resource').map(r => r.name).filter(n => !n.startsWith('file:')))")
        time.sleep(3)
        found["engine_problems"] = dict(running.problems)
        found["open_doors"] = doors()
        found["icon"] = screen.tray is not None
        found["small"] = screen.small and [screen.small.window.evaluate_js("typeof opened"), screen.small.window.evaluate_js("typeof pywebview.api.front")]
        begun = time.monotonic()
        screen.code_window.open()
        while time.monotonic() < end and not (screen.code_window.window and screen.code_window.window.evaluate_js("window.isReady === true")):
            time.sleep(0.2)
        found["code"] = [round(time.monotonic() - begun, 1), screen.code_window.window.evaluate_js("document.querySelectorAll('#side .row').length + ' rows, ' + document.getElementById('state').textContent")]
        ask = screen.code_window.window.evaluate_js
        screen.code_window.open(terminal=True)
        for number, words in enumerate(("one", "two")):  # the second one after a new size
            while time.monotonic() < end and not ask("!!S.term?.done && lines(0, 40).trimEnd().endsWith('>')"):
                time.sleep(0.2)
            ask(f"wide({'true' if number else 'false'}); setTimeout(() => S.term.t.term.input('echo {words}-word\\r'), 400); 1")
            while time.monotonic() < end and ask("S.term.done.length") <= number:
                time.sleep(0.2)
        found["terminal"] = ask("JSON.stringify(S.term.done.map(c => lines(c.from.line + 1, c.to.line)))")
        screen.code_window.window.destroy()
        time.sleep(1)
        found["code_closed"] = screen.code_window.window is None
        voice = running.voice
        while voice and voice.state == "off" and not voice.problem and time.monotonic() < end:
            time.sleep(0.2)
        found["voice"] = [voice.state, voice.problem] if voice else "none"
    except Exception as e:
        found["failed"] = f"{type(e).__name__}: {e}"
    report.write_text(json.dumps(found, indent=1, ensure_ascii=False), encoding="utf-8")
    screen.quit()


def doors():
    """Listening ports of this process and everything it started."""
    ps = ("$all=Get-CimInstance Win32_Process | Select ProcessId,ParentProcessId; $mine=@(" + str(os.getpid()) + ");"
          "do{$n=$mine.Count; $mine=@($mine+($all|?{$mine -contains $_.ParentProcessId}).ProcessId|Select -Unique)}while($mine.Count -gt $n);"
          "'checked '+$mine.Count; Get-NetTCPConnection -State Listen | ?{$mine -contains $_.OwningProcess} | %{\"$($_.LocalAddress):$($_.LocalPort)\"}")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60, creationflags=0x08000000)
    return out.stdout.split("\n")[:20] if out.returncode == 0 else out.stderr[:300]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
