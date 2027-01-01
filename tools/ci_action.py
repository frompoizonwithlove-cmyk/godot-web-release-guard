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


def prepare(env):
    root = Path(env["GITHUB_WORKSPACE"]).resolve()
    scenario = child_path(root, env["RG_SCENARIO"], "scenario")
    output = child_path(root, env["RG_OUTPUT"], "output")
    if output.exists():
        raise ValueError("Output must be a new directory")
    data = json.loads(scenario.read_text(encoding="utf-8"))
    builds = data.get("builds")
    if not isinstance(builds, dict) or not builds:
        raise ValueError("Scenario must declare build directories")
    for value in builds.values():
        build = child_path(root, value, "build", scenario.parent)
        if not build.is_dir() or output.is_relative_to(build):
            raise ValueError("Build directories must exist; report must be outside every build")
    touch = boolean(env["RG_TOUCH"], "touch")
    strict = boolean(env.get("RG_STRICT", "false"), "strict-migration")
    linux_deps = boolean(env["RG_LINUX_DEPS"], "install-linux-deps")
    cli = ["--scenario", str(scenario), "--output", str(output),
           "--viewport", env["RG_VIEWPORT"], "--timeout-ms", env["RG_TIMEOUT"],
           "--settle-ms", env["RG_SETTLE"]]
    if touch:
        cli.append("--touch")
    if strict:
        cli.append("--strict-migration")
    return root, output, cli, linux_deps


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
            passed = sum(bool(step["passed"]) for step in report["steps"])
            status = "PASS" if result.returncode == 0 and report["passed"] else "FAIL"
            append_output(env.get("GITHUB_STEP_SUMMARY"),
                          f"### Godot Web Release Guard — {status}\n\n"
                          f"Steps passed: {passed} / {report['planned_steps']}\n\n"
                          "Inspect the report directory for the HTML, JSON and JUnit evidence.")
        else:
            append_output(env.get("GITHUB_STEP_SUMMARY"), "### Godot Web Release Guard — no report produced")
        return result.returncode
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"Release Guard action setup error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
