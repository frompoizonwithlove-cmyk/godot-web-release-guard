# Verification — 2027-01-01

## Actually executed
- Python / Playwright 1.62.0, Linux Chromium: 9 harness tests passed, including a real browser restart/version switch, intentional migration data loss, missing QA adapter, attempted external request blocked, traversal/symlink rejection, output path isolation.
- Godot 4.8 (official engine build), separate synthetic demo: a local real Web run with 21 scenario steps validated A/B profile isolation, real clicks, browser closure/restart and v1→v2 migration. An initial run failed because JSON numeric values required explicit validation; after the correction it passed.
- A separate 10-step real Godot Web run wrote intentionally malformed **synthetic** storage, restarted, verified the invalid data remained unchanged and confirmed the disabled increment did not make a new write. The initial malformed JSON produced a console error; the corrected parser handles it without a false success or console error.
- Final scenario runs: no reported external requests or browser errors. No real account or data was used.

Evidence: [migration JSON](evidence/migration.json), [corruption JSON](evidence/corruption.json) and corresponding actual PNGs.

## How these artifacts were produced
The local validation used Godot 4.8 PCK exports with a cached matching non-threaded Godot Web release runtime; no engine binaries are included in this repository. The public source helper uses the ordinary full Web export with locally installed matching official templates. The full-template helper has now been independently executed on a clean Linux GitHub Actions runner. Official Godot distributions were SHA-256 verified before export.

## Official export CI (2027-01-01)
- [Official Web workflow](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53186617079): all three builds exported using official templates; migration and corruption scenarios passed. The deliberately migration-disabled build failed specifically because storage still contained schema 1; the negative-control check passed.
- [Harness CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53186617094): 9 tests passed, including browser tests.
- Subsequent local regression suite: 13 tests passed after requiring assertions at persistence boundaries and comparing nested literal values structurally. A synthetic NaN value failed a null expectation; corrupt-save scenario verifies the exact known invalid fixture. The previous PCK-based local environment was used for this additional demo validation.

No claim of production compatibility, Windows/Android testing, real users, third-party adoption, or security guarantees is made. The JSON evidence contains synthetic steps only and intentionally omits opaque build manifests from the local test environment. New reproductions should generate their own complete manifests. Original checked-in screenshots remain historical local evidence; the GitHub workflow artifacts contain the newer synthetic reports.

## Native FileAccess fixture (local verification)
Using the matching Godot 4.8 Web runtime plus freshly exported PCKs, the native variant passed its migration and corrupt-file scenarios. The synthetic save was written only via Godot FileAccess, flushed and closed; a read-only IndexedDB probe compared the exact file bytes before each transition. The intentionally migration-disabled native build failed on the persisted schema 1 with durable=true. This validates the fixture locally; the official-export workflow additionally runs both native scenarios and the negative control. The probe is fixture-specific, not a public Godot durability API. No real data is used.

## Official native-export verification (2027-01-01)
[Official Linux Godot Web CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53188760037) exported six builds, passed four positive scenarios (localStorage and FileAccess migration/corruption), and rejected both deliberate broken migrations at the intended persisted-schema assertion. The native negative control reached durable=true and schema 1. [13 harness tests](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53188760010) passed.

## Browser lifecycle tests (local)
18 harness tests passed, including four added regression tests that failed before the lifecycle fix (delayed console error after final assertion, delayed page exception before restart, popup console error, popup page exception). A healthy popup with a warning and normal closure still passes. The runner observes for a bounded interval before transitions and final verdict, not indefinitely. Crash and unexpected close listeners fail closed when observed; a forced renderer crash was not part of this test suite.

## Packaging and smoke (local)
A source-only Python wheel was built and its archive contents checked (one runner module, license and package metadata only). Full smoke validation refuses missing Chromium, skipped tests, or suites without browser tests. Local Linux/Python 3.12 smoke: 20/20 tests passed with no skips; the installed development wheel passed the additional six-step CLI scenario outside the checkout. Tests run from source; the optional installed check invokes the command from a separate temporary working directory with a six-step local browser persistence fixture. The package is a development build, not a PyPI release. The Linux/Windows runner matrix is configured in CI; the official Godot export job remains Linux-only.

## Windows and Linux package verification
[CI run](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53191331279) independently passed the wheel allowlist, 20 tests (no skips), and the installed six-step browser persistence example on Linux/Python 3.11 and Windows/Python 3.12. An initial Windows test used a short-path alias rather than a canonical path; the expected test path was normalized without weakening traversal checks.

## Consumer adapter (local)
The independent consumer fixture was built locally using the same cached matching Web runtime and new Godot 4.8 PCKs. Its 12-step scenario passed: two release versions, a real button moved between versions, and browser restarts preserved the synthetic coin counter. The separate production-like export was ready and clickable, persisted a synthetic coin, and exposed none of the three QA-bridge globals. A QA feature gate is verified for this specific fixture, not a general security boundary. Official CI now reruns the consumer export and production-absence check.

## Viewports and touch (local)
24 harness tests passed, including large and small viewport bounds and actual DOM pointerType=touch vs mouse. A stronger real Godot consumer fixture puts a narrow button near opposite screen edges. Before the adapter fix, the wide letterboxed viewport failed the coin-increment assertion; inspection showed the root viewport final transform adds a 76-pixel horizontal offset. After mapping through the final transform, the full 12-step scenario passed at 960×540 with mouse and 568×320, 844×390, 1024×768 with Chromium touch, with no error or blocked requests. Production-like build remains playable and does not expose QA globals. These are local matching-runtime/PCK results; CI independently repeats the full official-export scenarios. No physical phone/tablet claim.

## Official viewport CI and report (2027-01-01)
[Runner matrix](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53194774176) passed 24 tests and installed CLI on Windows and Linux. [Official Godot export workflow](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53194774168) passed the desktop and three Chromium touch sizes, original storage cases, negative controls and production-like export absence check. Slower Windows hosts needed Playwright's standard 30-second navigation allowance; assertion timeouts remained unchanged.

## Structured diagnostics and HTML (local)
27 harness tests passed, including missing/unexpected keys, typed NaN/undefined/infinity, JSON Pointer escaping, not-reached step reporting, and escaping of HTML-like values. A real local Godot native intentionally broken migration produced structured values /saved_schema expected 2, actual 1; the 14/21 planned steps passed and step 15 failed, with six steps not reached. The HTML report was rendered in Chromium at 1280 and 390 CSS pixels with the embedded screenshot loaded, no horizontal overflow, no script errors or outgoing requests. This is diagnostic evidence from a synthetic fixture only; no real user data. The JSON schema now explicitly records planned steps and structured differences on failed assertions.

## Environment doctor and strict Action (2027-01-02)

[Runner CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53208786368) passed 49 tests without skips on Windows and Linux, the source-only wheel allowlist and installed CLI. Doctor uses a disposable browser profile and a six-step synthetic persistence check. [Reusable Action consumer CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53208786345) independently exercised the strict opt-in: the healthy update passed 10 steps and the broken update failed step 8 on the intended coin loss; both reports remained available. [Official Godot export CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53208786374) confirmed all existing export, persistence, lifecycle and known-broken regressions.

## Independent release matrix (2027-01-02)

[Runner CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53209837394) independently passed 53 tests without skips on Windows and Linux and exercised the installed CLI. The synthetic five-case browser matrix covered fresh v3, direct v1/v2→v3, sequential v1→v2→v3 and a deliberately broken first case, with independent profiles. [Official Godot export CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53209837389) ran a known-broken migration first followed by three real Godot reopen cases; the aggregate recorded 3 pass, 1 intended failure, zero setup errors and preserved every report. The real Godot examples use two versions; the three-version routes are synthetic browser fixtures, not a three-schema Godot claim.

## Corrupt-save upgrade evidence (2027-01-02)

[Official Godot export CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53211284840) exported eleven real test builds and ran the expanded eight-case matrix: five healthy cases passed, three known-broken cases failed as intended and no setup error occurred. Both 15-step corrupt-save upgrade scenarios preserve exact invalid synthetic bytes through restart, upgrade and disabled write controls. Both dedicated reset controls fail step 10 on the intended raw-byte mismatch. [Runner CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53211284970) passed all 53 tests and the installed CLI on Windows and Linux. The intentionally destructive reset option exists only in isolated synthetic negative fixtures and is false for healthy exports.

## Reusable Action release matrix (2027-01-02)

[Runner CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53212181735) passed 56 tests with zero skips and the installed development CLI on Windows and Linux. [Independent Action consumer CI](https://github.com/frompoizonwithlove-cmyk/godot-web-release-guard/actions/runs/53212181703) verified both standalone pass/fail scenarios and the matrix input on both operating systems. The known-broken first case failed, the healthy next case passed, zero setup errors occurred, and all case and aggregate HTML/JSON/JUnit reports were retained. The official Godot export run above covers unchanged engine fixtures. This is reproducible synthetic evidence, not proof of third-party production adoption.
