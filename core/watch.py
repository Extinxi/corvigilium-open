"""Notices changed notes and new projects, and writes `file_changed` to the log."""
import sqlite3
import time

from . import index, log, registry

QUIET_SECONDS = 10  # at most one line per project in this time


class Watcher:
    """Looks for changed notes and project folders and writes them to the log."""
    def __init__(self, db: sqlite3.Connection, clock=time.monotonic):
        self.db, self.clock = db, clock
        self.finder = registry.Finder(db, clock)
        self.said: dict[str, float] = {}

    def finder_on(self) -> bool:
        row = self.db.execute("SELECT value FROM settings WHERE key='finder'").fetchone()
        return bool(row and row[0] == "on")

    def round(self) -> list[tuple[str, str, str]]:
        """One look at everything. Call it every two seconds."""
        data = registry.load()
        first = not self.db.execute("SELECT 1 FROM note_files LIMIT 1").fetchone()
        changes = index.sync(self.db, registry.vault_dirs(data))
        if not first:  # building the search the first time is not work on 400 notes
            for vault, path, kind in changes:
                self._tell(registry.project_of_note(data, vault, path), path, kind)
        if self.finder_on():
            for kind, project in self.finder.look():
                log.write(self.db, "file_changed", project, f"Project folder: {kind}")
        return changes

    def _tell(self, project, path, kind):
        if not project or self.clock() - self.said.get(project, float("-inf")) < QUIET_SECONDS:
            return
        self.said[project] = self.clock()
        log.write(self.db, "file_changed", project, f"{path.rsplit('/', 1)[-1][:-3]} ({kind})", link=path)
