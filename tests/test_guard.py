import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GUARD = Path(__file__).resolve().parents[1] / "scripts/comb_guard.py"


class GuardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name) / "ledger"
        self.assertEqual(self.call("init", "--cents", "10", "--seconds", "30", "--calls", "2"), 0)

    def call(self, *args):
        return subprocess.run([sys.executable, GUARD, self.state, *args], capture_output=True).returncode

    def work(self, reserve, code="pass"):
        return self.call("run", "--reserve", str(reserve), "--seconds", "1", "--label", "test", "--", sys.executable, "-c", code)

    def test_budget_and_resume(self):
        self.assertEqual(self.work(7), 0)
        self.assertNotEqual(self.work(4), 0)
        self.assertEqual(self.work(3), 0)
        self.assertNotEqual(self.work(0), 0)
        self.assertEqual(json.loads(self.state.read_text())["remaining_cents"], 0)

    def test_timeout(self):
        self.assertEqual(self.work(3, "import time; time.sleep(10)"), 124)
        self.assertEqual(json.loads(self.state.read_text())["remaining_cents"], 7)

    def test_global_deadline(self):
        state = json.loads(self.state.read_text())
        state["deadline"] = 1
        self.state.write_text(json.dumps(state))
        self.assertNotEqual(self.work(0), 0)

    def test_cannot_reinitialize(self):
        self.assertNotEqual(self.call("init", "--cents", "99", "--seconds", "30", "--calls", "20"), 0)
