"""What the cards for Liner and Zen do. Every command reads back from the app before it says that it worked.

`media` and `inside` are the ways in, given from outside so this can be tested without Windows.
"""
import re
import time
from difflib import SequenceMatcher
from urllib.parse import quote

from core import guard

from . import cards, youtube
from .names import FINDS, SITES, site as known_site
from .pc import PC
from .run import Result

SITE = re.compile(r"(?:https?://)?(?:[a-z0-9æøå-]+\.)+[a-z]{2,}(?:/\S*)?", re.I)
FILE = re.compile(r"\.(?:json|md|txt|py|lua|luau|exe|pdf|html?|docx?|xlsx?|png|jpe?g|zip)$", re.I)  # a file name, not a site
LANGUAGES = {"english": "en", "norwegian": "no", "norsk": "no", "swedish": "sv", "danish": "da", "german": "de", "french": "fr", "spanish": "es", "italian": "it", "portuguese": "pt",
             "dutch": "nl", "polish": "pl", "russian": "ru", "ukrainian": "uk", "turkish": "tr", "arabic": "ar", "hindi": "hi", "japanese": "ja", "korean": "ko", "chinese": "zh-CN", "latin": "la", "greek": "el", "finnish": "fi", "icelandic": "is"}



IN_IT = r"(?:on|in|inside|from|with)(?: of)?(?: the)? (?:liner|linear)(?: app)?"
ANY_MUSIC = re.compile(r"(?:(?:some|any|one|all) (?:of )?)?(?:my |the )?(?:own )?(?:music|songs?|playlists?|tunes?)|a (?:song|playlist)|(?:something|anything|whatever)(?: (?:you (?:like|want)|else|good|nice))?", re.I)  # no name was said


class Control(PC):
    """Runs the commands of the app cards, including the PC commands it inherits."""
    def __init__(self, programs, media=None, inside=None, machine=None):
        self._machine = machine
        self.programs, self.pc = programs, programs.system
        self._media, self._inside = media, inside

    @property
    def media(self):
        if self._media is None:
            from . import media
            self._media = media
        return self._media

    def inside(self, window):
        if self._inside is None:
            from .buttons import Inside
            self._inside = Inside
        return self._inside(window)

    def run(self, app: str, command: str, slots: dict, all_cards: dict, no_words_out: bool = False) -> Result | None:
        """None means the sentence wasn't about the app after all, such as "continue" when no music is on."""
        self.no_words_out, self.all_cards = no_words_out, all_cards
        self.card = next(a for a in all_cards["apps"] if a["id"] == app)
        work = getattr(self, f"_{app}_{command}", None)
        if not work:
            return Result(False, f"I can't do that in {self.card['name']} yet")
        return work(**slots)

    def _app(self):
        """The program behind the card, as Windows lists it. Its exact name, so no other program can answer."""
        for again in (False, True):
            if again or not self.programs.apps:
                self.programs.refresh()
            for a in self.programs.apps:
                if cards.plain(a["name"]) == cards.plain(self.card["name"]):
                    return a
        return None

    def _window(self):
        """Its window, opened if needed. Programs that hide beside the clock come back when they are started again."""
        app = self._app()
        if not app:
            return None
        there = self.pc.windows_of(app)
        if not there:
            self.pc.start(app)
            self.pc.wait_for(lambda: self.pc.windows_of(app), 20)
            there = self.pc.windows_of(app)
        return self.inside(there[0]) if there else None

    # --- Liner ---

    def _liner(self, by_search=False):
        """Its window with the page loaded. The first look at the page is nearly empty."""
        w = self._window()

        def ready():
            # The big player hides the list and the queue. It also opens by itself when a song is opened by its link.
            full = next((b for b in w.every("button") if b.name == "Close fullscreen"), None)
            if full:
                full.press()
                return False
            return bool(self._saved(w))
        if not w:
            return None
        search = lambda: any(x.name == "Search" for x in w.every("field"))
        if self.pc.wait_for(ready, 5):
            return w
        return w if by_search and search() or self.pc.wait_for(lambda: ready() or by_search and search(), 10) else None  # the list on the left may be folded in, and a song can still be looked up

    def _saved(self, w):
        """The saved playlists and albums in the list on the left."""
        return [x for x in w.every("link") if x.name and re.search(r"/(?:playlist|album)\?|[?&]type=(?:playlist|album)\b", x.value)]

    def playlists(self) -> list[str]:
        """Names of the saved playlists, only when Liner is open already. Looked up at most every ten minutes."""
        at, names = self.__dict__.get("_lists", (0, []))
        if names and time.monotonic() - at < 600:
            return names
        app = next((a for a in self.programs.apps if cards.plain(a["name"]) == "liner"), None)
        there = self.pc.windows_of(app) if app else []
        names = list(dict.fromkeys(x.name for x in self._saved(self.inside(there[0])))) if there else []
        self._lists = (time.monotonic(), names)
        return names

    def _liner_play_playlist(self, name="", artist=""):
        name = re.sub(r"^(?:of|off) (?=\w)", "", name, flags=re.I)  # "play off my music", as speech writes it
        any_music = not name or ANY_MUSIC.fullmatch(re.sub(rf" {IN_IT}$", "", cards.plain(name), flags=re.I))
        w = self._liner(by_search=not any_music)
        if not w:
            return Result(False, "I can't see Liner's list of playlists. Is it open and signed in?")
        saved = self._saved(w)
        name, artist = (re.sub(rf" {IN_IT}$", "", x, flags=re.I) for x in (name, artist))
        if any_music:
            return Result(False, "Which playlist?", list(dict.fromkeys(x.name for x in saved))[:8], waits="name")
        wanted = [name] + ([f"{name} from {artist}", f"{name} by {artist}"] if artist else [])
        for title in wanted:
            hits = cards.pick(title, {i: [x.name] for i, x in enumerate(saved)})
            links = {saved[i].value: saved[i] for i in hits}
            if len(links) > 1:
                return Result(False, "Which one?", [x.name for x in links.values()][:5], waits="name")
            if links:
                r = self._play_saved(w, next(iter(links.values())), artist if title == name else "")
                if r:
                    return r
        if self.no_words_out:
            return Result(False, f"{name} isn't among your saved ones. Local only is on, so I don't search for it", list(dict.fromkeys(x.name for x in saved))[:20])
        return self._play_found(w, name, artist)

    def _play_saved(self, w, link, artist):
        """None when the page shows that it is by somebody else."""
        name = link.name
        button = self._go_to(w, link, "Play all")
        if not button:
            return Result(False, f"I opened {name}, but I don't see its play button")
        if artist and not self.pc.wait_for(lambda: _shows(w, artist), 3):
            return None
        before = self.media.now(self.card["app_id"])
        button.press()
        # Something else may already be playing, so then a song has to start, maybe the same one again.
        return self._playing(lambda n: not before or not before["playing"] or n["title"] != before["title"] or n.get("since") != before.get("since"), f"Playing {name}",
                             f"I pressed play on {name}, but Liner doesn't say that it is playing")

    def _go_to(self, w, link, wanted):
        """Opens a playlist's page and gives the button named `wanted` there."""
        place = link.value.rsplit("id=", 1)[-1]
        link.press()
        return self._button(w, wanted, 10, lambda: any(place in x.value for x in w.every("page")))

    def _button(self, w, name, seconds=4, right=lambda: True):
        found = []

        def look():
            if right():
                found.extend(b for b in w.every("button") if b.name == name)
            return bool(found)
        self.pc.wait_for(look, seconds)
        return found[0] if found else None

    def _play_found(self, w, name, artist):
        field = self._search_field(w)
        if not field:
            return Result(False, f"I can't find {name} in your list, and I don't see Liner's search")
        field.write(f"{name} {artist}".strip())
        want, by = _letters(name), _letters(artist)

        def songs():
            return [b for b in w.every("button") if _letters(b.name).startswith(want) and by in _letters(b.name) and len(b.name) > len(name) + 1]
        self.pc.wait_for(lambda: any(b.name == "Songs" for b in w.every("button")), 6)
        tab = next((b for b in w.every("button") if b.name == "Songs"), None)
        if tab:
            tab.press()
        self.pc.wait_for(songs, 6)
        found = songs()
        if not found:
            return Result(False, f"I can't find {name}{' by ' + artist if artist else ''} in Liner", left_pc=True)
        found[0].press()
        r = self._playing(lambda n: _letters(n["title"]).startswith(want) and by in _letters(n["artist"]), None, f"I tried to play {name}, but Liner plays something else or nothing")
        r.left_pc = True
        return r

    def _search_field(self, w):
        def field():
            return next((x for x in w.every("field") if x.name == "Search"), None)
        if not field():
            opener = next((b for b in w.every("button") if not b.name), None)  # the first button without a name opens it
            if opener:
                opener.press()
                self.pc.wait_for(field, 4)
        return field()

    def _playing(self, right, say, otherwise):
        n = self._seen(lambda n: n["playing"] and right(n), 10)
        return Result(True, say or f"Playing {_song(n)}") if n else Result(False, otherwise)

    def _seen(self, right, seconds):
        """The first right answer. Between two songs Windows shows an empty title for a moment."""
        seen = []

        def look():
            n = self.media.now(self.card["app_id"])
            if n and n["title"] and right(n):
                seen.append(n)
            return bool(seen)
        self.pc.wait_for(look, seconds)
        return seen[0] if seen else None

    def _tell(self, what, right, say, otherwise):
        before = self.media.now(self.card["app_id"])
        if not before:
            return None
        if what in ("pause", "play") and right(before, before):
            return Result(True, "The music was already paused" if what == "pause" else "It is already playing")
        self.media.tell(self.card["app_id"], what)
        n = self._seen(lambda n: right(n, before), 4)
        return Result(True, say(n)) if n else Result(False, otherwise)

    def _liner_pause(self):
        return self._tell("pause", lambda n, b: not n["playing"], lambda n: "Paused", "Liner didn't pause")

    def _liner_resume(self):
        return self._tell("play", lambda n, b: n["playing"], lambda n: f"Playing {_song(n)}", "Liner didn't start again")

    def _liner_next(self):
        return self._tell("next", lambda n, b: n["title"] != b["title"], lambda n: f"Playing {_song(n)}", "Liner stayed on the same song")

    def _liner_previous(self):
        # The same title is right too: early in a song it goes back one, later it starts the song over.
        return self._tell("previous", lambda n, b: True, lambda n: "Went back", "Liner stayed on the same song")

    def _liner_whats_playing(self):
        n = self.media.now(self.card["app_id"])
        return Result(True, (_song(n) if n["playing"] else f"Nothing right now. Last was {_song(n)}") if n and n["title"] else "Nothing is playing in Liner")

    def _liner_like(self):
        return self._like("Like", "Unlike", "Liked", "You already like")

    def _liner_unlike(self):
        return self._like("Unlike", "Like", "Took back the like on", "You hadn't liked")

    def _like(self, press, after, done, already):
        """The name of the button is the state: pressing "Like" makes it "Unlike"."""
        n, w = self.media.now(self.card["app_id"]), None
        if n and n["title"]:
            w = self._liner()
        if not w:
            return Result(False, "Nothing is playing in Liner")
        button = self._button(w, press, 1)
        if not button:
            return Result(True, f"{already} {n['title']}") if self._button(w, after, 1) else Result(False, "I don't see Liner's like button")
        button.press()
        if not self._button(w, after, 4):
            return Result(False, "I pressed the like button, but nothing changed")
        return Result(True, f"{done} {_song(n)}", undo=("unlike" if press == "Like" else "like", {}))

    def _row_menu(self, w, title, artist, strict=False):
        """Opens the menu in the song's row. A song's row is one button that holds its own "More options".

        `strict` is for taking something away: "Intro" may not hit "Intro (Remix)", or an "Intro" by somebody else.
        """
        def right(b):
            if not b.name.startswith(title) or not b.name.endswith("More options") or _letters(artist) not in _letters(b.name[len(title):]):
                return False
            first = next((t.name for t in b.every("text") if t.name), None)
            return first == title or first is None and not strict

        def row():
            return next((b for b in w.every("button") if right(b)), None)
        self.pc.wait_for(row, 4)
        it = row()
        more = next((b for b in it.every("button") if b.name == "More options"), None) if it else None
        return bool(more and more.press())

    def _liner_add_to_playlist(self, playlist=""):
        n = self.media.now(self.card["app_id"])
        w = self._liner() if n and n["title"] else None
        if not w:
            return Result(False, "Nothing is playing in Liner")
        mine = [x.name for x in self._own(w)]
        if not playlist or cards.plain(playlist) in ("a playlist", "playlist"):
            return Result(False, "Which playlist?", mine[:8], waits="playlist")
        queue = None
        if not any(b.name.startswith(n["title"]) and b.name.endswith("More options") for b in w.every("button")):
            queue = self._button(w, "Queue", 2)
            if queue:
                queue.press()
        add = self._button(w, "Add to playlist") if self._row_menu(w, n["title"], n["artist"]) else None
        if not add:
            return Result(False, "I don't see the song's menu in Liner")
        add.press()

        def offered():  # "Late night Late night 31 tracks"
            return {m[1]: b for b in w.every("button") if (m := re.fullmatch(r"(.+?) \1 \d+ (?:tracks?|songs?)", b.name))}
        self.pc.wait_for(offered, 5)
        choices = offered()
        hits = cards.pick(playlist, {name: [name] for name in choices})
        if len(hits) != 1:
            return Result(False, "Which one?" if hits else f"I can't add to a playlist called {playlist}. Which one?", (hits or list(choices))[:8], waits="playlist")
        choices[hits[0]].press()
        done = self.pc.wait_for(lambda: any(t.name == "Added to playlist" for t in w.every("text")), 5)
        if queue:
            queue.press()  # closes it again
        if not done:
            return Result(False, f"Liner didn't say that it added the song to {hits[0]}")
        return Result(True, f"Added {n['title']} to {hits[0]}", undo=("remove_from_playlist", {"playlist": hits[0], "title": n["title"], "artist": n["artist"]}))

    def _own(self, w):
        """The playlists a song can be added to. Liked Songs and collections by others can't take one."""
        return [x for x in self._saved(w) if "/playlist?" in x.value and x.name != "Liked Songs"]

    def _liner_remove_from_playlist(self, playlist, title="", artist=""):
        w = self._liner()
        if not w:
            return Result(False, "I can't see Liner's list of playlists")
        if not title:
            n = self.media.now(self.card["app_id"])
            if not n or not n["title"]:
                return Result(False, "Nothing is playing in Liner")
            title, artist = n["title"], n["artist"]
        saved = self._own(w)
        hits = cards.pick(playlist, {i: [x.name] for i, x in enumerate(saved)})
        if len(hits) != 1:
            return Result(False, "Which playlist?", [saved[i].name for i in hits] or [x.name for x in saved][:8], waits="playlist")
        link = saved[hits[0]]
        if not self._go_to(w, link, "Play all"):
            return Result(False, f"I can't open {link.name}")
        # Only a part of a long list exists in the window, so the playlist's own search brings the row there.
        search = next((x for x in w.every("field") if x.name.startswith("Search in playlist")), None)
        if search:
            search.write(title)
        try:
            remove = self._button(w, "Remove from playlist") if self._row_menu(w, title, artist, strict=True) else None
            if not remove:
                return Result(False, f"I don't see {title} in {link.name}")
            seen = sum(title in t.name for t in w.every("text"))
            remove.press()
            confirm = self._button(w, "Confirm")
            if not confirm or sum(title in t.name for t in w.every("text")) <= seen:  # the question has to name this song
                return Result(False, "Liner asked something I didn't expect, so I stopped")
            confirm.press()
            done = self.pc.wait_for(lambda: not self._button(w, "Confirm", 0), 5)
        finally:
            if search:
                search.write("")
        return Result(done, f"Took {title} out of {link.name}" if done else "Liner didn't take it out")

    def _liner_rename_playlist(self, playlist, new_name=""):
        """Liner's name field can't be written from outside, so the owner types the name."""
        w = self._liner()
        saved = [x for x in self._saved(w) if "playlist" in x.value] if w else []
        hits = cards.pick(playlist, {i: [x.name] for i, x in enumerate(saved)})
        if len(hits) != 1:
            return Result(False, f"I can't find a playlist called {playlist}" if not hits else "Which playlist? Say the whole sentence again")
        more = self._go_to(w, saved[hits[0]], "More")
        rename = self._button(w, "Rename") if more and more.press() else None
        if not rename:
            return Result(False, "I don't see where to rename it in Liner")
        self.pc.to_front(self.pc.windows_of(self._app())[0])
        rename.press()
        return Result(True, "The name is open in Liner. Type the new one there, because I can't write in that field")

    # --- Zen ---

    def _zen_search(self, text):
        # Zen could read something that begins with a dash or a slash as a setting for itself.
        text = " ".join(re.sub(r"[\x00-\x1f]", " ", text).split()).lstrip("-/ ")
        if not text:
            return Result(False, "What shall I search for?")
        return self._zen(["--search", text], lambda title: text.casefold()[:40] in title.casefold(), f"Searching for {text}")

    def _zen_play_video(self, video=""):
        if not video:
            return Result(False, "Which video?", waits="video")
        address = youtube.first(video)
        if address:
            return self._zen(["--new-tab", address], None, f"Playing {video} on YouTube")
        return self._zen_search_videos(video)

    def _zen_search_videos(self, text):
        return self._zen(["--new-tab", youtube.results(text)], None, f"Here is {text} on YouTube")

    def _zen_search_site(self, site, text):
        words = " ".join(re.sub(r"[\x00-\x1f]", " ", text).split())
        known = known_site(site)
        if not known or known[0] not in FINDS or not words:
            return None
        site = known[0]
        return self._zen(["--new-tab", FINDS[site].format(quote(words, safe=""))], None, f"Here is {words} on {'YouTube' if site == 'youtube' else SITES[site]}")

    def _zen_open_site(self, site):
        known = known_site(site)
        site = SITES[known[0]] if known else site
        address = re.sub(r" dot ", ".", site.strip(), flags=re.I)
        if not SITE.fullmatch(address) or FILE.search(address):
            return None
        address = re.sub(r"^(?:https?://)?", "https://", address, flags=re.I)
        why = guard.closed_address(address)
        if why:
            return Result(False, f"I can't open that. {why}")
        return self._zen(["--new-tab", address], None, f"Opened {address.removeprefix('https://')}")

    def _zen_new_tab(self):
        return self._zen(["--new-tab", "about:newtab"], None, "Here is a new tab")

    def _zen_new_window(self):
        return self._zen(["--new-window", "about:newtab"], None, "Here is a new window")

    def _zen_private(self):
        return self._zen(["--private-window"], None, "Here is a private window")

    def _zen_weather(self, place=""):
        place = re.sub(r"[^\w -]", "", place).strip()
        if not place:
            return self._zen_open_site("yr.no")
        return self._zen(["--new-tab", f"https://www.yr.no/en/search?q={quote(place)}"], None, f"Here is the weather for {place}")

    def _zen_directions(self, place):
        return self._zen(["--new-tab", f"https://www.google.com/maps/search/{quote(place, safe='')}"], None, f"Here is {place} on the map")

    def _zen_translate(self, text, language="english"):
        code = LANGUAGES.get(cards.plain(language))
        if not code:
            return Result(False, f"I don't know the language {language}")
        return self._zen(["--new-tab", f"https://translate.google.com/?sl=auto&tl={code}&text={quote(text, safe='')}"], None, f"Here it is in {language.capitalize()}")

    def _other_browser(self, arguments, say):
        """Without Zen, the browser Windows uses. It has no window to look at from here, so it only says what it asked for."""
        address = f"https://duckduckgo.com/?q={quote(arguments[1], safe='')}" if arguments[0] == "--search" else arguments[-1]
        if not address.startswith("https://"):
            return Result(False, "That works in Zen, and I can't find Zen on this PC")
        self.pc.browse(address)
        return Result(True, f"{say}, in your browser", left_pc=True)

    def _zen(self, arguments, right, say):
        app = self._app()
        if not app:
            return self._other_browser(arguments, say)
        before = {(w, self.pc.title(w)) for w in self.pc.windows_of(app)}
        self.pc.launch(self.card["path"], arguments)

        def good():
            now = {(w, self.pc.title(w)) for w in self.pc.windows_of(app)}
            return any(right(title) for _, title in now) if right else bool(now - before)
        done = self.pc.wait_for(good, 15)
        return Result(done, say if done else "I asked Zen, but I don't see the page", left_pc=True)


def _shows(w, artist):
    """The artist's name is on the page, also when it was heard a little wrong, such as Juice World."""
    want = _letters(artist)
    names = {_letters(x.name) for kind in ("link", "text", "button") for x in w.every(kind)}
    return any(want in n or SequenceMatcher(None, want, n).ratio() > 0.75 for n in names if n)


def _letters(text):
    return re.sub(r"[\W_]+", "", cards.plain(text).replace("&", "and"))


def _song(n):
    return n["title"] + (f" by {n['artist']}" if n["artist"] else "")
