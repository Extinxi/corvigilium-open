"""One loop for every model that can call tools: choose a tool, see what came of it, go on until it is done.

Used by the talk (core/free.py) and by the agents (core/worker.py). What a tool may do is decided elsewhere, every time.
"""
import json
import re
from collections.abc import Callable
from urllib.error import HTTPError


def schema(tools) -> list[dict]:
    """The tools described as functions, the way a model's tool list takes them."""
    return [{"type": "function", "function": {"name": t.name, "description": t.about, "parameters": t.schema()}} for t in tools]


def run(session, message: str, tools: list[dict], use: Callable[[str, dict], str], *, ended: Callable[[], bool], quiet: Callable[[str, int], str | None],
        after: Callable[[], str] = lambda: "", room: int = 50_000, **limits) -> str:
    """`use` runs a tool. `quiet(said, times)` is asked when the model only talks: None accepts its words as the answer, a text goes on. `limits` are max_tokens and timeout for one answer."""
    message, before, same, idle = {"role": "user", "content": message}, None, 0, 0
    while not ended():
        for left in (2, 1, 0):
            try:
                said, calls = session.act(message, tools, **limits)
                break
            except (RuntimeError, HTTPError) as e:  # it wrote a call that can't be read. Nothing of it is remembered, so it writes a new one
                if not left or not (isinstance(e, HTTPError) and e.code >= 500 or re.search(r"syntax error|pars(?:e|ing)|unmarshal|invalid character|cut off", str(e), re.I)):
                    raise
        if ended():
            break
        if not calls and said:
            calls = written(said, tools)
        if not calls:
            idle += 1
            more = quiet(said, idle)
            if more is None:
                return said
            message = {"role": "user", "content": more}
            continue
        idle, same = 0, same + 1 if calls == before else 0
        before = calls
        if same >= 2:
            raise RuntimeError("The local model did the same thing three times in a row")
        results = []
        for name, given in calls:
            result = use(name, given if isinstance(given, dict) else {})
            if ended():
                return ""
            results.append({"role": "tool", "tool_name": name, "content": result[:9000] + ("\n(Cut off.)" if len(result) > 9000 else "")})
        results[-1]["content"] += after()
        session.messages += results[:-1]
        message = results[-1]
        forget(session.messages, room)
    return ""


def written(said: str, tools: list[dict]) -> list[tuple[str, dict]]:
    """A call that the model wrote as text, such as read_file({"path": "a.txt"}). Only when that is all it wrote."""
    names = {t["function"]["name"] for t in tools}
    end = re.search(r'(?:^|\n)\s*finish\s+answer\s*=\s*"(.*)"\s*done\s*=\s*"?(yes|no)"?\W*$', said, re.S)  # words first, and then the end of the job
    if end and "finish" in names:
        return [("finish", {"answer": end[1], "done": end[2]})]
    m = re.fullmatch(r"\W*(\w+)\s*\(\s*(\{.*\})\s*\)\W*", said.strip(), re.S)
    if not m or m[1] not in names:
        return []
    try:
        given = json.loads(m[2])
    except ValueError:
        return []
    return [(m[1], given)] if isinstance(given, dict) else []


def forget(m: list[dict], room: int) -> None:
    """What was read longest ago goes first. The calls themselves stay, so the model knows what it looked at."""
    size = lambda: sum(len(x["content"]) + len(x.get("thinking", "")) + len(json.dumps(x.get("tool_calls", ""))) for x in m)
    for x in m[2:-4]:
        if size() <= room:
            return
        if x["role"] == "tool" and len(x["content"]) > 400:
            x["content"] = x["content"][:200] + "\n(The rest is forgotten to make room. Read it again if you need it.)"
    while size() > room:
        turns = [n for n, x in enumerate(m) if x["role"] == "assistant"]
        if len(turns) < 3:
            break
        del m[turns[0]:turns[1]]  # a call and its results go together
