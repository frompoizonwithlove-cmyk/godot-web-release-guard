# Roadmap

The project focuses on preventing web-release regressions that can silently affect returning players.

## Available now

- Declarative local release scenarios; read-only QA adapter; real browser restarts.
- Native Godot `user://` and localStorage persistence fixtures with known-broken negative controls.
- Self-contained HTML diagnostics, structured JSON, JUnit, screenshots and build manifests.
- Source-installable CLI; Windows and Linux runner verification, Linux official Godot export verification.
- Reusable GitHub Actions integration, with passing and failing consumer fixtures on Windows and Linux.
- Ordered release matrix with fresh browser profiles and one aggregated result across multiple declared scenarios.
- Consumer example with mouse and emulated touch; QA adapter absent in production-like export.

## Next milestones

| Priority | Feature | Acceptance condition |
|---|---|---|
| P0 | Expanded migration fixtures and CI matrix input | Add a third real Godot schema and corrupt-save upgrade coverage; expose suite mode in the reusable Action. |
| P1 | Android release verification (planned) | Two synthetic Godot APKs on a dedicated emulator: preserve progress across update and restart; reject a known-broken migration. Physical devices remain separate validation. |
| P1 | Native Windows export verification | Reproduce the full official Godot build and persistence matrix on Windows CI. |
| P1 | Opt-in PWA release check | Test online installation, offline restart, update and another offline restart; detect stale or missing assets without erasing saves. |
| P2 | Broader device and browser evidence | Add only documented, reproducible coverage; keep actual devices distinct from emulation. |

These are planned milestones, not implemented capabilities. Priorities may change based on reproducible community feedback.

Not planned: production telemetry, shared browser credentials, external scanning, comprehensive game automation, paid features, or modifying source game data through the runner.
