"""Gate tests: the bad AI-style samples fail and the acceptable samples pass."""

from __future__ import annotations

import unittest
from pathlib import Path

from hege.engine import check_path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"


class SampleGateTests(unittest.TestCase):
    def test_bad_python_sample_fails(self) -> None:
        report = check_path(SAMPLES / "bad_ai_style.py")
        self.assertFalse(report.passed)
        self.assertLess(report.score, 75)
        rule_ids = {item.rule_id for item in report.findings}
        self.assertIn("undefined-name", rule_ids)
        self.assertIn("swallowed-exception", rule_ids)
        self.assertTrue({"insecure-eval", "hardcoded-secret", "hardcoded-api-token"} & rule_ids)

    def test_acceptable_python_sample_passes(self) -> None:
        report = check_path(SAMPLES / "acceptable.py")
        blocking = [item for item in report.findings if item.severity in {"critical", "error"}]
        self.assertEqual(blocking, [], msg=report.findings)
        self.assertTrue(report.passed, msg=report.reasons)
        self.assertGreaterEqual(report.score, 75)

    def test_bad_javascript_sample_fails(self) -> None:
        report = check_path(SAMPLES / "bad_ai_style.js")
        self.assertFalse(report.passed)
        rule_ids = {item.rule_id for item in report.findings}
        self.assertIn("hallucinated-api", rule_ids)
        self.assertIn("swallowed-exception", rule_ids)
        self.assertIn("insecure-eval", rule_ids)

    def test_acceptable_javascript_sample_passes(self) -> None:
        report = check_path(SAMPLES / "acceptable.js")
        blocking = [item for item in report.findings if item.severity in {"critical", "error"}]
        self.assertEqual(blocking, [], msg=report.findings)
        self.assertTrue(report.passed, msg=report.reasons)

    def test_acceptable_typescript_sample_passes(self) -> None:
        report = check_path(SAMPLES / "acceptable.ts")
        blocking = [item for item in report.findings if item.severity in {"critical", "error"}]
        self.assertEqual(blocking, [], msg=report.findings)
        self.assertTrue(report.passed, msg=report.reasons)


if __name__ == "__main__":
    unittest.main()
