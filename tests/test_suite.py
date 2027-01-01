"""Independent multi-version release matrix checks."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
BROWSER = os.environ.get("RELEASE_GUARD_BROWSER")


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def run_cli(root, *extra):
    return subprocess.run([sys.executable, str(ROOT / "release_guard.py"), "--suite", str(root / "suite.json"),
                           "--output", str(root / "out"), *extra], capture_output=True, text=True, timeout=120)


class SuiteInputTests(unittest.TestCase):
    def test_reject_casefold_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            write_json(root / "suite.json", {"cases": [{"id":"One","scenario":"one.json"}, {"id":"one","scenario":"one.json"}]})
            result = run_cli(root)
            self.assertEqual(result.returncode, 2)
            self.assertIn("unique case", result.stdout.lower())
            self.assertFalse((root / "out").exists())

    def test_reject_scenario_outside_suite_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "suite"
            root.mkdir()
            write_json(root.parent / "outside.json", {"builds":{"v":"."},"steps":[{"load":"v"},{"expect":{"coin":0}}]})
            write_json(root / "suite.json", {"cases":[{"id":"escape","scenario":"../outside.json"}]})
            result = run_cli(root)
            self.assertEqual(result.returncode, 2)
            self.assertIn("suite directory", result.stdout.lower())
            self.assertFalse((root / "out").exists())

    def test_refuse_matrix_output_inside_a_served_build(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            build = root / "build"
            build.mkdir()
            write_json(root / "scenario.json", {"builds":{"v":"build"},"steps":[{"load":"v"},{"expect":{"coin":0}}]})
            write_json(root / "suite.json", {"cases":[{"id":"guarded","scenario":"scenario.json"}]})
            result = subprocess.run([sys.executable,str(ROOT/"release_guard.py"),"--suite",str(root/"suite.json"),"--output",str(build/"report")],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode, 2)
            self.assertIn("outside every served build",result.stdout.lower())
            self.assertEqual(list(build.iterdir()),[])


@unittest.skipUnless(BROWSER, "set RELEASE_GUARD_BROWSER for real browser tests")
class SuiteBrowserTests(unittest.TestCase):
    def test_matrix_checks_every_case_with_fresh_profiles_and_retains_reports(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name, version, bad in [("v1",1,False),("v2",2,False),("v3",3,False),("v3-broken",3,True)]:
                b = root / name
                b.mkdir()
                reset = "localStorage.removeItem('coins');" if bad else ""
                (b / "index.html").write_text('<button id="b">Collect</button><script>'+reset+
                    'const b=document.querySelector("#b");b.onclick=()=>localStorage.setItem("coins",1);'
                    'window.__releaseGuard={snapshot:()=>({version:'+str(version)+',coins:Number(localStorage.getItem("coins")||0)}),'
                    'targets:()=>{const r=b.getBoundingClientRect();return {collect:[r.x+r.width/2,r.y+r.height/2]}}};</script>', encoding="utf-8")
            cases = []
            for case_id, builds in [("broken",["v1","v3-broken"]),("fresh",["v3"]),("direct-old",["v1","v3"]),
                                     ("direct-recent",["v2","v3"]),("sequential",["v1","v2","v3"])]:
                def expected(build, coins):
                    return {"version":int(build[1]),"coins":coins}
                steps = [{"load":builds[0]},{"expect":expected(builds[0],0)},{"click":"collect"},{"expect":expected(builds[0],1)}]
                for build in builds[1:]:
                    steps.extend([{"load":build},{"expect_stable":{"fields":expected(build,1),"ms":100}}])
                steps.extend([{"restart":True},{"expect":expected(builds[-1],1)}])
                write_json(root / f"{case_id}.json", {"builds":{b:b for b in builds},"steps":steps})
                cases.append({"id":case_id,"scenario":f"{case_id}.json","strict_migration":len(builds)>1})
            write_json(root / "suite.json", {"cases":cases})
            result = run_cli(root,"--chromium",BROWSER,"--timeout-ms","1200","--settle-ms","100")
            self.assertEqual(result.returncode,1,result.stdout+result.stderr)
            out = root / "out"
            report = json.loads((out / "report.json").read_text())
            self.assertEqual([x["id"] for x in report["cases"]],[x["id"] for x in cases])
            self.assertEqual([x["status"] for x in report["cases"]],["fail","pass","pass","pass","pass"])
            for case in report["cases"]:
                case_report = json.loads((out / case["report_dir"] / "report.json").read_text())
                self.assertEqual(case_report["passed"],case["status"]=="pass")
                self.assertTrue((out / case["report_dir"] / "report.html").is_file())
            self.assertIn('case-broken/report.html',(out / "report.html").read_text())
            suite = ET.parse(out / "junit.xml").getroot()
            self.assertEqual(suite.get("tests"),"5")
            self.assertEqual(suite.get("failures"),"1")
            again=run_cli(root,"--chromium",BROWSER)
            self.assertEqual(again.returncode,2)
            self.assertEqual(json.loads((out/"report.json").read_text()),report)
