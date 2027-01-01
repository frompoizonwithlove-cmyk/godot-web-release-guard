# Roadmap

## 0.1 — initial release
- Declarative local release scenarios and read-only QA adapter.
- Synthetic Godot demo, two save versions, profile isolation, restart and malformed-save handling.
- JSON/JUnit, local screenshots and build manifests.
- Reproducible tests and documented limits.

## Next, guided by real usage
- Official Godot full export verified in clean Linux CI; extend to Windows.
- Native Godot `user://` (IndexedDB) migration fixture, with known-broken negative controls; widen to failure handling and cross-browser support after Linux CI verification.
- Detect runtime errors across browser pages and at lifecycle boundaries.
- Simplify integration: ready-to-use GDScript adapter, consumer CI example, one-command smoke and packaged distribution.
- Improve failed-step diagnostics (expected/actual state diff).
- Optional viewport scenarios that preserve the adapter contract.
- Ask maintainers of real test projects for feedback; acceptance depends on real outcomes, not vanity metrics.

Not planned: production telemetry, shared browser credentials, external scanning, comprehensive game automation, paid features, or modifying source game data through the runner.
