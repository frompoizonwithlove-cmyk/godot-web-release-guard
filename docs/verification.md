# Verification — 2027-01-01

## Actually executed
- Python / Playwright 1.62.0, Linux Chromium: 9 harness tests passed, including a real browser restart/version switch, intentional migration data loss, missing QA adapter, attempted external request blocked, traversal/symlink rejection, output path isolation.
- Godot 4.8 (official engine build), separate synthetic demo: a local real Web run with 21 scenario steps validated A/B profile isolation, real clicks, browser closure/restart and v1→v2 migration. An initial run failed because JSON numeric values required explicit validation; after the correction it passed.
- A separate 10-step real Godot Web run wrote intentionally malformed **synthetic** storage, restarted, verified the invalid data remained unchanged and confirmed the disabled increment did not make a new write. The initial malformed JSON produced a console error; the corrected parser handles it without a false success or console error.
- Final scenario runs: no reported external requests or browser errors. No real account or data was used.

Evidence: [migration JSON](evidence/migration.json), [corruption JSON](evidence/corruption.json) and corresponding actual PNGs.

## How these artifacts were produced
The local validation used Godot 4.8 PCK exports with a cached matching non-threaded Godot Web release runtime; no engine binaries are included in this repository. The public source helper uses the ordinary full Web export with locally installed matching official templates. That full-template helper has not yet been executed in a clean environment with those templates, and should be checked independently before claiming a supported export workflow.

No claim of published CI success, production compatibility, Windows/Android testing, real users, third-party adoption, or security guarantees is made. The JSON evidence contains synthetic steps only and intentionally omits opaque build manifests from the local test environment. New reproductions should generate their own complete manifests.
