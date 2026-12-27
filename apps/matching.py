"""Which program a window belongs to. Plain code without Windows, so it can be tested anywhere."""
import ntpath

TERMINALS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe"}
RUNS_OTHERS = TERMINALS | {"explorer.exe", "rundll32.exe", "mmc.exe", "javaw.exe", "pythonw.exe", "python.exe", "wscript.exe"}


def is_terminal(app: dict) -> bool:
    """Work may be running in these, and Windows doesn't ask before closing them."""
    name = ntpath.basename(app["exe"]).lower()
    return name in TERMINALS or "terminal" in app["name"].casefold() or "powershell" in app["name"].casefold()


def belongs(app: dict, title: str, program: str) -> bool:
    """Whether a window with this title and program is one of the app's."""
    title, name = title.casefold(), app["name"].casefold()
    exe, program = ntpath.normcase(app["exe"]), ntpath.normcase(program)
    file = ntpath.basename(exe)
    if not exe or (file in RUNS_OTHERS and file.split(".")[0] not in name.replace(" ", "")):
        # A Store app, or a shortcut that runs something inside another program: only the title tells.
        return title == name or title.endswith((" - " + name, " — " + name, " – " + name))
    if program == exe:
        return True
    if file in TERMINALS:  # Windows 11 shows them inside Windows Terminal
        return ntpath.basename(program) == "windowsterminal.exe" and title == name
    # A starter often opens another program beside it: scalc.exe -> soffice.bin.
    return program.startswith(ntpath.dirname(exe) + "\\") and name in title
