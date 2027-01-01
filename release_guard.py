"""Local web-build release regression runner. See README for the QA adapter contract."""
import argparse
import hashlib
import json
import mimetypes
import math
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET


def resolve_file(root, url):
    root = Path(root).resolve()
    rel = unquote(urlsplit(url).path)
    if "\\" in rel or "\0" in rel or any(part in (".", "..") for part in rel.split("/")):
        return None
    parts = rel.lstrip("/").split("/") if rel.strip("/") else ["index.html"]
    path = root
    for part in parts:
        if not part:
            return None
        path = path / part
        if path.is_symlink():
            return None
    return path if path.is_file() and path.resolve().is_relative_to(root) else None


def manifest(root):
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"Invalid build directory: {root}")
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError(f"Symlinks not supported: {p.relative_to(root)}")
        if p.is_file():
            with p.open("rb") as f:
                result[p.relative_to(root).as_posix()] = hashlib.file_digest(f, "sha256").hexdigest()
    if "index.html" not in result:
        raise ValueError(f"Missing index.html in {root}")
    return result


def validate_steps(steps, builds):
    if not isinstance(steps, list) or not steps or len(steps)>200:
        raise ValueError("Provide 1–200 steps")
    loaded = False
    needs_assertion = False
    for step in steps:
        if not isinstance(step,dict) or len(step)!=1:
            raise ValueError("Each step must have one operation")
        op, val = next(iter(step.items()))
        if op == "load" and isinstance(val,str) and val in builds:
            if needs_assertion:
                raise ValueError("Assert the current state before switching builds")
            loaded = True
            needs_assertion = True
        elif op == "click" and loaded and isinstance(val,str) and 0<len(val)<=100:
            needs_assertion = True
        elif op == "expect" and loaded and isinstance(val,dict) and val and all(isinstance(k,str) and len(k)<=100 for k in val):
            json.dumps(val, allow_nan=False)
            needs_assertion = False
        elif op == "restart" and loaded and val is True:
            if needs_assertion:
                raise ValueError("Assert the current state before restarting")
            needs_assertion = True
        else:
            raise ValueError(f"Invalid operation: {op}")
    if needs_assertion:
        raise ValueError("A regression scenario must finish with an assertion")


class ReleaseServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        self.root = None
        super().__init__(("127.0.0.1",0), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        path = resolve_file(self.server.root, self.path)
        if path is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(path.stat().st_size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.end_headers()
        try:
            with path.open("rb") as f:
                while data := f.read(1024*1024):
                    self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


def run_scenario(builds, steps, output, chromium_path=None, timeout_ms=10000, settle_ms=500, viewport=(960,540), touch=False):
    from playwright.sync_api import sync_playwright
    if not isinstance(viewport,(tuple,list)) or len(viewport)!=2 or not all(type(v) is int and 240<=v<=3840 for v in viewport):
        raise ValueError("Viewport width and height must be integers between 240 and 3840")
    if type(touch) is not bool:
        raise ValueError("Touch must be a boolean")
    width,height=viewport
    if type(settle_ms) is not int or not 100 <= settle_ms <= 5000:
        raise ValueError("settle_ms must be between 100 and 5000")
    manifests = {key:manifest(path) for key,path in builds.items()}
    validate_steps(steps, set(builds))
    output = Path(output).resolve()
    if any(output.is_relative_to(Path(build).resolve()) for build in builds.values()):
        raise ValueError("Report output must be outside served build directories")
    output.mkdir(parents=True,exist_ok=False)
    report = {"passed":False,"steps":[],"error":None,"blocked_requests":[],"console_errors":[],"lifecycle_errors":[],"settle_ms":settle_ms,"viewport":{"width":width,"height":height},"input":"touch" if touch else "mouse","manifests":manifests}
    started = time.monotonic()
    server = ReleaseServer()
    origin = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with tempfile.TemporaryDirectory(prefix="release-guard-") as profile, sync_playwright() as pw:
            context = page = None
            lifecycle = None

            def check_health():
                if report["blocked_requests"]:
                    raise RuntimeError("External request blocked")
                if report["console_errors"]:
                    raise RuntimeError("Browser console or runtime error")
                if report["lifecycle_errors"]:
                    raise RuntimeError("Unexpected browser/page lifecycle event")

            def settle():
                check_health()
                # Playwright dispatches context events while the browser is running.
                # This is bounded observation, not a guarantee of future silence.
                page.wait_for_timeout(settle_ms)
                check_health()

            def close_current():
                nonlocal context
                if context is None:
                    return
                lifecycle["closing"] = True
                closing = context
                context = None
                closing.close()

            try:
                def start(build):
                    nonlocal context,page,lifecycle
                    if context is not None:
                        settle()
                        close_current()
                        check_health()
                    server.root = Path(builds[build]).resolve()
                    context = pw.chromium.launch_persistent_context(profile,executable_path=chromium_path,headless=True,viewport={"width":width,"height":height},has_touch=touch,service_workers="block")
                    def route_request(route):
                        url = route.request.url
                        if urlsplit(url).scheme in ("data","blob") or urlsplit(url).scheme + "://" + urlsplit(url).netloc == origin:
                            route.continue_()
                        else:
                            # Report origin/path only, never URL query strings.
                            u=urlsplit(url)
                            report["blocked_requests"].append(u.scheme+"://"+u.netloc+u.path)
                            route.abort()
                    context.route("**/*",route_request)
                    # Attach context-wide listeners before the first navigation,
                    # including early messages from newly opened popup pages.
                    state = {"closing":False, "primary":None}
                    lifecycle = state
                    context.on("console", lambda msg: report["console_errors"].append(msg.text) if msg.type=="error" else None)
                    context.on("weberror", lambda event: report["console_errors"].append(str(event.error)))
                    context.on("close", lambda *_: report["lifecycle_errors"].append("Browser context closed unexpectedly") if not state["closing"] else None)
                    tracked = set()
                    def track_page(p):
                        if p in tracked:
                            return
                        tracked.add(p)
                        p.on("crash", lambda *_: report["lifecycle_errors"].append("Browser page crashed"))
                        p.on("close", lambda *_: report["lifecycle_errors"].append("Primary page closed unexpectedly") if p is state["primary"] and not state["closing"] else None)
                    context.on("page", track_page)
                    page = context.pages[0] if context.pages else context.new_page()
                    state["primary"] = page
                    for p in context.pages:
                        track_page(p)
                    page.goto(origin+"/",wait_until="domcontentloaded",timeout=max(30000,timeout_ms))
                    try:
                        page.wait_for_function("() => typeof window.__releaseGuard?.snapshot === 'function' && typeof window.__releaseGuard?.targets === 'function'",timeout=timeout_ms)
                    except Exception as exc:
                        raise RuntimeError("QA adapter did not become ready") from exc
                current = None
                for index,step in enumerate(steps,1):
                    op,val = next(iter(step.items()))
                    record={"n":index,"operation":op,"passed":False}
                    report["steps"].append(record)
                    if op=="load":
                        current=val
                        start(current)
                    elif op=="restart":
                        start(current)
                    elif op=="click":
                        coord=page.evaluate("(key) => window.__releaseGuard.targets()[key] ?? null",val)
                        if not isinstance(coord,list) or len(coord)!=2 or not all(type(v) in (float,int) and math.isfinite(v) for v in coord) or not (0<=coord[0]<width and 0<=coord[1]<height):
                            raise RuntimeError(f"Missing or invalid target: {val}")
                        if touch:
                            page.touchscreen.tap(*coord)
                        else:
                            page.mouse.click(*coord)
                    elif op=="expect":
                        try:
                            predicate = """(want) => {
                                const equal = (actual, expected) => {
                                    if (actual === expected) return true;
                                    if (actual === null || expected === null || typeof actual !== "object" || typeof expected !== "object") return false;
                                    if (Array.isArray(actual) || Array.isArray(expected)) return Array.isArray(actual) && Array.isArray(expected) && actual.length === expected.length && expected.every((v,i)=>Object.hasOwn(actual,i)&&equal(actual[i],v));
                                    const keys = Object.keys(expected);
                                    return Object.keys(actual).length === keys.length && keys.every(k=>Object.hasOwn(actual,k)&&equal(actual[k],expected[k]));
                                };
                                const actual=window.__releaseGuard.snapshot();
                                return actual !== null && typeof actual === "object" && Object.entries(want).every(([k,v])=>Object.hasOwn(actual,k)&&equal(actual[k],v));
                            }"""
                            deadline = time.monotonic() + timeout_ms / 1000
                            while not page.evaluate(predicate, val):
                                check_health()
                                if time.monotonic() >= deadline:
                                    raise TimeoutError("Expected state not reached")
                                page.wait_for_timeout(50)
                        except Exception as exc:
                            check_health()
                            actual=page.evaluate("() => window.__releaseGuard.snapshot()")
                            raise RuntimeError(f"State mismatch. Expected {val!r}; actual {actual!r}") from exc
                    check_health()
                    record["passed"]=True
                settle()
                page.screenshot(path=str(output/"final.png"))
                check_health()
                close_current()
                check_health()
                report["passed"]=True
            except Exception as exc:
                report["error"]=str(exc)
                if page and not page.is_closed():
                    try:
                        page.screenshot(path=str(output/"failure.png"),timeout=2000)
                    except Exception:
                        pass
            finally:
                close_current()
    except Exception as exc:
        report["passed"]=False
        report["error"]=str(exc)
    finally:
        server.shutdown()
        server.server_close()
    report["duration_seconds"]=round(time.monotonic()-started,3)
    (output/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    suite=ET.Element("testsuite",name="release-guard",tests="1",failures=str(int(not report["passed"])),time=str(report["duration_seconds"]))
    case=ET.SubElement(suite,"testcase",name="release scenario")
    if not report["passed"]:
        ET.SubElement(case,"failure",message=report["error"] or "Failed").text=report["error"]
    ET.ElementTree(suite).write(output/"junit.xml",encoding="utf-8",xml_declaration=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--settle-ms", type=int, default=500, help="Observe browser errors before transitions/end (100–5000 ms, default 500)")
    parser.add_argument("--viewport", default="960x540", help="Browser viewport in CSS pixels WIDTHxHEIGHT (240–3840 each)")
    parser.add_argument("--touch", action="store_true", help="Activate named targets with emulated Chromium touch input")
    args=parser.parse_args()
    try:
        data=json.loads(args.scenario.read_text(encoding="utf-8"))
        builds={key:args.scenario.parent/path for key,path in data["builds"].items()}
        dimensions=args.viewport.lower().split("x")
        if len(dimensions)!=2 or not all(v.isascii() and v.isdigit() for v in dimensions):
            raise ValueError("Viewport must be WIDTHxHEIGHT, e.g. 844x390")
        report=run_scenario(builds,data["steps"],args.output,args.chromium,settle_ms=args.settle_ms,viewport=tuple(map(int,dimensions)),touch=args.touch)
        print("PASS" if report["passed"] else f"FAIL: {report['error']}")
        return 0 if report["passed"] else 1
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 2

if __name__=="__main__":
    raise SystemExit(main())
