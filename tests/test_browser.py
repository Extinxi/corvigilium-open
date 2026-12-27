"""Work on web pages: only the page's own tools, passwords are never written, and buying or sending waits for a yes."""
import unittest
from unittest import mock

from core import browser, tools
from tests.test_route import RouteWorld

SHOP = '''Snapshot
uid=e1 a "Learn more" href="https://example.com/more"
uid=e2 button "Buy now"
uid=e3 input type="password" name="password"
uid=e4 input name="q" placeholder="Search"
uid=e5 input name="city"
uid=e6 button "Show more"'''


class Pretend:
    def __init__(self):
        self.did, self.at = [], "https://example.com/a_(b)"

    def __call__(self, tool, given):
        self.did.append((tool, given))
        if tool == "list_pages":
            return f"1 pages (selected: 0)\n>[0] Shop (sale) ({self.at})"
        return SHOP if tool == "take_snapshot" else "ok"


class BrowserTest(RouteWorld):
    def work(self, **k):
        self.site = Pretend()
        patch = mock.patch.object(browser.web, "_open_to", lambda a: None)
        patch.start()
        self.addCleanup(patch.stop)
        w = browser.Work("look at it", self.db, browser.Page(self.site), **k)
        self.assertIn("never an order", w.use("open", {"address": "example.com"}))
        return w

    def acted(self):
        return [t for t, _ in self.site.did if t not in ("take_snapshot", "navigate_page", "list_pages")]

    def test_clicks_and_searches(self):
        w = self.work()
        w.use("click", {"uid": "e6"})
        w.use("fill", {"uid": "e4", "text": "lamps", "enter": True})
        self.assertEqual(self.acted(), ["click_by_uid", "fill_by_uid", "press_key"])
        self.assertEqual(w.sites, ["example.com"])

    def test_buying_and_sending_wait(self):
        w = self.work()
        self.assertIn("answer first", w.use("click", {"uid": "e2"}))
        self.assertEqual((w.ask, self.acted()), ("Buy now", []))
        w = self.work()
        w.use("fill", {"uid": "e5", "text": "Bergen", "enter": True})
        self.assertEqual((w.ask, self.acted()), ("send the form", []))
        w = self.work(allowed="Buy now")
        w.use("click", {"uid": "e2"})
        self.assertEqual(self.acted(), ["click_by_uid"])

    def test_never_passwords_or_strange_addresses(self):
        w = self.work()
        self.assertIn("Refused", w.use("fill", {"uid": "e3", "text": "hello"}))
        for address in ("http://example.com", "https://192.168.1.1", "https://localhost/x", "file:///c:/x"):
            got = w.use("open", {"address": address})
            self.assertTrue("Refused" in got or "duckduckgo" in str(self.site.did[-3:]), address)
        self.assertEqual(self.acted(), [])

    def test_a_site_cant_send_it_into_the_home_network(self):
        for at in ("https://192.168.1.1/admin", "http://localhost:11434/api/tags", "https://router.local/", "file:///C:/Users", "nothing here"):
            w = self.work()
            self.site.at = at
            self.site.did.clear()
            for tool, given in (("open", {"address": "https://example.com"}), ("click", {"uid": "e1"}), ("text", {})):
                w.page.lines = {"e1": 'uid=e1 a "Learn more" href="https://example.com/more"'}
                self.assertIn("Refused", w.use(tool, given), (at, tool))
            self.assertFalse([t for t, _ in self.site.did if t in ("take_snapshot", "get_page_text")], at)

    def test_a_question_only_opens_links(self):
        w = self.work(looks_only=True)
        self.assertIn("Refused", w.use("click", {"uid": "e6"}))
        self.assertIn("Refused", w.use("fill", {"uid": "e5", "text": "x"}))
        w.use("click", {"uid": "e1"})
        self.assertEqual(self.acted(), ["click_by_uid"])

    def test_a_second_thing_that_needs_a_yes_is_asked_too(self):
        def run(model, work, context, start):
            work.sites.append("shop.example")
            work.ask = "Confirm order" if work.allowed else "Buy now"
            return "Stopped there"
        box = tools.Toolbox(self.corvus, "buy the lamp on shop.example", False, 3, "ollama:x")
        with mock.patch.object(browser, "run", run), mock.patch.object(browser, "there", lambda: True), mock.patch.object(self.corvus, "new_page", lambda: mock.Mock()):
            box.use("use_website", {"task": "buy the lamp"})
            again = self.say("Yes, do it")
        self.assertIn('I stopped before "Confirm order"', again.text)
        self.assertEqual(again.choices, ["Yes, do it", "No"])

    def test_from_the_talk(self):
        def run(model, work, context, start):
            work.sites.append("shop.example")
            work.ask = None if work.allowed else "Buy now"
            work.did.append("clicked it")
            return "Bought"
        box = tools.Toolbox(self.corvus, "buy the lamp on shop.example", False, 3, "ollama:x")
        with mock.patch.object(browser, "run", run), mock.patch.object(browser, "there", lambda: True), mock.patch.object(self.corvus, "new_page", lambda: mock.Mock()):
            box.use("use_website", {"task": "buy the lamp"})
            self.assertIn("I stopped before", box.final.text)
            said = self.say("Yes, do it").text
            self.assertEqual(said, "Bought.")  # no words meant for the model, and no undo that there isn't
        self.corvus.db.execute("INSERT INTO settings VALUES('local_only','on') ON CONFLICT(key) DO UPDATE SET value='on'")
        self.assertIn("Refused", tools.Toolbox(self.corvus, "buy the lamp", False, 3, "ollama:x").use("use_website", {"task": "buy the lamp"}))


if __name__ == "__main__":
    unittest.main()
