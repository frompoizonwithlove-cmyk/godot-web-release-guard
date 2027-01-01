import os
import tempfile
import unittest
from pathlib import Path
from release_guard import manifest, resolve_file, validate_steps, run_scenario

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.build = self.root / "build"
        self.build.mkdir()
        (self.build / "index.html").write_text("abc")
        (self.root / "secret.txt").write_text("not public")

    def test_hash_and_outside_path(self):
        self.assertEqual(manifest(self.build), {"index.html": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"})
        self.assertEqual(resolve_file(self.build, "/"), (self.build / "index.html").resolve())
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/%5c..%5csecret.txt", "/nope", "/%00"):
            with self.subTest(path=path):
                self.assertIsNone(resolve_file(self.build, path))

    def test_reject_symlink(self):
        try:
            (self.build / "leak.txt").symlink_to(self.root / "secret.txt")
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertIsNone(resolve_file(self.build, "/leak.txt"))
        with self.assertRaises(ValueError):
            manifest(self.build)

    def test_validate_only_known_operations(self):
        validate_steps([{"load": "v1"}, {"click": "add"}, {"expect": {"coins": 1}}, {"restart": True}, {"expect": {"coins": 1}}], {"v1"})
        for value in ([], [{"load": "v3"}], [{"eval": "hello"}], [{"click": ""}], [{"expect": {} }], [{"restart": 1}], [{"load": "v1", "click": "x"}]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_steps(value, {"v1"})

    def test_regression_requires_assertions_before_transitions_and_end(self):
        for steps in (
            [{"load":"v1"}],
            [{"load":"v1"},{"expect":{"count":0}},{"click":"add"}],
            [{"load":"v1"},{"click":"add"},{"restart":True},{"expect":{"count":1}}],
            [{"load":"v1"},{"load":"v2"},{"expect":{"count":0}}],
            [{"load":"v1"},{"expect":{"count":0}},{"restart":True}],
        ):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                validate_steps(steps, {"v1","v2"})

    def test_rejects_nonfinite_expected_json(self):
        for invalid in (float("nan"),float("inf"),-float("inf")):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                validate_steps([{"load":"v1"},{"expect":{"nested":[invalid]}}], {"v1"})

    def test_invalid_viewport_or_input_rejected_before_output(self):
        for viewport,touch in (((0,540),False),((960,9999),False),((960.5,540),False),
                               ((960,),False),((True,540),False),((960,540),"touch")):
            with self.subTest(viewport=viewport,touch=touch), self.assertRaises(ValueError):
                run_scenario({"v1":self.build},[{"load":"v1"},{"expect":{"ready":True}}],
                             self.root/"invalid-report",viewport=viewport,touch=touch)
        self.assertFalse((self.root/"invalid-report").exists())

    def test_refuses_report_inside_served_build(self):
        with self.assertRaises(ValueError):
            run_scenario({"v1": self.build}, [{"load":"v1"}], self.build/"report")
        self.assertFalse((self.build/"report").exists())

    def test_report_for_missing_build_is_error(self):
        with self.assertRaises(ValueError):
            run_scenario({"v1": self.root/"missing"}, [{"load":"v1"}], self.root/"report")

BROWSER = os.environ.get("RELEASE_GUARD_BROWSER")
@unittest.skipUnless(BROWSER, "set RELEASE_GUARD_BROWSER to a tested Chromium binary")
class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.steps = [{"load":"v1"},{"click":"add"},{"expect":{"count":1}},{"restart":True},{"expect":{"count":1}},{"load":"v2"},{"expect":{"count":1,"version":2}}]

    def _fixture(self, version, bad=False, external=False, marker=True):
        folder = self.root/f"v{version}"
        folder.mkdir(exist_ok=True)
        reset = "localStorage.removeItem('test-count');" if bad else ""
        ext = "fetch('https://example.invalid/blocked').catch(()=>{});" if external else ""
        adapter = "window.__releaseGuard={snapshot:()=>({count: Number(localStorage.getItem('test-count')||'0'),version:"+str(version)+"}),targets:()=>{const r=document.querySelector('button').getBoundingClientRect();return {add:[r.x+r.width/2,r.y+r.height/2]}}};" if marker else ""
        (folder/"index.html").write_text(f"""<!doctype html><button onclick="localStorage.setItem('test-count',Number(localStorage.getItem('test-count')||'0')+1)">Add</button><script>{reset}{ext}{adapter}</script>""")
        return folder

    def test_preserves_state_after_actual_restart_and_release(self):
        p = self.root/"pass"
        report = run_scenario({"v1":self._fixture(1),"v2":self._fixture(2)},self.steps,p,BROWSER)
        self.assertTrue(report["passed"], report)
        self.assertTrue((p/"report.json").is_file())
        self.assertTrue((p/"junit.xml").is_file())
        html=(p/"report.html").read_text(encoding="utf-8")
        self.assertIn("PASS",html)
        self.assertIn("data:image/png;base64,",html)

    def test_detects_migration_state_loss(self):
        report = run_scenario({"v1":self._fixture(1),"v2":self._fixture(2,bad=True)},self.steps,self.root/"fail",BROWSER)
        self.assertFalse(report["passed"])
        self.assertIn("count", report["error"])
        self.assertTrue((self.root/"fail"/"failure.png").is_file())

    def test_blocks_external_request(self):
        r=run_scenario({"v1":self._fixture(1,external=True)},[{"load":"v1"},{"expect":{"version":1}}],self.root/"external",BROWSER)
        self.assertFalse(r["passed"])
        self.assertTrue(r["blocked_requests"])

    def test_structural_object_order_is_irrelevant(self):
        folder=self.root/"nested"
        folder.mkdir()
        (folder/"index.html").write_text("<script>window.__releaseGuard={snapshot:()=>({nested:{b:2,a:1},list:[1,2],number:1}),targets:()=>({})}</script>")
        r=run_scenario({"v1":folder},[{"load":"v1"},{"expect":{"nested":{"a":1,"b":2},"list":[1,2],"number":1}}],self.root/"nested-ok",BROWSER,timeout_ms=1500)
        self.assertTrue(r["passed"], r)
        for i,expected in enumerate(({"list":[2,1]},{"number":"1"},{"nested":{"a":1}})):
            r=run_scenario({"v1":folder},[{"load":"v1"},{"expect":expected}],self.root/f"mismatch-{i}",BROWSER,timeout_ms=1500)
            self.assertFalse(r["passed"])
            self.assertIn("State mismatch",r["error"])

    def test_runtime_nan_is_not_json_null(self):
        folder=self.root/"invalid-value"
        folder.mkdir()
        (folder/"index.html").write_text("<script>window.__releaseGuard={snapshot:()=>({value:NaN}),targets:()=>({})}</script>")
        r=run_scenario({"v1":folder},[{"load":"v1"},{"expect":{"value":None}}],self.root/"nan",BROWSER,timeout_ms=1500)
        self.assertFalse(r["passed"])
        self.assertIn("State mismatch",r["error"])

    def _lifecycle_fixture(self, script, popup_script=None):
        folder = self.root / "lifecycle"
        folder.mkdir(exist_ok=True)
        (folder / "index.html").write_text(
            '<!doctype html><button id="button">Action</button><script>'
            'let count=0;const btn=document.querySelector("button");'
            'window.__releaseGuard={snapshot:()=>({count}),targets:()=>{'
            'const r=btn.getBoundingClientRect();return {act:[r.x+r.width/2,r.y+r.height/2]}}};'
            'btn.onclick=()=>{count++;'+script+'};</script>')
        if popup_script is not None:
            (folder / "popup.html").write_text("<script>"+popup_script+"</script>")
        return folder

    def test_delayed_console_error_after_final_assertion(self):
        build=self._lifecycle_fixture("setTimeout(()=>console.error('synthetic late console'),200)")
        report=run_scenario({"v1":build},[{"load":"v1"},{"click":"act"},{"expect":{"count":1}}],self.root/"late",BROWSER)
        self.assertFalse(report["passed"],report)
        self.assertTrue(any("synthetic late console" in e for e in report["console_errors"]),report)

    def test_delayed_page_exception_before_restart(self):
        build=self._lifecycle_fixture("setTimeout(()=>{throw Error('synthetic transition error')},200)")
        report=run_scenario({"v1":build},[{"load":"v1"},{"click":"act"},{"expect":{"count":1}},{"restart":True},{"expect":{"count":0}}],self.root/"transition",BROWSER)
        self.assertFalse(report["passed"],report)
        self.assertTrue(any("synthetic transition error" in e for e in report["console_errors"]),report)

    def test_popup_console_error_is_not_ignored(self):
        build=self._lifecycle_fixture("window.open('/popup.html')","console.error('synthetic popup console')")
        report=run_scenario({"v1":build},[{"load":"v1"},{"click":"act"},{"expect":{"count":1}}],self.root/"popup",BROWSER)
        self.assertFalse(report["passed"],report)
        self.assertTrue(any("synthetic popup console" in e for e in report["console_errors"]),report)

    def test_popup_page_exception_is_not_ignored(self):
        build=self._lifecycle_fixture("window.open('/popup.html')","throw Error('synthetic popup exception')")
        report=run_scenario({"v1":build},[{"load":"v1"},{"click":"act"},{"expect":{"count":1}}],self.root/"popup-exception",BROWSER)
        self.assertFalse(report["passed"],report)
        self.assertTrue(any("synthetic popup exception" in e for e in report["console_errors"]),report)

    def test_normal_popup_and_warning_remain_allowed(self):
        build=self._lifecycle_fixture("window.open('/popup.html')","console.warn('synthetic benign warning');window.close()")
        report=run_scenario({"v1":build},[{"load":"v1"},{"click":"act"},{"expect":{"count":1}}],self.root/"benign",BROWSER)
        self.assertTrue(report["passed"],report)

    def test_large_viewport_uses_actual_bounds(self):
        folder=self.root/"large"
        folder.mkdir()
        (folder/"index.html").write_text(
            '<style>button{position:absolute;left:1050px;top:450px;width:100px;height:80px}</style>'
            '<button onclick="window.clicked=true">Collect</button>'
            '<script>window.__releaseGuard={snapshot:()=>({width:innerWidth,height:innerHeight,clicked:!!window.clicked}),'
            'targets:()=>{const r=document.querySelector("button").getBoundingClientRect();return {add:[r.x+r.width/2,r.y+r.height/2]}}}</script>')
        r=run_scenario({"v1":folder},[{"load":"v1"},{"expect":{"width":1280,"height":720}},{"click":"add"},{"expect":{"clicked":True}}],
                       self.root/"large-result",BROWSER,viewport=(1280,720))
        self.assertTrue(r["passed"],r)
        self.assertEqual(r["viewport"],{"width":1280,"height":720})
        self.assertEqual(r["input"],"mouse")

    def test_touch_mode_dispatches_real_touch_pointer(self):
        folder=self.root/"touch"
        folder.mkdir()
        (folder/"index.html").write_text(
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<button style="width:100px;height:80px" onpointerdown="window.kind=event.pointerType">Action</button>'
            '<script>window.__releaseGuard={snapshot:()=>({width:innerWidth,height:innerHeight,kind:window.kind||""}),'
            'targets:()=>{const r=document.querySelector("button").getBoundingClientRect();return {act:[r.x+r.width/2,r.y+r.height/2]}}}</script>')
        for touch,kind in ((True,"touch"),(False,"mouse")):
            r=run_scenario({"v1":folder},[{"load":"v1"},{"expect":{"width":390,"height":844}},{"click":"act"},{"expect":{"kind":kind}}],
                           self.root/("result-"+kind),BROWSER,viewport=(390,844),touch=touch)
            self.assertTrue(r["passed"],r)
            self.assertEqual(r["input"],kind)

    def test_out_of_small_viewport_target_is_rejected(self):
        folder=self.root/"small"
        folder.mkdir()
        (folder/"index.html").write_text(
            '<script>window.__releaseGuard={snapshot:()=>({ready:true}),targets:()=>({outside:[500,100]})}</script>')
        r=run_scenario({"v1":folder},[{"load":"v1"},{"expect":{"ready":True}},{"click":"outside"},{"expect":{"ready":True}}],
                       self.root/"outside",BROWSER,viewport=(390,844))
        self.assertFalse(r["passed"],r)
        self.assertIn("Missing or invalid target",r["error"])

    def test_structured_diff_and_self_contained_html(self):
        folder=self.root/"structured"
        folder.mkdir()
        (folder/"index.html").write_text(
            '<script>window.__releaseGuard={snapshot:()=>({nested:{a:null,extra:3,items:[2,1]},'
            'html:"<scr"+"ipt>synthetic</scr"+"ipt>",unrelated:"omit-this-synthetic-value"}),targets:()=>({})}</script>')
        out=self.root/"diff"
        expected={"nested":{"a":1,"missing":None,"items":[1,2]},"html":"safe"}
        r=run_scenario({"v1":folder},[{"load":"v1"},{"expect":expected}],out,BROWSER,timeout_ms=1500)
        self.assertFalse(r["passed"],r)
        rows=r["steps"][-1]["differences"]
        by_path={row["path"]:row for row in rows}
        self.assertEqual(by_path["/nested/a"]["actual"],None)
        self.assertEqual(by_path["/nested/a"]["expected"],1)
        self.assertEqual(by_path["/nested/missing"]["kind"],"missing")
        self.assertEqual(by_path["/nested/extra"]["kind"],"unexpected")
        self.assertEqual(by_path["/nested/items/0"]["expected"],1)
        self.assertEqual(by_path["/nested/items/0"]["actual"],2)
        self.assertEqual(by_path["/html"]["actual"],"<script>synthetic</script>")
        self.assertNotIn("omit-this-synthetic-value",(out/"report.json").read_text())
        html=(out/"report.html").read_text(encoding="utf-8")
        self.assertIn("FAIL",html)
        self.assertIn("&lt;script&gt;synthetic&lt;/script&gt;",html)
        self.assertNotIn("<script>synthetic</script>",html)
        self.assertNotIn("omit-this-synthetic-value",html)
        self.assertIn("data:image/png;base64,",html)

    def test_failed_report_distinguishes_unreached_steps_and_escaped_paths(self):
        folder=self.root/"unreached"
        folder.mkdir()
        (folder/"index.html").write_text(
            '<script>window.__releaseGuard={snapshot:()=>({"a/b~":1}),targets:()=>({})}</script>')
        out=self.root/"unreached-report"
        steps=[{"load":"v1"},{"expect":{"a/b~":2}},{"restart":True},{"expect":{"a/b~":1}}]
        r=run_scenario({"v1":folder},steps,out,BROWSER,timeout_ms=1500)
        self.assertFalse(r["passed"],r)
        self.assertEqual(r["planned_steps"],4)
        self.assertEqual(len(r["steps"]),2)
        self.assertEqual(r["steps"][-1]["differences"][0]["path"],"/a~1b~0")
        html=(out/"report.html").read_text(encoding="utf-8")
        self.assertIn("2 not reached",html)
        self.assertIn("1 / 4",html)

    def test_diff_distinguishes_undefined_nonfinite_and_null(self):
        folder=self.root/"nonfinite"
        folder.mkdir()
        (folder/"index.html").write_text(
            '<script>window.__releaseGuard={snapshot:()=>({n:NaN,u:undefined,i:Infinity}),targets:()=>({})}</script>')
        out=self.root/"typed"
        r=run_scenario({"v1":folder},[{"load":"v1"},{"expect":{"n":None,"u":None,"i":None}}],out,BROWSER,timeout_ms=1500)
        self.assertFalse(r["passed"],r)
        rows={row["path"]:row for row in r["steps"][-1]["differences"]}
        self.assertEqual(rows["/n"]["actual_type"],"nonfinite")
        self.assertEqual(rows["/n"]["actual"],"NaN")
        self.assertEqual(rows["/u"]["actual_type"],"undefined")
        self.assertEqual(rows["/i"]["actual"],"Infinity")

    def test_missing_adapter_fails(self):
        r=run_scenario({"v1":self._fixture(1,marker=False)},[{"load":"v1"},{"expect":{"version":1}}],self.root/"missing",BROWSER,timeout_ms=1500)
        self.assertFalse(r["passed"])
        self.assertIn("adapter",r["error"].lower())

if __name__ == "__main__":
    unittest.main()
