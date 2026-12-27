"""The manual acceptance ledger never confuses evidence with visual quality."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from ds import frame_review as fr
from test_frame_review import make_review_scene, receipt


class FrameReviewConvergence(TestCase):
    def test_unknown_editable_template_and_plan_identity(self):
        scene = make_review_scene()
        plan = fr.frame_review_plan(scene)
        template = plan["observation_template"]
        self.assertEqual(template["plan_id"], plan["plan_id"])
        self.assertEqual(template["items"], [
            {"id": row["id"], "state": "unknown"} for row in plan["requirements"]
        ])
        report = fr.review_frame(scene, template)
        self.assertFalse(report["production_ready"])
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["assessment"]["hard_goals"], "incomplete")

    def test_aesthetic_pass_never_offsets_hard_failure(self):
        scene = make_review_scene()
        plan = fr.frame_review_plan(scene)
        hard = "framing.visible:umbrella"
        observations = receipt(plan, **{hard: "fail"})
        report = fr.review_frame(scene, observations)
        self.assertEqual(report["assessment"]["hard_goals"], "failed")
        self.assertFalse(report["production_ready"])
        self.assertEqual(next(x for x in report["results"] if x["id"] == hard)["acceptance_axis"], "hard_goal")

    def test_pair_evaluates_one_plan_and_keeps_original_observations(self):
        scene = make_review_scene()
        plan = fr.frame_review_plan(scene)
        previous = receipt(plan, **{"framing.visible:umbrella": "fail"})
        current = receipt(plan)
        snapshot = deepcopy((previous, current))
        with patch.object(fr, "frame_review_plan", wraps=fr.frame_review_plan) as build:
            after, before = fr.review_frame_pair(scene, current, previous)
        self.assertEqual(build.call_count, 1)
        self.assertEqual(snapshot, (previous, current))
        self.assertEqual(after["plan_id"], before["plan_id"])
        comparison = fr.compare_observations(before, after)
        self.assertIn("framing.visible:umbrella", comparison["improved"])

    def test_hard_correction_precedes_artistic_failure(self):
        scene = make_review_scene()
        from test_compiler import field
        scene["fields"]["mood"] = field("安静")
        plan = fr.frame_review_plan(scene)
        observations = receipt(plan, **{"framing.visible:umbrella": "fail", "aesthetic:mood": "fail"})
        for item in observations["items"]:
            if item["id"] == "framing.visible:umbrella":
                item["note"] = "伞柄被裁掉"
            if item["id"] == "aesthetic:mood":
                item["note"] = "情绪太兴奋"
        report = fr.review_frame(scene, observations)
        self.assertEqual(report["correction_priority"]["stage"], "hard_goal")
        self.assertIn("aesthetic:mood", report["correction_priority"]["deferred"])
        self.assertIn("伞柄被裁掉", report["portrait_correction"]["prompt"])
        self.assertNotIn("情绪太兴奋", report["portrait_correction"]["prompt"])

    def test_concrete_light_and_composition_evidence_precede_mood(self):
        from ds.create import create_portraits
        from test_compiler import field
        scene = create_portraits("女生在拱廊，框中框")["options"][0]["scene"]
        scene["fields"]["mood"] = field("安静")
        plan = fr.frame_review_plan(scene)
        concrete = [row for row in plan["requirements"]
                    if row["kind"] in ("shot_method_evidence", "shot_light_evidence")]
        self.assertEqual({row["kind"] for row in concrete}, {"shot_method_evidence", "shot_light_evidence"})
        self.assertTrue(all(row["required"] and row["acceptance_axis"] == "hard_goal" for row in concrete))
        failed = {row["id"]: "fail" for row in concrete}
        failed["aesthetic:mood"] = "fail"
        observations = receipt(plan, **failed)
        for item in observations["items"]:
            if item["id"] in failed:
                item["note"] = "合成观察：光型或拱廊边缘错误" if item["id"] != "aesthetic:mood" else "合成观察：情绪太兴奋"
        report = fr.review_frame(scene, observations)
        self.assertEqual(report["assessment"]["hard_goals"], "failed")
        self.assertEqual(report["assessment"]["artistic_goals"], "failed")
        self.assertEqual(report["correction_priority"]["stage"], "hard_goal")
        self.assertEqual(report["correction_priority"]["deferred"], ["aesthetic:mood"])
        self.assertFalse(report["production_ready"])
        self.assertNotIn("情绪太兴奋", report["portrait_correction"]["prompt"])

    def test_explicit_event_and_generic_concrete_lighting_composition_are_hard(self):
        from ds.create import create_portraits
        from test_compiler import field
        from test_coherent_frame import rooftop
        scene = create_portraits("女生在天台，左侧光")["options"][0]["scene"]
        plan = fr.frame_review_plan(scene)
        concrete = [row for row in plan["requirements"]
                    if row["kind"] in ("portrait_lighting", "portrait_composition")]
        self.assertEqual({r["kind"] for r in concrete}, {"portrait_lighting", "portrait_composition"})
        self.assertTrue(all(row["acceptance_axis"] == "hard_goal" for row in concrete))
        scene = rooftop()
        scene["fields"]["scene"] = field({"controls": {
            "event_beat": {"event": "阵风吹起白衫", "phase": "onset", "evidence": "白衫鼓起"}
        }})
        plan = fr.frame_review_plan(scene)
        row = next(row for row in plan["requirements"] if row["id"] == "harmony.event")
        self.assertTrue(row["required"])
        self.assertEqual(row["acceptance_axis"], "hard_goal")
