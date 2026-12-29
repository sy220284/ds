"""Run explicit direction-level code witnesses, never a visual-quality claim."""
import argparse
import concurrent.futures
from contextlib import redirect_stdout
import hashlib
import json
from pathlib import Path
import os
import re
import subprocess
import sys
import unittest


class Outcomes(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.outcomes = {}
        self.details = {}

    def mark(self, test, state, message=None):
        owner = getattr(test, "test_case", test)
        key = owner.id()
        # A partial skip or failed subtest may not be overwritten by success.
        priority = {"not_completed": 0, "pass": 1, "not_measured": 2, "fail": 3}
        if priority[state] >= priority.get(self.outcomes.get(key, "not_completed"), 0):
            self.outcomes[key] = state
        if message:
            self.details.setdefault(key, []).append(message)

    def startTest(self, test):
        super().startTest(test)
        self.mark(test, "not_completed")

    def addSuccess(self, test):
        super().addSuccess(test)
        self.mark(test, "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.mark(test, "fail", str(err[1]))

    def addError(self, test, err):
        super().addError(test, err)
        self.mark(test, "fail", str(err[1]))

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.mark(test, "fail", str(err[1]))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.mark(test, "not_measured", reason)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.mark(test, "not_measured", str(err[1]))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.mark(test, "fail", "unexpected success: review expected failure")


def worker(names):
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(names)
    result = Outcomes()
    with redirect_stdout(sys.stderr):
        suite.run(result)
    return {"outcomes":result.outcomes,"details":result.details,"tests_run":result.testsRun}


def run_group(script, root, names):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(root), str(root / "tests")))
    if not names:
        return {"outcomes":{},"details":{},"tests_run":0}
    try:
        process = subprocess.run([sys.executable, str(script), "--worker", *names], cwd=root,
                                 env=env, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return {"outcomes":{},"details":{"worker":["witness group timed out"]},"tests_run":0}
    if process.returncode:
        return {"outcomes":{}, "details":{"worker":[process.stderr[-3000:]]}, "tests_run":0}
    try:
        return json.loads(process.stdout)
    except json.JSONDecodeError:
        return {"outcomes":{},"details":{"worker":["worker output was not JSON"]},"tests_run":0}


def validate_manifest(manifest, expected):
    rows = manifest.get("directions", [])
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):
        raise ValueError("direction witness rows must be objects")
    ids = [r.get("id") for r in rows]
    if manifest.get("schema_version") != 1 or ids != expected or len(set(ids)) != 100:
        raise ValueError("direction witness manifest must match all 100 ledger IDs")
    allowed = {"code_gap", "image_validation", "holdout_paused", "final_main_benchmark", "image_paused"}
    for r in rows:
        tests=r.get("witness_tests")
        if (not isinstance(tests, list) or any(not isinstance(n,str) for n in tests)
                or len(set(tests)) != len(tests)
                or any(not re.fullmatch(r"test_[A-Za-z0-9_]+\.[A-Za-z0-9_]+\.test_[A-Za-z0-9_]+", n) for n in tests)):
            raise ValueError(f"invalid test selectors: {r['id']}")
        paused=r.get("id") in ("099","100")
        if r.get("image_paused") is not paused or bool(tests) == paused:
            raise ValueError(f"unpaused directions need code tests; paused image directions must not use them: {r['id']}")
        if not isinstance(r.get("code_contract"),str) or not r["code_contract"].strip():
            raise ValueError(f"missing finite contract: {r['id']}")
        kind=r.get("remaining_kind")
        if bool(r.get("remaining")) != bool(kind) or (kind and kind not in allowed) or (kind=="image_paused") != paused:
            raise ValueError(f"invalid remaining scope: {r['id']}")
    return rows


def grade_directions(rows, outcomes):
    graded = []
    for r in rows:
        states = {n:outcomes.get(n,"not_measured") for n in r["witness_tests"]}
        result = ("image_paused" if r["image_paused"] else "fail" if "fail" in states.values()
                  else "not_measured" if any(v != "pass" for v in states.values())
                  else "scoped_witness_pass_remaining" if r["remaining"] else "scoped_witness_pass")
        graded.append({**r,"witness_result":result,"actual_tests":states})
    return graded


def evaluate(root, manifest, workers):
    ledger = json.loads((root / "evaluation/overhaul/directions.json").read_text())
    rows = validate_manifest(manifest, [r["id"] for r in ledger["directions"]])
    names = sorted({n for r in rows for n in r["witness_tests"]})
    groups = [names[i::workers] for i in range(workers)]
    outcomes, details, count = {}, {}, 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for result in pool.map(lambda n: run_group(Path(__file__).resolve(),root,n), groups):
            outcomes.update(result["outcomes"])
            details.update(result["details"])
            count += result["tests_run"]
    graded = grade_directions(rows,outcomes)
    return {"scope":"bounded_code_witnesses_not_release_or_image_acceptance",
            "unique_test_count":len(names),"worker_tests_started":count,
            "selected_tests_observed":sum(n in outcomes for n in names),
            "outcomes":{n:outcomes.get(n,"not_measured") for n in names},"details":details,
            "direction_counts":{k:sum(r["witness_result"]==k for r in graded) for k in
                ("scoped_witness_pass","scoped_witness_pass_remaining","fail","not_measured","image_paused")},
            "remaining_by_kind":{k:sum(r["remaining_kind"]==k for r in graded) for k in
                ("code_gap","image_validation","holdout_paused","final_main_benchmark","image_paused")},
            "directions":graded}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--worker",nargs="+")
    parser.add_argument("--repo",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--manifest",type=Path)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker),ensure_ascii=False)); return 0
    if args.output is None or args.workers < 1:
        parser.error("--output and a positive --workers value are required")
    root=args.repo.resolve()
    manifest=args.manifest or root / "evaluation/overhaul/direction-witnesses.json"
    data=manifest.read_bytes()
    def git(*words):
        return subprocess.check_output(["git",*words],cwd=root,text=True).strip()
    def stamp():
        return (git("rev-parse","HEAD"),git("write-tree"),git("status","--porcelain"))
    before=stamp()
    if git("diff","--name-only") or any(line.startswith("??") for line in before[2].splitlines()):
        parser.error("witness checkout must match its staged index; stage or isolate untracked source first")
    result=evaluate(root,json.loads(data),args.workers)
    after=stamp()
    unchanged=before==after and not git("diff","--name-only")
    result.update(manifest_sha256=hashlib.sha256(data).hexdigest(), commit=before[0],
                  index_tree=before[1],worktree_status=before[2],source_unchanged=unchanged)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:result[k] for k in ("scope","unique_test_count","worker_tests_started","selected_tests_observed","direction_counts","remaining_by_kind","index_tree","source_unchanged")},ensure_ascii=False),flush=True)
    if not unchanged:
        return 2
    return 1 if result["direction_counts"]["fail"] or result["direction_counts"]["not_measured"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
