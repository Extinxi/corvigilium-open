"""Graphs are drawn by code, and only from numbers that somebody gave."""
import re
import unittest

from core import charts, understand
from tools.free import world

TABLE = "column\n| Month | Spent, kr |\n| --- | --- |\n| May | 1 240 |\n| June | 1,560.50 |\n| July | 980 |"


class ChartTest(unittest.TestCase):
    def test_numbers_as_people_write_them(self):
        for text, right in (("1 200", 1200), ("1,200.50", 1200.5), ("12,5 kr", 12.5), ("1.200.000", 1200000), ("30 %", 30), ("-4", -4), ("none", None)):
            self.assertEqual(charts.number(text), right, text)

    def test_the_table(self):
        c = charts.read(TABLE)
        self.assertEqual((c["kind"], c["unit"], c["names"], c["series"]), ("column", "kr", ["May", "June", "July"], [("Spent", [1240, 1560.5, 980])]))
        self.assertEqual(charts.read("chart: pie | Day | Sleep, School | 8, 7")["series"], [("", [8, 7])])
        self.assertEqual(charts.read("pie\n| a | b |\n" + "\n".join(f"| n{i} | {i} |" for i in range(9)))["kind"], "bar")  # too many parts to tell apart
        self.assertEqual([charts.read(f"line\n| | kr |\n| {a} | 1 |\n| {b} | 2 |")["kind"] for a, b in (("Food", "Games"), ("Week one", "Week two"))], ["column", "line"])
        for wrong in ("just words", "column\n| Month | kr |\n| May | much |", "chart: bar | T | a, b | 1"):
            with self.assertRaises(ValueError):
                charts.read(wrong)

    def test_the_bars_are_as_long_as_the_numbers(self):
        page = charts.page("Money", charts.read("bar\n| What | kr |\n| Food | 1000 |\n| Games | 500 |"))
        wide = [float(b) - float(a) for a, b in re.findall(r'class="mark" fill="[^"]+" d="M([\d.]+) [\d.]+H([\d.]+)', page)]
        self.assertAlmostEqual((wide[0] + 4) / (wide[1] + 4), 2, places=1)

    def test_every_kind_can_be_drawn_and_words_stay_words(self):
        for kind in charts.KINDS:
            page = charts.page("<b>x</b>", charts.read(f"{kind}\n| N | A |\n| <script>1</script> | 5 |\n| two | 7 |"))
            self.assertNotIn("<script>1", page)
            self.assertNotIn("<b>x", page)
            self.assertIn("All the numbers", page)
        charts.page("Zero", charts.read("line\n| N | A |\n| a | 0 |\n| b | 0 |"))
        charts.page("Minus", charts.read("column\n| N | A | B |\n| a | -5 | 3 |\n| b | 2 | -8 |"))

    def test_the_table_in_a_file(self):
        for text in ("month,income,note\nMay,900,ok\nJune,1200,good", "month;income\nMay;900\nJune;1200", "A1: month | B1: income\nA2: May | B2: =SUM(C1:C4) -> 900\nA3: June | B3: 1200", "Hello\n| month | income |\n|---|---|\n| May | 900 |\n| June | 1200 |"):
            self.assertEqual(charts.table(text), "| month | income |\n| May | 900 |\n| June | 1200 |", text)
        with self.assertRaises(ValueError):
            charts.table("Just a text, with a comma\nand one more, here\nand, again")

    def test_made_up_numbers_are_found(self):
        c = charts.read(TABLE)
        self.assertEqual(charts.unknown(c, "in May I spent 1240, in June 1560.50 and in July nine hundred"), ["980"])
        self.assertEqual(charts.unknown(charts.read("column\n| A | B |\n| x | 3 |"), "three apples"), [])


class SaidTest(unittest.TestCase):
    def setUp(self):
        self.w = world.FreeWorld()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def hear(self, *rows):
        c = self.w.corvus
        c.meaning = lambda *a, **k: {"wish": "", "meaning": understand.ORDER, "steps": [{"do": "draw a graph", "what": "Money", "looks": "column", "unit": "kr", "rows": [{"name": a, "number": b} for a, b in rows]}]}
        c._free = lambda model, text: None
        c._local = lambda model, text: world_reply("from the model")
        return c.hear("Make me a graph of what I spent, food was 1200 and games were 300 kroner")

    def test_a_graph_is_shown(self):
        r = self.hear(("Food", 1200), ("Games", 300))
        self.assertIn("work", r.show)
        self.assertIn("Money", r.text)

    def test_but_not_with_numbers_nobody_said(self):
        self.assertEqual(self.hear(("Food", 1200), ("Clothes", 700)).text, "from the model")
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM works").fetchone()[0], 0)


class FileTest(unittest.TestCase):
    def setUp(self):
        self.w = world.FreeWorld()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def test_a_graph_of_a_file(self):
        from core import tools
        folder = self.w.home / "Documents"
        folder.mkdir(exist_ok=True)
        (folder / "money.csv").write_text("month,income,costs\nMay,900,400\nJune,1200,700\n", encoding="utf-8")
        box = tools.Toolbox(self.w.corvus, "make a graph of the numbers in money.csv", False, 1)
        self.assertIn("Made a graph of money.csv", box.make(kind="chart", from_file="Documents/money.csv"))
        page = self.w.db.execute("SELECT content FROM work_versions").fetchone()[0]
        self.assertIn("June, income: 1 200, costs: 700", page)


def world_reply(text):
    from core.route import Reply
    return Reply(text)


if __name__ == "__main__":
    unittest.main()
