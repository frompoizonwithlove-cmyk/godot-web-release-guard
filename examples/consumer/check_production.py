"""Verify the synthetic production-like export is playable but has no QA bridge."""
import argparse
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from release_guard import ReleaseServer, manifest
from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path(__file__).resolve().parent/"build"/"production")
    parser.add_argument("--chromium")
    args = parser.parse_args()
    manifest(args.build)
    server = ReleaseServer()
    server.root = args.build.resolve()
    origin = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    errors = []
    blocked = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chromium, headless=True)
            try:
                context = browser.new_context(viewport={"width":960,"height":540},service_workers="block")
                context.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                context.on("weberror", lambda e: errors.append(str(e.error)))
                def route_request(route):
                    from urllib.parse import urlsplit
                    url = urlsplit(route.request.url)
                    if url.scheme in ("data","blob") or url.scheme+"://"+url.netloc == origin:
                        route.continue_()
                    else:
                        blocked.append(url.scheme+"://"+url.netloc+url.path)
                        route.abort()
                context.route("**/*",route_request)
                page = context.new_page()
                page.goto(origin+"/", wait_until="domcontentloaded", timeout=10000)
                deadline = time.monotonic() + 10
                while not page.evaluate("document.documentElement.dataset.consumerReady === '1'"):
                    if time.monotonic() > deadline:
                        raise RuntimeError("Production-like fixture did not become ready")
                    page.wait_for_timeout(50)
                probe = "() => ['__releaseGuard','__releaseGuardSnapshotJson','__releaseGuardTargetsJson'].every(key => !Object.hasOwn(window,key))"
                if not page.evaluate(probe):
                    raise RuntimeError("QA bridge exposed in production-like export")
                # Actual synthetic v2 button position, intentionally NOT obtained through QA.
                page.mouse.click(896,234)
                deadline = time.monotonic() + 5
                while page.evaluate("localStorage.getItem('release-guard-consumer-synthetic-coins')") != "1":
                    if time.monotonic() > deadline:
                        raise RuntimeError("Production-like fixture button did not persist a coin")
                    page.wait_for_timeout(50)
                if not page.evaluate(probe):
                    raise RuntimeError("QA bridge exposed after ordinary game action")
                page.wait_for_timeout(500)
                context.close()
                if errors or blocked:
                    raise RuntimeError(f"Unexpected browser errors or requests: {errors!r}, {blocked!r}")
                print("PASS: production-like fixture ready and clickable; all three QA bridge globals absent")
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
