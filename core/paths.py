"""Where things are. Nothing else in the app may contain a path to the PC."""
import json
import os
from pathlib import Path


def data_dir() -> Path:
    """The app's own data. Never in a vault and never in Git."""
    custom = os.environ.get("CORVIGILIUM_DATA")
    if custom:
        folder = Path(custom)
    else:
        base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
        folder = Path(base) / "Corvigilium"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def personal() -> dict[str, Path]:
    """The owner's own folders, such as Downloads, where Windows says they are. A folder that holds the main folder or the app's data isn't one."""
    custom = os.environ.get("CORVIGILIUM_PERSONAL")  # tests
    if custom:
        found = {f.name: f for f in Path(custom).iterdir() if f.is_dir()}
    elif os.name == "nt":
        import winreg
        found = {}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            for name, value in (("Downloads", "{374DE290-123F-4565-9164-39C4925E467B}"), ("Desktop", "Desktop"), ("Documents", "Personal"),
                                ("Pictures", "My Pictures"), ("Music", "My Music"), ("Videos", "My Video")):
                try:
                    found[name] = Path(os.path.expandvars(winreg.QueryValueEx(key, value)[0]))
                except OSError:
                    continue
    else:
        found = {}
    home, closed = Path(os.path.realpath(Path.home())), [Path(os.path.realpath(p)) for p in (main_dir(), data_dir())]
    real = {n: Path(os.path.realpath(p)) for n, p in found.items() if p.is_dir()}
    return {n: p for n, p in real.items() if not home.is_relative_to(p) and not any(c.is_relative_to(p) or p.is_relative_to(c) for c in closed)}


def documents() -> Path:
    """Where Windows says that Documents is. For the first start, before there is a main folder."""
    custom = os.environ.get("CORVIGILIUM_PERSONAL")  # tests
    if custom:
        return Path(custom) / "Documents"
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            return Path(os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0]))
    except (ImportError, OSError):
        return Path.home() / "Documents"


def main_dir() -> Path:
    """The main folder, read from settings.json in the data folder."""
    custom = os.environ.get("CORVIGILIUM_MAIN")
    if custom:
        return Path(custom)
    settings = data_dir() / "settings.json"
    if settings.exists():
        return Path(json.loads(settings.read_text(encoding="utf-8"))["main"])
    # First start: this file is <main>/PROJECTS/<app>/core/paths.py
    for parent in Path(__file__).resolve().parents:
        if (parent / "VAULTS" / "vaults.json").exists():
            settings.write_text(json.dumps({"main": str(parent)}, indent=2), encoding="utf-8")
            return parent
    raise FileNotFoundError(f"The main folder is unknown. Write it in {settings}")
