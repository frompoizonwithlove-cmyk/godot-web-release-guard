"""Local web-build release regression runner. See README for the QA adapter contract."""
import argparse
import base64
import html
import hashlib
import json
import mimetypes
import math
import re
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


MAX_SAFE_INTEGER = 9007199254740991


def validate_numbers(value, path=""):
    """Reject integer-valued JSON numbers that JavaScript cannot represent safely."""
    if type(value) in (int, float):
        if type(value) is float and not math.isfinite(value):
            raise ValueError(f"Non-finite number at {path or '/'}")
        if (type(value) is int or value.is_integer()) and abs(value) > MAX_SAFE_INTEGER:
            raise ValueError(f"Unsafe integer at {path or '/'}; use a string identifier")
    elif isinstance(value, dict):
        for key, child in value.items():
            token = str(key).replace("~", "~0").replace("/", "~1")
            validate_numbers(child, path + "/" + token)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            validate_numbers(child, path + "/" + str(i))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def read_scenario(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(data, dict) or set(data) - {"builds", "steps", "$schema", "schema_version"}:
        raise ValueError("Scenario must contain only builds, steps and optional schema metadata")
    if "schema_version" in data and (type(data["schema_version"]) is not int or data["schema_version"] != 1):
        raise ValueError("Unsupported scenario schema_version")
    builds = data.get("builds")
    if not isinstance(builds, dict) or not builds or any(not isinstance(key, str) or not key or not isinstance(val, str) or not val for key, val in builds.items()):
        raise ValueError("Declare named build directories")
    validate_steps(data.get("steps"), set(builds))
    return data


def expectation(op, val):
    if op == "expect_stable":
        if not isinstance(val, dict) or set(val) != {"fields", "ms"} or type(val["ms"]) is not int or not 100 <= val["ms"] <= 5000:
            raise ValueError("expect_stable requires fields and ms (100–5000)")
        return val["fields"], val["ms"]
    return val, 0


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
        elif op == "click" and loaded and isinstance(val,str) and 0<len(val)<=100 and val.isprintable():
            needs_assertion = True
        elif op in ("expect", "expect_stable") and loaded:
            fields, _ = expectation(op, val)
            if not isinstance(fields, dict) or not fields or not all(isinstance(k,str) and len(k)<=100 for k in fields):
                raise ValueError("Expectation requires non-empty literal fields")
            json.dumps(fields, allow_nan=False)
            validate_numbers(fields)
            needs_assertion = False
        elif op == "restart" and loaded and val is True:
            if needs_assertion:
                raise ValueError("Assert the current state before restarting")
            needs_assertion = True
        else:
            raise ValueError(f"Invalid operation: {op}")
    if needs_assertion:
        raise ValueError("A regression scenario must finish with an assertion")


# Compare the snapshot and project only the asserted top-level fields in the
# same browser observation. Differences are bounded, but a truncated diff
# still fails; typed undefined/nonfinite values never become JSON null.
COMPARE_SNAPSHOT = """(want) => {
    const source=window.__releaseGuard.snapshot();
    const typeOf=v=>v===null?'null':Array.isArray(v)?'array':
        typeof v==='number'&&!Number.isFinite(v)?'nonfinite':typeof v==='number'&&Number.isInteger(v)&&!Number.isSafeInteger(v)?'unsafe-integer':typeof v==='object'&&
        Object.getPrototypeOf(v)!==Object.prototype&&Object.getPrototypeOf(v)!==null?'non-json-object':typeof v;
    const safe=(v,depth=0)=>{
        const t=typeOf(v);
        if(t==='undefined'||t==='nonfinite'||t==='unsafe-integer'||t==='bigint'||t==='symbol'||t==='function'||t==='non-json-object')return String(v);
        if(t==='string')return v.length>2000?v.slice(0,2000)+'…':v;
        if(t!=='object'&&t!=='array')return v;
        if(depth>=8)return '[diagnostic depth limit]';
        if(t==='array')return v.slice(0,100).map(x=>safe(x,depth+1));
        return Object.fromEntries(Object.keys(v).slice(0,100).map(k=>[k,safe(v[k],depth+1)]));
    };
    const differences=[];
    let total=0;
    const next=(path,key)=>path+'/'+String(key).replace(/~/g,'~0').replace(/\\//g,'~1');
    const add=(path,kind,expected,actual,expectedType=typeOf(expected),actualType=typeOf(actual))=>{
        total++;
        if(differences.length<100)differences.push({path,kind,expected:safe(expected),actual:safe(actual),expected_type:expectedType,actual_type:actualType});
    };
    const compare=(actual,expected,path)=>{
        const at=typeOf(actual), et=typeOf(expected);
        if(at!==et){add(path,'type_mismatch',expected,actual);return;}
        if(at==='array'){
            if(actual.length!==expected.length)add(path,'length_mismatch',expected.length,actual.length,'number','number');
            for(let i=0;i<Math.min(actual.length,expected.length);i++){
                if(!Object.hasOwn(actual,i))add(next(path,i),'missing',expected[i],undefined, typeOf(expected[i]),'missing');
                else compare(actual[i],expected[i],next(path,i));
            }
        }else if(at==='object'){
            for(const k of Object.keys(expected)){
                if(!Object.hasOwn(actual,k))add(next(path,k),'missing',expected[k],undefined,typeOf(expected[k]),'missing');
                else compare(actual[k],expected[k],next(path,k));
            }
            for(const k of Object.keys(actual)){if(!Object.hasOwn(expected,k))add(next(path,k),'unexpected',undefined,actual[k],'missing',typeOf(actual[k]));}
        }else if(actual!==expected)add(path,'value_mismatch',expected,actual);
    };
    let actual;
    if(typeOf(source)!=='object'){add('','type_mismatch',want,'[invalid snapshot root]',typeOf(want),typeOf(source)); actual=null;}
    else {
        actual=Object.fromEntries(Object.keys(want).filter(k=>Object.hasOwn(source,k)).map(k=>[k,safe(source[k])]));
        for(const k of Object.keys(want)){
            if(!Object.hasOwn(source,k))add(next('',k),'missing',want[k],undefined,typeOf(want[k]),'missing');
            else compare(source[k],want[k],next('',k));
        }
    }
    return {ok:total===0,actual,differences,differences_total:total};
}"""


def xml_safe(value):
    """Preserve diagnostics while replacing characters unavailable in XML 1.0."""
    result = []
    for c in str(value):
        n = ord(c)
        if n in (9,10,13) or 32 <= n <= 0xD7FF or 0xE000 <= n <= 0xFFFD or 0x10000 <= n <= 0x10FFFF:
            result.append(c)
        else:
            result.append(f"\\u{n:04x}")
    return "".join(result)


def write_html_report(report, output):
    """Self-contained, escaped, static HTML; no script or remote assets."""
    esc = lambda value: html.escape(str(value), quote=True)
    pretty = lambda value: esc(json.dumps(value, ensure_ascii=False))
    status = "PASS" if report["passed"] else "FAIL"
    steps = report["steps"]
    success = sum(bool(step["passed"]) for step in steps)
    planned = report["planned_steps"]
    not_reached = planned-len(steps)
    rows = "".join(
        f'<tr><td>{step["n"]}</td><td>{esc(step["operation"])}</td>'
        f'<td><code>{esc(", ".join(step["detail"]) if isinstance(step.get("detail"),list) else step.get("detail") or "—")}</code></td>'
        f'<td>{esc(step.get("duration_ms","—"))}</td>'
        f'<td class="{"good" if step["passed"] else "bad"}">{"PASS" if step["passed"] else "FAIL"}</td></tr>'
        for step in steps
    )
    detail_rows = []
    total = 0
    for step in steps:
        total += step.get("differences_total", 0)
        for diff in step.get("differences", []):
            detail_rows.append(
                f'<tr><td>{step["n"]}</td><td><code>{esc(diff["path"] or "/")}</code></td>'
                f'<td>{esc(diff["kind"])}</td><td><pre>{pretty(diff["expected"])}</pre><small>{esc(diff["expected_type"])}</small></td>'
                f'<td><pre>{pretty(diff["actual"])}</pre><small>{esc(diff["actual_type"])}</small></td></tr>'
            )
    detail = (
        '<div class="scroll"><table><thead><tr><th>Step</th><th>Field</th><th>Difference</th><th>Expected</th><th>Actual</th></tr></thead><tbody>'
        + "".join(detail_rows) + f'</tbody></table></div><p>{len(detail_rows)} of {total} differences shown</p>'
        if detail_rows else '<p>No assertion differences recorded.</p>'
    )
    screenshot = next((name for name in ("failure.png", "final.png") if (output/name).is_file()), None)
    if screenshot:
        encoded = base64.b64encode((output/screenshot).read_bytes()).decode("ascii")
        visual = f'<p>{esc(screenshot)}</p><img alt="{esc(screenshot)}" src="data:image/png;base64,{encoded}">'
    else:
        visual = '<p>No browser screenshot was captured.</p>'
    errors = ''.join(
        f'<h3>{esc(label)} · {len(report[key])}</h3><pre>{esc(chr(10).join(report[key]) or "None")}</pre>'
        for label,key in (("Console/exception","console_errors"),("Lifecycle","lifecycle_errors"),("Blocked requests","blocked_requests"))
    )
    state_for = {step["n"]: ("pass" if step["passed"] else "fail") for step in steps}
    rail = "".join(
        f'<span class="segment {state_for.get(n,"pending")}" title="Step {n}: {state_for.get(n,"not reached")}" aria-hidden="true"></span>'
        for n in range(1, planned+1)
    )
    failed_step = next((step["n"] for step in steps if not step["passed"]), None)
    outcome = "All scenario steps passed." if report["passed"] else (
        f"State mismatch at step {failed_step}" if detail_rows else
        f"Scenario failed at step {failed_step}" if failed_step is not None else "Scenario did not pass."
    )
    failure_context = ""
    if not report["passed"] and report.get("failure_phase"):
        phase_text = report["failure_phase"].replace("_", " ")
        first_event = next((entries[0] for entries in (report["console_errors"],report["lifecycle_errors"],report["blocked_requests"]) if entries),None)
        failure_context = f'<p class="meta">Build: {esc(report.get("failure_build") or "—")} · Phase: {esc(phase_text)} · {esc(report.get("failure_category") or "unknown")}</p>'
        if first_event:
            failure_context += f'<p><code>{esc(first_event[:240])}</code></p>'
    vp = report["viewport"]
    builds = "".join(f'<li>{esc(name)}: {len(manifest)} files</li>' for name,manifest in report["manifests"].items())
    markup = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Godot Web Release Guard — {status}</title>
<style>
:root{{color-scheme:dark;font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif;background:#101214;color:#E9F0EC;--surface:#181B1E;--line:#343B3D;--muted:#A0ADA7;--green:#73E3AD;--red:#FF9FA0}}
*{{box-sizing:border-box}} body{{margin:0 auto;max-width:1160px;padding:34px 22px 48px}} 
header{{display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:22px}}
h1{{font-size:clamp(29px,4.2vw,48px);font-weight:770;letter-spacing:-.045em;line-height:1.04;margin:7px 0 0}}
h2{{font-size:20px;letter-spacing:-.025em;margin:0 0 12px}} h3{{font-size:14px;margin-bottom:6px}}
.meta,.eyebrow{{font:12px/1.4 ui-monospace,SFMono-Regular,Consolas,monospace;color:var(--muted);letter-spacing:.08em;text-transform:uppercase}}
.meta::before{{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--green);margin-right:9px;vertical-align:1px}}
.badge{{border:1px solid currentColor;border-radius:6px;padding:7px 13px;font:700 15px/1.5 ui-monospace,monospace;letter-spacing:.07em}}
.good{{color:var(--green)}} .bad{{color:var(--red)}} 
.outcome{{border-left:3px solid var(--red);background:#201B1D;padding:15px 18px;margin:20px 0 12px;border-radius:5px}}
.outcome.ok{{border-color:var(--green);background:#19251F}} .outcome h2{{font-size:24px;margin:3px 0 8px}} .outcome p{{margin:0;color:var(--muted)}}
.metrics{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0;border-bottom:1px solid var(--line);margin:16px 0 0}}
.metric{{padding:12px 15px 14px;border-right:1px solid var(--line);min-width:0;color:var(--muted);font:12px/1.5 ui-monospace,monospace}}
.metric:first-child{{padding-left:0}} .metric:last-child{{border-right:0}} .metric strong{{display:block;font:700 25px/1.25 system-ui,sans-serif;margin:5px 0;color:#E9F0EC;overflow-wrap:anywhere}}
.rail{{display:flex;gap:3px;margin:12px 0 7px}} .segment{{height:10px;flex:1;min-width:0;border-radius:2px;background:#353B3D}}
.segment.pass{{background:var(--green)}} .segment.fail{{background:var(--red)}} .legend{{display:flex;gap:20px;flex-wrap:wrap;font:12px/1.5 ui-monospace,monospace;color:var(--muted)}} .key::before{{display:inline-block;content:"";width:8px;height:8px;margin-right:6px;background:#616A68;border-radius:2px}} .key.pass::before{{background:var(--green)}} .key.fail::before{{background:var(--red)}}
section{{margin-top:22px;background:var(--surface);border:1px solid var(--line);padding:18px;border-radius:8px;min-width:0}}
table{{border-collapse:collapse;width:100%;text-align:left;min-width:510px}} th,td{{padding:9px 10px;border-bottom:1px solid #313639;vertical-align:top}}
th{{color:var(--muted);font:600 11px/1.4 ui-monospace,monospace;text-transform:uppercase;letter-spacing:.03em}} .scroll{{overflow-x:auto;max-width:100%}}
pre,code{{white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word}} pre{{margin:0;font:13px/1.5 ui-monospace,monospace}} small{{color:var(--muted)}} img{{max-width:100%;height:auto;border-radius:5px}}
details{{margin-top:10px}} summary{{color:var(--muted);cursor:pointer;font-size:13px}} footer{{margin-top:24px;color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:16px}}
@media(max-width:600px){{body{{padding:20px 13px 32px}}.metrics{{grid-template-columns:repeat(2,minmax(0,1fr))}}.metric:nth-child(2){{border-right:0}}.metric:nth-child(3){{padding-left:0}}section{{padding:13px}} .rail{{gap:1px}}}}
</style></head>
<body><header><div><div class="meta">GODOT WEB RELEASE GUARD / CHECK REPORT</div><h1>Release verification.</h1></div><div class="badge {'good' if report['passed'] else 'bad'}">{status}</div></header>
<div class="outcome {'ok' if report['passed'] else 'failed'}"><div class="eyebrow">Release verdict</div><h2>{esc(outcome)}</h2><p>{success} of {planned} steps passed · {len(steps)} reached</p>{failure_context}<details><summary>Raw diagnostic</summary><pre>{esc(report['error'] or 'None')}</pre></details></div>
<div class="rail" role="img" aria-label="{success} passed, {len(steps)-success} failed, {not_reached} not reached">{rail}</div>
<div class="legend"><span class="key pass">{success} passed</span><span class="key fail">{len(steps)-success} failed</span><span class="key">{not_reached} not reached</span></div>
<div class="metrics"><div class="metric">Passed / planned<strong>{success} / {planned}</strong><small>{len(steps)} reached · {not_reached} not reached</small></div>
<div class="metric">Viewport<strong>{vp['width']} × {vp['height']}</strong></div>
<div class="metric">Input<strong>{esc(report['input'])}</strong></div>
<div class="metric">Duration<strong>{report['duration_seconds']:.2f} s</strong></div></div>
<section><h2>Expected vs actual</h2>{detail}</section>
<section><h2>Step timeline</h2><p>{not_reached} not reached</p><div class="scroll"><table><thead><tr><th>Step</th><th>Operation</th><th>Detail</th><th>Duration (ms)</th><th>Result</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section><h2>Browser evidence</h2>{visual}</section>
<section><h2>Browser diagnostics</h2>{errors}</section>
<section><h2>Build manifests</h2><ul>{builds}</ul><p>File hashes are included in the companion JSON report.</p></section>
<footer>Local synthetic/test run. Reports may contain test state and screenshots; inspect before sharing. A passing scenario is not a universal compatibility or security guarantee.</footer>
</body></html>"""
    (output/"report.html").write_text(markup,encoding="utf-8")


class ReleaseServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        self.root = None
        super().__init__(("127.0.0.1",0), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.serve_file(send_body=True)

    def do_HEAD(self):
        self.serve_file(send_body=False)

    def serve_file(self, send_body):
        path = resolve_file(self.server.root, self.path)
        if path is None:
            self.send_error(404)
            return
        self.send_response(200)
        mime = {".wasm":"application/wasm", ".js":"text/javascript", ".mjs":"text/javascript", ".pck":"application/octet-stream"}.get(path.suffix.lower())
        self.send_header("Content-Type", mime or mimetypes.guess_type(path)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(path.stat().st_size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.end_headers()
        if not send_body:
            return
        try:
            with path.open("rb") as f:
                while data := f.read(1024*1024):
                    self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


def validate_strict_migration(builds, manifests, steps):
    roots = [Path(path).resolve() for path in builds.values()]
    if len(roots) < 2 or len(set(roots)) != len(roots):
        raise ValueError("Strict migration requires distinct build directories")
    if len({json.dumps(value, sort_keys=True) for value in manifests.values()}) != len(roots):
        raise ValueError("Strict migration requires distinct build manifests")
    versions = {}
    identity_field = None
    current = None
    for i, step in enumerate(steps):
        if "load" in step:
            current = step["load"]
        elif "restart" not in step:
            continue
        if i+1 >= len(steps):
            raise ValueError("Strict migration requires a version assertion after load/restart")
        op, val = next(iter(steps[i+1].items()))
        if op not in ("expect", "expect_stable"):
            raise ValueError("Strict migration requires an immediate version assertion after load/restart")
        fields, _ = expectation(op, val)
        if identity_field is None:
            identity_field = "build_id" if "build_id" in fields else "version"
        value = fields.get(identity_field)
        if type(value) not in (str,int) or value == "":
            raise ValueError("Strict migration requires a literal build_id or version")
        if current in versions and versions[current] != value:
            raise ValueError("Strict migration version changed on reopening the same build")
        versions[current] = value
    if set(versions) != set(builds) or len(set(versions.values())) != len(builds):
        raise ValueError("Strict migration must load all declared builds using unique versions")


def run_scenario(builds, steps, output, chromium_path=None, timeout_ms=10000, settle_ms=500, viewport=(960,540), touch=False, strict_migration=False):
    from playwright.sync_api import sync_playwright
    if chromium_path is not None and not Path(chromium_path).is_file():
        raise ValueError("Chromium executable not found; install Chromium or select a valid path")
    if not isinstance(viewport,(tuple,list)) or len(viewport)!=2 or not all(type(v) is int and 240<=v<=3840 for v in viewport):
        raise ValueError("Viewport width and height must be integers between 240 and 3840")
    if type(touch) is not bool:
        raise ValueError("Touch must be a boolean")
    width,height=viewport
    if type(timeout_ms) is not int or not 100 <= timeout_ms <= 120000:
        raise ValueError("timeout_ms must be between 100 and 120000")
    if type(settle_ms) is not int or not 100 <= settle_ms <= 5000:
        raise ValueError("settle_ms must be between 100 and 5000")
    manifests = {key:manifest(path) for key,path in builds.items()}
    validate_steps(steps, set(builds))
    if strict_migration:
        validate_strict_migration(builds, manifests, steps)
    output = Path(output).resolve()
    if any(output.is_relative_to(Path(build).resolve()) for build in builds.values()):
        raise ValueError("Report output must be outside served build directories")
    output.mkdir(parents=True,exist_ok=False)
    report = {"report_schema":2,"planned_steps":len(steps),"passed":False,"steps":[],"error":None,"failure_category":None,"failure_phase":None,"failure_build":None,"blocked_requests":[],"console_errors":[],"lifecycle_errors":[],"settle_ms":settle_ms,"timeout_ms":timeout_ms,"strict_migration":strict_migration,"viewport":{"width":width,"height":height},"input":"touch" if touch else "mouse","manifests":manifests}
    started = time.monotonic()
    phase = "setup"
    active_build = None

    def mark_failure(exc):
        report["passed"] = False
        if report["error"] is not None:
            return
        report["error"] = str(exc)
        report["failure_phase"] = phase
        report["failure_build"] = active_build
        if any(report[k] for k in ("console_errors","blocked_requests","lifecycle_errors")):
            category = "runtime"
        elif phase in ("setup","launch"):
            category = "setup"
        elif phase == "assertion":
            category = "assertion"
        elif phase == "target":
            category = "target"
        else:
            category = "runtime"
        report["failure_category"] = category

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
                try:
                    page.wait_for_timeout(settle_ms)
                except Exception:
                    check_health()
                    raise
                check_health()

            def close_current():
                nonlocal context
                if context is None:
                    return
                if lifecycle is not None:
                    lifecycle["closing"] = True
                closing = context
                context = None
                closing.close()

            try:
                def start(build):
                    nonlocal context,page,lifecycle,phase,active_build
                    if context is not None:
                        phase="transition_observation"
                        settle()
                        close_current()
                        check_health()
                    active_build=build
                    phase="launch"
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
                    phase="navigation"
                    page.goto(origin+"/",wait_until="domcontentloaded",timeout=max(30000,timeout_ms))
                    phase="adapter_ready"
                    try:
                        page.wait_for_function("() => typeof window.__releaseGuard?.snapshot === 'function' && typeof window.__releaseGuard?.targets === 'function'",timeout=timeout_ms)
                    except Exception as exc:
                        raise RuntimeError("QA adapter did not become ready") from exc
                current = None
                for index,step in enumerate(steps,1):
                    op,val = next(iter(step.items()))
                    record={"n":index,"operation":op,"passed":False,"detail":list(expectation(op,val)[0]) if op in ("expect","expect_stable") else (val if op in ("load","click") else None)}
                    report["steps"].append(record)
                    step_started=time.monotonic()
                    try:
                        if op=="load":
                            current=val
                            start(current)
                        elif op=="restart":
                            start(current)
                        elif op=="click":
                            phase="target"
                            deadline=time.monotonic()+timeout_ms/1000
                            while True:
                                coord=page.evaluate("(key) => window.__releaseGuard.targets()[key] ?? null",val)
                                check_health()
                                if isinstance(coord,list) and len(coord)==2 and all(type(v) in (float,int) and math.isfinite(v) for v in coord) and 0<=coord[0]<width and 0<=coord[1]<height:
                                    break
                                if time.monotonic()>=deadline:
                                    raise RuntimeError(f"Missing or invalid target: {val}")
                                page.wait_for_timeout(50)
                            if touch:
                                page.touchscreen.tap(*coord)
                            else:
                                page.mouse.click(*coord)
                        elif op in ("expect", "expect_stable"):
                            phase="assertion"
                            fields, stable_ms = expectation(op, val)
                            try:
                                deadline = time.monotonic() + (timeout_ms + stable_ms) / 1000
                                stable_since = None
                                if stable_ms:
                                    record["stable_ms"] = stable_ms
                                while True:
                                    observed = page.evaluate(COMPARE_SNAPSHOT,fields)
                                    now = time.monotonic()
                                    check_health()
                                    if observed["ok"]:
                                        if stable_since is None:
                                            stable_since = now
                                        if (now-stable_since)*1000 >= stable_ms:
                                            break
                                    else:
                                        stable_since = None
                                    if now >= deadline:
                                        record["expected"]=fields
                                        record["actual"]=observed["actual"]
                                        record["differences"]=observed["differences"]
                                        record["differences_total"]=observed["differences_total"]
                                        if observed["ok"]:
                                            raise RuntimeError("State did not remain stable for the requested interval")
                                        raise RuntimeError(f"State mismatch. Expected {fields!r}; actual {observed['actual']!r}")
                                    page.wait_for_timeout(50)
                            except Exception:
                                check_health()
                                raise
                        check_health()
                        record["passed"]=True
                    finally:
                        record["duration_ms"]=round((time.monotonic()-step_started)*1000,1)
                phase="final_observation"
                settle()
                page.screenshot(path=str(output/"final.png"))
                check_health()
                phase="close"
                close_current()
                check_health()
                report["passed"]=True
            except Exception as exc:
                mark_failure(exc)
                if page and not page.is_closed():
                    try:
                        page.screenshot(path=str(output/"failure.png"),timeout=2000)
                    except Exception:
                        pass
            finally:
                try:
                    close_current()
                except Exception as exc:
                    phase="close"
                    mark_failure(exc)
    except Exception as exc:
        mark_failure(exc)
    finally:
        server.shutdown()
        server.server_close()
    report["duration_seconds"]=round(time.monotonic()-started,3)
    (output/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    suite=ET.Element("testsuite",name="release-guard",tests="1",failures=str(int(not report["passed"])),time=str(report["duration_seconds"]))
    case=ET.SubElement(suite,"testcase",name="release scenario")
    if not report["passed"]:
        ET.SubElement(case,"failure",message=xml_safe(report["error"] or "Failed")).text=xml_safe(report["error"] or "Failed")
    ET.ElementTree(suite).write(output/"junit.xml",encoding="utf-8",xml_declaration=True)
    write_html_report(report,output)
    return report


def run_doctor(output, chromium_path, timeout_ms, settle_ms, viewport, touch):
    """Check a tiny authorized synthetic build; any failure is an environment error."""
    with tempfile.TemporaryDirectory(prefix="release-guard-doctor-") as directory:
        root = Path(directory)
        build = root / "build"
        build.mkdir()
        (build / "index.html").write_text(
            '<!doctype html><button id="collect">Collect</button><script>'
            'const b=document.querySelector("#collect");'
            "b.onclick=()=>localStorage.setItem('doctor-coin',1);"
            "window.__releaseGuard={snapshot:()=>({coin:Number(localStorage.getItem('doctor-coin')||0)}),"
            'targets:()=>{const r=b.getBoundingClientRect();return {collect:[r.x+r.width/2,r.y+r.height/2]}}};'
            '</script>', encoding="utf-8")
        steps = [{"load":"doctor"},{"expect":{"coin":0}},{"click":"collect"},
                 {"expect":{"coin":1}},{"restart":True},{"expect":{"coin":1}}]
        try:
            report = run_scenario({"doctor":build}, steps, output or root/"report", chromium_path,
                                  timeout_ms=timeout_ms, settle_ms=settle_ms, viewport=viewport, touch=touch)
        except Exception as exc:
            print(f"Doctor setup error: {exc}")
            return 2
        if report["passed"]:
            print("Doctor PASS: browser launch, local test page, click and persistent restart.")
            if output:
                print(f"Report: {Path(output).resolve()}")
            return 0
        print(f"Doctor environment check failed: {report['error']}")
        if output:
            print(f"Report: {Path(output).resolve()}")
        return 2


def run_demo(output, chromium_path, timeout_ms, settle_ms, viewport, touch):
    """Run a positive and deliberate schema regression; never use game or user saves."""
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="release-guard-demo-") as directory:
        root = Path(directory)
        for name, version, migrate in (("v1", 1, False), ("v2", 2, True), ("v2-broken", 2, False)):
            build = root / name
            build.mkdir()
            migration = "if(save.saved_schema===1){save.saved_schema=2;write();}" if migrate else ""
            (build / "index.html").write_text(
                '<!doctype html><meta charset="utf-8"><title>Synthetic migration</title>'
                '<h1 id="summary"></h1><button id="collect">Collect a coin</button><script>'
                f'const version={version};'
                'let save=JSON.parse(localStorage.getItem("demo-save")||'
                'JSON.stringify({coins:0,saved_schema:1}));'
                'function write(){localStorage.setItem("demo-save",JSON.stringify(save))}'
                + migration +
                'function render(){document.querySelector("#summary").textContent='
                '"Build "+version+" | Saved schema "+save.saved_schema+" | Coins "+save.coins;}'
                'const b=document.querySelector("#collect");b.onclick=()=>{save.coins++;write();render()};'
                'render();window.__releaseGuard={snapshot:()=>({version,...save}),'
                'targets:()=>{const r=b.getBoundingClientRect();return {collect:[r.x+r.width/2,r.y+r.height/2]}}};'
                '</script>', encoding="utf-8")
        steps = [{"load":"v1"},{"expect":{"version":1,"coins":0,"saved_schema":1}},
                 {"click":"collect"},{"expect":{"version":1,"coins":1,"saved_schema":1}},
                 {"restart":True},{"expect":{"version":1,"coins":1,"saved_schema":1}},
                 {"load":"v2"},{"expect":{"version":2,"coins":1,"saved_schema":2}},
                 {"restart":True},{"expect":{"version":2,"coins":1,"saved_schema":2}}]
        reports = {}
        for case, v2 in (("healthy","v2"), ("known-broken","v2-broken")):
            reports[case] = run_scenario(
                {"v1":root/"v1", "v2":root/v2}, steps, output/case, chromium_path,
                timeout_ms=timeout_ms, settle_ms=settle_ms, viewport=viewport, touch=touch,
                strict_migration=True)
    positive, negative = reports["healthy"], reports["known-broken"]
    last = negative["steps"][-1] if negative["steps"] else {}
    expected_difference = any(d["path"] == "/saved_schema" and d["expected"] == 2 and d["actual"] == 1
                              for d in last.get("differences", []))
    expected_failure = (not negative["passed"] and negative["failure_category"] == "assertion"
                        and negative["failure_build"] == "v2" and last.get("n") == 8
                        and expected_difference and not any(negative[k] for k in
                        ("console_errors", "blocked_requests", "lifecycle_errors")))
    passed = positive["passed"] and expected_failure
    result = {"passed":passed, "browser_engine":"chromium",
              "healthy_passed":positive["passed"], "expected_regression_detected":expected_failure}
    (output/"demo.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (output/"index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
        '<title>Release Guard demo</title><style>body{font:17px system-ui;max-width:720px;margin:32px auto;padding:16px;'
        'background:#101615;color:#edf5ef}a{color:#70edb0}</style>'
        f'<h1>Demo validation: {"PASS" if passed else "FAILED"}</h1>'
        f'<p>Browser engine: Chromium · Synthetic localStorage fixture, not a Godot game.</p>'
        f'<p><a href="healthy/report.html">Working migration</a>: {"PASS" if positive["passed"] else "FAIL"}.</p>'
        f'<p><a href="known-broken/report.html">Deliberately broken migration</a>: '
        f'{"expected schema assertion failed" if expected_failure else "unexpected result"}.</p>'
        '<p>The demonstration passes only when the working migration survives restart and the broken migration '
        'fails for the expected saved-schema mismatch. It does not certify your game.</p></html>', encoding="utf-8")
    print(f'Demo validation {"PASS" if passed else "FAIL"}: healthy migration and deliberate regression; {output/"index.html"}')
    if any(r["failure_category"] == "setup" for r in reports.values()):
        return 2
    return 0 if passed else 1


def read_suite(path, output):
    root = path.resolve().parent
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(data, dict) or set(data) != {"cases"} or not isinstance(data["cases"], list) or not 1 <= len(data["cases"]) <= 32:
        raise ValueError("Suite must contain 1–32 cases")
    ids = set()
    for case in data["cases"]:
        if not isinstance(case, dict) or not {"id", "scenario"} <= set(case) <= {"id", "scenario", "strict_migration"}:
            raise ValueError("Each suite case requires id, scenario and optional strict_migration")
        name = case["id"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name) or name.casefold() in ids:
            raise ValueError("Provide unique case IDs (case-insensitive, 1–64 ASCII letters, digits, hyphens or underscores)")
        ids.add(name.casefold())
    def local(value, base):
        if not isinstance(value, str) or not value or any(c in value for c in "\r\n\0"):
            raise ValueError("Suite paths must be local relative paths")
        relative = Path(value)
        resolved = (base / relative).resolve()
        if relative.is_absolute() or relative.drive or resolved == root or not resolved.is_relative_to(root):
            raise ValueError("Suite paths must remain inside the suite directory")
        return resolved
    cases = []
    for case in data["cases"]:
        strict = case.get("strict_migration", False)
        if type(strict) is not bool:
            raise ValueError("strict_migration must be a boolean")
        source = local(case["scenario"], root)
        scenario = read_scenario(source)
        builds = {key: local(value, source.parent) for key, value in scenario["builds"].items()}
        if any(output.is_relative_to(build) for build in builds.values()):
            raise ValueError("Suite output must be outside every served build directory")
        cases.append((case["id"], builds, scenario["steps"], strict))
    return cases


def run_suite(path, output, chromium_path, timeout_ms, settle_ms, viewport, touch):
    output = output.resolve()
    if output.exists():
        raise ValueError("Suite output must be a new directory")
    cases = read_suite(path, output)
    if chromium_path is not None and not Path(chromium_path).is_file():
        raise ValueError("Chromium executable not found; install Chromium or select a valid path")
    output.mkdir(parents=True, exist_ok=False)
    entries = []
    started = time.monotonic()
    for name, builds, steps, strict in cases:
        directory = "case-" + name
        entry = {"id":name,"status":"error","failure_category":"setup","report_dir":None}
        try:
            result = run_scenario(builds, steps, output / directory, chromium_path,
                                  timeout_ms=timeout_ms, settle_ms=settle_ms, viewport=viewport,
                                  touch=touch, strict_migration=strict)
            category = result.get("failure_category")
            entry.update(status="pass" if result["passed"] else ("error" if category == "setup" else "fail"),
                         failure_category=category, report_dir=directory,
                         steps_passed=sum(step["passed"] for step in result["steps"]),
                         planned_steps=result["planned_steps"])
        except Exception as exc:
            entry["error"] = str(exc)
        entries.append(entry)
    counts = {status: sum(item["status"] == status for item in entries) for status in ("pass","fail","error")}
    report = {"suite_schema":1,"passed":counts["pass"] == len(entries),"counts":counts,"cases":entries,
              "duration_seconds":round(time.monotonic()-started,3)}
    (output / "report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    junit = ET.Element("testsuite",name="release-guard-suite",tests=str(len(entries)),failures=str(counts["fail"]),errors=str(counts["error"]),time=str(report["duration_seconds"]))
    rows = []
    for item in entries:
        test = ET.SubElement(junit,"testcase",name=item["id"])
        status = item["status"]
        if status != "pass":
            ET.SubElement(test,"error" if status == "error" else "failure",message=xml_safe(item.get("error") or item["failure_category"] or status))
        link = f'<a href="{item["report_dir"]}/report.html">Inspect report</a>' if item["report_dir"] else "No case report"
        rows.append(f'<tr><td>{html.escape(item["id"])}</td><td class="{status}">{status.upper()}</td><td>{link}</td></tr>')
    ET.ElementTree(junit).write(output / "junit.xml",encoding="utf-8",xml_declaration=True)
    label = "PASS" if report["passed"] else "NOT READY"
    markup = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>Release matrix</title><style>body{{background:#101615;color:#edf5ef;font:16px system-ui;margin:clamp(16px,5vw,64px)}} h1{{font-size:clamp(26px,5vw,40px)}} table{{border-collapse:collapse;width:100%;max-width:900px}}th,td{{padding:14px 8px;text-align:left;border-bottom:1px solid #35443f;overflow-wrap:anywhere}} a,.pass{{color:#70edb0}}.fail,.error{{color:#ffb1a8}}</style><h1>{label} · Release matrix</h1><p>{counts['pass']} passed · {counts['fail']} failed · {counts['error']} setup errors</p><table><thead><tr><th>Case</th><th>Status</th><th>Evidence</th></tr></thead><tbody>{''.join(rows)}</tbody></table></html>'''
    (output / "report.html").write_text(markup,encoding="utf-8")
    print(f"Suite {label}: {counts['pass']}/{len(entries)} passed, {counts['fail']} failed, {counts['error']} setup errors")
    return 2 if counts["error"] else (0 if report["passed"] else 1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scenario",type=Path)
    mode.add_argument("--suite",type=Path,help="Run an ordered release matrix with a fresh profile per case")
    mode.add_argument("--doctor",action="store_true",help="Check Chromium and isolated local persistence; not a game test")
    mode.add_argument("--demo",action="store_true",help="Compare healthy and deliberately broken synthetic migrations")
    parser.add_argument("--output",type=Path,help="New report directory (required for scenario, optional for doctor)")
    parser.add_argument("--chromium")
    parser.add_argument("--timeout-ms", type=int, default=10000, help="Adapter, target and assertion timeout (100–120000 ms, default 10000)")
    parser.add_argument("--settle-ms", type=int, default=500, help="Observe browser errors before transitions/end (100–5000 ms, default 500)")
    parser.add_argument("--viewport", default="960x540", help="Browser viewport in CSS pixels WIDTHxHEIGHT (240–3840 each)")
    parser.add_argument("--strict-migration", action="store_true", help="Require distinct builds and version assertions after every load and restart")
    parser.add_argument("--touch", action="store_true", help="Activate named targets with emulated Chromium touch input")
    args=parser.parse_args()
    try:
        dimensions=args.viewport.lower().split("x")
        if len(dimensions)!=2 or not all(v.isascii() and v.isdigit() for v in dimensions):
            raise ValueError("Viewport must be WIDTHxHEIGHT, e.g. 844x390")
        viewport=tuple(map(int,dimensions))
        if args.doctor:
            if args.strict_migration:
                raise ValueError("Doctor does not run migration scenarios")
            return run_doctor(args.output,args.chromium,args.timeout_ms,args.settle_ms,viewport,args.touch)
        if args.output is None:
            raise ValueError("--output is required with --scenario, --suite or --demo")
        if args.demo:
            if args.strict_migration:
                raise ValueError("Demo always runs strict migration scenarios")
            return run_demo(args.output,args.chromium,args.timeout_ms,args.settle_ms,viewport,args.touch)
        if args.suite:
            if args.strict_migration:
                raise ValueError("Set strict_migration per suite case")
            return run_suite(args.suite,args.output,args.chromium,args.timeout_ms,args.settle_ms,viewport,args.touch)
        data=read_scenario(args.scenario)
        builds={key:args.scenario.parent/path for key,path in data["builds"].items()}
        report=run_scenario(builds,data["steps"],args.output,args.chromium,timeout_ms=args.timeout_ms,settle_ms=args.settle_ms,viewport=viewport,touch=args.touch,strict_migration=args.strict_migration)
        print("PASS" if report["passed"] else f"FAIL: {report['error']}")
        return 0 if report["passed"] else (2 if report.get("failure_category")=="setup" else 1)
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 2

if __name__=="__main__":
    raise SystemExit(main())
