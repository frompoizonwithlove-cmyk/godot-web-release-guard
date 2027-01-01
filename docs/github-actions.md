# GitHub Actions

Release Guard provides a composite action for local test builds in your checked-out workspace. Use an isolated test project with synthetic saves. The action does not publish games, access production accounts or erase user data.

```yaml
permissions:
  contents: read
jobs:
  release-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      # Export your QA-only builds before this step.
      - uses: frompoizonwithlove-cmyk/godot-web-release-guard@54fb77609d203b914a02c3ea72302a4d28968a92
        id: guard
        with:
          scenario: tests/web/scenario.json
          output: reports/release-guard
          viewport: 844x390
          touch: "true"
          timeout-ms: "30000"
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: release-guard-report
          path: reports/release-guard
          if-no-files-found: warn
```

Replace the example scenario path; the example pins a verified action commit. Review any newer commit before changing the pin. The scenario and declared build directories must be inside the checked-out workspace, and the output must not already exist or be within a served build. Relative build paths are interpreted relative to the scenario file.

The action creates a temporary Python environment, installs its source package and Chromium, runs the installed CLI, and propagates its exit code. It writes the report directory as the `report-dir` output and a short verdict to the job summary. The consuming workflow decides whether and where to upload the reports. Review screenshots and test state before distributing them; use only authorized test builds.

Linux installs Chromium system dependencies by default; on a preconfigured Linux runner, set `install-linux-deps: "false"`. Windows installs Chromium without Linux dependencies. Touch is browser emulation, not real Android hardware.

The action now supports `strict-migration: "true"` with reviewed revisions containing that input. Use it with [strict migration scenarios](strict-migration.md) that assert distinct build identities and version after each load/restart. The pinned revision above includes this verified input; enable it only for multi-build scenarios with the required version expectations.

For reviewed revisions containing the `suite` input, replace `scenario` with `suite: tests/web/suite.json`. Exactly one input is required. The matrix preserves per-case reports and the job summary includes case counts. Set `strict_migration` within each case; the global `strict-migration` Action option is reserved for a single scenario. See [matrix usage](usage.md#release-matrix).

The repository includes an action consumer workflow with passing and deliberately broken synthetic migrations that verifies the exact failure and retained report evidence on both operating systems.
