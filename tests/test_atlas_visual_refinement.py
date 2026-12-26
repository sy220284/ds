"""Regression cases observed from real create prompts and visual review."""
import json
import unittest

from test_cli import run_cli


class VisualRefinement(unittest.TestCase):
    def create(self, text):
        r = run_cli("create", text, "--json")
        self.assertEqual(r.returncode, 0, r.stdout)
        return json.loads(r.stdout)["options"][0]

    def test_qualified_street_locative_keeps_action(self):
        row = self.create("女生在雨后街角回头微笑")
        fields = row["scene"]["fields"]
        self.assertEqual(fields["scene"]["value"], "在雨后街角")
        self.assertIn("回头", fields["subjects.a.head_pose"]["value"])
        self.assertIn("微笑", fields["subjects.a.expression"]["value"])
        self.assertIn("/waist-", row["id"])

    def test_exact_height_and_nonpositional_environment_whitespace(self):
        row = self.create("女生在海边，人物只占画高5%，大面积海天留白")
        f = row["scene"]["fields"]
        self.assertEqual(f["composition"]["value"], "大面积海天留白")
        self.assertAlmostEqual(f["layout"]["value"]["anchors"][0]["box"][3], .05)
        self.assertIn("人物仅占画高5%", row["prompt"])
        self.assertIn("大面积海天留白", row["prompt"])

    def test_face_crop_prompt_uses_face_not_body_scale(self):
        row = self.create("女生在窗边，面部特写，合上双眼")
        self.assertIn("面部占画高57%–67%", row["prompt"])
        self.assertNotIn("62%", row["prompt"])
        self.assertAlmostEqual(row["policy"]["planned_geometry"]["box"][3], .62)
        self.assertIn("从发际线到下颌", row["prompt"])
        self.assertIn("胸部不入画", row["prompt"])
        self.assertNotIn("人物占画高62%", row["prompt"])
        self.assertIn("合上双眼", row["prompt"])

    def test_face_measurement_receipt_and_manual_review(self):
        from ds.frame_review import frame_review_plan, review_frame
        row = self.create("女生在窗边，面部特写，合上双眼")
        measurement = row["policy"]["review_measurements"]
        self.assertEqual(measurement, {"anchors": {"figure": {"height_fraction": .05, "center_x": .03, "center_y": .03}}})
        plan = frame_review_plan(row["scene"], measurements=measurement)
        height = next(r for r in plan["requirements"] if r["id"] == "layout.measure:figure:height_fraction")
        self.assertAlmostEqual(height["expected"]["target"], .62)
        receipt = {"plan_id": plan["plan_id"], "items": [{"id": height["id"], "state": "pass", "measured": .40}]}
        result = review_frame(row["scene"], receipt, measurements=measurement)
        self.assertEqual(result["status"], "failed")

    def test_tiny_figure_measurement_receipt(self):
        row = self.create("女生在海边，人物只占画高5%，大面积海天留白")
        metrics = row["policy"]["review_measurements"]["anchors"]["figure"]
        self.assertAlmostEqual(metrics["height_fraction"], .0075)
        self.assertEqual(row["policy"]["actual_image"], "not_inspected")

    def test_nonpositional_space_never_overrides_explicit_close_crop(self):
        r = run_cli("create", "女生在海边，面部特写，大面积海天留白", "--json")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["error"]["code"], "shot_unavailable")

    def test_unsupported_composition_remains_protected(self):
        r = run_cli("create", "女生在海边，人物只占画高5%，环绕人物的三角形构图", "--json")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["error"]["code"], "shot_protected")

    def test_qualified_locative_does_not_parse_quote(self):
        r = run_cli("create", "女生，标牌写着“在雨后街角回头微笑”", "--json")
        self.assertEqual(r.returncode, 2)

    def test_authored_extended_face_framing_is_not_overridden(self):
        row = self.create("女生在窗边，面部特写，合上双眼")
        scene = row["scene"]
        scene["fields"]["framing"] = {"status": "specified", "value": "面部特写，胸部留少量画面", "source": "user"}
        r = run_cli("compile", "-", "--delivery", "--require-coordination", "--prompt-style", "compact", "--json", data=json.dumps(scene, ensure_ascii=False))
        self.assertEqual(r.returncode, 0, r.stdout)
        prompt = json.loads(r.stdout)["prompt"]
        self.assertIn("胸部留少量画面", prompt)
        self.assertNotIn("胸部不入画", prompt)
