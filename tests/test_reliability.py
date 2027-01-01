import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen

from release_guard import ReleaseServer, run_scenario

BROWSER = os.environ.get("RELEASE_GUARD_BROWSER")
ROOT = Path(__file__).resolve().parents[1]

class HTTPTests(unittest.TestCase):
    def test_explicit_types_and_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for ext in ("wasm", "js", "mjs", "pck"):
                (root / f"game.{ext}").write_bytes(b"fixture")
            server = ReleaseServer()
            server.root = root
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                # Model registry variability without depending on the host OS.
                with patch("release_guard.mimetypes.guess_type", return_value=("text/plain", None)):
                    for ext, mime in (("wasm","application/wasm"),("js","text/javascript"),("mjs","text/javascript"),("pck","application/octet-stream")):
                        url=f"http://127.0.0.1:{server.server_port}/game.{ext}"
                        with self.subTest(ext=ext):
                            with urlopen(url) as get:
                                self.assertEqual(get.headers["Content-Type"],mime)
                                self.assertEqual(get.read(),b"fixture")
                                headers=dict(get.headers)
                            with urlopen(Request(url,method="HEAD")) as head:
                                self.assertEqual(head.read(),b"")
                                for key in ("Content-Type","Content-Length","Cache-Control","Cross-Origin-Opener-Policy","Cross-Origin-Embedder-Policy"):
                                    self.assertEqual(head.headers[key],headers[key])
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_head_known_file_returns_no_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"index.html").write_text("fixture")
            server=ReleaseServer(); server.root=root
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                with urlopen(Request(f"http://127.0.0.1:{server.server_port}/",method="HEAD")) as resp:
                    self.assertEqual(resp.status,200)
                    self.assertEqual(resp.headers["Content-Length"],"7")
                    self.assertEqual(resp.read(),b"")
            finally:
                server.shutdown();server.server_close();thread.join()

class ReliabilityBrowserTests(unittest.TestCase):
    @unittest.skipUnless(BROWSER,"requires Chromium")
    def test_delayed_target_mouse_and_touch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            build=root/"v1";build.mkdir()
            (build/"index.html").write_text('''<!doctype html><button id="open">Open</button><button id="add" hidden>Add</button><script>
            let count=0; const add=document.querySelector("#add"),open=document.querySelector("#open");
            open.onclick=()=>setTimeout(()=>add.hidden=false,300);
            add.onclick=()=>count++;
            function xy(el){const r=el.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}
            window.__releaseGuard={snapshot:()=>({count}),targets:()=>Object.assign({open:xy(open)},add.hidden?{}:{add:xy(add)})}
            </script>''',encoding="utf-8")
            steps=[{"load":"v1"},{"click":"open"},{"click":"add"},{"expect":{"count":1}}]
            for touch in (False,True):
                with self.subTest(touch=touch):
                    r=run_scenario({"v1":build},steps,root/f"out-{touch}",BROWSER,timeout_ms=1500,touch=touch)
                    self.assertTrue(r["passed"],r)
                    self.assertGreaterEqual(r["steps"][2]["duration_ms"],100)
                    self.assertEqual(r["steps"][2]["detail"],"add")

    @unittest.skipUnless(BROWSER,"requires Chromium")
    def test_cli_timeout_and_failed_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); build=root/"v1";build.mkdir()
            (build/"index.html").write_text("<script>window.__releaseGuard={snapshot:()=>({count:0}),targets:()=>({})}</script>",encoding="utf-8")
            scenario=root/"scenario.json"; scenario.write_text(json.dumps({"builds":{"v1":"v1"},"steps":[{"load":"v1"},{"expect":{"count":1}}]}))
            r=subprocess.run([sys.executable,str(ROOT/"release_guard.py"),"--scenario",str(scenario),"--output",str(root/"out"),"--chromium",BROWSER,"--timeout-ms","300"],capture_output=True,text=True,timeout=30)
            self.assertEqual(r.returncode,1,r.stdout+r.stderr)
            report=json.loads((root/"out"/"report.json").read_text())
            self.assertEqual(report["timeout_ms"],300)
            self.assertEqual(report["steps"][-1]["detail"],["count"])
            self.assertGreaterEqual(report["steps"][-1]["duration_ms"],250)
            html=(root/"out"/"report.html").read_text()
            self.assertIn("count",html)
            self.assertIn("Duration",html)
            self.assertIn('aria-label="1 passed, 1 failed, 0 not reached"',html)
            self.assertIn('class="segment pass"',html)
            self.assertIn('class="segment fail"',html)
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=BROWSER)
                try:
                    for width in (1280,390):
                        with self.subTest(width=width):
                            page=browser.new_page(viewport={"width":width,"height":920})
                            requests=[];errors=[]
                            page.on("request",lambda req: requests.append(req.url) if req.url.startswith(("http:","https:")) else None)
                            page.on("pageerror",lambda err: errors.append(str(err)))
                            page.goto((root/"out"/"report.html").as_uri())
                            self.assertEqual(page.locator(".segment").count(),2)
                            self.assertTrue(page.locator(".outcome").is_visible())
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                            self.assertEqual(requests,[])
                            self.assertEqual(errors,[])
                            page.close()
                finally:
                    browser.close()
