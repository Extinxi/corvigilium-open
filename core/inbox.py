"""Writes one new note in the hub's inbox. Never changes a note that is there."""
import json
import re
from datetime import datetime
from pathlib import Path

from . import registry
from .guard import Action, Decision, Scope, decide


def write(text: str, source: str, agent: str = "corvus", project: str = "p-0001",
          scope: Scope = Scope(), *, secretly: bool = False) -> tuple[Decision, Path | None]:
    """Saves `text` as a new inbox note if the guard allows. Returns the decision and the path, which is None if not."""
    data = registry.load()
    hub = next(v for v in data["vaults"] if v["name"] == data["hub"])
    folder = registry.vault_dirs(data)[hub["name"]] / hub["inbox"]
    clock = datetime.now()
    first = re.sub(r"[^\w \-]", " ", text.splitlines()[0])
    title = " ".join(first.split()[:8])[:60].strip() or "Note"
    note = folder / f"{clock:%Y-%m-%d %H%M%S} {title}.md"
    decision = decide(Action("write", agent, project, str(note), (text,)), scope)
    if decision.verdict != "allow":
        return decision, None
    day = f"{clock:%Y-%m-%d}"
    with open(decision.path, "x", encoding="utf-8", newline="\n") as f:
        f.write(f"---\ntype: note\nstatus: inbox\ncreated: {day}\nupdated: {day}\n"
                f"source: {json.dumps(source, ensure_ascii=False)}\n{'private: true\n' if secretly else ''}---\n"
                f"# {title}\n\n{text}\n")
    if text not in Path(decision.path).read_text(encoding="utf-8"):
        raise OSError("The note wasn't saved")
    return decision, Path(decision.path)
