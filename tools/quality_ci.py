"""Plan, execute, and verify distributed full-suite CI with exact evidence.

Module timing is an optimization hint only; discovery and actual test IDs
remain authoritative. All receipts bind to the same checked-out revision and
Actions run attempt, with a digest for every combined coverage data file.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
import unittest
import warnings

# Support both direct scripts and module imports from the test suite.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.quality_test_shards import plan_shards


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2)+"\n",
                    encoding="utf-8")


def identity() -> dict:
    return {"sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                           text=True).strip(),
            "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
            "attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "1")}


def walk(suite):
    if isinstance(suite, unittest.TestSuite):
        for item in suite:
            yield from walk(item)
    else:
        yield suite


def discover() -> dict[str, list[str]]:
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT/"tests"))
    if loader.errors:
        raise ValueError("\n".join(loader.errors))
    rows = defaultdict(list)
    for test in walk(suite):
        rows[type(test).__module__].append(test.id())
    modules = {key: sorted(ids) for key, ids in sorted(rows.items())}
    if sum(map(len, modules.values())) != suite.countTestCases():
        raise ValueError("discovery count differs from test ID count")
    for name, ids in modules.items():
        check = unittest.TestLoader()
        loaded = sorted(test.id() for test in walk(check.loadTestsFromName(name)))
        if check.errors or loaded != ids:
            raise ValueError(f"{name}: module load differs from discovery")
    return modules


def weights(modules: dict, timings: dict | None) -> tuple[dict, str]:
    counts = {key: len(ids) for key, ids in modules.items()}
    measured = {}
    for key, row in (timings or {}).get("modules", {}).items():
        if key not in counts or not isinstance(row, dict) or row.get("count") != counts[key]:
            continue
        value = row.get("seconds")
        if type(value) in (float, int) and math.isfinite(value) and 0 < value < 86400:
            measured[key] = value
    if not measured:
        return counts, "count"
    typical = statistics.median(measured[key]/counts[key] for key in measured)
    return {key: max(1, round(1000 * measured.get(key, typical*count)))
            for key, count in counts.items()}, "historical"


def build_plan(modules: dict, revision: dict, *, jobs: int = 4, workers: int = 2,
               timings: dict | None = None) -> dict:
    if jobs < 1 or workers < 1 or len(modules) < jobs*workers or any(not ids for ids in modules.values()):
        raise ValueError("nonempty module for every worker required")
    ids = [t for tests in modules.values() for t in tests]
    if not all(isinstance(t,str) for t in ids) or len(ids) != len(set(ids)):
        raise ValueError("unique discovered test IDs required")
    weight, source = weights(modules, timings)
    groups = plan_shards(weight, jobs*workers)
    # Pair heavy and light workers so each runner has a comparable load.
    groups.sort(key=lambda group: (-sum(weight[m] for m in group), tuple(group)))
    nested = [[] for _ in range(jobs)]
    for i, group in enumerate(groups):
        row, col = divmod(i, jobs)
        nested[col if row % 2 == 0 else jobs-1-col].append(group)
    return {"version":1, "identity":revision, "total":len(ids), "modules":modules,
            "groups":nested, "weights_source":source,
            "estimated_worker_weights":[[sum(weight[m] for m in group) for group in job]
                                        for job in nested]}


def validate_plan(plan: dict, modules: dict, revision: dict) -> None:
    if (plan["version"] != 1 or plan["identity"] != revision or plan["modules"] != modules
            or plan["total"] != sum(map(len, modules.values()))):
        raise ValueError("plan identity or discovery mismatch")
    groups = plan["groups"]
    if not groups or any(not job or any(not group for group in job) for job in groups):
        raise ValueError("empty shard")
    assigned = [m for job in groups for group in job for m in group]
    if Counter(assigned) != Counter(modules.keys()):
        raise ValueError("missing or repeated module in plan")
    ids = [t for tests in modules.values() for t in tests]
    if len(ids) != len(set(ids)):
        raise ValueError("repeated test ID")


def validate_receipt(plan: dict, receipt: dict, index: int) -> None:
    if receipt["identity"] != plan["identity"] or receipt["index"] != index:
        raise ValueError("receipt identity/index mismatch")
    groups = plan["groups"][index]
    if len(receipt["workers"]) != len(groups):
        raise ValueError("wrong number of workers")
    for group, actual in zip(groups, receipt["workers"]):
        expected = [t for m in group for t in plan["modules"][m]]
        if (actual["modules"] != group or actual["ok"] is not True
                or Counter(actual["tests"]) != Counter(expected)):
            raise ValueError("worker failed or executed a different test set")
        seconds = actual["seconds"]
        if (set(seconds) != set(group) or any(type(v) not in (int,float) or
                not math.isfinite(v) or v < 0 for v in seconds.values())):
            raise ValueError("invalid module timing evidence")


def verify_receipts(plan: dict, receipts: list[dict]) -> dict:
    indexes = [receipt["index"] for receipt in receipts]
    if Counter(indexes) != Counter(range(len(plan["groups"]))):
        raise ValueError("missing or duplicate job receipt")
    timings = {}
    for receipt in receipts:
        validate_receipt(plan, receipt, receipt["index"])
        for worker in receipt["workers"]:
            for module, seconds in worker["seconds"].items():
                timings[module] = {"count":len(plan["modules"][module]), "seconds":seconds}
    return timings


def coverage_digest(path: Path) -> str:
    if not path.is_file() or path.stat().st_size <= 0:
        raise ValueError(f"missing or empty coverage data: {path}")
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def combine_coverage() -> int:
    """Reject incomplete coverage unions, even if coverage reports exit zero.

    Keep the raw evidence on failure. A previous or partially written combined
    file must never be mistaken for the output of this invocation.
    """
    from coverage import Coverage
    from coverage.exceptions import CoverageException, CoverageWarning

    cov = Coverage(messages=True)
    target = Path(cov.get_option("run:data_file")).resolve()
    if target.exists():
        print(f"Coverage combine refused existing output: {target}", file=sys.stderr)
        return 1
    try:
        # Capture the same parallel-file population explicitly. Coverage 7.18+
        # may combine remaining inputs implicitly during reporting, so consume
        # them only after the complete strict union succeeds.
        inputs = sorted(path for path in target.parent.iterdir()
                        if path.name.startswith(target.name + ".")
                        and not path.name.endswith("-journal")) if target.parent.is_dir() else []
        for path in inputs:
            if not path.is_file() or path.stat().st_size <= 0:
                raise ValueError(f"not a regular coverage file or empty: {path}")
        with warnings.catch_warnings():
            warnings.simplefilter("error", CoverageWarning)
            cov.combine(data_paths=[str(path) for path in inputs], strict=True, keep=True)
            if not cov.get_data().has_arcs():
                raise ValueError("combined data does not contain branch coverage")
            cov.save()
        for path in inputs:
            path.unlink()
    except (CoverageException, CoverageWarning, ValueError, OSError) as exc:
        target.unlink(missing_ok=True)
        print(f"Coverage combine failed: {exc}", file=sys.stderr)
        return 1
    return 0


class EvidenceResult(unittest.TextTestResult):
    """Record actual started tests (including skipped tests) and wall durations."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ids = []
        self.seconds = defaultdict(float)
        self.started = 0.0

    def startTest(self, test):
        self.ids.append(test.id())
        self.started = time.monotonic()
        super().startTest(test)

    def stopTest(self, test):
        self.seconds[type(test).__module__] += time.monotonic()-self.started
        super().stopTest(test)


def worker(plan_path: Path, index: int, worker_index: int, out: Path) -> int:
    plan = read(plan_path)
    if plan["identity"] != identity():
        raise ValueError("worker revision changed")
    sys.path.insert(0,str(ROOT/"tests"))
    group = plan["groups"][index][worker_index]
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(group)
    if loader.errors:
        raise ValueError("\n".join(loader.errors))
    planned = [t for m in group for t in plan["modules"][m]]
    if Counter(t.id() for t in walk(suite)) != Counter(planned):
        raise ValueError("worker suite differs from plan")
    result = unittest.TextTestRunner(verbosity=1, resultclass=EvidenceResult).run(suite)
    ok = result.wasSuccessful() and Counter(result.ids) == Counter(planned)
    write(out, {"modules":group,"tests":result.ids,"ok":ok,
                "seconds":{m:result.seconds[m] for m in group}})
    return int(not ok)


def run_job(plan_path: Path, index: int, out: Path, use_coverage: bool) -> int:
    plan = read(plan_path)
    validate_plan(plan, discover(), identity())
    if not 0 <= index < len(plan["groups"]):
        raise ValueError("job index outside plan")
    out = out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    plan_path = plan_path.resolve()
    prefix = [sys.executable, "-m", "coverage", "run", "--parallel-mode"] if use_coverage else [sys.executable]
    def run(i):
        evidence = out/f"worker-{i}.json"
        args = [*prefix, str(Path(__file__).resolve()), "worker", str(plan_path),
                str(index), str(i), str(evidence)]
        print(f"Job {index+1} worker {i+1}: {sum(len(plan['modules'][m]) for m in plan['groups'][index][i])} tests",flush=True)
        subprocess.run(args,cwd=ROOT,check=True)
        return read(evidence)
    with ThreadPoolExecutor(max_workers=len(plan["groups"][index])) as pool:
        results = list(pool.map(run,range(len(plan["groups"][index]))))
    receipt = {"identity":identity(),"index":index,"workers":results}
    validate_receipt(plan,receipt,index)
    if use_coverage:
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "combine"],
                       cwd=ROOT, check=True)
        source = Path(os.environ.get("COVERAGE_FILE",str(ROOT/".coverage")))
        data = out/"coverage.data"
        shutil.copyfile(source,data)
        receipt["coverage_sha256"] = coverage_digest(data)
    write(out/"receipt.json",receipt)
    print(f"Job {index+1}: {sum(len(w['tests']) for w in results)} actual tests passed",flush=True)
    return 0


def verify_artifacts(plan_path: Path, directory: Path, combined: Path, out: Path) -> int:
    plan = read(plan_path)
    validate_plan(plan,discover(),identity())
    jobs = [directory/f"shard-{i}" for i in range(len(plan["groups"]))]
    receipts = [read(job/"receipt.json") for job in jobs]
    timings = verify_receipts(plan,receipts)
    smoke = directory/"checks"
    proof = read(smoke/"receipt.json")
    if proof["identity"] != identity():
        raise ValueError("installed CLI proof checkout mismatch")
    from tools.quality_coverage import verify_cli_data
    errors = verify_cli_data(read(smoke/"installed-cli.json"))
    if errors:
        raise ValueError("; ".join(errors))
    sources = [(job/"coverage.data", receipt["coverage_sha256"])
               for job,receipt in zip(jobs,receipts)]
    sources.append((smoke/"coverage.data",proof["coverage_sha256"]))
    for data,digest in sources:
        if coverage_digest(data) != digest:
            raise ValueError(f"coverage artifact digest mismatch: {data}")
    combined.mkdir(parents=True,exist_ok=True)
    for i,(data,_) in enumerate(sources):
        shutil.copyfile(data,combined/f".coverage.part{i}")
    out.mkdir(parents=True,exist_ok=True)
    for name in ("installed-cli.json","imports.json"):
        shutil.copyfile(smoke/name,out/name)
    write(out/"test-timings.json",{"identity":identity(),"modules":timings})
    write(out/"test-evidence.json",{"identity":identity(),"total":plan["total"],
                                   "jobs":len(jobs),"workers":sum(map(len,plan["groups"])),
                                   "weights_source":plan["weights_source"]})
    print(f"All {plan['total']} discovered tests executed exactly once; {len(jobs)}/{len(jobs)} jobs passed.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    p = sub.add_parser("plan")
    p.add_argument("output",type=Path)
    p.add_argument("--jobs",type=int,default=4)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--timings",type=Path)
    p = sub.add_parser("worker")
    p.add_argument("plan",type=Path)
    p.add_argument("index",type=int)
    p.add_argument("worker",type=int)
    p.add_argument("output",type=Path)
    p = sub.add_parser("run")
    p.add_argument("plan",type=Path)
    p.add_argument("index",type=int)
    p.add_argument("output",type=Path)
    p.add_argument("--coverage",action="store_true")
    sub.add_parser("combine", help="combine coverage, failing on corrupt or missing data")
    p = sub.add_parser("smoke-receipt")
    p.add_argument("output",type=Path)
    p = sub.add_parser("verify")
    p.add_argument("plan",type=Path)
    p.add_argument("artifacts",type=Path)
    p.add_argument("combined",type=Path)
    p.add_argument("output",type=Path)
    args = parser.parse_args()
    if args.command == "plan":
        plan = build_plan(discover(),identity(),jobs=args.jobs,workers=args.workers,
                          timings=read(args.timings) if args.timings and args.timings.exists() else None)
        write(args.output,plan)
        print(f"{plan['total']} tests discovered; {len(plan['groups'])} runner jobs; {plan['weights_source']} weights")
        return 0
    if args.command == "worker":
        return worker(args.plan,args.index,args.worker,args.output)
    if args.command == "run":
        return run_job(args.plan,args.index,args.output,args.coverage)
    if args.command == "combine":
        return combine_coverage()
    if args.command == "smoke-receipt":
        write(args.output/"receipt.json",{"identity":identity(),
              "coverage_sha256":coverage_digest(args.output/"coverage.data")})
        return 0
    return verify_artifacts(args.plan,args.artifacts,args.combined,args.output)


if __name__ == "__main__":
    raise SystemExit(main())
