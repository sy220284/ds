"""Canonical new rendering and exact, versioned historical replay."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.compare import build_comparison, verify_comparison
from ds.frame_review import FrameReviewError, frame_review_plan
from ds.series_planning import plan_series
from ds.series_receipt import SeriesReceiptError, series_review_plan
from test_cli import run_cli
from test_compare_admission import run as compare_cli
from test_series_admission import beats
from test_series_receipt import make_series

FIXTURES = Path(__file__).parent / "fixtures" / "r9-replay"
HISTORIC = ("full", "compact", "legacy")
ALIASES = ("unified", *HISTORIC)
SERIES_IDS = {
    "full": "a7c8ae3b748f2944ce97ca90d9a7e68a591e65d1c8a397439c4ae5477c669601",
    "compact": "91317589203a4c3db588bef4db705da393068fbd28dfe1993250bb191cf36d44",
    "legacy": "eb3a7a91eff3090fc4e541be7b559d7851eaafa8209af6f047cc7f27b0b4db49",
}


def read(name):
    return json.loads((FIXTURES / (name + ".json")).read_text(encoding="utf-8"))


def compile_receipt(scene, style=None, *extra):
    flags = () if style is None else ("--prompt-style", style)
    result = run_cli("compile", "-", "--handoff", "--delivery", "--json",
                     *flags, *extra, data=json.dumps(scene))
    if result.returncode:
        raise AssertionError(result.stdout)
    return json.loads(result.stdout)


class UnifiedReplayTests(unittest.TestCase):
    def test_new_handoffs_have_one_style_and_one_prompt(self):
        scene = read("scene")
        baseline = compile_receipt(scene)
        self.assertEqual((baseline["handoff_version"], baseline["prompt_style"]), (3, "unified"))
        for style in ALIASES:
            self.assertEqual(compile_receipt(scene, style), baseline)
        replay = frame_review_plan(scene, handoff=baseline)
        self.assertTrue(replay["handoff_admission"]["prompt_replayed"])
        forged = deepcopy(baseline)
        forged["handoff_version"] = 1
        with self.assertRaises(FrameReviewError):
            frame_review_plan(scene, handoff=forged)
        forged = deepcopy(baseline)
        forged["prompt"] += " altered"
        with self.assertRaises(FrameReviewError):
            frame_review_plan(scene, handoff=forged)

    def test_new_handoff_does_not_admit_forged_semantic_trace(self):
        scene = read("scene")
        receipt = compile_receipt(scene)
        receipt["prompt_projection"]["semantic_trace"].append({"path": "fields.camera.angle", "value": 999})
        with self.assertRaises(FrameReviewError):
            frame_review_plan(scene, handoff=receipt)

    def test_stale_unified_versions_require_explicit_recompile(self):
        scene = read("scene")
        handoff = compile_receipt(scene)
        self.assertEqual(handoff["prompt_projection"]["version"], 10)
        handoff["handoff_version"] = 2
        handoff["prompt_projection"]["version"] = 4
        with self.assertRaises(FrameReviewError) as caught:
            frame_review_plan(scene, handoff=handoff)
        self.assertEqual(caught.exception.code, "FRAME_REVIEW_HANDOFF_STALE_VERSION")
        series = plan_series(scene, beats(scene), delivery=True)
        series["series_plan_version"] = 3
        with self.assertRaises(SeriesReceiptError) as caught:
            series_review_plan(series)
        self.assertIn("重新运行 series-plan", str(caught.exception))
        comparison = build_comparison(scene, "camera.angle", "轻微俯拍")
        comparison["schema_version"] = 3
        result = verify_comparison(comparison)
        self.assertFalse(result["ok"])
        self.assertIn("重新 create", result["issues"][0]["message"])

    def test_previous_projection_version_requires_recompile_even_with_current_receipt_shape(self):
        scene = read("scene")
        receipt = compile_receipt(scene)
        self.assertEqual(receipt["prompt_projection"]["version"], 10)
        receipt["prompt_projection"]["version"] = 9
        with self.assertRaises(FrameReviewError) as caught:
            frame_review_plan(scene, handoff=receipt)
        self.assertEqual(caught.exception.code, "FRAME_REVIEW_HANDOFF_STALE_VERSION")

    def test_raw_compile_cannot_be_labeled_unified_handoff(self):
        from ds.compiler import compile_scene
        from ds.render.handoff_receipt import handoff_receipt
        scene = read("scene")
        raw = compile_scene(scene, delivery=True)
        self.assertTrue(raw["ok"])
        with self.assertRaises(ValueError):
            handoff_receipt(raw, scene, prompt_style="legacy", delivery=True, require_coordination=False)

    def test_historical_handoffs_replay_exactly_and_reject_version_tampering(self):
        scene = read("scene")
        for style in HISTORIC:
            receipt = read(f"handoff-v1-{style}")
            plan = frame_review_plan(scene, handoff=receipt)
            self.assertTrue(plan["handoff_admission"]["prompt_replayed"])
            cli = run_cli("frame-review", str(FIXTURES / "scene.json"), "--handoff",
                          str(FIXTURES / f"handoff-v1-{style}.json"), "--json")
            self.assertEqual(cli.returncode, 0, cli.stdout)
            self.assertTrue(json.loads(cli.stdout)["handoff_admission"]["prompt_replayed"])
            tampered = deepcopy(receipt)
            tampered["handoff_version"] = 2
            with self.assertRaises(FrameReviewError):
                frame_review_plan(scene, handoff=tampered)

    def test_series_new_canonical_policy_and_historic_replay(self):
        base = make_series()["scenes"][0]
        baseline = plan_series(base, beats(base, n=2), delivery=True)
        self.assertEqual(baseline["series_plan_version"], 4)
        self.assertEqual(baseline["policy"]["prompt_style"], "unified")
        for style in ALIASES:
            self.assertEqual(plan_series(base, beats(base, n=2), delivery=True, prompt_style=style), baseline)
        self.assertEqual(series_review_plan(baseline)["admission_status"], "delivery_admitted")
        for shot, scene in zip(baseline["shots"], baseline["scenes"], strict=True):
            self.assertEqual(shot["prompt"], compile_receipt(scene)["prompt"])
        for style in HISTORIC:
            old = read(f"series-v2-{style}")
            plan = series_review_plan(old)
            self.assertEqual(plan["version"], 2)
            self.assertEqual(plan["series_plan_id"], SERIES_IDS[style])
            cli = run_cli("series-review", str(FIXTURES / f"series-v2-{style}.json"), "--json")
            self.assertEqual(cli.returncode, 0, cli.stdout)
            self.assertEqual(json.loads(cli.stdout)["series_plan_id"], SERIES_IDS[style])
            old["series_plan_version"] = 3
            with self.assertRaises(SeriesReceiptError):
                series_review_plan(old)
        tampered = deepcopy(baseline)
        tampered["policy"]["prompt_style"] = "compact"
        with self.assertRaises(SeriesReceiptError):
            series_review_plan(tampered)

    def test_comparison_new_canonical_policy_and_historic_replay(self):
        scene = read("scene")
        baseline = build_comparison(scene, "camera.angle", "轻微俯拍")
        self.assertEqual(baseline["schema_version"], 4)
        self.assertEqual(baseline["policy"]["prompt_style"], "unified")
        for style in ALIASES:
            self.assertEqual(build_comparison(scene, "camera.angle", "轻微俯拍", prompt_style=style), baseline)
        self.assertTrue(verify_comparison(baseline)["ok"])
        for variant in baseline["variants"].values():
            self.assertEqual(variant["prompt"], compile_receipt(variant["scene"])["prompt"])
        for style in HISTORIC:
            old = read(f"comparison-v2-{style}")
            self.assertTrue(verify_comparison(old)["ok"])
            rc, result = compare_cli("ds.compare", "verify", str(FIXTURES / f"comparison-v2-{style}.json"))
            self.assertEqual(rc, 0, result)
            self.assertTrue(result["ok"])
            old["schema_version"] = 3
            self.assertFalse(verify_comparison(old)["ok"])
        tampered = deepcopy(baseline)
        tampered["policy"]["prompt_style"] = "legacy"
        self.assertFalse(verify_comparison(tampered)["ok"])


if __name__ == "__main__":
    unittest.main()
