# Roadmap

## 0.1 — initial release
- Declarative local release scenarios and read-only QA adapter.
- Synthetic Godot demo, two save versions, profile isolation, restart and malformed-save handling.
- JSON/JUnit, local screenshots and build manifests.
- Reproducible tests and documented limits.

## Next, guided by real usage
- Official Godot full export verified in clean Linux CI; extend the full-export job to Windows (runner and wheel matrix verified).
- Native Godot `user://` (IndexedDB) migration fixture verified in clean Linux CI, with known-broken negative controls; widen to cross-browser support.
- Expand bounded browser-life-cycle observation to more event cases and browsers as needed.
- Consumer adapter/example introduced; gather independent feedback, improve supported layouts and verify the full export on additional platforms.
- Extend the self-contained HTML and structured failed-step reports with richer reproducibility metadata and usability feedback.
- Extend the tested viewport/touch contract beyond root-window Controls, and test actual physical devices when possible.
- Ask maintainers of real test projects for feedback; acceptance depends on real outcomes, not vanity metrics.

Not planned: production telemetry, shared browser credentials, external scanning, comprehensive game automation, paid features, or modifying source game data through the runner.
