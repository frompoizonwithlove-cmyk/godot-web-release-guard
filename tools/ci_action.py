"""Entry point for the composite action; use only authorized test builds."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def child_path(root, value, label, base=None):
    if not isinstance(value, str) or not value or any(c in value for c in "\r\n\0"):
        raise ValueError(f"{label} must be a non-empty local relative path")
    path = Path(value)
    if path.is_absolute():
        raise ValueError(f"{label} must be relative to the workspace or scenario")
    resolved = ((base or root) / path).resolve()
    if resolved == root or not resolved.is_relative_to(root):
        raise ValueError(f"{label} must resolve to a workspace subpath")
    if any(part.casefold() in (".git", ".github", ".env") for part in resolved.relative_to(root).parts):
        raise ValueError(f"{label} must not target repository metadata")
    return resolved


def boolean(value, label):
    if value not in ("true", "false"):
        raise ValueError(f"{label} must be true or false")
    return value == "true"


def validate_builds(root, scenario, output, scope=None):
    data = json.loads(scenario.read_text(encoding="utf-8"))
    builds = data.get("builds") if isinstance(data,dict) else None
    if not isinstance(builds, dict) or not builds:
        raise ValueError("Scenario must declare build directories")
    for value in builds.values():
        build = child_path(root, value, "build", scenario.parent)
        if scope is not None and (build == scope or not build.is_relative_to(scope)):
            raise ValueError("Suite build must be inside the suite directory")
        if not build.is_dir() or output.is_relative_to(build):
            raise ValueError("Build directories must exist; report must be outside every build")


def prepare(env):
    root = Path(env["GITHUB_WORKSPACE"]).resolve()
    scenario_value, suite_value = env.get("RG_SCENARIO", ""), env.get("RG_SUITE", "")
    if bool(scenario_value) == bool(suite_value):
        raise ValueError("Provide exactly one scenario or suite")
    output = child_path(root, env["RG_OUTPUT"], "output")
    if output.exists():
        raise ValueError("Output must be a new directory")
    strict = boolean(env.get("RG_STRICT", "false"), "strict-migration")
    if suite_value:
        if strict:
            raise ValueError("Set strict_migration per suite case")
        suite = child_path(root, suite_value, "suite")
        data = json.loads(suite.read_text(encoding="utf-8"))
        cases = data.get("cases") if isinstance(data,dict) else None
        if not isinstance(cases, list) or not 1 <= len(cases) <= 32:
            raise ValueError("Suite must contain 1–32 cases")
        for case in cases:
            if not isinstance(case, dict):
                raise ValueError("Suite case must be an object")
            scenario = child_path(root, case.get("scenario"), "scenario", suite.parent)
            if scenario == suite.parent or not scenario.is_relative_to(suite.parent):
                raise ValueError("Suite scenario must be inside the suite directory")
            validate_builds(root, scenario, output, suite.parent)
        cli = ["--suite", str(suite)]
    else:
        scenario = child_path(root, scenario_value, "scenario")
        validate_builds(root, scenario, output)
        cli = ["--scenario", str(scenario)]
    touch = boolean(env["RG_TOUCH"], "touch")
    linux_deps = boolean(env["RG_LINUX_DEPS"], "install-linux-deps")
    cli += ["--output", str(output), "--viewport", env["RG_VIEWPORT"],
            "--timeout-ms", env["RG_TIMEOUT"], "--settle-ms", env["RG_SETTLE"]]
    if touch:
        cli.append("--touch")
    if strict:
        cli.append("--strict-migration")
    return root, output, cli, linux_deps


def summary_text(report, returncode):
    status = "PASS" if returncode == 0 and report["passed"] else "FAIL"
    if report.get("suite_schema") == 1:
        counts = report["counts"]
        verdict = f"Cases passed: {counts['pass']} / {len(report['cases'])} · {counts['fail']} failed · {counts['error']} setup errors"
    else:
        passed = sum(bool(step["passed"]) for step in report["steps"])
        verdict = f"Steps passed: {passed} / {report['planned_steps']}"
    return f"### Godot Web Release Guard — {status}\n\n{verdict}\n\nInspect the report directory for the HTML, JSON and JUnit evidence."


def append_output(path, line):
    if path:
        with Path(path).open("a", encoding="utf-8") as file:
            file.write(line + "\n")


def main():
    env = os.environ.copy()
    try:
        root, output, cli, linux_deps = prepare(env)
        source = Path(env["RG_SOURCE"]).resolve()
        append_output(env.get("GITHUB_OUTPUT"), f"report-dir={output}")
        with tempfile.TemporaryDirectory(prefix="release-guard-action-", dir=env["RUNNER_TEMP"]) as folder:
            venv = Path(folder) / "venv"
            subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], check=True)
            python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            subprocess.run([str(python), "-I", "-m", "pip", "install", str(source)], check=True, cwd=folder)
            install = [str(python), "-I", "-m", "playwright", "install"]
            if sys.platform.startswith("linux") and linux_deps:
                install.append("--with-deps")
            subprocess.run(install + ["chromium"], check=True, cwd=folder)
            result = subprocess.run([str(python), "-I", "-m", "release_guard", *cli], cwd=root)
        report_file = output / "report.json"
        if report_file.is_file():
            report = json.loads(report_file.read_text(encoding="utf-8"))
            append_output(env.get("GITHUB_STEP_SUMMARY"), summary_text(report, result.returncode))
        else:
            append_output(env.get("GITHUB_STEP_SUMMARY"), "### Godot Web Release Guard — no report produced")
        return result.returncode
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"Release Guard action setup error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
