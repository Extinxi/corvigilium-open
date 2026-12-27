"""Commands for the PC itself, and for the buttons of any program. The words that start them are in cards.json."""
import ntpath
import re
import secrets
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

from core import guard

from . import answers, cards
from .run import Result

SETTINGS = {"bluetooth": "bluetooth", "wifi": "network-wifi", "wi-fi": "network-wifi", "network": "network-status", "internet": "network-status",
            "display": "display", "screen": "display", "monitor": "display", "sound": "sound", "audio": "sound", "microphone": "privacy-microphone",
            "camera": "camera", "notification": "notifications", "notifications": "notifications", "apps": "appsfeatures", "app": "appsfeatures",
            "default apps": "defaultapps", "startup": "startupapps", "startup apps": "startupapps", "update": "windowsupdate", "updates": "windowsupdate",
            "windows update": "windowsupdate", "privacy": "privacy", "mouse": "mousetouchpad", "keyboard": "keyboard", "language": "regionlanguage",
            "time": "dateandtime", "date": "dateandtime", "power": "powersleep", "sleep": "powersleep", "battery": "powersleep", "storage": "storagesense",
            "background": "personalization-background", "wallpaper": "personalization-background", "personalization": "personalization",
            "colors": "colors", "colours": "colors", "lock screen": "lockscreen", "taskbar": "taskbar", "themes": "themes", "theme": "themes",
            "printer": "printers", "printers": "printers", "vpn": "network-vpn", "night light": "nightlight", "focus": "quiethours",
            "do not disturb": "quiethours", "clipboard": "clipboard", "gaming": "gaming-gamemode", "game mode": "gaming-gamemode",
            "accessibility": "easeofaccess", "about": "about", "windows": "", "pc": ""}
# These start something instead of showing it. "Open {app}" is the way to start a program.
STARTS = {".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".msi", ".msix", ".appx", ".msc", ".scr",
          ".pif", ".cpl", ".reg", ".lnk", ".url", ".jar", ".py", ".pyw", ".inf", ".application", ".appref-ms", ".library-ms", ".search-ms", ".chm", ".iso", ".img", ".vhd", ".vhdx"}
# Corvus never uses the buttons or types in these: commands, sign-ins and settings that guard the PC.
CLOSED = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "conhost.exe", "openconsole.exe", "bash.exe", "wsl.exe", "mintty.exe",
          "regedit.exe", "mmc.exe", "taskmgr.exe", "gpedit.exe", "services.exe", "consent.exe", "credentialuibroker.exe", "securityhealthui.exe",
          "keepass.exe", "keepassxc.exe", "bitwarden.exe", "1password.exe", "protonpass.exe", "claude.exe", "codex.exe", "corvigilium.exe"}
WEB = {"zen.exe", "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "librewolf.exe"}
# A button with one of these words needs one yes: paying, sending to others, publishing, installing, deleting for good, and signing in.
CAREFUL = re.compile(r"\b(?:buy|purchase|pay|order|checkout|subscribe|upgrade|donate|send|post|publish|share|upload|submit|reply|comment|tweet|delete|erase|empty(?! (?:circle|square|rectangle|shape|cell)\b)|format (?:drive|disk|disc)"
                     r"|uninstall|install|discard|don'?t save|overwrite|confirm|sign ?(?:in|up|on|out)|log ?in|log ?out|log ?off|passwords?|shut ?down|call"
                     r"|kjøp|betal|bestill|abonner|oppgrader|doner|send|publiser|legg ut|del|last opp|svar|slett|tøm|formater (?:disk|stasjon)|avinstaller|installer|forkast|ikke lagre"
                     r"|bekreft|logg (?:inn|ut|på|av)|passord|ring)\w*", re.I)
SMALL = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: n * 10 for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
FOLDERS = ("desktop", "documents", "downloads", "pictures", "music", "videos", "screenshots", "home")
UNITS = {"second": 1, "minute": 60, "hour": 3600}
LONGEST = 24 * 3600


def number(words: str) -> int | None:
    """50, "fifty", "twenty five percent", "half", "max"."""
    words = re.sub(r"\s*(?:%|percent|per cent)$", "", cards.plain(words)).replace("-", " ")
    fixed = {"half": 50, "max": 100, "maximum": 100, "full": 100, "a hundred": 100, "one hundred": 100, "hundred": 100, "minimum": 0}
    if words in fixed:
        return fixed[words]
    if words.isdigit():
        return int(words) if len(words) < 6 else None
    parts = words.split()
    if len(parts) == 1:
        return SMALL.get(parts[0], TENS.get(parts[0]))
    if len(parts) == 2 and parts[0] in TENS and 0 < SMALL.get(parts[1], 0) < 10:
        return TENS[parts[0]] + SMALL[parts[1]]
    return None


def seconds(words: str) -> int | None:
    """"10 minutes", "an hour and a half", "half an hour", "one hour and twenty minutes"."""
    words = cards.plain(words)
    if words == "half an hour":
        return 1800
    total = 0
    half = re.search(r"\s+and a half$", words)
    words = words[:half.start()] if half else words
    parts = re.split(r"\s+and\s+|,\s*|(?<=s)\s+(?=\d)", words)
    for part in parts:
        m = re.fullmatch(r"(.+?)\s*(second|minute|hour)s?", part.strip())
        n = 1 if m and m[1] in ("a", "an") else number(m[1]) if m else None
        if n is None:
            return None
        total += n * UNITS[m[2]]
    if half:
        m = re.search(r"(second|minute|hour)s?$", words)
        total += UNITS[m[1]] // 2 if m else 0
    return total if 0 < total <= LONGEST else None


def how_long(s: int) -> str:
    """Seconds in words, only the two biggest of hours, minutes and seconds. Empty for 0."""
    out = []
    for size, name in ((3600, "hour"), (60, "minute"), (1, "second")):
        n, s = divmod(s, size)
        if n:
            out.append(f"{n} {name}{'s' * (n != 1)}")
    return " and ".join(out[:2])


class PC:
    """Part of Control. `machine` is the way in, given from outside so this can be tested without Windows."""

    _machine = None
    last_answer = ""                  # what Corvus said before, for "copy that"

    def tell_later(self, text: str) -> None:
        """Something that is said on its own, such as a timer that ends. The app puts in the real one."""

    @property
    def machine(self):
        if self._machine is None:
            from . import machine
            self._machine = machine
        return self._machine

    # --- sound ---

    def _volume(self, to):
        self.machine.set_volume(max(0, min(100, to)))
        now, quiet = self.machine.volume()
        return Result(abs(now - max(0, min(100, to))) <= 2, f"The volume is {now}" + (", but the sound is off" if quiet else ""))

    def _pc_volume_up(self):
        return self._volume(self.machine.volume()[0] + 10)

    def _pc_volume_down(self):
        return self._volume(self.machine.volume()[0] - 10)

    def _pc_volume_set(self, level):
        to = number(level)
        return self._volume(to) if to is not None and to <= 100 else Result(False, "Say a number from 0 to 100")

    def _pc_volume(self):
        now, quiet = self.machine.volume()
        return Result(True, f"The volume is {now}" + (", and the sound is off" if quiet else ""))

    def _pc_mute(self):
        self.machine.mute(True)
        return Result(self.machine.volume()[1], "The sound is off" if self.machine.volume()[1] else "I couldn't turn the sound off")

    def _pc_unmute(self):
        self.machine.mute(False)
        now, quiet = self.machine.volume()
        return Result(not quiet, f"The sound is on, at {now}" if not quiet else "I couldn't turn the sound on")

    def _media(self, what, right, say):
        before = self.media.now(None)
        if not before:
            return Result(False, "Nothing is playing")
        self.media.tell(None, what)
        done = self.pc.wait_for(lambda: right(self.media.now(None), before), 4)
        return Result(done, say if done else "The player didn't do it")

    def _pc_video_pause(self):
        return self._media("pause", lambda n, b: n and not n["playing"], "Paused")

    def _pc_video_play(self):
        return self._media("play", lambda n, b: n and n["playing"], "Playing")

    # --- windows ---

    def _which_window(self, name=""):
        """(window, name of it) or (None, a Result that says why). Without a name it is the one in front, apart from ours."""
        if not name or cards.plain(name) in ("this", "this window", "it", "the window", "window"):
            there = self.machine.windows()
            return (there[0], self.pc.title(there[0])) if there else (None, Result(False, "No window is open"))
        found = self.programs.named(name, self.all_cards)
        if len(found) > 1:
            return None, Result(False, "Which one?", sorted({a["name"] for a in found})[:5], waits="app")
        there = self.pc.windows_of(found[0]) if found else []
        if not there:  # by what the window says, for a program that isn't in the Start menu
            there = [w for w in self.machine.windows() if cards.plain(name) in cards.plain(self.pc.title(w))]
        return (there[0], found[0]["name"] if found else self.pc.title(there[0])) if there else (None, Result(False, f"I don't see an open window of {name}"))

    def _arrange(self, app, how, right, say):
        window, name = self._which_window(app)
        if not window:
            return name
        try:
            self.machine.arrange(window, how)
        except ValueError as e:
            return Result(False, str(e))
        done = self.pc.wait_for(lambda: right(window), 2)
        return Result(done, f"{name} {say}" if done else f"{name} didn't do it")

    def _pc_minimize(self, app=""):
        return self._arrange(app, "minimized", lambda w: self.machine.state(w) == "minimized", "is minimized")

    def _pc_maximize(self, app=""):
        return self._arrange(app, "maximized", lambda w: self.machine.state(w) == "maximized", "fills the screen")

    def _pc_restore(self, app=""):
        return self._arrange(app, "normal", lambda w: self.machine.state(w) == "normal", "has its normal size")

    def _pc_left(self, app=""):
        return self._arrange(app, "left", lambda w: self.machine.middle(w) < 0.45, "is on the left")

    def _pc_right(self, app=""):
        return self._arrange(app, "right", lambda w: self.machine.middle(w) > 0.55, "is on the right")

    def _pc_other_screen(self, app=""):
        window, name = self._which_window(app)
        before = self.machine.screen_of(window) if window else None
        return self._arrange(app, "next screen", lambda w: self.machine.screen_of(w) != before, "is on the other screen") if window else name

    def _pc_show_desktop(self):
        there = [w for w in self.machine.windows() if self.machine.state(w) != "minimized"]
        for w in there:
            self.machine.arrange(w, "minimized")
        self.cleared = there
        return Result(True, "Everything is minimized" if there else "Nothing was open", undo=("windows_back", {}) if there else None)

    def _pc_windows_back(self):
        back, self.cleared = getattr(self, "cleared", []), []
        for w in reversed(back):  # the front one last, so it ends in front
            if self.pc.exists(w):
                self.machine.arrange(w, "normal")
        return Result(bool(back), "The windows are back" if back else "I haven't minimized anything")

    def _pc_windows(self):
        names = list(dict.fromkeys(self.pc.title(w) for w in self.machine.windows()))
        return Result(True, "Open now: " + "; ".join(names[:12]) if names else "No windows are open")

    def _pc_close_window(self):
        window, name = self._which_window()
        if not window:
            return name
        if self.machine.program(window) in CLOSED:
            return Result(False, "Something may be running in that window, so please close it yourself")
        self.pc.ask_to_close(window)
        done = self.pc.wait_for(lambda: not self.pc.exists(window), 5)
        return Result(done, f"{name} is closed" if done else f"{name} is still open. It may be asking you about unsaved work")

    # --- the PC ---

    def _pc_lock(self):
        return Result(bool(self.machine.lock()), "The PC is locked")

    def _pc_sleep(self):
        threading.Timer(2, self.machine.sleep).start()
        return Result(True, "Good night")

    def _pc_screen_off(self):
        threading.Timer(2, self.machine.screen_off).start()
        return Result(True, "The screen turns off now. Move the mouse to turn it on")

    def _pc_shut_down(self):
        self.machine.shut_down(False)
        return Result(True, "The PC shuts down now")

    def _pc_restart(self):
        self.machine.shut_down(True)
        return Result(True, "The PC restarts now")

    def _pc_settings(self, page="windows"):
        page = re.sub(r"^(?:the|my) ", "", cards.plain(page))
        if page not in SETTINGS:
            hits = cards.pick(page, {k: [k] for k in SETTINGS})
            pages = {SETTINGS[h] for h in hits}
            if len(pages) != 1:
                return Result(False, f"I don't know a settings page called {page}")
            page = hits[0]
        self.machine.open_address("ms-settings:" + SETTINGS[page])
        return Result(True, f"Here are the {page} settings" if SETTINGS[page] else "Here are the settings")

    def _pc_health(self):
        h = self.machine.health()
        return Result(True, f"{h['free_gb']:.0f} of {h['disk_gb']:.0f} GB is free on the disk. The memory is {h['memory']:.0f} percent full, and the processor works at {h['cpu']:.0f} percent"
                      + (f". {', '.join(h['most'])} use the most memory" if h["most"] else "")
                      + (f". The battery is at {h['battery']} percent" if h["battery"] is not None else ""))

    def _pc_clock(self):
        return Result(True, f"It is {datetime.now():%H:%M}")

    def _pc_day(self):
        now = datetime.now()
        return Result(True, f"It is {now:%A} {now.day} {now:%B %Y}, in week {now.isocalendar().week}")

    def _pc_empty_bin(self):
        self.machine.empty_bin()
        return Result(True, "The Recycle Bin is empty")

    # --- one program's sound, the screen and the look ---

    def _app_sound(self, app, to=None, by=0, quiet=None):
        """None when no program has that name, because "turn down the heat" isn't about the PC."""
        found = self.programs.named(app, self.all_cards)
        if len(found) > 1:
            return Result(False, "Which one?", sorted({a["name"] for a in found})[:5], waits="app")
        if not found:
            return None
        a = found[0]
        files = {self.machine.program(w) for w in self.pc.windows_of(a)} | {ntpath.basename(a["exe"]).lower()}
        now = self.machine.app_sound(files)
        if not now:
            return Result(False, f"{a['name']} isn't making any sound right now")
        if quiet is not None:
            now = self.machine.app_sound(files, quiet=quiet)
            return Result(now[1] == quiet, f"{a['name']} is {'muted' if quiet else 'not muted'}")
        now = self.machine.app_sound(files, level=max(0, min(100, to if to is not None else now[0] + by)))
        return Result(True, f"{a['name']} is at {now[0]} percent")

    def _pc_app_quieter(self, app):
        return self._app_sound(app, by=-20)

    def _pc_app_louder(self, app):
        return self._app_sound(app, by=20)

    def _pc_app_volume(self, app, level):
        to = number(level)
        return self._app_sound(app, to=to) if to is not None and to <= 100 else None

    def _pc_app_mute(self, app):
        return self._app_sound(app, quiet=True)

    def _pc_app_unmute(self, app):
        return self._app_sound(app, quiet=False)

    def _brightness(self, to=None, by=0):
        now = self.machine.brightness()
        if now is None:
            return Result(False, "The screen doesn't let Windows change its brightness. Use the buttons on it")
        want = max(0, min(100, to if to is not None else now + by))
        self.machine.set_brightness(want)
        return Result(True, f"The brightness is {want}")

    def _pc_brightness_up(self):
        return self._brightness(by=20)

    def _pc_brightness_down(self):
        return self._brightness(by=-20)

    def _pc_brightness_set(self, level):
        to = number(level)
        return self._brightness(to) if to is not None and to <= 100 else Result(False, "Say a number from 0 to 100")

    def _pc_dark_mode(self):
        return Result(self.machine.dark(True), "Dark mode is on", undo=("light_mode", {}))

    def _pc_light_mode(self):
        return Result(self.machine.dark(False), "Light mode is on", undo=("dark_mode", {}))

    def _pc_night_light(self):
        self.machine.open_address("ms-settings:nightlight")
        return Result(True, "Here is night light. Windows only lets you turn it on there")

    def _pc_open_bin(self):
        self.machine.open_address("shell:RecycleBinFolder")
        return Result(True, "Here is the Recycle Bin")

    def _pc_last_window(self):
        there = [w for w in self.machine.windows() if self.machine.state(w) != "minimized"]
        if len(there) < 2:
            return Result(False, "There is no other window")
        return Result(bool(self.pc.to_front(there[1])), f"Here is {self.pc.title(there[1])}")

    def _closable(self):
        return [w for w in self.machine.windows() if self.machine.program(w) not in CLOSED]

    def _pc_close_all(self):
        there = self._closable()
        if not there:
            return Result(False, "There is nothing to close")
        names = list(dict.fromkeys(self.pc.title(w)[:40] for w in there))
        return Result(True, "", confirm=("close_all_exact", {"windows": " ".join(map(str, there))},
                                         f"Close {len(there)} window{'s' * (len(there) != 1)}: {'; '.join(names[:6])}{' and more' if len(names) > 6 else ''}?"))

    def _pc_close_all_exact(self, windows):
        """Only the windows that were in the question, and never one with commands or an AI in it."""
        there = [w for w in self._closable() if str(w) in windows.split()]
        for w in there:
            self.pc.ask_to_close(w)
        self.pc.wait_for(lambda: not any(self.pc.exists(w) for w in there), 6)
        left = [self.pc.title(w) for w in there if self.pc.exists(w)]
        return Result(not left, "Everything is closed" if not left else f"Still open: {'; '.join(left[:5])}. They may be asking about unsaved work")

    def _pc_copy_marked(self):
        window = self._usable_window()
        if not isinstance(window, int):
            return window
        self.machine.shortcut(0x11, 0x43)
        return Result(True, "Copied what was marked")

    def _pc_select_all(self):
        window = self._usable_window()
        if not isinstance(window, int):
            return window
        self.machine.shortcut(0x11, 0x41)
        return Result(True, f"Everything in {self.pc.title(window)} is marked")

    def _usable_window(self):
        """The front window, or a Result. Ctrl+C would stop what runs in a window with commands."""
        there = self.machine.windows()
        if not there:
            return Result(False, "No window is open")
        if self.machine.program(there[0]) in CLOSED or not self.pc.to_front(there[0]):
            return Result(False, "I never use the keyboard in that window")
        return there[0]

    # --- small questions. None sends the sentence on to the model ---

    def _pc_math(self, sum):
        n = answers.math(sum)
        return None if n is None else Result(True, n)

    def _pc_convert(self, amount, to):
        n = answers.convert(amount, to)
        return None if n is None else Result(True, n)

    def _pc_time_in(self, place):
        n = answers.time_in(place)
        return None if n is None else Result(True, n)

    def _pc_days_until(self, day):
        n = answers.days_until(day, datetime.now())
        return None if n is None else Result(True, n)

    def _pc_coin(self):
        return Result(True, secrets.choice(("Heads", "Tails")))

    def _pc_dice(self):
        return Result(True, f"{secrets.randbelow(6) + 1}")

    def _pc_random(self, a, b):
        a, b = number(a), number(b)
        return None if a is None or b is None else Result(True, str(min(a, b) + secrets.randbelow(abs(b - a) + 1)))

    def _pc_online(self):
        on = self.machine.online()
        return Result(True, "Yes, Windows says the PC is on the internet" if on else "No, Windows says there is no internet")

    def _pc_uptime(self):
        return Result(True, f"The PC has been on for {how_long(int(self.machine.health()['hours'] * 3600)) or 'less than a minute'}")

    def _pc_repeat(self):
        return Result(bool(self.last_answer), self.last_answer or "I haven't said anything yet")

    # --- timers ---

    def _pc_timer(self, time_):
        long = seconds(time_)
        if not long:
            return Result(False, "Say how long, such as ten minutes. A day is the most")
        timers = self.__dict__.setdefault("timers", [])

        def end():
            timers[:] = [t for t in timers if t[1] is not clock]
            self.tell_later(f"The timer for {how_long(long)} is done")
        clock = threading.Timer(long, end)
        clock.daemon = True
        clock.start()
        timers.append((time.monotonic() + long, clock, long))
        return Result(True, f"The timer is set for {how_long(long)}", undo=("timer_stop", {}))

    def _pc_timer_left(self):
        timers = sorted(self.__dict__.get("timers", []), key=lambda t: t[0])
        return Result(True, "; ".join(f"{how_long(max(1, round(end - time.monotonic())))} left" for end, _, _ in timers) if timers else "No timer is running")

    def _pc_timer_stop(self):
        timers = self.__dict__.get("timers", [])
        for _, clock, _ in timers:
            clock.cancel()
        stopped = len(timers)
        timers.clear()
        return Result(True, "The timer is off" if stopped == 1 else f"{stopped} timers are off" if stopped else "No timer is running")

    # --- folders and files ---

    def _folder(self, name):
        name = re.sub(r"^(?:the|my) | folder$", "", cards.plain(name))
        name = {"download": "downloads", "document": "documents", "picture": "pictures", "photos": "pictures", "images": "pictures", "video": "videos",
                "screenshots": "screenshots", "user": "home"}.get(name, name)
        if name not in FOLDERS:
            return None
        there = self.machine.folders()
        if name == "screenshots":
            return there["pictures"] / "Screenshots"
        return there.get(name)

    def _pc_open_folder(self, folder):
        place = self._folder(folder)
        if not place:
            hits = [p for p in self._files(folder) if p.is_dir()]
            if len(hits) != 1:
                return Result(False, "Which folder?" if hits else f"I can't find a folder called {folder}", [self._short(p) for p in hits[:5]], waits="folder" if hits else None)
            place = hits[0]
        if not place.is_dir():
            return Result(False, f"There is no folder called {folder}")
        self.machine.open_path(place)
        return Result(True, f"Here is {place.name}")

    def _home(self):
        return Path(self.machine.folders()["home"])

    def _short(self, path):
        try:
            return str(path.relative_to(self._home()))
        except ValueError:
            return str(path)

    def _files(self, name, kind="read"):
        """Files and folders with these words in the name, the best first. Never one that the guard has closed."""
        exact = self._home() / name.strip()
        if ("\\" in name or "/" in name) and exact.exists():
            found = [exact]
        else:
            words = [w for w in re.findall(r"[^\W_]+", re.sub(r"^(?:the|my) (?:file |folder )?", "", name)) if w.casefold() not in ("file", "called", "named", "dot")]
            found = self.machine.search(words[:6], self._home()) if words else []
            want = "".join(words).casefold()
            found.sort(key=lambda p: re.sub(r"[\W_]", "", p.stem).casefold() != want and re.sub(r"[\W_]", "", p.name).casefold() != want)
        good = []
        for p in found:
            try:
                real = guard.real(str(p))
                if real.exists() and not guard.never(real, kind) and real.is_relative_to(Path(guard.real(str(self._home())))):
                    good.append(real)
            except (ValueError, OSError):
                continue
        return list(dict.fromkeys(good))

    def _one_file(self, name, kind="read"):
        """(path, None), or (None, a Result that asks or says why)."""
        hits = self._files(name, kind)
        if not hits:
            return None, Result(False, f"I can't find a file called {name}")
        same = [p for p in hits if cards.plain(name) in (cards.plain(p.name), cards.plain(p.stem), cards.plain(self._short(p)))]
        if len(hits) == 1 or len(same) == 1:
            return (same or hits)[0], None
        return None, Result(False, "Which one?", [self._short(p) for p in (same or hits)[:6]], waits="file")

    def _pc_find_file(self, file):
        hits = self._files(file)
        if not hits:
            return Result(False, f"I can't find a file called {file}")
        self.machine.show_in_folder(hits[0])
        more = f". There are {len(hits) - 1} more" if len(hits) > 1 else ""
        return Result(True, f"Here is {self._short(hits[0])}{more}", [self._short(p) for p in hits[1:6]])

    def _pc_open_file(self, file):
        path, why = self._one_file(file)
        if not path:
            return why
        if path.suffix.lower() in STARTS:
            self.machine.show_in_folder(path)
            return Result(False, f"{path.name} would start a program, so I only show it")
        self.machine.open_path(path)
        return Result(True, f"Opened {path.name}")

    def _pc_last_download(self):
        folder = self.machine.folders()["downloads"]
        files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() not in (".tmp", ".crdownload", ".part", ".ini")] if folder.is_dir() else []
        if not files:
            return Result(False, "There are no downloads")
        newest = max(files, key=lambda p: p.stat().st_mtime)
        self.machine.show_in_folder(newest)
        return Result(True, f"Your newest download is {newest.name}")

    def _name(self, text):
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", text).strip(" .")
        return name if name and not re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", name, re.I) else None

    def _pc_new_folder(self, name, place=""):
        name, folder = self._name(name), self._folder(place) if place else self.machine.folders()["desktop"]
        if not name or not folder:
            return Result(False, "I can't use that name" if folder else "Where? Say desktop, documents, downloads, pictures, music or videos", waits=None if folder else "place")
        path = Path(folder) / name
        if path.exists():
            return Result(False, f"{name} is there already")
        path.mkdir()
        return Result(True, f"Made the folder {name} in {Path(folder).name}", undo=("undo_folder", {"path": str(path)}))

    def _pc_undo_folder(self, path):
        try:
            Path(path).rmdir()  # only works while it is empty
        except OSError:
            return Result(False, "There is something in it now, so I leave it")
        return Result(True, f"Took away the folder {Path(path).name}")

    def _pc_move_file(self, file, place):
        path, why = self._one_file(file, "write")
        folder = self._folder(place)
        if not folder:
            return Result(False, "Where to? Say desktop, documents, downloads, pictures, music or videos", waits="place")
        if not path:
            return why
        return Result(True, "", confirm=("move_exact", {"old": str(path), "new": str(Path(folder) / path.name)}, f"Move {self._short(path)} to {Path(folder).name}?"))

    def _pc_rename_file(self, file, name):
        path, why = self._one_file(file, "write")
        if not path:
            return why
        new = self._name(name)
        if not new:
            return Result(False, "I can't use that name")
        if path.is_file() and not new.lower().endswith(path.suffix.lower()):
            new += path.suffix  # the ending decides which program opens it
        return Result(True, "", confirm=("move_exact", {"old": str(path), "new": str(path.with_name(new))}, f"Rename {self._short(path)} to {new}?"))

    def _closed_path(self, *paths):
        for p in paths:
            real = guard.real(str(p))
            why = guard.never(real, "write")
            if why or not real.is_relative_to(Path(guard.real(str(self._home())))):
                return why or "It is outside your own folders"
        return None

    def _pc_move_exact(self, old, new):
        old, new = Path(old), Path(new)
        why = self._closed_path(old, new)
        if why:
            return Result(False, f"I can't do that. {why}")
        if not old.exists() or new.exists():
            return Result(False, "It isn't there any more" if not old.exists() else f"There is a {new.name} there already")
        shutil.move(old, new)
        done = new.exists() and not old.exists()
        return Result(done, (f"Moved it to {new.parent.name}" if old.name == new.name else f"It is called {new.name} now") if done else "Windows didn't do it",
                      undo=("move_back", {"old": str(new), "new": str(old)}))

    _pc_move_back = _pc_move_exact

    def _pc_delete_file(self, file):
        path, why = self._one_file(file, "delete")
        if not path:
            return why
        what = "the folder " if path.is_dir() else ""
        return Result(True, "", confirm=("recycle_exact", {"path": str(path)}, f"Put {what}{self._short(path)} in the Recycle Bin?"))

    def _pc_recycle_exact(self, path):
        from .box import recycle
        path = Path(path)
        why = self._closed_path(path)
        if why:
            return Result(False, f"I can't do that. {why}")
        if path in map(Path, self.machine.folders().values()):
            return Result(False, "Windows needs that folder")
        if not path.exists():
            return Result(False, "It isn't there any more")
        recycle(path)
        return Result(True, f"{path.name} is in the Recycle Bin")

    # --- the screen, typing and the clipboard ---

    def _pc_screenshot(self):
        folder = self.machine.folders()["pictures"] / "Screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"Corvus {datetime.now():%Y-%m-%d %H%M%S}.png"
        path.write_bytes(self.machine.picture())
        return Result(True, f"Saved in Screenshots as {path.name}")

    def _pc_look(self, question=""):
        """The picture is only given to the local model and never saved."""
        return Result(True, "", look=(self.machine.picture(), question or "What is on the screen? Say the most important in two or three sentences."))

    def _target(self):
        """The window the text goes to, in front, or a Result that says why not."""
        there = self.machine.windows()
        if not there:
            return None, Result(False, "There is no window to write in")
        if self.machine.program(there[0]) in CLOSED:
            return None, Result(False, "I never type there, because it could run commands or be a sign-in")
        if not self.pc.to_front(there[0]) or not self.pc.wait_for(self.machine.writable, 1):
            return None, Result(False, "Click where the text should go first. I don't type in password fields")
        return there[0], None

    def _pc_type(self, text):
        window, why = self._target()
        if why:
            return why
        text = " ".join(text.split())  # no line breaks: Enter could send it
        return Result(True, f"Typed it in {self.pc.title(window)}") if self.machine.write(text) else Result(False, "Windows didn't let me type there")

    def _pc_paste(self):
        window, why = self._target()
        if why:
            return why
        self.machine.shortcut(0x11, 0x56)
        return Result(True, f"Pasted it in {self.pc.title(window)}")

    def _in_browser(self, *keys, says, title="", undo=None):
        """A key the browser itself knows, in the page in front, or in the one with this title."""
        there = [w for w in self.machine.windows() if self.machine.program(w) in WEB]
        window = next((w for w in there if title.casefold() in self.pc.title(w).casefold()), None)
        if not window:
            return Result(False, f"I don't see {title} in front in the browser" if title else "No browser window is open")
        if not title and self.machine.windows()[0] != window:
            return Result(False, "The browser isn't in front, so I left it alone")
        if not self.pc.to_front(window):
            return Result(False, "Windows didn't let me bring the browser to the front")
        self.machine.shortcut(*keys)
        return Result(True, says, undo=undo)

    def _pc_close_tab(self, site=""):
        return self._in_browser(0x11, 0x57, says=f"Closed {site}" if site else "Closed the tab", title=site, undo=("reopen_tab", {}))

    def _pc_reopen_tab(self):
        return self._in_browser(0x11, 0x10, 0x54, says="Opened the tab again")

    def _pc_page_back(self):
        return self._in_browser(0x12, 0x25, says="Went back a page")

    def _pc_page_forward(self):
        return self._in_browser(0x12, 0x27, says="Went forward a page")

    def _pc_scroll_down(self):
        return self._in_browser(0x22, says="Scrolled down")

    def _pc_scroll_up(self):
        return self._in_browser(0x21, says="Scrolled up")

    def _pc_page_top(self):
        return self._in_browser(0x24, says="At the top")

    def _pc_page_bottom(self):
        return self._in_browser(0x23, says="At the bottom")

    def _pc_zoom_in(self):
        return self._in_browser(0x11, 0x6B, says="Larger")

    def _pc_zoom_out(self):
        return self._in_browser(0x11, 0x6D, says="Smaller")

    def _pc_zoom_normal(self):
        return self._in_browser(0x11, 0x60, says="Normal size")

    def _pc_find_on_page(self, words):
        r = self._in_browser(0x11, 0x46, says=f"Looking for {words} on the page")
        if r.ok:
            time.sleep(0.2)  # the browser's own search field opens
            self.machine.write(" ".join(words.split()))
        return r

    def _pc_refresh(self):
        return self._in_browser(0x74, says="Loaded the page again")

    def _pc_copy_that(self):
        if not self.last_answer:
            return Result(False, "I haven't said anything yet")
        self.machine.copy(self.last_answer)
        return Result(True, "Copied")

    def _pc_clipboard(self):
        text = self.machine.clipboard()
        if text is None or not text.strip():
            return Result(False, "There is no text I may read on the clipboard")
        if " " not in text.strip() and len(text.strip()) > 7 and not text.startswith("http"):
            return Result(False, "That could be a password or a code, so I don't read it")
        return Result(True, text.strip()[:600] + (" …" if len(text.strip()) > 600 else ""))

    # --- the buttons of any program ---

    def _any_window(self, app):
        """(window, its name) for a program whose buttons Corvus may use."""
        window, name = self._which_window(app)
        if not window:
            return None, name
        program = self.machine.program(window)
        if not program or program in CLOSED:
            return None, Result(False, f"I never use the buttons in {name}")
        if program in WEB:
            return None, Result(False, "I don't press things on web pages by myself. Say “take over and press” and what to press, then I use your mouse for it", by_mouse=True)
        return window, name

    def _pc_press(self, button, app=""):
        window, name = self._any_window(app)
        if not window:
            return name
        things = self.inside(window).controls()
        hits = cards.pick(button, {i: [t.name] for i, (kind, t) in enumerate(things) if kind != "field" and t.name})
        names = {things[i][1].name for i in hits}
        if len(names) != 1:
            return Result(False, "Which one?" if names else f"I don't see {button} in {name}", sorted(names)[:6], waits="button" if names else None, by_mouse=not names and not app)
        exact = names.pop()
        if CAREFUL.search(exact):
            return Result(True, "", confirm=("press_exact", {"window": str(window), "app": name, "button": exact}, f"Press {exact} in {name}?"))
        return self._pc_press_exact(str(window), name, exact)

    def _pc_press_exact(self, window, app, button):
        if not self.pc.exists(int(window)):
            return Result(False, f"{app} isn't open any more")
        it = next((t for kind, t in self.inside(int(window)).controls() if t.name == button and kind != "field"), None)
        return Result(True, f"Pressed {button} in {app}") if it and it.press() else Result(False, f"I couldn't press {button} in {app}")

    def _pc_use(self, app, task):
        window, name = self._any_window(app)
        if not window:
            return name
        return Result(True, "", confirm=("use_exact", {"window": str(window), "app": name, "task": task},
                                         f"Use the buttons in {name} to {task}? I stop before anything that sends, buys, deletes or signs in"))

    def _pc_use_exact(self, window, app, task):
        """The steps are made by the model in core/route.py, one at a time, each through `step`."""
        if not self.pc.exists(int(window)):
            return Result(False, f"{app} isn't open any more")
        self.pc.to_front(int(window))
        return Result(True, "", use=(int(window), app, task))

    def things_in(self, window):
        """What can be pressed or written in now, with a number for each. At most 90, so a small model can read it."""
        return [(k, t) for k, t in self.inside(window).controls() if t.name or k == "field"][:90]

    def step(self, window, app, things, do, at, text):
        """One step in a program. Returns (what happened, None) or (None, the Result that ends it)."""
        if not 0 <= at < len(things):
            return "There is no such thing here", None
        if self.machine.program(window) in CLOSED | WEB:
            return None, Result(False, f"I never use the buttons in {app}")
        kind, it = things[at]
        if do == "write":
            return (f"Wrote it in {it.name or 'the field'}" if kind == "field" and it.write(" ".join(text.split())) else "That can't be written in"), None
        if CAREFUL.search(it.name):
            return None, Result(True, "", confirm=("press_exact", {"window": str(window), "app": app, "button": it.name}, f"I stopped before {it.name}. Press it in {app}?"))
        return (f"Pressed {it.name}" if it.press() else f"{it.name} can't be pressed"), None
