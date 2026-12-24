"""Coverage reports distinguish actual statements, branches and CLI evidence."""
import unittest

from tools.quality_coverage import summarize, compare_rates, verify_cli_data


def report(*, lines=7, branches=3, include_cli=True):
    totals = {"covered_lines": lines, "num_statements": 10, "missing_lines": 10-lines,
              "covered_branches": branches, "num_branches": 6, "missing_branches": 6-branches}
    files = {name: {"summary": dict(totals)} for name in
             ("ds/cli/__init__.py", "ds/methods.py", "ds/assets.py")} if include_cli else {}
    return {"meta": {"branch_coverage": True}, "totals": totals, "files": files}


class CoverageReportTests(unittest.TestCase):
    def test_statement_and_branch_rates_are_not_blended(self):
        summary = summarize(report())
        self.assertEqual(summary["statements"], {"covered": 7, "total": 10, "percent": 70.0})
        self.assertEqual(summary["branches"], {"covered": 3, "total": 6, "percent": 50.0})

    def test_missing_branch_data_is_rejected(self):
        data = report()
        data["meta"]["branch_coverage"] = False
        with self.assertRaises(ValueError):
            summarize(data)

    def test_cli_proof_needs_coverage_of_all_child_only_routes(self):
        self.assertEqual(verify_cli_data(report()), [])
        self.assertTrue(verify_cli_data(report(include_cli=False)))
        data = report()
        data["files"]["ds/cli/__init__.py"]["summary"]["covered_lines"] = 0
        self.assertTrue(verify_cli_data(data))

    def test_flat_cli_coverage_is_not_package_entry_proof(self):
        data = report()
        data["files"]["ds/cli.py"] = data["files"].pop("ds/cli/__init__.py")
        self.assertTrue(verify_cli_data(data))
        # A workflow module or legacy adapter alone does not prove main/parser ran.
        data["files"]["ds/cli/workflows.py"] = data["files"]["ds/cli.py"]
        self.assertTrue(verify_cli_data(data))

    def test_cli_proof_requires_exact_package_path_component(self):
        data = report()
        data["files"]["notds/cli/__init__.py"] = data["files"].pop("ds/cli/__init__.py")
        self.assertTrue(verify_cli_data(data))
        data["files"]["installed\\site-packages\\ds\\cli\\__init__.py"] = data["files"].pop("notds/cli/__init__.py")
        self.assertEqual(verify_cli_data(data), [])
        for route in ("methods", "assets"):
            data = report()
            data["files"][f"notds/{route}.py"] = data["files"].pop(f"ds/{route}.py")
            self.assertTrue(verify_cli_data(data))

    def test_ratchet_compares_measured_rates_without_rounding(self):
        before = summarize(report())
        higher = summarize(report(lines=8, branches=4))
        lower = summarize(report(lines=6, branches=3))
        self.assertEqual(compare_rates(before, higher), [])
        self.assertEqual(compare_rates(before, lower), ["statements"])
