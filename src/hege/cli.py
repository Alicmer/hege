"""Command-line interface for hege."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from hege import __version__
from hege.engine import check_path
from hege.report import format_json, format_text
from hege.visual import format_markdown, write_reports


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hege",
        description=(
            "Check whether source code meets local quality gates. "
            "合格 means acceptable quality, not that a human wrote the code. "
            "Use `hege report <path>` to write a visual report card."
        ),
    )
    parser.add_argument("path", nargs="?", default=".", help="File or directory to check")
    parser.add_argument("--json", action="store_true", help="Print a JSON report")
    parser.add_argument(
        "--min-score",
        type=int,
        default=75,
        help="Minimum score required to pass (default: 75)",
    )
    parser.add_argument(
        "--run-tests",
        action="store_true",
        help="Execute discovered tests. This runs project code; leave off for untrusted snippets.",
    )
    parser.add_argument("--version", action="version", version=f"hege {__version__}")
    return parser


def build_report_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hege report",
        description=(
            "Write a shareable report card: SVG, PNG, single-file HTML, and Markdown. "
            "Does not execute the checked code unless --run-tests is set."
        ),
    )
    parser.add_argument("path", nargs="?", default=".", help="File or directory to check")
    parser.add_argument(
        "--out",
        default="hege-report",
        help="Directory for hege-report.svg, .png, .html, and .md (default: hege-report)",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=75,
        help="Minimum score required to pass (default: 75)",
    )
    parser.add_argument(
        "--run-tests",
        action="store_true",
        help="Execute discovered tests. This runs project code; leave off for untrusted snippets.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    argv_list = list(sys.argv[1:] if argv is None else argv)
    if argv_list[:1] == ["report"]:
        return _report_main(argv_list[1:])
    parser = build_parser()
    args = parser.parse_args(argv_list)
    if args.min_score < 0 or args.min_score > 100:
        parser.error("--min-score must be between 0 and 100")
    report = check_path(Path(args.path), min_score=args.min_score, run_tests=args.run_tests)
    output = format_json(report) if args.json else format_text(report)
    sys.stdout.write(output)
    if any(item.rule_id == "path-missing" for item in report.findings):
        return 2
    return 0 if report.passed else 1


def _report_main(argv: list[str]) -> int:
    parser = build_report_parser()
    args = parser.parse_args(argv)
    if args.min_score < 0 or args.min_score > 100:
        parser.error("--min-score must be between 0 and 100")
    report = check_path(Path(args.path), min_score=args.min_score, run_tests=args.run_tests)
    paths = write_reports(report, args.out)
    sys.stdout.write(format_markdown(report))
    for kind in ("svg", "png", "html", "markdown"):
        sys.stderr.write(f"wrote {paths[kind]}\n")
    if any(item.rule_id == "path-missing" for item in report.findings):
        return 2
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
