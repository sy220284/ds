"""A visible inscription is not an actual image-delivery control."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene
from ds.composition_policy import classify_scene

class PrintedRatioScopeTests(unittest.TestCase):
    def test_actual_output_and_inscription_independently_bound(self):
        b="女生在街角，衣服上印着 4:5，实际照片请用9:16。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        s=r["options"][0]["scene"]; f=s["fields"]
        self.assertEqual(f["aspect_ratio"]["value"],"9:16")
        self.assertIn("4:5",f["subjects.a.clothing_detail"]["value"])
        self.assertIn("4:5",r["options"][0]["prompt"])
        self.assertTrue(any(x["axis"]=="aspect_ratio" and x["raw"]=="9:16" for x in p["semantic_facts"]["facts"]))
        self.assertFalse(any(x["axis"]=="aspect_ratio" and x["raw"]=="4:5" for x in p["semantic_facts"]["facts"]))
        changed=deepcopy(s)
        changed["fields"]["aspect_ratio"]["value"]="4:5"
        self.assertFalse(compile_scene(changed,strict=True)["ok"])
    def test_print_alone_does_not_override_default_or_trigger_confirmation(self):
        for b in ("女生在街角，衣服上印着 4:5","女生在街角，牌子上写着 3:2"):
            with self.subTest(b=b):
                r=create_portraits(b,count=1)
                self.assertEqual(r["delivery_status"],"ready")
                s=r["options"][0]["scene"]
                self.assertEqual(s["fields"]["aspect_ratio"]["value"],"9:16")
                self.assertFalse(any(x["fact"]=="ratio" and x["token"] in ("4:5","3:2") for x in classify_scene(s)["evidence"]))
    def test_printed_pixel_pair_is_not_delivery_size(self):
        b="女生在街角，牌子上写着1920×1080，输出像素明确为1080×1920"
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"ready")
        s=r["options"][0]["scene"]
        self.assertIn("1920×1080",s["fields"]["scene"]["value"])
        self.assertEqual((s["production"]["delivery"]["width_px"],s["production"]["delivery"]["height_px"]),(1080,1920))
    def test_real_competing_output_ratios_still_conflict(self):
        p=plan_intent("女生在街角，衣服上印着4:5，实际照片请用9:16，最终出图采用3:2",_include_choices=False)
        self.assertTrue(p["conflicts"])
