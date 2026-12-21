"""Integration contract: composed structured input must not escape cross-checks."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]

def scene():
    return json.loads((ROOT / "examples/07-layout.json").read_text(encoding="utf-8"))

def production(s, **values):
    s["production"] = values
    return s

class ProductionIntegrationTests(unittest.TestCase):
    def test_delivery_json_is_required_for_bad_ratio_never_emits_prompt(self):
        s = production(scene(), delivery={"count":1,"independent":True,
                        "width_px":1900,"height_px":1200,"format":"png"})
        code, result = run("compile","-","--delivery","--json",data=json.dumps(s))
        self.assertEqual(code, 2, result)
        self.assertIsNone(result["prompt"])
        self.assertTrue(any(x["path"].startswith("production.delivery") for x in result["issues"]))

    def test_coordination_marks_actual_image_and_undeclared_look_unverified(self):
        code, r = run("coordination","-","--json",data=json.dumps(scene()))
        self.assertEqual(code,0,r)
        self.assertEqual(r["domains"]["look"],"not_declared")
        self.assertEqual(r["actual_image"],"not_inspected")

    def test_each_prompt_uses_one_canvas_for_planned_series(self):
        s = production(scene(), delivery={"count":3,"independent":True,
                        "width_px":1800,"height_px":1200,"format":"png"})
        code, result = run("compile","-","--delivery","--json",data=json.dumps(s))
        self.assertEqual(code,0,result)
        self.assertIn("一张独立",result["prompt"])
        self.assertNotIn("3 张",result["prompt"])
        self.assertEqual(result["scene"]["production"],s["production"])
        code, plan = run("manifest","-","--json",data=json.dumps(s))
        self.assertEqual(code,0,plan)
        self.assertEqual(len(plan["slots"]),3)

    def test_series_count_must_equal_beats_and_return_no_partial_shots(self):
        s = production(scene(), delivery={"count":2,"independent":True})
        with tempfile.TemporaryDirectory() as tmp:
            b=Path(tmp)/"beats.json"
            b.write_text(json.dumps({"beats":[{"id":"one","purpose":"先看信封","selections":[]}]}))
            code,r=run("series-plan","-","--beats",str(b),"--json",data=json.dumps(s))
        self.assertEqual(code,2,r)
        self.assertEqual(r["error"]["code"],"series_delivery_count_mismatch")
        self.assertNotIn("shots",r)

    def test_cross_actor_prop_owner_drift_is_a_visible_coordination_error(self):
        s = production(scene(), blocking={"objects":{"umbrella":{"kind":"prop","label":"雨伞"}},
                     "actors":{"a":{"hands":{"left":"subject:b"}},"b":{"hands":{"right":"object:umbrella"}}}},
                     timeline={"mode":"sequence","step":1,
                               "props":{"umbrella":{"holder":"a","state":"in_hand"}}})
        code,r=run("coordination","-","--json",data=json.dumps(s))
        self.assertEqual(code,2,r)
        self.assertTrue(any(x["code"]=="PRODUCTION_HOLDER_CONTACT_CONFLICT" for x in r["issues"]),r)

    def test_brief_accepts_and_preserves_production_without_guessing(self):
        brief={"profile":"portrait","goal":"测试人物制作规格","subjects":["a"],
               "production":{"delivery":{"count":1,"independent":True}}}
        code,r=run("draft","-","--json",data=json.dumps(brief))
        self.assertEqual(code,0,r)
        self.assertEqual(r["scene"]["production"],brief["production"])
        self.assertFalse(r["ready"])

    def test_locked_clothing_cannot_drift_via_new_garment_module(self):
        base = production(scene(), look={"subjects":{"a":{"garments":[{"id":"coat","region":"外套","cut":"直身"}]}}})
        changed = deepcopy(base)
        changed["production"]["look"]["subjects"]["a"]["garments"][0]["cut"] = "收腰"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "base.json"
            path.write_text(json.dumps(base), encoding="utf-8")
            code, audit = run("audit-series", "-", "--baseline", str(path), "--json", data=json.dumps([base, changed]))
        self.assertEqual(code, 2, audit)
        self.assertFalse(audit["ok"])
        self.assertFalse(audit["production"]["ok"])
        self.assertTrue(any(x["code"]=="PRODUCTION_LOCKED_LOOK_CHANGED" for x in audit["production"]["issues"]))

    def test_capture_outputs_a_reference_shutter_not_section_internals(self):
        s = production(scene(), capture={"shutter_seconds":.004,"iso":200,"motion_intent":"freeze"})
        code, r = run("compile","-","--json",data=json.dumps(s))
        self.assertEqual(code,0,r)
        self.assertIn("参考快门 1/250 秒", r["prompt"])
        self.assertNotIn("shutter_seconds",r["prompt"])

    def test_outfit_lock_keeps_cut_but_can_follow_authored_motion(self):
        base = production(scene(), look={"subjects":{"a":{"garments":[{"id":"coat","region":"外套","cut":"直身"}]}}})
        changed = deepcopy(base)
        changed["production"]["look"]["subjects"]["a"]["garments"][0]["motion"] = "转身时衣摆沿动作稍扬"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "base.json"
            path.write_text(json.dumps(base), encoding="utf-8")
            code, audit = run("audit-series","-","--baseline",str(path),"--json",data=json.dumps([base,changed]))
        self.assertEqual(code,0,audit)
        self.assertTrue(audit["production"]["ok"])

    def test_fixed_face_keeps_its_authored_reference_region(self):
        base = scene()
        base["refs"] = [{"id":"fake-face-ref","role":"identity","subject":"a"}]
        base["production"] = {
            "cast":{"a":{"id":"person-a","revision":1,"face":"椭圆脸","fixed":["face"]}},
            "reference_bindings":[{"ref_id":"fake-face-ref","subject":"a","parts":["face"],
                                   "regions":{"face":[.25,.2,.5,.55]}}],
        }
        changed = deepcopy(base)
        changed["production"].pop("reference_bindings")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"base.json"
            path.write_text(json.dumps(base),encoding="utf-8")
            code,audit=run("audit-series","-","--baseline",str(path),"--json",data=json.dumps([base,changed]))
        self.assertEqual(code,2,audit)
        self.assertTrue(any(x["code"]=="IDENTITY_REFERENCE_DRIFT" for x in audit["production"]["issues"]))
