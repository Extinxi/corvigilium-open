import unittest

from apps import cards, matching, run


class FakePC:
    def __init__(self):
        self.list = [dict(name=n, id=i, exe=e) for n, i, e in (
            ("Zen", "zen-id", r"C:\zen.exe"), ("Visual Studio 2026", "vs", r"C:\vs.exe"),
            ("Visual Studio Code", "code", r"C:\code.exe"), ("Kalkulator", "calc", ""),
            ("Windows PowerShell", "ps", r"C:\ps.exe"), ("Windows PowerShell (x86)", "ps86", r"C:\86\ps.exe"),
            ("Zen Private Browsing", "zen-private", r"C:\zen.exe"), ("Nimbus Sync", "vpn", r"C:\vpn.exe"))]
        self.open, self.stubborn, self.fails, self.started = set(), set(), set(), []

    def installed(self):
        return list(self.list)

    def start(self, app):
        self.started.append(app["id"])
        if app["id"] not in self.fails:
            self.open.add(app["id"])

    def windows_of(self, app):
        return [app["id"]] if app["id"] in self.open else []

    def to_front(self, window):
        return True

    def ask_to_close(self, window):
        if window not in self.stubborn:
            self.open.discard(window)

    def exists(self, window):
        return window in self.open

    def wait_for(self, test, seconds):
        return bool(test())


class CardTest(unittest.TestCase):
    def setUp(self):
        self.cards = cards.load()

    def find(self, text, tested_only=False):
        m = cards.find(text, self.cards, tested_only=tested_only)
        return (m.app, m.command, m.slots) if m else None

    def test_sentences(self):
        self.assertEqual(self.find("Open Zen."), ("any", "open", {"app": "Zen"}))
        self.assertEqual(self.find("open zen and search for Blåbær & del *.*"),
                         ("zen", "search", {"text": "Blåbær & del *.*"}))
        self.assertEqual(self.find("Stop the music!")[:2], ("liner", "pause"))
        self.assertIsNone(self.find("stop"))
        self.assertIsNone(self.find("open"))
        self.assertIsNone(self.find("I might open a shop one day"))

    def test_draft_cards_wait(self):
        for card in self.cards["apps"]:
            card["state"] = "draft"
        self.assertIsNone(self.find("open Zen", tested_only=True))


class MatchingTest(unittest.TestCase):
    def test_windows(self):
        def app(name, exe=""):
            return {"name": name, "id": "x", "exe": exe}
        office, ps = r"C:\Program Files\LibreOffice\program" + "\\", r"C:\Windows\v1.0\powershell.exe"
        vpn = "C:\\Program Files\\Nimbus\\Sync\\"
        terminal = r"C:\Program Files\WindowsApps\T\WindowsTerminal.exe"
        yes = [(app("LibreOffice Calc", office + "scalc.exe"), "Untitled 1 — LibreOffice Calc", office + "soffice.bin"),
               (app("Nimbus Sync", vpn + "NimbusSync.Launcher.exe"), "Nimbus Sync", vpn + "v5.1\\NimbusSync.Client.exe"),
               (app("Windows PowerShell", ps), "Claude Code", ps.upper()),
               (app("Windows PowerShell", ps), "Windows PowerShell", terminal),
               (app("Clock"), "Clock", r"C:\Windows\System32\ApplicationFrameHost.exe")]
        no = [(app("LibreOffice Calc", office + "scalc.exe"), "Untitled 1 — LibreOffice Writer", office + "soffice.bin"),
              (app("Windows PowerShell", ps), "Claude Code", terminal),
              (app("Developer Command Prompt", r"C:\Windows\cmd.exe"), "Other", r"C:\Windows\cmd.exe"),
              (app("Clock"), "Clock repair - Zen", r"C:\zen.exe"), (app("Zen", r"C:\Zen\zen.exe"), "Zen", "")]
        for case, want in [(c, True) for c in yes] + [(c, False) for c in no]:
            self.assertEqual(matching.belongs(*case), want, case)

    def test_a_terminal_is_never_closed(self):
        pc = FakePC()
        pc.open.add("ps")
        r = run.Programs(pc).run("close", "powershell", cards.load())
        self.assertEqual((r.ok, pc.open), (False, {"ps"}))


class ProgramTest(unittest.TestCase):
    def setUp(self):
        self.pc, self.cards = FakePC(), cards.load()
        self.programs = run.Programs(self.pc)

    def do(self, command, name):
        return self.programs.run(command, name, self.cards)

    def test_open_show_close(self):
        self.assertEqual(self.do("open", "zen").say, "Zen is open")
        self.assertEqual(self.do("open", "the browser").say, "Zen was already open")
        self.assertTrue(self.do("show", "Zen").ok)
        self.assertTrue(self.do("close", "zen").ok)
        self.assertEqual(self.pc.started, ["zen-id"])

    def test_names(self):
        self.assertEqual(self.do("open", "powershell").say, "Windows PowerShell is open")
        self.assertEqual(self.do("open", "nimbus sinc").say, "Nimbus Sync is open")
        self.assertEqual(self.do("open", "visual studio").choices, ["Visual Studio 2026", "Visual Studio Code"])
        self.assertFalse(self.do("open", "format c:").ok)
        self.assertEqual(self.pc.started, ["ps", "vpn"])

    def test_just_installed(self):
        self.do("open", "zen")
        self.pc.list.append(dict(name="Blender", id="b", exe=""))
        self.programs.asked = -1e9
        self.assertTrue(self.do("open", "blender").ok)

    def test_never_says_done_when_it_isnt(self):
        self.pc.fails.add("zen-id")
        self.assertFalse(self.do("open", "zen").ok)
        self.pc.open.add("code")
        self.pc.stubborn.add("code")
        self.assertIn("still open", self.do("close", "visual studio code").say)


if __name__ == "__main__":
    unittest.main()
