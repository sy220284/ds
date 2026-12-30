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
