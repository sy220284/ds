"""Distant context and authored local color do not override the portrait focus."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene
from ds.atlas_scene_plan import landmark_roles_for

class FocusContextTests(unittest.TestCase):
    def test_explicit_depth_focus_and_accent(self):
        b="女生在雪地，远处雪山可以稍虚，脸是最清楚的地方，围巾留一小块暖红作为点睛。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        s=p["candidates"][0]["scene"]; f=s["fields"]
        self.assertIn("远处雪山",f["scene"]["value"])
        self.assertIn("远处雪山可以稍虚",f["focus"]["value"])
        self.assertIn("脸是最清楚的地方",f["focus"]["value"])
        self.assertIn("围巾",f["subjects.a.ornament"]["value"])
        self.assertIn("暖红",f["subjects.a.garment_palette"]["value"])
        self.assertEqual(landmark_roles_for(f,goal=b),{"雪山":"context"})
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        self.assertIn("暖红",r["options"][0]["prompt"])
        self.assertGreaterEqual(r["options"][0]["scene"]["fields"]["layout"]["value"]["anchors"][0]["box"][3],.75)
        for key,new in (("scene","雪地"),("focus","远处雪山可以稍虚"),("subjects.a.ornament","帽子"),("subjects.a.garment_palette","冷蓝色")):
            changed=deepcopy(r["options"][0]["scene"])
            changed["fields"][key]={"status":"specified","value":new}
            self.assertFalse(compile_scene(changed,strict=True)["ok"],key)

    def test_explicit_landmark_protection_wins(self):
        b="女生在雪地，远处雪山可以稍虚，雪山完整入画，脸是最清楚的地方"
        p=plan_intent(b,_include_choices=False)
        f=p["candidates"][0]["scene"]["fields"]
        self.assertEqual(landmark_roles_for(f,goal=b),{"雪山":"protected"})

    def test_no_inferred_face_or_accessory(self):
        for b in ("女生在雪地，海报写着『脸是最清楚的地方』",
                  "女生在雪地，围巾是否留一小块暖红作为点睛",
                  "女生在雪地，可能有围巾留一小块暖红作为点睛"):
            p=plan_intent(b,_include_choices=False)
            f=p["candidates"][0]["scene"]["fields"]
            self.assertFalse(f.get("focus",{}).get("value"))
            self.assertFalse(f.get("subjects.a.garment_palette",{}).get("value"))

    def test_named_carrier_cannot_also_be_excluded(self):
        for b in ("女生在雪地，远处雪山可以稍虚，禁止出现雪山",
                  "女生在雪地，围巾留一小块暖红作为点睛，不要围巾",
                  "女生在雪地，脸是最清楚的地方，背对镜头"):
            p=plan_intent(b,_include_choices=False)
            self.assertTrue(p["conflicts"],b)

    def test_visible_face_cannot_be_blurred_or_hidden(self):
        b="女生在雪地，脸是最清楚的地方，脸部失焦"
        p=plan_intent(b,_include_choices=False)
        self.assertTrue(p["conflicts"])
        r=create_portraits("女生在雪地，脸是最清楚的地方",count=1)
        changed=deepcopy(r["options"][0]["scene"])
        changed["fields"]["subjects.a.head_pose"]={"status":"specified","value":"后脑勺朝向镜头"}
        self.assertFalse(compile_scene(changed,strict=True)["ok"])
