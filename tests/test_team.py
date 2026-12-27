"""One task over several agents, and pause, go on, stop and words to one of them."""
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from core import engine, jobs, loop, orders, registry, team, truth, worker
from core.jobs import Usage
from tests.test_route import RouteWorld

MODEL = "ollama:qwen3.5:9b"


class TeamTest(RouteWorld):
    def setUp(self):
        super().setUp()
        for n in ("Zen", "Kart"):
            (self.main / f"PROJECTS/{n}").mkdir(parents=True)
            registry.edit(lambda d, n=n: registry.add(d, n, "Hub", "apps", code=f"PROJECTS/{n}"))
        self.names = team.names()

    def start(self):
        parts = [{"agent": "checker", "project": "p-0002", "goal": "Check Zen", "model": MODEL}, {"agent": "checker", "project": "p-0003", "goal": "Check Kart", "model": MODEL}]
        n = team.ask(self.db, "Check both", parts, self.names)
        question = self.db.execute("SELECT question FROM asks WHERE id=?", (n,)).fetchone()[0]
        self.assertIn("Check Zen", question)
        self.assertIn("Check Kart", question)
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)
        self.db.execute("UPDATE asks SET answer='yes' WHERE id=?", (n,))
        orders.done(self.db, n)
        with self.assertRaises(PermissionError):  # a yes counts once
            orders.done(self.db, n)
        return jobs.start_next(self.db, {"claude": Usage(1)}, at_once=lambda m: 4)

    def test_two_parts_and_one_answer(self):
        a, b = self.start()
        jobs.finish(self.db, a["id"], "Zen is fine", proof="x")
        self.assertIsNone(team.after(self.db, a["id"]))
        self.assertIsNone(orders.report(self.db, a["id"]))
        jobs.failed(self.db, b["id"], "broken")
        jobs.stop(self.db, b["id"])
        last = team.after(self.db, b["id"])
        goal = jobs.get(self.db, last)["goal"]
        self.assertIn("Zen is fine", goal)
        self.assertIn("(stopped)", goal)
        self.assertIn("You can only open files in Zen", goal)  # the other part lies in Kart, and isn't missing
        self.assertIsNone(team.after(self.db, a["id"]))
        jobs.start_next(self.db, {}, at_once=lambda m: 4)
        jobs.finish(self.db, last, "Both looked at", proof="x")
        self.assertIsNone(team.after(self.db, last))
        self.assertIn("Both looked at", orders.report(self.db, last))

    def test_what_cannot_be_a_team(self):
        part = {"agent": "checker", "project": "p-0002", "goal": "x", "model": MODEL}
        for parts in ([part], [part] * 4, [part, {**part, "agent": "corvus"}], [part, {**part, "project": "p-0099"}], [part, {**part, "goal": " "}]):
            with self.assertRaises(ValueError):
                team.ask(self.db, "x", parts, self.names)

    def test_going_in_circles_is_pointed_out(self):
        w = SimpleNamespace(seen={})
        step = lambda name, given, result: worker.Worker._in_circles(w, name, given, result)
        self.assertEqual(step("read_file", {"path": "a"}, "1"), "")
        self.assertEqual(step("run_program", {"command": "t"}, "OK in 0.001s"), "")
        self.assertIn("exactly this before", step("read_file", {"path": "a"}, "1"))
        self.assertIn("exactly this before", step("run_program", {"command": "t"}, "OK in 0.022s"))
        self.assertEqual(step("read_file", {"path": "a"}, "2"), "")  # it has changed
        step("write_file", {"path": "a"}, "Saved")
        self.assertEqual(step("run_program", {"command": "t"}, "OK in 0.001s"), "")  # after a change, a test is run again

    def test_an_end_written_as_text_is_the_end(self):
        finish = [{"function": {"name": "finish"}}]
        said = 'Everything is checked.\n\nfinish\nanswer="Game: done.\n\nShop: done."\ndone="yes"'
        self.assertEqual(loop.written(said, finish), [("finish", {"answer": "Game: done.\n\nShop: done.", "done": "yes"})])
        self.assertEqual(loop.written(said, []), [])
        self.assertEqual(loop.written('I can finish now, answer="x"', finish), [])

    def test_pause_holds_until_go_on(self):
        a, _ = self.start()
        self.assertIn("paused", self.say("pause the checker").text)
        held = next(r["id"] for r in self.db.execute("SELECT * FROM jobs WHERE resume_at=?", (jobs.HELD,)))
        self.assertEqual(jobs.start_next(self.db, {}, at_once=lambda m: 4), [])
        self.assertIn("paused by you", truth.line(self.db.execute("SELECT * FROM jobs JOIN job_runs ON job=id WHERE id=?", (held,)).fetchone()))
        jobs.go_on(self.db, held)
        self.assertEqual([j["id"] for j in jobs.start_next(self.db, {}, at_once=lambda m: 4)], [held])
        jobs.stop(self.db, a["id"])
        with self.assertRaises(ValueError):
            jobs.hold(self.db, a["id"])

    def test_stop_the_jobs_stops_what_runs(self):
        """It broke off with an error exactly when a job was running, and no test had said it."""
        self.start()
        r = self.say("stop the jobs")
        self.assertIn("Stopped: the checker's job", r.text)
        self.assertEqual({r[0] for r in self.db.execute("SELECT state FROM jobs")}, {"stopped"})
        self.assertIn("no job to stop", self.say("stop the jobs").text)

    def test_words_are_heard_once(self):
        a, b = self.start()
        jobs.stop(self.db, b["id"])
        self.assertIn("after the step", self.say("tell the checker to look at the clock first").text)
        self.assertIn("look at the clock first", team.heard(self.db, a["id"]))
        self.assertEqual(team.heard(self.db, a["id"]), "")
        jobs.stop(self.db, a["id"])
        with self.assertRaises(ValueError):
            team.tell(self.db, a["id"], "hello")

    def test_a_game_pauses_local_agents_and_frees_the_card(self):
        self.start()
        ended = threading.Event()
        me = SimpleNamespace(game=lambda: True, playing=False, again=False,
                             workers={1: SimpleNamespace(number=1, job={"model": MODEL}, stop=ended.set, thread=threading.Thread())})
        me.workers[1].thread.start()
        me._after_worker = lambda w, m: engine.Engine._after_worker(me, w, m)
        with mock.patch.object(engine.catalog, "let_go", return_value=True) as go:
            engine.Engine._game(me, self.db)
            self.assertTrue(ended.wait(3))
            end = time.monotonic() + 5
            while not go.called and time.monotonic() < end:  # it frees the card in a thread of its own
                time.sleep(0.01)
        self.assertEqual({r[0] for r in self.db.execute("SELECT state FROM jobs")}, {"paused"})
        self.assertTrue(me.again)
        self.assertTrue(go.called)


if __name__ == "__main__":
    unittest.main()
