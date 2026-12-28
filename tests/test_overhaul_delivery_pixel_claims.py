"""Natural-language pixel declarations and strict delivery share one contract."""
import unittest
from copy import deepcopy

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent, PlanError


class DeliveryPixelClaimTests(unittest.TestCase):
    def test_exact_natural_canvas_declarations_bind_without_shape_guess(self):
        for clause, dims, ratio in (("设定画布1080乘1920像素", (1080, 1920), "9:16"),
                                    ("输出像素明确为1024×1280", (1024, 1280), "4:5"),
                                    ("画布尺寸为1920×1080像素", (1920, 1080), "16:9")):
            with self.subTest(clause=clause):
                brief = "女生在天台，" + clause
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"])
                result = create_portraits(brief, count=1)
                self.assertEqual(result["delivery_status"], "ready")
                option = result["options"][0]
                delivery = option["scene"]["production"]["delivery"]
                self.assertEqual((delivery["width_px"], delivery["height_px"]), dims)
                self.assertEqual(option["scene"]["fields"]["aspect_ratio"]["value"], ratio)
                witnessed = [r for r in plan["fact_receipt"]["spans"] if "production.delivery" in r["paths"]]
                self.assertTrue(witnessed)
                self.assertTrue(all(brief[slice(*r["span"])] == r["text"] for r in witnessed))
                self.assertTrue(any("aspect_ratio" in r["paths"] for r in witnessed))
                rows = [r for r in plan["semantic_facts"]["facts"] if r["axis"] == "aspect_ratio"]
                self.assertEqual([r["canonical"] for r in rows], [ratio])
                self.assertEqual(rows[0]["raw"], witnessed[0]["text"])


    def test_natural_size_contradictions_cannot_be_confirmed_or_edited_away(self):
        brief = "女生在书馆，要求9:16竖幅，但输出像素明确为1920×1080。"
        plan = plan_intent(brief, _include_choices=False)
        self.assertTrue(plan["conflicts"])
        with self.assertRaises(PlanError):
            create_portraits(brief, count=1)
        scene = deepcopy(create_portraits("女生在书馆，竖幅9:16", count=1)["options"][0]["scene"])
        scene["goal"] = brief
        self.assertFalse(compile_scene(scene, delivery=True)["ok"])

    def test_rejected_canvas_retains_request_without_claiming_a_delivered_scene(self):
        brief = "女生在书馆，要求9:16竖幅，但输出像素明确为1920×1080。"
        plan = plan_intent(brief, _include_choices=False)
        self.assertFalse(plan["candidates"])
        receipt = plan["fact_receipt"]
        self.assertEqual(receipt["text"], brief)
        self.assertEqual(receipt["discarded"], [])
        self.assertTrue(all(r["state"] == "retained_request" and not r["paths"] and not r["retained_in_goal"]
                            for r in receipt["spans"]))
        self.assertFalse(plan["semantic_facts"]["facts"])

    def test_strict_delivery_rejects_same_ratio_but_different_author_size(self):
        scene = deepcopy(create_portraits("女生在书馆，分辨率：1024×1280", count=1)["options"][0]["scene"])
        scene["production"]["delivery"].update(width_px=2048, height_px=2560)
        self.assertFalse(compile_scene(scene, delivery=True)["ok"])

    def test_strict_delivery_cannot_remove_an_authored_canvas_contract(self):
        scene = create_portraits("女生在书馆，分辨率：1024×1280", count=1)["options"][0]["scene"]
        for remove_all in (True, False):
            edited = deepcopy(scene)
            if remove_all:
                edited.pop("production")
            else:
                edited["production"].pop("delivery")
            self.assertFalse(compile_scene(edited, delivery=True)["ok"])

    def test_object_and_quoted_pixel_sizes_do_not_bind_delivery(self):
        for clause in ("海报写着‘输出像素明确为1920×1080’", "墙上有一张1920×1080像素的画布"):
            plan = plan_intent("女生在书馆，"+clause, _include_choices=False)
            self.assertFalse(any("production.delivery" in r["paths"] for r in plan["fact_receipt"]["spans"]))
