# Integrate with a Godot game

The runner observes two **local, disposable QA exports**. It does not import your source project, perform purchases, use logged-in accounts or automatically change saves. Use a separate test profile and synthetic progress.

## 1. Add the test-build adapter

Copy [ReleaseGuardAdapter.gd](../examples/consumer/game/ReleaseGuardAdapter.gd) into your Godot project. Keep the adapter instance alive, for example on the root scene or an autoload:

```gdscript
const Guard = preload("res://ReleaseGuardAdapter.gd")
var guard = Guard.new()

func _ready() -> void:
    if Guard.enabled():
        if not guard.install(qa_snapshot, {"collect": $CollectButton}):
            push_error("Could not install QA adapter")

func qa_snapshot() -> Dictionary:
    # Observe your actual test game's state. Do not copy real accounts or tokens.
    return {"coins": coins, "version": release_number}

func _exit_tree() -> void:
    guard.uninstall()
```

This example assumes existing `coins`, `release_number` and `CollectButton` in your game. See the [complete runnable consumer fixture](../examples/consumer/game/Main.gd) for a minimal implementation.

The adapter uses the named visible Control's actual center transformed into its root viewport, then the viewport's final transform (including stretch and letterbox offsets) and the Web canvas's CSS rectangle. It does not press buttons from inside the engine; the runner uses browser input. Hidden, detached, zero-size and off-viewport controls are omitted. A visible disabled Control may intentionally be returned so a scenario can assert that clicking it has no effect.

The tested contract is one canvas, a root-window Control UI and an unrotated/uncropped Web canvas. The reference fixture is tested locally at 960×540 with mouse and 568×320, 844×390 and 1024×768 with emulated touch, including edge buttons with Godot letterboxing; official CI repeats these checks. SubViewport, custom canvas CSS transforms, physical mobile devices and arbitrary UI frameworks are not certified by this example. For a different layout, supply your own documented adapter.

## 2. Export two QA releases

In a dedicated Web export preset, add the custom feature `release_guard_qa` (see [Godot feature tags](https://docs.godotengine.org/en/stable/tutorials/export/feature_tags.html)). The adapter refuses to install unless both `web` and that feature are present. Do **not** add the custom feature to public production presets. Retain the old build and export the candidate build into separate directories.

Use your existing saving system. Ensure any native FileAccess writes have actually completed before asserting durable state and restarting. The [native fixture](../demo/scenario-native.json) demonstrates the separate durability check for the reference Godot version.

## 3. Run a gate

Install the runner from a reviewed repository checkout (`python -m pip install .`) and install Chromium (`python -m playwright install chromium`). Create a scenario with paths relative to its JSON file:

```json
{
  "builds": {"v1":"build/old","v2":"build/new"},
  "steps": [
    {"load":"v1"},
    {"expect":{"coins":0}},
    {"click":"collect"},
    {"expect":{"coins":1}},
    {"restart":true},
    {"expect":{"coins":1}},
    {"load":"v2"},
    {"expect":{"coins":1}}
  ]
}
```

```bash
godot-release-guard --scenario qa/scenario.json --output reports/web-release
# Optional independent run on a different viewport with Chromium touch:
godot-release-guard --scenario qa/scenario.json --output reports/web-wide-touch --viewport 844x390 --touch
```

The runner returns a failing exit status on an assertion, error, missing adapter or blocked request. Open the self-contained `report.html` in the output directory to inspect the outcome and field differences; consult `report.json` or JUnit for tooling. Retain reports privately; they can contain test game state and screenshots.

## Reproduce the complete consumer fixture

Install Godot 4.8 and matching Web templates, then run:

```bash
python examples/consumer/build.py
godot-release-guard --scenario examples/consumer/scenario.json --output reports/consumer
python examples/consumer/check_production.py
```

The fixture moves the actual button between v1 and v2, so the same logical target must resolve to a different position. The scenario proves persistence after browser restart and migration. The separate production-like export removes the custom feature and the test checks ordinary input still works with all three adapter globals absent. The readiness signal in this **synthetic fixture only** is not needed in a real game.

For GitHub Actions, copy the installation and release-gate steps from [consumer-ci.example.yml](consumer-ci.example.yml) and supply your own old/new export steps and reviewed package commit. The repo's official Godot export workflow independently builds and tests the runnable fixture.
