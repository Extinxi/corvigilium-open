"""Local models through Ollama on this PC. Nothing here leaves the PC."""
import base64
import http.client
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:11434"
# No proxy, whatever the PC's settings say: this address is the PC itself.
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


class NotRunning(RuntimeError):
    """Ollama isn't answering on this PC."""
    pass


# --- the owner's talk goes first ---
# One answer at a time is the fastest on this card: four side by side took 59 seconds for what one after another took 48, and a small
# question waited 43 instead of 10. So work in the background lets go of the model when the owner says something, and
# asks the same thing again afterwards. What it had read is still in Ollama's memory most of the time.
_here, _lock, _quiet = threading.local(), threading.Lock(), threading.Event()
_quiet.set()
_talks, _flying = 0, set()
COOL = 0.2


def behind(on: bool | None = None) -> bool:
    """Whether this thread works in the background. Threads it starts have to be told."""
    if on is not None:
        _here.behind = on
    return getattr(_here, "behind", False)


class first:
    """`with first():` around what the owner waits for."""

    def __enter__(self):
        global _talks
        with _lock:
            _talks += 1
            _quiet.clear()
            flying = list(_flying)
        for s in flying:
            s._step_aside()

    def __exit__(self, *_):
        global _talks
        with _lock:
            _talks -= 1
            if not _talks:
                _quiet.set()


def call(path: str, body: dict | None = None, timeout: float = 10):
    """Sends a request to Ollama and returns the open reply. NotRunning if unreachable; HTTPError passes through."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(URL + path, data, {"Content-Type": "application/json"})
    try:
        return _open(request, timeout=timeout)
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, OSError) as e:
        raise NotRunning("Ollama isn't answering on this PC") from e


def ask(path: str, body: dict | None = None, timeout: float = 10) -> dict:
    """Sends a request to Ollama and reads the whole reply as JSON."""
    with call(path, body, timeout) as r:
        return json.load(r)


def open_to_others() -> bool:
    """Whether other devices can reach Ollama on this PC. It has no password, so then anyone on the same network can use it, read
    along in the models' rules and delete models. Ollama itself listens to this PC only, unless OLLAMA_HOST says something else."""
    import ipaddress

    import psutil
    port = int(URL.rpartition(":")[2])
    return any(c.status == psutil.CONN_LISTEN and c.laddr.port == port and not ipaddress.ip_address(c.laddr.ip.split("%")[0]).is_loopback
               for c in psutil.net_connections("tcp"))


def installed() -> list[dict]:
    """The models on this PC, as Ollama lists them."""
    return ask("/api/tags")["models"]


def loaded() -> list[str]:
    """The names of the models that are in memory now."""
    return [m["name"] for m in ask("/api/ps")["models"]]


def at_once(model: str) -> int:
    """How many answers the loaded model writes side by side. Ollama's own setting, OLLAMA_NUM_PARALLEL, and 1 when it isn't set."""
    try:
        return max(1, int(os.environ.get("OLLAMA_NUM_PARALLEL") or 1))
    except ValueError:
        return 1


_can: dict[str, tuple[float, list[str]]] = {}


def can(model: str) -> list[str]:
    """Such as completion, tools, thinking, vision. Remembered for ten minutes, because it is asked before every answer."""
    at, known = _can.get(model, (0.0, []))
    if not known or time.monotonic() - at > 600:
        known = ask("/api/show", {"model": model}).get("capabilities", [])
        _can[model] = (time.monotonic(), known)
    return known


def _as_form(one: dict, schema: dict) -> str:
    """A tool call written as the form that was asked for: {"tool": ...} for an agent, {"action", "text"} in the talk."""
    name, given = one["function"]["name"], one["function"].get("arguments") or {}
    if "action" in schema.get("properties", {}):
        given = {"text": str(given.get("text") or next(iter(given.values()), ""))}
        return json.dumps({"action": name, **given}, ensure_ascii=False)
    return json.dumps({"tool": name, **given}, ensure_ascii=False)


class Session:
    """The three calls every connection has: start, send, stop."""

    def __init__(self, model: str, system: str = "", context: int = 16384):
        self.model, self.context = model, context
        self.messages = [{"role": "system", "content": system}] if system else []
        self.think = None
        self.native = False  # it calls tools by itself, which is what newer models are trained for
        self._stop = threading.Event()
        self._response = None
        self._line, self._aside = None, False
        self.timing: dict = {}  # how long each part of the last answer took, in seconds

    def _step_aside(self) -> None:
        self._aside = True
        try:  # Ollama stops writing when nobody listens
            self._line.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass  # it wasn't connected yet, or was just done

    def _connect(self, body: dict, timeout: float):
        """The answer as it comes. In the background the connection is kept, so it can be cut even before the first word."""
        if not behind():
            return call("/api/chat", body, timeout)
        self._line = http.client.HTTPConnection(URL.partition("//")[2], timeout=timeout)
        try:
            self._line.connect()
        except OSError as e:
            raise NotRunning("Ollama isn't answering on this PC") from e
        if self._aside:  # a talk began just now
            self._line.close()
            raise OSError("Stepped aside")
        self._line.request("POST", "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        r = self._line.getresponse()
        if r.status != 200:
            raise urllib.error.HTTPError(URL + "/api/chat", r.status, r.reason, r.headers, r)
        return r

    def _in_turn(self, work, nothing):
        """Does the work, again and again if a talk cut it off."""
        if not behind():
            return work()
        self._stop.clear()
        while True:
            while not _quiet.wait(0.2):
                if self._stop.is_set():
                    return nothing
            with _lock:
                if _talks:
                    continue
                self._aside = False
                _flying.add(self)
            try:
                return work()
            except (OSError, ValueError, RuntimeError, http.client.HTTPException):
                if not self._aside:
                    raise
            finally:
                _flying.discard(self)
                if self._line:
                    self._line.close()
            if self._stop.is_set():
                return nothing

    def _make_room(self) -> None:
        """Ollama kept three models at once. They filled both memories, and the whole PC lagged."""
        there = loaded()
        for name in there if self.model not in there or len(there) > 1 else ():
            if name != self.model and "embed" not in name:  # those work on the processor and are small
                ask("/api/generate", {"model": name, "keep_alive": 0}, timeout=20)

    def join(self) -> None:
        """For a helper beside a talk with the same model, which is loaded already. Nothing is unloaded or loaded."""
        self.native = "tools" in can(self.model)
        if "thinking" in can(self.model):
            self.think = "low" if "gpt-oss" in self.model else False

    def start(self) -> None:
        """Loads the model and keeps it loaded. Takes up to 20 seconds the first time."""
        self.native = "tools" in can(self.model)
        if "thinking" in can(self.model):
            self.think = "low" if "gpt-oss" in self.model else False  # this one always thinks, so then as little as possible
        while behind() and not _quiet.wait(0.2) and not self._stop.is_set():
            pass  # loading this one could put out the model the owner talks with
        self._make_room()
        ask("/api/generate", {"model": self.model, "keep_alive": "30m",
                              "options": {"num_ctx": self.context}}, timeout=180)

    def read_ahead(self, tools: list[dict] | None = None) -> None:
        """Lets the model read its instructions and tools now, so the first question doesn't have to wait for that."""
        body = {"model": self.model, "messages": self.messages, "stream": False, "keep_alive": "30m",
                "options": {"num_ctx": self.context, "num_predict": 1}}
        if tools:
            body["tools"] = tools
        if self.think is not None:
            body["think"] = self.think
        ask("/api/chat", body, timeout=60)

    def send(self, text: str, schema: dict | None = None, max_tokens: int = 2500, timeout: float = 120, picture: bytes | None = None):
        """Gives the answer piece by piece. A stopped or broken answer isn't remembered. In the background it comes in one piece."""
        if behind():
            yield from self._in_turn(lambda: list(self._send(text, schema, max_tokens, timeout, picture)), [])
        else:
            yield from self._send(text, schema, max_tokens, timeout, picture)

    def _send(self, text, schema, max_tokens, timeout, picture):
        self._stop.clear()
        body = {"model": self.model, "messages": [*self.messages, {"role": "user", "content": text}],
                "keep_alive": "30m", "options": {"num_ctx": self.context, "num_predict": max_tokens}}
        if picture:
            body["messages"][-1]["images"] = [base64.b64encode(picture).decode()]
        if self.think is not None:
            body["think"] = self.think
        if schema:  # a form is filled in, not written freely. With the usual 1.0 a model gave no facts from a page that had them
            body["format"] = schema
            body["options"]["temperature"] = COOL
        answer, calls = "", []
        with self._connect(body, timeout) as self._response:
            try:
                for line in self._response:
                    if self._stop.is_set():
                        return
                    part = json.loads(line)
                    if part.get("error"):
                        raise RuntimeError(part["error"])
                    piece = part.get("message", {}).get("content", "")
                    if piece:
                        answer += piece
                        yield piece
                    calls += part.get("message", {}).get("tool_calls") or []
                    if part.get("done"):
                        self.timing = {"load": part.get("load_duration", 0) / 1e9, "read": part.get("prompt_eval_duration", 0) / 1e9,
                                       "read_words": part.get("prompt_eval_count", 0), "write": part.get("eval_duration", 0) / 1e9,
                                       "written": part.get("eval_count", 0)}
                        break
                else:
                    raise RuntimeError("The answer was cut off")
                if schema and calls and not answer.strip():  # gpt-oss calls a tool although it was given a form
                    answer = _as_form(calls[0], schema)
                    yield answer
            except (OSError, ValueError):
                if self._stop.is_set():
                    return
                raise
            finally:
                self._response = None
        self.messages += [{"role": "user", "content": text}, {"role": "assistant", "content": answer}]

    def act(self, message: dict, tools: list[dict], max_tokens: int = 4000, timeout: float = 300) -> tuple[str, list[tuple[str, dict]]]:
        """One turn where the model may call tools: what it said, and [(tool, its fields)]. Remembered like `send`."""
        return self._in_turn(lambda: self._act(message, tools, max_tokens, timeout), ("", []))

    def _act(self, message, tools, max_tokens, timeout):
        self._stop.clear()
        body = {"model": self.model, "messages": [*self.messages, message], "tools": tools, "keep_alive": "30m",
                "options": {"num_ctx": self.context, "num_predict": max_tokens}}
        if self.think is not None:
            body["think"] = self.think
        said, thought, calls = "", "", []
        with self._connect(body, timeout) as self._response:
            try:
                for line in self._response:
                    if self._stop.is_set():
                        return "", []
                    part = json.loads(line)
                    if part.get("error"):
                        raise RuntimeError(part["error"])
                    m = part.get("message", {})
                    said, thought = said + (m.get("content") or ""), thought + (m.get("thinking") or "")
                    calls += m.get("tool_calls") or []
                    if part.get("done"):
                        break
                else:
                    raise RuntimeError("The answer was cut off")
            except (OSError, ValueError):
                if self._stop.is_set():
                    return "", []
                raise
            finally:
                self._response = None
        answer = {"role": "assistant", "content": said, **({"thinking": thought} if thought else {}), **({"tool_calls": calls} if calls else {})}
        self.messages += [message, answer]
        return said, [(c["function"]["name"], c["function"].get("arguments") or {}) for c in calls]

    def stop(self) -> None:
        self._stop.set()

