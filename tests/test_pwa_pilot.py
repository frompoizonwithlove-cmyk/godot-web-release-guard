"""Contract: real browser restart, offline cache and intentional stale update."""
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BROWSER=os.environ.get("RELEASE_GUARD_BROWSER")


class PwaPilotTests(unittest.TestCase):
    def test_pilot_entry_exists_and_exposes_only_synthetic_mode(self):
        run=subprocess.run([sys.executable,str(ROOT/"tools/pwa_pilot.py"),"--help"],capture_output=True,text=True,timeout=10)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertIn("synthetic",run.stdout.lower())
        self.assertNotIn("--url",run.stdout)

    @unittest.skipUnless(BROWSER,"requires Chromium")
    def test_pwa_positive_and_stale_negative(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"pilot"
            run=subprocess.run([sys.executable,str(ROOT/"tools/pwa_pilot.py"),"--output",str(output),"--chromium",BROWSER],capture_output=True,text=True,timeout=180)
            evidence=os.environ.get("RELEASE_GUARD_PWA_EVIDENCE")
            if evidence and output.exists():
                shutil.copytree(output,evidence)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            report=json.loads((output/"report.json").read_text())
            self.assertTrue(report["passed"])
            for name,expected in (("healthy","pass"),("stale","stale_build")):
                case=report["cases"][name]
                self.assertEqual(case["outcome"],expected)
                events={e["stage"]:e for e in case["timeline"]}
                self.assertEqual(events["saved_online"]["coins"],1)
                self.assertEqual(events["reopened_offline_v1"]["running_build"],1)
                self.assertEqual(events["reopened_offline_v1"]["network_mode"],"offline")
                self.assertTrue(events["reopened_offline_v1"]["navigation_from_worker"])
                self.assertEqual(events["reopened_offline_v1"]["offline_origin_responses"],0)
                self.assertTrue(events["reopened_offline_v1"]["uncached_probe_failed"])
                self.assertEqual(events["update_waiting"]["active_worker"],1)
                self.assertEqual(events["update_waiting"]["waiting_worker"],2)
                self.assertEqual(events["update_waiting"]["served_build"],2)
                self.assertEqual(events["activated_v2"]["active_worker"],2)
                self.assertIsNone(events["activated_v2"]["waiting_worker"])
                self.assertEqual(events["activated_v2"]["controller"],2)
                self.assertEqual(events["reopened_offline_v2"]["active_worker"],2)
                self.assertEqual(events["reopened_offline_v2"]["coins"],1)
                self.assertEqual(events["reopened_offline_v2"]["network_mode"],"offline")
                self.assertTrue(events["reopened_offline_v2"]["navigation_from_worker"])
                self.assertEqual(events["reopened_offline_v2"]["offline_origin_responses"],0)
                self.assertTrue(events["reopened_offline_v2"]["uncached_probe_failed"])
                self.assertEqual(events["reopened_offline_v2"]["running_build"],2 if name=="healthy" else 1)
                self.assertEqual(events["reopened_offline_v2"]["saved_schema"],2 if name=="healthy" else 1)
                self.assertEqual(events["reopened_offline_v2"]["served_build"],2)
            self.assertTrue((output/"index.html").is_file())
