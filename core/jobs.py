"""The job queue: limits, restarts and the stop button. Plain code, so it works when no model does.

This decides which job may go on and when. It starts no model itself. Every job here has been
approved by the owner or by a schedule the owner made, and there are none until then.
"""
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from models import ollama

from . import log
from .db import now

AT_ONCE = 3
NO_NEW = 85       # percent used: no new cloud job starts
PAUSE = 95        # percent used: running cloud jobs finish their step and wait
AFTER_RESET = timedelta(minutes=2)
WAITS = (15, 30, 60)  # minutes, when no reset time is known
OPEN = ("running", "paused", "needs_you")


@dataclass(frozen=True)
class Usage:
    """What a connection says is used. None means unknown, and then the limit message is the sign."""
    percent: float | None = None
    resets_at: datetime | None = None


def is_local(model: str) -> bool:
    """Whether the model runs on this PC, through Ollama."""
    return model.startswith("ollama:")


def add(db: sqlite3.Connection, project: str, agent: str, model: str, goal: str, done_when: str, *,
        approved_by: str, max_steps: int, max_minutes: int, dont_touch: str = "", schedule_key: str | None = None) -> int:
    """Raises IntegrityError when the same scheduled job is there already."""
    if max_steps < 1 or max_minutes < 1 or not goal.strip() or not done_when.strip():
        raise ValueError("A job needs a goal, a way to see that it is done, and limits")
    with _together(db):
        job = db.execute(
            "INSERT INTO jobs(project,agent,model,goal,done_when,dont_touch,max_steps,max_minutes,schedule_key,created)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (project, agent, model, goal, done_when, dont_touch, max_steps, max_minutes, schedule_key, now())).lastrowid
        db.execute("INSERT INTO job_runs(job,approved_by) VALUES(?,?)", (job, approved_by))
    return job


def get(db: sqlite3.Connection, job: int) -> dict:
    """The job with its run state. KeyError if there is no such job."""
    row = db.execute("SELECT * FROM jobs JOIN job_runs ON job=id WHERE id=?", (job,)).fetchone()
    if not row:
        raise KeyError(f"There is no job {job}")
    return dict(row)


def start_next(db: sqlite3.Connection, usage: dict[str, Usage], moment: datetime | None = None,
               resting: set[str] = frozenset(), asleep: set[str] = frozenset(), at_once=ollama.at_once,
               ending: set[int] = frozenset()) -> list[dict]:
    """Starts what may go on now: broken-off jobs first, then waiting ones, at most three at once.

    Only one local model fits on the PC at a time. Several jobs may share it when it answers several at once, and one place
    stays free for the talk with the owner. `resting` holds projects that are paused or gone,
    and `asleep` the connections nobody is signed in to. `ending` holds jobs whose last try hasn't let go yet: it would end the new one's programs.
    """
    moment = moment or datetime.now(timezone.utc)
    started = []
    rows = db.execute("SELECT * FROM jobs JOIN job_runs ON job=id WHERE state IN ('paused','waiting')"
                      " ORDER BY state='waiting', id").fetchall()
    for row in rows:
        running = db.execute("SELECT count(*) FROM jobs WHERE state='running'").fetchone()[0]
        if running >= AT_ONCE:
            break
        if row["id"] in ending or row["project"] in resting or row["model"].split(":")[0] in asleep:
            continue
        if is_local(row["model"]):
            busy = [r[0] for r in db.execute("SELECT model FROM jobs WHERE state='running' AND model LIKE 'ollama:%'")]
            if busy and (set(busy) != {row["model"]} or len(busy) >= max(1, at_once(row["model"].partition(":")[2]) - 1)):
                continue
        if row["resume_at"] and datetime.fromisoformat(row["resume_at"]) > moment:
            continue
        if not is_local(row["model"]):
            u = usage.get(row["model"].split(":")[0], Usage())
            if u.percent is not None and u.percent >= NO_NEW:
                if row["state"] == "paused":
                    _wait_more(db, row, u, moment)
                continue
        try:
            with _together(db):
                changed = db.execute("UPDATE jobs SET state='running', resume_at=NULL WHERE id=? AND state=?",
                                     (row["id"], row["state"])).rowcount
                if changed:
                    db.execute("UPDATE job_runs SET begun=?, beat=NULL, empty_checks=0 WHERE job=?", (now(), row["id"]))
                    log.write(db, "job_started", row["project"], row["goal"][:300], agent=row["agent"], job=row["id"],
                              left_pc=not is_local(row["model"]))
        except sqlite3.IntegrityError:
            continue  # another job is already writing in that project
        if changed:
            started.append(get(db, row["id"]))
    return started


def step_done(db: sqlite3.Connection, job: int, next_step: str, usage: Usage = Usage(),
              moment: datetime | None = None) -> str:
    """Call after every step, when its work is saved. Returns go, pause or stop."""
    moment = moment or datetime.now(timezone.utc)
    if not next_step.strip():
        raise ValueError("Write the next step, so the job can go on after a break")
    with _together(db):
        row = get(db, job)
        if row["state"] != "running":
            return "stop"
        steps, seconds = row["steps"] + 1, _seconds(row, moment)
        db.execute("UPDATE jobs SET next_step=? WHERE id=?", (next_step, job))
        db.execute("UPDATE job_runs SET steps=?, seconds=?, begun=?, check_first=0 WHERE job=?",
                   (steps, seconds, moment.isoformat(), job))
        if steps >= row["max_steps"] or seconds >= row["max_minutes"] * 60:
            _end(db, row, "partly", "It reached the limit on its card. Next step: " + next_step)
            return "stop"
        if not is_local(row["model"]) and usage.percent is not None and usage.percent >= PAUSE:
            _pause(db, job, next_step, usage, moment)
            return "pause"
    return "go"


def hit_limit(db: sqlite3.Connection, job: int, usage: Usage = Usage(), moment: datetime | None = None) -> None:
    """The model said it is used up, maybe in the middle of a step. Doesn't cost the job a try."""
    moment = moment or datetime.now(timezone.utc)
    with _together(db):
        row = get(db, job)
        if row["state"] == "running":
            db.execute("UPDATE job_runs SET seconds=?, check_first=1 WHERE job=?", (_seconds(row, moment), job))
            _pause(db, job, row["next_step"] or "Start from the beginning of the card", usage, moment)


def rest(db: sqlite3.Connection, job: int) -> None:
    """Its project is paused. It goes on as soon as the project does, and it costs no try."""
    with _together(db):
        row = get(db, job)
        if row["state"] == "running":
            db.execute("UPDATE job_runs SET seconds=?, check_first=1 WHERE job=?", (_seconds(row, datetime.now(timezone.utc)), job))
            db.execute("UPDATE jobs SET state='paused', next_step=coalesce(next_step,'Start from the beginning of the card'), resume_at=NULL WHERE id=?", (job,))


HELD = "9999-12-31T00:00:00+00:00"  # paused by the owner, so it waits until they say go on


def hold(db: sqlite3.Connection, job: int) -> None:
    """The owner's pause. A running step is saved and looked at again afterwards. It costs no try."""
    rest(db, job)
    with _together(db):
        if not db.execute("UPDATE jobs SET resume_at=? WHERE id=? AND state IN ('waiting','paused')", (HELD, job)).rowcount:
            raise ValueError("That job isn't running or waiting, so it can't be paused")


def go_on(db: sqlite3.Connection, job: int) -> None:
    """Ends the owner's pause of a job. ValueError if the job isn't paused by the owner."""
    with _together(db):
        if not db.execute("UPDATE jobs SET resume_at=NULL WHERE id=? AND state IN ('waiting','paused') AND resume_at=?", (job, HELD)).rowcount:
            raise ValueError("That job isn't paused")


def beat(db: sqlite3.Connection, numbers: list[int]) -> None:
    """A sign of life from each worker that is really there. Without a fresh one a job isn't shown as running."""
    db.executemany("UPDATE job_runs SET beat=? WHERE job=?", [(now(), n) for n in numbers])


def finish(db: sqlite3.Connection, job: int, answer: str, *, whole: bool = True, proof: str = "") -> None:
    """`proof` is what the program itself looked at, such as files that are there. Without it nothing is called done."""
    with _together(db):
        row = get(db, job)
        if row["state"] == "running":
            db.execute("UPDATE job_runs SET proof=? WHERE job=?", (proof or None, job))
            _end(db, row, "done" if whole and proof else "partly", answer)


def out_of_time(db: sqlite3.Connection, job: int) -> None:
    """Ends a job that still runs as partly done, with its next step in the answer."""
    with _together(db):
        row = get(db, job)
        if row["state"] == "running":
            _end(db, row, "partly", "It ran out of time. Next step: " + (row["next_step"] or "start from the beginning of the card"))


def failed(db: sqlite3.Connection, job: int, why: str) -> str:
    """Two tries, then it stops and is shown. Returns waiting or failed."""
    with _together(db):
        row = get(db, job)
        if row["state"] != "running":
            return row["state"]
        tries = row["tries"] + 1
        db.execute("UPDATE jobs SET tries=? WHERE id=?", (tries, job))
        db.execute("UPDATE job_runs SET seconds=?, check_first=1 WHERE job=?",
                   (_seconds(row, datetime.now(timezone.utc)), job))
        if tries < 2:
            db.execute("UPDATE jobs SET state='waiting' WHERE id=?", (job,))
            return "waiting"
        _end(db, row, "failed", why)
        return "failed"


def needs_you(db: sqlite3.Connection, job: int, next_step: str) -> None:
    """An ask was made for this job. It holds its project until the answer."""
    with _together(db):
        row = get(db, job)
        db.execute("UPDATE job_runs SET seconds=? WHERE job=?", (_seconds(row, datetime.now(timezone.utc)), job))
        db.execute("UPDATE jobs SET state='needs_you', next_step=? WHERE id=? AND state='running'", (next_step, job))


def answered(db: sqlite3.Connection, job: int) -> None:
    """Goes back in the queue once no question about it is open."""
    if not db.execute("SELECT 1 FROM asks WHERE job=? AND answer IS NULL", (job,)).fetchone():
        db.execute("UPDATE jobs SET state='paused', next_step=coalesce(next_step,'Go on'), resume_at=NULL"
                   " WHERE id=? AND state='needs_you'", (job,))


def after_restart(db: sqlite3.Connection) -> list[int]:
    """Run once when the app starts. Nothing can still be running, so those jobs were broken off.

    `check_first` tells the lead to look at what was really finished before doing anything again.
    """
    with _together(db):
        broken = [r[0] for r in db.execute("SELECT id FROM jobs WHERE state='running'")]
        for job in broken:
            db.execute("UPDATE jobs SET state='paused', resume_at=NULL,"
                       " next_step=coalesce(next_step,'Start from the beginning of the card') WHERE id=?", (job,))
            db.execute("UPDATE job_runs SET check_first=1, begun=NULL WHERE job=?", (job,))
    return broken


def stop(db: sqlite3.Connection, job: int | None = None) -> list[int]:
    """The stop button. Without a number it stops everything that is going on. Waiting jobs stay."""
    with _together(db):
        rows = db.execute(f"SELECT * FROM jobs WHERE state IN {OPEN} OR id=?" if job is None else
                          "SELECT * FROM jobs WHERE id=? AND state IN ('waiting','running','paused','needs_you')", (job,)).fetchall()
        for row in rows:
            _end(db, row, "stopped", "Stopped by the owner")
    return [r["id"] for r in rows]


def _pause(db, job, next_step, usage, moment):
    resume = (usage.resets_at + AFTER_RESET) if usage.resets_at else moment + timedelta(minutes=WAITS[0])
    db.execute("UPDATE jobs SET state='paused', next_step=?, resume_at=? WHERE id=?",
               (next_step, resume.astimezone(timezone.utc).isoformat(), job))


def _wait_more(db, row, usage, moment):
    """Still used up: wait for the new reset time, or a bit longer each time."""
    if usage.resets_at and usage.resets_at + AFTER_RESET > moment:
        resume = usage.resets_at + AFTER_RESET
    else:
        resume = moment + timedelta(minutes=WAITS[min(row["empty_checks"], len(WAITS) - 1)])
    with _together(db):
        db.execute("UPDATE jobs SET resume_at=? WHERE id=? AND state='paused'",
                   (resume.astimezone(timezone.utc).isoformat(), row["id"]))
        db.execute("UPDATE job_runs SET empty_checks=empty_checks+1 WHERE job=?", (row["id"],))


def _seconds(row, moment):
    begun = datetime.fromisoformat(row["begun"]) if row["begun"] else moment
    return row["seconds"] + max(0.0, (moment - begun).total_seconds())


def _end(db, row, state, answer):
    db.execute("UPDATE jobs SET state=?, answer=?, ended=?, resume_at=NULL WHERE id=?", (state, answer, now(), row["id"]))
    for ask in db.execute("SELECT id FROM asks WHERE job=? AND answer IS NULL", (row["id"],)).fetchall():
        db.execute("UPDATE asks SET answer='no', answered=? WHERE id=?", (now(), ask["id"]))
        log.write(db, "needs_you_done", row["project"], "The job ended", job=row["id"], ask=ask["id"])
    log.write(db, "job_failed" if state == "failed" else "job_finished", row["project"],
              answer[:300], agent=row["agent"], job=row["id"])


class _together:
    """Everything or nothing."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        self.db.execute("BEGIN IMMEDIATE")

    def __exit__(self, wrong, *_):
        self.db.execute("ROLLBACK" if wrong else "COMMIT")
