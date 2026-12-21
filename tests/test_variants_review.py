"""Regression tests for validation-aware deterministic variant selection."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.compiler import validate_scene
from ds.workflow import WorkflowError, variants


def draft(lens=50, focus=.25):
    return {
        "schema_version": 1, "goal":"比较焦段和对焦距离", "profile":"scene",
        "fields":{
            "camera.lens_mm":{"status":"variable","value":lens},
            "camera.focus_distance_m":{"status":"variable","value":focus},
        },
    }


def camera_specs(scenes):
    return [(s["fields"]["camera.lens_mm"]["value"],
             s["fields"]["camera.focus_distance_m"]["value"]) for s in scenes]


OPTIONS = {"camera.lens_mm":[50,85,200],"camera.focus_distance_m":[.10,.25]}


class VariantValidationTests(unittest.TestCase):
    def test_refills_bad_draws_and_keeps_original_valid_prefix(self):
        base = draft()
        original = copy.deepcopy(base)
        for seed in (1,3,4,5,6):
            with self.subTest(seed=seed):
                legacy = variants(base,OPTIONS,3,seed)
                kept = camera_specs(s for s in legacy if validate_scene(s)["ok"])
                results = variants(base,OPTIONS,3,seed,validator=validate_scene)
                actual = camera_specs(results)
                self.assertEqual(actual[:len(kept)],kept)
                self.assertEqual(len(set(actual)),3)
                self.assertNotIn((200,.10),actual)
                self.assertNotIn((50,.25),actual)
                self.assertEqual(actual, camera_specs(variants(
                    base,dict(reversed(list(OPTIONS.items()))),3,seed,validator=validate_scene
                )))
        self.assertEqual(base,original)

    def test_same_seed_remains_unchanged_for_full_legacy_valid_pick(self):
        base = draft()
        observed = variants(base,OPTIONS,3,2)
        self.assertTrue(all(validate_scene(s)["ok"] for s in observed))
        self.assertEqual(variants(base,OPTIONS,3,2,validator=validate_scene),observed)
        self.assertTrue(any(i["severity"]=="warning" for i in validate_scene(base)["issues"]))

    def test_non_strict_incomplete_scene_is_allowed_but_invalid_base_stops_before_search(self):
        seen = []
        def validate(s):
            seen.append(camera_specs([s])[0])
            return validate_scene(s)
        with self.assertRaises(WorkflowError) as failure:
            variants(draft(200,.10),OPTIONS,2,1,validator=validate)
        self.assertEqual(failure.exception.code,"invalid_variants_base")
        self.assertEqual(seen,[(200,.10)])
        self.assertTrue(any(i["code"]=="OPTICS_FOCUS_INSIDE_FOCAL_LENGTH"
                            for i in failure.exception.details["issues"]))

    def test_exhausted_small_grid_reports_all_invalid_without_partial_success(self):
        bad_options = {"camera.lens_mm":[300,400],"camera.focus_distance_m":[.10,.25]}
        with self.assertRaises(WorkflowError) as failure:
            variants(draft(),bad_options,2,1,validator=validate_scene)
        err = failure.exception
        self.assertEqual(err.code,"insufficient_valid_variants")
        self.assertEqual((err.details["requested"],err.details["available"],
                          err.details["examined"],err.details["valid"],err.details["rejected"]),
                         (2,4,4,0,4))
        self.assertTrue(err.details["exhausted"])
        cause = err.details["common_issues"][0]
        self.assertEqual((cause["path"],cause["code"],cause["count"]),
                         ("camera.focus_distance_m","OPTICS_FOCUS_INSIDE_FOCAL_LENGTH",4))

    def test_large_space_stops_at_global_budget_and_never_checks_rank_twice(self):
        seen = []
        def validate(s):
            value = s["fields"]["camera.lens_mm"]["value"]
            if value == 50:
                return {"ok":True,"issues":[]}
            seen.append(value)
            return {"ok":False,"issues":[{"severity":"error","code":"RULE","path":"camera.lens_mm",
                                         "message":"需要缩小候选范围。"}]}
        with self.assertRaises(WorkflowError) as failure:
            variants(draft(),{"camera.lens_mm":list(range(100,5100))},600,42,validator=validate)
        err = failure.exception
        self.assertEqual(err.code,"variant_search_limit")
        self.assertEqual(err.details["examined"],4096)
        self.assertEqual(len(seen),len(set(seen)))
        self.assertEqual(len(seen),4096)
        self.assertFalse(err.details["exhausted"])

    def test_propagates_unexpected_validator_errors(self):
        def check(s):
            if s is not None and camera_specs([s])==[(50,.25)]:
                return {"ok":True,"issues":[]}
            raise RuntimeError("internal validator error")
        with self.assertRaisesRegex(RuntimeError,"internal validator error"):
            variants(draft(),OPTIONS,3,1,validator=check)

    def test_cli_reproduced_seeds_have_three_valid_scenes_per_seed(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "options.json"
            path.write_text(json.dumps(OPTIONS),encoding="utf-8")
            for seed in (1,3,4,5,6):
                with self.subTest(seed=seed):
                    command = [sys.executable,"-m","ds","variants","-","--options",str(path),
                               "--count","3","--seed",str(seed)]
                    result = subprocess.run(command,input=json.dumps(draft()),cwd=root,
                                            text=True,capture_output=True,check=False)
                    self.assertEqual(result.returncode,0,result.stdout)
                    candidate = json.loads(result.stdout)
                    self.assertEqual(len(candidate),3)
                    self.assertTrue(all(validate_scene(s)["ok"] for s in candidate))


if __name__ == "__main__":
    unittest.main()
