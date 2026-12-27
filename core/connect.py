"""Connectors: outside programs with tools of their own, over MCP. Each is off until the owner turns it on in Settings.

Only the owner adds one, in Settings. No model can add, change or turn one on, and nothing is taken from public lists.
What a connector answers is information from outside, never an order. A tool that only looks runs at once. Every other tool
asks first, unless the owner has said that this one may run. What a connector says about its own tools is shown, not trusted:
"only looks" counts only for tools the owner has seen in the list when the connector was turned on, and a tool that changed since then is stopped.
"""
import asyncio
import hashlib
import json
import re
import shutil
import sqlite3
import threading

from models import catalog

from . import guard, log, shared

KEY = "connectors"
WAIT = 60
MOST = 12_000


def listed(db: sqlite3.Connection) -> list[dict]:
    """[{name, command or address, on, tools: {tool: {about, fields, looks, may, mark}}}]"""
    return json.loads(catalog.get(db, KEY) or "[]")


def _save(db, rows):
    catalog.put(db, KEY, json.dumps(rows, ensure_ascii=False))


def one(db, name: str) -> dict:
    """The connector with this name, in any case. ValueError if there is none."""
    row = next((r for r in listed(db) if r["name"].casefold() == name.strip().casefold()), None)
    if not row:
        raise ValueError(f"There is no connector called {name}")
    return row


def add(db, name: str, how: str) -> dict:
    """`how` is an https address or the command that starts it. It is off afterwards."""
    name, how = " ".join(name.split())[:40], how.strip()
    if not re.fullmatch(r"[\w .-]+", name):
        raise ValueError("Give it a short name")
    if any(r["name"].casefold() == name.casefold() for r in listed(db)):
        raise ValueError("There is one with that name already")
    row = {"name": name, "on": False, "tools": {}}
    if re.match(r"https?://", how):
        why = guard.closed_address(how)
        if why:
            raise ValueError(why)
        row["address"] = how
    else:
        parts = [a or b for a, b in re.findall(r'"([^"]+)"|(\S+)', how)]
        if not parts or not shutil.which(parts[0]):
            raise ValueError(f"I can't find the program {parts[0] if parts else ''}")
        row["command"] = parts
    _save(db, [*listed(db), row])
    return row


def remove(db, name: str) -> None:
    """Closes the connector and takes it off the list."""
    HUB.close(one(db, name)["name"])
    _save(db, [r for r in listed(db) if r["name"].casefold() != name.casefold()])


def switch(db, name: str, on: bool) -> dict:
    """Turning it on starts it once and writes down which tools it has, as the owner sees them now."""
    row = one(db, name)
    if on:
        if row.get("address") and shared.local_only(db):
            raise PermissionError("Local only is on, and this one is on the internet")
        row["tools"] = {n: {**t, "may": row["tools"].get(n, {}).get("may", False) and row["tools"][n]["mark"] == t["mark"]} for n, t in HUB.tools(row).items()}
    else:
        HUB.close(row["name"])
    row["on"] = bool(on)
    _save(db, [row if r["name"] == row["name"] else r for r in listed(db)])
    log.write(db, "handoff", "p-0001", f"{row['name']} was turned {'on' if on else 'off'}", to_project="p-0001", agent="corvus", left_pc=bool(on and row.get("address")))
    return row


def may(db, name: str, tool: str, yes: bool) -> None:
    """The owner's word that this tool may run without asking each time."""
    row = one(db, name)
    row["tools"][tool]["may"] = bool(yes)
    _save(db, [row if r["name"] == row["name"] else r for r in listed(db)])


def about(db) -> str:
    """For the model: what is turned on, with each tool in one line."""
    lines = []
    for r in listed(db):
        if r["on"] and not (r.get("address") and shared.local_only(db)):
            lines += [f"{r['name']}: {n}({', '.join(t['fields'])}) {t['about'][:140]}" for n, t in r["tools"].items()]
    return "\n".join(lines[:60]) or "No connector is turned on. The owner can turn them on in Settings"


def needs_yes(db, name: str, tool: str) -> bool:
    """Whether this tool must ask first. Raises if it is off, shut out by Local only, or has no such tool."""
    row = one(db, name)
    if not row["on"]:
        raise PermissionError(f"{row['name']} is turned off. The owner can turn it on in Settings")
    if row.get("address") and shared.local_only(db):
        raise PermissionError("Local only is on, and this one is on the internet")
    if tool not in row["tools"]:
        raise ValueError(f"{row['name']} has no tool {tool}. It has: {', '.join(row['tools'])}")
    return not (row["tools"][tool]["looks"] or row["tools"][tool]["may"])


def use(db, name: str, tool: str, given: dict) -> str:
    """Call needs_yes first. What comes back is text from outside."""
    row = one(db, name)
    needs_yes(db, name, tool)
    now = HUB.tools(row)
    if tool not in now or now[tool]["mark"] != row["tools"][tool]["mark"]:
        raise PermissionError(f"{tool} in {row['name']} has changed since the owner turned it on. They have to turn it off and on again")
    text = HUB.call(row, tool, given)
    log.write(db, "handoff", "p-0001", f"{row['name']}: {tool}", to_project="p-0001", agent="corvus", left_pc=bool(row.get("address")))
    return text


class Hub:
    """Keeps the connectors open in one thread with its own loop, because the rest of Corvus doesn't use asyncio."""

    def __init__(self):
        self.loop, self.open, self.lock = None, {}, threading.Lock()

    def _do(self, work, seconds=WAIT):
        with self.lock:
            if not self.loop:
                self.loop = asyncio.new_event_loop()
                threading.Thread(target=self.loop.run_forever, name="connectors", daemon=True).start()
        future = asyncio.run_coroutine_threadsafe(work, self.loop)
        try:
            return future.result(seconds)
        except TimeoutError:
            future.cancel()
            raise ValueError("The connector didn't answer in time") from None
        except (OSError, ValueError, PermissionError):
            raise
        except BaseException as e:
            while getattr(e, "exceptions", None):
                e = e.exceptions[0]
            raise ValueError(f"The connector stopped: {type(e).__name__}: {str(e)[:200]}") from None

    async def _client(self, row):
        """Opened and closed inside one task, as the package needs."""
        have = self.open.get(row["name"])
        if have and not have["task"].done():
            await asyncio.wait_for(have["ready"].wait(), WAIT)
            if have.get("client"):
                return have["client"]
        from mcp import Client, StdioServerParameters
        there = {"ready": asyncio.Event(), "end": asyncio.Event(), "client": None, "why": None}

        async def live():
            try:
                to = row.get("address") or StdioServerParameters(command=shutil.which(row["command"][0]) or row["command"][0], args=row["command"][1:])
                async with Client(to, read_timeout_seconds=WAIT) as client:
                    there["client"] = client
                    there["ready"].set()
                    await there["end"].wait()
            except BaseException as e:
                there["why"] = e
            finally:
                there["client"] = None
                there["ready"].set()
        there["task"] = asyncio.create_task(live())
        self.open[row["name"]] = there
        await there["ready"].wait()
        if not there["client"]:
            self.open.pop(row["name"], None)
            raise there["why"] or ValueError("The connector didn't start")
        return there["client"]

    def tools(self, row) -> dict:
        async def work():
            got = await (await self._client(row)).list_tools()
            out = {}
            for t in got.tools:
                schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}
                hints = t.annotations
                looks = bool(hints and (getattr(hints, "read_only_hint", None) or getattr(hints, "readOnlyHint", None)))
                words = " ".join((t.description or "").split())
                out[t.name] = {"about": words[:300], "fields": list(schema.get("properties", {})), "looks": looks,
                               "mark": hashlib.sha256(json.dumps([t.name, words, schema, looks], sort_keys=True).encode()).hexdigest()[:16]}
            return out
        return self._do(work())

    def call(self, row, tool, given) -> str:
        async def work():
            r = await (await self._client(row)).call_tool(tool, given)
            text = "\n".join(c.text for c in r.content if getattr(c, "text", None))
            if getattr(r, "is_error", None) or getattr(r, "isError", None):
                raise ValueError(text[:600] or "The connector said it didn't work")
            return text[:MOST] or "It worked, and gave no text back"
        return self._do(work(), WAIT + 10)

    def close(self, name=None) -> None:
        async def work():
            for n in [name] if name else list(self.open):
                there = self.open.pop(n, None)
                if there:
                    there["end"].set()
                    await asyncio.wait([there["task"]], timeout=8)
        if self.loop and (name in self.open or not name and self.open):
            self._do(work(), 20)


HUB = Hub()
