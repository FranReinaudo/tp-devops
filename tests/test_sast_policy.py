"""Comprueba que un analisis fallido o incompleto nunca habilite publicar."""
import unittest

from ci.check_sast import SERVICES, check_report


def report(*severities):
    return {
        "paths": {"scanned": [f"{service}/source" for service in SERVICES]},
        "errors": [],
        "results": [{"extra": {"severity": severity}} for severity in severities],
    }


class SastPolicyTests(unittest.TestCase):
    def test_clean_scan_passes(self):
        self.assertEqual(check_report(report()), [])

    def test_warnings_remain_report_only(self):
        self.assertEqual(check_report(report("WARNING", "INFO", "MEDIUM", "LOW")), [])

    def test_high_findings_block_even_with_warnings(self):
        self.assertEqual(len(check_report(report("WARNING", "ERROR", "HIGH", "CRITICAL"))), 3)

    def test_incomplete_scan_is_rejected(self):
        incomplete = report()
        incomplete["paths"]["scanned"].pop()
        for broken in ({}, {"results": []}, incomplete):
            with self.subTest(report=broken), self.assertRaises(ValueError):
                check_report(broken)

    def test_engine_errors_and_unknown_severity_are_rejected(self):
        failed = report()
        failed["errors"] = [{"message": "timeout"}]
        for broken in (failed, report("UNKNOWN")):
            with self.subTest(report=broken), self.assertRaises(ValueError):
                check_report(broken)

    def test_parser_error_identifies_file_and_reason(self):
        failed = report()
        failed["errors"] = [{"path": "api-clientes/Dockerfile", "message": "PartialParsing"}]
        with self.assertRaisesRegex(ValueError, "api-clientes/Dockerfile: PartialParsing"):
            check_report(failed)


if __name__ == "__main__":
    unittest.main()
