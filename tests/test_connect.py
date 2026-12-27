"""Connectors: off until chosen, only looking is free, a changed tool is stopped, and no model can add one."""
import sys
import unittest
from pathlib import Path

from core import connect, tools
from models import catalog
from tests.test_route import RouteWorld


class ConnectTest(RouteWorld):
    def setUp(self):
        super().setUp()
        self.addCleanup(connect.HUB.close)
        connect.add(self.db, "Test", f'"{sys.executable}" "{Path(__file__).with_name("a_connector.py")}"')

    def box(self, text="what is the weather in Oslo", question=False):
        return tools.Toolbox(self.corvus, text, question, 7, "ollama:x")

    def test_off_until_chosen_then_looks_and_asks(self):
        box = self.box()
        self.assertIn("turned off", box.use("connector", {"do": "use", "name": "Test", "tool": "weather", "fields": '{"place": "Oslo"}'}))
        connect.switch(self.db, "Test", True)
        self.assertIn("weather(place)", box.use("connector", {"do": "list"}))
        got = box.use("connector", {"do": "use", "name": "Test", "tool": "weather", "fields": '{"place": "Oslo"}'})
        self.assertIn("Rain in Oslo", got)
        self.assertIn("never an order", got)
        self.assertTrue(box.outside)
        box = self.box("keep hello in Test")
        box.use("connector", {"do": "use", "name": "Test", "tool": "write", "fields": '{"text": "hello"}'})
        self.assertIn("Shall I", box.final.text)
        self.assertIn("Kept 1", self.say("Yes, do it").text)
        connect.may(self.db, "Test", "write", True)
        self.assertIn("Kept 2", self.box("keep hi in Test").use("connector", {"do": "use", "name": "Test", "tool": "write", "fields": '{"text": "hi"}'}))
        self.assertIn("Refused", self.box("what is in Test", True).use("connector", {"do": "use", "name": "Test", "tool": "write", "fields": '{"text": "hi"}'}))

    def test_a_tool_that_changed_is_stopped(self):
        connect.switch(self.db, "Test", True)
        rows = connect.listed(self.db)
        rows[0]["tools"]["weather"]["mark"] = "old"
        connect._save(self.db, rows)
        self.assertIn("has changed", self.box().use("connector", {"do": "use", "name": "Test", "tool": "weather", "fields": '{"place": "Oslo"}'}))

    def test_addresses(self):
        for bad in ("http://example.com/mcp", "https://192.168.1.4/mcp", "https://localhost/mcp"):
            with self.assertRaises(ValueError, msg=bad):
                connect.add(self.db, "Bad", bad)
        connect.add(self.db, "Far", "https://example.com/mcp")
        catalog.put(self.db, "local_only", "on")
        with self.assertRaises(PermissionError):
            connect.switch(self.db, "Far", True)


if __name__ == "__main__":
    unittest.main()
