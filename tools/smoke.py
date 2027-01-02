"""Run all repository tests, and optionally verify the installed CLI in a clean cwd."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def tests_in(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from tests_in(item)
        else:
            yield item


def run_suite(suite, stream=None):
    if not any(type(test).__name__ == "BrowserTests" for test in tests_in(suite)):
        print("ERROR: no browser tests discovered", file=stream or sys.stderr)
        return 1
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    if result.skipped:
        print("ERROR: smoke validation requires zero skipped tests", file=stream or sys.stderr)
        return 1
    return 0 if result.wasSuccessful() and result.testsRun else 1


def resolve_chromium(explicit):
    candidate = explicit or os.environ.get("RELEASE_GUARD_BROWSER")
    if not candidate:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            candidate = pw.chromium.executable_path
    path = Path(candidate).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError("Chromium not found; run python -m playwright install chromium or pass --chromium")
    return str(path)


def check_installed_cli(browser):
    executable = shutil.which("godot-release-guard")
    if not executable:
        raise RuntimeError("Installed CLI not found; run python -m pip install .")
    version = importlib.metadata.version("godot-web-release-guard")
    with tempfile.TemporaryDirectory(prefix="release-guard-installed-smoke-") as directory:
        root = Path(directory)
        build = root / "build"
        build.mkdir()
        (build / "index.html").write_text(
            '<!doctype html><button onclick="localStorage.setItem(\'coin\',1)">Collect</button>'
            '<script>window.__releaseGuard={snapshot:()=>({coin:Number(localStorage.getItem("coin")||0)}),'
            'targets:()=>{const r=document.querySelector("button").getBoundingClientRect();'
            'return {collect:[r.x+r.width/2,r.y+r.height/2]}}}</script>', encoding="utf-8")
        scenario = root / "scenario.json"
        scenario.write_text(json.dumps({"builds":{"v1":"build"}, "steps":[
            {"load":"v1"}, {"expect":{"coin":0}}, {"click":"collect"}, {"expect":{"coin":1}},
            {"restart":True}, {"expect":{"coin":1}}]}), encoding="utf-8")
        command = [executable,"--scenario",str(scenario),"--output",str(root/"reports"),"--chromium",browser]
        # An installed command must work outside the source checkout.
        # Avoid inheriting a source PYTHONPATH that could mask a broken wheel.
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        subprocess.run(command, cwd=root, env=env, check=True, timeout=90)
        report = json.loads((root/"reports"/"report.json").read_text(encoding="utf-8"))
        if not report.get("passed") or len(report.get("steps", [])) != 6:
            raise RuntimeError("Installed CLI did not produce the six-step passing report")
        print(f"Installed CLI {version}: PASS (6-step persistent-browser scenario)")
        subprocess.run([executable, "--demo", "--output", str(root/"demo"), "--chromium", browser],
                       cwd=root, env=env, check=True, timeout=180)
        demo = json.loads((root/"demo"/"demo.json").read_text(encoding="utf-8"))
        if not (demo.get("passed") and demo.get("healthy_passed") and demo.get("expected_regression_detected")):
            raise RuntimeError("Installed CLI demo did not report both expected outcomes")
        print("Installed CLI demo: PASS (healthy and expected semantic failure)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", help="Path to installed Chromium; defaults to Playwright's browser")
    parser.add_argument("--check-installed", action="store_true", help="Also test godot-release-guard installed from the package")
    args = parser.parse_args(argv)
    try:
        browser = resolve_chromium(args.chromium)
        os.environ["RELEASE_GUARD_BROWSER"] = browser
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
        result = run_suite(suite)
        if result == 0 and args.check_installed:
            check_installed_cli(browser)
        return result
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
