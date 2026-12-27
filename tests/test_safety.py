"""The mistakes that apps written with AI often have can't come in by accident. The research behind it is in the public SECURITY.md."""
import re
import unittest
from pathlib import Path
from types import SimpleNamespace as Named
from unittest import mock

from models import ollama
from tools import safety

ROOT = Path(__file__).resolve().parent.parent
OURS = [f for d in ("core", "apps", "models", "sources", "ui", "voice") for f in (ROOT / d).rglob("*.py")] + [ROOT / "app.py", ROOT / "keeper.py"]


class SafetyTest(unittest.TestCase):
    def test_no_dangerous_calls(self):
        bad = {"a command through a shell": r"shell\s*=\s*True|os\.system\(|os\.popen\(", "text that is run": r"(?<![\w.\"'])(?:eval|exec)\(", "data that can run": r"\bpickle\.loads?\(|yaml\.load\([^)]*(?:Unsafe|Full)?Loader=yaml\.(?:Unsafe|Full)",
               "certificates that aren't checked": r"verify\s*=\s*False|_create_unverified_context|CERT_NONE", "a door to other devices": r"0\.0\.0\.0|HTTPServer\(|uvicorn\.run|http_server\s*=\s*True"}
        for f in OURS:
            text = f.read_text(encoding="utf-8")
            for what, sign in bad.items():
                self.assertIsNone(re.search(sign, text), f"{f.name}: {what}")

    def test_the_pages_load_nothing_from_outside(self):
        for f in [ROOT / "ui/index.html", *(ROOT / "ui/page").rglob("*.html")]:
            policy = re.search(r'Content-Security-Policy" content="([^"]+)"', f.read_text(encoding="utf-8"))
            self.assertTrue(policy and "default-src 'none'" in policy[1] and "http" not in policy[1] and "*" not in policy[1], f.name)

    def test_no_keys_and_every_library_has_a_checksum(self):
        self.assertEqual(safety.unlocked(), [])
        for f in OURS:
            self.assertIsNone(safety.KEYS.search(f.read_text(encoding="utf-8")), f.name)
        for key in ("sk-ant-" + "a1" * 20, "ghp_" + "a1" * 18, "-" * 5 + "BEGIN " + "PRIVATE KEY-----"):
            self.assertTrue(safety.KEYS.search(f"x = '{key}'"))

    def test_an_open_ollama_is_seen(self):
        for address, seen in (("0.0.0.0", True), ("::", True), ("192.168.1.20", True), ("127.0.0.1", False), ("::1", False)):
            line = Named(status="LISTEN", laddr=Named(ip=address, port=11434))
            with mock.patch("psutil.net_connections", lambda kind: [line]):
                self.assertEqual(ollama.open_to_others(), seen, address)
