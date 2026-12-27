"""Starts a program inside a Windows AppContainer. Only runs on Windows.

Windows itself then refuses everything it wasn't given: other folders, other programs' memory, the
internet and this PC's own ports. It gets one working copy to write in, and may read the folder of
the program that runs. Everything it starts ends with it.
"""
import ctypes
import os
import shutil
import subprocess
import sys
import threading
from ctypes import wintypes as w
from pathlib import Path

NAME = "Corvigilium.Agents"
NO_WINDOW = 0x08000000
k = ctypes.WinDLL("kernel32", use_last_error=True)
userenv = ctypes.WinDLL("userenv")
advapi = ctypes.WinDLL("advapi32", use_last_error=True)


class SecurityCapabilities(ctypes.Structure):
    """Windows' SECURITY_CAPABILITIES: which AppContainer a new process runs in."""
    _fields_ = [("sid", ctypes.c_void_p), ("capabilities", ctypes.c_void_p), ("count", w.DWORD), ("reserved", w.DWORD)]


class SecurityAttributes(ctypes.Structure):
    """Windows' SECURITY_ATTRIBUTES, used to make handles a new process can inherit."""
    _fields_ = [("length", w.DWORD), ("descriptor", ctypes.c_void_p), ("inherit", w.BOOL)]


class StartupInfo(ctypes.Structure):
    """Windows' STARTUPINFOEXW: a new process' input, output and attribute list."""
    _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), ("x", w.DWORD), ("y", w.DWORD),
                ("xsize", w.DWORD), ("ysize", w.DWORD), ("xchars", w.DWORD), ("ychars", w.DWORD), ("fill", w.DWORD), ("flags", w.DWORD),
                ("show", w.WORD), ("reserved2", w.WORD), ("reserved3", ctypes.c_void_p), ("stdin", w.HANDLE), ("stdout", w.HANDLE),
                ("stderr", w.HANDLE), ("attributes", ctypes.c_void_p)]


class ProcessInfo(ctypes.Structure):
    """Windows' PROCESS_INFORMATION: the handles and ids of a new process."""
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class BasicLimits(ctypes.Structure):
    """Windows' JOBOBJECT_BASIC_LIMIT_INFORMATION."""
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", w.DWORD), ("min_set", ctypes.c_size_t),
                ("max_set", ctypes.c_size_t), ("processes", w.DWORD), ("affinity", ctypes.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD)]


class Limits(ctypes.Structure):
    """Windows' JOBOBJECT_EXTENDED_LIMIT_INFORMATION: limits on the processes in a job and their memory."""
    _fields_ = [("basic", BasicLimits), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


k.CreateJobObjectW.restype = k.CreateFileW.restype = w.HANDLE
k.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE)
k.CreateJobObjectW.argtypes = (ctypes.c_void_p, w.LPCWSTR)
k.SetInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD)
k.TerminateJobObject.argtypes = (w.HANDLE, w.UINT)
k.CloseHandle.argtypes = (w.HANDLE,)
k.CreatePipe.argtypes = (ctypes.POINTER(w.HANDLE), ctypes.POINTER(w.HANDLE), ctypes.c_void_p, w.DWORD)
k.SetHandleInformation.argtypes = (w.HANDLE, w.DWORD, w.DWORD)
k.WaitForSingleObject.argtypes = (w.HANDLE, w.DWORD)
k.GetExitCodeProcess.argtypes = (w.HANDLE, ctypes.POINTER(w.DWORD))
k.InitializeProcThreadAttributeList.argtypes = (ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_size_t))
k.UpdateProcThreadAttribute.argtypes = (ctypes.c_void_p, w.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p)
k.DeleteProcThreadAttributeList.argtypes = (ctypes.c_void_p,)
k.CreateProcessW.argtypes = (w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD, ctypes.c_void_p, w.LPCWSTR,
                             ctypes.c_void_p, ctypes.POINTER(ProcessInfo))
k.LocalFree.argtypes = (ctypes.c_void_p,)
userenv.CreateAppContainerProfile.argtypes = (w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, ctypes.POINTER(ctypes.c_void_p))
userenv.CreateAppContainerProfile.restype = ctypes.c_long
userenv.DeriveAppContainerSidFromAppContainerName.argtypes = (w.LPCWSTR, ctypes.POINTER(ctypes.c_void_p))
userenv.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long
advapi.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p, ctypes.POINTER(w.LPWSTR))


def _must(ok, what):
    if not ok:
        raise OSError(f"{what} failed: {ctypes.WinError(ctypes.get_last_error())}")
    return ok


def _python(folder: Path) -> Path:
    """The folder of a Python that is installed here: the app's own, or one where Windows or uv puts them."""
    folder = Path(os.path.realpath(folder))
    places = [Path(os.path.realpath(p)) for p in (Path(os.environ.get("LOCALAPPDATA", "C:/-")) / "Programs/Python", Path(os.environ.get("APPDATA", "C:/-")) / "uv/python")]
    if folder != Path(os.path.realpath(Path(sys._base_executable).parent)) and folder.parent not in places:
        raise PermissionError(f"The project's .venv says its Python is in {folder}, and that isn't a place for Python, so nothing was started")
    return folder


class Box:
    """Fails closed: if any part of the box can't be made, the program isn't started."""

    def __init__(self):
        self.sid = ctypes.c_void_p()
        made = userenv.CreateAppContainerProfile(NAME, NAME, "Programs that agents in Corvigilium run", None, 0, ctypes.byref(self.sid))
        if made & 0xFFFFFFFF == 0x800700B7:  # it is there already
            made = userenv.DeriveAppContainerSidFromAppContainerName(NAME, ctypes.byref(self.sid))
        if made != 0 or not self.sid:
            raise OSError(f"Windows couldn't make the closed box ({made & 0xFFFFFFFF:#x})")
        text = w.LPWSTR()
        _must(advapi.ConvertSidToStringSidW(self.sid, ctypes.byref(text)), "Reading the box's name")
        self.name = text.value
        k.LocalFree(text)
        self.running: dict[int, set] = {}
        self.lock = threading.Lock()
        self.readable: set[str] = set()

    # --- what it may reach ---

    def allow(self, folder: Path, rights: str = "M") -> None:
        r = subprocess.run(["icacls", str(folder), "/grant", f"*{self.name}:(OI)(CI){rights}", "/Q"], capture_output=True, text=True,
                           timeout=300, creationflags=NO_WINDOW)
        if r.returncode:
            raise OSError("Windows wouldn't open the folder for the box")

    def _program(self, word: str, project: Path) -> Path:
        name = word.lower().removesuffix(".exe")
        if name in ("python", "python3", "py"):
            own = [project / d / "Scripts" / "python.exe" for d in (".venv", "venv")]
            found = next((p for p in own if p.is_file()), Path(sys._base_executable).with_name("python.exe"))
        else:
            if any(c in word for c in "/\\:"):
                raise PermissionError("Name the program without a folder")
            there = shutil.which(name + ".exe")
            if not there:
                raise FileNotFoundError(f"There is no program called {name} that can run here")
            found = Path(there)
        return found

    def _let_read(self, program: Path) -> None:
        """Read access to the program's own folder. Windows and Program Files are open to boxes already."""
        folders = [program.parent]
        if program.parent.name == "Scripts" and (program.parent.parent / "pyvenv.cfg").is_file():
            folders = [program.parent.parent, Path(sys._base_executable).parent]
            for line in (program.parent.parent / "pyvenv.cfg").read_text(encoding="utf-8").splitlines():
                if line.replace(" ", "").startswith("home="):  # a file in the project must not decide what the box may read, so only a real Python counts
                    folders[1] = _python(Path(line.split("=", 1)[1].strip()))
        open_already = [os.environ.get(v, "") for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)")]
        for folder in folders:
            folder = Path(os.path.realpath(folder))
            if str(folder) in self.readable or any(o and folder.is_relative_to(o) for o in open_already):
                continue
            home = Path.home()
            if len(folder.parts) < 4 or home.is_relative_to(folder) or folder.parent == home:
                raise PermissionError(f"The folder {folder} is too wide to open for a program")
            self.allow(folder, "RX")
            self.readable.add(str(folder))

    # --- running ---

    def launch(self, job: int, words: list[str], bench: Path, project: Path, seconds: float) -> tuple[str, int | None]:
        program = self._program(words[0], project)
        self._let_read(program)
        root, system = bench.parent, os.environ["SystemRoot"]
        env = {"SystemRoot": system, "windir": system, "SystemDrive": os.environ.get("SystemDrive", "C:"), "ComSpec": rf"{system}\System32\cmd.exe",
               "PATH": f"{program.parent};{system}\\System32;{system}", "PATHEXT": ".COM;.EXE;.BAT;.CMD", "NUMBER_OF_PROCESSORS": "4",
               "TEMP": str(root / "temp"), "TMP": str(root / "temp"), "USERPROFILE": str(root / "home"), "HOME": str(root / "home"),
               "APPDATA": str(root / "home"), "LOCALAPPDATA": str(root / "home"), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        block = ctypes.create_unicode_buffer("".join(f"{a}={b}\0" for a, b in sorted(env.items(), key=lambda x: x[0].upper())) + "\0")
        handles = []

        def keep(handle):
            if not handle or handle == ctypes.c_void_p(-1).value:
                raise OSError(f"Windows refused: {ctypes.WinError(ctypes.get_last_error())}")
            handles.append(handle)
            return handle

        list_memory = None
        try:
            group = keep(k.CreateJobObjectW(None, None))
            limits = Limits()
            limits.basic.flags = 0x2000 | 0x8 | 0x200  # ends with the handle, most processes, most memory
            limits.basic.processes, limits.job_memory = 64, 6 * 1024**3
            _must(k.SetInformationJobObject(group, 9, ctypes.byref(limits), ctypes.sizeof(limits)), "Setting the limits")
            clip = w.DWORD(0xFF)  # no clipboard, no other windows, no shutdown, no screen settings
            _must(k.SetInformationJobObject(group, 4, ctypes.byref(clip), 4), "Closing the desktop")

            inherit = SecurityAttributes(ctypes.sizeof(SecurityAttributes), None, True)
            out_read, out_write = w.HANDLE(), w.HANDLE()
            _must(k.CreatePipe(ctypes.byref(out_read), ctypes.byref(out_write), ctypes.byref(inherit), 0), "Making a pipe")
            write_end = out_write.value
            import msvcrt
            k.SetHandleInformation(out_read, 1, 0)
            reader = os.fdopen(msvcrt.open_osfhandle(out_read.value, os.O_RDONLY), "rb")
            nothing = None
            try:
                nothing = k.CreateFileW("NUL", 0x80000000, 3, ctypes.byref(inherit), 3, 0, None)
                keep(nothing)
                size = ctypes.c_size_t()
                k.InitializeProcThreadAttributeList(None, 3, 0, ctypes.byref(size))
                memory = ctypes.create_string_buffer(size.value)
                _must(k.InitializeProcThreadAttributeList(memory, 3, 0, ctypes.byref(size)), "Preparing the start")
                list_memory = memory
                closed = SecurityCapabilities(self.sid, None, 0, 0)  # no capabilities: no internet, no libraries
                passed = (w.HANDLE * 2)(nothing, write_end)
                groups = (w.HANDLE * 1)(group)
                for what, value in ((0x00020009, closed), (0x00020002, passed), (0x0002000D, groups)):
                    _must(k.UpdateProcThreadAttribute(memory, 0, what, ctypes.byref(value), ctypes.sizeof(value), None, None), "Closing the box")
                start = StartupInfo()
                start.cb, start.flags = ctypes.sizeof(start), 0x100
                start.stdin, start.stdout, start.stderr = nothing, write_end, write_end
                start.attributes = ctypes.cast(memory, ctypes.c_void_p)
                info = ProcessInfo()
                line = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(program), *words[1:]]))
                with self.lock:
                    self.running.setdefault(job, set()).add(group)
                _must(k.CreateProcessW(str(program), line, None, None, True, 0x00080000 | 0x400 | NO_WINDOW, block, str(bench),
                                       ctypes.byref(start), ctypes.byref(info)), "Starting the program")
                keep(info.process), keep(info.thread)
            except BaseException:
                reader.close()
                raise
            finally:
                k.CloseHandle(write_end)

            parts, total = [], [0]

            def read():
                while chunk := reader.read1(65536):
                    if total[0] < 2_000_000:
                        parts.append(chunk)
                    total[0] += len(chunk)
            thread = threading.Thread(target=read, daemon=True)
            thread.start()
            late = k.WaitForSingleObject(info.process, max(1, int(seconds * 1000))) != 0
            code = w.DWORD()
            k.GetExitCodeProcess(info.process, ctypes.byref(code))
            k.TerminateJobObject(group, 1)  # also what it left running
            thread.join(5)
            reader.close()
            text = b"".join(parts).decode("utf-8", errors="replace").replace("\r\n", "\n")
            if late:
                return text + f"\n(It took more than {int(seconds)} seconds.)", None
            return text, code.value if code.value < 2**31 else code.value - 2**32
        finally:
            with self.lock:
                self.running.get(job, set()).discard(handles[0] if handles else None)
            if list_memory is not None:
                k.DeleteProcThreadAttributeList(list_memory)
            for h in reversed(handles):
                k.CloseHandle(h)

    def end(self, job: int) -> None:
        with self.lock:
            for group in self.running.get(job, set()):
                k.TerminateJobObject(group, 1)


def recycle(path: Path) -> None:
    """To the Recycle Bin, never past it."""
    from win32com.shell import shell, shellcon
    flags = shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT | shellcon.FOF_NOERRORUI | 0x4000  # FOF_WANTNUKEWARNING
    code, stopped = shell.SHFileOperation((0, shellcon.FO_DELETE, str(path), None, flags, None, None))
    if code or stopped or path.exists():
        raise OSError("Windows couldn't put it in the Recycle Bin")
