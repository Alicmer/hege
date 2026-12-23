"""Shareable report card, Markdown summary, and `hege report` output."""

from __future__ import annotations

import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from hege.cli import main
from hege.engine import check_path
from hege.visual import format_html, format_markdown, format_svg, write_reports

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"


class ReportOutputTests(unittest.TestCase):
    def test_markdown_groups_findings_and_lists_files(self) -> None:
        report = check_path(SAMPLES / "bad_ai_style.py")
        text = format_markdown(report)
        self.assertIn("FAIL / 不合格", text)
        self.assertIn(f"{report.score}/100", text)
        self.assertIn("Placeholder code", text)
        self.assertIn("Swallowed exceptions", text)
        self.assertIn("Invented names and APIs", text)
        self.assertIn("Hardcoded secrets", text)
        self.assertIn("### Files", text)
        self.assertIn("bad_ai_style.py", text)
        self.assertIn("does not execute", text)

    def test_markdown_pass_sample(self) -> None:
        report = check_path(SAMPLES / "acceptable.py")
        text = format_markdown(report)
        self.assertIn("PASS / 合格", text)
        self.assertGreaterEqual(report.score, 75)
        self.assertIn("acceptable.py", text)

    def test_svg_is_well_formed_and_shows_verdict(self) -> None:
        report = check_path(SAMPLES / "bad_ai_style.py")
        svg = format_svg(report)
        root = ElementTree.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("不合格", svg)
        self.assertIn(str(report.score), svg)
        self.assertIn("Placeholder code", svg)
        self.assertIn("Hardcoded secrets", svg)

    def test_html_is_single_file_with_categories_and_files(self) -> None:
        report = check_path(SAMPLES / "bad_ai_style.py")
        html = format_html(report, format_svg(report))
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("不合格", html)
        self.assertIn("Findings by category", html)
        self.assertIn("Swallowed exceptions", html)
        self.assertIn("Invented names and APIs", html)
        self.assertIn("<svg ", html)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("src=", html)
        self.assertIn('xmlns="http://www.w3.org/2000/svg"', html)
        self.assertIn("bad_ai_style.py", html)

    def test_write_reports_creates_svg_png_html_and_markdown(self) -> None:
        report = check_path(SAMPLES / "acceptable.py")
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_reports(report, tmp)
            svg = paths["svg"].read_text(encoding="utf-8")
            html = paths["html"].read_text(encoding="utf-8")
            markdown = paths["markdown"].read_text(encoding="utf-8")
            png = paths["png"].read_bytes()
            self.assertIn("<svg", svg)
            self.assertIn("合格", svg)
            self.assertIn("<!DOCTYPE html>", html)
            self.assertIn("PASS / 合格", markdown)
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_cli_report_writes_bundle_and_prints_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch("sys.stdout", new=StringIO()) as stdout, patch("sys.stderr", new=StringIO()):
                code = main(["report", str(SAMPLES / "acceptable.py"), "--out", tmp])
            self.assertEqual(code, 0)
            self.assertIn("PASS / 合格", stdout.getvalue())
            out = Path(tmp)
            self.assertTrue((out / "hege-report.svg").is_file())
            self.assertTrue((out / "hege-report.png").is_file())
            self.assertTrue((out / "hege-report.html").is_file())
            self.assertTrue((out / "hege-report.md").is_file())

    def test_cli_report_fails_on_bad_sample(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch("sys.stdout", new=StringIO()) as stdout, patch("sys.stderr", new=StringIO()):
                code = main(["report", str(SAMPLES / "bad_ai_style.py"), "--out", tmp])
            self.assertEqual(code, 1)
            self.assertIn("FAIL / 不合格", stdout.getvalue())

    def test_cli_report_missing_path_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch("sys.stdout", new=StringIO()), patch("sys.stderr", new=StringIO()):
                code = main(["report", "/no/such/hege-path", "--out", tmp])
            self.assertEqual(code, 2)

    def test_report_does_not_run_tests_by_default(self) -> None:
        report = check_path(SAMPLES / "acceptable.py")
        self.assertFalse(report.tests_ran)
        with tempfile.TemporaryDirectory() as tmp:
            with patch("sys.stdout", new=StringIO()), patch("sys.stderr", new=StringIO()):
                main(["report", str(SAMPLES / "acceptable.py"), "--out", tmp])
            markdown = (Path(tmp) / "hege-report.md").read_text(encoding="utf-8")
        self.assertIn("Tests executed:** no", markdown)

    def test_existing_cli_still_prints_text_report(self) -> None:
        with patch("sys.stdout", new=StringIO()) as stdout:
            code = main([str(SAMPLES / "acceptable.py")])
        self.assertEqual(code, 0)
        self.assertIn("PASS / 合格", stdout.getvalue())
        self.assertIn("Findings:", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
