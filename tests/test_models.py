import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core import db
from models import catalog, ollama


class FakeOllama(BaseHTTPRequestHandler):
    models = {}
    cut = False
    asked = []

    def log_message(self, *a):
        pass

    def reply(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        self.reply({"models": [{"name": n, "size": s, "digest": n.removeprefix("hf.co/long/")} for n, (s, _) in self.models.items()] if self.path == "/api/tags" else []})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.asked.append((self.path, body))
        if self.path == "/api/show":
            return self.reply({"capabilities": self.models[body["model"]][1]})
        if self.path == "/api/generate":
            return self.reply({"done": True})
        self.send_response(200)
        self.end_headers()
        for w in ("One ", "two ", "three"):
            self.wfile.write(json.dumps({"message": {"content": w}, "done": False}).encode() + b"\n")
        if not self.cut:
            self.wfile.write(b'{"message":{"content":""},"done":true}\n')


class ModelTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        self.server.handle_error = lambda *a: None  # a stopped answer closes the line early
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url, ollama.URL = ollama.URL, f"http://127.0.0.1:{self.server.server_port}"
        FakeOllama.cut, FakeOllama.asked = False, []
        FakeOllama.models = {"qwen3.5:9b": (6_600_000_000, ["completion", "tools", "thinking"]),
                             "qwen3.8:27b": (17_000_000_000, ["completion"]),
                             "deepseek-chat:9b": (7_300_000_000, ["completion"]),
                             "hf.co/long/strange": (1_000_000_000, ["completion"]),
                             "strange": (1_000_000_000, ["completion"]),
                             "search-numbers": (1_000_000, ["embedding"])}
        self.dir = tempfile.TemporaryDirectory()
        self.db = db.connect(Path(self.dir.name) / "t.db")
        catalog.put(self.db, "graphics_gb", "12")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        ollama.URL = self.url
        self.db.close()
        self.dir.cleanup()

    def test_list(self):
        models = {m["name"]: m for m in catalog.everything(self.db)["models"] if m["where"] == "local"}
        self.assertEqual(set(models), {"qwen3.5:9b", "qwen3.8:27b", "deepseek-chat:9b", "strange"})
        self.assertEqual([models["deepseek-chat:9b"]["logo"], models["strange"]["logo"]], ["deepseek", "other"])
        self.assertEqual([models["qwen3.5:9b"]["fits"], models["qwen3.8:27b"]["fits"]], [True, False])

    def test_each_logo_remembers_its_model(self):
        self.assertEqual(catalog.choose_logo(self.db, "qwen")["name"], "qwen3.5:9b")
        catalog.choose(self.db, "ollama:qwen3.8:27b")
        catalog.choose_logo(self.db, "deepseek")
        self.assertEqual(catalog.choose_logo(self.db, "qwen")["name"], "qwen3.8:27b")

    def test_a_removed_model_is_never_swapped(self):
        catalog.choose(self.db, "ollama:strange")
        del FakeOllama.models["strange"], FakeOllama.models["hf.co/long/strange"]
        with self.assertRaisesRegex(catalog.NotAvailable, "isn't here any more.*instead"):
            catalog.current(self.db)
        self.assertEqual(catalog.get(self.db, "model.chosen"), "ollama:strange")

    def test_first_start(self):
        with self.assertRaisesRegex(catalog.NotAvailable, "No model is chosen"):
            catalog.current(self.db)
        FakeOllama.models["gemma4:12b"] = (8_000_000_000, ["completion"])
        self.assertEqual([catalog.current(self.db)["name"], catalog.everything(self.db)["chosen"]], ["gemma4:12b", catalog.STANDARD])
        catalog.choose(self.db, "ollama:qwen3.5:9b")
        self.assertEqual(catalog.current(self.db)["name"], "qwen3.5:9b")

    def test_waking_up(self):
        self.assertIsNone(catalog.wake(self.db))
        catalog.choose(self.db, "ollama:qwen3.5:9b")
        FakeOllama.asked.clear()
        self.assertEqual(catalog.wake(self.db), "qwen3.5:9b")
        self.assertIn("/api/generate", [a for a, _ in FakeOllama.asked])

    def test_claude_waits_for_sign_in(self):
        with self.assertRaisesRegex(catalog.NotAvailable, "Not signed in"):
            catalog.choose(self.db, "claude:opus")
        catalog.put(self.db, "claude.signed_in", "yes")
        self.assertEqual(catalog.choose(self.db, "claude:opus")["name"], "opus")

    def test_ollama_is_off(self):
        ollama.URL = "http://127.0.0.1:9"
        self.assertEqual(catalog.everything(self.db)["problems"], ["Ollama isn't answering on this PC"])

    def test_talk_stop_and_cut_off(self):
        s = ollama.Session("qwen3.5:9b", "Be short.")
        s.start()
        self.assertEqual("".join(s.send("Count")), "One two three")
        self.assertIs(FakeOllama.asked[-1][1]["think"], False)
        self.assertEqual(len(s.messages), 3)
        answer = s.send("Again")
        next(answer)
        s.stop()
        self.assertEqual(list(answer), [])
        FakeOllama.cut = True
        with self.assertRaisesRegex(RuntimeError, "cut off"):
            list(s.send("Again"))
        self.assertEqual(len(s.messages), 3)


if __name__ == "__main__":
    unittest.main()
