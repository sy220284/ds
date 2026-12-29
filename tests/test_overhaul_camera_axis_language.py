"""Physical camera height, optical pitch and frame roll are independent."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene
from ds.shot_semantics import camera_axes

class CameraAxisLanguageTests(unittest.TestCase):
    def test_height_and_pitch_compound_do_not_conflate_roll(self):
        b="拍一位女生在地下通道，机位很低但从上方俯拍她，保持画面水平不倾斜。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        f=r["options"][0]["scene"]["fields"]
        a=camera_axes(f["camera.angle"]["value"])
        self.assertEqual((a.height,a.direction),("低","down"))
        self.assertEqual(f["camera.orientation"]["value"]["roll_deg"],0)
        prompt=r["options"][0]["prompt"]
        self.assertEqual(prompt.count("不旋转画框"),1)
        self.assertNotIn("画框无横滚",prompt)
        self.assertNotIn("保持画面水平不倾斜",prompt)
        graph=p["semantic_facts"]["facts"]
        self.assertTrue(any(x["axis"]=="camera.height" and x["raw"]=="机位很低" for x in graph))
        self.assertTrue(any(x["axis"]=="camera.pitch" and x["raw"]=="从上方俯拍她" for x in graph))
    def test_high_level_and_no_tilt_are_independent(self):
        b="在山间栈道为女生拍摄，相机架得很高，镜头水平不向下歪，地平线不要倾斜。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        self.assertIn("地平线不要倾斜",r["options"][0]["prompt"])
        s=r["options"][0]["scene"]
        f=s["fields"]
        a=camera_axes(f["camera.angle"]["value"])
        self.assertEqual((a.height,a.direction),("高","level"))
        self.assertEqual(f["camera.orientation"]["value"]["roll_deg"],0)
        for v in (None,{"roll_deg":10}):
            changed=deepcopy(s)
            if v is None:
                changed["fields"].pop("camera.orientation")
            else:
                changed["fields"]["camera.orientation"]["value"]=v
            self.assertFalse(compile_scene(changed,strict=True)["ok"])
    def test_labelled_place_list_preserves_roll_and_camera_conflicts(self):
        p=plan_intent("女生，场景：地下通道，地平线不要倾斜，机位很低，镜头水平",_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        f=p["candidates"][0]["scene"]["fields"]
        self.assertEqual(f["scene"]["value"],"地下通道")
        self.assertEqual(f["camera.orientation"]["value"],{"roll_deg":0})
        p=plan_intent("女生在窗边，相机架得很高，低机位",_include_choices=False)
        self.assertTrue(p["conflicts"])
    def test_quoted_roll_is_not_camera_control(self):
        b="女生在街角，牌子上写着『地平线不要倾斜』"
        p=plan_intent(b,_include_choices=False)
        for c in p["candidates"]:
            self.assertNotIn("camera.orientation",c["scene"]["fields"])
