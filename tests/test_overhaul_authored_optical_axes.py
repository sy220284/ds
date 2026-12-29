"""Author camera distances, focus and rotations remain independent."""
import unittest
from copy import deepcopy

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.semantic_facts import candidate_value_matches
from ds.optics import camera_report


class AuthoredOpticalAxesTests(unittest.TestCase):
    def test_exact_controls_create_and_strict_replay_in_both_orders(self):
        controls = (
            "相机距离人物三米",
            "对焦距离：200厘米",
            "相机偏航向右十五度",
            "横滚：逆时针5度",
            "腰高机位",
            "镜头保持水平",
        )
        for sequence in (controls, controls[::-1]):
            brief = "女生在公园，全身，" + "，".join(sequence)
            with self.subTest(brief=brief):
                plan = plan_intent(brief, _include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"], plan["questions"])
                report = create_portraits(brief, count=1)
                self.assertEqual(report["delivery_status"], "ready")
                scene = report["options"][0]["scene"]
                fields = scene["fields"]
                self.assertIn("camera.distance", fields)
                self.assertEqual(fields["camera.focus_distance_m"]["value"], 2.0)
                self.assertEqual(fields["camera.orientation"]["value"], {"yaw_deg": 15.0, "roll_deg": -5.0})
                self.assertIn("腰高", fields["camera.angle"]["value"])
                self.assertIn("水平", fields["camera.angle"]["value"])
                rows = {r["axis"]: r for r in plan["semantic_facts"]["facts"]}
                for axis, path, canonical in (
                    ("camera.distance", "camera.distance", {"distance_m":3.0,"reference":"subject"}),
                    ("camera.focus_distance_m", "camera.focus_distance_m", 2.0),
                    ("camera.yaw", "camera.orientation", 15.0),
                    ("camera.roll", "camera.orientation", -5.0),
                ):
                    self.assertEqual(rows[axis]["canonical"], canonical)
                    self.assertEqual(brief[slice(*rows[axis]["span"])], rows[axis]["raw"])
                    self.assertTrue(candidate_value_matches(rows[axis], fields[path]))
                compiled=compile_scene(scene, delivery=True)
                self.assertTrue(compiled["ok"])
                prompt=report["options"][0]["prompt"]
                self.assertEqual(scene["goal"],brief)
                for view in (prompt,compiled["prompt"]):
                    self.assertNotIn("对焦距离：200厘米",view)
                    self.assertNotIn("相机偏航向右十五度",view)
                    self.assertNotIn("横滚：逆时针5度",view)
                self.assertEqual(prompt.count("偏航："),1)
                self.assertEqual(prompt.count("横滚："),1)
                self.assertEqual(prompt.count("对焦距离2.0米"),1)
                self.assertNotIn("镜头朝右转，画框逆时针倾斜",prompt)
                for path, value in (
                    ("camera.orientation", {"yaw_deg": -15, "roll_deg": -5}),
                    ("camera.orientation", {"yaw_deg": 15}),
                    ("camera.focus_distance_m", 3.0),
                    ("camera.distance", "相机距人物4米"),
                    ("camera.distance", "相机距他3米"),
                ):
                    altered = deepcopy(scene)
                    altered["fields"][path]["value"] = value
                    self.assertFalse(compile_scene(altered, delivery=True)["ok"])

    def test_distance_does_not_invent_focus_and_rotation_does_not_translate_camera(self):
        brief = "女生在海边，全身，拍摄距离：约3米，偏航：+15度，画面保持水平"
        plan = plan_intent(brief, _include_choices=False)
        self.assertFalse(plan["questions"] or plan["conflicts"], plan["questions"])
        scene = create_portraits(brief,count=1)["options"][0]["scene"]
        fields = scene["fields"]
        self.assertIn("camera.distance", fields)
        self.assertNotIn("camera.focus_distance_m", fields)
        self.assertEqual(fields["camera.orientation"]["value"], {"yaw_deg":15.0,"roll_deg":0})
        optics=camera_report(fields)
        self.assertEqual(optics["shooting_distance_intent"],{"distance_m":3.0,"reference":"unspecified","approximate":True})
        self.assertIsNone(optics["focus_distance_m"])
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_conflicting_invalid_ambiguous_and_depicted_controls(self):
        for conflict in (
            "女生在公园，偏航：向右15度，偏航：向左15度",
            "女生在公园，横滚：顺时针5度，画面保持水平",
            "女生在公园，拍摄距离3米，拍摄距离4米",
        ):
            with self.subTest(conflict=conflict):
                plan=plan_intent(conflict,_include_choices=False)
                self.assertTrue(plan["conflicts"],plan["questions"])
        for brief in (
            "女生在公园，偏航：向右190度",
            "女生在公园，对焦距离0米",
            "女生在公园，拍摄距离0米",
            "女生在公园，相机向右平移15度",
            "女生在公园，横滚：顺时针-5度",
        ):
            with self.subTest(brief=brief):
                plan=plan_intent(brief,_include_choices=False)
                self.assertTrue(plan["questions"] or plan["conflicts"])
                for candidate in plan["candidates"]:
                    fields=candidate["scene"]["fields"]
                    self.assertFalse(set(fields)&{"camera.distance","camera.focus_distance_m","camera.orientation"})
        quoted=plan_intent('女生在公园，牌子上写着“拍摄距离：3米，偏航：向右15度”',_include_choices=False)
        for c in quoted["candidates"]:
            self.assertFalse(set(c["scene"]["fields"])&{"camera.distance","camera.orientation"})
        optional=plan_intent("女生在公园，如果需要就相机距离人物3米，否则照旧",_include_choices=False)
        for c in optional["candidates"]:
            self.assertNotIn("camera.distance",c["scene"]["fields"])

    def test_manual_fields_cannot_authorize_an_ambiguous_subject_distance(self):
        from test_adaptive_parameters import fixture
        # The same two-subject scene fixture remains valid without an
        # actor-bound distance. Supplying an exact metric alone must not
        # decide which of two live people is the distance reference.
        scene=fixture("01-portrait.json")
        scene["goal"]="相机距人物3米"
        scene["fields"]["camera.distance"]={"status":"specified","source":"intent:literal","value":"相机距人物3米"}
        result=compile_scene(scene,delivery=True)
        self.assertTrue(any(row.get("code")=="GOAL_LITERAL_CONFLICT" and row.get("related_path")=="camera.distance"
                            for row in result["issues"]),result["issues"])

    def test_equal_metric_aliases_do_not_erase_the_more_specific_reference(self):
        for pair in (("拍摄距离300厘米","相机距人物三米"),("相机距人物三米","拍摄距离300厘米")):
            brief="女生在车站，"+ "，".join(pair)
            with self.subTest(brief=brief):
                plan=plan_intent(brief,_include_choices=False)
                self.assertFalse(plan["questions"] or plan["conflicts"])
                scene=create_portraits(brief,count=1)["options"][0]["scene"]
                self.assertEqual(scene["fields"]["camera.distance"]["value"],"相机距人物三米")
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_invalid_numeric_evidence_is_not_admitted_or_crashes(self):
        from ds.camera_intent import camera_control, camera_control_matches, camera_control_supported
        huge=10**1000
        self.assertFalse(camera_control_matches(camera_control("偏航：向右15度"),{"yaw_deg":huge}))
        self.assertFalse(camera_control_supported("camera.focus_distance_m",huge))
        self.assertFalse(camera_control_supported("camera.distance",{"distance_m":huge,"reference":"subject"}))
        self.assertFalse(camera_control_supported("camera.roll",True))
