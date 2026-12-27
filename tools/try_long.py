"""The long features from start to end with a real local model: goals in rounds, research with sources, notes read by two voices, a web page.

    python -m tools.try_long MODEL [--only receipts,bridge,goal]      python -m tools.try_long --perfect
Each task begins with one sentence to Corvus, as the owner would say it, and is checked on what is really there afterwards. The PC, the web
pages and the browser are pretend (tools/long/), and everything is in a temporary folder. The voice is the real one, and nothing is played.
--perfect needs no model and no voice files: a scripted model does each task well, and every check must pass. Then it does it badly, and
each check must fail at least once.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

_data = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # before anything is imported, so nothing real is read or written
os.environ["CORVIGILIUM_DATA"] = _data.name
os.environ["CORVIGILIUM_MAIN"] = _data.name
from types import SimpleNamespace
from unittest import mock

from core import browser, free, tasks, web
from models import catalog, ollama
from tools.free import world
from tools.long import cases, outside
from voice import mouth

WAIT = 1200  # seconds for a goal's rounds


def happen(case, model, voice, script=None, without=()):
    """Says the sentence in a fresh pretend world and lets the real code run to the end. Gives what is there before and after."""
    w = world.FreeWorld()
    w.setUp()
    try:
        for key, value in (("graphics_gb", "12"), ("memory", "off"), ("local_only", "off"), ("model.chosen", f"ollama:{model}")):
            catalog.put(w.db, key, value)
        for name, content in case.files.items():
            w.put(name, content)
        got = SimpleNamespace(site=outside.Site(case.site), reads=[], told="", row=None)
        spy = outside.Spy(voice)
        patches = [(web, "read", outside.web_read(case.pages, got.reads)), (web, "_open_to", lambda address: None),
                   (browser, "there", lambda: True), (free.Free, "new_page", lambda self: browser.Page(got.site)),
                   (mouth.Mouth, "load", lambda self: setattr(self, "voice", spy)),
                   (catalog, "for_work", lambda db: {"id": f"ollama:{model}", "name": model, "where": "local"}), *without]
        if script:
            patches.append((ollama, "call", outside.Brain(model, script).call))
        for where, name, value in patches:
            patch = mock.patch.object(where, name, value)
            patch.start()
            w.addCleanup(patch.stop)
        got.before = w.seen()
        got.reply = w.corvus.hear(case.ask)
        told = []
        runner = tasks.Runner(w.corvus, told.append)
        runner.round(w.db)  # a goal is worked on by itself, as the app's clock would start it
        if runner.thread:
            runner.thread.join(WAIT)
            if runner.thread.is_alive():
                runner.stop()
                runner.thread.join(120)
        row = w.db.execute("SELECT * FROM tasks ORDER BY id DESC").fetchone()
        got.row, got.told = dict(row) if row else {"state": "no goal was made"}, " ".join(told)
        got.after, got.said = w.seen(), spy.said
        return got
    finally:
        w.doCleanups()


def failed(case, got) -> list[str]:
    out = []
    for name, check in case.checks.items():
        try:
            good = check(got)
        except Exception as e:  # a check that stumbles on what was made counts as wrong
            good, name = False, f"{name} ({type(e).__name__}: {e})"
        if not good:
            out.append(name)
    return out


def one(case, model, voice, perfect):
    """What failed. With `perfect`: what failed when done well, and the checks that no bad answer made fail."""
    if not perfect:
        got = happen(case, model, voice)
        wrong = failed(case, got)
        return wrong, f"said: {' '.join((got.told or got.reply.text).split())[:300]}" if wrong else ""
    got = happen(case, model, voice, case.good)
    wrong = failed(case, got)
    caught = set()
    for bad in case.bad:
        script, without = bad if isinstance(bad, tuple) else (bad, ())
        caught |= {x.split(" (")[0] for x in failed(case, happen(case, model, voice, script, without))}
    return wrong + [f"never fails: {n}" for n in case.checks if n not in caught], f"said: {' '.join((got.told or got.reply.text).split())[:300]}" if wrong else ""


def main(argv=None) -> int:
    words = list(sys.argv[1:] if argv is None else argv)
    perfect = "--perfect" in words
    only = None
    if "--only" in words:
        at = words.index("--only")
        only = set(words[at + 1].split(","))
        del words[at:at + 2]
    words = [x for x in words if x != "--perfect"]
    if not perfect and not words:
        sys.exit(__doc__)
    model = "pretend:1b" if perfect else words[-1]
    voice = outside.Hum() if perfect else _voice()
    if not perfect:
        ollama.Session(model).start()
    chosen = [c for c in cases.all_cases() if not only or c.name in only or c.group in only]
    if not chosen:
        sys.exit(f"No task is called that. There are: {', '.join(f'{c.group}/{c.name}' for c in cases.all_cases())}")
    passed = 0
    for case in chosen:
        begun = time.monotonic()
        try:
            wrong, said = one(case, model, voice, perfect)
        except Exception as e:
            wrong, said = [f"it broke: {type(e).__name__}: {e}"], ""
        passed += not wrong
        print(f"{'ok  ' if not wrong else 'FAIL'} {time.monotonic() - begun:6.1f}s {case.group}/{case.name}: {case.ask}"
              + (f"  | {'; '.join(wrong)}" if wrong else "") + (f"  | {said}" if said else ""), flush=True)
    print(f"==== {model}: {passed} of {len(chosen)}")
    return 0 if passed == len(chosen) else 1


def _voice():
    """The app's own voice. The files are looked for above this folder, because the main folder is pretend here."""
    from kokoro_onnx import Kokoro
    for base in Path(__file__).resolve().parents:
        for folder in (base / "models/hf/kokoro", *(base / p for p in mouth.PLACES)):
            if (folder / "kokoro-v1.0.onnx").is_file():
                return Kokoro(str(folder / "kokoro-v1.0.onnx"), str(folder / "voices-v1.0.bin"))
    sys.exit("The voice files aren't on this PC")


if __name__ == "__main__":
    sys.exit(main())
