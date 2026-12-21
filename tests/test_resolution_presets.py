import copy
import unittest

from ds.delivery_contract import (
    DeliveryError, audit_delivery, describe_delivery, expected_manifest, resolution_presets,
    validate_delivery_manifest,
)


def plan(ratio="9:16", preset="4K", **more):
    return {
        "fields":{"aspect_ratio":{"status":"specified","value":ratio}},
        "production":{"delivery":{"count":1,"independent":True,"resolution_preset":preset,**more}},
    }


class ResolutionPresetTests(unittest.TestCase):
    def test_manifest_and_prompt_use_canonical_plan_without_mutating_scene(self):
        source=plan()
        before=copy.deepcopy(source)
        result=expected_manifest(source)
        self.assertEqual(result["scope"],"plan_only")
        self.assertEqual(result["delivery"]["resolution_preset"],"4k")
        self.assertEqual((result["delivery"]["width_px"],result["delivery"]["height_px"]),(2160,3840))
        self.assertIn("2160×3840"," ".join(describe_delivery(source)))
        self.assertEqual(source,before)

    def test_preview_reduces_exact_ratio_and_rounds_up(self):
        normal=resolution_presets("21:9")
        repeat=resolution_presets("42:18")
        self.assertEqual(normal,repeat)
        self.assertEqual([row["resolution_preset"] for row in normal],["2k","4k","8k"])
        self.assertEqual((normal[1]["width_px"],normal[1]["height_px"]),(3843,1647))
        self.assertEqual(normal[1]["target_long_edge_px"],3840)
        self.assertEqual([row["long_edge_px"] for row in resolution_presets("1:1")],[2048,3840,7680])

    def test_explicit_dimensions_are_either_matching_or_rejected(self):
        self.assertEqual(validate_delivery_manifest(plan(width_px=2160,height_px=3840)),[])
        for invalid,codes in [
            (plan(width_px=1080,height_px=1920),{"DELIVERY_PRESET_SIZE_MISMATCH"}),
            (plan(width_px=2160,height_px=3839),{"DELIVERY_PRESET_SIZE_MISMATCH"}),
            (plan(width_px=2160),{"DELIVERY_SIZE"}),
        ]:
            with self.subTest(invalid=invalid):
                self.assertEqual({item["code"] for item in validate_delivery_manifest(invalid)},codes)

    def test_exact_five_percent_allowed_and_excess_or_max_limits_rejected(self):
        at_limit=resolution_presets("224:1")[1]
        self.assertTrue(at_limit["available"])
        self.assertEqual(at_limit["long_edge_px"],4032)
        self.assertTrue(all(row["available"] is False for row in resolution_presets("999999:1")))
        not_ok=resolution_presets("4033:1")[1]
        self.assertFalse(not_ok["available"])
        self.assertIsNone(not_ok["width_px"])
        self.assertEqual(not_ok["error"]["code"],"DELIVERY_PRESET_LIMIT")
        self.assertIn("手动",not_ok["error"]["message"])
        self.assertEqual(validate_delivery_manifest(plan("4033:1"))[0]["code"],"DELIVERY_PRESET_LIMIT")

    def test_active_valid_aspect_required_and_invalid_preset_is_distinct(self):
        source=plan()
        source["fields"]["aspect_ratio"]={"status":"unknown","value":None}
        self.assertEqual(validate_delivery_manifest(source)[0]["code"],"DELIVERY_PRESET_ASPECT_REQUIRED")
        self.assertEqual(validate_delivery_manifest(plan(preset="free"))[0]["code"],"DELIVERY_RESOLUTION_PRESET")
        with self.assertRaises(DeliveryError):
            resolution_presets("16/9")

    def test_supplied_audit_checks_real_metadata_against_derived_dimensions(self):
        source=plan()
        observed={"assets":[{"id":"external","width_px":2160,"height_px":3840,
                             "frame_count":1,"independent":True}]}
        self.assertTrue(audit_delivery(source,observed)["ok"])
        observed["assets"][0]["width_px"]=1080
        failed=audit_delivery(source,observed)
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["issues"][0]["code"],"DELIVERY_SIZE_MISMATCH")
        self.assertEqual(failed["scope"],"provided_metadata_only")


if __name__ == "__main__":
    unittest.main()
