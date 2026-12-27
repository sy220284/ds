"""Single-frame metadata+manual receipt binding (synthetic image files only)."""
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.frame_review import frame_review_plan, review_frame
from test_cli import run_cli
from test_frame_admission_policy import scene
from test_series_receipt import png


def synthetic(plan, *, digest=None):
    receipt = {"plan_id": plan["plan_id"], "items": [
        {"id": row["id"], "state": "pass", "note": "合成测试记录，仅验证软件合同。"}
        for row in plan["requirements"]
    ]}
    if digest is not None:
        receipt["artifact_sha256"] = digest
    return receipt


class LegacyArtifactScopeTests(unittest.TestCase):
    def test_manual_only_never_claims_artifact_delivery(self):
        s = scene()
        p = frame_review_plan(s)
        r = review_frame(s, synthetic(p))
        self.assertTrue(r["production_ready"])
        self.assertFalse(r["artifact_delivery_ready"])
        self.assertFalse(r["media_read"])
        self.assertFalse(r["backend_called"])


@unittest.skipUnless(find_spec("PIL"), "optional Pillow inspection required")
class SingleArtifactReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.scene = scene()
        self.handoff = self.root / "handoff.json"
        self.image = self.root / "after.png"
        self.image.write_bytes(png(size=(1080, 1920)))
        self.observed = self.root / "observed.json"
        self.make_handoff()

    def make_handoff(self):
        run = run_cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact",
                      "--handoff", "--json", data=json.dumps(self.scene))
        self.assertEqual(run.returncode, 0, run.stdout)
        self.handoff.write_text(run.stdout, encoding="utf-8")

    def cli(self, *flags, handoff=True):
        run = run_cli("frame-review", "-", *(["--handoff", str(self.handoff)] if handoff else []),
                      *flags, "--json", data=json.dumps(self.scene, ensure_ascii=False))
        return run.returncode, json.loads(run.stdout)

    def plan(self, *flags, image=True):
        code, plan = self.cli(*(("--artifact-image", str(self.image)) if image else ()), *flags)
        self.assertEqual(code, 0, plan)
        return plan

    def review(self, plan, *flags, digest=None):
        self.observed.write_text(json.dumps(synthetic(plan, digest=digest or plan["artifact"]["sha256"])),
                                 encoding="utf-8")
        return self.cli("--artifact-image", str(self.image), "--observed", str(self.observed),
                        "--strict-production", *flags)

    def test_exact_metadata_and_digest_bind_manual_and_handoff_without_pixel_claim(self):
        p = self.plan()
        self.assertEqual(p["artifact"]["sha256"], sha256(self.image.read_bytes()).hexdigest())
        self.assertEqual((p["artifact"]["width_px"], p["artifact"]["height_px"]), (1080, 1920))
        self.assertTrue(p["media_read"])
        self.assertFalse(p["pixel_analysis"])
        self.assertNotEqual(p["plan_id"], frame_review_plan(self.scene, handoff=json.loads(self.handoff.read_text()))["plan_id"])
        code, r = self.review(p)
        self.assertEqual(code, 0, r)
        self.assertTrue(r["production_ready"])
        self.assertTrue(r["artifact_delivery_ready"])
        self.assertEqual(r["observation_binding"], "local_digest_match")
        self.assertFalse(r["pixel_analysis"])
        self.assertEqual(r["assessment"]["actual_image_quality"], "not_inspected")
        self.assertFalse(r["backend_called"])

    def test_default_exact_canvas_rejects_correct_ratio_with_wrong_pixel_dimensions(self):
        self.assertEqual((self.scene["production"]["delivery"]["width_px"],
                          self.scene["production"]["delivery"]["height_px"]), (1080, 1920))
        self.image.write_bytes(png(size=(9, 16)))
        for policy in ("exact", "nearest-pixel"):
            with self.subTest(policy=policy):
                flags = ("--artifact-aspect", policy)
                plan = self.plan(*flags)
                code, report = self.review(plan, *flags)
                self.assertEqual(code, 2, report)
                self.assertFalse(report["artifact_delivery_ready"])
                self.assertFalse(report["production_ready"])
                self.assertIn("FRAME_REVIEW_ARTIFACT_SIZE_MISMATCH",
                              {issue["code"] for issue in report["artifact_issues"]})

    def test_handoff_is_required_and_missing_hash_cannot_be_manual_pass(self):
        code, r = self.cli("--artifact-image", str(self.image), handoff=False)
        self.assertEqual(code, 2, r)
        self.assertEqual(r["error"]["code"], "FRAME_REVIEW_ARTIFACT_HANDOFF_REQUIRED")
        p = self.plan()
        self.observed.write_text(json.dumps(synthetic(p)), encoding="utf-8")
        code, r = self.cli("--artifact-image", str(self.image), "--observed", str(self.observed), "--strict-production")
        self.assertEqual(code, 2, r)
        self.assertFalse(r.get("artifact_delivery_ready", False))

    def test_changed_file_bytes_do_not_validate_old_observation(self):
        p = self.plan()
        digest = p["artifact"]["sha256"]
        self.image.write_bytes(png((40, 50, 60), size=(1080, 1920)))
        p2 = self.plan()
        self.assertEqual(p["plan_id"], p2["plan_id"])
        self.assertNotEqual(digest, p2["artifact"]["sha256"])
        code, r = self.review(p, digest=digest)
        self.assertEqual(code, 2, r)
        self.assertTrue(r["ready"])
        self.assertFalse(r["production_ready"])
        self.assertEqual(r["observation_binding"], "stale_artifact")

    def test_opt_in_pixel_rounding_is_bound_and_never_relaxes_exact_author_dims(self):
        # Ratio-only is an explicitly authored delivery, not the generated
        # default exact portrait canvas. The second part tests an exact author size.
        self.scene["production"]["delivery"] = {"count": 1, "independent": True}
        self.make_handoff()
        self.image.write_bytes(png(size=(10, 18)))  # ratio 9:16 rounds short edge to 10
        pre = self.plan("--artifact-aspect", "nearest-pixel", image=False)
        exact = self.plan()
        code, r = self.review(exact)
        self.assertEqual(code, 2, r)
        self.assertIn("FRAME_REVIEW_ARTIFACT_ASPECT_MISMATCH", {i["code"] for i in r["artifact_issues"]})
        rounded = self.plan("--artifact-aspect", "nearest-pixel")
        self.assertEqual(pre["plan_id"], rounded["plan_id"])
        self.assertNotEqual(exact["plan_id"], rounded["plan_id"])
        code, r = self.review(rounded, "--artifact-aspect", "nearest-pixel")
        self.assertEqual(code, 0, r)
        self.assertTrue(r["artifact_delivery_ready"])
        self.image.write_bytes(png(size=(11, 18)))
        p = self.plan("--artifact-aspect", "nearest-pixel")
        self.assertEqual(self.review(p, "--artifact-aspect", "nearest-pixel")[0], 2)
        self.scene["production"] = {"delivery": {"count": 1, "independent": True,
                                                   "width_px": 9, "height_px": 16}}
        self.make_handoff()
        self.image.write_bytes(png(size=(10, 18)))
        p = self.plan("--artifact-aspect", "nearest-pixel")
        code, r = self.review(p, "--artifact-aspect", "nearest-pixel")
        self.assertEqual(code, 2, r)
        self.assertIn("FRAME_REVIEW_ARTIFACT_SIZE_MISMATCH", {i["code"] for i in r["artifact_issues"]})

    def test_exif_display_dimensions_and_multi_frame_are_real_metadata(self):
        from PIL import Image
        self.image = self.root / "rotate.jpg"
        im = Image.new("RGB", (1920, 1080))
        exif = Image.Exif()
        exif[274] = 6
        im.save(self.image, exif=exif)
        p = self.plan()
        self.assertEqual((p["artifact"]["raw_width_px"], p["artifact"]["raw_height_px"]), (1920, 1080))
        self.assertEqual((p["artifact"]["width_px"], p["artifact"]["height_px"]), (1080, 1920))
        self.assertEqual(self.review(p)[0], 0)
        self.image = self.root / "multi.png"
        a = Image.new("RGB", (1080, 1920), color=(255, 0, 0))
        a.save(self.image, save_all=True, append_images=[Image.new("RGB", (1080, 1920))])
        p = self.plan()
        code, r = self.review(p)
        self.assertEqual(code, 2, r)
        self.assertIn("FRAME_REVIEW_ARTIFACT_NOT_STILL", {i["code"] for i in r["artifact_issues"]})

    def test_previous_iterations_require_and_check_their_own_file(self):
        before = self.root / "before.png"
        before.write_bytes(png((40, 50, 60), size=(1080, 1920)))
        p = self.plan()
        earlier = self.root / "earlier.json"
        earlier.write_text(json.dumps(synthetic(p, digest=sha256(before.read_bytes()).hexdigest())), encoding="utf-8")
        self.observed.write_text(json.dumps(synthetic(p, digest=p["artifact"]["sha256"])), encoding="utf-8")
        code, r = self.cli("--artifact-image", str(self.image), "--observed", str(self.observed),
                           "--previous", str(earlier), "--strict-production")
        self.assertEqual(code, 2, r)
        code, r = self.cli("--artifact-image", str(self.image), "--observed", str(self.observed),
                           "--previous", str(earlier), "--previous-artifact-image", str(before), "--strict-production")
        self.assertEqual(code, 0, r)
        self.assertTrue(r["artifact_delivery_ready"])
        self.assertEqual(r["qualitative_comparison"]["changed"], [])
        before.write_bytes(png((70, 80, 90), size=(1080, 1920)))
        code, r = self.cli("--artifact-image", str(self.image), "--observed", str(self.observed),
                           "--previous", str(earlier), "--previous-artifact-image", str(before), "--strict-production")
        self.assertEqual(code, 2, r)
        self.assertNotIn("qualitative_comparison", r)

    def test_explicit_missing_or_invalid_file_is_controlled_error(self):
        self.image.write_bytes(b"not an image")
        code, r = self.cli("--artifact-image", str(self.image))
        self.assertEqual(code, 2, r)
        self.assertEqual(r["error"]["code"], "FRAME_REVIEW_ARTIFACT_INVALID_IMAGE")
        self.image.unlink()
        code, r = self.cli("--artifact-image", str(self.image))
        self.assertEqual(code, 2, r)
        self.assertEqual(r["error"]["code"], "FRAME_REVIEW_ARTIFACT_FILE_UNAVAILABLE")
