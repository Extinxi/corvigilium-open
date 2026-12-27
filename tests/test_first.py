"""The owner's talk goes before work in the background, also when Ollama hasn't said a word yet."""
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from models import ollama

WORD = json.dumps({"message": {"content": "hello"}, "done": True}).encode() + b"\n"


class Slow(BaseHTTPRequestHandler):
    asked, hold = [], threading.Event()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        who = body["messages"][-1]["content"]
        self.asked.append(who)
        if who == "work" and not self.hold.is_set():
            self.hold.wait(5)
        try:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(WORD)
        except OSError:
            pass  # nobody listens any more

    def log_message(self, *a): pass


class FirstTest(unittest.TestCase):
    def setUp(self):
        Slow.asked, Slow.hold = [], threading.Event()
        server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(Slow.hold.set)
        p = mock.patch.object(ollama, "URL", f"http://127.0.0.1:{server.server_port}")
        p.start()
        self.addCleanup(p.stop)
        self.got, self.session = [], ollama.Session("m")

    def work(self, how):
        def run():
            ollama.behind(True)
            self.got.append(how())
        t = threading.Thread(target=run, daemon=True)
        t.start()
        end = time.monotonic() + 3
        while "work" not in Slow.asked and time.monotonic() < end:
            time.sleep(0.01)
        return t

    def cut_and_again(self, how, want):
        t = self.work(how)
        begun = time.monotonic()
        with ollama.first():
            self.assertEqual("".join(ollama.Session("m").send("talk")), "hello")
            self.assertLess(time.monotonic() - begun, 1)
            time.sleep(0.3)
            self.assertEqual(Slow.asked, ["work", "talk"])  # it waits until the talk is over
            self.assertEqual(self.got, [])
            Slow.hold.set()
        t.join(3)
        self.assertEqual((Slow.asked, self.got), (["work", "talk", "work"], [want]))
        self.assertEqual(len(self.session.messages), 2)  # remembered once

    def test_an_answer_steps_aside(self):
        self.cut_and_again(lambda: "".join(self.session.send("work")), "hello")

    def test_a_step_with_tools_steps_aside(self):
        self.cut_and_again(lambda: self.session.act({"role": "user", "content": "work"}, []), ("hello", []))

    def test_stop_works_while_it_waits(self):
        with ollama.first():
            t = threading.Thread(target=lambda: (ollama.behind(True), self.got.append(self.session.act({"role": "user", "content": "work"}, []))), daemon=True)
            t.start()
            time.sleep(0.1)
            self.session.stop()
            t.join(1)
        self.assertEqual((self.got, Slow.asked), ([("", [])], []))

    def test_a_real_fault_is_still_a_fault(self):
        ollama.behind(True)
        self.addCleanup(ollama.behind, False)
        with mock.patch.object(ollama, "URL", "http://127.0.0.1:9"), self.assertRaises(ollama.NotRunning):
            list(self.session.send("work"))


if __name__ == "__main__":
    unittest.main()
