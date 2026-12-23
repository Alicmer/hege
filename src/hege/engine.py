"""Run the quality gate over a file or directory."""

from __future__ import annotations

from pathlib import Path

from hege.checks.js_check import check_js
from hege.checks.python_check import check_python
from hege.checks.tests_check import inspect_tests
from hege.discover import iter_source_files, language_for
from hege.models import SEVERITY_ORDER, CheckReport, Finding
from hege.scoring import score_findings, verdict


def _display_file(source: Path, target: Path) -> str:
    if target.is_dir():
        try:
            return str(source.resolve().relative_to(target.resolve()))
        except ValueError:
            return str(source)
    return str(target)


def check_path(
    target: str | Path,
    *,
    min_score: int = 75,
    run_tests: bool = False,
) -> CheckReport:
    path = Path(target)
    if not path.exists():
        finding = Finding(
            rule_id="path-missing",
            severity="critical",
            path=str(path),
            line=1,
            message="Path does not exist.",
            category="input",
        )
        return CheckReport(
            target=str(path),
            passed=False,
            score=0,
            min_score=min_score,
            files_checked=0,
            files=[],
            findings=[finding],
            reasons=["Path does not exist."],
        )

    sources = iter_source_files(path)
    root = path if path.is_dir() else path.parent
    findings: list[Finding] = []
    languages: set[str] = set()
    files = [_display_file(source, path) for source in sources]

    if not sources:
        findings.append(
            Finding(
                rule_id="no-source-files",
                severity="error",
                path=str(path),
                line=1,
                message="No Python, JavaScript, or TypeScript source files were found.",
                category="input",
            )
        )

    for source in sources:
        language = language_for(source)
        if language:
            languages.add(language)
        if language == "python":
            findings.extend(check_python(source, root=root if path.is_dir() else None))
        elif language in {"javascript", "typescript"}:
            findings.extend(check_js(source, root=root if path.is_dir() else None))

    test_findings, tests_found, tests_ran, notes = inspect_tests(path, sources, run_tests)
    findings.extend(test_findings)

    findings.sort(key=lambda item: (SEVERITY_ORDER.get(item.severity, 9), item.path, item.line, item.rule_id))
    score = score_findings(findings)
    passed, reasons = verdict(findings, score, min_score)
    return CheckReport(
        target=str(path),
        passed=passed,
        score=score,
        min_score=min_score,
        files_checked=len(sources),
        files=files,
        findings=findings,
        reasons=reasons,
        languages=sorted(languages),
        tests_found=tests_found,
        tests_ran=tests_ran,
        notes=notes,
    )
