"""Discover tests and optionally run them. Default mode never executes project code."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from hege.discover import find_tests, language_for
from hege.models import Finding


def inspect_tests(target: Path, sources: list[Path], run_tests: bool) -> tuple[list[Finding], list[str], bool, list[str]]:
    tests = find_tests(target, sources)
    notes: list[str] = []
    findings: list[Finding] = []
    display_tests = [str(path) for path in tests]

    production = [path for path in sources if path not in tests]
    project_markers = ("pyproject.toml", "setup.py", "package.json", "requirements.txt")
    looks_like_project = target.is_dir() and any((target / name).exists() for name in project_markers)
    if looks_like_project and production and not tests:
        findings.append(
            Finding(
                rule_id="no-tests-found",
                severity="warning",
                path=str(target),
                line=1,
                message="No test files were found next to the source. Acceptable code usually has at least a smoke test.",
                category="tests",
            )
        )
    elif tests:
        notes.append(f"Found {len(tests)} test file(s).")

    ran = False
    if run_tests:
        if not tests:
            findings.append(
                Finding(
                    rule_id="tests-requested-but-missing",
                    severity="error",
                    path=str(target),
                    line=1,
                    message="--run-tests was set, but no test files were found.",
                    category="tests",
                )
            )
        else:
            ran = True
            findings.extend(_run_tests(target, tests))
    elif tests:
        notes.append("Tests were found but not executed. Pass --run-tests to run them.")
    else:
        notes.append("No tests executed. Syntax compile is the default smoke check.")

    return findings, display_tests, ran, notes


def _run_tests(target: Path, tests: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    root = target if target.is_dir() else target.parent
    python_tests = [path for path in tests if language_for(path) == "python"]
    js_tests = [path for path in tests if language_for(path) in {"javascript", "typescript"}]

    if python_tests:
        findings.extend(_run_python_tests(root))
    if js_tests:
        findings.extend(_run_js_tests(root, js_tests))
    return findings


def _run_python_tests(root: Path) -> list[Finding]:
    commands = []
    if shutil.which("pytest"):
        commands.append(["pytest", "-q"])
    commands.append([sys.executable, "-m", "unittest", "discover", "-s", str(root), "-q"])
    last_output = ""
    for command in commands:
        try:
            proc = subprocess.run(
                command,
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            last_output = str(exc)
            continue
        last_output = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode == 0:
            return []
        # pytest missing tests returns 5; fall through to unittest.
        if command[0] == "pytest" and proc.returncode == 5:
            continue
        return [
            Finding(
                rule_id="tests-failed",
                severity="error",
                path=str(root),
                line=1,
                message="Python tests failed: " + last_output.strip().splitlines()[-1][:200],
                category="tests",
            )
        ]
    return [
        Finding(
            rule_id="tests-failed",
            severity="error",
            path=str(root),
            line=1,
            message="Could not run Python tests: " + last_output[:200],
            category="tests",
        )
    ]


def _run_js_tests(root: Path, tests: list[Path]) -> list[Finding]:
    node = shutil.which("node")
    if node is None:
        return [
            Finding(
                rule_id="tests-skipped",
                severity="warning",
                path=str(root),
                line=1,
                message="Node.js is not on PATH, so JavaScript tests were not run.",
                category="tests",
            )
        ]
    try:
        proc = subprocess.run(
            [node, "--test", *[str(path) for path in tests]],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [
            Finding(
                rule_id="tests-failed",
                severity="error",
                path=str(root),
                line=1,
                message=f"JavaScript tests could not run: {exc}",
                category="tests",
            )
        ]
    if proc.returncode != 0:
        tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()
        detail = tail[-1] if tail else "non-zero exit"
        return [
            Finding(
                rule_id="tests-failed",
                severity="error",
                path=str(root),
                line=1,
                message="JavaScript tests failed: " + detail[:200],
                category="tests",
            )
        ]
    return []
