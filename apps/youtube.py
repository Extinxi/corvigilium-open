"""The first video YouTube's own search gives. Only the words of the search are sent, without a sign-in and without cookies of the owner's."""
import re
import urllib.parse
import urllib.request

FIRST = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})"')


def results(text: str) -> str:
    """The address of YouTube's results page for these words."""
    return "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": text})


def first(text: str) -> str | None:
    """The address of the video, or None when the page can't be read. Then the search page is shown instead."""
    ask = urllib.request.Request(results(text), headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en", "Cookie": "SOCS=CAI"})  # no to all tracking
    try:
        with urllib.request.urlopen(ask, timeout=6) as page:
            found = FIRST.search(page.read(3_000_000).decode("utf-8", "replace"))
    except OSError:
        return None
    return f"https://www.youtube.com/watch?v={found[1]}" if found else None
