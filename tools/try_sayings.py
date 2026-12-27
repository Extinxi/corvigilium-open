"""Says the same orders in very many ways to a pretend PC, and checks that the same thing happens each time. No model and nothing real is used.

    python -m tools.try_sayings [--part 1/4] [--all] [--seed 2] [--file ways.json]        a file is a list of [what it is, the sentence, what should happen]; --model qwen3.5:9b lets a real model take what no command takes; without --all it takes a fixed sample, a minute at most
Two ideas of others: every way of saying something has a test, built from templates (Home Assistant's intents), and small changes that mean nothing may change nothing (CheckList, Ribeiro and others 2020).
WRONG is something else than what was asked. "To a model" is only slower: the sentence wasn't sure enough for a ready command.
"""
import itertools
import json
import random
import sys
import time
import unittest
from unittest import mock
from urllib.parse import quote

BEFORE = ["", "", "can you ", "could you please ", "hey corvus, ", "okay so ", "I want you to ", "uh can you um ", "very good, now ", "alright can you just ", "yo ", "go ahead and ", "I need you to "]
AFTER = ["", "", " please", " for me", " right now", ".", "?", " thanks", " for me please", ", thank you"]
THINGS = ["Pokemon", "lofi music", "how to tie a tie", "the black death", "Minecraft builds", "cheap flights to Rome", "a quiet place"]
SITES = {"youtube": ["YouTube", "youtube", "you tube", "Youtube"], "reddit": ["reddit"], "wikipedia": ["Wikipedia"], "github": ["GitHub"], "twitch": ["twitch"], "google": ["Google"]}
SEARCH = ["open {s} and search for {x}", "open {s} and search up {x}", "open {s} and search {x}", "open {s} and look up {x}", "open up {s} and search for {x}", "go to {s} and search for {x}", "go on {s} and look up {x}",
          "go into {s} and search up {x}", "search for {x} on {s}", "search up {x} on {s}", "search {x} on {s}", "look up {x} on {s}", "search {s} for {x}", "open {s} and search for {x} inside {s}", "open {s} and search up {x} on {s}",
          "open {s}, search for {x}", "open {s} then search for {x}", "open {s} and then search up {x}", "find {x} on {s}", "open {s} and find {x}", "pull up {s} and search for {x}", "search for {x} inside {s}", "open {s} and type in {x}",
          "go to {s} and type {x} in the search bar", "open {s} and search for {x} there", "open {s} and search for {x} in the search bar", "in {s} search for {x}", "on {s}, look up {x}", "open {s} and can you search for {x}"]
PLAY = ["play {x} on {s}", "open {s} and play {x}", "go to {s} and play {x}", "go on {s} and put on {x}", "put on {x} on {s}", "open {s} and play {x} on {s}", "open {s} then play {x}"]
WEB = ["search for {x}", "search up {x}", "look up {x}", "google {x}", "search the web for {x}", "search the internet for {x}", "open the browser and search for {x}", "open Zen and search for {x}", "do a web search for {x}"]
APPS = {"Steam": ["Steam", "steam"], "Discord": ["Discord", "discord"], "Nimbus Sync": ["Nimbus Sync"], "OBS Studio (64bit)": ["OBS", "obs studio"], "Blender 5.3": ["Blender"], "Visual Studio Code": ["VS Code", "visual studio code"]}
OPEN = ["open {a}", "open up {a}", "start {a}", "launch {a}", "pull up {a}", "start up {a}", "fire up {a}", "get {a} open", "bring up {a}"]
SMALL = {"pc.volume_set{'level': '30'}": ["set the volume to 30", "volume 30", "put the volume on 30", "turn the volume to 30", "change the volume to 30", "make the volume 30", "turn the volume down to 30", "set volume at 30"],
         "pc.volume_up{}": ["turn it up", "louder", "turn up the volume", "turn the volume up", "turn the volume up a little bit", "make it louder", "raise the volume", "increase the volume", "turn up the music"],
         "pc.volume_down{}": ["turn it down", "quieter", "turn down the volume", "turn the volume down a bit", "make it quieter", "lower the volume", "decrease the volume", "turn the music down"],
         "pc.mute{}": ["mute", "mute the sound", "mute the pc", "turn off the sound", "turn the sound off"],
         "liner.next{}": ["next song", "skip this song", "skip the song", "play the next song", "go to the next song", "skip"],
         "liner.previous{}": ["previous song", "go back to the previous song", "play the previous song", "last song"],
         "pc.close_tab{}": ["close the tab", "close this tab"], "pc.page_back{}": ["go back a page", "go back one page"], "pc.refresh{}": ["refresh the page", "reload the page"],
         "pc.scroll_down{}": ["scroll down", "scroll down a bit"], "pc.lock{}": ["lock the pc", "lock my computer", "lock the computer"], "pc.screenshot{}": ["take a screenshot", "screenshot", "take a picture of the screen"]}
NOTHING = ["don't open {s}", "why did you open {s}", "how do I search for {x} on {s}", "I searched for {x} on {s} yesterday", "did you open {s}", "what is {s}", "do not search for {x} on {s}", "I was on {s} and looked up {x}",
           "never open {s} by yourself", "what happens if I open {s} and search for {x}", "you opened {s} instead of {a}", "I told you not to open {a}", "should I open {a} or {s}", "when did I open {a}", "stop opening {s}",
           "is {a} better than {s}", "can {s} play {x}", "tell me about {x}", "who made {s}"]


def orders(rand):
    """(what it is, the sentence, what should happen). What happens is a list of pages, programs and commands."""
    from apps import names
    where = lambda s, x: names.FINDS[s].format(quote(x, safe=""))
    for t, (s, said), x in itertools.product(SEARCH, [(k, v) for k, vs in SITES.items() for v in vs], THINGS):
        yield "search in a site", t.format(s=said, x=x), [where(s, x)]
    for t, said, x in itertools.product(PLAY, SITES["youtube"], THINGS):
        yield "play on YouTube", t.format(s=said, x=x), ["zen.play_video" + str({"video": x})]
    for t, x in itertools.product(WEB, THINGS):
        yield "search the web", t.format(x=x), [x]
    for t, (a, said) in itertools.product(OPEN, [(k, v) for k, vs in APPS.items() for v in vs]):
        yield "open a program", t.format(a=said), [a]
    for t, (s, said) in itertools.product(OPEN + ["go to {a}", "take me to {a}"], [(k, v) for k, vs in SITES.items() for v in vs if k != "github"]):  # GitHub is GitHub Desktop, which is installed
        yield "open a site", t.format(a=said), ["site:" + s]
    for (a, x), (b, y) in itertools.permutations([(k, v[0]) for k, v in APPS.items()], 2):
        yield "two orders", f"open {x} and {y}", [a, b]
        yield "two orders", f"open {x} and then open {y}", [a, b]
        yield "two orders", f"open {x} and set the volume to 30", [a, "pc.volume_set{'level': '30'}"]
        yield "two orders", f"open {x} and open YouTube", [a, "site:youtube"]
    for what, ways in SMALL.items():
        for w in ways:
            yield "small ones", w, [what]
    for t, said, (a, called), x in itertools.product(NOTHING, ["YouTube", "reddit"], [(k, v[0]) for k, v in APPS.items()][:3], THINGS[:3]):
        yield "no order", t.format(s=said, a=called, x=x), []


def said_as(rand, text, kind):
    """The same sentence as people and speech recognition give it."""
    if kind == "no order":
        return rand.choice(["", "", "hey corvus, ", "uh "]) + text + rand.choice(["", ".", "?"])
    words = text.split()
    if rand.random() < .25:
        words.insert(rand.randrange(1, len(words)) if len(words) > 1 else 0, rand.choice(["uh", "um"]))
    text = " ".join(words)
    before, after = rand.choice(BEFORE), rand.choice(AFTER)
    text = before + text + after
    return text[:1].upper() + text[1:] if rand.random() < .6 else text


def run(count=1200, part=1, parts=1, seed=1, given=None, model=""):
    """[(what it is, the sentence, wanted, what happened)] for all that went wrong, those a model gets, and how many were said.

    `model`: this one really answers what no ready command takes. It works on the same pretend PC."""
    from core import plain, route
    from core.route import Reply
    from tests import test_names as t
    real_session, real_can = route.ollama.Session, route.ollama.can
    rand = random.Random(seed)
    kinds = {}
    for kind, text, want in orders(rand):
        kinds.setdefault(kind, []).append((text, want))
    if given:
        kinds = {kind: [] for kind, *_ in given}
    chosen = [tuple(g) for g in given or []]
    for kind, all_ in kinds.items():
        some = all_ if count is None else rand.sample(all_, min(len(all_), count // len(kinds)))
        chosen += [(kind, said_as(rand, text, kind), want) for text, want in some]
    wrong, slow, n = [], [], {k: 0 for k in kinds}

    class Say(t.NamesTest):
        def runTest(self):
            corvus, done = self.corvus, []
            real, sites = corvus._app_command, {"https://" + v: k for k, v in t.names.SITES.items()}

            def app(a, name, slots, *k, **kw):
                before = len(self.zen)
                r = real(a, name, slots, *k, **kw)
                if r is None:
                    return r
                if a == "zen" and name != "play_video":
                    done.extend("site:" + sites[z] if z in sites else z for z in self.zen[before:])
                else:
                    done.append(f"{a}.{name}{slots}".replace(" percent'", "'"))
                return r
            corvus._app_command = app
            if model:
                self.enterContext(mock.patch.object(route.ollama, "Session", real_session))
                self.enterContext(mock.patch.object(route.ollama, "can", real_can))
                t.catalog.put(self.db, "memory", "off")
                corvus.rewrite = plain.rewrite
                corvus.take_over = lambda task, *a, **k: done.append(f"mouse: {task}") or Reply("I did it", made=True)
            else:
                corvus._model = lambda text, *a, **k: Reply("MODEL")
            for kind, text, want in chosen[part - 1::parts]:
                done.clear(), self.zen.clear(), self.pc.started.clear(), self.pc.open.clear()
                corvus.waiting = None
                self.db.execute("DELETE FROM said")
                try:
                    begun = time.monotonic()
                    reply = corvus.hear(text).text
                    if model:
                        print(f"{time.monotonic() - begun:.1f} s | {text} | {reply[:120]!r}", file=sys.stderr, flush=True)
                except Exception as e:
                    reply = f"{type(e).__name__}: {e}"
                    done.append("!!" + reply)
                did = [t.INSTALLED[int(i[3:])] for i in self.pc.started] + done
                n[kind] += 1
                if sorted(map(str.casefold, did)) != sorted(map(str.casefold, want)):
                    (slow if reply == "MODEL" and not did and want else wrong).append((kind, text, want, did or reply[:90]))
    with mock.patch("apps.youtube.first", lambda text: None):
        result = unittest.TextTestRunner(verbosity=0).run(Say())
    if not result.wasSuccessful():
        sys.exit("The pretend PC failed")
    return wrong, slow, n


if __name__ == "__main__":
    words = sys.argv[1:]
    part, parts = map(int, words[words.index("--part") + 1].split("/")) if "--part" in words else (1, 1)
    seed = int(words[words.index("--seed") + 1]) if "--seed" in words else 1
    given = json.load(open(words[words.index("--file") + 1], encoding="utf-8")) if "--file" in words else None
    wrong, slow, n = run(None if "--all" in words else 1200, part, parts, seed, given, words[words.index("--model") + 1] if "--model" in words else "")
    for title, some in (("WRONG", wrong), ("to a model", slow)):
        for kind, text, want, did in some:
            print(f"{title} | {kind} | {text} | wanted {want} | got {did}")
    for kind, count in n.items():
        print(f"==== {kind}: {count} said, {sum(w[0] == kind for w in wrong)} wrong, {sum(w[0] == kind for w in slow)} to a model")
    print(f"==== in all {sum(n.values())} said, {len(wrong)} wrong, {len(slow)} to a model")
