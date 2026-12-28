"""Compare two local source trees using real CLI invocations, no image backend.

Timing is descriptive rather than a flaky wall-clock gate. Output parity
includes the exact bytes on both streams and the exit status.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

CASES = (
    ("station", ("create", "女生在车站", "--count", "5", "--json")),
    ("garden", ("create", "女生在花园", "--count", "5", "--json")),
    ("direct_light", ("create", "窗边一位女生，窗光只落在墙上，不直接照脸", "--count", "3", "--json")),
    ("hand_contact", ("create", "一位女生在雨后街角，右手扶墙，左手握透明雨伞伞柄，两手可见，半身",
                      "--count", "3", "--json")),
    ("condition", ("create", "女生在街角，若下雨就撑伞，否则收伞；不要微笑", "--count", "3", "--json")),
    ("compile", ("compile", "examples/00-portrait-single.json", "--delivery", "--require-coordination", "--json")),
)


def _run(root, arguments):
    started = time.perf_counter()
    result = subprocess.run([sys.executable, "-m", "ds", *arguments], cwd=root,
                            env={**os.environ, "PYTHONPATH": str(root)}, capture_output=True, timeout=120)
    signature = {"exit": result.returncode, "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(),
                 "stderr_sha256": hashlib.sha256(result.stderr).hexdigest(),
                 "stdout_bytes": len(result.stdout)}
    return time.perf_counter() - started, signature


def _identity(root):
    def git(*arguments):
        result = subprocess.run(["git", *arguments], cwd=root, capture_output=True, text=True)
        return result.stdout.strip() if result.returncode == 0 else None
    return {"commit": git("rev-parse", "HEAD"), "ds_tree": git("rev-parse", "HEAD:ds"),
            "production_source_clean": git("status", "--porcelain", "--", "ds") == ""}


def benchmark(baseline, current, repeat):
    roots = {"before": baseline, "after": current}
    rows = []
    for name, arguments in CASES:
        timings = {label: [] for label in roots}
        signatures = {label: [] for label in roots}
        for label, root in roots.items():
            _run(root, arguments)  # warm imports/pycache equally before measuring
        for index in range(repeat):
            order = tuple(roots) if index % 2 == 0 else tuple(reversed(roots))
            for label in order:
                duration, signature = _run(roots[label], arguments)
                timings[label].append(duration)
                signatures[label].append(signature)
        medians = {label: statistics.median(values) for label, values in timings.items()}
        first = signatures["before"][0]
        parity = all(signature == first for observations in signatures.values() for signature in observations)
        rows.append({"case": name, "exact_parity": parity, "signature": first,
                     "before_s": round(medians["before"], 6), "after_s": round(medians["after"], 6),
                     "delta_pct": round(100 * (medians["after"] / medians["before"] - 1), 2),
                     "runs_s": {label: [round(value, 6) for value in values] for label, values in timings.items()}})
    return {"scope": "local_cli_only", "source": {label: _identity(root) for label, root in roots.items()},
            "python": sys.version.split()[0], "timing": "alternating_fresh_process_medians_not_a_gate", "repeats": repeat,
            "all_exact_parity": all(row["exact_parity"] for row in rows), "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--current", default=Path.cwd(), type=Path)
    parser.add_argument("--repeat", default=5, type=int)
    arguments = parser.parse_args()
    if not 1 <= arguments.repeat <= 20:
        parser.error("--repeat must be between 1 and 20")
    roots = [path.resolve() for path in (arguments.baseline, arguments.current)]
    if any(not (root / "ds/__main__.py").is_file() for root in roots):
        parser.error("both paths must point to ds source roots")
    report = benchmark(*roots, arguments.repeat)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["all_exact_parity"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
