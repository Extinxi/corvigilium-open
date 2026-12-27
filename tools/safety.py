"""Looks for the mistakes that apps written with AI often have: python -m tools.safety

Keys in the files or in Git's history, parts with known holes, doors that other devices can reach, and libraries without a checksum.
Only the names and versions of public libraries leave the PC, to osv.dev. With --here nothing does.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEYS = re.compile(r"sk-ant-[\w-]{20,}|gh[pousr]_\w{30,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|AIza[\w-]{35}|xox[baprs]-[\w-]{10,}|sk-(?:proj-)?\w{40,}|sb_secret_\w{20,}|hf_[A-Za-z]{30,}|-{5}BEGIN (?:[A-Z]+ )?PRIVATE KEY-{5}")


def git(*words) -> str:
    return subprocess.run(["git", *words], cwd=ROOT, capture_output=True, timeout=300).stdout.decode("utf-8", "replace")


def keys() -> list[str]:
    """Where something looks like a key. The key itself is never shown."""
    found = []
    for name in git("ls-files", "-z").split("\0"):
        f = ROOT / name
        if name and f.is_file() and f.stat().st_size < 5_000_000 and KEYS.search(f.read_text(encoding="utf-8", errors="replace")):
            found.append(f"{name} has something that looks like a key")
    commit = ""
    for line in git("log", "--all", "-p", "--no-color", "--format=commit %h").splitlines():
        if line.startswith("commit "):
            commit = line[7:]
        elif line.startswith("+") and KEYS.search(line):
            found.append(f"commit {commit} has something that looks like a key. Taking it out of the file isn't enough: make the key useless where it came from")
    return sorted(set(found))


def libraries() -> list[tuple[str, str, str]]:
    """(kind, name, version) of all that isn't written here."""
    found = {("PyPI", *m) for f in ("requirements.txt", "tools/box/requirements.txt") for m in re.findall(r"^([\w.-]+)==([^\s;\\]+)", (ROOT / f).read_text(encoding="utf-8"), re.M)}
    found |= {("npm", *m) for m in re.findall(r"(@?[\w./-]+)@(\d+\.\d+\.\d+)", (ROOT / "tools/code_parts/README.md").read_text(encoding="utf-8"))}
    three = re.search(r'="(1\d\d)"', (ROOT / "ui/page/three.min.js").read_text(encoding="utf-8")[:4000])
    found |= {("npm", "three", f"0.{three[1]}.0")} if three else set()
    lock = Path(os.environ.get("LOCALAPPDATA", "")) / "Corvigilium/tools/browser/package-lock.json"
    if lock.is_file():
        found |= {("npm", k.rpartition("node_modules/")[2], v["version"]) for k, v in json.loads(lock.read_text(encoding="utf-8"))["packages"].items() if k and "version" in v}
    return sorted(found)


def holes(parts) -> list[str]:
    """Known holes in them, from the public database osv.dev."""
    def ask(path, body=None):
        r = urllib.request.Request(f"https://api.osv.dev/v1/{path}", json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=40) as got:
            return json.load(got)
    answers = ask("querybatch", {"queries": [{"package": {"ecosystem": kind, "name": name}, "version": version} for kind, name, version in parts]})["results"]
    return [f"{name} {version}: {ask('vulns/' + v['id']).get('summary', 'no summary')} ({v['id']})" for (_, name, version), a in zip(parts, answers) for v in a.get("vulns", [])]


def unlocked() -> list[str]:
    """Libraries without a checksum. With one, pip refuses a package that was swapped."""
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8").replace("\\\n", " ")
    return [f"{line.split()[0]} has no checksum" for line in text.splitlines() if line.strip() and not line.startswith("#") and "--hash=sha256:" not in line]


def doors() -> list[str]:
    """Whether other devices can reach the local models."""
    from models import ollama
    return ["Other devices can use Ollama on this PC"] if ollama.open_to_others() else []


def main():
    parts, bad = libraries(), 0
    for name, look in (("Keys in the files and in Git's history", keys), ("Libraries without a checksum", unlocked), ("Doors that are open to others", doors),
                       *(() if "--here" in sys.argv else ((f"Known holes in {len(parts)} libraries", lambda: holes(parts)),))):
        try:
            found = look()
        except OSError as e:
            found = [f"This couldn't be looked at: {e}"]
        bad += len(found)
        print(f"{name}: {'none' if not found else ''}")
        for line in found:
            print("  -", line)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
