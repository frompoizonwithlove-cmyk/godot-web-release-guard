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
        self.assertEqual(resolve_file(self.build, "/"), self.build / "index.html")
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
        validate_steps([{"load": "v1"}, {"click": "add"}, {"expect": {"coins": 1}}, {"restart": True}], {"v1"})
        for value in ([], [{"load": "v3"}], [{"eval": "hello"}], [{"click": ""}], [{"expect": {} }], [{"restart": 1}], [{"load": "v1", "click": "x"}]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_steps(value, {"v1"})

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

    def test_detects_migration_state_loss(self):
        report = run_scenario({"v1":self._fixture(1),"v2":self._fixture(2,bad=True)},self.steps,self.root/"fail",BROWSER)
        self.assertFalse(report["passed"])
        self.assertIn("count", report["error"])
        self.assertTrue((self.root/"fail"/"failure.png").is_file())

    def test_blocks_external_request(self):
        r=run_scenario({"v1":self._fixture(1,external=True)},[{"load":"v1"},{"expect":{"version":1}}],self.root/"external",BROWSER)
        self.assertFalse(r["passed"])
        self.assertTrue(r["blocked_requests"])

    def test_missing_adapter_fails(self):
        r=run_scenario({"v1":self._fixture(1,marker=False)},[{"load":"v1"},{"expect":{"version":1}}],self.root/"missing",BROWSER,timeout_ms=1500)
        self.assertFalse(r["passed"])
        self.assertIn("adapter",r["error"].lower())

if __name__ == "__main__":
    unittest.main()
