"""Numbers from GitHub, through the GitHub program that is signed in on the PC. Only reads."""
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from core import registry

from . import Fact


def collect(db, day: date) -> list[Fact]:
    """What GitHub has on each project with a repository there."""
    mine = [p for p in registry.projects(registry.load()) if p.get("github")]
    if not mine:
        return []
    with ThreadPoolExecutor(6) as pool:
        return [fact for facts in pool.map(lambda p: _project(p, day), mine) for fact in facts]


def _project(p, day):
    repo, facts = p["github"], []
    midnight = datetime.combine(day - timedelta(1), time.min, ZoneInfo("Europe/Oslo")).astimezone(timezone.utc)
    info = get(f"repos/{repo}")
    for item in get(f"repos/{repo}/issues?state=open&per_page=20"):
        what = "suggested change" if "pull_request" in item else "report"
        facts.append(Fact(f"{p['name']}, open {what}: {item['title']}", p["id"], item["html_url"],
                          waits=item["user"]["login"].lower() != repo.split("/")[0].lower(), day=item["created_at"][:10]))
    runs = get(f"repos/{repo}/actions/runs?per_page=1&branch={info['default_branch']}")["workflow_runs"]
    if runs and runs[0]["conclusion"] in ("failure", "timed_out", "startup_failure"):
        facts.append(Fact(f"{p['name']}: the last automatic run on GitHub failed", p["id"], runs[0]["html_url"], waits=True))
    link = f"https://github.com/{repo}"
    new = len(get(f"repos/{repo}/commits?since={midnight:%Y-%m-%dT%H:%M:%SZ}&per_page=100"))
    if new:
        facts.append(Fact(f"{p['name']}: {new}{'+' * (new == 100)} change{'s' * (new != 1)} since yesterday", p["id"], link, value=new))
    if not info["private"] and info["stargazers_count"]:
        stars = info["stargazers_count"]
        facts.append(Fact(f"{p['name']} has {stars} star{'s' * (stars != 1)}", p["id"], link, value=stars))
    return facts


def get(address: str):
    """Reads an address in GitHub's API as JSON; [] for an empty repository. RuntimeError if GitHub doesn't answer."""
    done = subprocess.run(["gh", "api", "--method", "GET", address], capture_output=True, text=True, encoding="utf-8", timeout=30,
                          creationflags=0x08000000 if os.name == "nt" else 0)
    if done.returncode and "repository is empty" in (done.stdout + done.stderr).lower():
        return []
    if done.returncode:
        raise RuntimeError("GitHub didn't answer")
    return json.loads(done.stdout)
