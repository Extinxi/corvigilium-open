"""Keeps everything going while the app is open: one copy, one loop, no window needed."""
import functools
import os
import threading
import time
import traceback
from datetime import date, datetime

from models import catalog, claude, ollama

from . import backup, better, calendar, checkup, db, documents, faults, guard, helps, jobs, orders, own, paths, recall, record, registry, screen, shared, tasks, team, watch, worker

LOOK = 2            # seconds between looks at the vaults
BEAT = 5            # seconds between the signs of life of running jobs
READ_AGAIN = 60    # seconds between two looks at the chosen folders
SHARED_AGAIN = 6 * 3600
CHECKUP_AGAIN = 30 * 60  # a source that failed is asked again after this


class AlreadyOpen(RuntimeError):
    """Another copy of the app is running already."""
    pass


class OneCopy:
    """A lock that Windows lets go of by itself, also after a crash."""

    def __init__(self):
        self.file = open(paths.data_dir() / "app.lock", "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise AlreadyOpen("Corvigilium is already open") from None

    def close(self):
        self.file.close()


class Engine:
    """`remind` is called with each calendar entry that is due."""

    def __init__(self, remind=lambda entry: None, clock=time.monotonic, *, run_boxed=None, recycle=None, kill=lambda job: None, game=lambda: False, tell=lambda text: None, sight=None):
        self.lock = OneCopy()
        self.remind, self.clock, self.tell = remind, clock, tell  # `tell` says something in the talk
        self.stopping = threading.Event()
        self.problems: dict[str, str] = {}   # part -> what went wrong last time, for the window
        self.game, self.playing, self.again = game, False, False  # `game` says if one is on the screen now
        self.shared = None                   # when the shared calendars were read
        self.checked = None                  # (day, when) of the last checkup
        self.copied = self.saved = None
        self.fresh = 0                       # goes up when notes or the checkup changed, so the window looks again
        self.tools = {"run_boxed": run_boxed, "recycle": recycle, "kill": kill}
        self.workers: dict[int, worker.Worker] = {}
        self.seal = guard.seal()
        self.reader, self.read_at = None, None
        self.eyes = sight and screen.Eyes(sight, lambda: self.playing or self.game())
        self.halted = False                  # the app's own files changed, so no agent may work until a restart
        self.helper = None                   # core/helps.py, put in by the window
        self.tasks = None                    # core/tasks.py, put in by the window, which has the talk
        self.thread = threading.Thread(target=self._run, name="engine", daemon=True)

    def start(self):
        self.thread.start()
        threading.Thread(target=self._heart, name="heartbeat", daemon=True).start()
        if self.eyes:
            self.eyes.start()

    def stop(self):
        self.stopping.set()
        if self.eyes:
            self.eyes.stop()
        self.stop_workers()
        for w in list(self.workers.values()):
            w.thread.join(5)
        if self.thread.is_alive():
            self.thread.join(10)
        if self.reader and self.reader.is_alive():
            self.reader.join(5)
        self.lock.close()

    def _run(self):
        base = db.connect()
        try:
            self._part("restart", lambda: jobs.after_restart(base))
            self._part("tasks", lambda: tasks.after_restart(base))
            watcher = watch.Watcher(base)
            while not self.stopping.is_set():
                self.round(base, watcher)
                self.stopping.wait(LOOK)
        finally:
            base.close()

    def _heart(self):
        """In a thread of its own, because one look at the internet or a big vault can hold up the loop."""
        base = db.connect()
        try:
            while not self.stopping.wait(BEAT):
                self._part("heartbeat", lambda: self.beat(base))
        finally:
            base.close()

    def beat(self, base):
        jobs.beat(base, [n for n, w in list(self.workers.items()) if w.thread.is_alive()])

    def round(self, base, watcher):
        """One turn. A part that fails is noted and tried again, and never stops the rest."""
        self._part("search", lambda: self._search(watcher))
        self._read_documents()
        self._part("reminders", lambda: [self.remind(e) for e in calendar.reminders(base)])
        self._part("game", lambda: self._game(base))
        self._part("shared calendars", lambda: self._shared(base))
        self._part("checkup", lambda: self._checkup(base))
        self._part("daily copy", lambda: self._daily(base))
        self._part("jobs", lambda: self._jobs(base))
        self._part("faults", faults.tidy)
        self._part("helps", lambda: self.helper and self.helper.round(base, shared.local_only(base)))
        self._part("tasks", lambda: self.tasks and not self.halted and self.tasks.round(base))

    def stop_workers(self):
        """The stop button. Safe from any thread."""
        if self.tasks:
            self.tasks.stop()
        for w in list(self.workers.values()):
            threading.Thread(target=w.stop, daemon=True).start()

    def _game(self, base):
        """A game gets the graphics card. Afterwards the chosen model is loaded again if it was there before."""
        now = self.game()
        if now == self.playing:
            return
        self.playing = now
        if now:
            model = catalog.get(base, "model.chosen") or catalog.STANDARD
            if model == catalog.AUTO:
                try:
                    model = catalog.auto(base, "")["id"]
                except catalog.NotAvailable:
                    model = ""
            busy = base.execute("SELECT 1 FROM jobs WHERE state='running' AND model LIKE 'ollama:%'").fetchone()
            for r in base.execute("SELECT id FROM jobs WHERE state='running' AND model LIKE 'ollama:%'").fetchall():
                jobs.rest(base, r["id"])  # saved, and it goes on after the game
            for w in list(self.workers.values()):
                if jobs.is_local(jobs.get(base, w.number)["model"]):
                    threading.Thread(target=self._after_worker, args=(w, model), daemon=True).start()
            self.again = bool(busy) or catalog.let_go(model)
        elif self.again:
            catalog.wake(base)

    def _after_worker(self, w, chosen):
        """A local agent stops when a game starts, and then its model leaves the graphics card."""
        w.stop()
        w.thread.join(20)
        for model in {getattr(w, "job", {}).get("model", chosen), chosen}:
            if self.playing:
                catalog.let_go(model)

    def _shared(self, base):
        if (self.shared is None or self.clock() - self.shared >= SHARED_AGAIN) and not shared.local_only(base):
            self.shared = self.clock()
            if shared.links(base):
                shared.refresh(base)
                self.fresh += 1

    def _jobs(self, base):
        local_only = shared.local_only(base)
        if local_only:  # what runs with Claude is saved and waits, which costs no try
            for r in base.execute("SELECT id FROM jobs WHERE state='running' AND model NOT LIKE 'ollama:%'").fetchall():
                jobs.hit_limit(base, r["id"])
        silent = registry.paused()
        for r in base.execute("SELECT id, project FROM jobs WHERE state='running'").fetchall():
            if r["project"] in silent:  # its work is saved and goes on when the project is unpaused
                jobs.rest(base, r["id"])
        for number, w in list(self.workers.items()):
            if not w.thread.is_alive():
                del self.workers[number]
                if jobs.get(base, number)["state"] == "running":
                    jobs.failed(base, number, "It broke off")
                self._sealed(base)
                if not self.halted:
                    orders.check_after(base, number)
                    team.after(base, number)
                    job = jobs.get(base, number)
                    if job["agent"] == "checker" and own.root_job(job) != number and own.is_own(job["project"]) and job["state"] != "stopped":
                        threading.Thread(target=self._propose, args=(own.root_job(job),), daemon=True).start()
                words = orders.report(base, number)
                if words:
                    threading.Thread(target=self.tell, args=(words,), daemon=True).start()  # it may be read aloud
                self.fresh += 1
            elif jobs.get(base, number)["state"] != "running":
                w.stop()
        if self.halted or not base.execute("SELECT 1 FROM jobs WHERE state IN ('waiting','paused')").fetchone():
            return
        self._sealed(base)
        if self.halted:
            return
        resting = {p["id"] for p in registry.projects(registry.load()) if p["state"] in ("waiting", "missing")}
        asleep = set() if catalog.get(base, "claude.signed_in") == "yes" and not local_only else {"claude"}
        asleep |= {"ollama"} if self.playing else set()
        for job in jobs.start_next(base, {"claude": claude.usage()}, resting=resting, asleep=asleep, ending={n for n, w in self.workers.items() if w.thread.is_alive()}):
            tools = self.tools
            try:
                if own.is_own(job["project"]):
                    own.prepare(own.root_job(job))
                    tools = {**tools, "run_boxed": tools["run_boxed"] and functools.partial(tools["run_boxed"], programs=own.APP)}
                w = worker.Worker(job["id"], orders.scope_of(job), **tools)
            except Exception as e:  # it is marked as running already, and nobody would ever end it
                jobs.failed(base, job["id"], f"It couldn't begin: {type(e).__name__}: {e}"[:300])
                continue
            self.workers[job["id"]] = w
            w.start()
        self.beat(base)

    def _propose(self, job):
        """The app's own tests take about half a minute in the closed box, so not in the loop."""
        base, run = db.connect(), self.tools["run_boxed"]
        try:
            self.tell(own.propose(base, job, run and functools.partial(run, programs=own.APP)))
            self.fresh += 1
        except Exception as e:
            self.tell(f"The change to Corvigilium couldn't be checked, so it isn't offered: {type(e).__name__}")
        finally:
            base.close()

    def _sealed(self, base):
        if not self.halted and guard.seal() != self.seal:
            self.halted = True
            self.stop_workers()
            jobs.stop(base)
            raise RuntimeError("The app's own files changed, so the agents are stopped. Restart Corvigilium if you or an update did it")

    def _part(self, name, work):
        try:
            work()
            self.problems.pop(name, None)
        except Exception as e:
            if name not in self.problems:
                self._note(name)
            self.problems[name] = f"{type(e).__name__}: {e}"

    def _note(self, name):
        with open(paths.data_dir() / "problems.log", "a", encoding="utf-8") as f:
            f.write(f"{db.now()} {name}\n{traceback.format_exc()}\n")

    def _read_documents(self):
        """In a thread of its own, because a large file takes seconds. Not while a game runs."""
        if self.playing or self.reader and self.reader.is_alive() or self.read_at and self.clock() - self.read_at < READ_AGAIN:
            return
        self.reader = threading.Thread(target=self._part, args=("documents", self._read_some), daemon=True)
        self.reader.start()

    def _read_some(self):
        base = db.connect()
        try:
            more = bool(documents.sync(base))
            try:  # when no model is in use, the graphics card reads it all in minutes instead of hours
                free = all("embed" in m for m in ollama.loaded())
            except (OSError, RuntimeError, ValueError):
                free = False
            more = recall.read_on(base, 20 if free else 5, gpu=free) or more
            self.read_at = self.clock() - (READ_AGAIN if more and free else READ_AGAIN - 15 if more else 0)  # more to read: go on soon, with a rest for the processor
        finally:
            base.close()

    def _search(self, watcher):
        if watcher.round():
            self.fresh += 1

    def _checkup(self, base):
        """Once a day, also when the app was closed in the morning. Then only what failed."""
        day = date.today()
        if not self.checked or self.checked[0] != day:
            have = {r["source"] for r in base.execute("SELECT source FROM checks WHERE day=? AND result<>'failed'", (day.isoformat(),))}
            missing = [s for s in checkup.SOURCES if s not in have]
        elif self.clock() - self.checked[1] >= CHECKUP_AGAIN:
            missing = [r["source"] for r in base.execute("SELECT source FROM checks WHERE day=? AND result='failed'", (day.isoformat(),))]
        else:
            return
        self.checked = (day, self.clock())
        if missing:
            checkup.run(base, day, missing)
            self.fresh += 1

    def _daily(self, base):
        day = date.today().isoformat()
        if self.copied != day:
            db.daily_copy(base, paths.data_dir() / "copies", day)
            record.tidy(base)
            better.tidy(base)
            for name in better.new_models(base, [m["name"] for m in catalog.everything(base)["models"] if m["where"] == "local" and m["ready"]]):
                helps.offer(base, "better", f"model {name}", f"There is a new model here, {name}. To see whether it is better on your kind of requests, say: test the model {name}")
            got = better.weekly(base, datetime.now())
            if got:
                helps.offer(base, "better", f"better {day}", f"This week's list of what I should do better is ready, {len(got)} point{'s' * (len(got) != 1)}. Say: show the weekly list")
            self.copied = day
        if self.saved != day and not self.playing:
            self.saved = day  # once a day, also when it fails. Then `problems` tells the window
            if not (backup.folder(base) / f"{backup.NAME} {day}.zip").exists():
                backup.make(base)
