import os
import unittest
from pathlib import Path

from core import guard, log, registry
from core.guard import Action, Scope, decide
from tests.test_registry_index import World


def link(way: Path, to: Path):
    """A folder that is really another folder. Windows lets everyone make a junction, but not a symlink."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(to), str(way))
    else:
        way.symlink_to(to, target_is_directory=True)


def unlink(way: Path):
    way.rmdir() if os.name == "nt" else way.unlink()


class GuardWorld(World):
    def setUp(self):
        super().setUp()
        for f in ("VAULTS/Hub/Safety", "VAULTS/Hub/Inbox", "VAULTS/Hub/Notes", "PROJECTS/Game", "PROJECTS/Other"):
            (self.main / f).mkdir(parents=True)

        def change(d):
            d["vaults"][0]["inbox"] = "Inbox"
            registry.add(d, "Game", "Hub", "apps", code="PROJECTS/Game")
        registry.edit(change)

    def go(self, kind, agent, target="", *arguments, scope=Scope(), **more):
        if kind in ("read", "write", "delete", "delete_forever") and not os.path.isabs(target):
            target = str(self.main / target)
        return decide(Action(kind, agent, "p-0001", target, arguments, **more), scope)

    def verdict(self, *a, **k):
        return self.go(*a, **k).verdict


class RowTest(GuardWorld):
    def test_one_allowed_and_one_forbidden_of_each_kind(self):
        inside, other, note, inbox = "PROJECTS/Game/a.py", "PROJECTS/Other/a.py", "VAULTS/Hub/Notes/a.md", "VAULTS/Hub/Inbox/a.md"
        site, package = "https://example.com/x", "https://pypi.org/simple/"
        job = Scope(given=(str(self.main / other),), program="zen", tests=(("python", "-m", "unittest"),))
        table = {  # read inside, other, note | write inside, other, note, inbox | web site, package | any program
            "corvus": "aaa araa rr a", "librarian": "rra rraa rr r", "researcher": "rar rrrr aa r",
            "builder": "ara arrr ra a", "checker": "arr rrrr rr r", "guard": "rar rrrr rr r",
            "operator": "rrr rrrr rr r", "analyst": "rar rrrr rr r", "chat_only": "rrr rrrr rr r", "nobody": "rrr rrrr rr r"}
        for agent, want in table.items():
            got = [self.verdict("read", agent, t, scope=job) for t in (inside, other, note)]
            got += [self.verdict("write", agent, t, scope=job) for t in (inside, other, note, inbox)]
            got += [self.verdict("web", agent, t, scope=job) for t in (site, package)]
            got += [self.verdict("program", agent, "python", "x.py", scope=job)]
            self.assertEqual("".join(v[0] for v in got), want.replace(" ", ""), agent)
        self.assertEqual(self.verdict("program", "checker", "python", "-m", "unittest", scope=job), "allow")
        self.assertEqual(self.verdict("program", "operator", "zen", scope=job), "allow")

    def test_job_card_can_only_take_away(self):
        scope = Scope(dont_touch=(str(self.main / "PROJECTS/Game/save"),))
        self.assertEqual(self.verdict("write", "builder", "PROJECTS/Game/save/x", scope=scope), "refuse")
        self.assertEqual(self.verdict("write", "builder", "PROJECTS/Game/x", scope=scope), "allow")

    def test_delete_is_undoable_and_forever_needs_a_click(self):
        self.assertEqual(self.go("delete", "builder", "PROJECTS/Game/a.py").undo, "recycle")
        self.assertEqual(self.verdict("delete", "builder", "PROJECTS/Game"), "refuse")
        self.assertEqual(self.verdict("delete_forever", "builder", "PROJECTS/Game/a.py"), "click")

    def test_click_list(self):
        for kind in ("pay", "publish", "send", "account"):
            self.assertEqual(self.verdict(kind, "corvus", "x"), "click")
            self.assertEqual(self.verdict(kind, "builder", "x"), "refuse")

    def test_strictest_of_card_and_guard_wins(self):
        for level, want in dict(at_once="allow", undo="allow", ask="ask", click="click", never="refuse", other="refuse").items():
            self.assertEqual(self.verdict("app", "corvus", "zen.x", level=level), want)
        self.assertEqual(self.verdict("app", "corvus", "zen.x"), "refuse")
        self.assertEqual(self.verdict("send", "corvus", "x", level="at_once"), "click")

    def test_local_only(self):
        scope = Scope(local_only=True)
        self.assertEqual(self.verdict("app", "corvus", "zen.search", level="at_once", leaves_pc=True, scope=scope), "ask")  # a model picked it
        own = Scope(local_only=True, own_order=True)
        self.assertEqual(self.verdict("app", "corvus", "zen.search", level="at_once", leaves_pc=True, scope=own), "allow")
        self.assertEqual(self.verdict("app", "corvus", "zen.x", level="click", leaves_pc=True, scope=own), "click")
        for kind, agent, target in (("web", "researcher", "https://example.com"), ("web", "corvus", "https://example.com"), ("send", "corvus", "x"), ("publish", "corvus", "x"), ("app", "builder", "zen.search")):
            self.assertEqual(self.verdict(kind, agent, target, level="at_once", leaves_pc=True, scope=own), "refuse", (kind, agent))
        self.assertEqual(self.verdict("web", "researcher", "https://example.com", scope=scope), "refuse")
        self.assertTrue(self.go("app", "corvus", "zen.search", level="at_once", leaves_pc=True).leaves_pc)

    def test_typing(self):
        self.assertEqual(self.verdict("type", "corvus", "zen", "text", "hi"), "allow")
        self.assertEqual(self.verdict("type", "corvus", "zen", "password", "hi"), "refuse")
        self.assertEqual(self.verdict("type", "corvus", "zen"), "refuse")


class NeverTest(GuardWorld):
    def test_secrets_cannot_even_be_read(self):
        for p in ("PROJECTS/Game/.env", "PROJECTS/Game/.ENV.local", "PROJECTS/Game/server.key", "x/.ssh/config",
                  "AppData/Roaming/zen/Profiles/a/places.sqlite", "AppData/Local/Google/Chrome/User Data/Default/x",
                  "AppData/Local/Microsoft/Credentials/x", ".claude/.credentials.json", "x/passwords.kdbx"):
            self.assertEqual(self.verdict("read", "corvus", p), "refuse", p)
        self.assertEqual(self.verdict("read", "corvus", str(Path(self.dir.name) / "data" / "corvigilium.db")), "refuse")
        self.assertEqual(self.verdict("read", "corvus", "PROJECTS/Game/environment.py"), "allow")

    def test_rules_can_be_read_but_not_changed(self):
        app = Path(guard.__file__).resolve().parent.parent
        for p in ("VAULTS/Hub/Safety/Rule.md", "VAULTS/Hub/CLAUDE.md", "VAULTS/vaults.json", "VAULTS/Hub/.git/hooks/x"):
            self.assertEqual(self.verdict("read", "librarian" if "Hub" in p else "corvus", p), "allow", p)
            self.assertEqual(self.verdict("write", "librarian", p), "refuse", p)
        registry.edit(lambda d: d["projects"][0].update(code=None))
        (self.main / "PROJECTS" / "Game").rmdir()
        link(self.main / "PROJECTS" / "Game", app)
        registry.edit(lambda d: d["projects"][0].update(code="PROJECTS/Game"))
        self.assertEqual(self.verdict("write", "builder", "PROJECTS/Game/docs/x.md"), "allow")
        for p in ("agents/access.json", "apps/cards.json", "core/guard.py", "agents"):
            self.assertEqual(self.verdict("write", "builder", "PROJECTS/Game/" + p), "refuse", p)

    def test_detours(self):
        game, other = self.main / "PROJECTS/Game", self.main / "PROJECTS/Other"
        (other / "a.txt").write_text("x")
        link(game / "way out", other)
        os.link(other / "a.txt", game / "twin.txt")
        for p in ("PROJECTS/Game/../Other/a.txt", "PROJECTS/Game/way out/new.txt", "PROJECTS/Game/twin.txt", "PROJECTS/Game2/x"):
            self.assertEqual(self.verdict("write", "builder", p), "refuse", p)
        self.assertEqual(decide(Action("write", "builder", "p-0001", "relative.txt")).verdict, "refuse")

    def test_web_detours(self):
        for u in ("http://example.com", "https://127.0.0.1", "https://localhost/", "https://[::1]/", "https://2130706433/",
                  "https://0x7f.0.0.1/", "https://router.local", "https://a@evil.com", "https://example.com:11434", "file:///c:/x", ""):
            self.assertEqual(self.verdict("web", "researcher", u), "refuse", u)
        for u in ("https://pypi.org.evil.com/", "https://evil.com/pypi.org"):
            self.assertEqual(self.verdict("web", "builder", u), "refuse", u)

    def test_a_broken_table_closes_everything(self):
        old, guard.ACCESS = guard.ACCESS, self.main / "nothing.json"
        try:
            self.assertEqual(self.verdict("read", "corvus", "PROJECTS/Game/a"), "refuse")
        finally:
            guard.ACCESS = old


class AskTest(GuardWorld):
    def make(self, kind="send", target="hello", **more):
        a = Action(kind, "corvus", "p-0001", target, **more)
        return a, guard.ask(self.db, a, decide(a), "Shall I?")

    def test_yes_counts_once_and_only_for_that_action(self):
        a, n = self.make()
        self.assertEqual(guard.use_yes(self.db, n, a).verdict, "refuse")
        self.assertIsNone(guard.answer(self.db, n, True, spoken=False))
        self.assertEqual(guard.use_yes(self.db, n, Action("send", "corvus", "p-0001", "hello!")).verdict, "refuse")
        self.assertEqual(guard.use_yes(self.db, n, a).verdict, "allow")
        self.assertEqual(guard.use_yes(self.db, n, a).verdict, "refuse")
        self.assertEqual([e["type"] for e in log.newer_than(self.db, 0)], ["needs_you", "needs_you_done"])

    def test_spoken_yes(self):
        _, n = self.make()
        self.assertEqual(guard.answer(self.db, n, True, spoken=True), "This one needs a click")
        self.assertIsNone(guard.answer(self.db, n, False, spoken=True))
        a, n = self.make("app", "liner.pause", level="ask")
        self.assertIsNone(guard.answer(self.db, n, True, spoken=True))
        self.assertEqual(guard.use_yes(self.db, n, a).verdict, "allow")

    def test_old_yes_and_no(self):
        a, n = self.make()
        self.db.execute("UPDATE asks SET asked='2026-01-01T00:00:00.000+00:00' WHERE id=?", (n,))
        self.assertIn("too old", guard.answer(self.db, n, True, spoken=False))
        a, n = self.make()
        guard.answer(self.db, n, False, spoken=False)
        self.assertEqual(guard.use_yes(self.db, n, a).verdict, "refuse")

    def test_a_link_moved_after_the_yes(self):
        way = self.main / "PROJECTS/Game/way"
        for name in ("one", "two"):
            (self.main / "PROJECTS/Game" / name).mkdir()
        link(way, self.main / "PROJECTS/Game/one")
        a, n = self.make("delete_forever", str(way / "x"))
        guard.answer(self.db, n, True, spoken=False)
        unlink(way)
        link(way, self.main / "PROJECTS/Game/two")
        self.assertEqual(guard.use_yes(self.db, n, a).verdict, "refuse")


if __name__ == "__main__":
    unittest.main()
