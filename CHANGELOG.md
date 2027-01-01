# Changelog

## Unreleased — reliability improvements
- Expose the release matrix as a reusable Action input, check workspace-contained paths, and summarize independent case results with preserved failure evidence.
- Extend the official Godot fixture matrix to verify corrupt synthetic saves remain unchanged during an upgrade and restart in both localStorage and native FileAccess; add isolated known-broken reset controls.
- Add an ordered release matrix (`--suite`) with independently isolated browser profiles, per-case strict migration, continued execution after a failure, aggregate HTML/JSON/JUnit evidence, and a single exit verdict.
- Add a standalone `--doctor` environment check with a real synthetic browser restart, optional report, and exit 2 for setup problems; expose strict migration as an opt-in composite action input.
- Add opt-in strict migration and stable expectations, require distinct build identity checks, validate safe integer IDs and duplicate JSON keys; verified three real Godot reopen scenarios before new actions.
- Separate browser setup errors from game failures (exit code 2), record failure category, phase and build, and sanitize invalid XML diagnostic characters; reject nonprintable target identifiers.
- Provide a reusable GitHub composite action with isolated Python environment, workspace-relative scenario inputs, job summary and preserved failure reports; independently tested on Windows and Linux.
- Introduce the Terminal report layout with factual step progression and responsive viewport evidence from a real negative Godot migration.
- Serve deterministic Godot Web MIME types and bodyless HEAD responses; avoid platform registry-dependent WebAssembly and script failures.
- Expose bounded `--timeout-ms` (100–120000 ms, default 10000) for adapter readiness, named targets, and expected state; wait for a valid target before a single click or touch.
- Record operation details (asserted field names only) and elapsed milliseconds for reached steps, including failed steps. The QA adapter must still expose only currently actionable coordinates.
- Generate self-contained, escaped HTML reports with planned/reached counts, step timeline, expected/actual field differences and embedded screenshots, alongside JSON and JUnit.
- Preserve typed structured differences, including missing/undefined/non-finite values and JSON Pointer paths, from the same observation that failed.
- Add validated custom viewport sizes, Chromium touchscreen input, input/viewport report metadata and bounds checks.
- Fix root-viewport letterbox offsets in the reusable Godot adapter using the final viewport transform; a small edge-button fixture verifies three landscape viewport sizes with touch.
- Provide a reusable QA-only GDScript adapter with read-only snapshots and targets derived from live Controls, a full consumer fixture with moved button positions, and an independently checked production-like export with the test feature absent.
- Include integration instructions and a consumer CI template; full consumer export validation runs in official Linux CI.
- Add an installable development wheel and the `godot-release-guard` command, without publishing to PyPI.
- Provide a one-command smoke check that refuses skipped or missing browser tests and exercises the installed CLI outside the checkout.
- Run CI on Linux Python 3.11 and Windows Python 3.12; publish only the built wheel as a CI artifact.
- Observe context-wide console errors and uncaught exceptions, including popup pages; fail on observed crashes or unexpected primary closure.
- Observe delayed errors for a bounded interval before build transitions/restarts and the final verdict; configurable `--settle-ms`.
- Add a native Godot FileAccess user:// fixture with read-only confirmation of the synthetic IndexedDB record, migration and corruption scenarios, and a deliberately broken native migration control.
- Verified the official Godot 4.8 Web export workflow on Linux CI with a positive migration and deliberately broken negative-control fixture.
- Assert persisted schemas, both profiles' saved badge/coin data, and the known synthetic malformed bytes.
- Require state assertions at transition boundaries and at the end of regression scenarios.
- Compare nested JSON literals structurally; reject non-finite expected numbers and ensure actual NaN never matches null.

## 0.1.0 — initial local development candidate, 2027-01-01
- Implemented local-only HTTP build serving and declarative Chromium scenarios.
- Added restart/release migration, profile isolation, blocked external request/error detection, and reports.
- Validated a synthetic Godot 4.8 Web example through actual clicks.
- Detected and corrected a demo migration regression involving JSON numeric types, and handled malformed saves without rewriting the invalid data.
- Added tests covering expected failures, invalid scenario input, and input/output path separation.

Status: initial independent candidate; wider platform validation pending. Tag/release should follow repository review.
