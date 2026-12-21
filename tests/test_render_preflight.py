"""Offline preflight decisions compare evidence without modifying the target."""

import copy
import unittest

from ds.render_preflight import preflight_render


def wanted():
    return {
        "fields":{"aspect_ratio":{"status":"specified","value":"3:2"}},
        "production":{"delivery":{"count":1,"independent":True,"resolution_preset":"2K"}},
    }


def size(w,h):
    return {"width_px":w,"height_px":h}


def profile(evidence,*sizes):
    return {"name":"本地样例后端","evidence":evidence,"sizes":list(sizes)}


class RenderPreflightTests(unittest.TestCase):
    def test_single_smaller_observation_means_unverified_not_unavailable(self):
        scene=wanted()
        backend=profile("observed",size(1536,1024))
        input_snapshot=copy.deepcopy((scene,backend))
        result=preflight_render(scene,backend)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"],"unverified")
        self.assertEqual(result["expected_size"],size(2049,1366))
        self.assertEqual(result["nearest_same_ratio"],size(1536,1024))
        self.assertFalse(result["automatic_resize"])
        self.assertIn("不能",result["message"])
        self.assertEqual((scene,backend),input_snapshot)

    def test_complete_declaration_can_exclude_an_exact_pair(self):
        result=preflight_render(wanted(),profile("declared",size(1536,1024)))
        self.assertEqual(result["status"],"declared_unavailable")
        self.assertFalse(result["ok"])
        self.assertEqual(result["expected_size"],size(2049,1366))
        self.assertEqual(result["nearest_same_ratio"],size(1536,1024))
        self.assertEqual(result["issues"][0]["code"],"BACKEND_SIZE_NOT_DECLARED")

    def test_exact_observation_and_exact_declaration_are_distinct(self):
        for evidence,status in (("observed","observed_exact"),("declared","declared_exact")):
            with self.subTest(evidence=evidence):
                result=preflight_render(wanted(),profile(evidence,size(2049,1366)))
                self.assertTrue(result["ok"])
                self.assertEqual(result["status"],status)
                self.assertEqual(result["scope"],"offline_metadata")
                self.assertEqual(result["backend"]["evidence"],evidence)
                self.assertFalse(result["automatic_resize"])
                self.assertIn("不保证",result["message"])

    def test_nearest_requires_exact_ratio_and_prefers_no_downgrade_at_equal_distance(self):
        mixed=profile("declared",size(2049,1365),size(1366,2049),size(2046,1364),size(2052,1368))
        result=preflight_render(wanted(),mixed)
        self.assertEqual(result["nearest_same_ratio"],size(2052,1368))
        result=preflight_render(wanted(),profile("declared",size(2049,1365),size(1366,2049)))
        self.assertIsNone(result["nearest_same_ratio"])

    def test_missing_plan_size_does_not_infer_from_backend(self):
        scene=wanted()
        scene["production"]["delivery"].pop("resolution_preset")
        out=preflight_render(scene,profile("declared",size(1536,1024)))
        self.assertFalse(out["ok"])
        self.assertEqual(out["status"],"missing_expected_size")
        self.assertIsNone(out["expected_size"])

    def test_invalid_backend_profile_and_scene_report_issue_paths(self):
        malformed={"name":"","evidence":"guessed","sizes":[size(True,1024),{"width_px":1536}]}
        bad=preflight_render(wanted(),malformed)
        self.assertEqual(bad["status"],"invalid_backend")
        self.assertEqual({row["path"] for row in bad["issues"]},
                         {"backend.name","backend.evidence","backend.sizes[0]","backend.sizes[1]"})
        scene=wanted()
        scene["production"]["delivery"]["resolution_preset"]="unknown"
        bad=preflight_render(scene,profile("declared",size(1536,1024)))
        self.assertEqual(bad["status"],"invalid_delivery")
        self.assertEqual(bad["issues"][0]["code"],"DELIVERY_RESOLUTION_PRESET")

    def test_empty_observation_set_and_irrelevant_ratios_prove_no_size_support(self):
        result=preflight_render(wanted(),profile("observed"))
        self.assertEqual(result["status"],"unverified")
        self.assertIsNone(result["nearest_same_ratio"])
        self.assertFalse(result["automatic_resize"])


if __name__ == "__main__":
    unittest.main()
