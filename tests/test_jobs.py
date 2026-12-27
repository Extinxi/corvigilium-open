import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

from core import guard, jobs, log
from core.jobs import Usage
from tests.test_registry_index import World

T = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
FULL = {"claude": Usage(96, T + timedelta(hours=2))}
FREE = {"claude": Usage(10)}


class JobTest(World):
    def make(self, project="p-0001", agent="builder", model="claude:opus", **more):
        k = dict(approved_by="owner", max_steps=10, max_minutes=10_000_000) | more
        return jobs.add(self.db, project, agent, model, "Goal", "Done when", **k)

    def states(self):
        return [r[0] for r in self.db.execute("SELECT state FROM jobs ORDER BY id")]

    def start(self, usage=FREE, at=T):
        return [j["id"] for j in jobs.start_next(self.db, usage, at)]

    def test_order_three_at_once_and_one_writer(self):
        self.make("p-0001"); self.make("p-0001"); self.make("p-0002"); self.make("p-0003"); self.make("p-0004")
        self.assertEqual(self.start(), [1, 3, 4])
        self.assertEqual(self.start(), [])
        jobs.finish(self.db, 1, "ok")
        self.assertEqual(self.start(), [2])

    def test_local_jobs_share_one_loaded_model(self):
        for n, model in enumerate(("a", "a", "b", "a")):
            self.make(f"p-000{n + 1}", model=f"ollama:{model}")
        run = lambda many: [j["id"] for j in jobs.start_next(self.db, FREE, T, at_once=lambda m: many)]
        self.assertEqual(run(1), [1])
        self.assertEqual(run(2), [])      # the other place is for the talk
        self.assertEqual(run(4), [2, 4])  # never another model beside it
        for j in (1, 2, 4):
            jobs.finish(self.db, j, "ok")
        self.assertEqual(run(4), [3])

    def test_limit_in_the_middle_of_three_jobs(self):
        for p in "123":
            self.make("p-000" + p)
        self.make("p-0009")
        self.make("p-0008", model="ollama:qwen3.5:9b")
        self.assertEqual(self.start(), [1, 2, 3])
        self.assertEqual(jobs.step_done(self.db, 1, "Step 2", FULL["claude"], T), "pause")
        jobs.step_done(self.db, 2, "Step 5", Usage(50), T)
        jobs.hit_limit(self.db, 2, FULL["claude"], T)
        jobs.hit_limit(self.db, 3, Usage(), T)
        self.assertEqual(self.states(), ["paused"] * 3 + ["waiting"] * 2)
        self.assertEqual(self.start(FULL), [5])  # the local one goes on, the cloud one waits
        jobs.finish(self.db, 5, "ok")
        self.assertEqual(self.start(FREE, T + timedelta(minutes=16)), [3, 4])
        self.assertEqual(self.start(FREE, T + timedelta(minutes=121)), [])
        jobs.stop(self.db, 3), jobs.stop(self.db, 4)
        self.assertEqual(self.start(FREE, T + timedelta(minutes=123)), [1, 2])
        self.assertEqual([(jobs.get(self.db, j)["next_step"], jobs.get(self.db, j)["check_first"], jobs.get(self.db, j)["tries"])
                          for j in (1, 2)], [("Step 2", 0, 0), ("Step 5", 1, 0)])

    def test_still_used_up_waits_longer_each_time(self):
        self.make()
        self.start()
        jobs.hit_limit(self.db, 1, Usage(), T)
        at, waits = T, []
        for _ in range(4):
            at = datetime.fromisoformat(jobs.get(self.db, 1)["resume_at"])
            self.assertEqual(self.start({"claude": Usage(100)}, at), [])
            waits.append((datetime.fromisoformat(jobs.get(self.db, 1)["resume_at"]) - at).seconds // 60)
        self.assertEqual(waits, [15, 30, 60, 60])

    def test_restart_checks_first(self):
        self.make(); self.make("p-0002")
        self.start()
        jobs.step_done(self.db, 1, "Send nothing twice", Usage(), T)
        self.assertEqual(jobs.after_restart(self.db), [1, 2])
        self.assertEqual(self.start(), [1, 2])
        j = jobs.get(self.db, 1)
        self.assertEqual((j["check_first"], j["next_step"]), (1, "Send nothing twice"))

    def test_two_tries(self):
        self.make()
        self.start()
        self.assertEqual(jobs.failed(self.db, 1, "x"), "waiting")
        self.start()
        self.assertEqual(jobs.failed(self.db, 1, "x"), "failed")
        self.assertEqual(self.start(), [])
        self.assertEqual(log.newer_than(self.db, 0)[-1]["type"], "job_failed")

    def test_limits_on_the_card(self):
        self.make(max_steps=2); self.make("p-0002", max_minutes=5)
        self.db.execute("UPDATE jobs SET created='t'")
        self.start()
        self.db.execute("UPDATE job_runs SET begun=?", (T.isoformat(),))
        self.assertEqual(jobs.step_done(self.db, 1, "a", moment=T), "go")
        self.assertEqual(jobs.step_done(self.db, 1, "b", moment=T), "stop")
        self.assertEqual(jobs.step_done(self.db, 2, "a", moment=T + timedelta(minutes=6)), "stop")
        self.assertEqual(self.states(), ["partly", "partly"])

    def test_question_holds_the_job_and_its_project(self):
        self.make(); self.make()
        self.start()
        a = guard.Action("delete_forever", "builder", "p-0001", str(self.main / "x"))
        n = guard.ask(self.db, a, guard.Decision("click", ""), "Delete?", job=1)
        jobs.needs_you(self.db, 1, "Delete it")
        jobs.answered(self.db, 1)
        self.assertEqual(self.start(), [])
        guard.answer(self.db, n, True, spoken=False)
        jobs.answered(self.db, 1)
        self.assertEqual(self.start(), [1])

    def test_stop_everything(self):
        self.make(); self.make("p-0002"); self.make("p-0002")
        self.start()
        self.assertEqual(jobs.stop(self.db), [1, 2])
        self.assertEqual(self.states(), ["stopped", "stopped", "waiting"])
        self.assertEqual(jobs.step_done(self.db, 1, "more"), "stop")

    def test_same_schedule_once_and_bad_cards(self):
        self.make(schedule_key="checkup-1", approved_by="schedule")
        with self.assertRaises(sqlite3.IntegrityError):
            self.make("p-0002", schedule_key="checkup-1")
        with self.assertRaises(ValueError):
            self.make(max_steps=0)
        with self.assertRaises(sqlite3.IntegrityError):
            self.make(approved_by="builder")
        self.assertEqual(self.states(), ["waiting"])


if __name__ == "__main__":
    unittest.main()
