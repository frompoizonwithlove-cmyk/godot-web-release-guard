import os
from pathlib import Path
import tempfile
import unittest
import subprocess
import sys
import json
from xml.etree import ElementTree as ET

from release_guard import run_scenario, validate_steps

BROWSER = os.environ.get("RELEASE_GUARD_BROWSER")
ROOT = Path(__file__).resolve().parents[1]

class DiagnosticTests(unittest.TestCase):
    def test_missing_browser_is_setup_error_and_no_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);build=root/"v1";build.mkdir()
            (build/"index.html").write_text("<script>window.__releaseGuard={snapshot:()=>({ready:true}),targets:()=>({})}</script>")
            scenario=root/"scenario.json";scenario.write_text(json.dumps({"builds":{"v1":"v1"},"steps":[{"load":"v1"},{"expect":{"ready":True}}]}))
            r=subprocess.run([sys.executable,str(ROOT/"release_guard.py"),"--scenario",str(scenario),"--output",str(root/"out"),"--chromium",str(root/"not-found")],capture_output=True,text=True,timeout=30)
            self.assertEqual(r.returncode,2,r.stdout+r.stderr)
            self.assertFalse((root/"out").exists())

    def test_control_character_target_rejected_before_browser(self):
        with self.assertRaises(ValueError):
            validate_steps([{"load":"v1"},{"click":"a\x01"},{"expect":{"ready":True}}],{"v1"})

    def test_xml_safe_message_preserves_readable_control_marker(self):
        from release_guard import xml_safe
        invalid="first\x01second\ud800third"
        value=xml_safe(invalid)
        root=ET.Element("failure",message=value);root.text=value
        parsed=ET.fromstring(ET.tostring(root,encoding="utf-8"))
        self.assertIn("first",parsed.text)
        self.assertIn("\\u0001",parsed.text)
        self.assertIn("\\ud800",parsed.text)

@unittest.skipUnless(BROWSER,"requires Chromium")
class BrowserDiagnosticTests(unittest.TestCase):
    def test_final_observation_failure_is_attributed_to_build_and_phase(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);build=root/"v1";build.mkdir()
            (build/"index.html").write_text('''<!doctype html><button id="collect">Collect</button><script>
            let count=0; const b=document.querySelector("button");
            b.onclick=()=>{count++;setTimeout(()=>console.error("synthetic late diagnostic"),180)};
            window.__releaseGuard={snapshot:()=>({count}),targets:()=>{const r=b.getBoundingClientRect();return {collect:[r.x+r.width/2,r.y+r.height/2]}}};
            </script>''')
            out=root/"out"
            r=run_scenario({"v1":build},[{"load":"v1"},{"click":"collect"},{"expect":{"count":1}}],out,BROWSER)
            self.assertFalse(r["passed"],r)
            self.assertTrue(all(step["passed"] for step in r["steps"]))
            self.assertEqual(r["failure_category"],"runtime")
            self.assertEqual(r["failure_phase"],"final_observation")
            self.assertEqual(r["failure_build"],"v1")
            h=(out/"report.html").read_text()
            self.assertIn("final observation",h)
            self.assertIn("synthetic late diagnostic",h)
            ET.parse(out/"junit.xml")
