"""Claude through the owner's own subscription, with its own sign-in folder.

Claude gets none of its usual tools. It only sees the ones it is given here, and they run in this
program after the guard has checked them. A sign-in that isn't a subscription is never used, because
it could cost money. The terminal's Claude account is another folder and is never touched.
"""
import asyncio
import json
import os
import queue
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from core import paths
from core.jobs import Usage

# Keys and tokens would win over the subscription, and the others belong to the program that started this one.
for _key in list(os.environ):
    if _key.startswith(("ANTHROPIC_", "CLAUDE_", "CLAUDECODE")):
        del os.environ[_key]

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SERVER = "corvus"


def _no_window() -> None:
    """The kit starts claude.exe without saying that it needs no window, so Windows opened an empty black one each time."""
    from claude_agent_sdk._internal.transport import subprocess_cli as kit
    if NO_WINDOW and not hasattr(kit.anyio, "quiet"):
        class Quiet:
            quiet = True

            def __init__(self, real):
                self._real = real

            def __getattr__(self, name):
                return getattr(self._real, name)

            def open_process(self, *a, **k):
                return self._real.open_process(*a, **{**k, "creationflags": NO_WINDOW})
        kit.anyio = Quiet(kit.anyio)


_seen: dict[str, tuple[float | None, int | None, bool]] = {}  # window of the limit -> used %, reset time, used up
_lock = threading.Lock()


class NotSignedIn(RuntimeError):
    """The Claude sign-in has run out."""
    pass


class UsedUp(RuntimeError):
    """The subscription's limit is reached."""


class Begin(str):
    """Comes before each new text when the words are given live. What Claude wrote before a tool isn't the answer."""


@dataclass(frozen=True)
class Tool:
    """A tool a model can be given: its name, its fields and the function that runs it."""
    name: str
    about: str
    fields: dict = field(default_factory=dict)  # name -> what it is, or its JSON schema when it isn't text
    run: Callable[..., str] = lambda **k: ""
    needed: tuple | None = None                 # None: all of them

    def schema(self) -> dict:
        return {"type": "object", "properties": {k: v if isinstance(v, dict) else {"type": "string", "description": v} for k, v in self.fields.items()},
                "required": list(self.fields if self.needed is None else self.needed)}


# --- signing in ---

def folder() -> Path:
    """Claude's own sign-in folder, apart from the terminal's."""
    return paths.data_dir() / "claude"


def _program() -> Path:
    import claude_agent_sdk
    return Path(claude_agent_sdk.__file__).parent / "_bundled" / ("claude.exe" if os.name == "nt" else "claude")


def _env() -> dict:
    return {"CLAUDE_CONFIG_DIR": str(folder()), "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def status() -> dict:
    """What Claude says about the sign-in, or {"loggedIn": False} when the answer can't be read."""
    folder().mkdir(parents=True, exist_ok=True)
    r = subprocess.run([str(_program()), "auth", "status", "--json"], capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, **_env()}, timeout=60, creationflags=NO_WINDOW)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"loggedIn": False}


def signed_in() -> bool:
    """Only a subscription counts. An API account would be paid for by the word."""
    s = status()
    return bool(s.get("loggedIn")) and s.get("authMethod") == "claude.ai" and s.get("apiProvider", "firstParty") == "firstParty"


def sign_in() -> bool:
    """Left out of this copy: code.claude.com/docs/en/legal-and-compliance, "Authentication and credential use"."""
    raise ValueError("This copy has no Claude sign-in. Anthropic doesn't let other developers offer it in their apps, so the local models do the work here")


# --- how much is used ---

def note_usage(info) -> None:
    """Remembers what Claude said about one limit. `rejected` counts even if paid extra use is on: we never use that."""
    if info.rate_limit_type == "overage":
        return
    percent = None if info.utilization is None else info.utilization * 100
    with _lock:
        _seen[info.rate_limit_type or "?"] = (percent, info.resets_at, info.status == "rejected")


def usage(moment: datetime | None = None) -> Usage:
    """The fullest limit that hasn't been reset since."""
    now = (moment or datetime.now(timezone.utc)).timestamp()
    with _lock:
        live = [(100.0 if up else p, reset) for p, reset, up in _seen.values() if (up or p is not None) and (reset is None or reset > now)]
    if not live:
        return Usage()
    percent, reset = max(live, key=lambda x: (x[0], x[1] or 0))
    return Usage(percent, datetime.fromtimestamp(reset, timezone.utc) if reset else None)


# --- talking ---

class Session:
    """One conversation, with the same four calls as the local models: start, send, stop, usage_left."""

    def __init__(self, model: str, system: str, tools: list[Tool] = (), *, web: Callable[[str], str | None] | None = None,
                 client: Callable | None = None, live: bool = False,
                 effort: str | None = None):
        """`web` allows searching and reading pages. It gets each address and says why not, or None.
        `live` gives the words as they are written, not each part when it is finished."""
        self.live, self.effort = live, effort
        self.model, self.system, self.tools, self.web = model, system, list(tools), web
        self._client_of = client
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="claude", daemon=True)
        self._client = None
        self._stopped = threading.Event()
        self._empty = False  # the limit was reached
        self.models: list[str] = []

    def _options(self):
        import claude_agent_sdk as sdk

        def wrap(t: Tool):
            async def run(given):
                try:
                    text = await asyncio.to_thread(self._run, t, given)
                    return {"content": [{"type": "text", "text": text}]}
                except Exception as e:
                    return {"content": [{"type": "text", "text": f"That didn't work: {e}"}], "is_error": True}
            return sdk.tool(t.name, t.about, t.schema())(run)

        empty = paths.data_dir() / "empty"
        empty.mkdir(exist_ok=True)
        return sdk.ClaudeAgentOptions(
            tools=["WebSearch", "WebFetch"] if self.web else [], model=self.model, system_prompt=self.system, cwd=str(empty),
            mcp_servers={SERVER: sdk.create_sdk_mcp_server(SERVER, tools=[wrap(t) for t in self.tools])} if self.tools else {},
            strict_mcp_config=True, setting_sources=[], permission_mode="dontAsk", env=_env(), cli_path=str(_program()),
            hooks={"PreToolUse": [sdk.HookMatcher(hooks=[self._gate])]}, extra_args={"no-session-persistence": None},
            stderr=lambda line: None, include_partial_messages=self.live, effort=self.effort)

    def _run(self, tool, given):
        if self._stopped.is_set():
            raise RuntimeError("Stopped")
        return tool.run(**{k: v if isinstance(tool.fields[k], dict) else str(v) for k, v in given.items() if k in tool.fields})

    async def _gate(self, given, tool_use_id, context):
        """Every tool call passes here first. What isn't named is refused."""
        name, why = given.get("tool_name", ""), "That tool isn't available"
        if self._stopped.is_set():
            why = "Stopped"
        elif self._empty:
            why = "The limit is reached"
        elif name in {f"mcp__{SERVER}__{t.name}" for t in self.tools}:
            why = None
        elif self.web and name == "WebSearch":
            why = None
        elif self.web and name == "WebFetch":
            why = self.web(str(given.get("tool_input", {}).get("url", "")))
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny" if why else "allow",
                                       "permissionDecisionReason": why or "Checked by Corvigilium"}}

    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

        async def connect():
            import claude_agent_sdk as sdk
            _no_window()
            self._client = (self._client_of or sdk.ClaudeSDKClient)(self._options())
            await self._client.connect()
            return await self._client.get_server_info()
        try:
            info = asyncio.run_coroutine_threadsafe(connect(), self._loop).result(90) or {}
        except BaseException:
            self.close()
            raise
        self.models = [m["value"] for m in info.get("models", []) if isinstance(m, dict) and m.get("value")]

    def send(self, text: str, timeout: float = 600):
        """Gives the answer in pieces. Raises UsedUp when the limit is reached."""
        import claude_agent_sdk as sdk
        out: queue.Queue = queue.Queue()

        async def talk():
            limit = self._empty = streamed = False
            try:
                await self._client.query(text)
                async for m in self._client.receive_response():
                    if isinstance(m, sdk.RateLimitEvent):
                        note_usage(m.rate_limit_info)
                        limit |= m.rate_limit_info.status == "rejected" and m.rate_limit_info.rate_limit_type != "overage"
                        self._empty = limit
                        if limit:  # also when paid extra use would let it go on
                            await self._client.interrupt()
                    elif self.live and isinstance(m, sdk.StreamEvent):
                        e = m.event
                        if e.get("type") == "content_block_start" and e["content_block"].get("type") == "text":
                            out.put(Begin(""))
                        elif e.get("type") == "content_block_delta" and e["delta"].get("type") == "text_delta":
                            streamed = True
                            out.put(e["delta"]["text"])
                    elif isinstance(m, sdk.AssistantMessage):
                        limit |= m.error in ("rate_limit", "billing_error")
                        if m.error == "authentication_failed":
                            raise NotSignedIn("The Claude sign-in has run out. Sign in again")
                        if not m.error and not streamed:
                            for block in m.content:
                                if isinstance(block, sdk.TextBlock) and block.text:
                                    out.put(block.text)
                    elif isinstance(m, sdk.ResultMessage) and m.is_error and not limit and not self._stopped.is_set():
                        if m.api_error_status == 429:
                            limit = True
                        else:
                            raise RuntimeError("Claude didn't finish its answer")
                if limit:
                    raise UsedUp("Claude's limit is reached")
                out.put(None)
            except BaseException as e:
                out.put(e)

        if self._stopped.is_set():
            return
        running = asyncio.run_coroutine_threadsafe(talk(), self._loop)
        try:
            while True:
                try:
                    piece = out.get(timeout=timeout)
                except queue.Empty:
                    raise TimeoutError("Claude took too long") from None
                if piece is None or self._stopped.is_set():
                    return
                if isinstance(piece, BaseException):
                    raise piece
                yield piece
        finally:
            if not running.done():
                self._interrupt()

    def _interrupt(self):
        async def halt():
            await self._client.interrupt()
        if self._client:
            asyncio.run_coroutine_threadsafe(halt(), self._loop)

    def stop(self) -> None:
        """Safe from any thread. The conversation can't be used after this."""
        self._stopped.set()
        self._interrupt()

    def usage_left(self) -> Usage:
        return usage()

    @property
    def usable(self) -> bool:
        return self._client is not None and not self._stopped.is_set()

    def close(self) -> None:
        self._stopped.set()
        client, self._client = self._client, None
        if not self._thread.is_alive():
            return
        if client:
            try:
                asyncio.run_coroutine_threadsafe(client.disconnect(), self._loop).result(10)
            except Exception:
                pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(5)
        if not self._thread.is_alive():
            self._loop.close()
