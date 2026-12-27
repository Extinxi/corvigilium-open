"""Reads one page or one search from the web as plain text. No scripts run, nothing is saved, and only normal https sites are reached."""
import ipaddress
import re
import socket
import urllib.request
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, urljoin, urlsplit

from . import guard, log

MOST = 3_000_000
SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "form", "template", "iframe"}
BLOCK = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "section", "article", "td", "th", "dt", "dd"}


class _Text(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.deep, self.links, self.at = base, [], 0, [], None

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.deep += 1
        elif tag in BLOCK:
            self.out.append("\n")
        elif tag == "a":
            self.at = (urljoin(self.base, dict(attrs).get("href") or ""), [])

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.deep = max(0, self.deep - 1)
        elif tag == "a" and self.at:
            self.links.append((" ".join("".join(self.at[1]).split()), self.at[0]))
            self.at = None

    def handle_data(self, data):
        if not self.deep:
            self.out.append(data)
            if self.at:
                self.at[1].append(data)


class _Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _open_to(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_to(address: str) -> None:
    why = guard.closed_address(address)
    if why:
        raise PermissionError(why)
    host = urlsplit(address).hostname
    try:
        found = {x[4][0] for x in socket.getaddrinfo(host, 443)}
    except OSError:
        raise ValueError(f"There is no answer from {host}") from None
    if any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in found):
        raise PermissionError("That is inside the PC or the home network")


def read(what: str, db) -> str:
    """The text of a page, or the first results of a search with their addresses."""
    what = what.strip()
    search = not re.match(r"https?://", what) and not re.fullmatch(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?", what)
    address = f"https://html.duckduckgo.com/html/?q={quote_plus(what)}" if search else re.sub(r"^http://", "https://", what if "://" in what else f"https://{what}")
    _open_to(address)
    log.write(db, "handoff", "p-0001", "Read a page on the internet", to_project="p-0001", agent="corvus", left_pc=True)
    request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Corvigilium", "Accept-Language": "en,nb;q=0.8"})
    with urllib.request.build_opener(_Careful).open(request, timeout=20) as r:
        kind = r.headers.get_content_type()
        if not kind.startswith("text/") and "json" not in kind and "xml" not in kind:
            raise ValueError(f"That is a {kind} file, not a page")
        raw = r.read(MOST).decode(r.headers.get_content_charset() or "utf-8", "replace")
    if "html" not in kind:
        return raw[:30000]
    page = _Text(address)
    page.feed(raw)
    if search:
        seen = {}
        for name, link in page.links:
            real = parse_qs(urlsplit(link).query).get("uddg", [""])[0]
            if real and name and real not in seen and len(name) > 5:
                seen[real] = name
        return "\n".join(f"{n}: {a}" for a, n in list(seen.items())[:8]) + "\n\n" + _tidy(page.out)[:6000]
    return _tidy(page.out)[:30000]


def _tidy(parts):
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\r\f\v\xa0]+", " ", "".join(parts))).strip()
