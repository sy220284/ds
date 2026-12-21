"""Synthetic output contracts; no image files or metadata readers."""

import copy
import unittest

from ds.delivery_contract import (
    DeliveryError, audit_delivery, describe_delivery, expected_manifest, validate_delivery_manifest,
)


def scene(**changes):
    delivery = {"count": 3, "independent": True, "width_px": 1920, "height_px": 1080,
                "format": "png", "alpha": True, "text": {"mode": "none"}, "quality": "maximum"}
    return {"fields":{"aspect_ratio":{"status":"specified","value":"16:9"}},
            "production":{"delivery":{**delivery,**changes}}}


def supplied(i, **more):
    return {"id": f"result{i}", "width_px": 1920, "height_px": 1080, "format": "png",
            "alpha": True, "frame_count": 1, "independent": True, **more}


class ContractTests(unittest.TestCase):
    def test_opt_in_and_no_fabricated_assets(self):
        base = {"fields":{}}
        self.assertEqual(validate_delivery_manifest(base),[])
        self.assertEqual(describe_delivery(base),[])
        empty = expected_manifest(base)
        self.assertEqual((empty["status"],empty["delivery"],empty["slots"]),("unspecified",None,[]))
        manifest = expected_manifest(scene())
        self.assertEqual(manifest["status"],"planned")
        self.assertEqual(manifest["slots"],["image-01","image-02","image-03"])
        self.assertEqual(manifest["delivery"]["quality"],"maximum")
        self.assertNotIn("assets",manifest)

    def test_one_prompt_does_not_repeat_series_count_codec_or_quality(self):
        guidance = "；".join(describe_delivery(scene()))
        self.assertIn("本条提示词对应一张独立画面",guidance)
        self.assertIn("不拼图",guidance)
        self.assertIn("1920",guidance)
        self.assertIn("1080",guidance)
        self.assertIn("透明背景",guidance)
        self.assertIn("不出现文字",guidance)
        self.assertNotIn("3 张",guidance)
        self.assertNotIn("png",guidance.lower())
        self.assertNotIn("maximum",guidance)

    def test_shape_aspect_alpha_and_exact_text_errors_do_not_get_hidden(self):
        demo = scene(count=True, width_px=1919, format="jpeg", alpha=True, text={"mode":"exact"})
        issues = validate_delivery_manifest(demo)
        self.assertEqual({i["code"] for i in issues}, {"DELIVERY_COUNT","DELIVERY_ASPECT_RATIO",
                                                       "DELIVERY_ALPHA_FORMAT","DELIVERY_TEXT"})
        self.assertTrue(all(i["severity"]=="error" and i["path"].startswith("production.delivery")
                            for i in issues))
        with self.assertRaises(DeliveryError):
            expected_manifest(demo)

    def test_pair_exact_ratio_and_multiline_text_without_changing_spec(self):
        demo = scene(text={"mode":"exact","content":"开门\n请进"},format="webp")
        demo["fields"]["aspect_ratio"]["value"] = "32:18"
        before = copy.deepcopy(demo)
        self.assertEqual(validate_delivery_manifest(demo),[])
        self.assertIn("开门\n请进"," ".join(describe_delivery(demo)))
        self.assertEqual(demo,before)
        demo["production"]["delivery"].pop("height_px")
        self.assertIn("DELIVERY_SIZE",{i["code"] for i in validate_delivery_manifest(demo)})

    def test_unknown_size_and_codec_not_inferred(self):
        simple = {"production":{"delivery":{"count":1,"independent":False}}}
        self.assertEqual(validate_delivery_manifest(simple),[])
        self.assertEqual(describe_delivery(simple),[])
        self.assertNotIn("width_px",expected_manifest(simple)["delivery"])
        self.assertNotIn("format",expected_manifest(simple)["delivery"])


class AuditTests(unittest.TestCase):
    def test_good_metadata_marks_only_metadata_verified(self):
        demo = scene()
        result = audit_delivery(demo,{"assets":[supplied(i) for i in range(3)],"provenance":"外部工具导出的字段"})
        self.assertTrue(result["ok"])
        self.assertEqual(result["scope"],"provided_metadata_only")
        self.assertEqual(result["observed_count"],3)
        self.assertIn("image_text",result["unverified"])
        self.assertIn("visual_quality",result["unverified"])
        self.assertIn("pixel_independence",result["unverified"])

    def test_independence_size_format_alpha_and_duplicate_ids_are_checked(self):
        bad = [supplied(1,width_px=1280,format="webp",alpha=False),
               supplied(1,frame_count=2,independent=False)]
        result = audit_delivery(scene(),{"assets":bad})
        self.assertFalse(result["ok"])
        self.assertEqual({i["code"] for i in result["issues"]},{
            "DELIVERY_COUNT_MISMATCH","DELIVERY_DUPLICATE_ASSET","DELIVERY_SIZE_MISMATCH",
            "DELIVERY_FORMAT_MISMATCH","DELIVERY_ALPHA_MISMATCH","DELIVERY_INDEPENDENCE_MISMATCH",
        })

    def test_missing_required_metadata_is_not_claimed_as_verified(self):
        out = audit_delivery(scene(count=1),{"assets":[{"id":"external1","frame_count":1}]})
        self.assertFalse(out["ok"])
        self.assertIn("DELIVERY_MISSING_METADATA",{i["code"] for i in out["issues"]})
        self.assertTrue(any(i["path"].endswith(".independent") for i in out["issues"]))

    def test_jpg_input_metadata_canonicalizes_to_jpeg_without_rewriting_it(self):
        item = supplied(1,format="JPG",alpha=False)
        self.assertTrue(audit_delivery(scene(count=1,format="jpeg",alpha=False),{"assets":[item]})["ok"])
        self.assertEqual(item["format"],"JPG")

    def test_no_plan_is_non_verifiable_not_a_success(self):
        out = audit_delivery({},{"assets":[]})
        self.assertFalse(out["ok"])
        self.assertEqual(out["issues"][0]["code"],"DELIVERY_PLAN_REQUIRED")


if __name__ == "__main__":
    unittest.main()
