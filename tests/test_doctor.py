import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BROWSER=os.environ.get('RELEASE_GUARD_BROWSER')
ROOT=Path(__file__).resolve().parents[1]

class DoctorTests(unittest.TestCase):
    def test_missing_browser_doctor_returns_setup_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            result=subprocess.run([sys.executable,str(ROOT/'release_guard.py'),'--doctor','--chromium',str(root/'missing')],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,2)
            self.assertIn('Doctor',result.stdout)
            self.assertIn('Chromium',result.stdout)

    @unittest.skipUnless(BROWSER,'requires Chromium')
    def test_doctor_checks_real_restart_and_optionally_keeps_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'diagnostic'
            result=subprocess.run([sys.executable,str(ROOT/'release_guard.py'),'--doctor','--chromium',BROWSER,'--output',str(out),'--timeout-ms','2000'],capture_output=True,text=True,timeout=40)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('Doctor PASS',result.stdout)
            report=json.loads((out/'report.json').read_text(encoding='utf-8'))
            self.assertTrue(report['passed'])
            self.assertEqual(len(report['steps']),6)
            self.assertFalse(report['blocked_requests'])
            self.assertTrue((out/'report.html').is_file())
