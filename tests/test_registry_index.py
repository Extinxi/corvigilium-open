import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import db, index, log, recall, registry, watch


class World(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.main = Path(self.dir.name) / "main"
        (self.main / "PROJECTS").mkdir(parents=True)
        for v in ("Hub", "School"):
            (self.main / "VAULTS" / v).mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"CORVIGILIUM_MAIN": str(self.main),
                                           "CORVIGILIUM_DATA": str(Path(self.dir.name) / "data")})
        env.start()
        self.addCleanup(env.stop)
        registry.file().write_text(json.dumps({
            "hub": "Hub", "keep": "æøå",
            "vaults": [{"name": v, "folder": v} for v in ("Hub", "School")],
            "buildings": [{"id": "apps", "name": "Apps", "floors": 2, "sides": 2}, {"id": "school", "name": "School", "floors": 2, "sides": 2}],
        }), encoding="utf-8")
        self.addCleanup(self.dir.cleanup)
        words_only = mock.patch.object(recall, "meaning", None)  # no test asks a real model
        words_only.start()
        self.addCleanup(words_only.stop)
        self.db = db.connect()
        self.addCleanup(self.db.close)  # last first, because Windows can't delete open files
        self.time = 0.0

    def add(self, name, **more):
        made = []
        registry.edit(lambda d: made.append(registry.add(d, name, more.pop("vault", "Hub"), "apps", **more)))
        return made[-1]

    def note(self, vault, path, text):
        f = self.main / "VAULTS" / vault / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        return f

    def sync(self):
        return index.sync(self.db, registry.vault_dirs(registry.load()))


class RegistryTest(World):
    def test_ids_are_never_reused_and_other_keys_stay(self):
        self.add("A")
        second = self.add("B")
        registry.edit(lambda d: d["projects"].pop())
        self.assertEqual((second["id"], self.add("C")["id"]), ("p-0002", "p-0003"))
        self.assertEqual(registry.load()["keep"], "æøå")

    def test_full_building_gets_a_second_tower(self):
        homes = [self.add(str(n))["home"] for n in range(5)]
        self.assertEqual([h["tower"] for h in homes], [0, 0, 0, 0, 1])

    def test_wrong_lists_are_refused_and_not_saved(self):
        self.add("A")
        self.add("B")
        before = registry.file().read_bytes()

        def same_home(d):
            d["projects"][0]["home"] = dict(d["projects"][1]["home"])

        def no_floor(d):
            d["projects"][0]["home"]["floor"] = 9

        def leaves(d):
            d["projects"][0]["code"] = "PROJECTS/../../x"
        for change in (same_home, no_floor, leaves):
            with self.assertRaises(registry.RegistryError):
                registry.edit(change)
        self.assertEqual(registry.file().read_bytes(), before)

    def test_someone_else_writes_at_the_same_time(self):
        first = [True]

        def change(d):
            if first.pop() if first else False:
                other = json.loads(registry.file().read_text(encoding="utf-8"))
                other["theirs"] = 1
                registry.file().write_text(json.dumps(other), encoding="utf-8")
            registry.add(d, "Mine", "Hub", "apps")
        registry.edit(change)
        data = registry.load()
        self.assertEqual((data["theirs"], [p["name"] for p in data["projects"]]), (1, ["Mine"]))

    def test_ten_versions_are_kept(self):
        for n in range(13):
            self.add(str(n))
        kept = list((Path(self.dir.name) / "data" / "project-list-versions").iterdir())
        self.assertEqual(len(kept), 10)

    def test_finder_new_rename_missing_back(self):
        finder = registry.Finder(self.db, lambda: self.time)
        folder = self.main / "PROJECTS" / "Game"
        folder.mkdir()
        self.assertEqual(finder.look(), [])
        self.time = 60
        (folder / "a.txt").write_text("still copying")
        self.assertEqual(finder.look(), [])
        self.time = 170
        self.assertEqual(finder.look(), [])
        self.time = 190
        self.assertEqual(finder.look(), [("new", "p-0001")])
        home = registry.load()["projects"][0]["home"]
        finder = registry.Finder(self.db, lambda: self.time)  # restart
        folder = folder.rename(self.main / "PROJECTS" / "Better game")
        self.assertEqual(finder.look(), [("renamed", "p-0001")])
        p = registry.load()["projects"][0]
        self.assertEqual((p["code"], p["home"], p["draft"]), ("PROJECTS/Better game", home, True))
        away = folder.rename(self.main / "elsewhere")
        self.assertEqual(finder.look(), [("missing", "p-0001")])
        self.assertEqual(finder.look(), [])
        away.rename(folder)
        self.assertEqual(finder.look(), [("back", "p-0001")])
        self.assertEqual(registry.load()["projects"][0]["state"], "active")

    def test_unplugged_disk_changes_nothing(self):
        self.add("A", code="PROJECTS/A")
        (self.main / "PROJECTS").rmdir()
        self.assertEqual(registry.Finder(self.db).look(), [])


class IndexTest(World):
    def test_search_change_and_remove(self):
        f = self.note("Hub", "a/Løk og blåbær.md", "Oppskrift på suppe")
        self.note("School", "Other.md", "suppe med løk")
        self.assertEqual(len(self.sync()), 2)
        self.assertEqual(self.sync(), [])
        self.assertEqual(index.search(self.db, "løk")[0]["title"], "Løk og blåbær")
        self.assertEqual(index.search(self.db, "blabær"), index.search(self.db, "blåbær"))
        f.write_text("now about engines", encoding="utf-8")
        self.assertEqual(self.sync(), [("Hub", "a/Løk og blåbær.md", "changed")])
        self.assertEqual(len(index.search(self.db, "engin")), 1)
        f.unlink()
        self.sync()
        self.assertEqual(index.search(self.db, "engines"), [])

    def test_a_big_library_comes_last(self):
        for n in range(4):
            self.note("School", f"{n}.md", "power power power")
        self.note("Hub", "Mine.md", "a long text about something else, with power in it")
        self.sync()
        self.assertEqual(index.for_question(self.db, "What gives power?")[0]["title"], "Mine")
        self.assertNotEqual(index.for_question(self.db, "What gives power in school?")[0]["title"], "Mine")

    def test_strange_searches_do_not_fail(self):
        self.note("Hub", "A.md", "text")
        self.sync()
        for q in ('"', "AND", "a* OR (", "NEAR(", "", "title:x", "'; DROP TABLE notes"):
            index.search(self.db, q)

    def test_links_own_vault_first_then_others(self):
        self.note("Hub", "Start.md", "[[Math|m]] [[Only#x]] `[[Code]]` [[Nowhere]] "
                  "[s](obsidian://open?vault=School&file=dir%2FMath)")
        self.note("Hub", "Math.md", "")
        self.note("Hub", "Code.md", "")
        self.note("School", "dir/Math.md", "")
        self.sync()
        want = {("Hub", "Math.md"), ("School", "dir/Math.md")}
        self.assertEqual(set(index.linked(self.db, "Hub", "Start.md")), want)
        self.note("School", "Only.md", "")
        self.sync()
        self.assertEqual(set(index.linked(self.db, "Hub", "Start.md")), want | {("School", "Only.md")})

    def test_a_vault_that_cannot_be_read_keeps_its_notes(self):
        self.note("School", "A.md", "words")
        self.sync()
        (self.main / "VAULTS" / "School").rename(self.main / "away")
        self.assertEqual(self.sync(), [])
        self.assertEqual(len(index.search(self.db, "words")), 1)


class WatchTest(World):
    def test_log_lines(self):
        self.add("Whole hub", folder=".")
        self.add("Math", vault="School", folder="Math")
        self.note("School", "Math/A.md", "x")
        w = watch.Watcher(self.db, lambda: self.time)
        w.round()
        self.assertEqual(log.last_id(self.db), 0)
        self.note("School", "Math/A.md", "xx")
        self.note("School", "Mathematics.md", "belongs to nobody")
        self.note("Hub", "B.md", "x")
        w.round()
        self.assertEqual({e["project"] for e in log.newer_than(self.db, 0)}, {"p-0001", "p-0002"})
        self.note("Hub", "C.md", "x")
        w.round()
        self.assertEqual(log.last_id(self.db), 2)
        self.time = 11
        self.note("Hub", "D.md", "x")
        w.round()
        self.assertEqual(log.last_id(self.db), 3)

    def test_finder_is_off_at_first(self):
        self.assertFalse(watch.Watcher(self.db).finder_on())


class LevelsTest(unittest.TestCase):
    def test_a_subject_is_found_by_its_name_and_by_its_other_words(self):
        data = {"buildings": [{"id": "school", "name": "School", "also": ["School"]}], "groups": [{"id": "g", "name": "Games", "building": "school"}]}
        self.assertEqual([[t["id"] for t in registry.levels(data, n)] for n in ("school", " School", "games", "schools")], [["school"], ["school"], ["g"], []])


class GroupsTest(World):
    def setUp(self):
        super().setUp()
        self.note("Hub", "symbols/a.svg", '<svg viewBox="0 0 24 24" fill="none"><path d="M4 4h16"/><script>x()</script><path onload="y()" d="M1 1l2-2"/></svg>')
        self.note("Hub", "symbols/b.svg", '<svg viewBox="1 2 30 40" fill="currentColor"><path d="M4 4z"/></svg>')

        def change(d):
            d["groups"] = [{"id": "g-r", "name": "Roblox", "building": "apps", "symbol": "Hub/symbols/b.svg"},
                           {"id": "g-g", "name": "Games", "building": "apps", "parent": "g-r"},
                           {"id": "g-old", "name": "Earlier", "building": "apps", "states": ["finished"]}]
        registry.edit(change)

    def test_every_project_has_one_place(self):
        one, two, three = self.add("One", group="g-g"), self.add("Two"), self.add("Three", state="finished")
        data = registry.load()
        place = lambda p: registry.place(data, next(x for x in data["projects"] if x["id"] == p["id"]))
        self.assertEqual([place(p) for p in (one, two, three)], [["Apps", "Roblox", "Games"], ["Apps"], ["Apps", "Earlier"]])

    def test_wrong_groups_and_symbols_are_not_saved(self):
        for wrong in (lambda d: d["groups"][0].update(parent="g-g"),          # a circle
                      lambda d: d["groups"][1].update(parent="g-x"),
                      lambda d: d["groups"][1].update(id="g-r"),
                      lambda d: d["groups"][0].update(building="moon"),
                      lambda d: d["groups"][0].update(symbol="../../secret.svg"),
                      lambda d: d["groups"][0].update(symbol="Hub/note.md"),
                      lambda d: registry.add(d, "Four", "Hub", "school", group="g-r")):
            with self.assertRaises(registry.RegistryError):
                registry.edit(wrong)

    def test_a_symbol_is_only_its_lines(self):
        self.add("One", symbol="Hub/symbols/a.svg")
        self.add("Two", symbol="Hub/symbols/gone.svg")
        self.assertEqual(registry.symbols(registry.load()), {
            "Hub/symbols/a.svg": {"box": [0, 0, 24, 24], "paths": ["M4 4h16", "M1 1l2-2"], "solid": False},
            "Hub/symbols/b.svg": {"box": [1, 2, 30, 40], "paths": ["M4 4z"], "solid": True}})


if __name__ == "__main__":
    unittest.main()
