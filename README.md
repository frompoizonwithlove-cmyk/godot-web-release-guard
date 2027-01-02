<div align="center">

<img src="docs/banner-terminal.svg" width="100%" alt="Godot Web Release Guard: catch save regressions before release">

[![Runner CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/workflows/ci.yml)

[See the real proof](#inspect-a-failure) · [Install](#get-started) · [Integrate a game](docs/integration.md) · [GitHub Actions](docs/github-actions.md) · [Verification](docs/verification.md)

</div>

**Version 0.1.1 · Web release QA · MIT**

## A release gate for browser games

Godot Web Release Guard checks whether saved game progress survives a real browser restart and an upgrade from one local Godot Web build to another.

It is designed for the last mile of a web release: when both versions may work on their own, but a returning player could lose progress.

| Check | What you get |
|---|---|
| Save migration | Run two declared builds at the same origin with the same disposable browser profile. |
| Release matrix | Run multiple independent scenarios with fresh profiles; see a single release verdict and case evidence. |
| Corruption preservation | Verify declared invalid synthetic saves stay unchanged through restart and upgrade. |
| Restart recovery | Close and reopen Chromium, then assert the saved state. |
| Profile isolation | Compare explicitly declared game-state fields after real control interactions. |
| Runtime regressions | Detect uncaught exceptions, browser errors and unexpected HTTP requests. |
| Release evidence | Offline HTML, typed JSON differences, JUnit XML, build manifest and screenshots. |

## Inspect a failure

**No installation needed:** download the [paired evidence folder](docs/evidence/proof/) with this repository and open its `index.html`. Compare the original successful and deliberately broken Godot native migration reports from the same official CI run, including JSON and provenance checksums. The negative control detects a skipped schema migration; the synthetic coins themselves were preserved.

This is a real test report from a deliberately broken Godot migration: the new build left the saved schema at 1 instead of migrating it to 2.

<a href="docs/evidence/terminal-report.html"><img src="docs/evidence/terminal-report.png" width="100%" alt="Actual failed release report showing the schema mismatch, reached steps and diagnostics"></a>

[Download the example HTML report](docs/evidence/terminal-report.html) and open it locally. [Mobile report preview](docs/evidence/terminal-report-mobile.png). This is genuine evidence from the [official Godot negative-control run](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53199808013); synthetic data only, no JavaScript or remote assets.

## Get started

Python 3.11+ and Chromium; install from a checkout (not PyPI).

```bash
python -m pip install .
python -m playwright install chromium
godot-release-guard --doctor
godot-release-guard --demo --output reports/demo
```

Doctor runs a tiny isolated synthetic page, clicks a control and verifies its state after a real browser restart. It needs no game builds; use `--output reports/doctor` to retain the report. Exit 2 indicates an environment/setup problem. For development, run `python tools/smoke.py --check-installed` for the full suite.

Open `reports/demo/index.html` to compare a working migration and an intentionally skipped migration in a tiny browser fixture (no Godot installation). The demo succeeds only when the good migration survives restart and the exact bad assertion is caught. It is not a test of a Godot game.

For missing Linux browser dependencies, use `python -m playwright install --with-deps chromium`.

Try the original Godot demo with Godot 4.8 and matching Web export templates installed:

```bash
python demo/build_demo.py --include-native-fixtures
godot-release-guard --scenario demo/scenario-native.json --output reports/native
```

Open `reports/native/report.html`. Use a new output directory for each run. The native fixture checks actual synthetic `user://` saves persisted through IndexedDB and a fresh browser process.

## Run a release matrix

After exporting the demo and consumer example, run all five real fixture scenarios in a single command:

```bash
python examples/consumer/build.py
godot-release-guard --suite release-suite.example.json --output reports/matrix
```

The matrix is also available as a reusable GitHub Action input. Each named case gets a fresh disposable browser profile. A failed case does not prevent subsequent cases from running. The summary links the HTML evidence from each case. See [matrix usage](docs/usage.md#release-matrix). Android and PWA/offline installation validation are not part of this Web release.

## Integrate your game

Add a small QA-only GDScript adapter over actual controls and read-only state, then describe a scenario in JSON. No production automation bridge is necessary.

```json
{
  "builds": {"v1": "build/v1", "v2": "build/v2"},
  "steps": [
    {"load": "v1"},
    {"click": "add"},
    {"expect": {"coins": 1}},
    {"restart": true},
    {"expect": {"coins": 1}},
    {"load": "v2"},
    {"expect": {"coins": 1, "version": 2}}
  ]
}
```

The runner accepts only declared local builds, named control clicks, literal and stable expectations, and restarts. [Strict migration mode](docs/strict-migration.md) checks declared build identity and persistence after reopening. Exit code 0 passes, 1 indicates scenario failure, and 2 means invalid input or setup.

[Integration guide and complete consumer example](docs/integration.md) · [Usage and CLI options](docs/usage.md)

## Verified, not assumed

- [Runner CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53212181735): 56 tests, no skips, Windows/Python 3.12 and Linux/Python 3.11; independently installed CLI smoke test.
- [Official Godot export CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53211284840): eleven Linux Godot 4.8 builds, normal and deliberately broken migrations, native persistence, and consumer QA checks.
- [Reusable action consumer CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53212181703): Windows and Linux checked a passing update, a deliberate failure, and a two-case release matrix through the composite Action, retaining every report.
- Chromium mouse and emulated touch at 568×320, 844×390 and 1024×768 in the consumer example; physical device and cross-browser compatibility are not established.

[Detailed verification and boundaries](docs/verification.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md)

## Scope and contributing

This is an independent early-stage Web release tool, not affiliated with or endorsed by Godot Engine or OpenAI. It complements in-engine testing tools; it is not a security sandbox, a production monitor or a replacement for device testing. Use authorized local builds and synthetic saves, and review reports before sharing.

[Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
