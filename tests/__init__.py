"""Every test gets pretend folders for Downloads, Documents and the rest. On 2026-12-27 two tests wrote in the owner's real Documents, because each test had to remember this itself."""
import atexit
import os
import shutil
import tempfile
from pathlib import Path

os.environ.setdefault("CORVIGILIUM_ZONE", "Europe/Oslo")  # the days in the tests are counted there
if not os.environ.get("CORVIGILIUM_PERSONAL"):
    _folder = tempfile.mkdtemp(prefix="corvigilium-tests-")
    for _name in ("Downloads", "Desktop", "Documents", "Pictures", "Music", "Videos"):
        (Path(_folder) / _name).mkdir()
    os.environ["CORVIGILIUM_PERSONAL"] = _folder
    atexit.register(shutil.rmtree, _folder, ignore_errors=True)
