"""From "ask the builder to ..." to a job. No agent starts before the owner has said yes to the card."""
import json
import os
import re
import sqlite3
from pathlib import Path

from models import catalog

from . import guard, jobs, own, paths, registry, team, worker
from .hands import split

WHO = ("librarian", "researcher", "builder", "checker", "guard", "analyst", "corvus", "helper")
DONE = "Everything in the goal is done, checked, and named in the answer"


def model_for(db: sqlite3.Connection, agent: str, local: bool = False) -> str:
    """A local model works alone. With Claude chosen, each agent gets the Claude model on its sheet.

    With Auto, or with the model that only chats, the best local worker does it. `local` is the owner's own word for it."""
    chosen = catalog.current(db)
    only_chats = chosen["logo"] == "deepseek" or "deepseek-chat" in chosen["name"].lower()
    if guard.access()["agents"][agent]["web"] != "yes" and (local or only_chats or catalog.get(db, "model.chosen") == catalog.AUTO and chosen["where"] == "local"):
        chosen = catalog.for_work(db)
    if chosen["where"] == "local":
        if guard.access()["agents"][agent]["web"] != "yes":
            return chosen["id"]
        if catalog.get(db, "claude.signed_in") != "yes":
            raise ValueError("Searching the web needs Claude, and you aren't signed in to it yet")
    return "claude:" + worker.sheet(agent)["model"]


def order(db: sqlite3.Connection, agent: str, project: str, goal: str, done_when: str = DONE, model: str | None = None) -> int:
    """Makes the card and asks about it. Returns the number of the question."""
    if agent not in WHO:
        raise ValueError(f"I don't have an agent called {agent}")
    name = next((p["name"] for p in registry.projects(registry.load()) if p["id"] == project and p["state"] not in ("waiting", "missing")), None)
    if not name:
        raise ValueError("That project is paused, or it isn't in the list")
    model = model or model_for(db, agent)
    if "deepseek-chat" in model:
        raise ValueError("That model only chats. Choose another one")
    action = _action(agent, project, goal.strip(), done_when.strip(), model)
    if own.is_own(project) and agent not in ("builder", "checker"):
        raise ValueError("Only the builder and the checker can work on Corvigilium itself")
    where = "It uses your Claude plan, and what it reads there leaves the PC" if model.startswith("claude:") else "It stays on the PC"
    own_words = " It works on a copy of Corvigilium, and you see the change before anything goes in." if agent == "builder" and own.is_own(project) else ""
    place = "your own folders" if agent == "helper" else name
    return guard.ask(db, action, guard.decide(action), f"Shall the {agent} do this in {place}: {goal.strip()}\n{where}, with {model.split(':', 1)[1]}.{own_words}")


def _action(agent, project, goal, done_when, model):
    return guard.Action("job", "corvus", project, agent, (goal, done_when, model), leaves_pc=model.startswith("claude:"))


def accept(db: sqlite3.Connection, number: int) -> int | None:
    """After a yes: the job goes in the queue. None if the question wasn't about a job."""
    row = db.execute("SELECT * FROM asks WHERE id=? AND answer='yes'", (number,)).fetchone()
    made = json.loads(row["action"]) if row else {}
    if made.get("kind") != "job":
        return None
    if made["target"] == "team":
        return team.accept(db, number, made)
    goal, done_when, model = made["arguments"]
    d = guard.use_yes(db, number, _action(made["target"], made["project"], goal, done_when, model))
    if d.verdict != "allow":
        raise PermissionError(d.why)
    s = worker.sheet(made["target"])
    return jobs.add(db, made["project"], made["target"], model, goal, done_when, approved_by="owner", max_steps=s["steps"], max_minutes=s["minutes"])


def done(db: sqlite3.Connection, number: int) -> int | None:
    """After an answer: a job that waited goes on, and a new job goes in the queue. Returns that job."""
    row = db.execute("SELECT job, answer, action FROM asks WHERE id=?", (number,)).fetchone()
    if row["job"]:
        jobs.answered(db, row["job"])
        return row["job"]
    elif row["answer"] == "yes" and json.loads(row["action"])["kind"] == "job":
        return accept(db, number)


def check_after(db: sqlite3.Connection, number: int) -> int | None:
    """Finished building is checked by someone who didn't make it. The owner's yes to the job covers that."""
    job = jobs.get(db, number)
    if job["agent"] != "builder" or job["state"] != "done":
        return None
    s = worker.sheet("checker")
    try:
        return jobs.add(db, job["project"], "checker", job["model"], f"Check this finished work: {job['goal']}\nThe builder's answer: {job['answer'][:2000]}",
                        f"You know for each part if it is right. The order was done when: {job['done_when']}", approved_by=job["approved_by"],
                        max_steps=s["steps"], max_minutes=s["minutes"], schedule_key=f"check of {number}")
    except sqlite3.IntegrityError:
        return None  # already there


def report(db: sqlite3.Connection, number: int) -> str | None:
    """What Corvus says in the talk when a job has ended. Without it, the owner has to go and look."""
    job, group = jobs.get(db, number), team.of(db, number)
    if group and not group["last"] and (group["closed"] or team.going(db, group["id"])):
        return None  # the answer for the whole team comes when it is put together
    name = next((p["name"] for p in registry.projects(registry.load()) if p["id"] == job["project"]), job["project"])
    place = "your own folders" if job["agent"] == "helper" else name
    answer = " ".join((job["answer"] or "").split())
    answer = answer if len(answer) < 500 else answer[:500].rsplit(" ", 1)[0] + " …"
    if job["state"] == "done":
        after = " The checker looks at it now." if job["agent"] == "builder" else ""
        return f"The {job['agent']} is done in {place}: {answer}{after}"
    if job["state"] == "partly":
        return f"The {job['agent']} did only a part in {place}: {answer}"
    if job["state"] == "failed":
        return f"The {job['agent']} couldn't do it in {place}: {answer}"
    return None  # stopped by the owner, or still going


def scope_of(job: dict) -> guard.Scope:
    """The project's own test commands, from the project list."""
    p = next((p for p in registry.projects(registry.load()) if p["id"] == job["project"]), {})
    if own.is_own(job["project"]):  # its tests run before the change is offered
        return guard.Scope(copy=str(own.place(own.root_job(job)) / "app"))
    return guard.Scope(tests=tuple(tuple(split(t)) for t in p.get("tests", [])), given=_given(job, p))


def _given(job: dict, project: dict) -> tuple:
    """The files that the owner's order names. The analyst and the guard read nothing else."""
    if not project.get("code"):
        return ()
    home, found = Path(os.path.realpath(paths.main_dir() / project["code"])), []
    for word in re.findall(r"[\w./\\-]+\.\w{1,8}\b", job["goal"]):
        try:
            path = guard.real(str(home / word))
        except ValueError:
            continue
        if path.is_file() and path.is_relative_to(home):
            found.append(str(path))
    return tuple(found[:20])
