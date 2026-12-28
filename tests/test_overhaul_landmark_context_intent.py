"""An optional environment carrier must not steal the intended portrait."""
import unittest
from copy import deepcopy
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from ds.compiler import compile_scene
from ds.atlas_scene_plan import landmark_roles_for
from ds.figure_scale import full_figure

class LandmarkContextIntentTests(unittest.TestCase):
    def test_context_only_mountain_preserves_full_person_first(self):
        b="女生在雪山前，人物为首读目标，山峰只是环境提示不必完整入画，保留头脚，竖幅9:16。"
        p=plan_intent(b,_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        r=create_portraits(b,count=3)
        self.assertEqual(r["delivery_status"],"ready")
        for o in r["options"]:
            s=o["scene"]; f=s["fields"]; layout=f["layout"]["value"]
            self.assertEqual(landmark_roles_for(f,goal=b),{"雪山":"context"})
            self.assertEqual(f["aspect_ratio"]["value"],"9:16")
            a=next(a for a in layout["anchors"] if full_figure(a))
            self.assertGreaterEqual(a["box"][3],.5)
            self.assertEqual(layout["attention"][0],a["id"])
            self.assertFalse(any(a.get("role")=="地标完整可辨" for a in layout["anchors"]))
            self.assertIn("山峰只是环境提示不必完整入画",o["prompt"])
            changed=deepcopy(s);changed["fields"]["framing"]["value"]="半身"
            self.assertFalse(compile_scene(changed,strict=True)["ok"])
    def test_labelled_scene_list_does_not_absorb_optional_context_controls(self):
        p=plan_intent("女生，场景：雪山前，山峰只是环境提示不必完整入画，人物为首读目标，保留头脚",_include_choices=False)
        self.assertFalse(p["questions"] or p["conflicts"])
        f=p["candidates"][0]["scene"]["fields"]
        self.assertEqual(f["scene"]["value"],"雪山前")
        self.assertIn("山峰只是环境提示不必完整入画",f["depth"]["value"])
        self.assertEqual(f["framing"]["value"],"全身")
    def test_do_not_demote_wrong_or_explicitly_protected_landmark(self):
        f={"scene":{"status":"specified","value":"雪山前，灯塔旁"}}
        self.assertEqual(landmark_roles_for(f,goal="灯塔只是环境提示不必完整入画"),{"雪山":"independent","灯塔":"context"})
        self.assertEqual(landmark_roles_for(f,goal="灯塔只是环境提示不必完整入画，灯塔必须完整入画"),{"雪山":"independent","灯塔":"protected"})
        self.assertEqual(landmark_roles_for(f,goal="牌子上写着『灯塔只是环境提示不必完整入画』"),{"雪山":"independent","灯塔":"independent"})
        self.assertEqual(landmark_roles_for({"scene":{"status":"specified","value":"雪山前，山峰之间"}},goal="山峰只是环境提示不必完整入画"),{"雪山":"independent","山峰":"context"})
