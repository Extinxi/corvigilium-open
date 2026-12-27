"""Everything the window may ask for. The window has no rules, files or database of its own.

pywebview calls each method in a new thread, so every call borrows a database connection and gives it back.
Every answer is {"ok": true, "data": ...} or {"ok": false, "say": "one plain sentence"}.
Clicks in the window are the owner's. Nothing an agent or a web page writes may reach these methods.
"""
import base64
import functools
import json
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core import backup, better, calendar, checkup, connect, crew, db, files, groups, guard, hands, helps, index, jobs, log, memory, orders, own, paths, plain, record, registry, said, screen, shared, tasks, team, truth, understand, version, worker, works
from core.route import Corvus
from models import catalog, claude, ollama

LIT_DAYS = 14
PLAIN = (catalog.NotAvailable, registry.RegistryError, RuntimeError, ValueError, KeyError, PermissionError)


def answers(method):
    """Gives a window method a database connection, and answers with ok and data, or a plain sentence on failure."""
    @functools.wraps(method)
    def call(self, *a, **k):
        try:
            self._own.db = self._free.pop()
        except IndexError:
            self._own.db = db.connect(shared=True)
        try:
            return {"ok": True, "data": method(self, *a, **k)}
        except PLAIN as e:
            return {"ok": False, "say": str(e.args[0]) if e.args else "That didn't work"}
        except Exception as e:  # never a technical message on the screen
            self._engine_problem(method.__name__, e)
            return {"ok": False, "say": "That didn't work"}
        finally:
            self._free.append(self._own.db)
            del self._own.db
    return call


class Bridge:
    """The methods the main window may call."""
    def __init__(self, programs, engine=None, recycle=None):
        self._recycle, self._voice = recycle, None
        self._programs, self._engine = programs, engine
        self._own, self._free = threading.local(), []
        self._talk, self._waking = threading.Lock(), threading.Lock()
        self._corvus = Corvus(None, programs)
        self._corvus.step = self._stepped
        self._learning = None
        self._corvus.app = self._for_corvus
        self._writing = self._step = ""      # what the answer is so far, and what is being done for it
        self._heard = None                   # the newest thing said by voice, for the window
        self._corvus.control.tell_later = self._tell_later
        self._corvus.recycle = recycle
        self._corvus.rewrite = plain.rewrite
        self._corvus.meaning = understand.plan
        if engine:
            engine.tell = self._tell_later
            self._corvus.eyes = engine.eyes
            engine.helper = helps.Helper(self._tell_quietly, self._moment)
            engine.helper.deep = True
            engine.tasks = tasks.Runner(self._corvus, lambda text: self._tell_quietly(text, not self._moment().busy and not self._moment().away), lambda: engine.playing or engine.game())
            self._corvus.run_boxed, self._corvus.kill_box = engine.tools["run_boxed"], engine.tools["kill"]
        self._notify = lambda text: None     # app.py puts in the box by the clock
        self._quit = lambda: None            # app.py puts in how
        self._restart = lambda: None         # app.py puts in how
        self._window = lambda what: None     # app.py puts in how
        self._small = lambda show: None      # app.py puts in how
        self._bring = lambda show: None      # app.py: the big window comes up and shows a page
        self._code = None                    # and the code window
        self._pick_file = lambda save: None  # app.py puts in the Windows box
        self._pick_folder = lambda: None
        self._starts = ""                    # the command that starts the app with Windows

    @property
    def _db(self) -> sqlite3.Connection:
        return self._own.db

    def _tell_later(self, text):
        """Something Corvus says without being asked just now, such as a timer that ends. It has its own thread."""
        base = db.connect()
        try:
            said.save(base, "corvus", text)
        finally:
            base.close()
        self._notify(text)
        if self._voice and self._voice.state == "ready":
            self._voice.speak(text)

    def _tell_quietly(self, text, loud=False):
        """In the talk without a sound. `loud` adds the box by the clock, and only core/helps.py decides that."""
        base = db.connect()
        try:
            said.save(base, "corvus", text, secretly=calendar.names_private(base, text))
        finally:
            base.close()
        if loud:
            self._notify(text)

    def _moment(self):
        from apps import sight, windows
        signs = sight.signs()
        game = bool(self._engine and (self._engine.playing or self._engine.game()))
        return helps.Moment(tasks.clock(), signs["still"], game, windows.in_a_call(), windows.fills_the_screen())

    @answers
    def helps_settings(self):
        dropped = helps.off(self._db)
        return {"morning": helps.on(self._db, "morning"), "evening": helps.on(self._db, "evening"), "most": helps.most(self._db),
                "off": [{"kind": k, "name": helps.KINDS[k]} for k in dropped], "watches": [dict(r) for r in self._db.execute("SELECT id, what, kind, target, until FROM watches WHERE state='on' ORDER BY id")],
                "offers": [dict(r) for r in self._db.execute("SELECT id, kind, text, due FROM offers WHERE answer IS NULL ORDER BY id DESC LIMIT 12")]}

    @answers
    def helps_set(self, what: str, value=None):
        """morning, evening, most, a kind to turn on again, or a watch to stop."""
        if what in ("morning", "evening"):
            catalog.put(self._db, f"helps.{what}", "on" if value else "off")
        elif what == "most":
            catalog.put(self._db, "helps.most", str(max(0, min(10, int(value)))))
        elif what == "again" and value in helps.KINDS:
            helps.turn_on(self._db, value)
        elif what == "stop watching":
            self._db.execute("UPDATE watches SET state='stopped' WHERE id=?", (int(value),))
        else:
            raise ValueError("There is no such setting")

    @answers
    def offer_answer(self, number: int, word: str):
        return helps.answer(self._db, int(number), word, tasks.clock())

    def _for_corvus(self, name, *a):
        """A switch in the window that was asked for in words. In a thread of its own, as a click would be. Gives what went wrong, or None."""
        got = {}
        work = threading.Thread(target=lambda: got.update(getattr(self, name)(*a)), daemon=True)
        work.start()
        work.join(20)
        return None if got.get("ok") else got.get("say") or "That didn't work"

    def _close(self):
        if self._learning:
            self._learning.cancel()
        self._corvus._close_claude()
        while self._free:
            self._free.pop().close()

    def _setting(self, key):
        base = db.connect()
        try:
            return catalog.get(base, key)
        finally:
            base.close()

    def _engine_problem(self, name, e):
        if self._engine:
            self._engine.problems[f"window: {name}"] = f"{type(e).__name__}: {e}"

    # --- the dashboard and the universe ---

    @answers
    def begin(self):
        """The present state. The window asks for newer events from `last` after this."""
        data = registry.load()
        last, fresh = log.last_id(self._db), self._fresh()  # first, so nothing that happens meanwhile is missed
        return {"last": last, "fresh": fresh, "buildings": data.get("buildings", []), "groups": data.get("groups", []),
                "symbols": registry.symbols(data), "homes": self._homes(),
                "working": [{k: r[k] for k in ("job", "project", "agent", "model", "goal")} | {"team": (team.of(self._db, r["job"]) or {"id": 0})["id"]} for r in self._db.execute("SELECT * FROM jobs JOIN job_runs ON job=id WHERE state='running'") if truth.alive(r)],
                "talk": said.last(self._db, 30), "problems": dict(self._engine.problems) if self._engine else {}}

    @answers
    def newer(self, last: int):
        """New events, and a number that goes up when notes or the checkup changed without one."""
        said_last = self._db.execute("SELECT coalesce(max(id),0) FROM said").fetchone()[0]
        return {"fresh": self._fresh(), "events": log.newer_than(self._db, int(last)), "said": said_last,
                "voice": {"state": self._voice.state, "name": self._voice.name_on, "hears": self._voice.hears, "so_far": self._voice.so_far if self._voice.state == "listening" else ""} if self._voice else {"state": "off", "name": False, "hears": False, "so_far": ""},
                "local_only": shared.local_only(self._db), "sees": bool(self._engine and self._engine.eyes and self._engine.eyes.watching), "spoken": self._heard, "step": self._step, "crew": list(crew.LIVE), "writing": self._writing,
                "version": version.STARTED, "update": version.here() not in ("", version.STARTED)}

    @answers
    def restart(self):
        """Closes this copy and opens the newest one. Closing the window only hides it."""
        self._code_saved()
        self._restart()

    def _code_saved(self):
        if self._code and self._code.bridge.unsaved_files:
            self._code.open()
            raise ValueError("Save the open files in the code window first")

    @answers
    def code_open(self, terminal: bool = False):
        """The code window, or with `terminal` only its PowerShell. The page can open it, but never write in it."""
        if not self._code:
            raise ValueError("The code window can't be opened here")
        self._code.open(bool(terminal))

    @answers
    def window_do(self, what: str):
        """The three buttons at the top of the page, because the window has no title bar. Close only hides it."""
        if what not in ("min", "max", "close", "full", "normal"):
            raise ValueError("The window can't do that")
        self._window(what)

    @answers
    def quit(self):
        """Really ends the app. The X, and Close in the window's own menu, only hide it."""
        self._code_saved()
        self._quit()

    @answers
    def talk(self):
        return said.last(self._db, 30)

    @answers
    def talk_find(self, words: str):
        return sorted(said.search(self._db, words, 40, all_words=True), key=lambda r: r["id"])

    def _fresh(self):
        return self._engine.fresh if self._engine else 0

    @answers
    def homes(self):
        return self._homes()

    def _homes(self):
        data = registry.load()
        used = {p: datetime.fromisoformat(at) for p, at in log.last_used(self._db).items()}
        for r in self._db.execute("SELECT vault, path, mtime FROM note_files"):  # before the log had anything in it
            p = registry.project_of_note(data, r["vault"], r["path"])
            at = datetime.fromtimestamp(r["mtime"] / 1e9, timezone.utc)
            if p and (p not in used or at > used[p]):
                used[p] = at
        since = datetime.now(timezone.utc) - timedelta(LIT_DAYS)
        silent = registry.paused(data)
        needs = dict(self._db.execute("SELECT project, count(*) FROM asks WHERE answer IS NULL GROUP BY project").fetchall())
        broken = {r["project"] for r in self._db.execute(  # until a newer job there has finished
            "SELECT project, type, max(id) FROM events WHERE type IN ('job_failed','job_finished') GROUP BY project") if r["type"] == "job_failed"}
        return [{"id": p["id"], "name": p["name"], "state": registry.word(p["state"]), "draft": p.get("draft", False), "rooms": p.get("rooms", []),
                 "symbol": p.get("symbol"), "means": p.get("means"), "group": (registry.group_of(data, p) or {}).get("id"), "place": registry.place(data, p),
                 "home": p["home"], "lit": p["id"] in used and used[p["id"]] >= since and p["id"] not in silent,
                 "used": used[p["id"]].isoformat() if p["id"] in used else None,
                 "needs": 0 if p["id"] in silent else needs.get(p["id"], 0), "failed": p["id"] in broken and p["id"] not in silent} for p in registry.projects(data)]

    @answers
    def project(self, project_id: str):
        """One apartment: what it is, its notes as linked dots, its days and its latest events."""
        data = registry.load()
        p = next((p for p in registry.projects(data) if p["id"] == project_id), None)
        if not p:
            raise ValueError("I don't know that project")
        notes = [{"vault": r["vault"], "path": r["path"], "title": r["path"].rsplit("/", 1)[-1][:-3]}
                 for r in self._db.execute("SELECT vault, path FROM note_files WHERE vault=? ORDER BY path", (p["vault"],))
                 if registry.project_of_note(data, r["vault"], r["path"]) == project_id]
        mine = {(n["vault"], n["path"]) for n in notes}
        links = [list(r) for r in self._db.execute("SELECT * FROM links WHERE vault=?", (p["vault"],))
                 if (r[0], r[1]) in mine and (r[2], r[3]) in mine]
        events = [dict(r) for r in self._db.execute("SELECT * FROM events WHERE project=? OR to_project=? ORDER BY id DESC LIMIT 30", (project_id, project_id))]
        days = [e for e in calendar.between(self._db, date.today(), date.today() + timedelta(60)) if e.get("project") == project_id]
        return {**p, "state": registry.word(p["state"]), "notes": notes, "links": links, "events": events, "days": days}

    @answers
    def pause(self, project_id: str, on: bool):
        """A paused project says nothing by itself until it is unpaused."""
        said_ = registry.pause(project_id, bool(on))
        log.write(self._db, "file_changed", project_id, "Paused" if on else "Unpaused")
        return said_

    @answers
    def note(self, vault: str, path: str):
        root = registry.vault_dirs(registry.load()).get(vault)
        if not root or not path.lower().endswith(".md"):
            raise ValueError("That isn't a note")
        decision = guard.decide(guard.Action("read", "librarian", "", str(root / path)))
        if decision.verdict != "allow":
            raise PermissionError(decision.why)
        with open(decision.path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read(200_000)
        return {"vault": vault, "path": path, "text": text, "linked": index.linked(self._db, vault, path)}

    # --- today ---

    @answers
    def today(self, again: bool = False):
        t = checkup.run(self._db) if again else checkup.read(self._db)
        for j in t["jobs"]:
            j["can_undo"] = bool(self._recycle) and hands.can_undo(j["id"])
        return t

    @answers
    def answer(self, ask: int, yes: bool):
        why = guard.answer(self._db, int(ask), bool(yes), spoken=False)
        if why:
            raise ValueError(why)
        orders.done(self._db, int(ask))
        if not yes:
            return None
        with self._talk:  # the same Corvus, so the stop button reaches it
            self._corvus.db, self._corvus.stopped = self._db, False
            done = self._corvus.do_asked(int(ask))
        return done and done.text

    @answers
    def change(self, ask: int):
        """A change to Corvigilium that waits for a click: every line of it."""
        return own.shown(self._db, int(ask))

    # --- talking ---

    @answers
    def hear(self, text: str, files: list | None = None):
        self._writing = ""
        try:
            return self._hear(text, files=files or (), part=self._part)
        finally:
            self._writing = self._step = ""

    def _part(self, text):
        self._writing = text  # checked sentences only (core/truth.py)

    def _stepped(self, words):
        self._step = words

    @answers
    def file_add(self, name: str, content: str, local_only: bool = False):
        """From paste, drag and drop or the button in the window. `content` is base64."""
        return self._corvus.add_file(name, base64.b64decode(content, validate=True), bool(local_only))

    @answers
    def file_local(self, ident: str, on: bool):
        return files.set_local_only("talk", ident, bool(on)).local_only

    @answers
    def file_drop(self, ident: str):
        self._corvus.drop_file(ident)

    def _hear(self, text, **how):
        if not text.strip() and not how.get("files"):
            raise ValueError("Write something first")
        if not self._talk.acquire(blocking=False):
            if text.strip(" .!").casefold() == "stop":
                self._corvus.stop()
                return {"text": "Stopped", "by": "command"}
            raise RuntimeError("I'm still answering. Say stop if I should stop")
        try:
            self._corvus.db = self._db
            with ollama.first():
                return vars(self._corvus.hear(text, **how))
        finally:
            self._talk.release()
            self._learn_soon()

    def _learn_soon(self):
        """The memory grows a minute after the last word, so it never makes an answer wait."""
        if self._learning:
            self._learning.cancel()

        def work():
            if self._talk.locked():
                return
            base = db.connect()
            try:
                self._corvus.learn(base)
            except Exception as e:
                self._engine_problem("learn", e)
            finally:
                base.close()
        self._learning = threading.Timer(60, work)
        self._learning.daemon = True
        self._learning.start()

    @answers
    def stop(self):
        """The stop button: the answer that is being made, and every running job."""
        self._corvus.stop()
        if self._voice:
            self._voice.quiet()
        ended = jobs.stop(self._db)
        if self._engine:
            self._engine.stop_workers()
        return ended

    # --- voice ---

    @answers
    def _spoken(self, text, part=None):
        """What was heard, on its way to an answer. Called by voice/talk.py, not by the window."""
        if not self._talk.acquire(blocking=False):  # a written request is running
            if text.strip(" .!").casefold() == "stop":
                self._corvus.stop()
            self._talk.acquire()
        try:
            self._corvus.db = self._db  # inside the lock, or the running answer goes on with this thread's connection
            with ollama.first():
                reply = self._corvus.hear(text, spoken=True, part=part)
        finally:
            self._talk.release()
        self._learn_soon()
        self._heard = {"n": (self._heard or {"n": 0})["n"] + 1, "heard": text, "reply": vars(reply)}
        return reply

    @answers
    def talk_start(self):
        self._need_voice().press()

    @answers
    def talk_stop(self):
        """The answer, or nothing if nobody spoke. It is spoken too."""
        got = self._need_voice().release()
        return {"heard": got[0], **vars(got[1])} if got else None

    @answers
    def talk_name(self, on: bool):
        """Listens for its name all the time, only after this has been turned on."""
        self._need_voice().listen_for_name(bool(on))
        catalog.put(self._db, "voice.name", "on" if on else "off")

    def _need_voice(self):
        if not self._voice or self._voice.state == "off":
            raise ValueError("The voice isn't ready yet" if self._voice and not self._voice.problem else "The voice doesn't work on this PC yet")
        return self._voice

    # --- agents ---

    @answers
    def agents(self):
        """The newest jobs, and what each agent is."""
        rows = self._db.execute("SELECT * FROM jobs JOIN job_runs ON job=id ORDER BY id DESC LIMIT 50").fetchall()
        return {"groups": [{k: g[k] for k in ("id", "name", "means")} for g in groups.GROUPS], "agents": [{"id": a, "group": groups.of(a), **worker.sheet(a)} for a in orders.WHO], "jobs": [{**dict(r), "says": truth.state(r), "line": truth.line(r), "held": r["resume_at"] == jobs.HELD, "local": jobs.is_local(r["model"]), "team": (team.of(self._db, r["id"]) or {"goal": ""})["goal"]} for r in rows],
                "halted": bool(self._engine and self._engine.halted)}

    @answers
    def order(self, agent: str, project: str, goal: str):
        return orders.order(self._db, agent, project, goal)

    @answers
    def job_do(self, what: str, job: int, text: str = ""):
        """Pause, go on, stop, or say something to one agent."""
        if what == "tell":
            return team.tell(self._db, int(job), text)
        {"pause": jobs.hold, "go": jobs.go_on, "stop": jobs.stop}[what](self._db, int(job))

    @answers
    def works(self):
        return works.listing(self._db)

    @answers
    def work(self, number: int, n: int | None = None):
        return works.shown(self._db, int(number), n and int(n))

    @answers
    def work_edit(self, number: int, content: str):
        """The owner's own change to a page, or an older version that comes back. It becomes a new version."""
        w = works.get(self._db, int(number))
        if w["kind"] != "page":
            raise ValueError("Say what to change, and I make the file again")
        if not content.strip():
            raise ValueError("Write something first")
        return works.keep(self._db, w["kind"], w["name"], content, work=w["id"], by="you")["n"]

    @answers
    def work_save(self, number: int, n: int | None = None):
        """A page goes to Downloads as a normal file. A document has its place already. Neither is opened."""
        w = works.get(self._db, int(number), n and int(n))
        if w["kind"] != "page":
            return w["place"]
        folder, name = paths.personal()["Downloads"], files.safe_name(w["name"])
        place, i = folder / f"{name}.html", 2
        while place.exists():
            place, i = folder / f"{name} {i}.html", i + 1
        place.write_text(works.page(w["content"]).replace(works.CLOSED, ""), encoding="utf-8")
        return str(place)

    @answers
    def undo_job(self, job: int):
        if not self._recycle:
            raise ValueError("The Recycle Bin can't be used here")
        return hands.undo(self._db, int(job), self._recycle)

    @answers
    def sign_in(self):
        """Opens the browser for Claude. Takes as long as the owner takes."""
        good = claude.sign_in()
        catalog.put(self._db, "claude.signed_in", "yes" if good else "no")
        if not good:
            raise ValueError("You aren't signed in to a Claude subscription yet")
        return "Signed in"

    @answers
    def ask_claude(self, text: str):
        """The button under an answer that needs Claude. The click is the yes, for this one question."""
        return self._hear(text, claude=True)

    @answers
    def local_table(self):
        """What works without Claude, with which model, and the known limits. Filled from tests on this PC (core/local.json)."""
        table = json.loads((Path(__file__).parents[1] / "core/local.json").read_text(encoding="utf-8"))
        there = {m["name"] for m in catalog.everything(self._db)["models"] if m["where"] == "local"}
        return {**table, "rows": [{**r, "missing": bool(r["model"]) and r["model"] not in there} for r in table["rows"]]}

    @answers
    def how_well(self):
        """Real numbers: how much succeeded, how fast, by which model, and what still fails."""
        better.look_back(self._db)
        return {**better.numbers(self._db), "list": better.groups(self._db)}

    @answers
    def models(self):
        now = catalog.everything(self._db)
        return {**now, "models": [{"id": catalog.AUTO, "name": "Auto", "logo": catalog.AUTO, "where": "local", "ready": True, "size_gb": 0,
                                   "best": "Picks the best model for each question. Local when that is good enough, Claude for long, hard work", "speed": None}, *now["models"]]}

    @answers
    def memory(self):
        """The switch, the models that only read it, and what is remembered."""
        note = memory.file()
        return {"grows": memory.grows(self._db), "quiet": memory.quiet(self._db), "lines": memory.lines(self._db),
                "vault": registry.load()["hub"], "path": memory.NOTE if note.is_file() else None}

    @answers
    def memory_set(self, on: bool, model: str | None = None):
        if model:
            memory.set_model(self._db, str(model), bool(on))
        else:
            catalog.put(self._db, "memory.grows", "on" if on else "off")

    @answers
    def choose_model(self, model_id: str):
        return catalog.choose(self._db, model_id)

    @answers
    def commands(self):
        """Everything Corvus can be told to do, straight from the cards, so it is never out of date."""
        cards = self._corvus.cards
        out = [{"name": g["name"], "say": [{"text": s, "about": "", "tried": True} for s in g["say"]]} for g in cards["also"]]
        for a in cards["apps"]:
            out.append({"name": a["name"], "say": [{"text": c["say"][0].replace("_}", "}"), "about": c.get("about", ""), "tried": c.get("state", a["state"]) == "tested"}
                                                   for c in a["commands"] if c["say"]]})
        return out

    @answers
    def wake(self):
        """Called when the owner comes to the window, so the first answer isn't slow."""
        if not self._waking.acquire(blocking=False):
            return None
        try:
            if self._corvus.warm_up(self._db):
                return "Claude"
            corvus = Corvus(self._db, self._programs)
            return catalog.wake(self._db, corvus.instructions, corvus.tool_list)
        finally:
            self._waking.release()

    @answers
    def set_look(self, look: str):
        """The dots, or the plain page for a PC that is busy or can't draw it."""
        if look not in ("dots", "plain"):
            raise ValueError("There are the dots and the plain page")
        catalog.put(self._db, "look", look)

    # --- calendar ---

    @answers
    def days(self, first: str, last: str):
        a, b = date.fromisoformat(first), date.fromisoformat(last)
        if not 0 <= (b - a).days <= 400:
            raise ValueError("Ask for a year at most")
        return calendar.between(self._db, a, b)

    @answers
    def day_add(self, title: str, starts: str, ends: str | None = None, more: dict | None = None):
        allowed = ("repeats", "remind_minutes", "project", "place", "details")
        return calendar.add(self._db, title, starts, ends, **{k: v for k, v in (more or {}).items() if k in allowed})

    @answers
    def day_remove(self, uid: str, only: str | None = None):
        calendar.remove(self._db, uid, only)

    @answers
    def shared_calendars(self):
        """Without the links: they can be as secret as a password."""
        return [{"name": x["name"], "problem": x["problem"]} for x in shared.links(self._db)]

    @answers
    def share_add(self, name: str, link: str):
        return shared.add(self._db, name, link)

    @answers
    def share_remove(self, name: str):
        shared.remove(self._db, name)

    @answers
    def calendar_save(self):
        """The owner picks the place in a normal Windows box. None if it was closed."""
        place = self._pick_file(save=True)
        if place:
            Path(place).write_bytes(calendar.export(self._db))
        return place

    @answers
    def local_only(self, on: bool):
        catalog.put(self._db, "local_only", "on" if on else "off")

    @answers
    def front(self):
        """One line for the small window: what Corvus sees behind it."""
        self._corvus.db = self._corvus.db or self._db
        eyes = self._engine and self._engine.eyes
        if not eyes or not screen.on(self._db):
            return "Corvus doesn't see your screen. Turn it on in Settings"
        seen = screen.fresh(eyes.sight, 1.5) or eyes.now
        if not seen:
            return "There is no window in front"
        if seen["shut"]:
            return "The window in front is private, so Corvus can't see it"
        marked = " ".join(seen["marked"].split())
        return f"Sees: {seen['title'][:90]}" + (f"  ·  marked: {marked[:60]}" if marked else "")

    @answers
    def small_hide(self):
        self._small(False)

    @answers
    def bring(self, show: dict):
        """From the small window: what it can't show itself comes up in the big one."""
        self._small(False)
        self._bring(dict(show))

    @answers
    def screen_settings(self):
        rows = self._db.execute("SELECT count(*) FROM seen").fetchone()[0]
        return {"on": screen.on(self._db), "there": bool(self._engine and self._engine.eyes), "hours": screen.hours(self._db), "rows": rows, "claude": screen.may_leave(self._db) == "yes"}

    @answers
    def screen_set(self, what: str, value: bool = False):
        """watch, claude, or delete, which removes everything that was read from the screen."""
        if what == "watch":
            screen.set_on(self._db, bool(value))
        elif what == "claude":
            catalog.put(self._db, "screen.claude", "yes" if value else "no")
        elif what == "delete":
            return screen.forget(self._db, all_=True)
        else:
            raise ValueError("There is no such setting")

    @answers
    def record(self, back: int = 0):
        """What was done on a day, from the record: today, or so many days back."""
        day = date.today() - timedelta(days=max(0, min(90, int(back))))
        return {"day": f"{day:%A} {day.day} {day:%B}", "back": int(back), "rows": record.on(self._db, day, day)[::-1]}

    @answers
    def record_undo(self, number: int):
        if not self._recycle:
            raise ValueError("The Recycle Bin can't be used here")
        return record.undo(self._db, int(number), self._recycle)

    @answers
    def always_settings(self):
        from apps import machine
        done = backup.last(self._db)
        return {"starts": machine.with_windows(), "folder": str(backup.folder(self._db)), "last": done.get("at", "").replace("T", " ")[:16], "mb": round(done.get("size", 0) / 1e6, 1),
                "problem": (self._engine.problems if self._engine else {}).get("daily copy", "")}

    @answers
    def always_set(self, what: str, value: bool = False):
        """starts, folder (the owner picks it in the Windows box), or backup now."""
        if what == "starts":
            from apps import machine
            if not self._starts:
                raise ValueError("This copy of the app can't be started by Windows")
            catalog.put(self._db, "start.windows", "on" if value else "off")
            return machine.with_windows(self._starts, bool(value))
        if what == "folder":
            place = self._pick_folder()
            return place and str(backup.choose(self._db, place))
        if what == "now":
            return str(backup.make(self._db))
        raise ValueError("There is no such setting")

    @answers
    def connectors(self):
        """Without addresses and commands, which can hold a secret."""
        return [{"name": r["name"], "on": r["on"], "where": "on the internet" if r.get("address") else "on this PC",
                 "tools": [{"name": n, "about": t["about"][:160], "looks": t["looks"], "may": t["may"]} for n, t in sorted(r["tools"].items())]} for r in connect.listed(self._db)]

    @answers
    def connector_set(self, what: str, name: str, value=None, tool: str = ""):
        """add (value: address or command), on, off, may, not, remove. Only from Settings: no model reaches this."""
        if what == "add":
            connect.add(self._db, name, str(value))
        elif what in ("on", "off"):
            connect.switch(self._db, name, what == "on")
        elif what in ("may", "not"):
            connect.may(self._db, name, tool, what == "may")
        elif what == "remove":
            connect.remove(self._db, name)
        else:
            raise ValueError("There is no such setting")

    @answers
    def day_undo(self):
        return calendar.undo(self._db)
