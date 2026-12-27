"""A terminal for the owner in the code workspace. Only the code window can reach it. Corvus and the agents never can."""
import base64
import os
import shutil
import subprocess
import threading
from pathlib import Path

KEEP = 400_000
# The prompt tells the page, in marks that aren't shown, where each command begins and ends and whether it worked.
MARKS = r"""$global:__own=$function:prompt;function global:prompt{$ok=$?;$n=$global:LASTEXITCODE;$e=[char]27;$b=[char]7;$t=& $global:__own;$global:LASTEXITCODE=$n;"$e]133;D;$(if($ok){0}else{1})$b$e]133;A$b$t$e]133;B$b"}"""


class Terminal:
    """A PowerShell in `folder`, whose output is kept for the code window to fetch."""
    def __init__(self, folder: Path, wide: int = 100, high: int = 24):
        from winpty import PTY  # not PtyProcess: that one opens a port on the PC, and this app never does
        shell = shutil.which("pwsh") or shutil.which("powershell")
        self.process = PTY(wide, high)
        self.process.spawn(shell, cmdline=" -NoLogo -NoExit -EncodedCommand " + base64.b64encode(MARKS.encode("utf-16-le")).decode(), cwd=str(folder), env="\0".join(f"{k}={v}" for k, v in os.environ.items()) + "\0")
        self.text, self.first = "", 0  # `first` is the place of the first letter that is still kept
        self.more = threading.Condition()
        threading.Thread(target=self._read, name="terminal", daemon=True).start()

    def _read(self):
        while True:
            try:
                got = self.process.read(blocking=True)
            except Exception:  # it has ended
                break
            if not got:
                if self.process.iseof() or not self.process.isalive():
                    break
                threading.Event().wait(0.01)
                continue
            with self.more:
                self.text += got
                if len(self.text) > KEEP:
                    self.first += len(self.text) - KEEP
                    self.text = self.text[-KEEP:]
                self.more.notify_all()
        with self.more:
            self.more.notify_all()

    def since(self, at: int, wait: float = 0.8) -> dict:
        """What came after place `at`. Waits a little, so nothing is asked for in vain."""
        with self.more:
            if self.first + len(self.text) <= at and self.process.isalive():
                self.more.wait(wait)
            end = self.first + len(self.text)
            return {"text": self.text[max(0, at - self.first):], "at": end, "alive": self.process.isalive()}

    def write(self, text: str):
        self.process.write(text)

    def size(self, wide: int, high: int):
        self.process.set_size(max(10, min(wide, 500)), max(2, min(high, 300)))

    def close(self):
        if self.process.isalive():
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True, creationflags=0x08000000)
        try:
            self.process.cancel_io()  # lets the reading thread go
        except Exception:
            pass
