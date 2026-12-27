"""The real CodeBridge with a made-up project in a temporary folder behind it, for code.js. Reads one question a line and writes one answer a line."""
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
assert os.environ.get("CORVIGILIUM_DATA") and os.environ.get("CORVIGILIUM_MAIN"), "only with temporary folders"
out = os.fdopen(os.dup(1), "w", encoding="utf-8")
sys.stdout = sys.stderr

from core import code, db, hands, jobs
from ui.code_bridge import CodeBridge

main = Path(os.environ["CORVIGILIUM_MAIN"])
game = main / "PROJECTS/Game"
(game / "src").mkdir(parents=True)
(main / "VAULTS").mkdir()
(main / "VAULTS/vaults.json").write_text(json.dumps({"hub": "Hub", "vaults": [], "projects": [{"id": "p-0001", "name": "Game", "state": "active", "code": "PROJECTS/Game", "vault": "Hub"}]}), encoding="utf-8")
(game / "src/player.py").write_text("SPEED = 5\n\n\ndef move(x):\n    # one step\n    return x + SPEED\n", encoding="utf-8")
(game / "README.md").write_text("# Game\n\n<img src=x onerror=alert(1)>\n", encoding="utf-8")
(game / "bad.json").write_text('{"a": }', encoding="utf-8")
for words in (["init", "-q", "-b", "main"], ["config", "user.name", "Test"], ["config", "user.email", "test@example.com"], ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "-q", "-m", "First <b>commit</b>"]):
    subprocess.run(["git", *words], cwd=game, check=True, capture_output=True, creationflags=code.QUIET)
base = db.connect()


def recycle(path):
    path.rename(main / path.name)


ui = CodeBridge(recycle, lambda name, e: print("PROBLEM", name, repr(e), file=sys.stderr))
MODEL = "ollama:test"
mock.patch.object(code.orders, "model_for", lambda *a, **k: MODEL).start()
mock.patch("core.research.ask", lambda model, rules, words, form: {"wrong": "PowerShell has no <b>command</b> with that name.", "fix": "Check how it is spelled.", "command": "Get-Command git", "steps": ["Set SPEED to 8 in src/player.py", "Run the tests"]}).start()
for line in sys.stdin:
    number, name, args = json.loads(line)
    if name == "test_builder":  # as the builder would have done it
        job = args[0]
        jobs.start_next(base, {})
        h = hands.Hands(base, jobs.get(base, job), recycle=recycle)
        h.edit_file("src/player.py", "SPEED = 5", "SPEED = 8")
        h.write_file("src/new.py", "NEW = 1\n")
        reply = {"ok": True, "data": jobs.finish(base, job, "I set the speed to 8", proof="test")}
    elif name == "github":
        reply = {"ok": True, "data": {"name": "someone/game", "public": True, "issues": [{"number": 3, "title": "<b>Too slow</b>", "state": "OPEN"}], "pulls": []}}
    elif name in ("push", "pull", "clone", "repositories", "open_new"):  # nothing leaves the PC in a check
        reply = {"ok": False, "say": "Not in the check"}
    else:
        reply = getattr(ui, name)(*args)
    out.write(json.dumps([number, reply], default=str) + "\n")
    out.flush()
ui.end()
