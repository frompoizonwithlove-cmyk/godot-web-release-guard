# Usage guide

## Why Release Guard?

A game might pass engine-level unit tests, yet lose progress after a browser restart or web update. Release Guard runs a small, repeatable release scenario against **real local web builds** in Chromium. It checks state before and after restart or migration, collects browser errors, blocks unexpected external requests, and produces evidence you can inspect.

This is an independent community project, not affiliated with or endorsed by Godot Engine or OpenAI. It complements in-engine testing tools like GUT and GdUnit4; it does not replace them.

| Check | What the runner does |
|---|---|
| Release migration | Serves version A and B at the same origin; keeps the same isolated browser profile |
| Profile isolation | Drives your QA adapter and compares literal expected states |
| Restart recovery | Closes and reopens the browser instead of merely refreshing |
| Runtime regressions | Fails on browser-context console errors and uncaught exceptions, observed page/context lifecycle failures, missing adapter, blocked requests, or mismatches |
| Evidence | Writes self-contained HTML, structured JSON, JUnit XML, SHA-256 file manifest, and final/failure screenshot |

## Quick start

Requirements: Python 3.11+ and Chromium. From a clone of this repository:

```bash
python -m pip install .
python -m playwright install chromium
python tools/smoke.py --check-installed
```

On Linux, if browser system dependencies are missing, use `python -m playwright install --with-deps chromium`. Install inside a virtual environment if your machine manages Python globally. The smoke command automatically finds the installed Chromium, runs the complete test suite, rejects any skipped tests, then invokes the installed CLI in a temporary directory with a six-step browser persistence scenario. Use `--chromium /path/to/chromium` to test a specific browser executable.

The installable CLI is `godot-release-guard`. Version 0.1.1 is installed from the repository or a reviewed CI-built wheel, not from PyPI. The original `python release_guard.py` command still works.

For fast core-only development checks, `python -m unittest discover -s tests -v` may skip browser tests unless `RELEASE_GUARD_BROWSER` is set. Such a run is not a full release smoke result. Use `python tools/smoke.py` for full source validation.

### Quick environment diagnosis

```bash
godot-release-guard --doctor
godot-release-guard --doctor --output reports/doctor
```

Doctor checks Chromium launch, a local synthetic page, a real control click and persistence after restarting the browser in an isolated profile. No game files or existing saves are read. It exits 0 on success and 2 for an environment/setup failure. The optional report directory must be new; without it the diagnostic report is temporary. Doctor does not validate game behavior or migrations.

## Quick reproducible migration demo

```bash
godot-release-guard --demo --output reports/demo
```

No Godot export is needed. The demo creates two disposable localStorage scenarios: one working update and one deliberately skipped schema migration, each with a fresh profile. Open `reports/demo/index.html` to compare the reports. Success means the healthy case survived restart and the negative case failed at the expected schema assertion without unrelated diagnostics. Exit 0 means both expectations were met, 1 means an unexpected scenario result, and 2 means invalid input/setup. The output directory must be new. This is a runner smoke demonstration, not Godot or game certification. See the [actual Godot reports](evidence/proof/) for historical evidence from official CI.

## Release matrix

Use `--suite` instead of `--scenario` when several fresh-install or migration routes must pass before release. A suite manifest is a JSON object with 1–32 named cases, each pointing to a scenario file relative to the manifest. Example:

```json
{
  "cases": [
    {"id":"fresh-v3", "scenario":"fresh.json"},
    {"id":"v1-to-v3", "scenario":"old.json", "strict_migration":true},
    {"id":"v2-to-v3", "scenario":"recent.json", "strict_migration":true}
  ]
}
```

```bash
godot-release-guard --suite suite.json --output reports/matrix
```

Case IDs are case-insensitively unique ASCII names of at most 64 characters. Scenario and build paths must resolve inside the suite manifest's directory; the new output folder must be outside every served build. Each case runs sequentially in a fresh temporary browser profile; only declared scenarios preserve state across versions within a single case. `strict_migration` is per-case, allowing an ordinary single-build fresh-install case alongside strict multi-build cases. The matrix continues after case failures and preserves reports for reached cases. The root contains `report.html`, `report.json` and `junit.xml`; the HTML links each available case report. Exit 0 means every case passed, 1 means at least one game test failed, and 2 means configuration/environment error (including a case setup failure). A suite checks only explicit scenarios, not every possible older save or arbitrary unknown bugs.

## Godot demo

The example uses deliberately synthetic profiles and a tiny coin counter. It has two save schemas and a QA-only corruption button. The demo is not a game product and uses no personal data.

1. Install Godot 4.8 and matching Web export templates via the editor.
2. Run `python demo/build_demo.py` to export the two local builds.
3. Run a regression scenario:

```bash
godot-release-guard --scenario demo/scenario.json --output reports/migration
godot-release-guard --scenario demo/scenario-corrupt.json --output reports/corruption
```

Use a new report directory for each run. Optional `--chromium /path/to/chromium` selects a local browser executable. The same browser profile is used only within a single scenario. Choose a CSS-pixel size with `--viewport 844x390` and emulated touch activation with `--touch`. The report records both. Default is 960×540 mouse; touch is Chromium emulation, not a physical mobile device or mobile user agent. Each separate run creates a fresh disposable profile. Set `--timeout-ms 30000` for heavier Web builds (default 10000; accepted 100–120000 ms). The adapter, named-target readiness, and assertions are polled within this timeout; a target must expose only currently actionable coordinates. A bounded observation interval of 500 ms before each restart/release change and before the final verdict catches delayed browser errors; set `--settle-ms 1000` for a longer observation interval (100–5000 ms). It is not proof of indefinite runtime stability. Uncaught exceptions and console errors are monitored across pages in the browser context, including popups. Warnings and benign popup closure are allowed. Unexpected primary page/context closure or a page crash fails the run.

The source-only example excludes Godot engine binaries and Web templates. [Official-export CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53199808013) builds the demo with the official Godot 4.8 distributions and tests normal migration and corrupt-save preservation with both localStorage and native FileAccess, alongside two deliberately broken migrations. See [verification](verification.md) for exact evidence and limits.

<div align="center">
<img src="evidence/migration.png" alt="Real Godot browser demo after opening version 2 with profile A and two saved coins" width="720">
<p><em>Actual browser run: version 2 loaded two previously earned demo coins.</em></p>
</div>

### Corrupt save across an upgrade

The synthetic fixtures also exercise exact malformed bytes through v1 restart, v2 upgrade, disabled write controls and another v2 restart:

```bash
godot-release-guard --scenario demo/scenario-corrupt-upgrade.json --strict-migration --output reports/corrupt-upgrade
godot-release-guard --scenario demo/scenario-native-corrupt-upgrade.json --strict-migration --output reports/native-corrupt-upgrade
```

The deliberately broken exports named `v2-reset-corrupt` and `native-v2-reset-corrupt` overwrite an **isolated synthetic** invalid save to demonstrate detection. They are exported only with `--include-regression-fixture`; never deploy or use them with real saves. The runner itself does not mutate saves except through explicitly declared QA-only controls. Inspect the failed assertion and preserve backups for diagnosis.

### Native Godot file persistence

The same synthetic game also has a native `FileAccess` variant, using a single JSON file under `user://`, rather than the browser's localStorage API:

```bash
python demo/build_demo.py --include-native-fixtures
godot-release-guard --scenario demo/scenario-native.json --output reports/native-migration
godot-release-guard --scenario demo/scenario-native-corrupt.json --output reports/native-corruption
```

Use a fresh build directory (move a prior `demo/build` outside the project first). The native fixture checks both profiles, the migrated schema and the exact malformed synthetic bytes across fresh browser processes. It calls `FileAccess.flush()` and closes writes; a QA-only read-only IndexedDB probe confirms the actual synthetic file bytes before transitions. The probe targets Godot 4.8's Emscripten IDBFS implementation, not a stable engine API. Application code should not rely on its internal database layout. The successful restart is independent evidence of persistence. A browser's reported persistent filesystem status alone is not proof of durable writes.

## QA adapter

For an actual Godot project use the [reusable GDScript adapter and step-by-step integration guide](integration.md). The reference consumer game moves a real Control between releases and checks persistence after restarts; a production-like build with no QA export feature must remain playable without publishing the adapter.

Expose a small **test-build-only** adapter over actual game controls and state. No production automation bridge is necessary. A minimal shape:

```js
window.__releaseGuard = {
  snapshot: () => ({ slot: "A", coins: 2, version: 2 }),
  targets: () => ({ add: [360, 375], switch: [600, 375] })
};
```

The example above is structural; implement it from real state and control positions in your own test build. The runner activates coordinates in viewport CSS pixels with mouse or emulated touch and reads state; it does not write game state through the adapter. JSON scenarios support five declarative operations: load a declared build, click a named target, expect literal fields, expect literal fields to remain stable, or restart. See [strict migration checks](strict-migration.md). No arbitrary JavaScript from scenario files. Every scenario must assert observable state before a build change or restart and must end with an assertion. Literal objects compare by keys, arrays remain ordered, and non-finite numbers are rejected.

```json
{
  "builds": {"v1":"build/v1", "v2":"build/v2"},
  "steps": [
    {"load":"v1"},
    {"click":"add"},
    {"expect":{"coins":1}},
    {"restart":true},
    {"expect":{"coins":1}},
    {"load":"v2"},
    {"expect":{"coins":1,"version":2}}
  ]
}
```

Specify build paths relative to the scenario, and ensure each directory contains an `index.html`. The output directory must be new and outside the served builds. Exit code 0 = success, 1 = scenario failure, 2 = invalid input/setup error (including a missing Chromium executable). Reports identify the failure phase, build and category if a run was prepared. An unavailable browser path is rejected before creating a report.

Open `reports/web-release/report.html` to see the verdict, planned/reached steps, operation detail and elapsed milliseconds, field-by-field expected/actual differences, browser diagnostics, and embedded screenshot. It works offline without JavaScript or remote assets. The JSON report includes typed differences at JSON Pointer paths (including missing, unexpected, undefined and non-finite values); only asserted top-level snapshot fields are included on mismatches. Output can still contain test state and screenshots, so review before sharing.

## Scope and privacy

- Use local builds you own or are authorized to test. This is a QA runner, **not** a security sandbox for hostile code.
- New disposable browser profiles; no sign-in, no account integration, no production data, no telemetry.
- Unanticipated external HTTP(S) requests from the page are blocked by Playwright routing and reported. This is a development check, not a hard network isolation boundary.
- Reports may contain game-state or console content from *your test build*. Use synthetic data, keep reports private until reviewed, never include credentials or real user saves.
- Initial validation: Linux Chromium with Godot 4.8. The standard full export helper has passed on a clean Linux CI runner. The installable runner passed 42 tests and the independent installed CLI persistence scenario on Windows/Python 3.12 and Linux/Python 3.11. The full Godot export workflow remains Linux-only. Physical Android and other browsers remain unverified; no universal compatibility claim.

## Contributing

Start with [CONTRIBUTING.md](../CONTRIBUTING.md). Please include a minimal synthetic example when reporting a bug. Issues and contributions are welcome; the project is an early independent release.

MIT license for original Release Guard source. Godot Engine and Playwright have their own licenses. Godot is a trademark of the Godot Foundation; the project name is descriptive, not official.


## Experimental synthetic Chromium PWA pilot

From a repository checkout with Playwright Chromium installed:

```bash
python tools/pwa_pilot.py --output reports/pwa-pilot
```

This opt-in experiment runs **only its built-in local synthetic fixture**, never arbitrary web pages or existing profiles. It separately records the configured server build, running document build, waiting/active/controlling service workers, requested network mode, the browser navigator.onLine hint (not an offline proof), actual worker-served navigation, successful origin responses, coins and saved schema. The same disposable Chromium profile and loopback origin survive true browser restarts; offline navigation is served from Cache Storage with the local server gated unavailable and an uncached network probe required to fail. Worker activation uses the browser's normal lifecycle: close the last controlled document, then open a new client without clearing the browser profile, caches, or saved state.

The intentionally stale fixture activates worker v2 but incorrectly continues serving cached v1, retaining its coin and schema 1. The pilot succeeds only when the healthy v2 update remains correct after offline reopening and this exact stale-build failure is detected. Open `reports/pwa-pilot/index.html` or `report.json`. This is not a native Godot export, physical Safari, PWA installation, or production site test. The normal scenario runner still blocks service workers.
