"""Which version is on this PC, read from Git's own files, so nothing has to be started for it."""
from pathlib import Path

GIT = Path(__file__).resolve().parent.parent / ".git"


def here(git: Path = GIT) -> str:
    """Seven letters, or nothing when it can't be read."""
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head[:7]
        ref = head[5:]
        if (git / ref).is_file():
            return (git / ref).read_text(encoding="utf-8").strip()[:7]
        return next((x.split()[0][:7] for x in (git / "packed-refs").read_text(encoding="utf-8").splitlines() if x.endswith(" " + ref)), "")
    except (OSError, IndexError):
        return ""


STARTED = here()  # what this running copy was started from
