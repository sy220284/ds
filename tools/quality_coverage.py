"""Summarize real coverage.py data and optionally enforce a measured ratchet."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def summarize(report: dict) -> dict:
    if report.get("meta", {}).get("branch_coverage") is not True:
        raise ValueError("coverage report must include branch coverage")
    totals = report.get("totals", {})
    summary = {}
    for label, covered_key, total_key, missing_key in (
        ("statements", "covered_lines", "num_statements", "missing_lines"),
        ("branches", "covered_branches", "num_branches", "missing_branches"),
    ):
        covered, total, missing = (totals.get(k) for k in (covered_key, total_key, missing_key))
        if (any(type(n) is not int for n in (covered, total, missing)) or not 0 <= covered <= total
                or total <= 0 or missing != total - covered):
            raise ValueError(f"invalid or empty {label} counts")
        summary[label] = {"covered": covered, "total": total, "percent": covered / total * 100}
    return summary


def compare_rates(before: dict, after: dict) -> list[str]:
    """Use integer fractions; never compare rounded display percentages."""
    return [key for key in ("statements", "branches")
            if after[key]["covered"] * before[key]["total"] < before[key]["covered"] * after[key]["total"]]


def verify_cli_data(report: dict) -> list[str]:
    """For a child-only installed CLI smoke, require real data on each route."""
    summarize(report)
    files = report.get("files", {})
    errors = []
    # The package's __init__ owns the actual parser/main and is the console
    # script target. A legacy flat module or workflow adapter is not evidence.
    for route in ("ds/cli/__init__.py", "ds/methods.py", "ds/assets.py"):
        matches = [value.get("summary", {}) for path, value in files.items()
                   if (normalized := path.replace("\\", "/")) == route
                   or normalized.endswith("/" + route)]
        if not any(row.get("covered_lines", 0) > 0 and row.get("covered_branches", 0) > 0 for row in matches):
            errors.append(f"no branch/line data for installed CLI route {route}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--cli-proof", action="store_true")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--ratchet", action="store_true",
                        help="reject lower rates than a comparable, measured baseline")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.ratchet and not args.baseline:
        parser.error("--ratchet requires a measured --baseline")
    report = json.loads(args.report.read_text(encoding="utf-8"))
    result = summarize(report)
    errors = verify_cli_data(report) if args.cli_proof else []
    if args.baseline:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        regressions = compare_rates(baseline["metrics"], result)
        result["baseline_comparison"] = {
            "source_commit": baseline["source_commit"], "lower_rates": regressions,
            "ratchet_enforced": args.ratchet,
        }
        if args.ratchet and regressions:
            errors.append("coverage below measured baseline: " + ", ".join(regressions))
    result["ok"] = not errors
    result["errors"] = errors
    text = json.dumps(result, indent=2) + "\n"
    print(text, end="")
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
