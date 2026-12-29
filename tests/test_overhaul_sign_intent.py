"""Prompt introduction, represented sign, and real-body framing coexist."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene

class SignIntentTests(unittest.TestCase):
    def test_full_body_with_positioned_sign(self):
        b="提示文字：女生在窗边，画面右侧牌子内容为『景别：特写』；人物本人全身拍摄。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        s=p["candidates"][0]["scene"]
        f=s["fields"]
        self.assertIn("窗边",f["scene"]["value"])
        self.assertIn("画面右侧牌子内容为『景别：特写』",f["scene"]["value"])
        self.assertEqual(f["framing"]["value"],"全身")
        self.assertIn("女生",f["subjects.a.appearance"]["value"])
        self.assertFalse(p["fact_receipt"]["discarded"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        self.assertEqual(r["options"][0]["prompt"].count("画面右侧牌子内容为『景别：特写』"),1)
        changed=deepcopy(r["options"][0]["scene"])
        changed["fields"]["framing"]={"status":"specified","value":"面部特写"}
        self.assertFalse(compile_scene(changed,strict=True)["ok"])
        changed=deepcopy(r["options"][0]["scene"])
        changed["fields"]["scene"]={"status":"specified","value":"窗边"}
        self.assertFalse(compile_scene(changed,strict=True)["ok"])
    def test_sign_has_no_real_actor(self):
        for b in ("画面右侧牌子内容为『女生在窗边，特写』","提示文字：『女生在窗边』","提示文字：女生"):
            p=plan_intent(b,_include_choices=False)
            self.assertTrue(p["questions"])
            self.assertFalse(any(x["axis"]=="scene" and x.get("canonical")=="窗边" for x in p["semantic_facts"]["facts"]))
    def test_sign_not_camera_or_shot_command(self):
        for side in ("左","右"):
            b=f"女生在窗边，画面{side}侧路牌写着『镜头俯拍、特写』；主体本人全身拍摄。"
            p=plan_intent(b,_include_choices=False)
            self.assertFalse(p["questions"] or p["conflicts"])
            f=p["candidates"][0]["scene"]["fields"]
            self.assertEqual(f["framing"]["value"],"全身")
            self.assertFalse(f.get("camera.angle",{}).get("value"))
