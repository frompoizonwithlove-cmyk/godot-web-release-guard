"""Opt-in synthetic Chromium PWA pilot; no user game files or existing saves."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import socket
from pathlib import Path
import tempfile
import threading
import time
from urllib.parse import urlsplit


APP = """<!doctype html><meta charset="utf-8"><title>Synthetic PWA fixture</title>
<h1 id="summary"></h1><button id="collect">Collect a coin</button>
<script>
const version = BUILD;
let save = JSON.parse(localStorage.getItem('pilot-save') || '{"coins":0,"saved_schema":1}');
function persist(){localStorage.setItem('pilot-save', JSON.stringify(save))}
if(version === 2 && save.saved_schema === 1){save.saved_schema=2;persist()}
function show(){document.querySelector('#summary').textContent =
  'Running build '+version+' | Schema '+save.saved_schema+' | Coins '+save.coins}
document.querySelector('#collect').onclick=()=>{save.coins++;persist();show()};
show();
window.snapshot=()=>({running_build:version,...save});
</script>"""

WORKER = """
const version = BUILD;
const cached = CACHE;
const installCache = 'pilot-v'+version;
self.addEventListener('install', event => event.waitUntil((async ()=>{
    const response = await fetch('/', {cache:'no-store'});
    if (!response.ok) throw new Error('Install failed');
    await (await caches.open(installCache)).put('/', response);
})()));
self.addEventListener('activate', event=>event.waitUntil(self.clients.claim()));
self.addEventListener('message', event=>{
    if(event.data==='version') event.ports[0].postMessage(version);
});
self.addEventListener('fetch', event=>{
    if(event.request.mode==='navigate' && new URL(event.request.url).pathname==='/'){
        event.respondWith((async()=>{
            const response=await (await caches.open(cached)).match('/');
            if(!response) throw new Error('Missing cached navigation');
            return response;
        })());
    }
});
"""

# The worker script URL is intentionally identical across releases. Ask the actual
# browser worker for its own build identity, including distinct waiting and active workers.
OBSERVE = """async ()=> {
 const registration = await navigator.serviceWorker.getRegistration();
 async function version(worker){
   if(!worker) return null;
   return new Promise(resolve=>{
     const channel = new MessageChannel();
     const timer = setTimeout(()=>{channel.port1.close();resolve(null)},500);
     channel.port1.onmessage=e=>{clearTimeout(timer);channel.port1.close();resolve(e.data)};
     worker.postMessage('version',[channel.port2]);
   });
 }
 const [active,waiting,controller]=await Promise.all([
   version(registration?.active),version(registration?.waiting),
   version(navigator.serviceWorker.controller)]);
 return {...window.snapshot(),active_worker:active,waiting_worker:waiting,
         controller,navigator_online:navigator.onLine};
}"""


class LocalRelease(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, stale):
        super().__init__(("127.0.0.1", 0), Handler)
        self.build = 1
        self.online = True
        self.stale = stale
        self.requests = 0
        self.successful_requests = 0


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        server = self.server
        server.requests += 1
        path = urlsplit(self.path).path
        if not server.online:
            # Simulate unreachable origin, not a successful HTTP response.
            self.close_connection = True
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return
        if path == "/":
            body = APP.replace("BUILD", str(server.build))
            content_type = "text/html; charset=utf-8"
        elif path == "/worker.js":
            cached = "pilot-v1" if server.stale and server.build == 2 else f"pilot-v{server.build}"
            body = WORKER.replace("BUILD", str(server.build)).replace("CACHE", json.dumps(cached))
            content_type = "application/javascript; charset=utf-8"
        elif path == "/probe":
            body = "not cached"
            content_type = "text/plain; charset=utf-8"
        elif path == "/favicon.ico":
            server.successful_requests += 1
            self.send_response(204)
            self.end_headers()
            return
        else:
            self.send_error(404)
            return
        data = body.encode()
        server.successful_requests += 1
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; worker-src 'self'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(data)


def run_case(pw, chromium, stale, output):
    result = {"outcome": "error", "timeline": [], "errors": []}
    server = LocalRelease(stale)
    origin = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory(prefix="guard-pwa-pilot-") as profile:
            context = None
            try:
                def reopen(online):
                    nonlocal context, page, navigation_from_worker
                    if not online:
                        server.online = False
                    if context is not None:
                        context.close()
                    server.online = online
                    context = pw.chromium.launch_persistent_context(
                        profile, executable_path=chromium, headless=True,
                        service_workers="allow", viewport={"width": 960, "height": 540})
                    # Only this built-in fixture is served. Keep browser page requests
                    # local; the worker's own CSP independently restricts fetches.
                    def route(request):
                        if request.request.url.startswith(origin + "/"):
                            request.continue_()
                        else:
                            result["errors"].append("Unexpected non-local page request")
                            request.abort()
                    context.route("**/*", route)
                    context.on("weberror", lambda event: result["errors"].append(str(event.error)))
                    context.set_offline(not online)
                    page = context.pages[0] if context.pages else context.new_page()
                    response = page.goto(origin+"/", wait_until="domcontentloaded", timeout=15000)
                    navigation_from_worker = bool(response and response.from_service_worker)
                    if not online and not navigation_from_worker:
                        raise RuntimeError("Offline navigation did not come from service worker")
                    page.wait_for_function("typeof window.snapshot === 'function'", timeout=10000)

                def observe(stage, expected, probe=False):
                    # Identity derives from the real running document and worker message;
                    # poll boundedly to tolerate worker process startup/activation.
                    deadline = time.monotonic() + 10
                    while True:
                        state = page.evaluate(OBSERVE)
                        if all(state.get(key) == value for key, value in expected.items()):
                            break
                        if time.monotonic() >= deadline:
                            raise RuntimeError(f"{stage}: expected {expected}; observed {state}")
                        page.wait_for_timeout(100)
                    if probe:
                        state["uncached_probe_failed"] = page.evaluate(
                            """async ()=> {try {await fetch('/probe',{cache:'no-store'}); return false} catch {return true}}""")
                        if not state["uncached_probe_failed"]:
                            raise RuntimeError("Uncached network probe unexpectedly succeeded offline")
                    state.update(stage=stage, served_build=server.build,
                                 network_mode="online" if server.online else "offline",
                                 navigation_from_worker=navigation_from_worker,
                                 successful_origin_responses=server.successful_requests)
                    result["timeline"].append(state)
                    return state

                page = None
                navigation_from_worker = False
                reopen(True)
                page.evaluate("navigator.serviceWorker.register('/worker.js')")
                observe("controlled_v1", {"running_build":1,"active_worker":1,"controller":1})
                page.locator("#collect").click()
                observe("saved_online", {"coins":1,"saved_schema":1,"running_build":1})
                server.online = False
                offline_requests = server.successful_requests
                reopen(False)
                old_offline = observe("reopened_offline_v1", {"running_build":1,"coins":1,"saved_schema":1,
                        "active_worker":1,"controller":1}, probe=True)
                old_offline["offline_origin_responses"] = server.successful_requests - offline_requests
                if server.successful_requests != offline_requests:
                    raise RuntimeError("Fixture origin successfully responded while offline")
                server.build = 2
                server.online = True
                context.set_offline(False)
                page.evaluate("async ()=>{const r=await navigator.serviceWorker.getRegistration();await r.update()}")
                observe("update_waiting", {"running_build":1,"active_worker":1,"waiting_worker":2,
                        "controller":1,"coins":1})
                # Normal worker lifecycle: v2 waits while the old controlled
                # document exists, then can activate when the last client closes.
                # Keep the browser context/profile and a blank tab alive; never
                # bypass activation using skipWaiting, clear caches, or unregister.
                blank = context.new_page()
                page.close()
                page = blank
                # Give the browser a bounded lifecycle turn after the old
                # document closes. Subsequent assertions still require v2.
                page.wait_for_timeout(1000)
                response = page.goto(origin+"/", wait_until="domcontentloaded", timeout=15000)
                navigation_from_worker = bool(response and response.from_service_worker)
                page.wait_for_function("typeof window.snapshot === 'function'")
                observe("activated_v2", {"active_worker":2,"waiting_worker":None,"controller":2,"coins":1})
                reopen(True)
                online = observe("reopened_online_v2", {"active_worker":2,"controller":2,"coins":1})
                server.online = False
                offline_requests = server.successful_requests
                reopen(False)
                final = observe("reopened_offline_v2", {"active_worker":2,"controller":2,"coins":1}, probe=True)
                final["offline_origin_responses"] = server.successful_requests - offline_requests
                if server.successful_requests != offline_requests:
                    raise RuntimeError("Fixture origin successfully responded while offline")
                if result["errors"]:
                    raise RuntimeError("Unexpected browser runtime error")
                page.screenshot(path=str(output))
                both = (online,final)
                if all(e["running_build"]==2 and e["saved_schema"]==2 for e in both):
                    result["outcome"]="pass"
                elif all(e["running_build"]==1 and e["saved_schema"]==1 for e in both):
                    result["outcome"]="stale_build"
                else:
                    result["outcome"]="unexpected_state"
            finally:
                if context is not None:
                    context.close()
    except Exception as exc:
        result["errors"].append(str(exc))
    finally:
        server.shutdown()
        server.server_close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New evidence directory")
    parser.add_argument("--chromium", help="Optional Chromium executable")
    args = parser.parse_args()
    try:
        args.output.mkdir(parents=True, exist_ok=False)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            cases = {name:run_case(pw,args.chromium,stale,args.output/f"{name}.png")
                     for name,stale in (("healthy",False),("stale",True))}
        passed = cases["healthy"]["outcome"]=="pass" and cases["stale"]["outcome"]=="stale_build"
        report = {"fixture":"synthetic localStorage and Cache Storage", "passed":passed, "cases":cases}
        (args.output/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        page = "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>PWA pilot</title><h1>Synthetic Chromium PWA pilot</h1>"
        page += f"<h2>{'PASS' if passed else 'FAIL'}</h2><p>No Godot build, physical device, or browser installation is certified.</p>"
        for name, case in cases.items():
            page += f"<h3>{name}: {html.escape(case['outcome'])}</h3>"
            page += "<pre>"+html.escape(json.dumps(case,indent=2))+"</pre>"
        page += "</html>"
        (args.output/"index.html").write_text(page,encoding="utf-8")
        print(f"PWA pilot {'PASS' if passed else 'FAIL'}: {args.output/'report.json'}")
        for name, case in cases.items():
            print(f"{name}: {case['outcome']}")
            for error in case["errors"]:
                print(f"  {error}")
        return 0 if passed else 1
    except Exception as exc:
        print(f"Setup error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
