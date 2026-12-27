"""Puts Corvigilium on the desktop: python -m tools.shortcut"""
from pathlib import Path

import win32com.client
from win32com.propsys import propsys, pscon
from win32com.shell import shellcon


def main():
    app = Path(__file__).resolve().parent.parent
    shell = win32com.client.Dispatch("WScript.Shell")
    for place in ("Desktop", "Programs"):  # the desktop, and the search in the Start menu
        make(shell, app, Path(shell.SpecialFolders(place)) / "Corvigilium.lnk")


def make(shell, app, link):
    s = shell.CreateShortcut(str(link))
    s.TargetPath = str(app / ".venv" / "Scripts" / "pythonw.exe")
    s.Arguments = f'"{app / 'app.py'}"'
    s.WorkingDirectory = str(app)
    s.IconLocation = str(app / "ui" / "corvigilium.ico")
    s.Description = "Corvigilium"
    s.Save()
    # The same name as the running app, so Windows shows one symbol for both, also when it is pinned.
    store = propsys.SHGetPropertyStoreFromParsingName(str(link), None, shellcon.GPS_READWRITE, propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType("Corvigilium.App"))
    store.Commit()
    print("Made", link)


if __name__ == "__main__":
    main()
