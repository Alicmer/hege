"""Find source files and nearby tests without executing project code."""

from __future__ import annotations

from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "dist",
    "build",
    ".eggs",
    "htmlcov",
    ".tox",
    ".idea",
    ".vscode",
}

PYTHON_SUFFIXES = {".py"}
JS_SUFFIXES = {".js", ".mjs", ".cjs", ".jsx"}
TS_SUFFIXES = {".ts", ".tsx", ".mts", ".cts"}
SOURCE_SUFFIXES = PYTHON_SUFFIXES | JS_SUFFIXES | TS_SUFFIXES

TEST_NAME_MARKERS = ("test_", "_test.", ".test.", ".spec.")


def language_for(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix in PYTHON_SUFFIXES:
        return "python"
    if suffix in JS_SUFFIXES:
        return "javascript"
    if suffix in TS_SUFFIXES:
        return "typescript"
    return None


def is_test_file(path: Path) -> bool:
    name = path.name.lower()
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    return any(marker in name for marker in (".test.", ".spec."))


def iter_source_files(target: Path) -> list[Path]:
    target = target.resolve()
    if target.is_file():
        return [target] if language_for(target) else []
    files: list[Path] = []
    for path in sorted(target.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS or part.endswith(".egg-info") for part in path.parts):
            continue
        if language_for(path):
            files.append(path)
    return files


def find_tests(target: Path, sources: list[Path]) -> list[Path]:
    found = [path for path in sources if is_test_file(path)]
    root = target if target.is_dir() else target.parent
    if root.is_dir():
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            if language_for(path) and is_test_file(path) and path not in found:
                found.append(path)
    return found
