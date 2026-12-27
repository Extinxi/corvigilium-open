"""Documents and pages: made in the box, checked, kept with versions, and closed off from everything."""
import unittest
from pathlib import Path
from unittest import mock

from core import paths, tools, works
from tests.test_route import RouteWorld


class WorksTest(RouteWorld):
    def box(self, text="make a budget", question=False):
        self.corvus.said_now = text
        return tools.Toolbox(self.corvus, text, question, 1, "ollama:x")

    def test_a_page_with_versions(self):
        b = self.box("make a clock")
        said = b.use("make", {"kind": "page", "title": "Clock", "content": "<h1>12:00</h1>"})
        self.assertIn("number 1", said)
        self.assertEqual(b.show, {"work": 1})
        self.assertIn("12:00", b.use("make", {"change": 1}))
        b.use("make", {"change": 1, "content": "<h1>13:00</h1>"})
        w = works.shown(self.db, 1)
        self.assertEqual((w["n"], w["content"], len(w["versions"])), (2, "<h1>13:00</h1>", 2))
        self.assertIn("12:00", works.get(self.db, 1, 1)["content"])
        self.assertIn("Clock", works.last(self.db))
        b.use("make", {"kind": "page", "title": "clock", "content": "<h1>14:00</h1>"})  # once more in the same request
        self.assertEqual(len(works.listing(self.db)), 1)

    def test_the_closed_rule_comes_before_anything_a_model_wrote(self):
        p = works.page("```html\n<head><meta http-equiv='Content-Security-Policy' content='default-src *'></head><script>fetch('x')</script>\n```")
        self.assertLess(p.index("default-src 'none'"), p.index("default-src *"))
        self.assertNotIn("```", p)
        page = (Path(works.__file__).parents[1] / "ui/page/app.js").read_text(encoding="utf-8")
        self.assertIn('sandbox="allow-scripts"', page)
        self.assertNotIn("allow-same-origin", page)

    def test_a_document_is_saved_after_the_check_and_never_over_another(self):
        there = paths.personal()["Documents"]
        there.mkdir(parents=True, exist_ok=True)
        (there / "Budget.xlsx").write_bytes(b"mine")
        self.corvus.run_boxed = lambda *a, **k: ("", {})
        with mock.patch.object(tools.works, "build", return_value=(b"new", [b"png"], "opened to check it: 1 page")), mock.patch.object(Path, "is_file", lambda p: True if p.name == "python.exe" else p.exists() and not p.is_dir()):
            said = self.box().use("make", {"kind": "excel", "title": "Budget", "content": "| a |\n|---|\n| 1 |"})
        self.assertIn("Budget 2.xlsx", said)
        self.assertEqual((there / "Budget.xlsx").read_bytes(), b"mine")
        self.assertEqual((there / "Budget 2.xlsx").read_bytes(), b"new")
        self.assertEqual(len(works.shown(self.db, 1)["pictures"]), 1)

    def test_a_file_that_fails_the_check_is_not_saved(self):
        self.corvus.run_boxed = lambda *a, **k: ("", {})
        with mock.patch.object(tools.works, "build", side_effect=ValueError("A formula gives an error (#DIV/0!)")), mock.patch.object(Path, "is_file", lambda p: p.name == "python.exe"):
            said = self.box().use("make", {"kind": "excel", "title": "B", "content": "| a |"})
        self.assertIn("didn't work", said)
        self.assertEqual(works.listing(self.db), [])

    def test_a_question_makes_no_file(self):
        self.assertIn("Refused", self.box("what is a budget?", True).use("make", {"kind": "word", "title": "B", "content": "x"}))

    def test_the_table_of_what_works_locally(self):
        import json
        rows = json.loads((Path(works.__file__).with_name("local.json")).read_text(encoding="utf-8"))["rows"]
        for r in rows:
            self.assertEqual(set(r), {"what", "how", "model", "result", "limits"})
            self.assertIn(r["how"], ("code", "model", "cloud"))
            self.assertEqual(bool(r["model"]), r["how"] == "model", r["what"])


if __name__ == "__main__":
    unittest.main()
