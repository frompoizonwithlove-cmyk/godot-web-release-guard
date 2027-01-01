"""Synthetic browser build for the reusable action's independent consumer test."""
import json
from pathlib import Path

root = Path("action-consumer")
root.mkdir(exist_ok=False)
for name, version, bad in (("v1", 1, False), ("v2", 2, False), ("v2-broken", 2, True)):
    build = root / name
    build.mkdir()
    reset = "localStorage.removeItem('fixture-coins');" if bad else ""
    (build / "index.html").write_text(
        '<!doctype html><button id="collect">Collect</button><script>'
        + reset +
        "const button=document.querySelector('#collect');"
        "button.onclick=()=>localStorage.setItem('fixture-coins',1);"
        "window.__releaseGuard={snapshot:()=>({coins:Number(localStorage.getItem('fixture-coins')||0),version:"
        + str(version) +
        "}),targets:()=>{const r=button.getBoundingClientRect();return {collect:[r.x+r.width/2,r.y+r.height/2]}}};"
        "</script>", encoding="utf-8")
steps = [{"load":"v1"},{"expect":{"coins":0,"version":1}},{"click":"collect"},
         {"expect":{"coins":1,"version":1}},{"restart":True},{"expect":{"coins":1,"version":1}},
         {"load":"v2"},{"expect_stable":{"fields":{"coins":1,"version":2},"ms":500}},
         {"restart":True},{"expect_stable":{"fields":{"coins":1,"version":2},"ms":500}}]
for name, target in (("pass","v2"),("fail","v2-broken")):
    (root / f"{name}.json").write_text(json.dumps({"builds":{"v1":"v1","v2":target},"steps":steps}), encoding="utf-8")

(root / "suite.json").write_text(json.dumps({"cases":[{"id":"known-broken","scenario":"fail.json","strict_migration":True},{"id":"healthy-update","scenario":"pass.json","strict_migration":True}]}),encoding="utf-8")
