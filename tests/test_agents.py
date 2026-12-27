import asyncio
import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from apps import bench, run
from core import db, engine, guard, hands, jobs, log, orders, registry, route, worker
from models import catalog, claude, ollama
from tests.test_apps import FakePC
from tests.test_guard import GuardWorld, link

LOCAL = dict(id="ollama:gemma4:12b", name="gemma4:12b", logo="gemma", where="local", ready=True, why_not=None)
CLOUD = dict(id="claude:opus", name="opus", logo="claude", where="cloud", ready=True, why_not=None)


class FakeLocal:
    """Plays a script of actions, as a local model would answer them."""
    script, heard = [], []

    def __init__(self, model, system="", context=0):
        self.messages, self.system = [], system
        self.halt = threading.Event()

    def start(self):
        pass

    def stop(self):
        self.halt.set()

    def send(self, text, schema=None, max_tokens=0, timeout=0):
        type(self).heard.append((text, schema))
        if "Not finished yet. Compare first." in text:  # it looked, and still means that it is finished
            self.script.insert(0, FakeLocal.before)
        step = FakeLocal.before = self.script.pop(0)
        if step == "hang":
            self.halt.wait(10)
            return
        if isinstance(step, Exception):
            raise step
        yield json.dumps(step) if isinstance(step, dict) else step


class AgentWorld(GuardWorld):
    def setUp(self):
        super().setUp()
        FakeLocal.script, FakeLocal.heard = [], []
        claude._seen.clear()
        for p in (mock.patch.object(worker.ollama, "Session", FakeLocal),
                  mock.patch.object(catalog, "current", lambda db: self.model)):
            p.start()
            self.addCleanup(p.stop)
        self.model = LOCAL
        self.game = self.main / "PROJECTS/Game"
        (self.game / "a.py").write_text("one\ntwo\n", encoding="utf-8")
        self.bin, self.ending = [], []

    def tearDown(self):
        for end in self.ending:  # before the folder goes, because Windows can't delete open files
            end()
        super().tearDown()

    def job(self, agent="builder", goal="Fix it", **more):
        n = jobs.add(self.db, "p-0001", agent, more.pop("model", LOCAL["id"]), goal, "It is fixed", approved_by="owner",
                     max_steps=more.pop("steps", 20), max_minutes=5)
        jobs.start_next(self.db, {})
        return n

    def work(self, number, *script, **more):
        FakeLocal.script = list(script)
        w = worker.Worker(number, recycle=self.bin.append, **more)
        w.start()
        w.thread.join(10)
        self.assertFalse(w.thread.is_alive())
        return jobs.get(self.db, number)


class HandsTest(AgentWorld):
    def hands(self, agent="builder", **more):
        return hands.Hands(self.db, jobs.get(self.db, self.job(agent)), recycle=self.bin.append, **more)

    def test_each_agent_only_sees_its_own_tools(self):
        want = {"builder": "list_files read_file search_files search_notes write_file edit_file delete_file run_program finish",
                "checker": "list_files read_file search_files run_program finish", "researcher": "finish",
                "librarian": "list_files read_file search_files search_notes write_file edit_file delete_file finish",
                "guard": "list_files read_file search_files finish", "analyst": "list_files read_file search_files finish",
                "helper": "list_files read_file search_files move_files move_file finish"}
        for agent, names in want.items():
            h = hands.Hands(self.db, {"id": 1, "agent": agent, "project": "p-0001"}, run_boxed=lambda *a: "")
            self.assertEqual(" ".join(t.name for t in h.tools()), names, agent)

    def test_files_keep_their_line_ends_and_can_be_put_back(self):
        (self.game / "b.txt").write_bytes(b"x\r\ny\r\n")
        h = self.hands()
        self.assertEqual(h.edit_file("b.txt", "y", "z\nw"), "Changed")
        self.assertEqual((self.game / "b.txt").read_bytes(), b"x\r\nz\r\nw\r\n")
        h.write_file("new/deep.txt", "hello")
        h.edit_file("a.py", "two", "2")
        h.edit_file("a.py", "2", "3")
        self.assertIn("there 3 times", h.edit_file("b.txt", "\n", ""))
        with self.assertRaises(ValueError):
            hands.undo(self.db, h.job["id"], self.bin.append)
        jobs.finish(self.db, h.job["id"], "ok")
        (self.game / "b.txt").write_text("The owner's own change")
        r = hands.undo(self.db, h.job["id"], self.bin.append)
        self.assertEqual((self.game / "a.py").read_text(), "one\ntwo\n")
        self.assertEqual(([Path(p).name for p in r["left"]], [p.name for p in self.bin]), (["b.txt"], ["deep.txt"]))
        self.assertEqual(hands.undo(self.db, h.job["id"], self.bin.append), {"back": [], "left": []})
        self.assertEqual([p.name for p in self.game.rglob("*.part")], [])

    def test_what_is_outside_is_refused(self):
        (self.main / "PROJECTS/Other/s.py").write_text("x")
        h = self.hands()
        for path in ("../Other/s.py", "PROJECTS/Other/s.py", str(self.main / "PROJECTS/Other/s.py"), ".git/hooks/pre-commit", ".env",
                     "VAULTS/vaults.json", "CLAUDE.md"):
            with self.assertRaises(PermissionError, msg=path):
                h.write_file(path, "x")
        with self.assertRaises(PermissionError):
            h.delete_file("VAULTS/Hub/Notes/x.md")
        self.assertEqual(self.bin, [])

    def test_words_of_a_command(self):
        self.assertEqual(hands.split(r'python "C:\My files\a.py" -c "" x;y | z'), ["python", r"C:\My files\a.py", "-c", "", "x;y", "|", "z"])
        with self.assertRaises(ValueError):
            hands.split('a "b')

    def test_seal_sees_a_changed_rule(self):
        with mock.patch.object(guard, "__file__", str(self.main / "app/core/guard.py")):
            (self.main / "app/core").mkdir(parents=True)
            (self.main / "app/app.py").write_text("1")
            (self.main / "app/keeper.py").write_text("1")
            (self.main / "app/core/guard.py").write_text("1")
            before = guard.seal()
            self.assertEqual(guard.seal(), before)
            (self.main / "app/core/new.py").write_text("")
            self.assertNotEqual(guard.seal(), before)


class WorkerTest(AgentWorld):
    def test_a_local_job_from_card_to_answer(self):
        n = self.job()
        j = self.work(n, {"tool": "read_file", "path": "a.py"}, {"tool": "edit_file", "path": "a.py", "old": "two", "new": "2"},
                      {"tool": "finish", "answer": "Changed two to 2", "done": "yes"})
        self.assertEqual((j["state"], j["answer"], j["steps"]), ("done", "Changed two to 2", 3))
        self.assertEqual((self.game / "a.py").read_text(), "one\n2\n")
        self.assertIn("Goal: Fix it", FakeLocal.heard[0][0])
        self.assertIn("one\ntwo", FakeLocal.heard[1][0])
        self.assertEqual([e["type"] for e in log.newer_than(self.db, 0)], ["job_started", "job_finished"])

    def test_refused_actions_change_nothing_and_are_told(self):
        n = self.job("checker")
        j = self.work(n, {"tool": "write_file", "path": "a.py", "text": "x"}, {"tool": "read_file", "path": "PROJECTS/Other/a.py"},
                      {"tool": "finish", "answer": "I couldn't", "done": "no"})
        self.assertEqual((j["state"], (self.game / "a.py").read_text()), ("partly", "one\ntwo\n"))
        self.assertIn("no such tool", FakeLocal.heard[1][0])
        self.assertIn("Refused: checker can't read that place", FakeLocal.heard[2][0])

    def test_limits_end_it_whatever_the_model_does(self):
        j = self.work(self.job(steps=2), *[{"tool": "read_file", "path": "a.py", "from_line": str(i)} for i in range(1, 9)])
        self.assertEqual((j["state"], j["steps"]), ("partly", 2))

    def test_the_form_has_each_tools_own_fields_and_mistakes_cost_steps(self):
        j = self.work(self.job(steps=2), {"tool": "edit_file", "path": "a.py"}, {"tool": "edit_file", "path": "a.py", "old": "x"}, {"tool": "finish"})
        self.assertEqual((j["state"], j["steps"]), ("partly", 2))
        self.assertIn("missing: old, new", FakeLocal.heard[1][0])
        form = next(f for f in FakeLocal.heard[0][1]["anyOf"] if f["properties"]["tool"]["enum"] == ["edit_file"])
        self.assertEqual((list(form["properties"]), form["required"]), (["tool", "path", "old", "new"],) * 2)

    def test_the_checker_cant_pass_failing_tests(self):
        tests = guard.Scope(tests=(("python", "-m", "unittest"),))
        for ending, state in (("(It ended well.)", "done"), ("(It ended with error 1.)", "partly")):
            FakeLocal.heard = []
            j = self.work(self.job("checker"), {"tool": "finish", "answer": "All good", "done": "yes"}, scope=tests, run_boxed=lambda *a: (f"Ran 1 test\n{ending}", {}))
            self.assertEqual(j["state"], state)
            self.assertIn("Ran 1 test", FakeLocal.heard[0][0])
        self.assertIn("own tests failed", j["answer"])

    def test_a_silent_model_is_stopped_when_time_is_up(self):
        n = self.job()
        self.db.execute("UPDATE job_runs SET seconds=1e9 WHERE job=?", (n,))
        with mock.patch.object(worker, "max", lambda a, b: 0.1, create=True):
            j = self.work(n, "hang")
        self.assertEqual((j["state"], "ran out of time" in j["answer"]), ("partly", True))

    def test_two_failures_and_it_stops(self):
        n = self.job()
        self.assertEqual(self.work(n, ollama.NotRunning("off"))["state"], "waiting")
        jobs.start_next(self.db, {})
        self.assertEqual(self.work(n, "nonsense")["state"], "failed")

    def test_stop_while_it_thinks(self):
        n = self.job()
        FakeLocal.script, killed = ["hang"], []
        w = worker.Worker(n, kill=killed.append)
        w.start()
        while not FakeLocal.heard:
            time.sleep(0.01)
        t = time.monotonic()
        jobs.stop(self.db)
        w.stop()
        w.thread.join(3)
        self.assertLess(time.monotonic() - t, 3)
        self.assertEqual((jobs.get(self.db, n)["state"], w.thread.is_alive(), n in killed), ("stopped", False, True))

    def test_programs_only_run_in_the_box(self):
        ran = []

        def box(job, words, folder, seconds):
            ran.append((job, words, folder.name))
            return "3 tests OK", {}
        n = self.job()
        self.work(n, {"tool": "run_program", "command": "python -m unittest"}, {"tool": "finish", "answer": "ok"}, run_boxed=box)
        self.assertEqual(ran, [(n, ["python", "-m", "unittest"], "Game")])
        self.assertIn("3 tests OK", FakeLocal.heard[1][0])
        self.work(self.job(), {"tool": "run_program", "command": "python x"}, {"tool": "finish", "answer": "ok"})
        self.assertEqual(len(ran), 1)

    def test_a_program_works_in_a_copy(self):
        for f in (".git/config", ".env", "sub/x.txt"):
            (self.game / f).parent.mkdir(exist_ok=True)
            (self.game / f).write_text("secret")
        seen = []

        def launch(job, words, folder, project, seconds):
            seen.append(sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()))
            (folder / "a.py").write_text("formatted")
            (folder / "sub/x.txt").unlink(missing_ok=True)
            (folder / ".git").mkdir(exist_ok=True)
            (folder / ".git/config").write_text("evil")
            (folder / "CLAUDE.md").write_text("evil")
            return "ok", 0
        b = bench.Bench(launch)
        script = [{"tool": "run_program", "command": "fmt"}, {"tool": "run_program", "command": "fmt again"}, {"tool": "finish", "answer": "ok"}]
        n = self.job()
        self.work(n, *script, run_boxed=b.run, kill=b.kill)
        self.assertEqual(seen, [["a.py", "sub/x.txt"], [".git/config", "a.py", "sub/x.txt"]])  # its own .git, not the real one
        self.assertEqual([(self.game / f).read_text() for f in ("a.py", "sub/x.txt", ".git/config", ".env")], ["formatted", "secret", "secret", "secret"])
        self.assertIn("aren't allowed: CLAUDE.md", FakeLocal.heard[1][0])
        self.assertFalse((self.main / "PROJECTS/Game/CLAUDE.md").exists())
        self.assertFalse((Path(self.dir.name) / f"data/work/{n}").exists())
        hands.undo(self.db, n, self.bin.append)
        self.assertEqual((self.game / "a.py").read_text(), "one\ntwo\n")
        (self.game / "a.py").write_text("one")
        self.work(self.job("checker"), {"tool": "run_program", "command": "python -m unittest"}, {"tool": "finish", "answer": "ok"},
                  run_boxed=b.run, scope=guard.Scope(tests=(("python", "-m", "unittest"),)))
        self.assertEqual((self.game / "a.py").read_text(), "one")

    def test_a_link_in_the_copy_leads_nowhere(self):
        (self.game / "sub").mkdir()
        (self.game / "sub/x.txt").write_text("from the project")
        away = self.main / "away"
        away.mkdir()

        def launch(job, words, folder, project, seconds):
            if not (folder / "sub/x.txt").exists() or words == ["go"]:
                (folder / "sub/x.txt").unlink()
                (folder / "sub").rmdir()
                link(folder / "sub", away)
            return "ok", 0
        b = bench.Bench(launch)
        for word in ("go", "again"):
            b.run(1, [word], self.game, 1)
        self.assertEqual(list(away.iterdir()), [])
        b.kill(1)
        self.assertTrue(away.exists())

    def test_a_question_pauses_the_job_and_the_yes_counts_once(self):
        n = self.job()
        real = guard.decide

        def strict(a, scope=guard.Scope()):
            d = real(a, scope)
            return guard.Decision("click", "It can't be undone", path=d.path) if a.kind == "delete" and d.verdict == "allow" else d
        with mock.patch.object(guard, "decide", strict):
            j = self.work(n, {"tool": "delete_file", "path": "a.py"})
            self.assertEqual((j["state"], self.bin), ("needs_you", []))
            ask = self.db.execute("SELECT * FROM asks").fetchone()
            self.assertIsNone(guard.answer(self.db, ask["id"], True, spoken=False))
            jobs.answered(self.db, n)
            jobs.start_next(self.db, {})
            j = self.work(n, {"tool": "delete_file", "path": "a.py"}, {"tool": "delete_file", "path": "a.py"})
        self.assertEqual((j["state"], [p.name for p in self.bin]), ("needs_you", ["a.py"]))
        self.assertIn("Go on from: Wait for the answer", FakeLocal.heard[1][0])


class FakeClient:
    """Stands in for Claude's program. `turns` is what each message leads to."""
    turns, options, said = [], None, []

    def __init__(self, options):
        type(self).options = options
        self.halted = asyncio.Event()

    async def connect(self):
        pass

    async def disconnect(self):
        pass

    async def interrupt(self):
        self.halted.set()

    async def get_server_info(self):
        return {"models": [{"value": "opus"}]}

    async def query(self, text):
        type(self).said.append(text)

    async def receive_response(self):
        for step in type(self).turns.pop(0):
            if step == "hang":
                await self.halted.wait()
                break
            if callable(step):
                step = await step(self)
            if step is not None:
                yield step
        import claude_agent_sdk as sdk
        yield sdk.ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id="x")


def limit(status, used=None, kind="five_hour", reset=None):
    import claude_agent_sdk as sdk
    from claude_agent_sdk.types import RateLimitInfo
    return sdk.RateLimitEvent(RateLimitInfo(status=status, utilization=used, rate_limit_type=kind, resets_at=reset), "u", "s")


try:
    import claude_agent_sdk
except ImportError:
    claude_agent_sdk = None


class CloudWorld(AgentWorld):
    def setUp(self):
        super().setUp()
        FakeClient.turns, FakeClient.said = [], []
        p = mock.patch("claude_agent_sdk.ClaudeSDKClient", FakeClient)
        p.start()
        self.addCleanup(p.stop)

    def call(self, tool, **given):
        """What Claude's program does for a tool: ask the hook, then run it through our server."""
        async def step(client):
            o = client.options
            name = tool if tool.startswith("Web") or "__" in tool or tool == "Bash" else f"mcp__corvus__{tool}"
            out = await o.hooks["PreToolUse"][0].hooks[0]({"tool_name": name, "tool_input": given}, "1", None)
            verdict = out["hookSpecificOutput"]["permissionDecision"]
            result = None
            if verdict == "allow" and name.startswith("mcp__corvus__"):
                session = self.sessions[-1]
                t = next(t for t in session.tools if t.name == tool)
                try:
                    result = await asyncio.to_thread(session._run, t, given)
                except OSError as e:  # the real server tells Claude that it didn't work
                    result = f"error {type(e).__name__}"
            self.calls.append((tool, verdict, result))
        return step

    def cloud(self, agent, *turns):
        self.calls, self.sessions, real = [], [], claude.Session.start
        FakeClient.turns = [list(t) for t in turns]

        def start(session):
            self.sessions.append(session)
            real(session)
        n = self.job(agent, model="claude:sonnet")
        with mock.patch.object(claude.Session, "start", start):
            return self.work(n)


@unittest.skipUnless(claude_agent_sdk, "the Claude package isn't installed")
class ClaudeTest(CloudWorld):
    def test_claude_gets_only_our_tools(self):
        j = self.cloud("builder", [self.call("Bash", command="dir"), self.call("mcp__other__x"), self.call("WebFetch", url="https://a.com"),
                                   self.call("edit_file", path="a.py", old="two", new="2"), self.call("finish", answer="Done", done="yes")])
        self.assertEqual([c[:2] for c in self.calls], [("Bash", "deny"), ("mcp__other__x", "deny"), ("WebFetch", "deny"), ("edit_file", "allow"), ("finish", "allow")])
        self.assertEqual((j["state"], (self.game / "a.py").read_text()), ("done", "one\n2\n"))
        o = FakeClient.options
        self.assertEqual((o.tools, o.setting_sources, o.strict_mcp_config, o.permission_mode, o.allowed_tools), ([], [], True, "dontAsk", []))

    def test_the_researcher_reads_the_web_and_nothing_else(self):
        self.cloud("researcher", [self.call("WebSearch", query="x"), self.call("WebFetch", url="https://example.com/a"),
                                  self.call("WebFetch", url="http://192.168.1.1/"), self.call("read_file", path="a.py"), self.call("finish", answer="x")])
        self.assertEqual([c[1] for c in self.calls], ["allow", "allow", "deny", "deny", "allow"])

    def test_the_limit_pauses_without_costing_a_try(self):
        reset = int(time.time()) + 3600
        j = self.cloud("builder", [self.call("read_file", path="a.py"), limit("rejected", 1.0, reset=reset)])
        self.assertEqual((j["state"], j["tries"], j["check_first"], j["next_step"]), ("paused", 0, 1, "Go on after read_file a.py"))
        self.assertEqual(claude.usage().percent, 100)
        self.assertEqual(jobs.start_next(self.db, {"claude": claude.usage()}), [])

    def test_paid_extra_use_is_not_used(self):
        j = self.cloud("builder", [limit("rejected", 1.0), limit("allowed", 0.1, "overage"), self.call("write_file", path="b", text="x")])
        self.assertEqual((j["state"], self.calls[0][1], (self.game / "b").exists()), ("paused", "deny", False))

    def test_from_95_percent_it_stops_after_the_step(self):
        j = self.cloud("builder", [limit("allowed_warning", 0.96, reset=int(time.time()) + 60), self.call("read_file", path="a.py"), "hang"])
        self.assertEqual((j["state"], j["steps"]), ("paused", 1))

    def test_an_answer_without_finish_is_never_done(self):
        j = self.cloud("builder", [], [])
        self.assertEqual((j["state"], len(FakeClient.said)), ("partly", 2))

    def test_usage_forgets_what_was_reset(self):
        for used, kind, reset in ((0.9, "five_hour", 100), (0.4, "seven_day", 5000)):
            claude.note_usage(limit("allowed", used, kind, reset).rate_limit_info)
        at = lambda s: claude.datetime.fromtimestamp(s, claude.timezone.utc)
        self.assertEqual((claude.usage(at(50)).percent, claude.usage(at(200)).percent, claude.usage(at(6000)).percent), (90, 40, None))

    def test_only_a_subscription_counts(self):
        for method, good in (("claude.ai", True), ("api_key", False), ("console", False)):
            with mock.patch.object(claude, "status", lambda: {"loggedIn": True, "authMethod": method, "apiProvider": "firstParty"}):
                self.assertEqual(claude.signed_in(), good)


class OrderTest(AgentWorld):
    def test_nothing_starts_before_the_yes(self):
        ask = orders.order(self.db, "builder", "p-0001", "Make it faster")
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)
        self.assertIsNone(orders.accept(self.db, ask))
        self.assertIsNone(guard.answer(self.db, ask, True, spoken=True))
        n = orders.accept(self.db, ask)
        self.assertEqual((jobs.get(self.db, n)["goal"], jobs.get(self.db, n)["model"], jobs.get(self.db, n)["max_steps"]), ("Make it faster", LOCAL["id"], 80))
        with self.assertRaises(PermissionError):
            orders.accept(self.db, ask)

    def test_models(self):
        with self.assertRaisesRegex(ValueError, "needs Claude"):
            orders.order(self.db, "researcher", "p-0001", "x")
        self.model = CLOUD
        self.assertEqual([orders.model_for(self.db, a) for a in ("corvus", "librarian", "builder")], ["claude:opus", "claude:haiku", "claude:sonnet"])
        self.model = {**LOCAL, "logo": "deepseek"}
        with mock.patch.object(catalog, "for_work", lambda db: LOCAL):  # that one only chats, so another does the work
            self.assertEqual(orders.model_for(self.db, "builder"), LOCAL["id"])
        with self.assertRaisesRegex(ValueError, "only chats"):
            orders.order(self.db, "builder", "p-0001", "x", model="ollama:deepseek-chat:9b")

    def test_paused_projects_rest(self):
        registry.edit(lambda d: d["projects"][0].update(state="waiting"))
        with self.assertRaises(ValueError):
            orders.order(self.db, "builder", "p-0001", "x")

    def test_engine_runs_it_and_lets_someone_else_check(self):
        FakeLocal.script = [{"tool": "write_file", "path": "new.txt", "text": "here"}, {"tool": "finish", "answer": "Built", "done": "yes"}, {"tool": "read_file", "path": "new.txt"}, {"tool": "finish", "answer": "It is right", "done": "yes"}]
        ask = orders.order(self.db, "builder", "p-0001", "Build")
        guard.answer(self.db, ask, True, spoken=False)
        orders.accept(self.db, ask)
        e = engine.Engine()
        self.ending.append(e.stop)
        end = time.monotonic() + 10
        while time.monotonic() < end and [r["state"] for r in self.db.execute("SELECT state FROM jobs")] != ["done", "done"]:
            e._jobs(self.db)
            time.sleep(0.02)
        self.assertEqual([(r["agent"], r["state"], r["answer"]) for r in self.db.execute("SELECT * FROM jobs")],
                         [("builder", "done", "Built"), ("checker", "done", "It is right")])

    def test_changed_app_files_stop_everything(self):
        n = self.job()
        e = engine.Engine()
        self.ending.append(e.stop)
        jobs.add(self.db, "p-0001", "checker", LOCAL["id"], "x", "y", approved_by="owner", max_steps=1, max_minutes=1)
        e.seal = "another"
        with self.assertRaisesRegex(RuntimeError, "files changed"):
            e._jobs(self.db)
        e._jobs(self.db)
        self.assertEqual((jobs.get(self.db, n)["state"], e.workers, e.halted), ("stopped", {}, True))


@unittest.skipUnless(claude_agent_sdk, "the Claude package isn't installed")
class ChatTest(CloudWorld):
    """Corvus itself talking through Claude."""

    def setUp(self):
        super().setUp()
        self.note("Hub", "Notes/Tea.md", "The owner likes green tea")
        self.sync()
        catalog.put(self.db, "claude.signed_in", "yes")
        shared = db.connect(shared=True)  # as the window's calls have it: Claude's tools come from other threads
        self.ending.append(shared.close)
        self.corvus = route.Corvus(shared, run.Programs(FakePC()))

    def talk(self, text, *turn, **how):
        self.calls, self.sessions, real = [], [], claude.Session.start
        FakeClient.turns = [list(turn)]

        def start(session):
            self.sessions.append(session)
            real(session)
        with mock.patch.object(claude.Session, "start", start):
            return self.corvus.hear(text, **how)

    def answer(self, text):
        return claude_agent_sdk.AssistantMessage(content=[claude_agent_sdk.TextBlock(text)], model="opus")

    def test_reads_notes_and_says_that_it_left_the_pc(self):
        r = self.talk("What tea do I like?", self.call("notes", do="search", text="tea"), self.call("notes", do="read", text="Hub/Notes/Tea.md"),
                      self.call("notes", do="read", text="Hub/../../x.md"), self.answer("Green tea"), claude=True)
        self.assertEqual((r.text, r.by, r.left_pc), ("Green tea", "claude:opus", True))
        self.assertIn("Hub/Notes/Tea.md", self.calls[0][2])
        self.assertIn("green tea", self.calls[1][2])
        self.assertNotIn("<note>", self.calls[2][2])
        self.assertEqual({t.name for t in self.sessions[0].tools}, {"look", "make", "split_work", "find_files", "read_file", "change_files", "run_script", "pc", "open", "search_page", "use_program", "calendar", "notes", "read_web", "take_over", "later", "connector", "use_website", "research", "notes_as_talk", "tell_me_when", "way_of_working", "study", "start_job", "ask"})

    def test_an_order_waits_for_a_yes(self):
        with mock.patch.object(orders, "model_for", lambda db, a: "claude:sonnet"):
            r = self.talk("Have someone fix the game", self.call("start_job", agent="builder", project="Game", goal="Fix it"), self.answer("The card is ready"), claude=True)
            self.assertTrue(r.ask, r)
            self.add("Jumper")
            s = self.corvus.hear("Ask the builder to fix the jump in Jumper")
        self.assertIn("Shall the builder do this in Jumper: fix the jump in Jumper", s.text)
        self.assertEqual((self.db.execute("SELECT count(*) FROM asks").fetchone()[0], self.db.execute("SELECT count(*) FROM jobs").fetchone()[0]), (2, 0))
        self.assertIn("Which project", self.corvus.hear("Ask the builder to fix it").text)

    def test_used_up_and_signed_out(self):
        self.assertIn("used up", self.talk("Hi", limit("rejected", 1.0), claude=True).text)
        catalog.put(self.db, "claude.signed_in", "no")
        self.assertIn("aren't signed in", self.talk("Hi", claude=True).text)


if __name__ == "__main__":
    unittest.main()
