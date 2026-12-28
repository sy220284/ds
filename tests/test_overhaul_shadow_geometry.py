"""Physical shadow geometry is a composition carrier, not an invented object."""
import unittest
from copy import deepcopy

from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene
from ds.shot_language import method_for_frame

BRIEF = "女生站在拐角，主对角线来自墙上的三角阴影，不要造出斜坡，人物的脸保持在阴影边缘之外。"

class ShadowGeometryTests(unittest.TestCase):
    def test_shadow_diagonal(self):
        plan = plan_intent(BRIEF, _include_choices=False)
        self.assertFalse(plan["questions"] or plan["conflicts"])
        result = create_portraits(BRIEF, count=1)
        self.assertEqual(result["delivery_status"], "ready")
        row = result["options"][0]
        scene = row["scene"]
        method = method_for_frame(scene["fields"], goal=scene["goal"])
        self.assertIn("三角阴影", method["carrier"])
        self.assertIn("阴影边缘之外", row["prompt"])
        self.assertIn("三角阴影", row["prompt"])
        self.assertNotIn("沿斜向前进", row["prompt"])
        for path,value in (("light","柔光"),("composition","中心构图"),("negative","不要墙面")):
            copy = deepcopy(scene)
            copy["fields"][path] = {"status":"specified","value":value}
            self.assertFalse(compile_scene(copy, strict=True)["ok"],path)

    def test_quoted_and_uncertain_geometry_is_not_admitted(self):
        for brief in ("女生站在拐角，牌子写着『主对角线来自墙上的三角阴影』",
                      "女生站在拐角，主对角线是否来自墙上的三角阴影",
                      "女生站在拐角，主对角线来自墙上的三角阴影或者栏杆"):
            plan = plan_intent(brief, _include_choices=False)
            fields = plan["candidates"][0]["scene"]["fields"]
            self.assertNotEqual(fields.get("composition",{}).get("value"), "对角线构图")

    def test_shadow_face_exclusion_conflict(self):
        for brief in (BRIEF + "脸部处于同一阴影内。", BRIEF + "背对镜头。",
                      BRIEF + "禁止出现墙面。"):
            plan = plan_intent(brief, _include_choices=False)
            self.assertTrue(plan["conflicts"], brief)

    def test_ground_is_an_independent_receiver(self):
        brief = "女生在广场，主对角线来自地面上的斜向阴影，脸部位于阴影边缘外侧。"
        result = create_portraits(brief, count=1)
        self.assertEqual(result["delivery_status"], "ready")
        self.assertIn("地面上的斜向阴影",result["options"][0]["prompt"])

if __name__ == "__main__":
    unittest.main()
