import unittest
from unittest import mock

from apps import cards, run
from apps.control import Control
from core import route, understand
from models import catalog
from tests.test_apps import FakePC
from tests.test_route import RouteWorld
from ui.bridge import Bridge


class Thing:
    def __init__(self, name="", value="", press=None, id="", texts=()):
        self.name, self.value, self.id, self.enabled, self.fixed, self._press, self._texts = name, value, id, True, False, press, texts

    def press(self):
        if self._press:
            self._press()
        return True

    def write(self, text):
        self.value = text
        return True

    def texts(self):
        return list(self._texts)


class Window:
    def __init__(self):
        self.things = {"link": [], "button": [], "field": [], "text": [], "page": [Thing(value="app://home")]}
        self.ids = {}

    def every(self, kind):
        return list(self.things[kind])

    def by_id(self, name):
        return self.ids.get(name)


class Media:
    def __init__(self):
        self.state, self.told = None, []

    def now(self, app_id):
        return dict(self.state) if self.state else None

    def tell(self, app_id, what):
        self.told.append(what)
        if what in ("play", "pause"):
            self.state["playing"] = what == "play"
        else:
            self.state["title"] += "+"
        return True


class ControlWorld(RouteWorld):
    def setUp(self):
        super().setUp()
        self.pc.list.append(dict(name="Liner", id="liner-id", exe=r"C:\Liner.exe"))
        self.pc.launched, self.pc.game, self.pc.titles = [], False, {}

        def launch(path, arguments):
            self.pc.launched.append(arguments)
            self.pc.open.add("zen-id")
            self.pc.titles["zen-id"] = f"{arguments[1]} at DuckDuckGo — Zen Browser"
        self.pc.launch, self.pc.title, self.pc.game_on = launch, lambda w: self.pc.titles.get(w, ""), lambda: self.pc.game
        self.window, self.media = Window(), Media()
        self.corvus.control = Control(self.corvus.programs, self.media, lambda w: self.window)
        self.told = []
        self.corvus.control.tell_later = self.told.append

    def left(self):
        return self.db.execute("SELECT count(*) FROM events WHERE left_pc=1").fetchone()[0]


class LinerTest(ControlWorld):
    def setUp(self):
        super().setUp()
        for n, name in enumerate(("Goodbye & Good Riddance", "Late night", "Late drive")):
            self.window.things["link"].append(Thing(name, f"#/library/playlist?id=L{n}", lambda n=n, name=name: self.go(n, name)))
        self.window.things["link"].append(Thing("Home", "#/home"))

    def go(self, n, name):
        self.window.things["page"] = [Thing(value=f"#/library/playlist?id=L{n}")]
        self.window.things["text"] = [Thing("Juice WRLD")]
        self.window.things["button"] = [Thing("Play all", press=lambda: setattr(self.media, "state", {"title": f"first of {name}", "artist": "x", "playing": True}))]

    def test_saved_album(self):
        r = self.say("Play Goodbye and Good Riddance from Juice WRLD")
        self.assertEqual((r.text, self.media.state["title"]), ("Playing Goodbye & Good Riddance", "first of Goodbye & Good Riddance"))
        self.assertEqual((self.left(), self.pc.started), (0, ["liner-id"]))

    def test_by_somebody_else(self):
        self.assertIn("can't find", self.say("play Late night by Nobody Xyz").text)
        self.assertIsNone(self.media.state)
        self.assertEqual(self.say("play Late night by Juice World").text, "Playing Late night")

    def test_asks_which_and_waits(self):
        r = self.say("play my music")
        self.assertEqual((r.text, r.choices[0], r.lead), ("Which playlist?", "Goodbye & Good Riddance", "play"))
        self.assertEqual(self.say("late").choices, ["Late night", "Late drive"])
        self.assertEqual(self.say("Late drive.").text, "Playing Late drive")
        self.say("play my music")
        self.time += 200
        self.assertEqual(self.say("Late drive", ("answer", "model")).text, "model")
        self.say("play my music")
        self.assertEqual(self.say("no").text, "Okay")

    def test_a_song_from_the_search(self):
        field = Thing("Search")
        song = Thing("Lucid Dreams Juice WRLD 3:59", press=lambda: setattr(self.media, "state", {"title": "Lucid Dreams", "artist": "Juice WRLD", "playing": True}))
        self.window.things["button"] = [Thing("", press=lambda: self.window.things["field"].append(field)), Thing("Songs", press=lambda: self.window.things["button"].append(song))]
        r = self.say("play lucid dreams by Juice WRLD")
        self.assertEqual((r.text, field.value, r.left_pc, self.left()), ("Playing Lucid Dreams by Juice WRLD", "lucid dreams Juice WRLD", True, 1))
        self.assertIn("can't find", self.say("play qwertyuiop").text)
        catalog.put(self.db, "local_only", "on")
        field.value = ""
        self.corvus.picked = True  # a model chose the song, so no words go out
        self.assertIn("don't search", self.corvus.control.run("liner", "play_playlist", {"name": "qwertyuiop"}, self.corvus.cards, True).say)
        self.assertEqual(field.value, "")
        self.assertIn("can't find", self.say("play qwertyuiop").text)  # the owner's own words are the order
        self.assertEqual(field.value, "qwertyuiop")

    def test_the_list_is_folded_in(self):
        """No playlist can be seen, but the search is there, so a song is still looked for."""
        self.window.things["link"], self.window.things["field"] = [], [Thing("Search")]
        self.assertIn("I can't find Harbour", self.say("play Harbour").text)
        self.window.things["field"] = []
        self.assertIn("I can't see Liner's list", self.say("play Harbour").text)

    def test_pause_next_and_when_nothing_plays(self):
        self.assertEqual(self.say("continue", ("answer", "go on")).text, "go on")
        self.media.state = {"title": "A", "artist": "B", "playing": True}
        self.assertEqual([self.say(x).text for x in ("stop the music", "pause", "play again", "next song", "what song is this")],
                         ["Paused", "The music was already paused", "Playing A by B", "Playing A+ by B", "A+ by B"])
        self.assertEqual(self.media.told, ["pause", "play", "next"])
        self.assertEqual(self.say("stop").text, "Stopped")
        self.assertEqual(self.media.told, ["pause", "play", "next"])

    def test_like_and_undo(self):
        self.assertIn("Nothing is playing", self.say("like this song").text)
        self.media.state = {"title": "Intro", "artist": "Juice WRLD", "playing": True}
        heart = Thing("Like", press=lambda: setattr(heart, "name", "Unlike" if heart.name == "Like" else "Like"))
        self.window.things["button"] = [Thing("Me Likey"), heart]
        self.assertEqual((self.say("like this song").text, heart.name), ("Liked Intro by Juice WRLD", "Unlike"))
        self.assertEqual((self.say("like this song").text, heart.name), ("You already like Intro", "Unlike"))
        self.assertEqual((self.say("undo").text, heart.name), ("Took back the like on Intro by Juice WRLD", "Like"))
        self.say("like this song")
        self.say("Dentist tomorrow at nine")
        self.assertIn("Dentist", self.say("undo").text)
        self.assertEqual(heart.name, "Unlike")

    def test_add_to_a_playlist_and_undo(self):
        self.media.state = {"title": "Intro", "artist": "Juice WRLD", "playing": True}
        buttons, pressed = self.window.things["button"], []

        def shows(*names, then=None):
            return lambda: buttons.extend(Thing(x, press=lambda x=x: (pressed.append(x), then and then(x))) for x in names)
        row = Thing("Intro Juice WRLD 1:12 More options")
        row.every = lambda kind: [Thing("Intro")] if kind == "text" else [Thing("More options", press=shows("Add to playlist", "Remove from playlist", "Delete", then=chosen))]

        def chosen(x):
            if x == "Add to playlist":
                shows("Late night Late night 31 tracks", "Create playlist", then=lambda x: self.window.things["text"].append(Thing("Added to playlist")))()
            elif x == "Remove from playlist":
                self.window.things["text"].append(Thing("Remove Intro from this playlist"))
                shows("Cancel", "Confirm", then=lambda x: buttons.clear())()
        buttons.append(Thing("Queue", press=lambda: buttons.append(row)))
        self.assertEqual(self.say("add this to my playlist").text, "Which playlist?")
        self.assertEqual(self.say("late night").text, "Added Intro to Late night")
        self.go = lambda n, name: (self.window.things.update(page=[Thing(value=f"#/library/playlist?id=L{n}")]), buttons.clear(), buttons.extend([Thing("Play all"), row]))
        self.window.things["link"][1]._press = lambda: self.go(1, "")
        buttons = self.window.things["button"]
        remix = Thing("Intro (Remix) Juice WRLD 1:12 More options")
        remix.every = lambda kind: [Thing("Intro (Remix)")] if kind == "text" else self.fail("the wrong song")
        field, before = Thing("Search in playlist"), self.window.things["link"][1]._press
        self.window.things["field"].append(field)
        self.window.things["link"][1]._press = lambda: (before(), buttons.insert(0, remix))
        self.assertEqual(self.say("undo").text, "Took Intro out of Late night")
        self.assertEqual(pressed, ["Add to playlist", "Late night Late night 31 tracks", "Remove from playlist", "Confirm"])

    def test_the_way_people_say_it(self):
        for said in ("Can you skip this song?", "No, I asked you, can you uh skip this song please"):
            self.assertEqual([m.command for m in cards.orders(said, self.corvus.cards, tested_only=False)], ["next"], said)
        self.assertEqual([m.command for m in cards.orders("Can you open Liner and play goodbye good riddance?", self.corvus.cards, tested_only=False)], ["open", "play_playlist"])
        self.assertEqual(cards.orders("show me how that works", self.corvus.cards, tested_only=False), [])


class ZenTest(ControlWorld):
    def test_videos(self):
        with mock.patch("apps.youtube.first", lambda t: f"https://www.youtube.com/watch?v={t}"):
            for said in ("Can you play a music video by Juice WRLD?", "play juice wrld on youtube", "open youtube and play Juice WRLD"):
                self.pc.launched.clear()
                self.say(said)
                self.assertEqual([a[1].lower() for a in self.pc.launched], ["https://www.youtube.com/watch?v=juice wrld"], said)
        self.pc.launched.clear()
        self.say("can you open YouTube")
        self.assertEqual(self.pc.launched, [["--new-tab", "https://youtube.com"]])

    def test_search_only_searches(self):
        r = self.say('open Zen and search for "blåbær" & del *.*')
        self.assertEqual((self.pc.launched, r.left_pc, self.left()), ([["--search", '"blåbær" & del *.*']], True, 1), r)
        self.say("search for --profile C:\\x")
        self.assertEqual(self.pc.launched[1], ["--search", "profile C:\\x"])

    def test_sites(self):
        self.say("open example.com/a")
        self.assertEqual(self.pc.launched, [["--new-tab", "https://example.com/a"]])
        for bad in ("open 192.168.1.1", "open router.local", "open file:///c:/x.exe", "open javascript:alert.x"):
            self.say(bad)
        self.assertEqual(len(self.pc.launched), 1)


class OtherBrowserTest(ControlWorld):
    def test_without_zen_the_usual_browser_is_used(self):
        went, control = [], self.corvus.control
        self.pc.browse = went.append
        with mock.patch.object(control, "_app", lambda: None), mock.patch.object(control, "card", {"path": ""}, create=True):
            self.assertTrue(control._zen(["--search", "red & blue"], None, "Searching").ok)
            self.assertTrue(control._zen(["--new-tab", "https://example.com/a"], None, "Opened").ok)
            self.assertFalse(control._zen(["--private-window"], None, "Private").ok)
            self.assertFalse(control._zen(["--new-tab", "about:newtab"], None, "New").ok)
        self.assertEqual(went, ["https://duckduckgo.com/?q=red%20%26%20blue", "https://example.com/a"])

    def test_only_web_addresses(self):
        from apps import windows
        for bad in ("file:///C:/x.exe", "calc.exe", "https://a b", "javascript:1"):
            with self.assertRaises(ValueError):
                windows.browse(bad)


if __name__ == "__main__":
    unittest.main()
