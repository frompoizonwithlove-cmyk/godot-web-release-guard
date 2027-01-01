import json
import os
from pathlib import Path
import tempfile
import unittest

from release_guard import read_scenario, run_scenario, validate_steps

BROWSER = os.environ.get("RELEASE_GUARD_BROWSER")


class AuditInputTests(unittest.TestCase):
    def test_reject_unsafe_integer_in_nested_fields_and_exponents(self):
        for number in (9007199254740992, -9007199254740992, 9.007199254740992e15):
            with self.subTest(number=number), self.assertRaisesRegex(ValueError, "Unsafe integer"):
                validate_steps([{"load":"v1"},{"expect":{"x":[number]}}], {"v1"})
        validate_steps([{"load":"v1"},{"expect":{"id":"9007199254740993","limit":9007199254740991}}], {"v1"})

    def test_reject_duplicate_keys_and_unknown_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scenario.json"
            for raw in ('{"builds":{"v1":"v1"},"steps":[{"load":"v1"},{"expect":{"nested":{"id":1,"id":2}}}]}',
                        '{"builds":{"v1":"v1"},"steps":[{"load":"v1"},{"expect":{"coin":0}}],"typo":1}'):
                path.write_text(raw,encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_scenario(path)

    def test_strict_migration_rejects_alias_without_creating_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);build=root/"v1";build.mkdir();(build/"index.html").write_text("fixture")
            steps=[{"load":"v1"},{"expect":{"version":1}},{"load":"v2"},{"expect":{"version":2}}]
            with self.assertRaisesRegex(ValueError,"distinct build directories"):
                run_scenario({"v1":build,"v2":build},steps,root/"out",strict_migration=True)
            self.assertFalse((root/"out").exists())


@unittest.skipUnless(BROWSER, "requires Chromium")
class AuditBrowserTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def build(self,name,version,javascript=""):
        path=self.root/name;path.mkdir()
        (path/"index.html").write_text(
            '<!doctype html><button id="collect">Collect</button><script>'
            'const button=document.querySelector("#collect");'
            'button.onclick=()=>localStorage.setItem("coin",1);'
            f'window.__releaseGuard={{snapshot:()=>({{version:{version},coin:Number(localStorage.getItem("coin")||0)}}),'
            'targets:()=>{const r=button.getBoundingClientRect();return {collect:[r.x+r.width/2,r.y+r.height/2]}}};'
            +javascript+'</script>',encoding="utf-8")
        return path

    def test_stable_expectation_detects_delayed_loss(self):
        a=self.build("v1",1); b=self.build("v2",2,'setTimeout(()=>localStorage.setItem("coin",0),250)')
        steps=[{"load":"v1"},{"expect":{"version":1,"coin":0}},{"click":"collect"},{"expect":{"coin":1}},
               {"load":"v2"},{"expect_stable":{"fields":{"version":2,"coin":1},"ms":500}}]
        for i in range(3):
            run=run_scenario({"v1":a,"v2":b},steps,self.root/f"bad-{i}",BROWSER,timeout_ms=600,strict_migration=True)
            self.assertFalse(run["passed"],run)
            self.assertTrue(any(x["path"]=="/coin" and x["expected"]==1 and x["actual"]==0 for x in run["steps"][-1]["differences"]),run)

    def test_stable_expectation_waits_for_delayed_healthy_value(self):
        a=self.build("v1",1,'setTimeout(()=>localStorage.setItem("coin",1),400)')
        steps=[{"load":"v1"},{"expect_stable":{"fields":{"coin":1},"ms":500}}]
        run=run_scenario({"v1":a},steps,self.root/"healthy",BROWSER,timeout_ms=1000)
        self.assertTrue(run["passed"],run)
        self.assertGreaterEqual(run["steps"][-1]["duration_ms"],500)

    def test_strict_version_assertion_and_restart(self):
        a=self.build("v1",1); b=self.build("v2",2)
        steps=[{"load":"v1"},{"expect":{"version":1,"coin":0}},{"click":"collect"},{"expect":{"coin":1}},
               {"load":"v2"},{"expect":{"version":2,"coin":1}},{"restart":True},{"expect":{"version":2,"coin":1}}]
        run=run_scenario({"v1":a,"v2":b},steps,self.root/"healthy",BROWSER,timeout_ms=800,strict_migration=True)
        self.assertTrue(run["passed"],run)
        wrong=self.build("v2-wrong",1,'window.fixture=true')
        run=run_scenario({"v1":a,"v2":wrong},steps,self.root/"wrong",BROWSER,timeout_ms=600,strict_migration=True)
        self.assertFalse(run["passed"],run)
        self.assertTrue(any(d["path"]=="/version" for d in run["steps"][-1]["differences"]))

    def test_invalid_snapshot_root_does_not_dump_unrelated_content(self):
        path=self.root/"wrong-root";path.mkdir()
        (path/"index.html").write_text('<script>window.__releaseGuard={snapshot:()=>[{unrelated:"omit-synthetic-root-value"}],targets:()=>({})}</script>')
        out=self.root/"out"
        run=run_scenario({"v1":path},[{"load":"v1"},{"expect":{"coin":0}}],out,BROWSER,timeout_ms=300)
        self.assertFalse(run["passed"])
        self.assertNotIn("omit-synthetic-root-value",(out/"report.json").read_text())
        self.assertNotIn("omit-synthetic-root-value",(out/"junit.xml").read_text())
        self.assertNotIn("omit-synthetic-root-value",(out/"report.html").read_text())
