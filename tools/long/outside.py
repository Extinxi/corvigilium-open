"""A made-up outside world: web pages for research, a browser without a browser, a voice that only hums, and a scripted model.

Corvus' browser only opens named https sites, so no page can be served from 127.0.0.1. The pages are given to it the way its tests do it:
a pretend `call` behind core/browser.py's Page.
"""
import io
import json
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

import numpy as np

from core import browser, research, tasks
from voice import two


class Site:
    """Answers the calls that core/browser.py makes, from small HTML pages in memory. It keeps what was opened, written and pressed."""

    def __init__(self, pages: dict):
        self.pages, self.at, self.things = pages, "", []
        self.opened, self.values, self.pressed, self.saved = [], {}, [], []

    def __call__(self, tool, given):
        if tool == "navigate_page":
            self._go(given["url"])
        elif tool == "take_snapshot":
            return "Snapshot of " + self.at + "\n" + "\n".join(self._line(t) for t in self.things)
        elif tool == "list_pages":
            return f"1 pages (selected: 0)\n>[0] A page ({self.at})"
        elif tool == "get_page_text":
            return "\n".join(t["name"] for t in self.things)[:given.get("maxLength", 7000)]
        elif tool == "click_by_uid":
            thing = self._thing(given["uid"])
            if thing["tag"] == "a":
                self._go(urljoin(self.at, thing["href"]))
            else:
                self.pressed.append(thing["name"])
                self.saved.append((thing["name"], dict(self.values)))
        elif tool == "fill_by_uid":
            self.values[self._thing(given["uid"])["field"]] = given["value"]
        elif tool == "press_key":
            self.pressed.append("Enter")
        return "ok"

    def _go(self, address):
        self.at = address
        self.opened.append(address)
        reader = _Reader()
        reader.feed(self.pages.get(address.rstrip("/"), "<p>There is no such page</p>"))
        self.things = reader.things

    def _thing(self, uid):
        return self.things[int(uid[1:]) - 1]

    def _line(self, t):
        uid = f"uid=e{self.things.index(t) + 1}"
        if t["tag"] == "a":
            return f'{uid} a "{t["name"]}" href="{urljoin(self.at, t["href"])}"'
        if t["tag"] in ("input", "select"):
            return f'{uid} {t["tag"]} "{t["name"]}" name="{t["field"]}" value="{self.values.get(t["field"], "")}"'
        if t["tag"] == "button":
            return f'{uid} button "{t["name"]}"'
        return f'{uid} text "{t["name"]}"'


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.things, self.open = [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("input", "select"):
            self.things.append({"tag": tag, "name": a.get("aria-label", a.get("name", "")), "field": a.get("name", "")})
        elif tag in ("a", "button", "p", "li", "h1"):
            self.open = {"tag": tag, "name": "", "href": a.get("href", "")}

    def handle_data(self, data):
        if self.open:
            self.open["name"] += " ".join(data.split())

    def handle_endtag(self, tag):
        if self.open and self.open["tag"] == tag:
            self.things.append(self.open)
            self.open = None


class Hum:
    """Stands in for the voice: a quiet sound, 0.4 seconds a word."""

    def create(self, text, voice, lang="en-gb"):
        return np.zeros(int(24_000 * 0.4 * len(text.split())), np.float32) + 0.001, 24_000


class Spy:
    """Keeps what each voice was given to say."""

    def __init__(self, voice):
        self.voice, self.said = voice, []

    def create(self, text, voice, lang="en-gb"):
        self.said.append((voice, text))
        return self.voice.create(text, voice=voice, lang=lang)


def web_read(pages: dict, reads: list):
    """What core/web.py's read gives, from the pretend pages. A search finds them all."""
    def read(what, db):
        reads.append(what)
        if "://" in what:
            return pages.get(what.rstrip("/"), ("", "Nothing here"))[1]
        return "\n".join(f"{address}: {title}" for address, (title, _) in pages.items())
    return read


class Brain:
    """A scripted model behind Ollama's own addresses, so that all of Corvus' code runs.

    `script` has: talk(ask) -> the steps for that request, check -> steps, web -> steps, and plan, facts, answer, two, reached -> the form's value
    for the words asked. A step is (tool, fields) or a function of the last thing shown that gives one. `words` is what it says afterwards.
    """

    def __init__(self, model: str, script: dict):
        self.model, self.script, self.asked = model, script, []

    def call(self, path, body=None, timeout=10):
        if path == "/api/tags":
            got = {"models": [{"name": self.model, "size": 5_000_000_000, "digest": "pretend"}]}
        elif path == "/api/ps":
            got = {"models": [{"name": self.model}]}
        elif path == "/api/show":
            got = {"capabilities": ["completion", "tools"]}
        elif path == "/api/chat":
            got = {"message": self._chat(body), "done": True}
        else:
            got = {}
        return io.BytesIO(json.dumps(got).encode() + b"\n")

    def _chat(self, body):
        messages, form = body["messages"], body.get("format")
        words = messages[-1]["content"]
        self.asked.append(words)
        for kind, asked_for in (("plan", research.PLAN), ("facts", research.FACTS), ("answer", research.ANSWER), ("two", two.FORM), ("reached", tasks.REACHED)):
            if form == asked_for:
                return {"content": json.dumps(self.script[kind](words))}
        if not body.get("tools"):
            return {"content": "Ready"}
        rules = messages[0]["content"]
        kind = "web" if rules == browser.RULES else "check" if rules == tasks.CHECK else "talk"
        first = max((n for n, m in enumerate(messages) if m["role"] == "user" and (kind != "talk" or m["content"].startswith("(It is "))), default=0)
        if kind == "web" or kind == "check":
            first = 0
        done = sum(len(m.get("tool_calls") or []) for m in messages[first:])
        steps = self.script[kind](messages[first]["content"]) if kind == "talk" else self.script[kind]
        if done < len(steps):
            step = steps[done]
            name, given = step(words) if callable(step) else step
            return {"content": "", "tool_calls": [{"function": {"name": name, "arguments": given}}]}
        said = self.script.get("words", "It is done.")
        return {"content": said(kind) if callable(said) else said}


def uid(shown: str, label: str) -> str:
    """The uid of the line on the page that has this in it."""
    return next((m[1] for line in shown.splitlines() if label in line and (m := re.search(r"uid=(\w+)", line))), "e0")
