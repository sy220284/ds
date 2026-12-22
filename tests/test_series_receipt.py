from copy import deepcopy
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import zlib

from ds.series_receipt import SeriesReceiptError, review_series, series_review_plan


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "00-portrait-single.json"


def make_series():
    scene = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    scene["production"] = {"delivery": {
        "count": 2, "independent": True, "width_px": 4, "height_px": 5,
        "format": "png", "alpha": False, "text": {"mode": "none"},
    }}
    return {
        "scenes": [scene, deepcopy(scene)],
        "shots": [{"id": key, "purpose": scene["goal"], "prompt": "合成测试提示"}
                  for key in ("first", "second")],
        "audit": {},
    }


def png(rgb=(10, 20, 30), size=(4, 5)):
    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload)))

    width, height = size
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\0" + bytes(rgb) * width) * height))
            + chunk(b"IEND", b""))


def observations(shot, data):
    return {"plan_id": shot["plan_id"], "artifact_sha256": sha256(data).hexdigest(),
            "items": [{"id": "delivery.text", "state": "pass"}]}


class SeriesReceiptPlanTests(unittest.TestCase):
    def setUp(self):
        self.series = make_series()
        self.plan = series_review_plan(self.series)

    def test_equal_scene_checklists_still_get_distinct_shot_ids(self):
        first, second = self.plan["shots"]
        self.assertEqual(first["frame_review"]["requirements"], second["frame_review"]["requirements"])
        self.assertNotEqual(first["plan_id"], second["plan_id"])
        self.assertFalse(self.plan["media_read"])

    def test_plan_digest_binds_prompt_but_ignores_old_spec_audit(self):
        self.series["audit"] = {"ok": False}
        self.assertEqual(self.plan["series_plan_id"], series_review_plan(self.series)["series_plan_id"])
        self.series["shots"][1]["prompt"] = "替换过的提示词"
        self.assertNotEqual(self.plan["series_plan_id"], series_review_plan(self.series)["series_plan_id"])

    def test_plan_rejects_duplicate_ids_and_scene_count_mismatch(self):
        self.series["shots"][1]["id"] = "first"
        with self.assertRaises(SeriesReceiptError) as error:
            series_review_plan(self.series)
        self.assertEqual(error.exception.code, "SERIES_REVIEW_DUPLICATE_SHOT")
        self.series["shots"].pop()
        with self.assertRaises(SeriesReceiptError) as error:
            series_review_plan(self.series)
        self.assertEqual(error.exception.code, "SERIES_REVIEW_INVALID_PLAN")

    def test_receipt_only_keeps_passed_observations_without_claiming_artifact_ready(self):
        receipt = {"series_plan_id": self.plan["series_plan_id"], "shots": [
            {"shot_id": shot["shot_id"], "path": "not-present.png", "observations": observations(shot, png())}
            for shot in reversed(self.plan["shots"])
        ]}
        result = review_series(self.series, receipt)
        self.assertFalse(result["ready"])
        self.assertFalse(result["media_read"])
        self.assertEqual(result["scope"], "receipt_only")
        self.assertEqual([row["shot_id"] for row in result["shots"]], ["first", "second"])
        self.assertEqual(result["shots"][0]["review"]["status"], "passed")
        self.assertEqual(result["shots"][0]["artifact"]["status"], "not_inspected")

    def test_rejects_reusing_an_identical_scene_observation_on_different_shot(self):
        receipt = {"series_plan_id": self.plan["series_plan_id"], "shots": [
            {"shot_id": "second", "observations": observations(self.plan["shots"][0], png())}
        ]}
        with self.assertRaises(SeriesReceiptError) as error:
            review_series(self.series, receipt)
        self.assertEqual(error.exception.code, "SERIES_REVIEW_STALE_SHOT_PLAN")

    def test_rejects_old_series_and_unknown_or_duplicate_receipt_shots(self):
        known = {"shot_id": "first"}
        cases = [
            ("0" * 64, [known], "SERIES_REVIEW_STALE_PLAN"),
            (self.plan["series_plan_id"], [{"shot_id": "other"}], "SERIES_REVIEW_UNKNOWN_SHOT"),
            (self.plan["series_plan_id"], [known, known], "SERIES_REVIEW_DUPLICATE_SHOT"),
        ]
        for identity, shots, code in cases:
            with self.subTest(code=code), self.assertRaises(SeriesReceiptError) as error:
                review_series(self.series, {"series_plan_id": identity, "shots": shots})
            self.assertEqual(error.exception.code, code)


@unittest.skipUnless(find_spec("PIL"), "local metadata checks require the optional Pillow dependency")
class LocalArtifactReviewTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.series = make_series()
        self.plan = series_review_plan(self.series)
        self.first_bytes = png((10, 20, 30))
        self.second_bytes = png((40, 50, 60))
        (self.root / "first.png").write_bytes(self.first_bytes)
        (self.root / "second.png").write_bytes(self.second_bytes)
        self.receipt = {"series_plan_id": self.plan["series_plan_id"], "shots": [
            {"shot_id": shot_id, "path": shot_id + ".png", "observations": observations(shot, data)}
            for shot, shot_id, data in zip(self.plan["shots"], ("first", "second"),
                                           (self.first_bytes, self.second_bytes), strict=True)
        ]}

    def review(self):
        return review_series(self.series, self.receipt, artifact_root=self.root)

    def issue_codes(self, result):
        return {issue["code"] for shot in result["shots"] for issue in shot["issues"]}

    def test_no_manual_observation_gets_a_real_digest_but_not_readiness(self):
        self.receipt["shots"][0].pop("observations")
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertTrue(result["media_read"])
        artifact = result["shots"][0]["artifact"]
        self.assertEqual(artifact["sha256"], sha256(self.first_bytes).hexdigest())
        self.assertEqual((artifact["width_px"], artifact["height_px"], artifact["format"]), (4, 5, "png"))
        self.assertIsNone(result["shots"][0]["review"])

    def test_all_bound_manual_checks_and_technical_metadata_are_required(self):
        result = self.review()
        self.assertTrue(result["ready"])
        self.assertTrue(result["ok"])
        self.assertFalse(result["pixel_analysis"])
        self.assertEqual(result["shots"][0]["observation_binding"], "local_digest_match")

    def test_swapping_file_after_check_invalidates_receipt_even_if_size_unchanged(self):
        (self.root / "first.png").write_bytes(png((70, 80, 90)))
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertIn("SERIES_REVIEW_STALE_ARTIFACT", self.issue_codes(result))

    def test_two_names_with_identical_bytes_are_not_two_independent_artifacts(self):
        (self.root / "second.png").write_bytes(self.first_bytes)
        self.receipt["shots"][1]["observations"] = observations(self.plan["shots"][1], self.first_bytes)
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertIn("SERIES_REVIEW_DUPLICATE_ARTIFACT", self.issue_codes(result))

    def test_actual_resolution_overrides_claimed_expectation(self):
        larger = png(size=(8, 10))
        (self.root / "first.png").write_bytes(larger)
        self.receipt["shots"][0]["observations"] = observations(self.plan["shots"][0], larger)
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertIn("SERIES_REVIEW_SIZE_MISMATCH", self.issue_codes(result))

    def test_rejects_fake_image_with_plausible_extension(self):
        (self.root / "first.png").write_text("not a PNG", encoding="utf-8")
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertIn("SERIES_REVIEW_INVALID_IMAGE", self.issue_codes(result))

    def test_checks_real_container_not_the_extension(self):
        from PIL import Image
        file = self.root / "first.png"
        Image.new("RGB", (4, 5)).save(file, format="JPEG")
        self.receipt["shots"][0]["observations"] = observations(self.plan["shots"][0], file.read_bytes())
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertEqual(result["shots"][0]["artifact"]["format"], "jpeg")
        self.assertIn("SERIES_REVIEW_FORMAT_MISMATCH", self.issue_codes(result))

    def test_animated_png_does_not_pass_single_still_delivery(self):
        from PIL import Image
        file = self.root / "first.png"
        first = Image.new("RGB", (4, 5), color=(255, 0, 0))
        first.save(file, save_all=True, append_images=[Image.new("RGB", (4, 5))])
        self.receipt["shots"][0]["observations"] = observations(self.plan["shots"][0], file.read_bytes())
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertEqual(result["shots"][0]["artifact"]["frame_count"], 2)
        self.assertIn("SERIES_REVIEW_NOT_STILL", self.issue_codes(result))

    def test_alpha_metadata_mismatch_is_detected_without_claiming_pixel_transparency(self):
        from PIL import Image
        file = self.root / "first.png"
        Image.new("RGBA", (4, 5), color=(25, 50, 75, 255)).save(file)
        self.receipt["shots"][0]["observations"] = observations(self.plan["shots"][0], file.read_bytes())
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertTrue(result["shots"][0]["artifact"]["alpha"])
        self.assertIn("SERIES_REVIEW_ALPHA_MISMATCH", self.issue_codes(result))

    def test_image_match_without_configured_manual_checklist_is_not_ready(self):
        for scene in self.series["scenes"]:
            scene["production"]["delivery"].pop("text")
        plan = series_review_plan(self.series)
        self.receipt["series_plan_id"] = plan["series_plan_id"]
        for entry, shot in zip(self.receipt["shots"], plan["shots"], strict=True):
            entry["observations"]["plan_id"] = shot["plan_id"]
            entry["observations"]["items"] = []
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertEqual(result["shots"][0]["review"]["status"], "not_configured")
        self.assertEqual(result["shots"][0]["observation_binding"], "local_digest_match")

    def test_rejects_path_outside_root_even_via_symlink(self):
        self.receipt["shots"][0]["path"] = "../first.png"
        with self.assertRaises(SeriesReceiptError) as error:
            self.review()
        self.assertEqual(error.exception.code, "SERIES_REVIEW_INVALID_PATH")
        with TemporaryDirectory() as outside:
            target = Path(outside) / "outside.png"
            target.write_bytes(self.first_bytes)
            link = self.root / "link.png"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("network/sandbox does not support creating symlinks")
            self.receipt["shots"][0]["path"] = "link.png"
            result = self.review()
        self.assertFalse(result["ready"])
        self.assertIn("SERIES_REVIEW_FILE_UNAVAILABLE", self.issue_codes(result))

    def test_required_manual_fail_is_not_swallowed_by_correct_metadata(self):
        self.receipt["shots"][0]["observations"]["items"][0]["state"] = "fail"
        result = self.review()
        self.assertFalse(result["ready"])
        self.assertEqual(result["shots"][0]["review"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
