"""Unambiguous qualitative positioning, face clearance and gaze room are joint frame constraints."""
import unittest
from copy import deepcopy

from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene
from ds.figure_scale import full_figure


class GazeSpaceTests(unittest.TestCase):
    def test_right_subject_and_left_gaze_room_keep_readable_complete_figure(self):
        for brief, side in (("女生在木桥上，人物要靠画面右侧，脸不贴边，留出左边视线空间。", "right"),
                            ("女生在石桥上，人物位于画面左侧，面部不贴边，留出右侧视线空间。", "left")):
            with self.subTest(brief=brief):
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"])
                result = create_portraits(brief, count=1)
                self.assertEqual(result["delivery_status"], "ready")
                option = result["options"][0]
                scene = option["scene"]
                x, y, w, h = next(a["box"] for a in scene["fields"]["layout"]["value"]["anchors"] if full_figure(a))
                self.assertGreaterEqual(h, .50)
                self.assertGreaterEqual(x, .06 - 1e-8)
                self.assertLessEqual(x+w, .94 + 1e-8)
                if side == "right":
                    self.assertGreater(x+w/2,.5)
                    self.assertGreaterEqual(x,.25-1e-8)
                else:
                    self.assertLess(x+w/2,.5)
                    self.assertGreaterEqual(1-x-w,.25-1e-8)
                self.assertEqual(scene["fields"]["aspect_ratio"]["value"], "9:16")
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_later_geometry_edit_cannot_violate_explicit_room_or_face_clearance(self):
        brief = "女生在木桥上，人物要靠画面右侧，脸不贴边，留出左边视线空间。"
        result = create_portraits(brief,count=1)
        self.assertEqual(result["delivery_status"], "ready")
        scene = result["options"][0]["scene"]
        altered = deepcopy(scene)
        anchor = next(a for a in altered["fields"]["layout"]["value"]["anchors"] if full_figure(a))
        # Remain on the author's right side but crowd the right frame edge.
        anchor["box"][0] = 1 - anchor["box"][2] - .01
        self.assertFalse(compile_scene(altered,delivery=True)["ok"])
        altered = deepcopy(scene)
        anchor = next(a for a in altered["fields"]["layout"]["value"]["anchors"] if full_figure(a))
        anchor["box"][0] = .24
        self.assertFalse(compile_scene(altered,delivery=True)["ok"])

    def test_represented_and_uncertain_placement_not_admitted(self):
        for suffix in ("海报写着‘人物要靠画面右侧’", "是否人物要靠画面右侧"):
            plan = plan_intent("女生在木桥上，"+suffix,_include_choices=False)
            self.assertFalse(any("composition" in r["paths"] for r in plan["fact_receipt"]["spans"]))

    def test_face_clearance_cannot_claim_hidden_face_from_a_safe_body_box(self):
        result = create_portraits("女生在海边，背对镜头，全身", count=1)
        self.assertEqual(result["delivery_status"], "ready")
        scene = deepcopy(result["options"][0]["scene"])
        scene["goal"] += "，脸不贴边"
        self.assertFalse(compile_scene(scene, delivery=True)["ok"])

    def test_new_exact_side_wording_requires_real_layout_for_strict_delivery(self):
        import json
        from pathlib import Path
        scene=json.loads((Path(__file__).resolve().parents[1]/"examples/00-portrait-single.json").read_text())
        scene["fields"]["composition"]["value"]="人物位于画面右侧"
        scene["goal"]="人物位于画面右侧。"
        scene["fields"].pop("layout",None)
        result=compile_scene(scene,delivery=True)
        self.assertFalse(result["ok"])
        self.assertTrue(any(x.get("related_path")=="layout" for x in result["issues"]))
