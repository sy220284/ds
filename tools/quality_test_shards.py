"""Run every discovered unittest module once with deterministic balanced shards.

Coverage workers write distinct parallel data files; the CI's existing combine
and threshold gate stays authoritative. Discovery errors are fatal rather than
silently dropping modules.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


def plan_shards(modules: dict[str, int], workers: int) -> list[list[str]]:
    if workers < 1 or not modules or any(n < 1 for n in modules.values()):
        raise ValueError("nonempty test modules and a positive worker count are required")
    groups: list[list[str]] = [[] for _ in range(min(workers, len(modules)))]
    weights = [0] * len(groups)
    for name, weight in sorted(modules.items(), key=lambda item: (-item[1], item[0])):
        index = weights.index(min(weights))
        groups[index].append(name)
        weights[index] += weight
    return groups


def discover_counts(root: Path) -> dict[str, int]:
    sys.path.insert(0, str(root))
    loader = unittest.TestLoader()
    suite = loader.discover(str(root / "tests"))
    if loader.errors:
        raise ValueError("\n".join(loader.errors))
    counts: Counter[str] = Counter()
    def walk(item):
        if isinstance(item, unittest.TestSuite):
            for element in item:
                walk(element)
        else:
            counts[type(item).__module__] += item.countTestCases()
    walk(suite)
    if sum(counts.values()) != suite.countTestCases():
        raise ValueError("shard discovery count differs from unittest discovery")
    for module, expected in counts.items():
        actual = unittest.TestLoader().loadTestsFromName(module).countTestCases()
        if actual != expected:
            raise ValueError(f"{module}: module count {actual} != discovery count {expected}")
    return dict(counts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    counts = discover_counts(root)
    groups = plan_shards(counts, args.workers)
    if args.dry_run:
        print(json.dumps({"total":sum(counts.values()),"groups":groups,
                          "counts":[sum(counts[m] for m in g) for g in groups]}))
        return 0
    prefix = [sys.executable, "-m", "coverage", "run", "--parallel-mode"] if args.coverage else [sys.executable]
    path = os.pathsep.join([str(root),str(root/"tests"),os.environ.get("PYTHONPATH","")])
    env = {**os.environ,"PYTHONPATH":path}
    def run(item):
        index, group = item
        count = sum(counts[m] for m in group)
        print(f"Shard {index+1}/{len(groups)}: {count} tests ({len(group)} modules)",flush=True)
        proc = subprocess.run([*prefix,"-m","unittest",*group],cwd=root,env=env)
        print(f"Shard {index+1}: exit {proc.returncode}",flush=True)
        return proc.returncode
    with ThreadPoolExecutor(max_workers=len(groups)) as pool:
        codes = list(pool.map(run,enumerate(groups)))
    print(f"All {sum(counts.values())} discovered tests assigned; {sum(code==0 for code in codes)}/{len(codes)} shards passed",flush=True)
    return int(any(codes))


if __name__ == "__main__":
    sys.exit(main())
