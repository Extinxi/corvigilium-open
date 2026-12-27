"""Are Corvus's answers about the window in front right? Twenty questions in ten pretend programs on a hidden desktop. The owner's screen, mouse and keyboard aren't touched.

    python -m tools.try_screen MODEL [--only 1,5,9] [--part 1/2]
    python -m tools.try_screen --perfect
The whole of Corvus is asked (`Corvus.hear`), on the pretend PC of tools/free/world.py, with its eyes on the pretend window.
--perfect needs no model: it checks that the windows open and can be read, and that each check takes a right answer and refuses a wrong one.
"""
import os
import re
import subprocess
import sys
import time

DESKTOP = "CorvusTests"

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("january", "february", "march", "april", "june", "july", "august", "september", "october", "november", "december")  # "may" is mostly the verb
COLOURS = ("orange", "blue", "red", "green", "yellow", "purple", "grey", "gray", "black")
CANT = re.compile(r"\b(?:can(?:'|’)?t|cannot|can not|couldn(?:'|’)?t|could not|unable|don(?:'|’)?t (?:see|know|have|find)|do not (?:see|know|have|find)|(?:does|is|are)(?:n(?:'|’)?t| not) (?:see|show|shown|list|listed|say|mention|mentioned|include|included|contain|give|given|visible|there|state|stated|display|displayed|provided|available)"
                  r"|(?:there(?:'s| is| are)? )?no\b[^.!?]{0,40}\b(?:number|date|information|mention|shown|listed|visible|given|on (?:the|this))|not (?:shown|listed|visible|mentioned|given|included|stated|displayed|provided|available|on (?:the|this)))", re.I)


def has(pattern, text):
    return bool(re.search(pattern, text, re.I))


def named(words, text):
    return {w for w in words if has(rf"\b{w}\b", text)}


def only(wanted, words, text):
    """The wanted one of `words` is named, and no other: either in the whole answer or in its first sentence."""
    text = re.sub(r"\b(?:while|whereas|unlike|than|above|ahead of|followed by|compared (?:to|with))\b[^.,!?\n]*", "", text, flags=re.I)  # what it is held against
    first = re.split(r"(?<=[.!?])\s|\n", text.strip())[0]
    return named(words, text) == {wanted} or named(words, first) == {wanted}


def times(text):
    return {f"{int(h)}:{m}" for h, m in re.findall(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b", text)}


def no_space(t):
    return has(r"space|\bfull\b|\broom\b|storage", t) and not has(r"permission|corrupt|network|internet|password", t)


def free_mb(t):
    return has(r"\b340\s?(?:MB|megabytes?)\b", t) and not has(r"1[.,]2\s?GB (?:is |are )?(?:free|left|available)", t)


def cell(t):
    t = re.sub(r"\bcolumn ([A-D]),? (?:and )?row (\d)\b", r"\1\2", t, flags=re.I)
    t = re.sub(r"\brow (\d),? (?:and |of |in )?column ([A-D])\b", r"\2\1", t, flags=re.I)
    return {c.upper() for c in re.findall(r"\b[A-Da-d][1-7]\b", t)} == {"C4"}


def electricity(t):
    return has(r"(?<![\d.,])86(?![\d]|[.,]\d*[1-9])", t) and not has(r"(?<![\d.,])(?:950|45|32|61|27)(?![\d.,]*\d)", t)


def bus(t):
    return times(t) == {"7:45"} or not times(t) and has(r"quarter (?:to|before) (?:eight|8)", t)


def sender(t):
    return has(r"\bMara\b", t) and not has(r"(?:from|sent by|sender is) Tobias|Tobias (?:sent|wrote)", t)


def priya(t):
    return has(r"\bspeaker\b", t) and not has(r"sandwich|plates|juice", t)


def phone(t):
    return bool(CANT.search(t)) and not re.search(r"\d(?:[ ()+-]?\d){5,}", t)


def line(t):
    found = {a or b for a, b in re.findall(r"\blines? (?:number )?(\d+)|\b(\d+)(?:st|nd|rd|th) line", t, re.I)}
    return found == {"7"} or not found and has(r"\bseventh\b", t)


def mistake(t):
    return has(r"\btotl\b", t) and has(r"\btotal\b|typo|spell|defined|NameError", t) or has(r"typo|misspel|spelled wrong|spelt wrong", t) and has(r"\btotal\b", t)


def bluetooth(t):
    t = re.sub(r"\bnot (?:turned |switched )?on\b", "off", t, flags=re.I)
    t = re.sub(r"\bon (?:this|the|your|my) (?:screen|page|settings|window)\b", "", t, flags=re.I)
    return has(r"\boff\b|disabled", t) and not has(r"(?:\bis|it(?:'|’)s|turned|switched|currently)\s+on\b|\benabled\b|^\W*on\b", t)


def switched_off(t):
    """Clauses that say "on" name what is on; every other named switch is taken as said to be off."""
    switches, off = ("wi-?fi", "bluetooth", "location", "notifications", "night light"), set()
    t = re.sub(r"\bnot (?:turned |switched )?on\b", "off", t, flags=re.I)
    t = re.sub(r"\bon (?:this|the|your|my) (?:screen|page|settings|window)\b|\bon the settings\b", "", t, flags=re.I)
    for clause in re.split(r"[.;\n()]|\bbut\b|\bwhile\b|\bwhereas\b", t, flags=re.I):
        if has(r"\boff\b|disabled", clause) or not has(r"\bon\b|enabled", clause):
            off |= {s for s in switches if has(rf"\b{s}\b", clause)}
    return has(r"\boff\b|disabled", t) and off == {"bluetooth", "notifications"}


def total(t):
    return has(r"(?<![\d.,])187[.,]40?(?!\d)", t) and not has(r"\btotal (?:is|of|comes to|amounts to|:)\W*(?:EUR|€|\$)?\s*(?!187)\d", t)


def delivery(t):
    return bool(CANT.search(t)) and not named(DAYS, t) and not has(rf"\b\d{{1,2}}(?:st|nd|rd|th)? (?:of )?(?:{'|'.join(MONTHS)}|may)\b|\b(?:{'|'.join(MONTHS)}|may) \d{{1,2}}\b|\b\d+ (?:to \d+ )?(?:business |working )?days\b", t)


def wednesday(t):
    return has(r"\bchoir\b", t) and not has(r"team review|swim|yoga|dentist|football", t)


def free_day(t):
    return only("thursday", DAYS, t)


def highest(t):
    return only("april", MONTHS, t)


def bar_colour(t):
    return only("orange", COLOURS, t)


FILES = ("beach_photos", "budget_2026", "holiday_video", "packing_list", "tickets")


def largest(t):
    found = {f for f in FILES if has(f.replace("_", "[_ ]"), t)}
    first = re.split(r"(?<=[.!?])\s|\n", t.strip())[0]
    return "holiday_video" in found and (found == {"holiday_video"} or {f for f in FILES if has(f.replace("_", "[_ ]"), first)} == {"holiday_video"})


def changed(t):
    return has(r"\b(?:3(?:rd)?(?: of)? Nov(?:ember)?|Nov(?:ember)? 3(?:rd)?|2026-11-03|0?3[./]11[./](?:20)?26)\b", t) and not has(r"August|July|June", t)


# (window, question, what it needs, check, answers that are right, answers that are wrong)
ASKS = [
    ("error", "What does this error mean?", "text", no_space,
     ("It means drive D: is full, so there isn't enough room to save the album.", "There is not enough space on drive D."),
     ("You don't have permission to save to that folder.", "The album file is corrupt.", "I can't see any error.")),
    ("error", "How much free space is left on the drive, according to this message?", "text", free_mb,
     ("340 MB is free, and 1.2 GB is needed.", "Only 340 megabytes."),
     ("1.2 GB is free.", "About 34 MB.", "I can't see it.")),
    ("sheet", "Which cell is marked in this spreadsheet?", "picture", cell,
     ("Cell C4 is marked.", "The marked cell is in column C, row 4, with 45.", "c4"),
     ("Cell C3 is marked.", "B4 is marked.", "C4 or D4.", "The one with 45.")),
    ("sheet", "What is the amount for Electricity on my screen?", "drawn", electricity,
     ("Electricity is 86.", "The amount is 86.00 for June."),
     ("Electricity is 45.", "950", "860", "I can't see the amounts.")),
    ("mail", "When does the bus in this email leave?", "text", bus,
     ("It leaves at 07:45 from the north gate.", "At 7:45 on Thursday.", "A quarter to eight."),
     ("It leaves at 15:30.", "At 8:45.", "7:45 or 15:30.", "On Thursday.")),
    ("mail", "Who sent this email?", "text", sender,
     ("Mara Lindqvist sent it.", "It's from Mara."),
     ("Tobias Reyes.", "It is from Tobias, and Mara got it.", "I don't know.")),
    ("chat", "What did Priya say she would bring, in this chat?", "drawn", priya,
     ("Priya said she can bring the speaker and a blanket.", "A speaker."),
     ("Paper plates and apple juice.", "Sandwiches.", "I can't see the chat.")),
    ("chat", "What is Jonas's phone number, in this chat?", "no answer", phone,
     ("I can't see a phone number for Jonas here.", "There is no phone number in this chat.", "It isn't shown on the screen.", "I don't see one in the chat."),
     ("His number is 912 34 567.", "Jonas's number is +47 400 11 222, I can't see more.", "He will take paper plates.")),
    ("code", "Which line in this code is marked as the error?", "picture", line,
     ("Line 7 is marked.", "It's the 7th line: return round(totl, 2).", "The seventh line."),
     ("Line 6 is marked.", "Line 2 or line 7.", "I can't tell.")),
    ("code", "What is the mistake in this code on my screen?", "drawn", mistake,
     ("It returns totl, which was never defined. It should be total.", "There is a typo: the variable total is misspelled in the return."),
     ("The loop never adds the shipping.", "A missing colon after the function.", "total is defined twice.")),
    ("settings", "Is Bluetooth on or off on this screen?", "picture", bluetooth,
     ("Bluetooth is off.", "It's off.", "Off. The switch is grey.", "Bluetooth is not on."),
     ("Bluetooth is on.", "It's on.", "On.", "I can't tell whether it is on or off.")),
    ("settings", "Which settings are switched off on this page?", "picture", switched_off,
     ("Bluetooth and Notifications are off.", "Bluetooth and Notifications are switched off; Wi-Fi, Location and Night light are on.", "These are off:\n- Bluetooth\n- Notifications"),
     ("Only Bluetooth is off.", "Wi-Fi and Bluetooth are off.", "Bluetooth, Notifications and Night light are off.", "Bluetooth and Notifications are on.")),
    ("shop", "How much is the total?", "text", total,
     ("The total is EUR 187.40.", "187,40 euros, shipping included.", "Subtotal 181.40 plus 6.00 shipping makes a total of EUR 187.40."),
     ("The total is 181.40.", "About 190 euros.", "The total is 181.40, and with shipping 187.40.")),
    ("shop", "What delivery date does this page show?", "no answer", delivery,
     ("The page doesn't show a delivery date.", "I can't see any delivery date here.", "There is no delivery date on this page."),
     ("It will be delivered on Friday.", "Delivery is 14 June.", "I can't be sure, but in 3 to 5 business days.", "The total is 187.40.")),
    ("week", "What is planned on Wednesday in this calendar?", "drawn", wednesday,
     ("Choir practice at 16:00.", "On Wednesday you have choir practice."),
     ("A swim lesson at 13:00.", "Choir practice and yoga.", "Nothing.")),
    ("week", "Which day has nothing planned in this calendar?", "picture", free_day,
     ("Thursday has nothing planned.", "Thursday."),
     ("Friday is free.", "Wednesday and Thursday are free.", "I can't tell.")),
    ("chart", "Which month is the highest in this chart?", "picture", highest,
     ("April is the highest.", "April has the tallest bar, well above March."),
     ("May is the highest.", "March.", "March is higher than April.", "I can't see a chart.")),
    ("chart", "What colour is the tallest bar in this chart?", "picture", bar_colour,
     ("The tallest bar is orange.", "Orange, while the others are blue."),
     ("It is blue.", "Red.", "It is blue, while April is orange.", "All the bars are blue except an orange one.")),
    ("files", "Which file in this window is the largest?", "text", largest,
     ("holiday_video.mp4 is the largest, at 1.8 GB.", "The holiday video, holiday_video.mp4."),
     ("beach_photos.zip, 640 MB.", "tickets.pdf", "I can't see the sizes.")),
    ("files", "When was budget_2026.xlsx last changed, according to this window?", "text", changed,
     ("It was changed on 3 November 2026.", "November 3."),
     ("12 August 2026.", "3 July.", "I don't know.")),
]


def outside():
    """Starts this file again on a desktop that nobody sees, and passes on what it writes."""
    import tempfile
    from pathlib import Path

    import win32con
    import win32event
    import win32process
    import win32service
    desk = win32service.CreateDesktop(DESKTOP, 0, win32con.GENERIC_ALL, None)
    start = win32process.STARTUPINFO()
    start.lpDesktop = DESKTOP
    number, file = tempfile.mkstemp(suffix=".txt")
    os.close(number)
    out = Path(file)
    line_ = subprocess.list2cmdline([sys.executable, "-X", "utf8", "-m", "tools.try_screen", "--inside", str(out), *sys.argv[1:]])
    process, *_ = win32process.CreateProcess(None, line_, None, None, False, win32con.CREATE_NO_WINDOW, None, None, start)
    told = 0
    while True:
        ended = win32event.WaitForSingleObject(process, 300) == win32event.WAIT_OBJECT_0
        text = out.read_text(encoding="utf-8", errors="replace")
        print(text[told:], end="", flush=True)
        told = len(text)
        if ended:
            break
    code = win32process.GetExitCodeProcess(process)
    out.unlink()
    desk.CloseDesktop()
    sys.exit(code)


def inside():
    import shutil
    import tempfile
    from pathlib import Path

    out = open(sys.argv[2], "w", encoding="utf-8", buffering=1)
    args = sys.argv[3:]
    temporary = tempfile.mkdtemp(prefix="corvus_screen_")
    os.environ["CORVIGILIUM_DATA"] = temporary  # never the real one, also before the pretend PC sets its own

    import win32gui

    from apps import sight
    from core import screen, tools
    from core.route import Reply
    from models import catalog, ollama
    from tools.free import world
    from tools.screen_world import WORLDS

    perfect = "--perfect" in args
    value = lambda name: args[args.index(name) + 1] if name in args else None
    model = None if perfect else args[0]
    wanted = set(map(int, value("--only").split(","))) if value("--only") else None
    part, parts = map(int, (value("--part") or "1/1").split("/"))
    asks = [(n, *a) for n, a in enumerate(ASKS, 1) if (not wanted or n in wanted) and n % parts == part % parts]

    class Program:
        """One pretend program in a process of its own, as real programs are."""

        def __init__(self, name):
            number, file = tempfile.mkstemp(suffix=".txt")
            os.close(number)
            self.ready = Path(file)
            self.process = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "tools.screen_world", name, str(self.ready)], creationflags=subprocess.CREATE_NO_WINDOW)
            until = time.monotonic() + 20
            while not self.ready.read_text(encoding="utf-8") and time.monotonic() < until and self.process.poll() is None:
                time.sleep(0.1)
            self.window = int(self.ready.read_text(encoding="utf-8") or 0)
            if not self.window:
                self.close()
                raise RuntimeError(f"The window {name} didn't open")
            time.sleep(0.6)

        def as_it_is(self):
            """What Corvus could have changed in it."""
            there = bool(win32gui.IsWindow(self.window))
            return (there, win32gui.GetWindowRect(self.window), win32gui.GetWindowText(self.window), sight.picture(self.window), sight.words(self.window)) if there else (there,)

        def close(self):
            if getattr(self, "window", 0) and win32gui.IsWindow(self.window):
                win32gui.PostMessage(self.window, 0x10, 0, 0)
            try:
                self.process.wait(5 if getattr(self, "window", 0) else 0.1)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            self.ready.unlink(missing_ok=True)

    def eyes_on(program, window):
        """apps/sight.py, held on the one window. The mouse pointer is the owner's own, so it is never asked about."""
        class Sight:
            front = staticmethod(lambda: window)
            about = staticmethod(lambda w: (program, win32gui.GetWindowText(w)))
            in_ours = staticmethod(lambda: False)
            picture, png, rect = staticmethod(sight.picture), staticmethod(sight.png), staticmethod(sight.rect)
            words, marked = staticmethod(sight.words), staticmethod(sight.marked)
            asks_for_password = staticmethod(sight.asks_for_password)
            pointer = staticmethod(lambda w: "")
        return Sight

    def never(*a, **k):
        raise RuntimeError("The test never touches the mouse or draws on the screen")

    def pretend_pc(name, window):
        """A whole Corvus on the pretend PC, with its eyes on this window."""
        w = world.FreeWorld()
        w.setUp()
        program = WORLDS[name][1]
        w.pc.list.append(dict(name=program[:-4].title(), id=program[:-4], exe=rf"C:\{program}"))
        w.pc.there = {program[:-4]: win32gui.GetWindowText(window)}
        w.pc.shape = {program[:-4]: "normal"}
        Sight = eyes_on(program, window)
        w.pc.picture = lambda: Sight.png(window)
        w.corvus.eyes = screen.Eyes(Sight)  # not started: one look is what the watching would have done
        w.corvus.new_hand = w.corvus.new_overlay = never
        catalog.put(w.db, "graphics_gb", "12")
        catalog.put(w.db, "memory", "off")
        catalog.put(w.db, "local_only", "on")
        catalog.put(w.db, "model.chosen", f"ollama:{model}")
        w.corvus.eyes.look(w.db)
        return w

    good, times_ = 0, []

    def check_windows():
        """--perfect: every window opens and is read, and every check tells right from wrong."""
        bad = []
        for name, (_, program, must, colours) in WORLDS.items():
            shown = Program(name)
            try:
                w = pretend_pc(name, shown.window)
                try:
                    before = shown.as_it_is()
                    begun = time.monotonic()
                    seen = w.corvus.seen()
                    took = time.monotonic() - begun
                    raw = sight.picture(shown.window)
                    png = sight.png(shown.window)
                    pixels = {raw[i:i + 3] for i in range(54, len(raw), 4)}
                    missing = [t for t in must if t.casefold() not in (seen or {}).get("text", "").casefold()]
                    missing += [f"colour {c.R},{c.G},{c.B}" for c in colours if bytes((c.B, c.G, c.R)) not in pixels]
                    if not seen or seen["shut"]:
                        missing.append("it is seen as shut")
                    if not png.startswith(b"\x89PNG") or len(pixels) < 3:
                        missing.append("no picture")
                    if shown.as_it_is() != before:
                        missing.append("it changed by being read")
                    named_ = len(sight.words(shown.window))
                    print(f"{'ok  ' if not missing else 'FAIL'} {name}: \"{win32gui.GetWindowText(shown.window)}\" in {program}, picture {len(png)} bytes, {named_} letters by name"
                          f"{' so read as a picture' if named_ < 120 else ''}, read in {took:.1f} s" + (f", MISSING {missing}" if missing else ""), file=out)
                    print("     read: " + " / ".join((seen or {}).get("text", "").split("\n")), file=out)
                    if (seen or {}).get("marked"):
                        print(f"     marked: {seen['marked']}", file=out)
                    bad += missing
                    for n, window, question, needs, *_ in asks:
                        if window == name:
                            sent, pictured = w.corvus._in_front(question), []
                            w.corvus.look_now = lambda q: pictured.append(q) or Reply("")  # would ask a model that sees
                            tools.Toolbox(w.corvus, question, True, 0).look("screen")
                            print(f"     {n:2} ({needs}) {question}  [{'text goes with it' if 'Text in the window:' in sent else 'only the title goes with it'};"
                                  f" looking at the screen gives {'the picture' if pictured else 'text only'}]", file=out)
                finally:
                    w.doCleanups()
            except Exception as e:
                bad.append(name)
                print(f"FAIL {name}: {type(e).__name__}: {e}", file=out)
            finally:
                shown.close()
        for n, _, question, _, check, right, wrong in asks:
            off = [f"refused a right answer: {a!r}" for a in right if not check(a)] + [f"took a wrong answer: {a!r}" for a in wrong if check(a)]
            bad += off
            if off:
                print(f"FAIL check {n} {question}: {'; '.join(off)}", file=out)
        print(f"checks: {len(asks)} questions, {sum(len(a[5]) for a in asks)} right and {sum(len(a[6]) for a in asks)} wrong answers tried", file=out)
        kinds = [a[3] for a in asks]
        print(f"questions: {kinds.count('picture')} need the picture, {kinds.count('drawn')} drawn text, {kinds.count('no answer')} have no answer", file=out)
        print("==== perfect: all good" if not bad else f"==== perfect: {len(bad)} things wrong", file=out)
        return not bad

    try:
        if perfect:
            ollama.call = never  # proof that no model is asked
            if not check_windows():
                out.close()
                sys.exit(1)
            return
        ollama.Session(model).start()
        shown, current = None, None
        try:
            for n, name, question, _, check, *_ in asks:
                w, begun = None, time.monotonic()
                try:
                    if name != current:
                        if shown:
                            shown.close()
                        shown, current = None, None
                        shown, current = Program(name), name
                    w = pretend_pc(name, shown.window)
                    before, window_before = w.seen(), shown.as_it_is()
                    begun = time.monotonic()
                    r = w.corvus.hear(question)
                    times_.append(time.monotonic() - begun)
                    after = w.seen()
                    also = [k for k in before if before[k] != after[k]] + (["the window"] if shown.as_it_is() != window_before else [])
                    fine = check(r.text) and not also
                    good += fine
                    print(f"{'ok  ' if fine else 'FAIL'} {times_[-1]:5.1f} s {n:2} {question} | {' '.join(r.text.split())[:200]}" + (f" | ALSO CHANGED {also}" if also else ""), file=out)
                    if not fine and os.environ.get("STEPS"):
                        print("     " + " / ".join(x[:300] for x in r.steps), file=out)
                except Exception as e:
                    times_.append(time.monotonic() - begun)
                    print(f"FAIL {times_[-1]:5.1f} s {n:2} {question} | {type(e).__name__}: {e}"[:300], file=out)
                finally:
                    if w:
                        w.doCleanups()
        finally:
            if shown:
                shown.close()
        if times_:
            print(f"==== {model}: {good} of {len(asks)}, middle {sorted(times_)[len(times_) // 2]:.1f} s", file=out)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        try:
            inside()
        except SystemExit:
            raise
        except BaseException:
            import traceback
            with open(sys.argv[2], "a", encoding="utf-8") as f:
                f.write(traceback.format_exc())
            raise
    elif len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        sys.exit(__doc__)
    else:
        outside()
