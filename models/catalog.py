"""Which models can be used right now, and which one is chosen.

The list is always read from the programs themselves. An id is "<connection>:<model>",
such as "ollama:qwen3.5:9b".
"""
import json
import re
import sqlite3
from pathlib import Path
from urllib.error import HTTPError

from . import ollama

# The first match decides. Ollama's own family name isn't used, because a model can be another one underneath.
LOGOS = (("deepseek", "deepseek"), ("qwen", "qwen"), ("gemma", "gemma"), ("gpt", "openai"),
         ("llama", "meta"), ("mistral", "mistral"), ("phi", "microsoft"))
CLAUDE_NAMES = ("opus", "sonnet", "haiku")  # always the newest of each: Claude's own program decides which that is
# The versions that can be chosen by themselves, newest first. From Anthropic's list of active models, read:
# https://platform.claude.com/docs/en/about-claude/model-deprecations. What is deprecated or retired isn't here.
CLAUDE_VERSIONS = {"opus": ("claude-opus-5-6", "claude-opus-5-5", "claude-opus-5", "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6"),
                   "sonnet": ("claude-sonnet-5-6", "claude-sonnet-5-5", "claude-sonnet-5", "claude-sonnet-4-6"),
                   "haiku": ("claude-haiku-5-5", "claude-haiku-4-5-20251001")}
STANDARD = "ollama:gemma4:12b"  # until the owner picks one: it answered best about the notes
POINTER = "hf.co/mradermacher/GUI-Owl-1.5-8B-Instruct-GGUF:Q4_K_M"  # finds a place in a picture for core/free.py. It can't talk, so it can't be chosen
OTHER_PROGRAMS_GB = 2.4  # what Windows and open programs normally take on this PC


# What each is best for on this PC. "right" is from our own small tests: six questions about the owner's notes, and using a
# program's buttons. The speed is tokens a second, where one token is about three quarters of a word.
BEST = {
    "gemma4:12b": ("The best all-round choice here: your notes, orders, and using buttons in programs", 24),
    "qwen3.5:9b": ("Quick answers and reading what is on the screen. A little less careful than Gemma", 60),
    "qwen3:8b": ("The quickest for short talk. Older, so it knows and understands less", 64),
    "gpt-oss:20b": ("Harder thinking, maths and code, when you can wait a little", 25),
    "qwen3.8:27b": ("The strongest thinking and coding among those that start, but too big for a small graphics card", 9),
    "qwen4:35b-a3b": ("Made for long work with tools. Needs a large PC", 5),
    "opus": ("The hardest work: planning, code and long texts. Uses the most of your Claude limit", None),
    "sonnet": ("The best everyday Claude: quick and good at nearly everything", None),
    "haiku": ("The fastest Claude, for simple questions. Uses the least of your limit", None),
}


class NotAvailable(RuntimeError):
    """No model can do this right now; the message says why."""
    pass


def get(db: sqlite3.Connection, key: str, default=None):
    """A setting's value, or `default` when it was never set."""
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def put(db: sqlite3.Connection, key: str, value: str) -> None:
    """Saves a setting as text."""
    db.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def logo(name: str) -> str:
    """Which maker's logo a model gets, judged by its name, or "other"."""
    short = name.lower().rsplit("/", 1)[-1]
    return next((mark for start, mark in LOGOS if short.startswith(start)), "other")


def local(graphics_gb: float | None = None) -> list[dict]:
    """Installed models. `fits` is None when the size of the graphics memory is unknown.

    A model that is too big for the graphics card runs partly on the processor, which is slow and leaves little memory for the rest.
    """
    warm = set(ollama.loaded())
    found, seen = [], set()
    # The same model can be installed under two names. The short name is ours.
    for m in sorted(ollama.installed(), key=lambda m: len(m["name"])):
        name = m["name"]
        if m.get("digest", name) in seen:
            continue
        seen.add(m.get("digest", name))
        try:
            abilities = ollama.can(name)
        except HTTPError:
            continue  # removed between the two questions
        if "completion" not in abilities:
            continue  # makes numbers for search, not answers
        gb = m["size"] / 1e9
        over = gb - graphics_gb if graphics_gb else -99  # what has to run on the processor, from the ordinary memory
        found.append({"id": f"ollama:{name}", "name": name, "logo": logo(name), "where": "local",
                      "ready": True, "why_not": None, "size_gb": round(gb, 1), "loaded": name in warm,
                      "note": "very slow, close other programs first" if over > 3 else "slower" if over > -OTHER_PROGRAMS_GB else "",
                      "fits": None if graphics_gb is None else gb <= graphics_gb - OTHER_PROGRAMS_GB,
                      "tools": "tools" in abilities, "sees": "vision" in abilities})
    return sorted(found, key=lambda m: (m["logo"], m["size_gb"]))


def cloud(db: sqlite3.Connection) -> list[dict]:
    """The Claude models, marked not ready until the owner has signed in."""
    ready = get(db, "claude.signed_in") == "yes"
    one = lambda n, label, family, version: {"id": f"claude:{n}", "name": n, "label": label, "family": family, "version": version, "logo": "claude", "where": "cloud", "ready": ready,
                                             "why_not": None if ready else "Not signed in to Claude yet"}
    out = [one(n, n.capitalize(), n.capitalize(), "Newest") for n in CLAUDE_NAMES]
    for family, names in CLAUDE_VERSIONS.items():
        for n in names:
            version = re.sub(r"-\d{8}$", "", n).removeprefix(f"claude-{family}-").replace("-", ".")
            out.append(one(n, f"{family.capitalize()} {version}", family.capitalize(), version))
    return out


AUTO = "auto"
HARD = re.compile(r"\b(?:code|coding|script|program(?:me)?ming|debug|refactor|algorithm|function|equation|proof|prove|derive|integral|derivative|essay|report|analy[sz]e|compare|in depth|in detail|step by step"
                  r"|strategy|architecture|kode|bevis|utled|stil|analyser|sammenlign|grundig)\b", re.I)


def auto(db: sqlite3.Connection, text: str) -> dict:
    """The model pick() chooses for this text, without the reason."""
    return pick(db, text)[0]


def pick(db: sqlite3.Connection, text: str, private: bool = False, letters: int = 0) -> tuple[dict, str]:
    """The best model for this one task, and why in a few words. Local when that is good enough, because Claude's limit is small.

    Claude only for long, hard work, and only when it is signed in, allowed and not nearly used up. `private`: a file is local only, or it is a private
    talk. `letters`: how long the added files are. Among the local ones the tests on this PC decide (core/measured.json, and what Settings has tested).
    """
    now = everything(db)["models"]
    here = [m for m in now if m["where"] == "local" and m["ready"] and m.get("fits") is not False and m.get("tools", True) and m["logo"] != "deepseek" and "deepseek-chat" not in m["name"]]
    hard = len(text.split()) > 120 or bool(HARD.search(text)) and len(text.split()) > 6
    why = ""
    if private:
        why = "it is private, so it stays on this PC"
    elif (hard or letters > LONG) and get(db, "local_only") == "on":
        why = "Local only is on"
    elif hard or letters > LONG:
        from . import claude
        used = claude.usage().percent
        away = next((m for m in now if m["logo"] == "claude" and m["ready"] and "sonnet" in m["name"].lower()), None)
        if away and (used is None or used < 80):
            return away, "the file is too long for a local model" if letters > LONG else "this is long or hard work"
        why = "Claude is nearly used up" if away else "Claude isn't ready"
    best = max((m for m in here if m["name"] in tested(db)), key=lambda m: tested(db)[m["name"]], default=None) or next((m for m in here if m["id"] == STANDARD), None)
    if not best and here:
        best = max(here, key=lambda m: (bool(m.get("loaded")), m.get("size_gb", 0)))
    if not best and private:
        raise NotAvailable("That is private, so it doesn't go to Claude, and no local model is ready")
    best = best or next((m for m in now if m["ready"]), None)
    if not best:
        raise NotAvailable("There is no model that can be used right now")
    if best["where"] != "local":
        return best, "no local model is ready"
    good = tested(db).get(best["name"])
    return best, why or (f"it is good enough here: {good[1]} of {good[2]} in the test on this PC" if good else "a local model is enough for this")


LONG = 60_000  # letters. A local model gets the parts that fit the question, so of a longer file it misses most


def tested(db) -> dict:
    """{model: (score, good, count)}, where something changed unasked costs two, for the local models with at least 20 free requests measured on this PC."""
    try:
        own = json.loads((Path(__file__).parents[1] / "core" / "measured.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        own = {}
    all_ = {**own, **json.loads(get(db, "better.tested") or "{}")}
    return {m: ((t["good"] - 2 * t.get("unasked", 0)) / t["count"], t["good"], t["count"]) for m, t in all_.items() if t.get("count", 0) >= 20}


# The order for work with files and code, from trials with a real fault: Qwen and Gemma found the right place, gpt-oss replaced a whole file and called it done.
WORKERS = ("qwen3.5:9b", "gemma4:12b", "gpt-oss:20b", "qwen3:8b")


def for_work(db: sqlite3.Connection) -> dict:
    """The local model that does a job best. It may take its time, so it can be one that is too slow for talking."""
    here = [m for m in everything(db)["models"] if m["where"] == "local" and m["ready"] and m.get("tools", True)
            and m["logo"] != "deepseek" and "deepseek-chat" not in m["name"].lower()]
    best = next((m for name in WORKERS for m in here if m["name"] == name), None)
    if not best and here:
        best = max(here, key=lambda m: (m.get("fits") is not False, m.get("size_gb", 0)))
    if not best:
        raise NotAvailable("There is no local model that can do work here")
    return best


def everything(db: sqlite3.Connection) -> dict:
    """The models, and in plain words what couldn't be asked."""
    graphics = get(db, "graphics_gb")
    problems = []
    try:
        here = [m for m in local(float(graphics) if graphics else None) if m["name"] != POINTER]
    except ollama.NotRunning as e:
        here, problems = [], [str(e)]
    standard = STANDARD if any(m["id"] == STANDARD for m in here) else None
    for m in here:
        m["best"], m["speed"] = BEST.get(m["name"], ("", None))
    away = cloud(db)
    for m in away:
        m["best"], m["speed"] = next((v for k, v in BEST.items() if k in m["name"].lower()), ("", None))
    return {"models": here + away, "chosen": get(db, "model.chosen") or standard, "problems": problems}


def choose(db: sqlite3.Connection, model_id: str) -> dict:
    """Counts from the next message. Jobs keep the model on their own card."""
    if model_id == AUTO:
        put(db, "model.chosen", AUTO)
        return {"id": AUTO, "name": "Auto", "logo": AUTO, "where": "local", "ready": True}
    model = _find(db, model_id)
    put(db, "model.chosen", model_id)
    put(db, f"model.last.{model['logo']}", model_id)
    return model


def choose_logo(db: sqlite3.Connection, mark: str) -> dict:
    """A click on a logo: its last model, or its first usable one."""
    if mark == AUTO:
        return choose(db, AUTO)
    ready = [m for m in everything(db)["models"] if m["logo"] == mark and m["ready"]]
    if not ready:
        raise NotAvailable(f"No {mark} model can be used right now")
    last = get(db, f"model.last.{mark}")
    pick = next((m for m in ready if m["id"] == last), None)
    if not pick:  # the biggest that fits in the graphics memory, otherwise the smallest
        fitting = [m for m in ready if m.get("fits")]
        pick = fitting[-1] if fitting else ready[0]
    return choose(db, pick["id"])


def current(db: sqlite3.Connection) -> dict:
    """The chosen model. Never swaps it for another one: that is the owner's choice."""
    chosen = get(db, "model.chosen")
    if chosen == AUTO:
        return auto(db, "")
    if not chosen:
        now = everything(db)
        chosen = now["chosen"]
        if not chosen:
            raise NotAvailable(" ".join(now["problems"]) or "No model is chosen yet")
    return _find(db, chosen)


def wake(db: sqlite3.Connection, instructions=None, tools=None) -> str | None:
    """Loads the chosen local model, which takes up to 20 seconds. Returns its name if it had to be loaded.

    Ollama lets go of it after half an hour without use, so a game gets the graphics card back.
    """
    try:
        model = current(db)
        if model["where"] != "local" or model.get("loaded"):
            return None
        chats = model["logo"] != "deepseek" and "deepseek-chat" not in model["name"].lower()
        session = ollama.Session(model["name"], instructions() if instructions and chats else "")
        session.start()
        if session.messages:
            session.read_ahead(tools() if tools and chats else None)
        return model["name"]
    except (NotAvailable, OSError, RuntimeError):
        return None


def let_go(model_id: str) -> bool:
    """Takes a local model out of the graphics card. True if it was there."""
    where, _, name = model_id.partition(":")
    try:
        if where != "ollama" or name not in ollama.loaded():
            return False
        ollama.ask("/api/generate", {"model": name, "keep_alive": 0}, timeout=20)
        return True
    except (OSError, RuntimeError):
        return False


def _find(db, model_id):
    now = everything(db)
    model = next((m for m in now["models"] if m["id"] == model_id), None)
    if model and model["ready"]:
        return model
    other = next((m["name"] for m in now["models"] if m["ready"] and m["id"] != model_id), None)
    why = model["why_not"] if model else " ".join(now["problems"]) or f"{model_id.split(':', 1)[-1]} isn't here any more"
    raise NotAvailable(why + (f". {other} can be used instead" if other else ""))
