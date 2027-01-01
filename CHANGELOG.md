# Changelog

## 0.1.0 — initial local development candidate, 2027-01-01
- Implemented local-only HTTP build serving and declarative Chromium scenarios.
- Added restart/release migration, profile isolation, blocked external request/error detection, and reports.
- Validated a synthetic Godot 4.8 Web example through actual clicks.
- Detected and corrected a demo migration regression involving JSON numeric types, and handled malformed saves without rewriting the invalid data.
- Added tests covering expected failures, invalid scenario input, and input/output path separation.

Status: initial independent candidate; wider platform/CI validation pending. Tag/release should follow repository review.
