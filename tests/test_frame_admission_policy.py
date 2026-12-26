"""Production admission is stricter than configured/manual observation status."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ds.create import create_portraits
from ds.frame_review import FrameReviewError, frame_review_plan, review_frame
from ds.series_planning import plan_series
from ds.series_receipt import series_review_plan
from test_cli import run_cli
from test_series_receipt import png


def scene():
    return create_portraits("雨夜便利店门口，女生撑透明伞回头，霓虹反光，竖幅9:16")["options"][0]["scene"]


def conflicted():
    s = scene()
    s["fields"]["layout"]["value"]["anchors"].extend([
        {"id": "cup", "label": "咖啡杯", "role": "道具", "box": [.22, .4, .04, .04]},
        {"id": "box", "label": "包装盒", "role": "道具", "box": [.71, .5, .06, .06]},
    ])
    s["fields"]["layout"]["value"]["attention"] = ["figure", "cup", "box"]
    s["production"] = {"blocking": {
        "objects": {"cup": {"kind": "prop", "label": "咖啡杯"}, "box": {"kind": "prop", "label": "包装盒"}},
        "actors": {"a": {"hands": {"left": "object:cup", "right": "object:box"}}},
    }}
    return s


def synthetic(plan):
    return {"plan_id": plan["plan_id"], "items": [
        {"id": r["id"], "state": "pass", "note": "合成测试记录，仅用于验证准入门禁"}
        for r in plan["requirements"]
    ]}


class FrameProductionAdmissionTests(unittest.TestCase):
    def cli(self, scene, *flags):
        p = run_cli(*flags, "--json", data=json.dumps(scene, ensure_ascii=False))
        return p.returncode, json.loads(p.stdout)

    def handoff(self, source, *flags):
        return self.cli(source, "compile", "-", "--handoff", "--prompt-style", "compact", *flags)

    def test_coordination_blocker_cannot_be_satisfied_by_checkmarks(self):
        s = conflicted()
        code, blocked = self.handoff(s, "--delivery", "--require-coordination")
        self.assertEqual(code, 2, blocked)
        self.assertEqual(blocked["coordination_status"], "needs_review")
        plan = frame_review_plan(s)
        self.assertTrue(plan["coverage"]["coverage_complete"])
        self.assertFalse(plan["spec_ready"])
        self.assertIn("COORDINATION_REVIEW_REQUIRED", {i["code"] for i in plan["spec_issues"]})
        self.assertIn("HARMONY_PROP_DUTY_REVIEW", {i["code"] for i in plan["coordination_issues"]})
        after = review_frame(s, synthetic(plan))
        self.assertTrue(after["ready"])
        self.assertEqual(after["status"], "passed")
        self.assertFalse(after["production_ready"])
        self.assertFalse(after["media_read"])

    def test_opt_in_exit_checks_production_not_merely_observations(self):
        for source, expected in ((conflicted(), False), (scene(), True)):
            with self.subTest(ready=expected), TemporaryDirectory() as folder:
                obs = Path(folder) / "obs.json"
                plan = frame_review_plan(source)
                obs.write_text(json.dumps(synthetic(plan)), encoding="utf-8")
                code, old = self.cli(source, "frame-review", "-", "--observed", str(obs))
                self.assertEqual(code, 0, old)
                code, strict = self.cli(source, "frame-review", "-", "--observed", str(obs), "--strict-production")
                self.assertEqual(code, 0 if expected else 2, strict)
                self.assertEqual(strict["production_ready"], expected)
                self.assertTrue(strict["ready"])
                self.assertFalse(strict["media_read"])
                self.assertEqual(strict["assessment"]["actual_image_quality"], "not_inspected")

    def test_handoff_policy_cannot_weaken_production_coordination(self):
        s = conflicted()
        code, handoff = self.handoff(s, "--delivery")
        self.assertEqual(code, 0, handoff)
        self.assertFalse(handoff["policy"]["require_coordination"])
        plan = frame_review_plan(s, handoff=handoff)
        self.assertFalse(plan["spec_ready"])
        self.assertIn("COORDINATION_REVIEW_REQUIRED", {i["code"] for i in plan["spec_issues"]})
        self.assertFalse(review_frame(s, synthetic(plan), handoff=handoff)["production_ready"])

    def test_matching_handoff_policy_and_prompt_replays_without_media_call(self):
        s = scene()
        code, handoff = self.handoff(s, "--delivery", "--require-coordination")
        self.assertEqual(code, 0, handoff)
        with TemporaryDirectory() as folder:
            h = Path(folder) / "handoff.json"
            h.write_text(json.dumps(handoff), encoding="utf-8")
            code, plan = self.cli(s, "frame-review", "-", "--handoff", str(h))
            self.assertEqual(code, 0, plan)
            self.assertTrue(plan["spec_ready"])
            self.assertTrue(plan["handoff_admission"]["prompt_replayed"])
            self.assertNotEqual(plan["plan_id"], frame_review_plan(s)["plan_id"])
            o = Path(folder) / "obs.json"
            o.write_text(json.dumps(synthetic(plan)), encoding="utf-8")
            code, report = self.cli(s, "frame-review", "-", "--handoff", str(h), "--observed", str(o), "--strict-production")
            self.assertEqual(code, 0, report)
            self.assertTrue(report["production_ready"])
            self.assertFalse(report["media_read"])
            self.assertFalse(report["backend_called"])

    def test_preview_or_blocked_handoff_is_not_upgraded(self):
        s = scene()
        for flags in ((), ("--delivery", "--max-chars", "1")):
            with self.subTest(flags=flags):
                _, handoff = self.handoff(s, *flags)
                self.assertNotEqual(handoff["prompt_scope"], "delivery_admitted")
                plan = frame_review_plan(s, handoff=handoff)
                self.assertFalse(plan["spec_ready"])
                result = review_frame(s, synthetic(plan), handoff=handoff)
                self.assertTrue(result["ready"])
                self.assertFalse(result["production_ready"])

    def test_saved_backend_preflight_is_not_replayed_without_profile(self):
        from test_render_layout_preflight import backend
        s = scene()
        s["production"] = {"delivery": {"count": 1, "independent": True,
                                          "width_px": 900, "height_px": 1600}}
        with TemporaryDirectory() as folder:
            profile = Path(folder) / "backend.json"
            profile.write_text(json.dumps(backend(w=900, h=1600)), encoding="utf-8")
            code, saved = self.handoff(s, "--delivery", "--require-coordination", "--backend", str(profile))
            self.assertEqual(code, 0, saved)
            self.assertTrue(saved["render_preflight"]["ok"])
            plan = frame_review_plan(s, handoff=saved)
            self.assertFalse(plan["spec_ready"])
            self.assertIn("FRAME_REVIEW_HANDOFF_PREFLIGHT_UNVERIFIED", {i["code"] for i in plan["spec_issues"]})
            self.assertTrue(plan["handoff_admission"]["prompt_replayed"])
            self.assertFalse(plan["handoff_admission"]["preflight_replayed"])
            report = review_frame(s, synthetic(plan), handoff=saved)
            self.assertFalse(report["production_ready"])
            self.assertFalse(report["backend_called"])

    def test_non_json_api_handoff_is_a_controlled_input_error(self):
        s = scene()
        _, handoff = self.handoff(s, "--delivery")
        handoff["unexpected"] = float("nan")
        with self.assertRaises(FrameReviewError) as caught:
            frame_review_plan(s, handoff=handoff)
        self.assertEqual(caught.exception.code, "FRAME_REVIEW_HANDOFF_INVALID")

    def test_stale_or_tampered_handoff_is_rejected(self):
        s = scene()
        _, handoff = self.handoff(s, "--delivery", "--require-coordination")
        for field, value in (("prompt", "伪造提示词"), ("source_scene_sha256", "0" * 64),
                             ("policy", {"delivery": True, "require_coordination": "false", "layout_control": {}})):
            with self.subTest(field=field), TemporaryDirectory() as folder:
                bad = deepcopy(handoff)
                bad[field] = value
                h = Path(folder) / "handoff.json"
                h.write_text(json.dumps(bad), encoding="utf-8")
                code, report = self.cli(s, "frame-review", "-", "--handoff", str(h))
                self.assertEqual(code, 2, report)
                self.assertTrue(report["error"]["code"].startswith("FRAME_REVIEW_HANDOFF_"), report)


class SeriesProductionAdmissionTests(unittest.TestCase):
    def test_series_replays_saved_optional_coordination_but_strict_production_blocks(self):
        base = conflicted()
        bundle = plan_series(base, {"beats": [{"id": "first", "purpose": base["goal"], "changes": {}}]}, delivery=True)
        self.assertEqual(bundle["coordination_status"], "needs_review")
        plan = series_review_plan(bundle)
        row = plan["shots"][0]
        self.assertFalse(row["frame_review"]["spec_ready"])
        data = png(size=(9, 16))
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "first.png").write_bytes(data)
            receipt = {"series_plan_id": plan["series_plan_id"], "shots": [{
                "shot_id": "first", "path": "first.png", "observations": {
                    "plan_id": row["plan_id"], "artifact_sha256": sha256(data).hexdigest(),
                    "items": synthetic(row["frame_review"])["items"],
                }}]}
            p = path / "receipt.json"
            p.write_text(json.dumps(receipt), encoding="utf-8")
            for strict in (False, True):
                run = run_cli("series-review", "-", "--receipt", str(p), "--artifact-root", str(path),
                              *(["--strict-production"] if strict else []), "--json", data=json.dumps(bundle))
                report = json.loads(run.stdout)
                self.assertEqual(run.returncode, 2 if strict else 0, report)
                self.assertTrue(report["ready"])
                self.assertFalse(report["production_ready"])
                self.assertEqual(report["coordination_status"], "needs_review")
                self.assertFalse(report["pixel_analysis"])
