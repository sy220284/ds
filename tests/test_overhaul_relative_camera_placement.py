"""Explicit actor-relative placement is not lens yaw or an invented distance."""
from copy import deepcopy
import unittest
from ds.intent_planner import plan_intent
from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.optics import camera_report
from ds.shot_semantics import camera_axes


class RelativeCameraPlacement(unittest.TestCase):
    def test_placement_pitch_and_yaw_coexist_with_exact_author_source(self):
        for placement,side in (
            ("相机在人物左前方","front_left"),
            ("机位位于她右前方","front_right"),
            ("相机置于人物后方","rear"),
            ("从人物左侧拍摄","left"),
            ("机位：相机位于人物左后方","rear_left"),
        ):
            with self.subTest(placement=placement):
                brief="成年女生在公园，全身，9:16，"+placement+"，镜头保持水平，相机偏航向右转20度"
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(p["questions"] or p["conflicts"],p["questions"])
                fields=p["candidates"][0]["scene"]["fields"]
                self.assertIn("horizontal",fields["camera.angle"]["value"])
                self.assertEqual("level",camera_axes(fields["camera.angle"]["value"]).direction)
                self.assertEqual({"yaw_deg":20.0},fields["camera.orientation"]["value"])
                self.assertNotIn("camera.distance",fields)
                facts=p["semantic_facts"]["facts"]
                match=next(x for x in facts if x["axis"]=="camera.placement")
                self.assertEqual(placement,match["raw"])
                self.assertEqual({"reference":"subject","side":side},match["canonical"])
                self.assertEqual(placement,brief[slice(*match["span"])])
                r=create_portraits(brief,count=1)
                self.assertEqual("ready",r["delivery_status"],r["questions"])
                scene=r["options"][0]["scene"]
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                self.assertEqual("9:16",scene["fields"]["aspect_ratio"]["value"])
                report=camera_report(scene["fields"])
                self.assertEqual({"reference":"subject","side":side},report["shooting_placement_intent"])
                self.assertEqual(20.0,report["orientation"]["yaw_deg"])
                self.assertIn("水平方位",r["options"][0]["prompt"])

    def test_different_placement_is_not_overwritten_or_inferred_from_yaw(self):
        brief="女生在公园，全身，9:16，相机在人物左前方，镜头保持水平"
        scene=create_portraits(brief,count=1)["options"][0]["scene"]
        bad=deepcopy(scene)
        bad["fields"]["camera.angle"]["value"]["horizontal"]="相机位于人物右前方"
        self.assertFalse(compile_scene(bad,delivery=True)["ok"])
        missing=deepcopy(scene)
        del missing["fields"]["camera.angle"]["value"]["horizontal"]
        missing["fields"]["camera.orientation"]={"status":"specified","value":{"yaw_deg":-35.0}}
        self.assertFalse(compile_scene(missing,delivery=True)["ok"])
        p=plan_intent(brief+"，相机位于人物右前方",_include_choices=False)
        self.assertTrue(p["conflicts"] or p["questions"])
        male=create_portraits("男生在公园，全身，相机在人物左前方，镜头保持水平",count=1)["options"][0]["scene"]
        wrong=deepcopy(male)
        wrong["fields"]["camera.angle"]["value"]["horizontal"]="相机位于她左前方"
        self.assertFalse(compile_scene(wrong,delivery=True)["ok"])
        from ds.camera_intent import camera_control_supported
        self.assertFalse(camera_control_supported("camera.placement",{"reference":"subject","side":[]}))

    def test_quoted_or_unbound_actor_placement_is_not_projected(self):
        for brief in ("女生在公园，海报写着“相机在人物左前方”",
                      "女生和男生在公园，相机在人物左前方",
                      "男生在公园，相机在她左前方",
                      "女生在公园，相机在人物左前方？"):
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                self.assertFalse(any(f["axis"]=="camera.placement" for f in p["semantic_facts"]["facts"]),p["semantic_facts"])
