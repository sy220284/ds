"""Distributed CI must preserve exact test and coverage evidence."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.quality_ci import build_plan, validate_plan, validate_receipt, verify_receipts, coverage_digest, weights, verify_artifacts, write, read


class DistributedQualityTests(unittest.TestCase):
    def setUp(self):
        self.identity = {"sha": "a"*40, "run_id": "12", "attempt": "1"}
        self.modules = {f"test_{i}": [f"test_{i}.Case.test_{j}" for j in range(i+1)]
                        for i in range(8)}
        self.plan = build_plan(self.modules, self.identity, jobs=2, workers=2)

    def receipt(self, index):
        groups = self.plan["groups"][index]
        return {"identity": self.identity, "index": index, "workers": [
            {"modules": group, "tests": [t for m in group for t in self.modules[m]],
             "ok": True, "seconds": {m: 1.0 for m in group}}
            for group in groups]}

    def test_plan_is_deterministic_and_exact(self):
        validate_plan(self.plan, self.modules, self.identity)
        self.assertEqual(self.plan, build_plan(dict(reversed(list(self.modules.items()))),
                                              self.identity, jobs=2, workers=2))
        self.assertEqual(self.plan["total"], 36)

    def test_invalid_plan_rejected(self):
        p = copy.deepcopy(self.plan)
        p["groups"][0][0].append(p["groups"][1][0][0])
        with self.assertRaises(ValueError):
            validate_plan(p, self.modules, self.identity)
        with self.assertRaises(ValueError):
            validate_plan(self.plan, self.modules, {**self.identity, "sha":"b"*40})
        with self.assertRaises(ValueError):
            validate_plan(self.plan, {**self.modules, "extra":["extra.C.t"]}, self.identity)

    def test_actual_test_identity_and_success_required(self):
        r = self.receipt(0)
        validate_receipt(self.plan, r, 0)
        for mutation in ("missing", "duplicate", "failed", "wrong_revision", "wrong_module"):
            bad = copy.deepcopy(r)
            worker = bad["workers"][0]
            if mutation == "missing": worker["tests"].pop()
            if mutation == "duplicate": worker["tests"].append(worker["tests"][0])
            if mutation == "failed": worker["ok"] = False
            if mutation == "wrong_revision": bad["identity"]["sha"] = "b"*40
            if mutation == "wrong_module": worker["modules"].append("bogus")
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_receipt(self.plan, bad, 0)

    def test_all_jobs_required_and_no_duplicate_jobs(self):
        self.assertEqual(len(verify_receipts(self.plan, [self.receipt(0),self.receipt(1)])),8)
        for rows in ([self.receipt(0)], [self.receipt(0),self.receipt(0)]):
            with self.assertRaises(ValueError):
                verify_receipts(self.plan, rows)

    def test_timing_weights_use_valid_measured_modules(self):
        timings = {"modules":{"test_0":{"count":1,"seconds":100.0},
                              "test_1":{"count":2,"seconds":1.0},
                              "test_2":{"count":999,"seconds":999.0}}}
        p = build_plan(self.modules, self.identity, jobs=2, workers=2, timings=timings)
        validate_plan(p,self.modules,self.identity)
        self.assertEqual(p["weights_source"], "historical")
        # The expensive module must be assigned separately from the other
        # measured expensive group instead of being treated as one test.
        weight, _ = weights(self.modules, timings)
        self.assertGreater(weight["test_0"], weight["test_1"])
        self.assertNotEqual(weight["test_2"], 999000)
        self.assertEqual(build_plan(self.modules,self.identity,jobs=2,workers=2,
                                    timings={"modules":{}})["weights_source"],"count")

    def test_coverage_digest_requires_nonempty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"coverage.data"
            with self.assertRaises(ValueError):
                coverage_digest(path)
            path.write_bytes(b"")
            with self.assertRaises(ValueError):
                coverage_digest(path)
            path.write_bytes(b"coverage")
            self.assertEqual(len(coverage_digest(path)),64)

    def test_artifact_gate_binds_smoke_and_every_coverage_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root/"plan.json", self.plan)
            for index in range(2):
                folder = root/f"shard-{index}"
                folder.mkdir()
                data = folder/"coverage.data"
                data.write_bytes(f"shard {index}".encode())
                write(folder/"receipt.json", {**self.receipt(index),
                      "coverage_sha256":coverage_digest(data)})
            checks = root/"checks"
            checks.mkdir()
            (checks/"coverage.data").write_bytes(b"installed cli")
            write(checks/"receipt.json",{"identity":self.identity,
                  "coverage_sha256":coverage_digest(checks/"coverage.data")})
            write(checks/"imports.json",{})
            summary = {"covered_lines":1,"num_statements":2,"missing_lines":1,
                       "covered_branches":1,"num_branches":2,"missing_branches":1}
            report = {"meta":{"branch_coverage":True},"totals":summary,
                      "files":{p:{"summary":summary} for p in
                               ("ds/cli/__init__.py","ds/methods.py","ds/assets.py")}}
            write(checks/"installed-cli.json",report)
            with patch("tools.quality_ci.discover",return_value=self.modules), \
                 patch("tools.quality_ci.identity",return_value=self.identity):
                self.assertEqual(verify_artifacts(root/"plan.json",root,root/"combined",root/"out"),0)
                self.assertEqual(read(root/"out"/"test-evidence.json")["total"],36)
                self.assertEqual(len(list((root/"combined").glob(".coverage.part*"))),3)
                (root/"shard-0"/"coverage.data").write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError,"digest mismatch"):
                    verify_artifacts(root/"plan.json",root,root/"combined",root/"out")
                (root/"shard-0"/"coverage.data").write_bytes(b"shard 0")
                write(checks/"installed-cli.json",{**report,"files":{}})
                with self.assertRaisesRegex(ValueError,"installed CLI route"):
                    verify_artifacts(root/"plan.json",root,root/"combined",root/"out")


class StrictCoverageCombineTests(unittest.TestCase):
    """Real SQLite files exercise the same combine command used in all CI jobs."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name) / ".coverage"

    def raw(self, suffix, arcs):
        from coverage import CoverageData
        data = CoverageData(basename=str(self.base) + "." + suffix)
        data.add_arcs(arcs)
        data.write()
        return Path(data.data_filename())

    def combine(self):
        import os
        import subprocess
        import sys
        root = Path(__file__).resolve().parents[1]
        return subprocess.run([sys.executable, str(root/"tools/quality_ci.py"), "combine"],
                              cwd=root, capture_output=True, text=True,
                              env={**os.environ,"COVERAGE_FILE":str(self.base),
                                   "COVERAGE_RCFILE":str(root/"pyproject.toml")})

    def test_corrupt_input_is_fatal_even_with_valid_data(self):
        good = self.raw("a-valid", {"ds/example.py": [(1, 2)]})
        broken = Path(str(self.base) + ".z-corrupt")
        broken.write_bytes(b"corrupt sqlite file")
        result = self.combine()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("file is not a database", result.stderr)
        self.assertFalse(self.base.exists(), "failed combine must not publish partial coverage")
        self.assertTrue(good.exists())
        self.assertTrue(broken.exists())

    def test_valid_branch_inputs_preserve_union_and_duplicates(self):
        import shutil
        from coverage import CoverageData
        good = self.raw("a-valid", {"ds/example.py": [(1, 2)]})
        shutil.copyfile(good, Path(str(self.base)+".b-duplicate"))
        self.raw("c-valid", {"ds/example.py": [(2, -1)]})
        self.raw("d-empty", {})
        result = self.combine()
        self.assertEqual(result.returncode, 0, result.stderr)
        combined = CoverageData(basename=str(self.base))
        combined.read()
        self.assertTrue(combined.has_arcs())
        self.assertEqual(set(combined.arcs("ds/example.py")), {(1, 2), (2, -1)})
        self.assertEqual(list(self.base.parent.glob(".coverage.*")), [],
                         "reporting must not implicitly combine raw files again")

    def test_no_inputs_is_fatal(self):
        result = self.combine()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No data to combine", result.stderr)
        self.assertFalse(self.base.exists())

    def test_line_only_inputs_are_not_branch_coverage_proof(self):
        from coverage import CoverageData
        data = CoverageData(basename=str(self.base)+".lines")
        data.add_lines({"ds/example.py":[1]})
        data.write()
        result = self.combine()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("branch coverage", result.stderr)
        self.assertFalse(self.base.exists())

    def test_unexpected_directory_is_not_ignored(self):
        good = self.raw("valid", {"ds/example.py": [(1, 2)]})
        folder = Path(str(self.base)+".directory")
        folder.mkdir()
        result = self.combine()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a regular coverage file", result.stderr)
        self.assertTrue(good.exists())
        self.assertFalse(self.base.exists())

    def test_preexisting_output_is_not_reused(self):
        self.base.write_bytes(b"old result")
        self.raw("valid", {"ds/example.py": [(1, 2)]})
        result = self.combine()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("existing output", result.stderr)
        self.assertEqual(self.base.read_bytes(), b"old result")
