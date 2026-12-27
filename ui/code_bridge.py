"""What the code window can ask for. A class of its own, so the main page, Corvus and the agents never get at the terminal or at Git."""
import functools
import subprocess
import threading

from core import code, db, jobs

PLAIN = (ValueError, RuntimeError, KeyError, PermissionError)


def answers(method):
    """Makes a method answer with ok and data, or with a plain sentence when it fails."""
    @functools.wraps(method)
    def call(self, *a, **k):
        try:
            return {"ok": True, "data": method(self, *a, **k)}
        except PLAIN as e:
            return {"ok": False, "say": str(e.args[0]) if e.args else "That didn't work"}
        except subprocess.TimeoutExpired:
            return {"ok": False, "say": "It took too long, so I stopped it"}
        except Exception as e:
            self._problem(method.__name__, e)
            return {"ok": False, "say": "That didn't work"}
    return call


class CodeBridge:
    """The methods the code window may call, for files, Git, GitHub and the terminal."""
    def __init__(self, recycle=None, problem=lambda name, e: None):
        self._recycle, self._problem = recycle, problem
        self._terminals, self._next, self._lock = {}, 1, threading.Lock()
        self.unsaved_files = 0

    def _with(self, work):
        base = db.connect(shared=True)
        try:
            return work(base)
        finally:
            base.close()

    @answers
    def projects(self):
        return code.projects()

    @answers
    def files(self, project: str):
        return code.files(project)

    @answers
    def read(self, project: str, path: str):
        return code.read(project, path)

    @answers
    def save(self, project: str, path: str, text: str, mark: str | None = None):
        return code.save(project, path, text, mark)

    @answers
    def rename(self, project: str, path: str, new: str):
        return code.rename(project, path, new)

    @answers
    def remove(self, project: str, path: str):
        return code.remove(project, path, self._recycle)

    @answers
    def search(self, project: str, words: str, exact: bool = False):
        return code.search(project, words, bool(exact))

    @answers
    def problems(self, project: str):
        return code.problems(project)

    @answers
    def status(self, project: str):
        return code.status(project)

    @answers
    def changes(self, project: str, path: str):
        return code.changes(project, path)

    @answers
    def commit(self, project: str, message: str, names: list):
        return code.commit(project, message, names)

    @answers
    def log(self, project: str, path: str | None = None):
        return code.log(project, path)

    @answers
    def commit_files(self, project: str, number: str):
        return code.commit_files(project, number)

    @answers
    def commit_change(self, project: str, number: str, path: str):
        return {"path": path, "before": code.before(project, path, f"{number}^"), "now": code.before(project, path, number)}

    @answers
    def switch(self, project: str, branch: str, new: bool = False):
        return code.switch(project, branch, bool(new))

    @answers
    def put_back(self, project: str, path: str):
        return code.put_back(project, path, self._recycle)

    @answers
    def undo_commit(self, project: str):
        return code.undo_commit(project)

    @answers
    def pull(self, project: str):
        return code.pull(project)

    @answers
    def push(self, project: str):
        return code.push(project)

    @answers
    def github(self, project: str):
        return code.github(project)

    @answers
    def repositories(self):
        return code.repositories()

    @answers
    def clone(self, name: str):
        return code.clone(name)

    @answers
    def open_new(self, project: str, kind: str, title: str, text: str):
        return code.open_new(project, kind, title, text)

    @answers
    def plan(self, project: str, goal: str):
        return self._with(lambda b: code.plan(b, project, goal))

    @answers
    def begin(self, project: str, goal: str, steps: list):
        return self._with(lambda b: code.begin(b, project, goal, steps))

    @answers
    def made(self, job: int):
        return self._with(lambda b: code.made(b, int(job)))

    @answers
    def stop_job(self, job: int):
        return self._with(lambda b: jobs.stop(b, int(job)))

    # --- the terminal ---

    @answers
    def term_open(self, project: str, wide: int, high: int):
        from apps.terminal import Terminal
        folder = code.root(project)
        with self._lock:
            if len(self._terminals) >= 6:
                raise ValueError("Close a terminal first")
            number, self._next = self._next, self._next + 1
            self._terminals[number] = Terminal(folder, int(wide), int(high))
        return number

    @answers
    def explain(self, text: str):
        return self._with(lambda b: code.explain(b, str(text)))

    def _term(self, number):
        there = self._terminals.get(int(number))
        if not there:
            raise ValueError("That terminal is closed")
        return there

    @answers
    def term_since(self, number: int, at: int):
        return self._term(number).since(int(at))

    @answers
    def term_write(self, number: int, text: str):
        self._term(number).write(text)

    @answers
    def term_size(self, number: int, wide: int, high: int):
        self._term(number).size(int(wide), int(high))

    @answers
    def term_close(self, number: int):
        there = self._terminals.pop(int(number), None)
        if there:
            there.close()

    @answers
    def unsaved(self, count: int):
        self.unsaved_files = int(count)

    def end(self):
        for number in list(self._terminals):
            self.term_close(number)
