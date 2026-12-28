"""Physical camera height is not interchangeable with relative height or pitch."""
import unittest
from copy import deepcopy

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent, PlanError
from ds.shot_semantics import camera_height, camera_pitch
from ds.semantic_facts import candidate_value_matches


class MetricCameraHeightTests(unittest.TestCase):
    def test_metric_height_and_tilt_are_independent_exact_source_facts(self):
        for height, tilt, expected, pitch in (
                ("相机架在离地80厘米处", "镜头与地面平行", {"height_m": .8}, ("level", 0., None)),
                ("相机离地约一米二", "镜头向下倾斜十度", {"height_m": 1.2, "approximate": True}, ("down", 10., None))):
            for claims in ((height, tilt), (tilt, height)):
                brief = "女生在海岸，" + "，".join(claims)
                with self.subTest(brief=brief):
                    p = plan_intent(brief, _include_choices=False)
                    self.assertFalse(p["questions"] or p["conflicts"])
                    option = create_portraits(brief, count=1)["options"][0]
                    self.assertEqual(option["scene"]["fields"]["camera.angle"]["status"], "specified")
                    field = option["scene"]["fields"]["camera.angle"]
                    self.assertEqual(camera_height(field["value"]), expected)
                    self.assertEqual(camera_pitch(field["value"]), pitch)
                    rows = [r for r in p["semantic_facts"]["facts"] if r["axis"] == "camera.height"]
                    self.assertEqual([r["canonical"] for r in rows], [expected])
                    self.assertEqual(rows[0]["raw"], height[height.index("离地"):])
                    self.assertTrue(candidate_value_matches(rows[0], field))
                    if "倾斜" in tilt:
                        typed = [r for r in p["semantic_facts"]["facts"] if r["axis"] == "camera.pitch"]
                        self.assertEqual(typed[0]["raw"], tilt.removeprefix("镜头"))
                        self.assertTrue(candidate_value_matches(typed[0], field))

    def test_strict_edit_and_conflicting_absolute_height_do_not_override_author(self):
        brief = "女生在车站，相机离地80厘米，镜头水平"
        s = deepcopy(create_portraits(brief, count=1)["options"][0]["scene"])
        s["fields"]["camera.angle"]["value"] = "相机离地1米，镜头水平"
        self.assertFalse(compile_scene(s, delivery=True)["ok"])
        conflict = brief + "，相机离地1米"
        self.assertTrue(plan_intent(conflict, _include_choices=False)["conflicts"])
        with self.assertRaises(PlanError):
            create_portraits(conflict, count=1)

    def test_ground_distance_of_actor_or_object_is_not_a_camera_height(self):
        for suffix in ("人物双脚离地80厘米", "栏杆离地80厘米", "牌子写着‘相机离地80厘米’"):
            p=plan_intent("女生在海岸，"+suffix,_include_choices=False)
            self.assertFalse(any(r["axis"] == "camera.height" for r in p["semantic_facts"]["facts"]))
