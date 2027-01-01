# Roadmap

## 0.1 — initial release
- Declarative local release scenarios and read-only QA adapter.
- Synthetic Godot demo, two save versions, profile isolation, restart and malformed-save handling.
- JSON/JUnit, local screenshots and build manifests.
- Reproducible tests and documented limits.

## Next, guided by real usage
- Verify the official full Godot export workflow on a clean Windows and Linux setup.
- Improve failed-step diagnostics (expected/actual state diff).
- Optional viewport scenarios that preserve the adapter contract.
- Expanded example of native Godot user:// persistence.
- Ask maintainers of real test projects for feedback; acceptance depends on real outcomes, not vanity metrics.

Not planned: production telemetry, shared browser credentials, external scanning, comprehensive game automation, paid features, or modifying source game data through the runner.
