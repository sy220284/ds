"""Explicit actor clothing color remains separate from unresolved background color."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene

class ColorScopeTests(unittest.TestCase):
    def test_street_and_independent_color(self):
        b="女生在街口，背景色想用暖灰或者蓝灰，尚不确定；服装颜色确定是深绿。"
        p=plan_intent(b,_include_choices=False)
        self.assertTrue(p["questions"])
        self.assertIn("街口",p["candidates"][0]["scene"]["fields"]["scene"]["value"])
        self.assertEqual(p["candidates"][0]["scene"]["fields"]["subjects.a.clothing"]["value"],"服装颜色确定是深绿")
        facts=p["semantic_facts"]["facts"]
        self.assertTrue(any(r["axis"]=="wardrobe.color" and r["canonical"]=="dark_green" and r["raw"]=="深绿" for r in facts))
        r=create_portraits(b,count=1)
        self.assertEqual(r["delivery_status"],"needs_confirmation")
        self.assertEqual({q["text"] for q in p["questions"]},{"背景色想用暖灰或者蓝灰","尚不确定"})

    def test_certain_color_uses_no_garment_type(self):
        for s in ("街口","路口","巷口","拐角"):
            b=f"女生在{s}，服装颜色是深绿"
            p=plan_intent(b,_include_choices=False)
            self.assertFalse(p["questions"] or p["conflicts"])
            self.assertEqual(p["candidates"][0]["scene"]["fields"]["subjects.a.clothing"]["value"],"服装颜色是深绿")
            r=create_portraits(b,count=1)
            self.assertEqual(r["delivery_status"],"ready")
            scene=deepcopy(r["options"][0]["scene"])
            scene["fields"]["subjects.a.clothing"]={"status":"specified","value":"蓝色衣服"}
            self.assertFalse(compile_scene(scene,strict=True)["ok"])

    def test_no_assertion_of_uncertain_or_other_owner(self):
        for b in ("女生在街口，服装颜色可能是深绿","女生在街口，衣服颜色想用深绿或者蓝色",
                  "女生在街口，广告牌上的服装颜色是深绿"):
            p=plan_intent(b,_include_choices=False)
            self.assertFalse(any(r["axis"]=="wardrobe.color" and r.get("modality")=="asserted" for r in p["semantic_facts"]["facts"]))

    def test_conflicting_exclusion(self):
        p=plan_intent("女生在街口，服装颜色是深绿，服装不要绿色",_include_choices=False)
        self.assertTrue(p["conflicts"])
        p=plan_intent("女生在街口，服装颜色是深绿，服装颜色为蓝色",_include_choices=False)
        self.assertTrue(p["conflicts"])
