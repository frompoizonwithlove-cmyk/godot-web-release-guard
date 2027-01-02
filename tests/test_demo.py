"""Real browser demo must distinguish a working migration from regression."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BROWSER = os.environ.get("RELEASE_GUARD_BROWSER")


class DemoTests(unittest.TestCase):
    @unittest.skipUnless(BROWSER, "requires Chromium")
    def test_demo_requires_healthy_migration_and_semantic_negative_control(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "demo"
            cmd = [sys.executable, str(ROOT / "release_guard.py"), "--demo",
                   "--output", str(out), "--chromium", BROWSER, "--timeout-ms", "1200",
                   "--settle-ms", "100"]
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            healthy = json.loads((out / "healthy" / "report.json").read_text())
            broken = json.loads((out / "known-broken" / "report.json").read_text())
            self.assertTrue(healthy["passed"])
            self.assertTrue(healthy["strict_migration"])

            self.assertEqual(healthy["steps"][-1]["operation"], "expect")
            self.assertFalse(broken["passed"])
            self.assertEqual(broken["failure_category"], "assertion")
            self.assertEqual(broken["failure_build"], "v2")
            self.assertEqual(broken["steps"][-1]["n"], 8)
            self.assertIn({"path": "/saved_schema", "kind": "value_mismatch", "expected": 2,
                           "actual": 1, "expected_type": "number", "actual_type": "number"},
                          broken["steps"][-1]["differences"])
            self.assertFalse(broken["console_errors"] or broken["blocked_requests"] or broken["lifecycle_errors"])
            self.assertTrue(json.loads((out / "demo.json").read_text())["passed"])
            self.assertIn("known-broken/report.html", (out / "index.html").read_text())
            before = (out / "demo.json").read_bytes()
            again = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            self.assertEqual(again.returncode, 2)
            self.assertEqual((out / "demo.json").read_bytes(), before)
