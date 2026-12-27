"""The next step of each project, as its own status note says it, and code that isn't backed up."""
import os
import subprocess
from datetime import date

from core import paths, registry

from . import Fact, notes

NEXT = ("Next", "Next step", "Next steps", "Next upgrades")


def collect(db, day: date) -> list[Fact]:
    """The next step of each project from its status note, and the projects whose folder is gone."""
    data = registry.load()
    vaults = registry.vault_dirs(data)
    facts = []
    for p in registry.projects(data):
        if p["state"] == "missing":
            facts.append(Fact(f"The folder of {p['name']} is gone", p["id"], waits=True))
            continue
        if p["state"] != "finished" and p.get("status_note") and p["home"]["building"] != "school":
            note = vaults[p["vault"]] / p["status_note"]
            if note.is_file():
                steps = notes.section(notes.read(note), *NEXT)
                if steps:
                    facts.append(Fact(f"{p['name']}, next: {notes.short(steps[0])}", p["id"], f"{p['vault']}|{p['status_note']}"))
    return facts


def backup(db, day: date) -> list[Fact]:
    """Work that exists only on this PC."""
    facts = []
    for p in registry.projects(registry.load()):
        folder = paths.main_dir() / p["code"] if p.get("code") else None
        if not folder or not (folder / ".git").exists():
            continue
        changed = len(_git(folder, "status", "--porcelain").splitlines())
        if not _git(folder, "remote").strip():
            versions = int(_git(folder, "rev-list", "--count", "--all").strip() or 0)
            facts.append(Fact(f"{p['name']} has no backup outside this PC ({versions} saved version{'s' * (versions != 1)},"
                              f" {changed} changed file{'s' * (changed != 1)})", p["id"], waits=True))
            continue
        ahead = _git(folder, "rev-list", "--count", "HEAD", "--not", "--remotes").strip()
        if changed:
            facts.append(Fact(f"{p['name']} has {changed} changed file{'s' * (changed != 1)} not saved in Git", p["id"], value=changed))
        if ahead not in ("", "0"):
            facts.append(Fact(f"{p['name']} has {ahead} saved change{'s' * (ahead != '1')} not sent to GitHub", p["id"], value=int(ahead)))
    return facts


def _git(folder, *command) -> str:
    done = subprocess.run(["git", "-c", "core.fsmonitor=false", "--no-optional-locks", "-C", str(folder), *command],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                          creationflags=0x08000000 if os.name == "nt" else 0)
    if done.returncode:
        raise RuntimeError(f"Git couldn't read {folder.name}")
    return done.stdout
